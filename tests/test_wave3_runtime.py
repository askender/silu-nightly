"""Wave 3 Commit 1 regression tests: runtime prefix soundness fixes.

Covers CPython vs pybuild AND siluc1 on:
- unbox_int / unbox_float / unbox_bool tag validation before payload load
- pyobj_iter_keys TypeError panic on non-iterable tags
- pyobj_truthy NaN truthiness (fcmp une)
- dict_items_rt returning tuple pairs like CPython
"""

import os
import sys

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tests"))

import test_semantics_vs_cpython as sem  # noqa: E402

# Helper that returns a dynamically-boxed PyObject* (called with mixed types
# so call-site inference keeps its parameter and return type dynamic).
_DYN_PICK = (
    "def pick(x):\n"
    "    return x\n"
    "_d1 = pick(0)\n"
    "_d2 = pick('s')\n"
)


MATCH_CPYTHON = [
    (
        "unbox_int_valid_int_and_bool",
        _DYN_PICK
        + "a: int = pick(42)\n"
        "b: int = pick(True)\n"
        "c: int = pick(False)\n"
        "print(a + 0, b + 0, c + 0)\n",
    ),
    (
        "unbox_float_valid_float_int_bool",
        _DYN_PICK
        + "a: float = pick(2.5)\n"
        "b: float = pick(3)\n"
        "c: float = pick(True)\n"
        "d: float = pick(False)\n"
        "print(a + 0.0, b + 0.0, c + 0.0, d + 0.0)\n",
    ),
    (
        "unbox_bool_valid_true_false",
        _DYN_PICK
        + "a: bool = pick(True)\n"
        "b: bool = pick(False)\n"
        "print(a, b)\n",
    ),
    (
        "pyobj_truthy_boxed_nan",
        _DYN_PICK
        + "n = pick(float('nan'))\n"
        "if n:\n"
        "    print('truthy')\n"
        "else:\n"
        "    print('falsy')\n"
        "print(not n)\n"
        "print(n and 1)\n"
        "print(n or 2)\n",
    ),
    (
        "dict_items_returns_tuples",
        "d: dict = {'a': 1}\n"
        "print(list(d.items()))\n",
    ),
]


MUST_PANIC = [
    (
        "unbox_int_subscript_str",
        _DYN_PICK
        + "ys: list[int] = [10, 20, 30]\n"
        "print(ys[pick('ab')])\n",
        "TypeError: expected an int value",
    ),
    (
        "unbox_int_range_str",
        _DYN_PICK
        + "for i in range(pick('ab')):\n"
        "    print(i)\n",
        "TypeError: expected an int value",
    ),
    (
        "unbox_int_assign_float",
        _DYN_PICK
        + "x: int = pick(1.5)\n"
        "print(x)\n",
        "TypeError: expected an int value",
    ),
    (
        "unbox_int_arg_list",
        _DYN_PICK
        + "def take_int(n: int) -> int:\n"
        "    return n + 1\n"
        "print(take_int(pick([10, 20, 30])))\n",
        "TypeError: expected an int value",
    ),
    (
        "unbox_float_assign_str",
        _DYN_PICK
        + "x: float = pick('abcd')\n"
        "print(x)\n",
        "TypeError: expected a float value",
    ),
    (
        "unbox_bool_assign_neg_zero",
        _DYN_PICK
        + "b: bool = pick(-0.0)\n"
        "print(b)\n",
        "TypeError: expected a bool value",
    ),
    (
        "unbox_bool_assign_str",
        _DYN_PICK
        + "b: bool = pick('hi')\n"
        "print(b)\n",
        "TypeError: expected a bool value",
    ),
    (
        "unbox_bool_assign_int",
        _DYN_PICK
        + "b: bool = pick(1)\n"
        "print(b)\n",
        "TypeError: expected a bool value",
    ),
    (
        "iter_keys_list_int",
        _DYN_PICK
        + "print(list(pick(42)))\n",
        "TypeError: 'int' object is not iterable",
    ),
    (
        "iter_keys_tuple_int",
        _DYN_PICK
        + "print(tuple(pick(42)))\n",
        "TypeError: 'int' object is not iterable",
    ),
    (
        "iter_keys_set_int",
        _DYN_PICK
        + "print(set(pick(42)))\n",
        "TypeError: 'int' object is not iterable",
    ),
    (
        "iter_keys_for_int",
        _DYN_PICK
        + "for x in pick(42):\n"
        "    print(x)\n",
        "TypeError: 'int' object is not iterable",
    ),
    (
        "iter_keys_listcomp_int",
        _DYN_PICK
        + "print([x for x in pick(42)])\n",
        "TypeError: 'int' object is not iterable",
    ),
]


@pytest.mark.parametrize("plane", ["python", "selfhosted"])
@pytest.mark.parametrize("name,src", MATCH_CPYTHON, ids=[c[0] for c in MATCH_CPYTHON])
def test_wave3_runtime_matches_cpython(plane, name, src):
    py_rc, py_out = sem._cpython(src)
    assert py_rc == 0, f"CPython failed on {name}: {py_out!r}"
    rc, out = sem._plane(plane)(src)
    assert rc == 0, f"[{plane}] {name} failed (rc={rc}):\n{out}"
    assert out == py_out, (
        f"[{plane}] {name} mismatch:\n  got:      {out!r}\n  expected: {py_out!r}"
    )


@pytest.mark.parametrize("plane", ["python", "selfhosted"])
@pytest.mark.parametrize("name,src,expected_err", MUST_PANIC, ids=[c[0] for c in MUST_PANIC])
def test_wave3_runtime_must_panic(plane, name, src, expected_err):
    rc, out = sem._plane(plane)(src)
    assert rc is not None and rc != 0, (
        f"[{plane}] {name} unexpectedly succeeded with rc={rc}, stdout={out!r}"
    )
    assert expected_err in out, (
        f"[{plane}] {name} output missing {expected_err!r}:\n{out}"
    )
