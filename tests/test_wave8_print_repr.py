"""Wave 8: a string inside a printed container is printed as its repr.

`print(["it's", "a\\nb"])` printed `['it's', 'a` + a real newline + `b']`
on both converter planes - the element went out between two single
quotes, as it stood - where CPython, the reference interpreter and the
C backend print `["it's", 'a\\nb']`. Every container was affected: a
typed `list[str]`, a dynamic list, a dict's keys and values, a tuple, a
set, nested ones. `repr(xs)`, `str(xs)` and `f"{xs}"` were right: they
build the repr as a VALUE through `pyobj_repr_value`, whose string case
picks the wrap quote (`pyobj_repr_dquote`) and escapes the body
(`rawstr_repr_escape`); the printer of a container's elements,
`pyobj_repr_print`, had a string case of its own - `printf("'%.*s'")`.

The escape walk is now one emitter for both sinks (`_emit_repr_body_walk`
in `silu/pyobj_runtime.py`): appended to a rawstr accumulator for
`rawstr_repr_escape`, written to stdout for the new
`pyobj_repr_print_body`; `pyobj_repr_print` picks the wrap quote with
the same `pyobj_repr_dquote` and calls it. The plain bytes between two
escapes go out as one piece (they used to go one byte at a time).

Known boundary, pinned as a strict xfail below: a non-ASCII character
that CPython's repr escapes as not printable (U+00A0 here) goes out as
it stands - on the repr() path too; the runtime has no Unicode category
tables.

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

# every class of byte a repr treats specially, and a few that it leaves
# alone: ASCII written with its escapes, the rest as UTF-8
STRINGS = [
    "", "a", "it's", '"quoted"', "both' and \"", "back\\slash",
    "tab\there", "nl\nhere", "cr\rhere", "ctrl\x01\x1f", "del\x7f",
    "nul\x00end", "é", "中", "😀", "aéb", "printable !~", "'''", '"""',
    "a'b\"c\\d\ne",
]
_LITERALS = ", ".join(repr(s) for s in STRINGS)
_XS = "xs = [" + _LITERALS + "]\n"
_BUILD_DICTS = (
    "d = {}\nfor i in range(len(xs)):\n    d[str(i)] = xs[i]\n"
    "k = {}\nfor i in range(len(xs)):\n    k[xs[i]] = i\n"
)

MATCH_CPYTHON = [
    ("list", _XS + "print(xs)\n"),
    ("tuple", _XS + "print(tuple(xs))\n"),
    ("dict_values", _XS + _BUILD_DICTS + "print(d)\n"),
    ("dict_keys", _XS + _BUILD_DICTS + "print(k)\n"),
    ("nested", _XS + "print([[s, (s,)] for s in xs])\n"),
    ("each_in_its_own_set", _XS + "for s in xs:\n    print({s})\n"),
    ("the_value_paths_agree",
     _XS + 'for s in xs:\n    print([s], str([s]), repr([s]), f"{[s]}")\n'),
    ("typed_list_str", "xs: list[str] = [" + _LITERALS + "]\nprint(xs)\n"),
    ("typed_dict_str_str",
     "d: dict[str, str] = {" + ", ".join(repr(s) + ": " + repr(s)
                                         for s in STRINGS if s) + "}\n"
     "print(d)\n"),
    ("typed_parameter",
     "def show(xs: list[str]):\n    print(xs)\nshow([" + _LITERALS
     + "])\n"),
    ("inferred_from_empty",
     "xs = []\nxs.append(\"it's\")\nxs.append(\"a\\nb\")\nprint(xs)\n"),
    ("object_annotation",
     "xs: object = [\"it's\", \"a\\nb\"]\nprint(xs)\n"),
    ("literal_argument", "print([\"it's\", \"a\\nb\"], (\"it's\",))\n"),
    ("mixed_with_scalars",
     "print([1, \"it's\", None, True, 1.5, -0.0, [], {}, ()])\n"),
    ("a_list_of_lists", "print([['x\\ty'], [\"it's\"], []])\n"),
    ("dict_literal", "print({'k': \"it's\", 'a\\nb': 'v'})\n"),
    # a plain string is printed as it stands, never quoted
    ("a_top_level_string_is_not_quoted",
     "s = \"it's\\t\\\"q\\\"\"\nprint(s)\nprint(str(s), repr(s))\n"),
]

NON_ASCII_NON_PRINTABLE = [
    ("non_breaking_space_and_zero_width_space",
     "print([' \\xa0', 'a\\u200bb'])\n"),
]

ASAN_CASES = [
    ("asan_list", _XS + "print(xs)\n"),
    ("asan_dict_and_tuple", _XS + "print({'k': xs[2]}, (xs[7], xs[10]))\n"),
    ("asan_value_paths", _XS + 'print(str(xs), repr(xs), f"{xs}")\n'),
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


@pytest.fixture(scope="module")
def plain_results():
    """CPython and both compiled planes for every program."""
    sem._ensure_siluc1()
    jobs = {}
    for group, cases in (("ok", MATCH_CPYTHON),
                         ("boundary", NON_ASCII_NON_PRINTABLE),
                         ("asan", ASAN_CASES)):
        for case in cases:
            jobs[(group, case[0])] = case[1]

    def run_one(item):
        key, src = item
        return key, {"cpy": _cpython(src),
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


@pytest.mark.parametrize("cid,src", MATCH_CPYTHON,
                         ids=[c[0] for c in MATCH_CPYTHON])
@pytest.mark.parametrize("plane", PLANES)
def test_printed_strings_are_their_repr(plain_results, cid, src, plane):
    _assert_matches_cpython(plain_results[("ok", cid)], cid, plane)


@pytest.mark.parametrize("cid,src", NON_ASCII_NON_PRINTABLE,
                         ids=[c[0] for c in NON_ASCII_NON_PRINTABLE])
@pytest.mark.xfail(strict=True, reason=(
    "the runtime has no Unicode category tables: a non-ASCII character "
    "CPython's repr escapes as not printable (U+00A0, U+200B) goes out "
    "as it stands, on the repr() path too"))
@pytest.mark.parametrize("plane", PLANES)
def test_non_ascii_non_printable_is_escaped_like_cpython(plain_results,
                                                         cid, src, plane):
    _assert_matches_cpython(plain_results[("boundary", cid)], cid, plane)


# ---------------------------------------------------------------------------
# The shape of the fix, in the runtime both planes emit
# ---------------------------------------------------------------------------
_RUNTIME_FUNCTIONS = (
    "pyobj_repr_dquote", "pyobj_repr_print_body", "pyobj_repr_print",
    "rawstr_repr_escape", "pyobj_repr_append", "pyobj_repr_value",
)


def _function_text(ll, name):
    m = re.search(
        r'^define [^\n]* @"' + name + r'"\(.*?\n\}\n', ll, re.S | re.M)
    assert m, f"{name} not found in the module"
    return m.group(0)


@pytest.fixture(scope="module")
def runtime_text():
    src = _XS.encode("utf-8") + b'print(xs, str(xs))\n'
    return {name: {plane: _function_text(ap.plane_ll(plane, src), name)
                   for plane in ap.PLANE_NAMES}
            for name in _RUNTIME_FUNCTIONS}


@pytest.mark.parametrize("name", _RUNTIME_FUNCTIONS)
def test_both_planes_emit_the_same_runtime(runtime_text, name):
    assert runtime_text[name]["conv"] == runtime_text[name]["pyll"]


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_the_printer_uses_the_quotes_and_the_escape_walk_of_repr(
        runtime_text, plane):
    """The string case of pyobj_repr_print asks pyobj_repr_dquote for
    the wrap quote and hands the body to pyobj_repr_print_body; the
    quoted-format printf of the old string case is gone."""
    printer = runtime_text["pyobj_repr_print"][plane]
    assert 'call i1 @"pyobj_repr_dquote"' in printer
    assert 'call void @"pyobj_repr_print_body"' in printer
    assert '"\'%.*s\'"' not in printer
    # and the two sinks share the walk: the stdout body and the
    # accumulator version name the same escapes
    body = runtime_text["pyobj_repr_print_body"][plane]
    escape = runtime_text["rawstr_repr_escape"][plane]
    assert 'call i32 (i8*, ...) @"printf"' in body
    assert 'call i8* @"rawstr_append"' in escape
    # the escape characters, as the byte constants the IR prints
    for piece in ("i8 92", "i8 110", "i8 114", "i8 116", "i8 120"):
        assert piece in body and piece in escape, piece
    assert "0123456789abcdef" in body and "0123456789abcdef" in escape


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
def test_the_repr_paths_are_asan_clean(asan_built, plain_results, cid, src,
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
    assert (result.returncode, result.stdout) == (0, c_out), f"{cid} [{plane}]"
