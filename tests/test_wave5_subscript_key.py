"""Wave 5: non-integer subscript keys on dynamic and typed sequences.

Dynamic list/tuple/str subscripts used to pass any boxed key's raw payload
word straight to `list_get` / `list_set` / `pyobj_str_char_at` as an integer
index:
- `xs['ab']` read the string's length word (`2`) and silently answered `30`;
- `xs['ab'] = 7` and `xs['ab'] += 5` silently mutated element 2;
- `[[10, 20, 30]][0][[1]]` read the inner list's length (`1`) -> `20`;
- `xs[None]` dereferenced a null box (SIGSEGV);
- `xs[1.5]` / `xs[-1.0]` read IEEE-754 float bits as an index -> IndexError;
- `s[1.0]` on a typed `str` (and `xs[1.0]` on a typed `list`) silently
  truncated the float through `_coerce(F64, I64)` -> `'b'` / `20`.

Now:
1. `pyobj_subscript_key` guards the str and list/tuple branches of
   `pyobj_subscript` and the list branch of `pyobj_subscript_set` (dict
   untouched): int (tag 0) and bool (tag 3) pass; a null key or any other
   tag panics with CPython's exact TypeError message (never reads through
   a null key, while keeping the receiver tag load first so null-receiver
   `o: object = None; print(o[0])` remains untouched).
2. Typed str / list subscripts (read, write, aug) refuse a static `float`
   key at compile time with CPython's message; str-keyed typed dicts refuse
   a `const None` key at compile time (`None cannot be used as str`).

Expected messages and outputs come from real CPython at test time.
"""

import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tests"))
sys.path.insert(0, os.path.join(REPO, "tools"))

import asan_programs as ap  # noqa: E402
import asan_run  # noqa: E402
import test_semantics_vs_cpython as sem  # noqa: E402

PLANES = ["python", "selfhosted"]
WORKERS = min(6, (os.cpu_count() or 2) * 2)

_PATH_PREFIX = re.compile(r"^Error building \S+?: ")
_ERR_CLASS = re.compile(r"^[A-Za-z]+Error: ")
_LINE_SUFFIX = re.compile(r" \(line \d+\)$")


from tests import refusal_words  # noqa: E402


def _norm_refusal(msg: str) -> str:
    s = _PATH_PREFIX.sub("", (msg or "").strip())
    return refusal_words(_ERR_CLASS.sub("", s).strip())


def _cpython_full(src: str):
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "p.py")
        with open(path, "w", encoding="utf-8") as h:
            h.write(src)
        r = subprocess.run(
            [sys.executable, path],
            capture_output=True,
            text=True,
            timeout=60,
        )
        lines = [ln for ln in r.stderr.strip().splitlines() if ln.strip()]
        return r.returncode, r.stdout, (lines[-1] if lines else "")


def _interp_full(src: str):
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "p.si")
        with open(path, "w", encoding="utf-8") as h:
            h.write(src)
        r = subprocess.run(
            [sys.executable, "-m", "silu", "interpret", path],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            cwd=REPO,
            timeout=120,
        )
        return r.returncode, r.stdout, r.stderr


def _split_runtime_panic(out: str):
    """Split Silu stdout into (prefix stdout before panic, stripped panic line)."""
    lines = out.splitlines(keepends=True)
    if not lines:
        return "", ""
    prefix = "".join(lines[:-1])
    last = _LINE_SUFFIX.sub("", lines[-1].strip())
    return prefix, last


# ---------------------------------------------------------------------------
# 1. Dynamic receivers: run-time TypeError matching CPython's exact text
# ---------------------------------------------------------------------------
RUNTIME_BAD_KEY = [
    # Coordinator's core shapes
    ("list_str_read", "xs = [10, 20, 30]\nprint(xs['ab'])\n"),
    ("list_str_write", "xs = [10, 20, 30]\nxs['ab'] = 7\nprint(xs)\n"),
    ("list_str_aug", "xs = [10, 20, 30]\nxs['ab'] += 5\nprint(xs)\n"),
    ("list_list_key", "print([[10, 20, 30]][0][[1]])\n"),
    ("list_none_lit", "xs = [10, 20, 30]\nprint(xs[None])\n"),
    ("tuple_str_read", "t = (10, 20, 30)\nprint(t['ab'])\n"),
    ("list_str_var", "ks = 'abc'\nxs = [10, 20, 30]\nprint(xs[ks])\n"),
    ("list_float_15", "xs = [10, 20, 30]\nprint(xs[1.5])\n"),
    ("list_float_neg1", "xs = [10, 20, 30]\nprint(xs[-1.0])\n"),
    ("list_short_str", "xi = [1, 2]\nprint(xi['ab'])\n"),
    ("param_list_str",
     "def f(xs, k):\n    return xs[k]\nprint(f([10, 20, 30], 'ab'))\n"),
    ("param_list_float",
     "def f(xs, k):\n    return xs[k]\nprint(f([10, 20, 30], 1.5))\n"),
    # Dynamic None key through a variable (read / write / aug, list / tuple / str)
    ("list_none_var_read", "k = None\nxs = [10, 20, 30]\nprint(xs[k])\n"),
    ("list_none_var_write", "k = None\nxs = [10, 20, 30]\nxs[k] = 7\nprint(xs)\n"),
    ("list_none_var_aug", "k = None\nxs = [10, 20, 30]\nxs[k] += 5\nprint(xs)\n"),
    ("tuple_none_var_read", "k = None\nt = (10, 20, 30)\nprint(t[k])\n"),
    ("tuple_none_aug", "t = (10, 20, 30)\nt[None] += 1\n"),
    ("dyn_str_none_var",
     "def f(r, k):\n    return r[k]\n"
     "print(f({'a': 1}, 'a'))\n"
     "k = None\nprint(f('abc', k))\n"),
    ("dyn_str_str_key",
     "def f(r, k):\n    return r[k]\n"
     "print(f({'a': 1}, 'a'))\n"
     "print(f('abc', 'x'))\n"),
    ("dyn_str_float_key",
     "def f(r, k):\n    return r[k]\n"
     "print(f({'a': 1}, 'a'))\n"
     "print(f('abc', 1.5))\n"),
    ("dyn_str_list_key",
     "def f(r, k):\n    return r[k]\n"
     "print(f({'a': 1}, 'a'))\n"
     "print(f('abc', [1]))\n"),
    # More key types on dynamic list / tuple
    ("list_dict_key", "xs = [10, 20, 30]\nprint(xs[{'a': 1}])\n"),
    ("list_tuple_key", "xs = [10, 20, 30]\nprint(xs[(1,)])\n"),
    ("list_set_key", "xs = [10, 20, 30]\nprint(xs[{1}])\n"),
    ("tuple_float_key", "t = (10, 20, 30)\nprint(t[1.0])\n"),
    ("tuple_list_key", "t = (10, 20, 30)\nprint(t[[1]])\n"),
    ("list_empty_str_key", "xs = [10, 20, 30]\nprint(xs[''])\n"),
    # Side-effect order preserved before TypeError
    ("order_key_effect",
     "def k():\n    print('key')\n    return 'ab'\n"
     "xs = [1]\nprint(xs[k()])\n"),
    ("order_container_effect",
     "def c():\n    print('cont')\n    return [1]\n"
     "print(c()['ab'])\n"),
    ("order_write_value_first",
     "def v():\n    print('value')\n    return 7\n"
     "xs = [1]\nxs['ab'] = v()\nprint(xs)\n"),
]

# ---------------------------------------------------------------------------
# 2. Typed receivers: compile-time refusals
# ---------------------------------------------------------------------------
COMPILE_FLOAT_KEY = [
    ("str_float_lit", "s = 'abc'\nprint(s[1.0])\n"),
    ("str_float_neg", "s = 'abc'\nprint(s[-1.0])\n"),
    ("str_float_var", "s = 'abc'\ni = 2.0\nprint(s[i])\n"),
    ("str_float_inferred_fn",
     "def f(s, k):\n    return s[k]\nprint(f('abc', 1.0))\n"),
    ("tlist_int_float_read",
     "xs: list[int] = [10, 20, 30]\nprint(xs[1.0])\n"),
    ("tlist_int_float_var",
     "xs: list[int] = [10, 20, 30]\ni = 1.0\nprint(xs[i])\n"),
    ("tlist_int_float_write",
     "xs: list[int] = [10, 20, 30]\nxs[1.0] = 7\nprint(xs)\n"),
    ("tlist_int_float_aug",
     "xs: list[int] = [10, 20, 30]\nxs[1.0] += 5\nprint(xs)\n"),
    ("tlist_str_float_read",
     "ws: list[str] = ['ab', 'cd']\nprint(ws[1.0])\n"),
    ("tlist_str_float_write",
     "ws: list[str] = ['ab', 'cd']\nws[1.0] = 'z'\nprint(ws)\n"),
    ("tlist_str_float_aug",
     "ws: list[str] = ['ab', 'cd']\nws[1.0] += 'z'\nprint(ws)\n"),
    ("tlist_float_float_read",
     "fs: list[float] = [1.5, 2.5]\nprint(fs[1.0])\n"),
]

COMPILE_TDICT_NONE_KEY = [
    ("tdict_str_none_read",
     "d: dict[str, int] = {'a': 1}\nprint(d[None])\n"),
    ("tdict_str_none_write",
     "d: dict[str, int] = {'a': 1}\nd[None] = 2\nprint(d)\n"),
    ("tdict_str_none_aug",
     "d: dict[str, int] = {'a': 1}\nd[None] += 2\nprint(d)\n"),
]

# ---------------------------------------------------------------------------
# 3. Already right or loud — keep unchanged
# ---------------------------------------------------------------------------
KEEP_LEGAL = [
    ("list_bool_keys",
     "xs = [10, 20, 30]\nprint(xs[True], xs[False])\n"),
    ("tuple_bool_keys",
     "t = (10, 20, 30)\nprint(t[True], t[False])\n"),
    ("str_bool_keys",
     "s = 'abc'\nprint(s[True], s[False])\n"),
    ("param_bool_keys",
     "def f(r, k):\n    return r[k]\n"
     "print(f([10, 20], True), f((10, 20), False), f('abc', True))\n"),
    ("dict_branch_untouched",
     "d = {'ab': 1, 1: 2, 1.5: 3, (1, 2): 4}\n"
     "def f(r, k):\n    return r[k]\n"
     "print(f(d, 'ab'), f(d, 1), f(d, 1.5), f(d, (1, 2)))\n"),
    ("dict_write_untouched",
     "def w(r, k, v):\n    r[k] = v\n    return r[k]\n"
     "d = {'a': 1}\nprint(w(d, 'b', 2), w(d, 1.5, 3))\n"),
    ("tdict_int_float_key",
     "d: dict[int, int] = {1: 10}\nprint(d[1.0])\n"),
]

KEEP_LOUD = [
    ("tlist_str_key_runtime",
     "xs: list[int] = [10, 20, 30]\nprint(xs['ab'])\n",
     "runtime", "TypeError: expected an int value"),
    ("tlist_str_slice_compile",
     "s = 'abcd'\nxs: list[int] = [10, 20, 30]\nprint(xs[s[0:2]])\n",
     "compile", "cannot coerce rawstr to i64"),
]

# ---------------------------------------------------------------------------
# 4. ASan programs on the run-time-checked path (+ reserved receiver crash)
# ---------------------------------------------------------------------------
ASAN_CLEAN_CASES = [
    ("pass_all_receivers",
     "def f(r, k):\n    return r[k]\n"
     "xs = [10, 20, 30]\nxs[True] = 99\n"
     "print(f(xs, 1), f((4, 5), False), f('abc', True), f({'ab': 7}, 'ab'))\n",
     0, None),
    ("panic_list_str",
     "xs = [10, 20, 30]\nprint(xs['ab'])\n",
     1, "TypeError: list indices must be integers or slices, not str"),
    ("panic_list_write_none_var",
     "k = None\nxs = [10, 20, 30]\nxs[k] = 7\n",
     1, "TypeError: list indices must be integers or slices, not NoneType"),
    ("panic_list_read_none_var",
     "k = None\nxs = [10, 20, 30]\nprint(xs[k])\n",
     1, "TypeError: list indices must be integers or slices, not NoneType"),
    ("panic_tuple_none_var",
     "k = None\nt = (10, 20, 30)\nprint(t[k])\n",
     1, "TypeError: tuple indices must be integers or slices, not NoneType"),
    ("panic_dyn_str_none_var",
     "def f(r, k):\n    return r[k]\n"
     "print(f({'a': 1}, 'a'))\n"
     "k = None\nprint(f('abc', k))\n",
     1, "TypeError: string indices must be integers, not 'NoneType'"),
    ("panic_list_float_aug",
     "xs = [10, 20, 30]\nxs[1.5] += 5\n",
     1, "TypeError: list indices must be integers or slices, not float"),
]

NULL_RECEIVER_SRC = "o: object = None\nprint(o[0])\n"


@pytest.fixture(scope="module")
def plain_results():
    """Compile and run every non-ASan case in parallel on CPython, both
    compiled planes, and the interpreter."""
    sem._ensure_siluc1()
    jobs = {}
    for cid, src in RUNTIME_BAD_KEY:
        jobs[("rt", cid)] = src
    for cid, src in COMPILE_FLOAT_KEY:
        jobs[("cf", cid)] = src
    for cid, src in COMPILE_TDICT_NONE_KEY:
        jobs[("cn", cid)] = src
    for cid, src in KEEP_LEGAL:
        jobs[("ok", cid)] = src
    for cid, src, _mode, _msg in KEEP_LOUD:
        jobs[("kl", cid)] = src

    def run_one(item):
        key, src = item
        kind, _cid = key
        cpy = _cpython_full(src)
        py = sem._build_and_run(src)
        s1 = sem._selfhosted_and_run(src)
        interp = _interp_full(src) if kind in ("rt", "ok") else None
        return key, {"cpy": cpy, "python": py, "selfhosted": s1, "interp": interp}

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        return dict(ex.map(run_one, jobs.items()))


@pytest.fixture(scope="module")
def asan_built():
    """ASan + plain binaries for the run-time-checked path and the
    unchanged null-receiver control, on both `pyll` and `conv`."""
    ap.ensure_siluc1()
    cells = [
        (cid, src.encode("utf-8"), b"", ap.PLANE_NAMES)
        for cid, src, _rc, _msg in ASAN_CLEAN_CASES
    ] + [("null_receiver_unchanged", NULL_RECEIVER_SRC.encode("utf-8"),
          b"", ap.PLANE_NAMES)]
    built = ap.build_cells(cells)
    yield built
    ap.discard(built)


@pytest.mark.parametrize("cid,src", RUNTIME_BAD_KEY,
                         ids=[c[0] for c in RUNTIME_BAD_KEY])
def test_dynamic_bad_key_runtime_typeerror(plain_results, cid, src):
    res = plain_results[("rt", cid)]
    c_rc, c_out, c_err = res["cpy"]
    assert c_rc != 0 and c_err.startswith("TypeError: "), (
        f"{cid}: expected CPython TypeError, got rc={c_rc} err={c_err!r}"
    )

    py_rc, py_out = res["python"]
    s1_rc, s1_out = res["selfhosted"]
    assert (py_rc, py_out) == (s1_rc, s1_out), (
        f"{cid}: planes differ: python={(py_rc, py_out)!r} "
        f"selfhosted={(s1_rc, s1_out)!r}"
    )
    assert py_rc is not None and py_rc > 0, (
        f"{cid}: expected clean runtime exit, got rc={py_rc} out={py_out!r}"
    )
    prefix, panic = _split_runtime_panic(py_out)
    assert prefix == c_out, f"{cid}: stdout prefix {prefix!r} != CPython {c_out!r}"
    assert panic == c_err, f"{cid}: panic {panic!r} != CPython {c_err!r}"


@pytest.mark.parametrize("cid,src", COMPILE_FLOAT_KEY,
                         ids=[c[0] for c in COMPILE_FLOAT_KEY])
def test_typed_float_key_compile_refusal(plain_results, cid, src):
    res = plain_results[("cf", cid)]
    c_rc, _c_out, c_err = res["cpy"]
    assert c_rc != 0 and c_err.startswith("TypeError: "), c_err
    expected = c_err[len("TypeError: "):]

    msgs = {}
    for plane in PLANES:
        rc, out = res[plane]
        assert rc is None, (
            f"{cid} [{plane}]: expected compile-time refusal, got rc={rc} out={out!r}"
        )
        msgs[plane] = _norm_refusal(out)
        assert msgs[plane] == expected, (
            f"{cid} [{plane}]: refusal {msgs[plane]!r} != CPython {expected!r}"
        )
    assert msgs["python"] == msgs["selfhosted"]


@pytest.mark.parametrize("cid,src", COMPILE_TDICT_NONE_KEY,
                         ids=[c[0] for c in COMPILE_TDICT_NONE_KEY])
def test_typed_str_dict_none_key_compile_refusal(plain_results, cid, src):
    res = plain_results[("cn", cid)]
    for plane in PLANES:
        rc, out = res[plane]
        assert rc is None, (
            f"{cid} [{plane}]: expected compile-time refusal, got rc={rc} out={out!r}"
        )
        assert _norm_refusal(out) == "None cannot be used as str"


@pytest.mark.parametrize("cid,src", KEEP_LEGAL,
                         ids=[c[0] for c in KEEP_LEGAL])
@pytest.mark.parametrize("plane", PLANES)
def test_legal_keys_unchanged(plain_results, cid, src, plane):
    res = plain_results[("ok", cid)]
    c_rc, c_out, c_err = res["cpy"]
    assert c_rc == 0, f"{cid}: CPython failed: {c_err}"
    assert res[plane] == (c_rc, c_out)


@pytest.mark.parametrize("cid,src,mode,expected", KEEP_LOUD,
                         ids=[c[0] for c in KEEP_LOUD])
@pytest.mark.parametrize("plane", PLANES)
def test_already_loud_shapes_preserved(plain_results, cid, src, mode, expected, plane):
    rc, out = plain_results[("kl", cid)][plane]
    if mode == "compile":
        assert rc is None, f"{cid} [{plane}]: expected refusal, got rc={rc} out={out!r}"
        assert _norm_refusal(out) == expected
    else:
        assert rc is not None and rc > 0, (
            f"{cid} [{plane}]: expected runtime panic, got rc={rc} out={out!r}"
        )
        _prefix, panic = _split_runtime_panic(out)
        assert panic == expected


@pytest.mark.parametrize("cid,src", RUNTIME_BAD_KEY,
                         ids=[c[0] for c in RUNTIME_BAD_KEY])
def test_interpreter_matches_cpython_on_bad_keys(plain_results, cid, src):
    res = plain_results[("rt", cid)]
    c_rc, c_out, c_err = res["cpy"]
    i_rc, i_out, i_err = res["interp"]
    assert c_rc != 0 and i_rc != 0, (
        f"{cid}: expected interpreter error, got rc={i_rc} out={i_out!r} err={i_err!r}"
    )
    assert i_out == c_out
    assert c_err.startswith("TypeError: "), c_err
    expected_body = c_err[len("TypeError: "):]
    last_err = (i_err.strip().splitlines() or [""])[-1]
    assert last_err.startswith("Runtime Error: "), (
        f"{cid}: unexpected interpreter err {last_err!r}"
    )
    body = last_err[len("Runtime Error: "):]
    # the interpreter's list-item-assignment check prints the shorter
    # "list indices must be integers"
    assert body == expected_body or (
        expected_body.startswith("list indices must be integers")
        and body == "list indices must be integers"
    ), f"{cid}: interpreter err {body!r} != CPython TypeError {expected_body!r}"


@pytest.mark.parametrize("cid,src,expected_rc,expected_msg", ASAN_CLEAN_CASES,
                         ids=[c[0] for c in ASAN_CLEAN_CASES])
@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_runtime_key_check_is_asan_clean(
    asan_built, cid, src, expected_rc, expected_msg, plane
):
    _work, asan_bin, plain_bin = asan_built[(cid, plane)]
    result = asan_run.run(asan_bin, b"", timeout=120)
    assert result.kind is None, (
        f"{cid} [{plane}]: ASan reported {result.summary}\n{result.stderr[-2000:]}"
    )
    assert result.returncode == expected_rc, (
        f"{cid} [{plane}]: expected rc={expected_rc}, got {result.returncode}\n"
        f"stdout={result.stdout!r}\nstderr={result.stderr[-1000:]}"
    )
    plain = ap.run_plain(plain_bin, b"")
    assert (result.returncode, result.stdout) == plain, (
        f"{cid} [{plane}]: ASan {(result.returncode, result.stdout)!r} "
        f"!= plain {plain!r}"
    )
    if expected_msg is not None:
        _prefix, panic = _split_runtime_panic(result.stdout.decode("utf-8", "replace"))
        assert panic == expected_msg


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_null_receiver_remains_unchanged(asan_built, plane):
    """Reserved open item: pyobj_subscript still loads a null receiver's tag
    first (no null-pointer entry check was added for receivers; only the key
    check is null-aware)."""
    _work, asan_bin, plain_bin = asan_built[("null_receiver_unchanged", plane)]
    result = asan_run.run(asan_bin, b"", timeout=120)
    assert result.kind == "SEGV", (
        f"null receiver [{plane}]: expected SEGV (reserved open item), "
        f"got kind={result.kind!r} rc={result.returncode} out={result.stdout!r}"
    )
    plain_rc, _plain_out = ap.run_plain(plain_bin, b"")
    assert plain_rc < 0, f"null receiver [{plane}]: expected signal exit, got rc={plain_rc}"
