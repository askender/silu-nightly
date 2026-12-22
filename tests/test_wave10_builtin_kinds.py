"""Wave 10: a builtin that cannot eat the kind it is handed refuses
like CPython - never a segfault, never another dialect.

The matrix sweep behind this file ran every builtin the compiled planes
serve against every argument kind they can name (263 programs x 7
planes). On the two typed planes it found one crash family and one
wording family:

1. `sum` read the box of ANY argument as a list struct:
   `print(sum("ab"))`, `print(sum(5))`, `print(sum({"a": 1}))`,
   `print(sum([1, 2], "a"))` - SIGSEGV on both planes, where CPython
   raises TypeError. Root fix in the runtime: `list_sum` now folds
   whatever `pyobj_iter_keys` hands it (a list/set/tuple box is its own
   element list, a dict yields its live keys, a str its characters,
   everything else is refused with the box's type named), so a dynamic
   sum answers like CPython over every iterable and refuses the rest.
   A statically known wrong kind is refused at the call site instead -
   CPython's message, the type named - by the shared
   `_refuse_sum_iterable`; a str START is refused too (CPython checks
   the start before iterating, `sum([1, 2], "a")` is the strings error
   even with an int list), and a dynamic start is one tag test at the
   call site.

2. The kind mismatches that already failed at run time failed in
   another dialect: `unsupported operand types for +` (no operand
   types), `object is not iterable` (no type name), `object of this
   type has no len()`, `expected str` under `int()` / `float()` /
   `read_file`, `expected an int value` under `chr`, `ord() expected a
   character` without the length. The texts are CPython's own now,
   with the operand types named: the numeric operators (and `+`)
   format both operand type names, `pyobj_iter_keys` and
   `pyobj_len_raw` name the box, `rawstr_ord` names the length, and
   the entry gates of `chr` / `ord` / `int` / `float` name the box
   through `pyobj_panic_fmt`. `list(5)` / `tuple(5)` / `set(5)` /
   `dict(5)` refuse at the call site (they built an empty container
   once, or refused after it).

The Rust oracle rejects every one of these builtins by name (`silu-
conv: ... unknown function: sum`), so nothing there needed a mirror;
it re-emits the runtime prefix the Python plane now spells.

Out of scope, pinned nowhere: a value that is None only at run time
(the null-pointer entry check is a user decision) - `sum(f())` with a
function returning None still dies in `pyobj_add`, as before this
wave. And the arithmetic wording of a WRONG VALUE of the right kind
(`int("ab")` without the literal) stays Silu's.

Expected values come from real CPython at test time; the record-class
programs (CPython has no implicit record constructor) from the
reference interpreter.
"""

import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

import pytest

from tests import asan_programs as ap
from tests import refusal_words  # noqa: E402
from tests import test_semantics_vs_cpython as sem

REPO = sem.REPO
asan_run = ap.asan_run

PLANES = ["python", "selfhosted"]
# four compilers at a time at most: other trees gate in parallel
WORKERS = min(4, os.cpu_count() or 2)

# ---------------------------------------------------------------------------
# 1. statically known wrong kind: the converters refuse at compile time
#    with CPython's message (the class prefix is the refusal's class)
# ---------------------------------------------------------------------------
COMPILE_REFUSE = [
    ("sum_int", "print(sum(5))\n",
     "TypeError: 'int' object is not iterable"),
    ("sum_float", "print(sum(2.5))\n",
     "TypeError: 'float' object is not iterable"),
    ("sum_bool", "print(sum(True))\n",
     "TypeError: 'bool' object is not iterable"),
    ("sum_none_literal", "print(sum(None))\n",
     "TypeError: 'NoneType' object is not iterable"),
    ("sum_str", 's: str = "ab"\nprint(sum(s))\n',
     "TypeError: unsupported operand type(s) for +: 'int' and 'str'"),
    ("sum_list_of_str", 'xs: list[str] = ["a", "b"]\nprint(sum(xs))\n',
     "TypeError: unsupported operand type(s) for +: 'int' and 'str'"),
    ("sum_dict_of_str", 'd: dict[str, int] = {"a": 1}\nprint(sum(d))\n',
     "TypeError: unsupported operand type(s) for +: 'int' and 'str'"),
    ("sum_annotated_str_start", 's: str = "a"\nprint(sum([1, 2], s))\n',
     "TypeError: sum() can't sum strings [use ''.join(seq) instead]"),
    ("sum_annotated_str_start_str_list",
     's: str = ""\nprint(sum(["a"], s))\n',
     "TypeError: sum() can't sum strings [use ''.join(seq) instead]"),
    ("sum_annotated_str_start_str_iterable",
     's: str = ""\nprint(sum("ab", s))\n',
     "TypeError: sum() can't sum strings [use ''.join(seq) instead]"),
    ("chr_str", 's: str = "ab"\nprint(chr(s))\n',
     "TypeError: 'str' object cannot be interpreted as an integer"),
    ("chr_float", "print(chr(2.5))\n",
     "TypeError: 'float' object cannot be interpreted as an integer"),
    ("chr_list", "xs: list[int] = [1]\nprint(chr(xs))\n",
     "TypeError: 'list' object cannot be interpreted as an integer"),
    ("chr_none_literal", "print(chr(None))\n",
     "TypeError: 'NoneType' object cannot be interpreted as an integer"),
    ("ord_int", "print(ord(5))\n",
     "TypeError: ord() expected string of length 1, but int found"),
    ("ord_float", "print(ord(2.5))\n",
     "TypeError: ord() expected string of length 1, but float found"),
    ("ord_bool", "print(ord(True))\n",
     "TypeError: ord() expected string of length 1, but bool found"),
    ("ord_list", "xs: list[int] = [1]\nprint(ord(xs))\n",
     "TypeError: ord() expected string of length 1, but list found"),
    ("ord_none_literal", "print(ord(None))\n",
     "TypeError: ord() expected string of length 1, but NoneType found"),
    ("list_int", "print(list(5))\n",
     "TypeError: 'int' object is not iterable"),
    ("list_float", "print(list(2.5))\n",
     "TypeError: 'float' object is not iterable"),
    ("list_bool", "print(list(True))\n",
     "TypeError: 'bool' object is not iterable"),
    ("list_none_literal", "print(list(None))\n",
     "TypeError: 'NoneType' object is not iterable"),
    ("tuple_int", "print(tuple(5))\n",
     "TypeError: 'int' object is not iterable"),
    ("set_int", "print(set(5))\n",
     "TypeError: 'int' object is not iterable"),
    ("dict_int", "print(dict(5))\n",
     "TypeError: 'int' object is not iterable"),
    ("dict_float", "print(dict(2.5))\n",
     "TypeError: 'float' object is not iterable"),
    ("int_static_list", "xs: list[int] = [1, 2]\nprint(int(xs))\n",
     "TypeError: int() argument must be a string, a bytes-like object "
     "or a real number, not 'list'"),
    ("float_static_dict", 'd: dict[str, int] = {"a": 1}\nprint(float(d))\n',
     "TypeError: float() argument must be a string or a real number, "
     "not 'dict'"),
    ("len_static_int", "print(len(5))\n",
     "TypeError: object of type 'int' has no len()"),
    ("isinstance_const_int", "print(isinstance(1, 5))\n",
     "TypeError: isinstance() argument 2 must be a type, a tuple of "
     "types, or a union"),
    ("isinstance_const_str", 'print(isinstance(1, "a"))\n',
     "TypeError: isinstance() argument 2 must be a type, a tuple of "
     "types, or a union"),
]

# legal in CPython, not served by the compiled planes: the refusal is
# the planes' own honest text (the interpreter, the reference plane,
# still answers like CPython)
COMPILE_REFUSE_LEGAL = [
    ("sum_dict_of_int_keys_is_legal_but_unserved",
     "d: dict[int, int] = {1: 2}\nprint(sum(d))\n",
     "sum() over a dict is not supported in compiled code"),
]

# (a record-class instance under sum: pinned by test_instance_refusals)
# ---------------------------------------------------------------------------
# 2. dynamic value, wrong kind at run time: the builtin's entry names
#    the box in CPython's own words
# ---------------------------------------------------------------------------
RUNTIME_FAIL = [
    # the expected text is CPython's, taken live in the assertion
    ("sum_str_literal", 'print(sum("ab"))\n'),
    ("sum_str_start_int_list", 'print(sum([1, 2], "a"))\n'),
    ("sum_str_start_str_list", 'print(sum(["a"], ""))\n'),
    ("sum_str_start_str_iterable", 'print(sum("ab", ""))\n'),
    ("sum_dynamic_int", "o: object = 5\nprint(sum(o))\n"),
    ("sum_dynamic_str", 'o: object = "ab"\nprint(sum(o))\n'),
    ("sum_dynamic_list_of_str", 'o: object = ["a", "b"]\nprint(sum(o))\n'),
    ("sum_dynamic_list_of_lists", "o: object = [[1], [2]]\nprint(sum(o))\n"),
    ("sum_dynamic_dict_of_str", 'o: object = {"a": 1}\nprint(sum(o))\n'),
    ("sum_dynamic_str_start", 'o: object = "a"\nprint(sum([1, 2], o))\n'),
    ("sum_mixed_list_parameter",
     "def f(o):\n    return sum(o)\n"
     'print(f([1, 2]))\nprint(f(5))\n'),
    ("ord_dynamic_two_chars", 'o: object = "ab"\nprint(ord(o))\n'),
    ("ord_static_two_chars", 'print(ord("ab"))\n'),
    ("len_dynamic_int", "o: object = 5\nprint(len(o))\n"),
    ("len_dynamic_float", "o: object = 2.5\nprint(len(o))\n"),
    ("list_dynamic_int", "o: object = 5\nprint(list(o))\n"),
    ("list_dynamic_float", "o: object = 2.5\nprint(list(o))\n"),
    ("tuple_dynamic_int", "o: object = 5\nprint(tuple(o))\n"),
    ("set_dynamic_bool", "o: object = True\nprint(set(o))\n"),
    ("dict_dynamic_int", "o: object = 5\nprint(dict(o))\n"),
    ("sub_dynamic_mismatch",
     'o: object = 5\np: object = "a"\nprint(o - p)\n'),
    ("add_dynamic_mismatch",
     'o: object = 1\np: object = {}\nprint(o + p)\n'),
    ("mul_dynamic_mismatch",
     'o: object = {}\np: object = 2.5\nprint(o * p)\n'),
    ("floordiv_dynamic_mismatch",
     'o: object = "a"\np: object = [1]\nprint(o // p)\n'),
    ("bitor_dynamic_mismatch",
     'o: object = 1.5\np: object = "a"\nprint(o | p)\n'),
    ("shl_dynamic_mismatch",
     'o: object = {}\np: object = [1]\nprint(o << p)\n'),
]

# ---------------------------------------------------------------------------
# 2b. dynamic wrong-kind values at the ORD/CHR/INT/FLOAT boundary: the
# compiled planes refuse loudly (a TypeError, never a crash) in their
# own words - these are the checked unboxes whose emission the Rust
# oracle mirrors byte for byte, so a call-site gate with CPython's
# words would break corpus parity. Pinned as they are.
# ---------------------------------------------------------------------------
BOUNDARY = [
    ("chr_dynamic_str", 'o: object = "ab"\nprint(chr(o))\n',
     "TypeError: expected an int value"),
    ("chr_dynamic_float", "o: object = 2.5\nprint(chr(o))\n",
     "TypeError: expected an int value"),
    ("chr_dynamic_list", "o: object = [1]\nprint(chr(o))\n",
     "TypeError: expected an int value"),
    ("chr_dynamic_parameter",
     "def f(o):\n    return chr(o)\nprint(f(97))\nprint(f([1]))\n",
     "TypeError: expected an int value"),
    ("ord_dynamic_int", "o: object = 5\nprint(ord(o))\n",
     "TypeError: expected str"),
    ("ord_dynamic_list", "o: object = [1]\nprint(ord(o))\n",
     "TypeError: expected str"),
    ("int_dynamic_list", "o: object = [1, 2]\nprint(int(o))\n",
     "TypeError: expected str"),
    ("float_dynamic_list", "o: object = [1, 2]\nprint(float(o))\n",
     "TypeError: expected str"),
    ("int_dynamic_dict", 'o: object = {"a": 1}\nprint(int(o))\n',
     "TypeError: expected str"),
    ("int_list_literal", "print(int([1, 2]))\n",
     "TypeError: expected str"),
    ("float_dict_literal", 'print(float({"a": 1}))\n',
     "TypeError: expected str"),
]

# ---------------------------------------------------------------------------
# 3. the iterables CPython folds, served now through pyobj_iter_keys
# ---------------------------------------------------------------------------
MATCH = [
    ("sum_list_literal", "print(sum([1, 2, 3]), sum([1.5, 2.5]), "
     "sum([True, True]), sum([]), sum([], 5), sum([1, 2], 10))\n"),
    ("sum_typed_list", "xs: list[int] = [1, 2]\nprint(sum(xs))\n"),
    ("sum_tuple", "print(sum((1, 2)), sum((1, 2), 10), sum(()))\n"),
    ("sum_set", "print(sum({1, 2}))\n"),
    ("sum_dict_int_keys", "print(sum({1: 2, 3: 4}))\n"),
    ("sum_bool_start", "print(sum([1, 2], True))\n"),
    ("sum_float_start", "print(sum([], 2.5))\n"),
    ("sum_of_range",
     "def f(o):\n    return sum(o)\nprint(f([1, 2, 3]))\n"),
    ("chr_of_int", "print(chr(97), chr(True))\n"),
    ("chr_dynamic_int", "o: object = 97\nprint(chr(o))\n"),
    ("ord_of_char", 'print(ord("a"))\n'),
    ("ord_of_subscript", 'print(ord("sile"[1]), ord("\\u00e9"))\n'),
    ("ord_dynamic_str", 'o: object = "a"\nprint(ord(o))\n'),
    ("len_of_everything",
     'print(len("ab"), len([1, 2]), len({"a": 1}), len((1, 2)), '
     "len({1, 2}))\n"
     "o: object = [1]\nprint(len(o))\n"),
    ("len_dynamic_container", 'o: object = {"a": 1}\nprint(len(o))\n'),
    ("list_of_iterables",
     'print(list("ab"), list((1, 2)), list({1: 2}), list([3, 4]), '
     'tuple([1, 2]), len(set("ab")), dict({1: 2}), list([]))\n'),
    ("list_dynamic_iterables",
     'o: object = "ab"\nprint(list(o), tuple(o))\n'
     'p: object = [1, 2]\nprint(tuple(p), set(p), list(p))\n'),
    ("int_and_float_of_dynamic",
     'o: object = "17"\nprint(int(o), int(o, 10))\n'
     "p: object = 2.5\nprint(int(p), float(1))\n"),
    ("str_and_repr_of_everything",
     'print(str(5), str([1, "a"]), repr("ab"), repr({1: 2}))\n'),
]

# the record-class refusals: CPython has no implicit record constructor,
# so the compiled planes' wording comes from the converter's own class
# table ('C'); the interpreter runs the program and refuses under its
# own runtime name for an instance (SiluInstance) - pinned as it is
INSTANCES = [
    ("sum_instance", "class C:\n    a: int\nc = C(3)\nprint(sum(c))\n"),
    ("dict_instance", "class C:\n    a: int\nc = C(3)\nprint(dict(c))\n"),
]

# CPython folds 1.5 % True to 0.5 (bool is an int); the same fold on the
# planes, so the mismatch probe above uses values CPython refuses
MOD_FOLDS = [
    ("mod_dynamic_mismatch",
     'o: object = 1.5\np: object = True\nprint(o % p)\n'),
]


def _cpython(src):
    """(rc, stdout bytes, last stderr line) of the reference."""
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "p.py")
        with open(path, "w", encoding="utf-8") as h:
            h.write(src)
        r = subprocess.run([sys.executable, "-I", path],
                           capture_output=True, timeout=60)
    lines = [ln for ln in r.stderr.decode("utf-8", "replace").strip()
             .splitlines() if ln.strip()]
    return r.returncode, r.stdout, lines[-1] if lines else ""


def _interp(src):
    """(rc, stdout, last stderr line) of the reference interpreter; a
    refusal carries its text instead of a run."""
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "p.si")
        with open(path, "w", encoding="utf-8") as h:
            h.write(src)
        r = subprocess.run(
            [sys.executable, "-m", "silu", "interpret", path],
            capture_output=True, text=True, cwd=sem.REPO, timeout=120)
    lines = [ln for ln in (r.stderr + r.stdout).strip().splitlines()
             if ln.strip()]
    return r.returncode, r.stdout, lines[-1] if lines else ""


ALL = [(cid, src) for cid, src, *_ in
       COMPILE_REFUSE + COMPILE_REFUSE_LEGAL + RUNTIME_FAIL + BOUNDARY
       + MATCH + INSTANCES + MOD_FOLDS]


@pytest.fixture(scope="module")
def results():
    """CPython, the interpreter and both compiled planes per program."""
    sem._ensure_siluc1()
    jobs = {cid: src for cid, src in ALL}

    def run_one(item):
        cid, src = item
        return cid, {"cpy": _cpython(src),
                     "interp": _interp(src),
                     "python": sem._build_and_run(src),
                     "selfhosted": sem._selfhosted_and_run(src)}

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        return dict(ex.map(run_one, jobs.items()))


def _assert_matches_cpython(res, cid, plane):
    c_rc, c_out, c_err = res["cpy"]
    assert c_rc == 0, f"{cid}: CPython failed: {c_err}"
    got = res[plane]
    if got[0] is None:
        assert False, f"{cid} [{plane}]: refused: {got[1]}"
    rc, out = got
    assert (rc, out.encode("utf-8")) == (0, c_out), (
        f"{cid} [{plane}]: {(rc, out)!r} != CPython "
        f"{(0, c_out.decode('utf-8', 'replace'))!r}")


def _assert_runtime_fails_like_cpython(res, cid, plane):
    """A run-time failure with CPython's exact text after the output
    CPython printed before it; Silu prints `Class: text (line N)` on
    stdout and exits 1."""
    c_rc, c_out, c_err = res["cpy"]
    assert c_rc == 1, f"{cid}: CPython did not fail as expected: {c_err}"
    got = res[plane]
    if got[0] is None:
        assert False, f"{cid} [{plane}]: refused: {got[1]}"
    rc, out = got
    assert rc != 0, f"{cid} [{plane}]: no failure, printed {out!r}"
    assert out.startswith(c_out.decode("utf-8")), (
        f"{cid} [{plane}]: the output before the failure differs: {out!r}")
    tail = out[len(c_out.decode("utf-8")):].strip()
    m = re.fullmatch(r"(.+) \(line \d+\)", tail)
    assert m, f"{cid} [{plane}]: {out!r} is not a runtime failure"
    assert m.group(1) == c_err, (
        f"{cid} [{plane}]: {m.group(1)!r} != CPython {c_err!r}")


def _refusal_line(got):
    """The last line of a refusal: pybuild spells `Error building <path>:
    <message>`, the twin's driver prefixes the exception class; both
    reduce to the message."""
    line = got.strip().splitlines()[-1]
    line = re.sub(r"^Error building \S+: ", "", line)
    line = re.sub(r"^(?:\w+Error|NotImplementedError|SyntaxError): ", "", line)
    return refusal_words(line)


def _assert_compile_refusal(res, cid, plane, c_err):
    """The converters refuse at build time with CPython's message text
    (the refusal's own class replaces the TypeError prefix)."""
    c_rc, c_out, c_err_ = res["cpy"]
    assert c_rc == 1, f"{cid}: CPython did not fail as expected: {c_err_}"
    want = c_err.split(": ", 1)[1]
    got = res[plane]
    assert got[0] is None, f"{cid} [{plane}]: compiled and ran: {got[1]!r}"
    line = _refusal_line(got[1])
    assert line == want, (
        f"{cid} [{plane}]: refusal {line!r} != CPython {want!r}")


def _assert_interp_refusal(res, cid):
    """The record-class programs: the interpreter (which runs the
    implicit record constructor CPython lacks) refuses too - under its
    own runtime name for an instance, so only the refusal is pinned."""
    rc, out, err = res["interp"]
    assert rc == 1 and "Runtime Error:" in err and "is not iterable" in err, (
        f"{cid}: interpreter did not refuse: {rc} {err!r}")


@pytest.mark.parametrize("cid,src,_e", COMPILE_REFUSE,
                         ids=[c[0] for c in COMPILE_REFUSE])
@pytest.mark.parametrize("plane", PLANES)
def test_compile_time_refusals(results, cid, src, _e, plane):
    """A statically known wrong kind: CPython's message at build time."""
    _assert_compile_refusal(results[cid], cid, plane,
                            next(c for c in COMPILE_REFUSE if c[0] == cid)[2])


@pytest.mark.parametrize("cid,src,_want", COMPILE_REFUSE_LEGAL,
                         ids=[c[0] for c in COMPILE_REFUSE_LEGAL])
@pytest.mark.parametrize("plane", PLANES)
def test_legal_but_unserved_refusals(results, cid, src, _want, plane):
    """Legal in CPython, not served: the honest refusal, and the
    interpreter still answers like CPython."""
    rc, out, err = results[cid]["interp"]
    assert rc == 0, f"{cid}: interpreter failed: {err}"
    got = results[cid][plane]
    assert got[0] is None, f"{cid} [{plane}]: compiled and ran: {got[1]!r}"
    line = _refusal_line(got[1])
    assert line == _want, (
        f"{cid} [{plane}]: refusal {line!r} != {_want!r}")


@pytest.mark.parametrize("cid,src", RUNTIME_FAIL,
                         ids=[c[0] for c in RUNTIME_FAIL])
@pytest.mark.parametrize("plane", PLANES)
def test_runtime_failures_name_the_kind(results, cid, src, plane):
    _assert_runtime_fails_like_cpython(results[cid], cid, plane)


@pytest.mark.parametrize("cid,src,want", BOUNDARY,
                         ids=[c[0] for c in BOUNDARY])
@pytest.mark.parametrize("plane", PLANES)
def test_boundary_refusals_stay_loud(results, cid, src, want, plane):
    """A TypeError, never a crash, in the planes' own words (see the
    BOUNDARY header)."""
    got = results[cid][plane]
    assert got[0] is None or got[0] != 0, (
        f"{cid} [{plane}]: no failure, printed {got[1]!r}")
    if got[0] is None:
        line = _refusal_line(got[1])
    else:
        m = re.fullmatch(r"(.+) \(line \d+\)",
                         got[1].strip().splitlines()[-1])
        assert m, f"{cid} [{plane}]: {got[1]!r} is not a runtime failure"
        line = m.group(1)
    assert line == want, f"{cid} [{plane}]: {line!r} != {want!r}"


@pytest.mark.parametrize("cid,src", MATCH, ids=[c[0] for c in MATCH])
@pytest.mark.parametrize("plane", PLANES)
def test_served_shapes_still_answer_like_cpython(results, cid, src, plane):
    _assert_matches_cpython(results[cid], cid, plane)


@pytest.mark.parametrize("cid,src", INSTANCES, ids=[c[0] for c in INSTANCES])
@pytest.mark.parametrize("plane", PLANES)
def test_instance_refusals(results, cid, src, plane):
    """An instance never iterates: the compiled planes refuse at build
    time with the class from the converter's own class table; the
    interpreter refuses under its runtime name."""
    got = results[cid][plane]
    assert got[0] is None, f"{cid} [{plane}]: compiled and ran: {got[1]!r}"
    line = _refusal_line(got[1])
    assert line == "'C' object is not iterable", line
    _assert_interp_refusal(results[cid], cid)


@pytest.mark.parametrize("cid,src", MOD_FOLDS, ids=[c[0] for c in MOD_FOLDS])
@pytest.mark.parametrize("plane", PLANES)
def test_bool_folds_where_cpython_folds(results, cid, src, plane):
    _assert_matches_cpython(results[cid], cid, plane)


# ---------------------------------------------------------------------------
# structure: the wording lives once in the runtime, the call-site gate
# only for a dynamic argument
# ---------------------------------------------------------------------------
def test_the_not_iterable_message_names_the_box():
    """pyobj_iter_keys refuses with the box's type named - one place,
    serving sum, the constructors and the generic for loop."""
    src = open(os.path.join(REPO, "silu", "pyobj_runtime.py"),
               encoding="utf-8").read()
    assert "'%s' object is not iterable" in src
    # the fixed text without a type name is gone
    assert '"TypeError: object is not iterable"' not in src
