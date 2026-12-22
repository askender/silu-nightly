"""Wave 5: compile-time refusal of the None literal as a dynamic operand.

Using the None literal directly as an operand (`1 in None`, `for x in None`,
`None[0]`, `None[0] = 1`, `None[0] += 1`, `None + 1`, `1 + None`, `None * 2`,
`-None`, `None < 1`, ...) used to compile to a null box handed to a runtime
helper that read its tag word (SIGSEGV / SIGTRAP), or silently answered False
(`None < 1`).

Each site now refuses the `const None` IR node at compile time with CPython's
TypeError message on both typed planes (`silu build` and `siluc1`), while:
- leaving None as a VALUE legal everywhere (assignments, prints, `==`/`!=`,
  `is`/`is not`, membership as an item, dict `.get`, ternaries, truthiness,
  `str`/`repr`/f-strings, return values, arguments, container elements);
- checking the IR node rather than an LLVM null constant, so dead null
  placeholders from `_emit_dyn_attr_read` (`None.foo += 1`, `None.foo + 1`,
  dead-branch `o.missing + 1`) keep their original behavior;
- leaving run-time None (`x = None; x + 1`, `[None][0] + 1`) untouched
  (a separate, deliberate open item).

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

import test_semantics_vs_cpython as sem  # noqa: E402

PLANES = ["python", "selfhosted"]
WORKERS = min(6, (os.cpu_count() or 2) * 2)

_PATH_PREFIX = re.compile(r"^Error building \S+?: ")
_ERR_CLASS = re.compile(r"^[A-Za-z]+Error: ")


from tests import refusal_words  # noqa: E402


def _norm_refusal(msg: str) -> str:
    """Strip plane-specific wrappers (`Error building <path>: ` on pybuild,
    `TypeError: ` from the twin's top-level exception printer) so the message
    body can be compared directly across planes and against CPython."""
    s = _PATH_PREFIX.sub("", (msg or "").strip())
    return refusal_words(_ERR_CLASS.sub("", s).strip())


def _cpython_full(src: str):
    """(rc, stdout, last stderr line) of real CPython."""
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
    """(rc, stdout, stderr) of `silu interpret`."""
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


# ---------------------------------------------------------------------------
# 1. Refusals whose message must match CPython's TypeError text verbatim
# ---------------------------------------------------------------------------
REFUSE_CPYTHON_TEXT = [
    # membership (module & function)
    ("in_int_mod", "print(1 in None)\n"),
    ("in_str_mod", "print('a' in None)\n"),
    ("not_in_int_mod", "print(1 not in None)\n"),
    ("not_in_str_mod", "print('a' not in None)\n"),
    ("in_none_mod", "print(None in None)\n"),
    ("in_int_fn", "def f():\n    return 1 in None\nprint(f())\n"),
    ("in_str_fn", "def f():\n    return 'a' in None\nprint(f())\n"),
    ("in_param_fn", "def f(x: int):\n    return x in None\nprint(f(1))\n"),
    # for-loop (module & function)
    ("for_mod", "for x in None:\n    print(x)\n"),
    ("for_enum_mod", "for i, x in enumerate(None):\n    print(i, x)\n"),
    ("for_fn", "def f():\n    for x in None:\n        print(x)\nf()\n"),
    ("for_enum_fn",
     "def f():\n    for i, x in enumerate(None):\n        print(i, x)\nf()\n"),
    # subscript read / slice / write / aug (module & function)
    ("sub_read_int_mod", "print(None[0])\n"),
    ("sub_read_str_mod", "print(None['a'])\n"),
    ("sub_slice_mod", "print(None[0:1])\n"),
    ("sub_slice_open_mod", "print(None[:])\n"),
    ("sub_write_int_mod", "None[0] = 1\n"),
    ("sub_write_str_mod", "None['a'] = 1\n"),
    ("sub_aug_mod", "None[0] += 1\n"),
    ("sub_read_fn", "def f():\n    return None[0]\nprint(f())\n"),
    ("sub_slice_fn", "def f():\n    return None[0:1]\nprint(f())\n"),
    ("sub_write_fn", "def f():\n    None[0] = 1\nf()\n"),
    ("sub_aug_fn", "def f():\n    None[0] += 1\nf()\n"),
    # unary minus (module & function)
    ("neg_mod", "print(-None)\n"),
    ("neg_fn", "def f():\n    return -None\nprint(f())\n"),
    # binary ops: +, -, *, /, //, %, **, &, |, ^, <<, >> (module & function)
    ("add_lr_mod", "print(None + 1)\n"),
    ("add_rl_mod", "print(1 + None)\n"),
    ("add_nn_mod", "print(None + None)\n"),
    ("add_float_mod", "print(None + 1.5)\n"),
    ("sub_lr_mod", "print(None - 1)\n"),
    ("sub_rl_mod", "print(1 - None)\n"),
    ("mul_lr_mod", "print(None * 2)\n"),
    ("mul_rl_mod", "print(2 * None)\n"),
    ("mul_float_mod", "print(None * 1.5)\n"),
    ("div_lr_mod", "print(None / 1)\n"),
    ("div_rl_mod", "print(1 / None)\n"),
    ("fdiv_lr_mod", "print(None // 1)\n"),
    ("fdiv_rl_mod", "print(1 // None)\n"),
    ("mod_lr_mod", "print(None % 1)\n"),
    ("mod_rl_mod", "print(1 % None)\n"),
    ("pow_lr_mod", "print(None ** 1)\n"),
    ("pow_rl_mod", "print(1 ** None)\n"),
    ("pow_float_mod", "print(None ** 2.0)\n"),
    ("bitand_mod", "print(None & 1)\n"),
    ("bitor_mod", "print(1 | None)\n"),
    ("bitxor_mod", "print(None ^ 1)\n"),
    ("lshift_mod", "print(None << 1)\n"),
    ("rshift_mod", "print(1 >> None)\n"),
    ("add_lr_fn", "def f():\n    return None + 1\nprint(f())\n"),
    ("add_rl_fn", "def f(x: int):\n    return x + None\nprint(f(1))\n"),
    ("add_inferred_param", "def f(x):\n    return x + None\nprint(f(1))\n"),
    ("mul_fn", "def f():\n    return None * 2\nprint(f())\n"),
    ("pow_fn", "def f():\n    return None ** 2\nprint(f())\n"),
    # typed augmented assign + counting idiom (exact CPython wording)
    ("aug_typed_list",
     "xs: list[int] = [1, 2]\nxs[0] += None\nprint(xs)\n"),
    ("aug_typed_dict",
     "d: dict[str, int] = {'a': 1}\nd['a'] += None\nprint(d)\n"),
    ("aug_counting_idiom",
     "d: dict[str, int] = {'a': 1}\nd['a'] = d.get('a', 0) + None\nprint(d)\n"),
    # ordering & chained comparisons (module & function)
    ("lt_lr_mod", "print(None < 1)\n"),
    ("lt_rl_mod", "print(1 < None)\n"),
    ("le_mod", "print(None <= 1)\n"),
    ("gt_mod", "print(None > 1)\n"),
    ("ge_mod", "print(None >= 1)\n"),
    ("lt_float_mod", "print(None < 1.5)\n"),
    ("lt_nn_mod", "print(None < None)\n"),
    ("chain_mid_mod", "print(1 < None < 2)\n"),
    ("chain_end_mod", "print(0 < 1 < None)\n"),
    ("lt_fn", "def f(x: int):\n    return None < x\nprint(f(1))\n"),
    ("lt_inferred_param", "def f(x):\n    return None < x\nprint(f(1))\n"),
    ("chain_fn", "def f():\n    return 1 < None < 2\nprint(f())\n"),
]

# ---------------------------------------------------------------------------
# 2. Refusals where CPython also raises TypeError, with documented Silu
#    wording (dynamic target named 'object' or str-concat None-as-str rule)
# ---------------------------------------------------------------------------
REFUSE_PLANE_TEXT = [
    ("aug_dyn_add",
     "x = 1\nx += None\nprint(x)\n",
     "unsupported operand type(s) for +=: 'object' and 'NoneType'"),
    ("aug_dyn_sub",
     "x = 1\nx -= None\nprint(x)\n",
     "unsupported operand type(s) for -=: 'object' and 'NoneType'"),
    ("aug_dyn_mul",
     "x = 1\nx *= None\nprint(x)\n",
     "unsupported operand type(s) for *=: 'object' and 'NoneType'"),
    ("aug_dyn_list_elem",
     "xs = [1, 2]\nxs[0] += None\nprint(xs)\n",
     "unsupported operand type(s) for +=: 'object' and 'NoneType'"),
    ("aug_str_mul",
     "s: str = 'a'\ns *= None\nprint(s)\n",
     "unsupported operand type(s) for *=: 'str' and 'NoneType'"),
    ("add_str_none",
     "print('a' + None)\n",
     "None cannot be used as str"),
    ("add_none_str",
     "print(None + 'a')\n",
     "None cannot be used as str"),
    ("add_dyn_param",
     "def f(x):\n    return x + None\nprint(f(1), f([2]))\n",
     "unsupported operand type(s) for +: 'object' and 'NoneType'"),
    ("lt_dyn_param",
     "def f(x):\n    return None < x\nprint(f(1), f([2]))\n",
     "'<' not supported between instances of 'NoneType' and 'object'"),
]

# ---------------------------------------------------------------------------
# 3. Still legal: None as a value everywhere + dead-attr non-regression
# ---------------------------------------------------------------------------
STILL_LEGAL = [
    ("assign_and_print", "x = None\nprint(x)\n"),
    ("eq_and_ne",
     "print(None == 1, 1 == None, None == None, "
     "None != 1, 1 != None, None != None)\n"),
    ("identity",
     "x = None\ny = 1\n"
     "print(x is None, x is not None, y is None, y is not None, None is None)\n"),
    ("item_in_list",
     "xs = [1, None, 2]\n"
     "print(None in xs, None not in xs, None in [1, 2])\n"),
    ("dict_get_none",
     "d = {'a': 1}\nprint(d.get('z'), d.get('z') is None, d.get('a') is None)\n"),
    ("ternary_none",
     "c = True\nprint(None if c else 1)\n"
     "c = False\nprint(None if c else 1)\n"),
    ("logic_and_truth",
     "print(not None, None and 1, None or 2, 1 and None, 1 or None)\n"
     "if None:\n    print('bad')\nelse:\n    print('ok')\n"),
    ("str_repr_fstring",
     "print(str(None), repr(None), f'v={None}')\n"),
    ("fn_returns_none",
     "def a():\n    return None\n"
     "def b():\n    return\n"
     "def c():\n    x = 1\n"
     "def d(flag: bool) -> object:\n    if flag:\n        return None\n    return 7\n"
     "print(a(), b(), c(), d(True), d(False))\n"),
    ("fn_arg_and_containers",
     "def check(v):\n    return v is None\n"
     "t = (None, 1)\nxs = [None, 2]\nd = {'k': None}\n"
     "print(check(None), check(1), t, xs, d['k'] is None)\n"),
    ("isinstance_none",
     "print(isinstance(None, int), isinstance(None, str), isinstance(None, list))\n"),
    # Regression guard: dead merge block of _emit_dyn_attr_read returns a
    # null placeholder, NOT a `const None` literal; it must stay legal.
    ("dead_branch_dyn_attr_plus",
     "class A:\n    x: int = 1\n"
     "def f(o):\n    if False:\n        return o.missing + 1\n    return 42\n"
     "print(f(A()))\n"),
]

# Regression guards: None.foo += 1 and None.foo + 1 must still raise
# AttributeError at run time (not compile-time TypeError from a dead null).
ATTR_ERROR_UNCHANGED = [
    ("none_attr_aug", "None.foo += 1\n"),
    ("none_attr_plus", "print(None.foo + 1)\n"),
    ("none_attr_aug_none", "None.foo += None\n"),
]


@pytest.fixture(scope="module")
def compiled_results():
    """Run every test case on CPython, both compiled planes, and interpret
    once in parallel so the module finishes in seconds."""
    sem._ensure_siluc1()
    all_cases = {}
    for cid, src in REFUSE_CPYTHON_TEXT:
        all_cases[("refuse_cpy", cid)] = src
    for cid, src, _msg in REFUSE_PLANE_TEXT:
        all_cases[("refuse_plane", cid)] = src
    for cid, src in STILL_LEGAL:
        all_cases[("legal", cid)] = src
    for cid, src in ATTR_ERROR_UNCHANGED:
        all_cases[("attr", cid)] = src

    def run_one(item):
        key, src = item
        kind, _cid = key
        cpy = _cpython_full(src)
        py = sem._build_and_run(src)
        s1 = sem._selfhosted_and_run(src)
        interp = _interp_full(src) if kind in ("refuse_cpy", "refuse_plane") else None
        return key, {"cpy": cpy, "python": py, "selfhosted": s1, "interp": interp}

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        return dict(ex.map(run_one, all_cases.items()))


@pytest.mark.parametrize("cid,src", REFUSE_CPYTHON_TEXT,
                         ids=[c[0] for c in REFUSE_CPYTHON_TEXT])
def test_refuse_matches_cpython_message(compiled_results, cid, src):
    res = compiled_results[("refuse_cpy", cid)]
    c_rc, _c_out, c_err = res["cpy"]
    assert c_rc != 0 and c_err.startswith("TypeError: "), (
        f"{cid}: expected CPython TypeError, got rc={c_rc} err={c_err!r}"
    )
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


@pytest.mark.parametrize("cid,src,expected", REFUSE_PLANE_TEXT,
                         ids=[c[0] for c in REFUSE_PLANE_TEXT])
def test_refuse_plane_wording_consistent(compiled_results, cid, src, expected):
    res = compiled_results[("refuse_plane", cid)]
    c_rc, _c_out, c_err = res["cpy"]
    assert c_rc != 0 and c_err.startswith("TypeError: "), (
        f"{cid}: expected CPython TypeError, got rc={c_rc} err={c_err!r}"
    )
    for plane in PLANES:
        rc, out = res[plane]
        assert rc is None, (
            f"{cid} [{plane}]: expected compile-time refusal, got rc={rc} out={out!r}"
        )
        got = _norm_refusal(out)
        assert got == expected, (
            f"{cid} [{plane}]: refusal {got!r} != {expected!r}"
        )


@pytest.mark.parametrize("cid,src", STILL_LEGAL,
                         ids=[c[0] for c in STILL_LEGAL])
@pytest.mark.parametrize("plane", PLANES)
def test_none_as_value_stays_legal(compiled_results, cid, src, plane):
    res = compiled_results[("legal", cid)]
    c_rc, c_out, c_err = res["cpy"]
    assert c_rc == 0, f"{cid}: CPython failed: {c_err}"
    rc, out = res[plane]
    assert (rc, out) == (c_rc, c_out), (
        f"{cid} [{plane}]: got ({rc}, {out!r}), expected ({c_rc}, {c_out!r})"
    )


@pytest.mark.parametrize("cid,src", ATTR_ERROR_UNCHANGED,
                         ids=[c[0] for c in ATTR_ERROR_UNCHANGED])
@pytest.mark.parametrize("plane", PLANES)
def test_none_attr_keeps_runtime_attribute_error(compiled_results, cid, src, plane):
    res = compiled_results[("attr", cid)]
    c_rc, _c_out, c_err = res["cpy"]
    assert c_rc != 0 and c_err.startswith("AttributeError: "), c_err
    rc, out = res[plane]
    assert rc is not None and rc > 0, (
        f"{cid} [{plane}]: expected runtime AttributeError, got rc={rc} out={out!r}"
    )
    last = out.strip().splitlines()[-1]
    assert re.sub(r" \(line \d+\)$", "", last) == c_err


@pytest.mark.parametrize(
    "kind,cid",
    [("refuse_cpy", c[0]) for c in REFUSE_CPYTHON_TEXT]
    + [("refuse_plane", c[0]) for c in REFUSE_PLANE_TEXT],
    ids=[c[0] for c in REFUSE_CPYTHON_TEXT] + [c[0] for c in REFUSE_PLANE_TEXT],
)
def test_interpreter_matches_cpython_on_refused_shapes(compiled_results, kind, cid):
    res = compiled_results[(kind, cid)]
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
    # the interpreter evaluates `x op= y` via the binary operator `op`, so
    # its message names `+` where CPython names `+=`
    alt_body = re.sub(r"for ([+\-*/%&|^]|//|<<|>>)=:", r"for \1:", expected_body)
    assert body in (expected_body, alt_body), (
        f"{cid}: interpreter err {body!r} != CPython TypeError {expected_body!r}"
    )
