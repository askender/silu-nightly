"""Wave 8: the string predicates of an empty string on a dynamic value.

`"".isalpha()`, `"".isspace()` and `"".isdigit()` answered True on both
converter planes whenever the string was a boxed (dynamic) value - a
loop variable, an `object` slot, an element of a dynamic list: the
predicate's emitter (`_emit_str_pred` in `silu/pyobj_runtime.py`) sent
the empty case to the block that answers True, under a docstring saying
"empty -> False". A typed `str` slot was right (it has its own
emitters). CPython answers False: an empty string has no character of
the class.

The empty case now goes to the False block. What stays, and is pinned
below as strict xfails and recorded in docs/python_differences.md: the
three predicates classify non-ASCII text by rule of thumb, and the two
paths of one compiler disagree - a typed `str` slot calls every
non-ASCII string a letter (never a space or a digit), a boxed value
calls it none of the three (the dynamic emitter is ASCII-only).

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

PLANES = ["python", "selfhosted"]
WORKERS = min(6, (os.cpu_count() or 2) * 2)

_CALLS = "{s}.isalpha(), {s}.isspace(), {s}.isdigit()"

MATCH_CPYTHON = [
    ("loop_variable",
     'for s in ["", "a", "1", " ", "a1", "12"]:\n    print('
     + _CALLS.format(s="s") + ")\n"),
    ("object_slot", 's: object = ""\nprint(' + _CALLS.format(s="s") + ")\n"),
    ("object_slot_then_a_letter",
     's: object = ""\nprint(' + _CALLS.format(s="s") + ")\n"
     's = "b"\nprint(' + _CALLS.format(s="s") + ")\n"),
    ("element_of_a_dynamic_list",
     'xs = ["", "2"]\nprint(' + _CALLS.format(s="xs[0]") + ")\n"
     "print(" + _CALLS.format(s="xs[1]") + ")\n"),
    ("value_of_a_dict",
     'd = {"e": "", "s": " "}\nprint(' + _CALLS.format(s='d["e"]')
     + ")\nprint(" + _CALLS.format(s='d["s"]') + ")\n"),
    ("annotated_object_parameter",
     "def f(s: object):\n    return (" + _CALLS.format(s="s") + ")\n"
     'print(f(""), f("x"))\n'),
    ("as_a_condition",
     's: object = ""\nif s.isalpha():\n    print("alpha")\nelse:\n'
     '    print("not")\n'),
    ("through_object_variables",
     "def pick(i):\n    if i:\n        return \"a\"\n    return \"\"\n"
     "for i in range(2):\n    s: object = pick(i)\n"
     "    print(" + _CALLS.format(s="s") + ")\n"),
    # the typed path, as it was
    ("typed_slot", 's = ""\nprint(' + _CALLS.format(s="s") + ")\n"),
    ("typed_list_element",
     'xs: list[str] = ["", "a"]\nfor s in xs:\n    print('
     + _CALLS.format(s="s") + ")\n"),
    ("typed_function_result",
     'def g() -> str:\n    return ""\nprint(g().isalpha())\n'),
]

NON_ASCII = [
    ("an_arabic_indic_digit_is_a_digit", 'print("٥".isdigit())\n'),
    ("a_no_break_space_is_a_space", 'print("\\u00a0".isspace())\n'),
    ("a_middle_dot_is_not_a_letter", 'print("·".isalpha())\n'),
    ("an_accented_letter_is_a_letter_to_a_boxed_value",
     's: object = "é"\nprint(s.isalpha())\n'),
]


def _cpython(src):
    """(rc, stdout) of the reference, at test time."""
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "p.py")
        with open(path, "w", encoding="utf-8") as h:
            h.write(src)
        r = subprocess.run([sys.executable, "-I", path],
                           capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return r.returncode, r.stdout


@pytest.fixture(scope="module")
def plain_results():
    """CPython and both compiled planes for every program."""
    sem._ensure_siluc1()
    jobs = {}
    for group, cases in (("ok", MATCH_CPYTHON), ("boundary", NON_ASCII)):
        for cid, src in cases:
            jobs[(group, cid)] = src

    def run_one(item):
        key, src = item
        return key, {"cpy": _cpython(src),
                     "python": sem._build_and_run(src),
                     "selfhosted": sem._selfhosted_and_run(src)}

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        return dict(ex.map(run_one, jobs.items()))


def _assert_matches_cpython(res, cid, plane):
    got = res[plane]
    if got[0] is None:
        assert False, f"{cid} [{plane}]: not built: {got[1]}"
    assert got == res["cpy"], f"{cid} [{plane}]: {got!r} != CPython {res['cpy']!r}"


@pytest.mark.parametrize("cid,src", MATCH_CPYTHON,
                         ids=[c[0] for c in MATCH_CPYTHON])
@pytest.mark.parametrize("plane", PLANES)
def test_an_empty_string_is_in_no_class(plain_results, cid, src, plane):
    _assert_matches_cpython(plain_results[("ok", cid)], cid, plane)


@pytest.mark.parametrize("cid,src", NON_ASCII, ids=[c[0] for c in NON_ASCII])
@pytest.mark.xfail(strict=True, reason=(
    "the predicates classify non-ASCII text by rule of thumb - a letter "
    "to a typed str slot, nothing to a boxed value - and the runtime "
    "has no Unicode category tables (docs/python_differences.md)"))
@pytest.mark.parametrize("plane", PLANES)
def test_non_ascii_classes(plain_results, cid, src, plane):
    _assert_matches_cpython(plain_results[("boundary", cid)], cid, plane)


# ---------------------------------------------------------------------------
# The shape of the fix, in the runtime both planes emit
# ---------------------------------------------------------------------------
_PREDICATES = ("str_isalpha", "str_isspace", "str_isdigit")


def _function_text(ll, name):
    m = re.search(
        r'^define [^\n]* @"' + name + r'"\(.*?\n\}\n', ll, re.S | re.M)
    assert m, f"{name} not found in the module"
    return m.group(0)


@pytest.fixture(scope="module")
def predicate_text():
    # a boxed receiver the converter cannot see through: the dynamic
    # predicates are the ones called here
    src = b'def pick(i):\n    if i:\n        return "a"\n    return ""\n'
    src += b'for i in range(2):\n    s: object = pick(i)\n'
    src += b'    print(s.isalpha(), s.isspace(), s.isdigit())\n'
    return {name: {plane: _function_text(ap.plane_ll(plane, src), name)
                   for plane in ap.PLANE_NAMES}
            for name in _PREDICATES}


@pytest.mark.parametrize("name", _PREDICATES)
def test_both_planes_emit_the_same_predicate(predicate_text, name):
    assert predicate_text[name]["conv"] == predicate_text[name]["pyll"]


@pytest.mark.parametrize("name", _PREDICATES)
@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_the_empty_case_answers_false(predicate_text, name, plane):
    """The entry block sends an empty string to the False block and
    everything else into the scan; the True block is reached only when
    the scan ran to the end."""
    body = predicate_text[name][plane]
    assert re.search(
        r'^\s*br i1 %"\.\d+", label %"pred_false", label %"pred_loop"$',
        body, re.M), body
    blocks = re.findall(r"^(%?\"?[\w]+\"?):$", body, re.M)
    assert blocks[:4] == ["entry", "pred_ret", "pred_false", "pred_loop"], blocks
    # ... so the True block has the one incoming edge of the finished scan
    assert body.count('label %"pred_ret"') == 1, body
