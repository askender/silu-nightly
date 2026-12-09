"""Wave 8: overwriting the value of an existing key of a dynamic dict
rehashed the table.

`for k in d: d[k] = d[k] * 10` - the most ordinary way to update a dict -
died with `RuntimeError: dictionary modified during iteration` on both
converter planes whenever the dict had 2, 5, 10, 21, 42, ... entries:
the sizes at which a table stands right after a growth. CPython, the
reference interpreter and the C backend answer the updated dict.

The load check of `dict_set` ran BEFORE its probe. `(used + 1) * 3 >
cap * 2` holds for a table at the threshold whatever the key is, so a
store that only replaced the value of an existing key called
`dict_rehash`, which builds a new entries array - and the loop's
watchdog (`pyobj_dict_watch`) rightly takes a moved entries array as a
modification. The check now runs on the miss of the probe alone: an
INSERT grows the table before it places the new key, as it always did
(a table must never become full, or the next read-side probe would
circle), an overwrite leaves the entries where they are. The size guard
itself is untouched: a key inserted or deleted under a loop over the
dict still stops the loop.

Expected values come from real CPython at test time.
"""

import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

import pytest

from tests import asan_programs as ap
from tests import test_semantics_vs_cpython as sem

asan_run = ap.asan_run

PLANES = ["python", "selfhosted"]
WORKERS = min(6, (os.cpu_count() or 2) * 2)


def _sized(n):
    """A dict of n keys, every value overwritten under a loop over the
    dict itself."""
    return (
        "d = {}\n"
        f"for i in range({n}):\n"
        '    d["k" + str(i)] = i\n'
        "for k in d:\n"
        "    d[k] = d[k] * 10\n"
        f'print(len(d), d["k0"], d["k{n - 1}"])\n'
    )


# 1..24 and the first sizes past the following growths (a table of
# capacity 2**k stands at the threshold once it holds 2**k / 3 * 2 - 1
# live entries)
SIZES = list(range(1, 25)) + [31, 32, 33, 42, 85, 170, 341]

MATCH_CPYTHON = [(f"size_{n}", _sized(n)) for n in SIZES] + [
    ("literal_two",
     'd = {"a": 1, "b": 2}\nfor k in d:\n    d[k] = d[k] * 10\nprint(d)\n'),
    ("literal_five",
     'd = {"a": 1, "b": 2, "c": 3, "d": 4, "e": 5}\n'
     "for k in d:\n    d[k] = d[k] * 10\nprint(d)\n"),
    ("int_keys_aug",
     "d = {1: 1, 2: 2}\nfor k in d:\n    d[k] += 5\nprint(d)\n"),
    ("str_values",
     'd = {"a": "x", "b": "y"}\nfor k in d:\n    d[k] = d[k] + "!"\nprint(d)\n'),
    ("constant_store",
     'd = {"a": 1, "b": 2}\nfor k in d:\n    d[k] = 0\nprint(d)\n'),
    ("another_key_of_the_same_dict",
     'd = {"a": 1, "b": 2}\nfor k in d:\n    d["a"] = d["b"]\nprint(d)\n'),
    ("through_a_function",
     "def bump(d):\n    for k in d:\n        d[k] = d[k] * 2\n    return d\n"
     'print(bump({"x": 1, "y": 2}))\n'),
    ("snapshot_loop",
     'd = {"a": 1, "b": 2}\nfor k in list(d):\n    d[k] = d[k] * 10\nprint(d)\n'),
    ("two_rounds",
     'd = {"a": 1, "b": 2}\nfor k in d:\n    d[k] = d[k] + 1\n'
     "for k in d:\n    d[k] = str(d[k])\nprint(d)\n"),
    ("deleted_then_overwritten",
     "d = {}\nfor i in range(10):\n    d[i] = i\n"
     "for i in range(7):\n    del d[i]\n"
     "for k in d:\n    d[k] = k * 3\nprint(d)\n"),
    ("overwritten_then_inserted",
     "d = {}\nfor i in range(2):\n    d[i] = i\n"
     'for k in d:\n    d[k] = k + 100\nd[-1] = "new"\nd[-2] = "newer"\n'
     "print(d, len(d))\n"),
    ("update_an_existing_key",
     'd = {"a": 1, "b": 2}\nd.update({"a": 9})\nprint(d)\n'),
    ("setdefault_an_existing_key",
     'd = {"a": 1, "b": 2}\nprint(d.setdefault("a", 99), d)\n'),
    ("setdefault_a_new_key",
     'd = {"a": 1, "b": 2}\nprint(d.setdefault("z", 26), d)\n'),
    ("nested_values",
     'd = {"a": [1, 2], "b": [3, 4]}\n'
     "for k in d:\n    d[k] = d[k] + [len(k)]\nprint(d)\n"),
    ("built_by_a_comprehension",
     'ks = ["a", "b"]\nd = {k: 0 for k in ks}\n'
     "for k in d:\n    d[k] = d[k] + 1\nprint(d)\n"),
    ("growth_still_works",
     "d = {}\nfor i in range(300):\n    d[i] = i * i\n"
     "for k in d:\n    d[k] = d[k] + 1\n"
     "print(len(d), d[0], d[299], list(d) == list(range(300)))\n"),
]

# the guard itself: the dict changes SIZE under a loop over it
GUARDED = [
    ("insert_under_the_loop",
     'd = {"a": 1, "b": 2}\nfor k in d:\n    d[k + "!"] = 1\nprint(len(d))\n',
     "RuntimeError: dictionary changed size during iteration"),
    ("delete_under_the_loop",
     'd = {"a": 1, "b": 2}\nfor k in d:\n    del d[k]\nprint(len(d))\n',
     "RuntimeError: dictionary changed size during iteration"),
]

ASAN_CASES = [
    ("asan_size_2", _sized(2)),
    ("asan_size_5", _sized(5)),
    ("asan_size_10", _sized(10)),
    ("asan_deleted_then_overwritten",
     "d = {}\nfor i in range(10):\n    d[i] = i\n"
     "for i in range(7):\n    del d[i]\n"
     "for k in d:\n    d[k] = k * 3\nprint(d)\n"),
    ("asan_overwritten_then_inserted",
     "d = {}\nfor i in range(2):\n    d[i] = i\n"
     'for k in d:\n    d[k] = k + 100\nd[-1] = "new"\nd[-2] = "newer"\n'
     "print(d, len(d))\n"),
]

_LINE_SUFFIX = re.compile(r" \(line \d+\)$")


def _cpython(src):
    """(rc, stdout, last stderr line) of the reference, at test time."""
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "p.py")
        with open(path, "w", encoding="utf-8") as h:
            h.write(src)
        r = subprocess.run([sys.executable, "-I", path],
                           capture_output=True, text=True, timeout=60)
    lines = [ln for ln in r.stderr.strip().splitlines() if ln.strip()]
    return r.returncode, r.stdout, lines[-1] if lines else ""


def _split_runtime_panic(out):
    """Silu stdout as (what was printed before the panic, the panic line
    without the source-line suffix)."""
    lines = out.splitlines(keepends=True)
    if not lines:
        return "", ""
    return "".join(lines[:-1]), _LINE_SUFFIX.sub("", lines[-1].strip())


@pytest.fixture(scope="module")
def plain_results():
    """CPython and both compiled planes for every non-ASan program, and
    CPython for the ASan programs."""
    sem._ensure_siluc1()
    jobs = {}
    for cid, src in MATCH_CPYTHON:
        jobs[("ok", cid)] = src
    for cid, src, _message in GUARDED:
        jobs[("guarded", cid)] = src
    for cid, src in ASAN_CASES:
        jobs[("asan", cid)] = src

    def run_one(item):
        key, src = item
        return key, {"cpy": _cpython(src),
                     "python": sem._build_and_run(src),
                     "selfhosted": sem._selfhosted_and_run(src)}

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        return dict(ex.map(run_one, jobs.items()))


@pytest.mark.parametrize("cid,src", MATCH_CPYTHON,
                         ids=[c[0] for c in MATCH_CPYTHON])
@pytest.mark.parametrize("plane", PLANES)
def test_values_match_cpython(plain_results, cid, src, plane):
    res = plain_results[("ok", cid)]
    c_rc, c_out, c_err = res["cpy"]
    assert c_rc == 0, f"{cid}: CPython failed: {c_err}"
    assert res[plane] == (0, c_out), (
        f"{cid} [{plane}]: {res[plane]!r} != CPython {(0, c_out)!r}")


@pytest.mark.parametrize("cid,src,message", GUARDED,
                         ids=[c[0] for c in GUARDED])
def test_a_size_change_under_the_loop_still_stops_it(plain_results, cid,
                                                     src, message):
    res = plain_results[("guarded", cid)]
    c_rc, c_out, c_err = res["cpy"]
    assert c_rc != 0 and c_err == message, (
        f"{cid}: expected CPython {message!r}, got rc={c_rc} err={c_err!r}")
    for plane in PLANES:
        rc, out = res[plane]
        assert rc is not None and rc > 0, (
            f"{cid} [{plane}]: expected a loud run-time error, got rc={rc} "
            f"out={out!r}")
        prefix, panic = _split_runtime_panic(out)
        assert panic == message, f"{cid} [{plane}]: {panic!r} != {message!r}"
        assert prefix == c_out, (
            f"{cid} [{plane}]: stdout before the error {prefix!r} != "
            f"CPython {c_out!r}")


# ---------------------------------------------------------------------------
# The shape of the fix, in the runtime both planes emit
# ---------------------------------------------------------------------------
def _dict_set_text(ll):
    m = re.search(r'^define void @"dict_set"\(.*?\n\}\n', ll, re.S | re.M)
    assert m, "dict_set not found in the module"
    return m.group(0)


def _block(body, label):
    """The instructions of one basic block: from its label line to the
    next label or the closing brace (a block prints as `probe:`)."""
    lines = body.splitlines()
    start = None
    for i, ln in enumerate(lines):
        if ln.endswith(":") and ln[:-1] in (label, '%%"%s"' % label):
            start = i + 1
            break
    assert start is not None, f"block {label} not found in dict_set"
    end = start
    while end < len(lines) and not (
            lines[end].endswith(":") or lines[end] == "}"):
        end += 1
    return "\n".join(lines[start:end])


@pytest.fixture(scope="module")
def dict_set_text():
    src = b'd = {"a": 1}\nd["a"] = 2\nd["b"] = 3\n'
    return {plane: _dict_set_text(ap.plane_ll(plane, src))
            for plane in ap.PLANE_NAMES}


def test_both_planes_emit_the_same_dict_set(dict_set_text):
    assert dict_set_text["conv"] == dict_set_text["pyll"]


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_the_load_check_follows_a_miss_of_the_probe(dict_set_text, plane):
    """The probe comes first; only its miss reaches the load test, and
    only that test reaches the rehash. A hit goes straight to the
    replace block, which stores the value and returns."""
    body = dict_set_text[plane]
    probe = _block(body, "probe")
    assert 'call i64 @"dict_find_probe"' in probe
    assert re.search(
        r'^\s*br i1 %"\.\d+", label %"replace", label %"load_check"$',
        probe.strip(), re.M)
    replace = _block(body, "replace")
    assert replace.count("store ") == 1
    assert "ret void" in replace and "dict_rehash" not in replace
    load = _block(body, "load_check")
    assert re.search(
        r'^\s*br i1 %"\.\d+", label %"do_rehash", label %"insert"$',
        load.strip(), re.M)
    assert 'call void @"dict_rehash"' in _block(body, "do_rehash")


# ---------------------------------------------------------------------------
# Real ASan on both planes
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def asan_control():
    """The proof that this toolchain really reports an over-read."""
    kind = asan_run.control()
    assert kind == "heap-buffer-overflow", (
        f"a silent sanitizer is worse than none: the control over-read "
        f"answered {kind!r}")


@pytest.fixture(scope="module")
def asan_built(asan_control):
    ap.ensure_siluc1()
    cells = [(cid, src.encode("utf-8"), b"", ap.PLANE_NAMES)
             for cid, src in ASAN_CASES]
    built = ap.build_cells(cells)
    yield built
    ap.discard(built)


@pytest.mark.parametrize("cid,src", ASAN_CASES, ids=[c[0] for c in ASAN_CASES])
@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_checked_paths_are_asan_clean(asan_built, plain_results, cid, src,
                                      plane):
    _work, asan_bin, plain_bin = asan_built[(cid, plane)]
    c_rc, c_out, c_err = plain_results[("asan", cid)]["cpy"]
    assert c_rc == 0, f"{cid}: CPython failed: {c_err}"
    result = asan_run.run(asan_bin, b"", timeout=120)
    assert result.kind is None, (
        f"{cid} [{plane}]: ASan reported {result.summary}\n"
        f"{result.stderr[-2000:]}")
    plain = ap.run_plain(plain_bin, b"")
    assert (result.returncode, result.stdout) == plain, (
        f"{cid} [{plane}]: ASan {(result.returncode, result.stdout)!r} "
        f"!= plain {plain!r}")
    assert (result.returncode, result.stdout.decode("utf-8", "replace")) == (
        0, c_out), f"{cid} [{plane}]"
