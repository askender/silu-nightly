"""Regression tests for Silu AST interpreter soundness against CPython.

Covers five discrepancies where ``silu interpret`` diverged from CPython:
1. ``assert cond, msg`` eagerly evaluated ``msg`` even when ``cond`` was true.
2. Comprehension tuple unpacking zipped silently without checking length.
3. ``isinstance(x, bad)`` swallowed ``TypeError`` and returned ``False``.
4. Plain ``dict`` attribute access resolved keys (and shadowed dict methods
   such as ``d.get``).
5. Accessing ``._fields`` on any object returned ``[]`` instead of raising
   ``AttributeError``.

Each Python-valid case is checked directly against real CPython
(``sys.executable``); Silu-specific record classes and ``Enum`` namespaces are
also checked to ensure they keep working.
"""

import ast
import os
import subprocess
import sys

import pytest

from silu.interpreter import SiluInterpreter
from silu.ir_generator import SiluIRGenerator

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PYCOMPAT = os.path.join(REPO, "tools", "pycompat.py")


def _run(cmd, cwd=REPO):
    r = subprocess.run(
        cmd, capture_output=True, text=True, cwd=cwd, timeout=120
    )
    return r.returncode, r.stdout, r.stderr


def _run_cpython(tmp_path, source):
    py_file = tmp_path / "prog.py"
    py_file.write_text(source)
    return _run([sys.executable, str(py_file)], cwd=tmp_path)


def _run_interpret(tmp_path, source):
    si_file = tmp_path / "prog.si"
    si_file.write_text(source)
    return _run(
        [sys.executable, "-m", "silu", "interpret", str(si_file)], cwd=REPO
    )


def _assert_ok_matches_cpython(tmp_path, source):
    crc, cout, cerr = _run_cpython(tmp_path, source)
    assert crc == 0, f"CPython failed unexpectedly: {cerr}"
    irc, iout, ierr = _run_interpret(tmp_path, source)
    assert irc == 0, f"silu interpret failed: {ierr}"
    assert iout == cout


def _assert_error_matches_cpython(tmp_path, source, expected_exc):
    # Verify exact exception type in-process against real CPython exec()
    with pytest.raises(expected_exc):
        exec(compile(source, "<cpython>", "exec"), {})
    with pytest.raises(expected_exc):
        SiluInterpreter().visit(ast.parse(source))

    # Verify CLI behavior matches (both fail, identical stdout before failure)
    crc, cout, cerr = _run_cpython(tmp_path, source)
    assert crc != 0, "expected CPython to fail"
    assert expected_exc.__name__ in cerr
    irc, iout, ierr = _run_interpret(tmp_path, source)
    assert irc != 0, f"expected silu interpret to fail, got stdout={iout!r}"
    assert iout == cout


# --------------------------------------------------------------- 1. assert

ASSERT_OK_CASES = [
    (
        "assert_true_skips_side_effect",
        "hits = []\n"
        "def boom():\n"
        "    hits.append(1)\n"
        "    return 'failed'\n"
        "assert True, boom()\n"
        "assert 1 + 1 == 2, boom()\n"
        "assert [1], boom()\n"
        "print(len(hits))\n",
    ),
    (
        "assert_true_skips_error_in_msg",
        "assert True, 1 // 0\n"
        "def fail():\n"
        "    raise ValueError('must not run')\n"
        "assert 5 > 3, fail()\n"
        "print('ok')\n",
    ),
]


@pytest.mark.parametrize(
    "name,source", ASSERT_OK_CASES, ids=[c[0] for c in ASSERT_OK_CASES]
)
def test_assert_lazy_msg_ok(tmp_path, name, source):
    _assert_ok_matches_cpython(tmp_path, source)


ASSERT_ERR_CASES = [
    (
        "assert_false_evaluates_msg_and_raises_assertion_error",
        "def make_msg():\n"
        "    print('evaluated')\n"
        "    return 'custom failure'\n"
        "assert False, make_msg()\n",
        AssertionError,
    ),
    (
        "assert_false_propagates_msg_exception",
        "def boom():\n"
        "    raise ValueError('from msg')\n"
        "assert False, boom()\n",
        ValueError,
    ),
    (
        "assert_false_with_none_msg",
        "assert False, None\n",
        AssertionError,
    ),
    (
        "assert_false_no_msg",
        "assert False\n",
        AssertionError,
    ),
]


@pytest.mark.parametrize(
    "name,source,exc", ASSERT_ERR_CASES, ids=[c[0] for c in ASSERT_ERR_CASES]
)
def test_assert_failure_matches_cpython(tmp_path, name, source, exc):
    _assert_error_matches_cpython(tmp_path, source, exc)


def test_assert_false_message_text_matches_cpython():
    for src, want in [
        ("assert False", ""),
        ("assert False, None", "None"),
        ("assert False, 42", "42"),
        ("assert False, 'bad'", "bad"),
    ]:
        with pytest.raises(AssertionError) as py_exc:
            exec(compile(src, "<cpython>", "exec"), {})
        with pytest.raises(AssertionError) as silu_exc:
            SiluInterpreter().visit(ast.parse(src))
        assert str(silu_exc.value) == str(py_exc.value) == want


def test_ir_generator_still_emits_assert_msg():
    """Keeping BaseASTProcessor.visit_Assert eager preserves IR generation."""
    ir = SiluIRGenerator().visit(ast.parse("assert True, boom()\n"))
    stmts = [s for s in ir[1] if not (isinstance(s, tuple) and s[0] == "line")]
    assert stmts == [
        ("assert", ("const", True), ("call", ("name", "boom"), (), ()))
    ]


# ------------------------------------------- 2. comprehension tuple unpacking

UNPACK_OK_CASES = [
    (
        "list_comp_exact_pairs",
        "print([a + b for a, b in [(1, 2), (3, 4)]])\n",
    ),
    (
        "list_comp_nested_tuple",
        "print([a + b + c for a, (b, c) in [(1, (2, 3)), (4, (5, 6))]])\n",
    ),
    (
        "list_comp_unpack_str",
        "print([b + a for a, b in ['ab', 'cd']])\n",
    ),
    (
        "dict_comp_exact_pairs",
        "print({k: v * 2 for k, v in [('x', 1), ('y', 2)]})\n",
    ),
    (
        "set_comp_exact_pairs",
        "print(sorted({a * b for a, b in [(2, 3), (3, 2), (2, 5)]}))\n",
    ),
    (
        "genexpr_exact_pairs",
        "print(list(a - b for a, b in [(10, 3), (7, 2)]))\n",
    ),
]


@pytest.mark.parametrize(
    "name,source", UNPACK_OK_CASES, ids=[c[0] for c in UNPACK_OK_CASES]
)
def test_comprehension_unpack_ok(tmp_path, name, source):
    _assert_ok_matches_cpython(tmp_path, source)


UNPACK_ERR_CASES = [
    (
        "list_comp_too_many",
        "x = [a for a, b in [(1, 2, 3)]]\n",
        ValueError,
    ),
    (
        "list_comp_too_few",
        "x = [a for a, b in [(1,)]]\n",
        ValueError,
    ),
    (
        "list_comp_empty_tuple_unpack",
        "x = [a for a, b in [()]]\n",
        ValueError,
    ),
    (
        "list_comp_non_iterable",
        "x = [a for a, b in [1]]\n",
        TypeError,
    ),
    (
        "list_comp_nested_too_many",
        "x = [a + b + c for a, (b, c) in [(1, (2, 3, 4))]]\n",
        ValueError,
    ),
    (
        "list_comp_nested_too_few",
        "x = [a + b + c for a, (b, c) in [(1, (2,))]]\n",
        ValueError,
    ),
    (
        "dict_comp_too_many",
        "d = {a: b for a, b in [(1, 2, 3)]}\n",
        ValueError,
    ),
    (
        "set_comp_too_few",
        "s = {a for a, b in [(1,)]}\n",
        ValueError,
    ),
    (
        "genexpr_too_many",
        "xs = list(a for a, b in [(1, 2, 3)])\n",
        ValueError,
    ),
    (
        "for_loop_too_many",
        "for a, b in [(1, 2, 3)]:\n    print(a)\n",
        ValueError,
    ),
    (
        "for_loop_too_few",
        "for a, b in [(1,)]:\n    print(a)\n",
        ValueError,
    ),
    (
        "assign_too_many",
        "a, b = (1, 2, 3)\n",
        ValueError,
    ),
    (
        "assign_too_few",
        "a, b = (1,)\n",
        ValueError,
    ),
]


@pytest.mark.parametrize(
    "name,source,exc", UNPACK_ERR_CASES, ids=[c[0] for c in UNPACK_ERR_CASES]
)
def test_unpack_length_errors_match_cpython(tmp_path, name, source, exc):
    _assert_error_matches_cpython(tmp_path, source, exc)


# ----------------------------------------------------------- 3. isinstance

ISINSTANCE_OK_CASES = [
    (
        "isinstance_builtins_and_tuples",
        "print(isinstance(1, int), isinstance(1, (str, int)),\n"
        "      isinstance(1, ()), isinstance(True, int),\n"
        "      isinstance(1, (int, 42)), isinstance({1}, set))\n",
    ),
]


@pytest.mark.parametrize(
    "name,source", ISINSTANCE_OK_CASES, ids=[c[0] for c in ISINSTANCE_OK_CASES]
)
def test_isinstance_ok_matches_cpython(tmp_path, name, source):
    _assert_ok_matches_cpython(tmp_path, source)


ISINSTANCE_ERR_CASES = [
    ("isinstance_int_arg2", "isinstance(1, 42)\n", TypeError),
    ("isinstance_str_arg2", "isinstance(1, 'int')\n", TypeError),
    ("isinstance_none_arg2", "isinstance(1, None)\n", TypeError),
    ("isinstance_list_arg2", "isinstance(1, [int])\n", TypeError),
    ("isinstance_tuple_bad_tail", "isinstance(1, (str, 42))\n", TypeError),
    (
        "isinstance_nested_tuple_bad",
        "isinstance(1, (str, (float, 42)))\n",
        TypeError,
    ),
    (
        "isinstance_user_func_named_int",
        "def int():\n    return 0\nisinstance(1, int)\n",
        TypeError,
    ),
]


@pytest.mark.parametrize(
    "name,source,exc",
    ISINSTANCE_ERR_CASES,
    ids=[c[0] for c in ISINSTANCE_ERR_CASES],
)
def test_isinstance_errors_match_cpython(tmp_path, name, source, exc):
    _assert_error_matches_cpython(tmp_path, source, exc)


def test_isinstance_silu_record_classes(tmp_path):
    source = (
        "class Point:\n"
        "    x: int\n"
        "    y: int\n\n"
        "class Tag:\n"
        "    name: str\n\n"
        "p = Point(1, 2)\n"
        "t = Tag('a')\n"
        "print(isinstance(p, Point), isinstance(p, Tag),\n"
        "      isinstance(p, (Tag, Point)), isinstance(p, (Point, int)),\n"
        "      isinstance(1, (Point, int)), isinstance(1, Point),\n"
        "      isinstance(t, (Point, str)))\n"
    )
    si_file = tmp_path / "rec.si"
    si_file.write_text(source)
    ref = _run([sys.executable, PYCOMPAT, str(si_file)])
    assert ref[0] == 0, ref[2]
    got = _run([sys.executable, "-m", "silu", "interpret", str(si_file)])
    assert got[0] == 0, got[2]
    assert got[1] == ref[1]

    # Bad arg 2 after a SiluClass mismatch must still raise TypeError
    bad_source = (
        "class Point:\n"
        "    x: int\n"
        "p = Point(1)\n"
        "isinstance(p, (int, 42))\n"
    )
    with pytest.raises(TypeError):
        SiluInterpreter().visit(ast.parse(bad_source))


# ----------------------------------------- 4 & 5. dict .attr and ._fields

ATTR_OK_CASES = [
    (
        "dict_bound_methods_not_shadowed_by_keys",
        "d = {'get': 1, 'keys': 2, 'values': 3, 'items': 4, 'a': 99}\n"
        "g = d.get\n"
        "k = d.keys\n"
        "print(g('a'), g('missing', -1), g('get'))\n"
        "print(sorted(k()))\n",
    ),
]


@pytest.mark.parametrize(
    "name,source", ATTR_OK_CASES, ids=[c[0] for c in ATTR_OK_CASES]
)
def test_dict_methods_match_cpython(tmp_path, name, source):
    _assert_ok_matches_cpython(tmp_path, source)


ATTR_ERR_CASES = [
    ("dict_attr_reads_key", "d = {'foo': 1}\nx = d.foo\n", AttributeError),
    ("dict_attr_missing", "d = {}\nx = d.missing\n", AttributeError),
    (
        "dict_with_dunder_name_attr",
        "d = {'__name__': 'Fake'}\nx = d.missing\n",
        AttributeError,
    ),
    ("int_fields", "x = (1)._fields\n", AttributeError),
    ("str_fields", "x = 'abc'._fields\n", AttributeError),
    ("dict_fields", "x = {}._fields\n", AttributeError),
    ("list_fields", "x = [1, 2]._fields\n", AttributeError),
    ("none_fields", "x = None._fields\n", AttributeError),
]


@pytest.mark.parametrize(
    "name,source,exc", ATTR_ERR_CASES, ids=[c[0] for c in ATTR_ERR_CASES]
)
def test_attribute_errors_match_cpython(tmp_path, name, source, exc):
    _assert_error_matches_cpython(tmp_path, source, exc)


def test_dict_dunder_name_error_message_names_dict():
    src = "d = {'__name__': 'Fake'}\nx = d.missing\n"
    with pytest.raises(AttributeError) as py_exc:
        exec(compile(src, "<cpython>", "exec"), {})
    with pytest.raises(AttributeError) as silu_exc:
        SiluInterpreter().visit(ast.parse(src))
    assert str(silu_exc.value) == str(py_exc.value)


def test_silu_enum_and_record_attributes(tmp_path):
    """Enums and record classes keep full attribute semantics after removing
    dict-key lookup and the global ._fields fallback."""
    source = (
        "class Color(Enum):\n"
        "    RED = 1\n"
        "    GREEN\n"
        "    name = 10\n"
        "    members\n\n"
        "class Box:\n"
        "    v: int\n"
        "    def get(self) -> int:\n"
        "        return self.v\n\n"
        "c = Color.GREEN\n"
        "match c:\n"
        "    case Color.GREEN:\n"
        "        matched = 1\n"
        "    case _:\n"
        "        matched = 0\n"
        "b = Box(7)\n"
        "m = b.get\n"
        "print(Color.RED, Color.GREEN, Color.name, Color.members, matched, m())\n"
    )
    irc, iout, ierr = _run_interpret(tmp_path, source)
    assert irc == 0, ierr
    assert iout == "1 2 10 11 1 7\n"

    # Missing enum member raises AttributeError naming the enum
    with pytest.raises(AttributeError, match="'Color' object has no attribute 'BLUE'"):
        SiluInterpreter().visit(
            ast.parse("class Color(Enum):\n    RED = 1\nx = Color.BLUE\n")
        )

    # Assigning to an enum raises AttributeError
    with pytest.raises(AttributeError):
        SiluInterpreter().visit(
            ast.parse("class Color(Enum):\n    RED = 1\nColor.RED = 2\n")
        )

    # Record class & instance do not expose a fabricated ._fields
    with pytest.raises(AttributeError):
        SiluInterpreter().visit(
            ast.parse("class Box:\n    v: int\nx = Box._fields\n")
        )
    with pytest.raises(AttributeError):
        SiluInterpreter().visit(
            ast.parse("class Box:\n    v: int\nb = Box(1)\nx = b._fields\n")
        )
