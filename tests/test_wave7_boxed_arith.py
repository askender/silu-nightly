"""Wave 7: the boxed `**`, `& | ^` of two bool boxes and unary minus of
INT64_MIN - three wrong answers of the dynamic layer, the same on the
Python converter (`silu build`) and on the self-hosted twin (`siluc1`):

1. `**` on boxes computed EVERY pair through the double, whatever the
   tags: the payloads were loaded as doubles, libc pow gave the result
   and the int box was kept whenever that double "looked integral".
   `x: object = 3; x ** 37` printed 450283905890997376 for ...363,
   `7 ** 22` and `(-3) ** 39` were rounded the same way, `2 ** 63`
   saturated to INT64_MAX (fptosi of 9.22e18) and `2 ** 64` printed
   1.8446744073709552e+19 - numbers nobody asked for where CPython has
   the exact bigint. `pyobj_pow` now dispatches on the tags: both boxes
   int or bool with a non-negative exponent is the exact integer pow
   (`int_pow_checked` - the typed path's own loop), everything else is
   the checked float pow. A negative exponent with int boxes stays on
   the float path, and its result is a float box as in CPython:
   `1 ** -1` printed 1 where CPython prints 1.0 (the old "integral
   double" rule again).
2. `&`/`|`/`^` of two bool BOXES answered an int (`o: object = True;
   o & o` printed 1, `a = True; a &= True` printed 1, `xs[0] &= xs[1]`
   stored 0): the numeric-binop factory boxed every int result with
   create_int. Two bool boxes now answer the bool singleton; with an
   int on either side the result is an int, like every shift and like
   `+ - * //` of two bools. (The typed path was fixed in 1ae186f.)
3. unary minus of INT64_MIN wrapped: the int arm computed `sub i64 0,
   v` and printed -9223372036854775808 (CPython: 9223372036854775808,
   a bigint). It is now the typed arm's check: llvm.ssub.with.overflow
   and a loud OverflowError. The emitter lives in the runtime mixin and
   has a second caller, the opt-in dynamic backend (SiluToLLVMConverter,
   which has no typed mixin): its module carries the same arm.

Where CPython's answer needs more than 64 bits (or is a complex number)
the planes cannot give it: there the contract is the loud error the
TYPED path gives for the same value. That text is read from the typed
program on the same plane at test time - never spelled out here - and
every value comes from real CPython at test time.

Found while probing, NOT fixed here (outside this work's emitters) -
nothing below asserts them:
- `o: object = True; o << -1` is an unchecked shift in the dynamic
  runtime (`pyobj_shl` / `pyobj_shr` have none of the typed path's
  count rules): -9223372036854775808 on the Python converter, 0 on
  siluc1, `ValueError: negative shift count` in CPython;
- `o: object = True; o & 1.5` says `TypeError: unsupported operand
  types for bitand` where CPython names the operator and both types;
- `x **= 7` is not part of Silu (a compile-time refusal on every plane).
"""

import ast
import json
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

import llvmlite.binding as llvm
import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))

from silu.ir_generator import SiluIRGenerator  # noqa: E402
from silu.silu_ir_to_llvm import SiluToLLVMConverter  # noqa: E402
from tests import asan_programs as ap  # noqa: E402
from tests import test_semantics_vs_cpython as sem  # noqa: E402

asan_run = ap.asan_run

PLANES = ["python", "selfhosted"]
# asan_programs and the plain runs name the same two converters differently
SAME_CONVERTER = {"conv": "selfhosted", "pyll": "python"}
WORKERS = min(6, (os.cpu_count() or 2) * 2)

# ---------------------------------------------------------------------------
# 1. CPython raises: both planes raise the same error, same wording
# ---------------------------------------------------------------------------
# (id, source, the exception CPython raises) - the checked float pow
# reached through boxes: overflow, zero to a negative power (an int or
# bool zero too: CPython's message is the float one), a None operand
# (wave 6's check still in front of the new dispatch), unary minus of
# a non-number (the int arm's new check must not shadow it)
RAISE_CPYTHON = [
    ("pow_float_overflow", 'f: object = 2.0\nprint(f ** 10000)\n',
     "OverflowError: "),
    ("pow_float_overflow_runtime_exponent",
     'f: object = 2.0\ne = 10000\nprint(f ** e)\n', "OverflowError: "),
    ("pow_int_base_float_exponent_overflow",
     'x: object = 2\nprint(x ** 10000.0)\n', "OverflowError: "),
    ("pow_float_overflow_param",
     'def p(b: object, e: object) -> object:\n    return b ** e\n'
     'print(p(2.0, 20000))\n', "OverflowError: "),
    ("pow_float_zero_negative", 'z: object = 0.0\nprint(z ** -1)\n',
     "ZeroDivisionError: "),
    ("pow_int_zero_negative", 'x: object = 0\nprint(x ** -1)\n',
     "ZeroDivisionError: "),
    ("pow_bool_false_negative", 'f: object = False\nprint(f ** -1)\n',
     "ZeroDivisionError: "),
    ("pow_float_zero_negative_param",
     'def p(b: object, e: object) -> object:\n    return b ** e\n'
     'print(p(0.0, -2))\n', "ZeroDivisionError: "),
    ("pow_none_base", 'x = None\nprint(x ** 2)\n',
     "TypeError: "),
    ("pow_none_exponent", 'x: object = 2\ny = None\nprint(x ** y)\n',
     "TypeError: "),
    ("neg_list", 'xs = [1, 2]\nprint(-xs)\n', "TypeError: "),
    ("neg_none", 'x = None\nprint(-x)\n', "TypeError: "),
]

# ---------------------------------------------------------------------------
# 2. Outside the i64 / real-number range: CPython answers, the planes
#    are loud with the TYPED path's wording
# ---------------------------------------------------------------------------
# (id, boxed program, typed program that fails on the same value)
# CPython exits 0 on both programs (a bigint, or a complex number); each
# plane exits on its own on both, and says the same thing about both.
OUTSIDE_I64 = [
    ("pow_2_63", 'x: object = 2\nprint(x ** 63)\n',
     'n = 63\nprint(2 ** n)\n'),
    ("pow_2_64", 'x: object = 2\nprint(x ** 64)\n',
     'print(2 ** 64)\n'),
    ("pow_neg2_64", 'z: object = -2\nprint(z ** 64)\n',
     'print((-2) ** 64)\n'),
    ("pow_neg3_41", 'x: object = -3\nprint(x ** 41)\n',
     'print((-3) ** 41)\n'),
    ("pow_big_base_squared", 'x: object = 3037000500\nprint(x ** 2)\n',
     'n = 3037000500\nprint(n ** 2)\n'),
    ("pow_int_min_squared",
     'x: object = -9223372036854775808\nprint(x ** 2)\n',
     'n = -9223372036854775807 - 1\nprint(n ** 2)\n'),
    ("pow_runtime_exponent", 'x: object = 2\nn = 63\nprint(x ** n)\n',
     'n = 63\nprint(2 ** n)\n'),
    ("pow_runtime_exponent_neg_base",
     'z: object = -2\nn = 64\nprint(z ** n)\n',
     'n = 64\nprint((-2) ** n)\n'),
    ("pow_param",
     'def pw(b: object, e: object) -> object:\n    return b ** e\n'
     'print(pw(2, 63))\n',
     'n = 63\nprint(2 ** n)\n'),
    ("pow_elements", 'xs = [2, 64]\nprint(xs[0] ** xs[1])\n',
     'n = 64\nprint(2 ** n)\n'),
    ("pow_after_stdout",
     'y: object = 2\nprint("before", y ** 62)\nprint(y ** 63)\n'
     'print("after")\n',
     'n = 63\nprint("before", 2 ** 62)\nprint(2 ** n)\nprint("after")\n'),
    ("pow_float_negative_fractional", 'b: object = -2.0\nprint(b ** 0.5)\n',
     'print((-2.0) ** 0.5)\n'),
    ("neg_int_min", 'x: object = -9223372036854775808\nprint(-x)\n',
     'x: int = -9223372036854775808\nprint(-x)\n'),
    ("neg_int_min_element", 'xs = [-9223372036854775808]\nprint(-xs[0])\n',
     'x: int = -9223372036854775808\nprint(-x)\n'),
    ("neg_int_min_param",
     'def f(o: object) -> object:\n    return -o\n'
     'print(f(-9223372036854775808))\n',
     'x: int = -9223372036854775808\nprint(-x)\n'),
    ("neg_int_min_computed",
     'x: object = -9223372036854775807\ny = x - 1\nprint(-y)\n',
     'x: int = -9223372036854775807\ny = x - 1\nprint(-y)\n'),
    ("neg_int_min_twice",
     'x: object = -9223372036854775808\nprint(--x)\n',
     'x: int = -9223372036854775808\nprint(--x)\n'),
    ("neg_int_min_after_stdout",
     'print("before")\nx: object = -9223372036854775808\nprint(-x)\n'
     'print("after")\n',
     'print("before")\nx: int = -9223372036854775808\nprint(-x)\n'
     'print("after")\n'),
]


def _loud_class(cid):
    """The exception a program outside the range is loud with: the
    typed path's - an OverflowError, except the float pow's complex
    result, which is the typed float path's ValueError."""
    if cid.startswith("pow_float_negative"):
        return "ValueError: "
    return "OverflowError: "


# ---------------------------------------------------------------------------
# 3. Values: byte for byte CPython's
# ---------------------------------------------------------------------------
MATCH_CPYTHON = [
    # --- int ** int is exact, also above 2**53 (odd results the double
    # cannot hold)
    ("pow_obj_exact_3", 'x: object = 3\nprint(x ** 33, x ** 37)\n'),
    ("pow_obj_exact_7", 'x: object = 7\nprint(x ** 22)\n'),
    ("pow_obj_exact_neg3", 'x: object = -3\nprint(x ** 3, x ** 39)\n'),
    ("pow_obj_exact_odd_square", 'x: object = 3037000499\nprint(x ** 2)\n'),
    ("pow_obj_2_62", 'y: object = 2\nprint(y ** 62, y ** 61, y ** 0, y ** 1)\n'),
    ("pow_obj_neg2_63", 'z: object = -2\nprint(z ** 63, z ** 62, z ** 3)\n'),
    ("pow_obj_int_min_pow1",
     'x: object = -9223372036854775808\nprint(x ** 1, x ** 0)\n'),
    ("pow_obj_int_max_pow1",
     'x: object = 9223372036854775807\nprint(x ** 1, x ** 0)\n'),
    ("pow_obj_zero", 'x: object = 0\nprint(x ** 0, x ** 1, x ** 5)\n'),
    ("pow_obj_one_big_exponent",
     'x: object = 1\nn = 1000000000000\nprint(x ** n, (-x) ** (n + 1))\n'),
    ("pow_obj_runtime_exponent_62", 'y: object = 2\nn = 62\nprint(y ** n)\n'),
    ("pow_obj_runtime_exponent_37", 'x: object = 3\nn = 37\nprint(x ** n)\n'),
    ("pow_obj_runtime_exponent_neg_base",
     'z: object = -2\nn = 63\nprint(z ** n)\n'),
    ("pow_obj_param",
     'def pw(b: object, e: object) -> object:\n    return b ** e\n'
     'print(pw(3, 37), pw(2, 62), pw(-3, 39), pw(7, 22))\n'),
    ("pow_obj_param_unannotated",
     'def p(b, e):\n    return b ** e\nprint(p(3, 37), p(-3, 39), p(7, 22))\n'),
    ("pow_obj_elements", 'xs = [3, 37]\nys = [-3, 39]\n'
     'print(xs[0] ** xs[1], ys[0] ** ys[1])\n'),
    ("pow_obj_result_used",
     'x: object = 3\ny = x ** 33\nprint(y + 1, y * 2)\n'),
    ("pow_obj_in_list",
     'x: object = 3\nprint([x ** 33, x ** 37, 2.0 ** 2, True ** 2])\n'),
    ("pow_obj_chain", 'x: object = 3\nprint((x ** 2) ** 3, x ** 2 ** 2)\n'),
    # the boxed pow and the typed one agree on every pair of a grid
    # (all the results fit i64): 0 disagreements
    ("pow_grid_boxed_equals_typed",
     'def pw(b: object, e: object) -> object:\n    return b ** e\n'
     'bad = 0\n'
     'for b in range(-8, 9):\n'
     '    for e in range(0, 21):\n'
     '        if b ** e != pw(b, e):\n'
     '            bad = bad + 1\n'
     'print(bad)\n'),
    # --- a bool is an int
    ("pow_obj_bool_base", 't: object = True\nprint(t ** 5, t ** 0, t ** 1)\n'),
    ("pow_obj_bool_exponent",
     't: object = True\nx: object = 3\nprint(x ** t, 3 ** t)\n'),
    ("pow_obj_false",
     'f: object = False\nx: object = 3\nprint(f ** 0, f ** 3, x ** f)\n'),
    ("pow_obj_bool_both",
     't: object = True\nf: object = False\n'
     'print(t ** f, f ** t, t ** t, f ** f)\n'),
    ("pow_obj_bool_big_exponent",
     't: object = True\nprint(t ** 1000000000000, t ** 63)\n'),
    ("pow_obj_bool_param",
     'def p(b: object, e: object) -> object:\n    return b ** e\n'
     'print(p(True, 3), p(3, False), p(True, False), p(False, 0))\n'),
    # --- a float box on either side: the float pow, a float box
    ("pow_obj_float", 'f: object = 2.0\nprint(f ** 10, f ** -2, f ** 0.5)\n'),
    ("pow_obj_float_exponent",
     'x: object = 2\nprint(x ** 0.5, x ** 2.0, x ** 1.0)\n'),
    ("pow_obj_mixed",
     'x: object = 2\ng: object = 0.5\nprint(x ** g, g ** x, 1.0 ** x)\n'),
    ("pow_obj_float_bool_exponent",
     'f: object = 2.0\nt: object = True\nprint(f ** t, f ** False)\n'),
    ("pow_obj_float_runtime_exponent",
     'f: object = 2.0\ne = 10\nprint(f ** e, f ** -2)\n'),
    ("pow_obj_float_param",
     'def p(b: object, e: object) -> object:\n    return b ** e\n'
     'print(p(2.0, 2), p(2, 0.5), p(9, 0.5), p(2.0, True))\n'),
    # --- a negative exponent: a float box, whatever the base
    ("pow_obj_negative_exponent", 'x: object = 3\nprint(x ** -1, x ** -2)\n'),
    ("pow_obj_negative_exponent_unit_base",
     'x: object = 1\nprint(x ** -1, x ** -2)\n'),
    ("pow_obj_negative_exponent_minus_one",
     'x: object = -1\nprint(x ** -1, x ** -3)\n'),
    ("pow_obj_negative_exponent_runtime",
     'x: object = 2\nn = 0 - 1\nprint(x ** n)\n'),
    ("pow_obj_negative_exponent_runtime_neg_base",
     'x: object = -2\nn = 0 - 1\nprint(x ** n)\n'),
    ("pow_obj_negative_exponent_int_min",
     'x: object = -9223372036854775808\nprint(x ** -1)\n'),
    ("pow_obj_negative_float_exponent",
     'x: object = 3\nprint(x ** -0.5, x ** -1.5)\n'),
    ("pow_obj_float_negative_exponent",
     'f: object = 2.0\nprint(f ** -1, f ** -0.5, f ** 0)\n'),
    ("pow_obj_bool_negative_exponent",
     't: object = True\nprint(t ** -1, t ** -2)\n'),
    ("pow_obj_negative_exponent_param",
     'def p(b: object, e: object) -> object:\n    return b ** e\n'
     'print(p(2, -3), p(1, -5), p(-2, -2), p(2.0, -2))\n'),
    # --- & | ^ of two bools is a bool; bool with int an int
    ("bit_obj_pair",
     'o: object = True\np: object = False\nprint(o & p, o | p, o ^ o)\n'),
    ("bit_obj_and_all",
     't: object = True\nf: object = False\nprint(t & t, t & f, f & t, f & f)\n'),
    ("bit_obj_or_all",
     't: object = True\nf: object = False\nprint(t | t, t | f, f | t, f | f)\n'),
    ("bit_obj_xor_all",
     't: object = True\nf: object = False\nprint(t ^ t, t ^ f, f ^ t, f ^ f)\n'),
    ("bit_obj_mixed_int",
     'o: object = True\nprint(o & 1, 1 & o, o | 0, 0 | o, o ^ 1, 1 ^ o)\n'),
    ("bit_obj_mixed_int_big",
     'o: object = True\n'
     'print(o & 3, 3 & o, o | 2, 2 | o, o ^ 5, 5 ^ o, o ^ 6)\n'),
    ("bit_obj_shifts",
     'o: object = True\nf: object = False\n'
     'print(o << 1, o >> 1, f << 5, f >> 3, o << f, f << o)\n'),
    ("bit_obj_arithmetic",
     'o: object = True\np: object = False\n'
     'print(o + o, o - o, o * p, o // o, o + p, p - o)\n'),
    ("bit_obj_result_used",
     'o: object = True\nr = o & o\nprint(r, not r, r == True)\n'
     'q = o & (o == False)\nprint(q, not q)\n'),
    ("bit_obj_in_containers",
     'o: object = True\np: object = False\n'
     'print([o & p, o | p, o ^ o], (o & p, o | p))\n'),
    ("bit_obj_dict_value",
     'd = {"k": True, "j": False}\nd["k"] &= False\nd["j"] |= True\nprint(d)\n'),
    ("bit_obj_chain",
     'o: object = True\np: object = False\n'
     'print(o & o & o, o | p | p, o ^ o ^ o, o & (p | o))\n'),
    ("bit_obj_condition",
     'o: object = True\np: object = False\n'
     "if o & p:\n    print('yes')\nelse:\n    print('no')\n"
     "if o | p:\n    print('yes2')\n"),
    ("bit_obj_text",
     'o: object = True\np: object = False\nr = o & p\ns = o | p\n'
     'print(str(r), repr(s), f"{r}{s}")\n'),
    ("bit_obj_ints_unchanged",
     'a: object = 6\nb: object = 3\nprint(a & b, a | b, a ^ b, -a & b)\n'),
    ("bit_obj_negative_ints",
     'a: object = -6\nb: object = 3\nprint(a & b, a | b, a ^ b)\n'),
    ("bit_obj_comparisons_unchanged",
     'o: object = True\np: object = False\n'
     'print(o == p, o < p, o > p, o <= o, o != p, o & p == False, o | p == True)\n'),
    ("bit_obj_param_unannotated",
     'def f(a, b):\n    return a & b, a | b, a ^ b\n'
     'print(f(True, False), f(False, False), f(True, True))\n'),
    ("bit_obj_param_object",
     'def f(a: object, b: object):\n    print(a & b, a | b, a ^ b)\n'
     'f(True, False)\nf(False, False)\nf(True, 3)\n'),
    ("bit_dyn_global_and",
     'a = True\na &= True\nprint(a)\nb = True\nb &= False\nprint(b)\n'),
    ("bit_dyn_global_or",
     'a = False\na |= True\nprint(a)\nb = False\nb |= False\nprint(b)\n'),
    ("bit_dyn_global_xor",
     'a = True\na ^= True\nprint(a)\nb = True\nb ^= False\nprint(b)\n'),
    ("bit_dyn_global_mixed",
     'a = True\na &= 3\nprint(a)\nb = 5\nb &= True\nprint(b)\n'),
    ("bit_dyn_element_and", 'xs = [True, False]\nxs[0] &= xs[1]\nprint(xs)\n'),
    ("bit_dyn_element_or", 'ys = [True, False]\nys[1] |= ys[0]\nprint(ys)\n'),
    ("bit_dyn_element_xor", 'zs = [True, True]\nzs[0] ^= zs[1]\nprint(zs)\n'),
    ("bit_typed_bools_unchanged",
     'print(True & True, True | False, True ^ True)\n'),
    # --- unary minus
    ("neg_obj_int_min_plus_one",
     'x: object = -9223372036854775807\nprint(-x, -(-x))\n'),
    ("neg_obj_int_max", 'x: object = 9223372036854775807\nprint(-x)\n'),
    ("neg_obj_float", 'x: object = 2.5\nprint(-x, -(-x))\n'),
    ("neg_obj_float_zero", 'z: object = 0.0\nprint(-z, -(-z))\n'),
    ("neg_obj_bool",
     'x: object = True\nprint(-x, -(-x))\ny: object = False\nprint(-y)\n'),
    ("neg_obj_param",
     'def f(o):\n    return -o\n'
     'print(f(5), f(-5), f(2.5), f(True), f(-9223372036854775807))\n'),
    ("neg_obj_param_object",
     'def f(o: object):\n    print(-o)\nf(5)\nf(-9223372036854775807)\n'
     'f(2.5)\nf(False)\n'),
    ("neg_obj_result_used",
     'x: object = 5\ny = -x\nprint(y + 1, y, y * 2)\n'),
    ("neg_obj_reassigned",
     'x: object = 5\nx = -x\nprint(x)\nx = -x\nprint(x)\n'),
    ("neg_obj_double", 'x: object = -9223372036854775807\nprint(--x)\n'),
    ("neg_obj_element", 'xs = [-9223372036854775807]\nprint(-xs[0])\n'),
]

# ---------------------------------------------------------------------------
# 4. Real ASan on the new run-time paths: passing and panicking
# ---------------------------------------------------------------------------
# (id, source) - CPython exits 0: the planes match it byte for byte;
# CPython raises: the planes say the same
ASAN_CASES = [
    ("asan_pow_int_pass",
     'def pw(b: object, e: object) -> object:\n    return b ** e\n'
     'print(pw(3, 37), pw(2, 62), pw(-3, 39), pw(True, 5), pw(3, False), pw(7, 22))\n'),
    ("asan_pow_int_elements",
     'xs = [3, 37]\nys = [-3, 39]\nprint(xs[0] ** xs[1], ys[0] ** ys[1])\n'),
    ("asan_pow_negative_exponent_pass",
     'def pw(b: object, e: object) -> object:\n    return b ** e\n'
     'print(pw(3, -1), pw(1, -1), pw(-2, -2), pw(True, -1), pw(2.0, -2))\n'),
    ("asan_pow_float_pass",
     'def pw(b: object, e: object) -> object:\n    return b ** e\n'
     'print(pw(2.0, 10), pw(2, 0.5), pw(2.0, -2), pw(2, 2.0))\n'),
    ("asan_pow_float_overflow", 'x: object = 2.0\nprint(x ** 10000)\n'),
    ("asan_pow_int_zero_negative", 'x: object = 0\nprint(x ** -1)\n'),
    ("asan_bit_bools_pass",
     'o: object = True\np: object = False\n'
     'print(o & p, o | p, o ^ o, o & 1, o << 1, o + o)\n'),
    ("asan_bit_bool_aug",
     'a = True\na &= True\na |= False\na ^= True\n'
     'xs = [True, False]\nxs[0] &= xs[1]\nprint(a, xs)\n'),
    ("asan_neg_numbers_pass",
     'def f(o):\n    return -o\n'
     'print(f(3), f(2.5), f(True), f(-7), f(-0.0), f(-9223372036854775807))\n'),
    ("asan_neg_list", 'xs = [1, 2]\nprint(-xs)\n'),
    ("asan_neg_none", 'x = None\nprint(-x)\n'),
    ("asan_neg_stdout_then_panic", "print('a')\nxs = [1, 2]\nprint(-xs)\n"),
]

# (id, source, typed program) - as OUTSIDE_I64, under the sanitizer: a
# loud, explained exit, no report, the same bytes as the plain build
ASAN_LOUD = [
    ("asan_pow_int_overflow", 'x: object = 2\nprint(x ** 63)\n',
     'n = 63\nprint(2 ** n)\n'),
    ("asan_pow_int_overflow_runtime",
     'x: object = 2\nn = 64\nprint(x ** n)\n',
     'n = 64\nprint(2 ** n)\n'),
    ("asan_pow_int_min_squared",
     'x: object = -9223372036854775808\nprint(x ** 2)\n',
     'n = -9223372036854775807 - 1\nprint(n ** 2)\n'),
    ("asan_pow_float_negative_fractional",
     'x: object = -2\nprint(x ** 0.5)\n',
     'print((-2.0) ** 0.5)\n'),
    ("asan_neg_int_min", 'x: object = -9223372036854775808\nprint(-x)\n',
     'x: int = -9223372036854775808\nprint(-x)\n'),
    ("asan_neg_int_min_param",
     'def f(o: object) -> object:\n    return -o\n'
     'print(f(-9223372036854775808))\n',
     'x: int = -9223372036854775808\nprint(-x)\n'),
    ("asan_neg_int_min_in_list",
     'xs = [-9223372036854775808]\nprint(-xs[0])\n',
     'x: int = -9223372036854775808\nprint(-x)\n'),
    ("asan_neg_int_min_stdout_then_panic",
     "print('a')\nx: object = -9223372036854775808\nprint(-x)\n",
     "print('a')\nx: int = -9223372036854775808\nprint(-x)\n"),
]

# every changed shape in one module: the two converter planes must emit
# the same bytes for it (the ll gate's comparison, off the corpus)
ALL_SHAPES_SRC = (
    "def pw(b: object, e: object) -> object:\n    return b ** e\n"
    "def neg(o: object) -> object:\n    return -o\n"
    "x: object = 3\n"
    "y: object = 2\n"
    "f: object = 2.0\n"
    "t: object = True\n"
    "u: object = False\n"
    "print(pw(3, 37), pw(2, 62), x ** -1, f ** 10, t ** 5, x ** t)\n"
    "print(t & u, t | u, t ^ t, t & 1, u << 1, t + t, t - t)\n"
    "print(neg(x), neg(f), neg(t))\n"
    "a = True\n"
    "a &= True\n"
    "print(a)\n"
    "xs = [True, False]\n"
    "xs[0] &= xs[1]\n"
    "print(xs)\n"
)

# the modules the structural assertions read
STRUCT_POW_SRC = ("x: object = 2\nn = 64\n"
                  "print(x ** 63, x ** n, 2.0 ** n, x ** -1)\n")
STRUCT_TYPED_POW_SRC = "n = 64\nprint(2 ** n)\n"
STRUCT_NEG_SRC = "def f(o):\n    return -o\nx: object = 5\nprint(f(x))\n"
STRUCT_PLAIN_SRC = "print([1] ** [2])\n"
STRUCT_TAGGED_SRC = 'n: int = 3\nv: Json = json_int(n * 2)\nprint(json_tag(v), n)\n'

STRUCT_SOURCES = [
    ("pow", STRUCT_POW_SRC), ("typed_pow", STRUCT_TYPED_POW_SRC),
    ("neg", STRUCT_NEG_SRC), ("plain", STRUCT_PLAIN_SRC),
    ("tagged", STRUCT_TAGGED_SRC),
]

# the numeric binops whose int result is an int box, never a bool
INT_RESULT_OPS = ("pyobj_shl", "pyobj_shr", "pyobj_add", "pyobj_sub",
                  "pyobj_mul", "pyobj_floordiv", "pyobj_mod", "pyobj_truediv")
BOOL_RESULT_OPS = ("pyobj_bitand", "pyobj_bitor", "pyobj_bitxor")

_LINE_SUFFIX = re.compile(r" \(line \d+\)$")
# an SSA name: %".14" (the quotes are part of the capture)
_SSA = r'%("\.\d+")'
_SSA_IN_TEXT = re.compile(r'%"\.\d+"')
# the pow loop's panic blocks are numbered in a user function (its
# negative-exponent check comes first): panic_bad.1
_PANIC_LABEL = re.compile(r'%"(panic_(?:bad|ok))(?:\.\d+)?"')
# plain text of the module (escaped where a pattern needs it)
_BOX = "{i32, i8*}*"
_BOOL_BOX = 'call {i32, i8*}* @"create_bool"('
_INT_BOX = 'call {i32, i8*}* @"create_int"('
_FLOAT_BOX = 'call {i32, i8*}* @"create_float"('


def _host_independent(text):
    """The target triple and datalayout lines come from the HOST (the
    snapshot was extracted on an arm64 mac; a linux CI host emits linux
    lines there - the same normalisation as the ll gate's
    `diff_harness._canonical_ll`): environment, not converter semantics."""
    out = []
    for line in text.split("\n"):
        if (line.startswith("target triple = ")
                or line.startswith("target datalayout = ")):
            out.append(line.split(" = ", 1)[0] + " = <host>")
        else:
            out.append(line)
    return "\n".join(out)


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


def _assert_cpythons_error(res, cid, exc):
    """CPython raises; each plane ran, exited on its own (no signal, no
    refusal), printed what CPython printed before raising, and said
    what CPython said."""
    c_rc, c_out, c_err = res["cpy"]
    assert c_rc != 0 and c_err.startswith(exc), (
        f"{cid}: expected a CPython {exc.strip()}, got rc={c_rc} err={c_err!r}")
    for plane in PLANES:
        rc, out = res[plane]
        assert rc is not None and rc > 0, (
            f"{cid} [{plane}]: expected a loud run-time error, got rc={rc} "
            f"out={out!r}")
        prefix, panic = _split_runtime_panic(out)
        assert prefix == c_out, (
            f"{cid} [{plane}]: stdout before the error {prefix!r} "
            f"!= CPython {c_out!r}")
        assert panic == c_err, (
            f"{cid} [{plane}]: {panic!r} != CPython {c_err!r}")


def _typed_panic(res, plane, cid):
    """(stdout before the panic, panic text) of the typed reference
    program of `cid` on one plane: it must be loud."""
    rc, out = res["typed"][plane]
    assert rc is not None and rc > 0, (
        f"{cid} [{plane}]: the typed reference did not fail, got rc={rc} "
        f"{out!r}")
    return _split_runtime_panic(out)


@pytest.fixture(scope="module")
def plain_results():
    """CPython and both compiled planes for every non-ASan program. For
    every program that must copy the typed path's wording, `res["typed"]`
    is the same three runs of its typed reference program."""
    sem._ensure_siluc1()
    jobs = {}
    for group, cases in (("raise", [c[:2] for c in RAISE_CPYTHON]),
                         ("ok", MATCH_CPYTHON),
                         ("loud", [c[:2] for c in OUTSIDE_I64]),
                         ("asan", ASAN_CASES),
                         ("asan_loud", [c[:2] for c in ASAN_LOUD]),
                         ("shape", [("all_shapes", ALL_SHAPES_SRC)])):
        for case in cases:
            jobs[(group, case[0])] = case[1]
    for cid, _boxed, typed in OUTSIDE_I64:
        jobs[("typed", cid)] = typed
    for cid, _boxed, typed in ASAN_LOUD:
        jobs[("typed", cid)] = typed

    def run_one(item):
        key, src = item
        return key, {"cpy": _cpython(src),
                     "python": sem._build_and_run(src),
                     "selfhosted": sem._selfhosted_and_run(src)}

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        results = dict(ex.map(run_one, jobs.items()))
    references = {key[1]: results.pop(key) for key in list(results)
                  if key[0] == "typed"}
    for (group, cid), res in results.items():
        if cid in references:
            res["typed"] = references[cid]
    return results


@pytest.mark.parametrize("cid,src,exc", RAISE_CPYTHON,
                         ids=[c[0] for c in RAISE_CPYTHON])
def test_cpythons_error_in_cpythons_words(plain_results, cid, src, exc):
    _assert_cpythons_error(plain_results[("raise", cid)], cid, exc)


@pytest.mark.parametrize("plane", PLANES)
def test_every_changed_shape_in_one_module(plain_results, plane):
    res = plain_results[("shape", "all_shapes")]
    assert res["cpy"][0] == 0, res["cpy"][2]
    assert res[plane] == (0, res["cpy"][1]), (
        f"[{plane}]: {res[plane]!r} != CPython {(0, res['cpy'][1])!r}")


@pytest.mark.parametrize("cid,src", MATCH_CPYTHON,
                         ids=[c[0] for c in MATCH_CPYTHON])
@pytest.mark.parametrize("plane", PLANES)
def test_values_match_cpython(plain_results, cid, src, plane):
    res = plain_results[("ok", cid)]
    c_rc, c_out, c_err = res["cpy"]
    assert c_rc == 0, f"{cid}: CPython failed: {c_err}"
    assert res[plane] == (0, c_out), (
        f"{cid} [{plane}]: {res[plane]!r} != CPython {(0, c_out)!r}")


@pytest.mark.parametrize("cid,boxed,typed", OUTSIDE_I64,
                         ids=[c[0] for c in OUTSIDE_I64])
@pytest.mark.parametrize("plane", PLANES)
def test_outside_i64_is_the_typed_paths_loud_error(
        plain_results, cid, boxed, typed, plane):
    """CPython answers a bigint (or a complex number) and exits 0. The
    plane cannot: it must stop on its own and say exactly what its typed
    path says about the same value - the wording is read from the typed
    program, never spelled out here - instead of a number of its own."""
    res = plain_results[("loud", cid)]
    c_rc, c_out, c_err = res["cpy"]
    assert c_rc == 0, f"{cid}: CPython failed: {c_err}"
    typed_prefix, typed_panic = _typed_panic(res, plane, cid)
    assert typed_panic.startswith(_loud_class(cid)), (cid, plane, typed_panic)
    rc, out = res[plane]
    assert rc is not None and rc > 0, (
        f"{cid} [{plane}]: expected the loud error, got rc={rc} out={out!r}")
    prefix, panic = _split_runtime_panic(out)
    assert panic == typed_panic, (
        f"{cid} [{plane}]: {panic!r}, the typed path says {typed_panic!r}")
    # what ran before the error did what the typed program did, and
    # stopped where CPython goes on to the bigint
    assert prefix == typed_prefix, (
        f"{cid} [{plane}]: stdout before the error {prefix!r}, the typed "
        f"path printed {typed_prefix!r}")
    assert c_out.startswith(prefix), (
        f"{cid} [{plane}]: printed {prefix!r}, CPython prints {c_out!r}")


# ---------------------------------------------------------------------------
# 5. Real ASan on both planes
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
             for cid, src in ASAN_CASES + [c[:2] for c in ASAN_LOUD]]
    built = ap.build_cells(cells)
    yield built
    ap.discard(built)


@pytest.mark.parametrize("cid,src", ASAN_CASES, ids=[c[0] for c in ASAN_CASES])
@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_new_paths_are_asan_clean(
        asan_built, plain_results, cid, src, plane):
    _work, asan_bin, plain_bin = asan_built[(cid, plane)]
    c_rc, c_out, c_err = plain_results[("asan", cid)]["cpy"]
    result = asan_run.run(asan_bin, b"", timeout=120)
    assert result.kind is None, (
        f"{cid} [{plane}]: ASan reported {result.summary}\n{result.stderr[-2000:]}")
    plain = ap.run_plain(plain_bin, b"")
    assert (result.returncode, result.stdout) == plain, (
        f"{cid} [{plane}]: ASan {(result.returncode, result.stdout)!r} "
        f"!= plain {plain!r}")
    out = result.stdout.decode("utf-8", "replace")
    if c_rc == 0:
        assert result.returncode == 0 and out == c_out, (
            f"{cid} [{plane}]: {result.returncode} {out!r} != CPython {c_out!r}")
    else:
        assert c_err.startswith(("TypeError: ", "OverflowError: ",
                                 "ZeroDivisionError: ")), c_err
        assert result.returncode is not None and result.returncode > 0, (
            f"{cid} [{plane}]: expected the loud error, got {result.returncode}")
        prefix, panic = _split_runtime_panic(out)
        assert (prefix, panic) == (c_out, c_err), (
            f"{cid} [{plane}]: {(prefix, panic)!r} != CPython {(c_out, c_err)!r}")


@pytest.mark.parametrize("cid,src,typed", ASAN_LOUD, ids=[c[0] for c in ASAN_LOUD])
@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_loud_paths_are_asan_clean(
        asan_built, plain_results, cid, src, typed, plane):
    """The overflow panics of int_pow_checked and of the unary minus,
    and the float pow's complex result: no report, a loud explained
    exit, the plain build's bytes, the typed path's text."""
    _work, asan_bin, plain_bin = asan_built[(cid, plane)]
    result = asan_run.run(asan_bin, b"", timeout=120)
    assert result.kind is None, (
        f"{cid} [{plane}]: ASan reported {result.summary}\n{result.stderr[-2000:]}")
    plain = ap.run_plain(plain_bin, b"")
    assert (result.returncode, result.stdout) == plain, (
        f"{cid} [{plane}]: ASan {(result.returncode, result.stdout)!r} "
        f"!= plain {plain!r}")
    out = result.stdout.decode("utf-8", "replace")
    assert result.returncode is not None and result.returncode > 0, (
        f"{cid} [{plane}]: expected the loud error, got {result.returncode}")
    got = _split_runtime_panic(out)
    # the typed reference ran on the same converter under its other name
    want = _typed_panic(plain_results[("asan_loud", cid)],
                        SAME_CONVERTER[plane], cid)
    assert got == want, (
        f"{cid} [{plane}]: {got!r}, the typed path says {want!r}")


# ---------------------------------------------------------------------------
# 6. Structure of the emitted code
# ---------------------------------------------------------------------------
def _function_text(ll, name):
    """The body lines of `define ... @"name"(...) { ... }`."""
    m = re.search(r'^define [^\n]*@"%s"\([^\n]*\)\n\{\n(.*?)\n\}\n'
                  % re.escape(name), ll, re.S | re.M)
    assert m, f"function {name} is not emitted"
    return m.group(1)


def _function_args(ll, name):
    """The argument registers of a runtime function, in order."""
    m = re.search(r'^define [^\n]*@"%s"\(([^\n]*)\)\n\{' % re.escape(name),
                  ll, re.M)
    assert m, f"function {name} is not emitted"
    return ["%" + arg for arg in re.findall(_SSA, m.group(1))]


def _lines(body):
    return [ln.strip() for ln in body.split("\n") if ln.strip()]


def _blocks(body):
    """[(label, [instruction lines])] in order; a block runs up to the
    next label, the last one to the end of the function."""
    blocks = []
    for ln in _lines(body):
        if ln.endswith(":"):
            blocks.append((ln[:-1], []))
        else:
            assert blocks, f"instruction before the first label: {ln}"
            blocks[-1][1].append(ln)
    return blocks


def _defined(line):
    """The SSA name an instruction defines (`%".14"`); None for a void one."""
    m = re.match(r"^" + _SSA + r" = ", line)
    return "%" + m.group(1) if m else None


def _body_of(line):
    """The instruction without the name it defines: `= icmp eq i32 ...`
    for one that defines a name, the whole line for a void one."""
    name = _defined(line)
    return line[len(name):].lstrip() if name else line


def _one(instructions, pattern):
    """The SSA name defined by the ONE instruction of `instructions`
    that `pattern` matches completely (the pattern starts with the name
    group of _SSA)."""
    found = [_defined(ln) for ln in instructions
             if re.fullmatch(pattern, ln)]
    assert len(found) == 1, (pattern, found, instructions)
    return found[0]


def _field(instructions, box, index):
    """The i8* register holding field `index` (0: the tag, 1: the data
    pointer) of the box `box`, a function argument."""
    return _one(instructions, r"^" + _SSA + r" = getelementptr \{i32, i8\*\}, "
                + re.escape(_BOX) + r" " + re.escape(box)
                + ", i32 0, i32 " + str(index))


def _block_of_field(blocks, box, index):
    """The label of the block that addresses field `index` of `box`.
    The entry block until 2026-12-24; since the null guard the entry
    block of a binary runtime function only branches, and the operands'
    fields are addressed in the block it lets a non-null box through
    to."""
    pattern = (r"^" + _SSA + r" = getelementptr \{i32, i8\*\}, "
               + re.escape(_BOX) + r" " + re.escape(box)
               + ", i32 0, i32 " + str(index) + r"$")
    for label, ins in blocks.items():
        if any(re.fullmatch(pattern, ln) for ln in ins):
            return label
    raise AssertionError(
        "no block addresses field {} of {}".format(index, box))


def _tag_word(instructions, box):
    """The i32 register holding the tag word of the box `box`."""
    return _one(instructions, r"^" + _SSA + r" = load i32, i32\* "
                + re.escape(_field(instructions, box, 0)))


def _payload_i64(instructions, box):
    """The i64 register holding the int payload of the box `box`: its
    data pointer bitcast to i64*, then a load."""
    data = _one(instructions, r"^" + _SSA + r" = load i8\*, i8\*\* "
                + re.escape(_field(instructions, box, 1)))
    as_i64 = _one(instructions, r"^" + _SSA + r" = bitcast i8\* "
                  + re.escape(data) + r" to i64\*")
    return _one(instructions, r"^" + _SSA + r" = load i64, i64\* "
                + re.escape(as_i64))


def _called(body):
    """The functions `body` calls, in order."""
    return re.findall(r'@"([^"]+)"\(', body)


def _string_globals(body):
    """The string globals `body` references."""
    return set(re.findall(r'\* @"(str\.[^"]+)"', body))


def _global_text(ll, name):
    """The text of a string global of the module."""
    m = re.search(r'^@"%s" = constant \[\d+ x i8\] c"(.*)"$'
                  % re.escape(name), ll, re.M)
    assert m, f"global {name} is not defined"
    return m.group(1).replace("\\'", "'").rstrip("\\00")


def _pow_loop_shape(body):
    """The pow loop of a function, block by block, the way two emitters
    of ONE loop must agree on it: from pow_loop on, every pow_* and
    panic_* block - SSA numbers and panic-label suffixes erased (in a
    user function the typed path's negative-exponent check numbers
    them), pow_end cut after its load (a user function goes on to use
    the result there)."""
    blocks = _blocks(body)
    labels = [label for label, _ins in blocks]
    assert "pow_loop" in labels, labels
    out = []
    for label, ins in blocks[labels.index("pow_loop"):]:
        if not (label.startswith("pow_") or label.startswith("panic_")):
            break
        if label == "pow_end":
            ins = ins[:1]
        out.append(re.sub(r"^(panic_(?:bad|ok))(\.\d+)?$", r"\1", label) + ":")
        for ln in ins:
            out.append(_PANIC_LABEL.sub(r'%"\1"',
                                        _SSA_IN_TEXT.sub('%"_"', ln)))
    return "\n".join(out)


def _block_making(blocks, box_call):
    """The one block that makes a box with `box_call`."""
    found = [label for label, ins in blocks.items()
             if any(box_call in ln for ln in ins)]
    assert len(found) == 1, (box_call, found)
    return found[0]


@pytest.fixture(scope="module")
def modules():
    """{name: {plane: module text}} for the structural sources."""
    out = {}
    for name, src in STRUCT_SOURCES:
        out[name] = {plane: ap.plane_ll(plane, src.encode("utf-8"))
                     for plane in ap.PLANE_NAMES}
    return out


@pytest.fixture(scope="module")
def snapshot():
    """The Rust oracle's runtime prefix snapshots, host independent."""
    with open(os.path.join(REPO, "reference", "rust", "const_prefix.ll"),
              encoding="utf-8") as h:
        const = _host_independent(h.read())
    with open(os.path.join(REPO, "reference", "rust", "tagged_prefix.ll"),
              encoding="utf-8") as h:
        return const, _host_independent(h.read())


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_boxed_pow_dispatches_on_the_tags(modules, plane):
    """No pair goes through the double and back. int/bool boxes with a
    non-negative exponent are the exact integer pow in an int box;
    everything else is the checked float pow in a float box. The old
    body loaded every payload as two doubles, called float_pow_checked
    on them, turned the result back with fptosi and SELECTED between an
    int box and a float box."""
    ll = modules["pow"][plane]
    body = _function_text(ll, "pyobj_pow")
    base, exp = _function_args(ll, "pyobj_pow")
    blocks = _blocks(body)
    assert [label for label, _ins in blocks] == [
        "entry", "pow_exp_int", "pow_float", "pow_int"], blocks
    blocks = dict(blocks)
    # the double is never turned back into an int, and no box is chosen
    # by a select; the only selects left are the float path's payload
    # loaders (double out of a float or an int box)
    assert "fptosi" not in body, "the int box was made from the double"
    selects = [_body_of(ln) for _label, ins in blocks.items() for ln in ins
               if " = select " in ln]
    assert len(selects) == 2 and all(
        s.startswith("= select  i1 %") and s.count(", double %") == 2
        for s in selects), selects
    assert _called(body) == [
        "pyobj_pow_check", "float_pow_checked", "create_float",
        "int_pow_checked", "create_int"], _called(body)

    # entry: wave 6's operand check first, then "the exponent is a
    # float" decides between the float path and the int/bool exponent
    entry = blocks["entry"]
    assert entry[0] == ("call void @\"pyobj_pow_check\"(" + _BOX + " " + base
                        + ", " + _BOX + " " + exp + ")"), entry[0]
    base_tag, exp_tag = _tag_word(entry, base), _tag_word(entry, exp)
    exp_is_float = _one(entry, r"^" + _SSA + r" = icmp eq i32 "
                        + re.escape(exp_tag) + ", 1")
    assert entry[-1] == ("br i1 " + exp_is_float
                         + ', label %"pow_float", label %"pow_exp_int"'), entry[-1]

    # pow_exp_int: the exponent as an i64; a float BASE or a NEGATIVE
    # exponent takes the float path, everything else the int path
    gate = blocks["pow_exp_int"]
    exp_i64 = _payload_i64(gate, exp)
    base_is_float = _one(gate, r"^" + _SSA + r" = icmp eq i32 "
                         + re.escape(base_tag) + ", 1")
    exp_negative = _one(gate, r"^" + _SSA + r" = icmp slt i64 "
                        + re.escape(exp_i64) + ", 0")
    to_float = _one(gate, r"^" + _SSA + r" = or i1 "
                    + re.escape(base_is_float) + ", " + re.escape(exp_negative))
    assert gate[-4] == (base_is_float + " = icmp eq i32 " + base_tag + ", 1")
    assert gate[-3] == (exp_negative + " = icmp slt i64 " + exp_i64 + ", 0")
    assert gate[-2] == (to_float + " = or i1 " + base_is_float + ", "
                        + exp_negative)
    assert gate[-1] == ("br i1 " + to_float
                        + ', label %"pow_float", label %"pow_int"'), gate[-1]

    # the float path: the CHECKED pow, one float box
    float_ins = blocks["pow_float"]
    assert _called("\n".join(float_ins)) == ["float_pow_checked", "create_float"]
    powed = _one(float_ins, r"^" + _SSA + r" = call double @"
                 r'"float_pow_checked"\(double %"\.\d+", double %"\.\d+"\)')
    boxed = _one(float_ins, r"^" + _SSA + r" = " + re.escape(_FLOAT_BOX)
                 + r'double %"\.\d+"\)')
    assert float_ins[-2] == (boxed + " = " + _FLOAT_BOX + "double " + powed + ")")
    assert float_ins[-1] == "ret " + _BOX + " " + boxed

    # the int path: both payloads as i64, the exact pow, one int box
    int_ins = blocks["pow_int"]
    assert not any("double" in ln for ln in int_ins), int_ins
    assert _called("\n".join(int_ins)) == ["int_pow_checked", "create_int"]
    base_i64 = _payload_i64(int_ins, base)
    powed = _one(int_ins, r"^" + _SSA
                 + r' = call i64 @"int_pow_checked"\(i64 %"\.\d+", i64 %"\.\d+"\)')
    boxed = _one(int_ins, r"^" + _SSA + r" = " + re.escape(_INT_BOX)
                 + r'i64 %"\.\d+"\)')
    assert int_ins[-3] == (powed + ' = call i64 @"int_pow_checked"(i64 '
                           + base_i64 + ", i64 " + exp_i64 + ")")
    assert int_ins[-2] == (boxed + " = " + _INT_BOX + "i64 " + powed + ")")
    assert int_ins[-1] == "ret " + _BOX + " " + boxed


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_int_pow_checked_is_the_typed_loop(modules, plane):
    """int_pow_checked IS the typed path's loop: the same blocks,
    instruction for instruction. One emitter (_emit_int_pow_loop)
    serves the typed path, which inlines it in the user function, and
    the boxed `**`, which calls it - the boxed pow cannot drift from the
    typed one. Before: no such function; the boxed pow was a detour
    through the double."""
    ll = modules["typed_pow"][plane]
    runtime = _function_text(ll, "int_pow_checked")
    typed = _function_text(ll, "main")
    shape = _pow_loop_shape(runtime)
    assert shape == _pow_loop_shape(typed), (
        "int_pow_checked and the typed loop in main differ:\n" + shape
        + "\n--- main ---\n" + _pow_loop_shape(typed))
    # exponentiation by squaring: six blocks, two checked products, two
    # panics
    assert [ln for ln in shape.split("\n") if ln.endswith(":")] == [
        "pow_loop:", "pow_body:", "pow_odd:", "pow_shift:", "pow_square:",
        "pow_end:", "panic_bad:", "panic_ok:", "panic_bad:", "panic_ok:"], shape
    assert shape.count('@"llvm.smul.with.overflow.i64"(') == 2, shape
    assert shape.count('@"silu_panic"(') == 2, shape
    # every product is checked: no bare mul, no pow, no double at all
    for opcode in (" mul ", " call double ", " sitofp ", " fptosi "):
        assert opcode not in runtime, opcode
    # both panics carry the one message, and it is the typed path's
    assert _string_globals(runtime) == {
        "str.OverflowError_3a_20integer_20overflow_20in_20mul"}, _string_globals(runtime)
    assert _string_globals(shape) == _string_globals(_pow_loop_shape(typed))
    assert _global_text(
        ll, "str.OverflowError_3a_20integer_20overflow_20in_20mul"
    ) == "OverflowError: integer overflow in mul"
    # the three loop slots live in the entry block, and only there
    blocks = _blocks(runtime)
    assert blocks[0][0] == "entry", blocks[0]
    assert [ln for _label, ins in blocks for ln in ins if " = alloca " in ln] == [
        '%"pow_base" = alloca i64', '%"pow_exp" = alloca i64',
        '%"pow_res" = alloca i64']
    assert all(" = alloca " not in ln for _label, ins in blocks[1:]
               for ln in ins)


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_bit_operations_of_two_bools_answer_a_bool(modules, plane):
    """`& | ^`: one bool box, made only when BOTH tags are the bool tag
    (3); one int box for every other pair. Shifts and + - * // % / of
    bools stay int boxes, as in CPython."""
    ll = modules["pow"][plane]
    for name in BOOL_RESULT_OPS:
        body = _function_text(ll, name)
        left, right = _function_args(ll, name)
        assert body.count(_BOOL_BOX) == 1, name
        assert body.count(_INT_BOX) == 1, name
        blocks = dict(_blocks(body))
        # the tags are read where the entry's null guard lets a
        # non-null box through, not in the entry block itself
        loads = blocks[_block_of_field(blocks, left, 0)]
        left_tag, right_tag = (_tag_word(loads, left),
                               _tag_word(loads, right))
        bool_block = _block_making(blocks, _BOOL_BOX)
        int_block = _block_making(blocks, _INT_BOX)
        # exactly one block branches to the bool block, and that same
        # branch's other target is the int block
        preds = [label for label, ins in blocks.items()
                 if 'label %"' + bool_block + '"' in ins[-1]]
        assert len(preds) == 1, (name, preds)
        gate = blocks[preds[0]]
        # ... on `left is bool and right is bool`
        left_bool = _one(gate, r"^" + _SSA + r" = icmp eq i32 "
                         + re.escape(left_tag) + ", 3")
        right_bool = _one(gate, r"^" + _SSA + r" = icmp eq i32 "
                          + re.escape(right_tag) + ", 3")
        both = _one(gate, r"^" + _SSA + r" = and i1 " + re.escape(left_bool)
                    + ", " + re.escape(right_bool))
        assert gate[-1] == ("br i1 " + both + ', label %"' + bool_block
                            + '", label %"' + int_block + '"'), (name, gate[-1])
        assert gate[-2] == both + " = and i1 " + left_bool + ", " + right_bool
        assert gate[-3] == right_bool + " = icmp eq i32 " + right_tag + ", 3"
        assert gate[-4] == left_bool + " = icmp eq i32 " + left_tag + ", 3"
        # the int result feeds both boxes; the bool is "it is not 0"
        made_int = [ln for ln in blocks[int_block] if _INT_BOX in ln]
        assert len(made_int) == 1, made_int
        m = re.match(r"^" + _SSA + r" = " + re.escape(_INT_BOX)
                     + r'i64 %("\.\d+")\)$', made_int[0])
        assert m, made_int[0]
        int_result = "%" + m.group(2)
        made = blocks[bool_block]
        assert len(made) == 3, made
        nonzero, bool_box = _defined(made[0]), _defined(made[1])
        assert made[0] == nonzero + " = icmp ne i64 " + int_result + ", 0", made
        assert made[1] == (bool_box + " = " + _BOOL_BOX + "i1 " + nonzero
                           + ")"), made
        assert made[2] == "ret " + _BOX + " " + bool_box, made
    for name in INT_RESULT_OPS:
        assert _BOOL_BOX not in _function_text(ll, name), name


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_unary_minus_int_arm_is_overflow_checked(modules, plane):
    """The int arm negates through llvm.ssub.with.overflow and panics on
    the flag, like the typed arm; the merge is reached from the check's
    ok block. Before: `sub i64 0, v` (it wrapped on INT64_MIN) and the
    merge was reached from unary_minus_int itself."""
    ll = modules["neg"][plane]
    body = _function_text(ll, "f")
    blocks = dict(_blocks(body))
    for label in ("unary_minus_ok", "unary_minus_float", "unary_minus_int_chk",
                  "unary_minus_int", "unary_minus_overflow",
                  "unary_minus_int_ok", "unary_minus_error",
                  "unary_minus_merge"):
        assert label in blocks, label
    # wave 6's shape: the null test of the operand is what the entry
    # block ends with
    entry = blocks["entry"]
    m = re.match(r"^" + _SSA + r" = icmp ne " + re.escape(_BOX)
                 + r' %("\.\d+"), null$', entry[-2])
    assert m, entry[-2:]
    not_null, operand = "%" + m.group(1), "%" + m.group(2)
    assert entry[-1] == ("br i1 " + not_null
                         + ', label %"unary_minus_ok", label %"unary_minus_error"')
    # the int arm: the payload (4 instructions), then the checked 0 - v
    # - the call, the two halves, the branch - and nothing else
    int_ins = blocks["unary_minus_int"]
    value = _payload_i64(int_ins, operand)
    assert len(int_ins) == 8, int_ins
    pair = _one(int_ins, r"^" + _SSA + r" = call \{i64, i1\} "
                r'@"llvm.ssub.with.overflow.i64"\(i64 0, i64 '
                + re.escape(value) + r"\)")
    result, overflowed = _defined(int_ins[5]), _defined(int_ins[6])
    assert int_ins[4] == (pair + ' = call {i64, i1} @"llvm.ssub.with'
                          '.overflow.i64"(i64 0, i64 ' + value + ")"), int_ins[4]
    assert int_ins[5] == (result + " = extractvalue {i64, i1} " + pair + ", 0")
    assert int_ins[6] == (overflowed + " = extractvalue {i64, i1} " + pair + ", 1")
    assert int_ins[7] == ("br i1 " + overflowed
                          + ', label %"unary_minus_overflow", '
                          'label %"unary_minus_int_ok"'), int_ins[7]
    # the bare subtraction is gone; this is the function's one check
    assert " = sub i64 " not in body
    assert body.count('@"llvm.ssub.with.overflow.i64"(') == 1
    # the ok block makes the int box of the checked value and reaches
    # the merge from there
    ok_ins = blocks["unary_minus_int_ok"]
    assert len(ok_ins) == 2, ok_ins
    boxed = _defined(ok_ins[0])
    assert ok_ins[0] == (boxed + " = " + _INT_BOX + "i64 " + result + ")"), ok_ins[0]
    assert ok_ins[1] == 'br label %"unary_minus_merge"'
    # the overflow block panics with the typed arm's message (its own
    # blocks and _emit_panic: the emitter also serves the dynamic
    # backend, which has no typed mixin - see the next test)
    bad = blocks["unary_minus_overflow"]
    assert _string_globals("\n".join(bad)) == {
        "str.OverflowError_3a_20integer_20overflow_20in_20sub"}, bad
    assert _called("\n".join(bad)) == ["silu_panic"], bad
    assert _global_text(
        ll, "str.OverflowError_3a_20integer_20overflow_20in_20sub"
    ) == "OverflowError: integer overflow in sub"
    assert bad[-1] == "unreachable"
    # exactly the float result and the int result reach the merge: from
    # the float arm and from the overflow check's ok block
    phis = [ln for _label, ins in _blocks(body) for ln in ins if " phi " in ln]
    assert len(phis) == 1, phis
    float_box = _one(blocks["unary_minus_float"], r"^" + _SSA + r" = "
                     + re.escape(_FLOAT_BOX) + r'double %"\.\d+"\)')
    assert phis[0] == (_defined(phis[0]) + " = phi  " + _BOX + " [" + float_box
                       + ', %"unary_minus_float"], [' + boxed
                       + ', %"unary_minus_int_ok"]'), phis[0]
    # the float arm has no overflow check; the int arm is reached only
    # after the operand proved non-null (the entry block) and numeric
    # (unary_minus_int_chk, on the tag test made in unary_minus_ok)
    assert "ssub" not in "\n".join(blocks["unary_minus_float"])
    chk = blocks["unary_minus_int_chk"]
    assert len(chk) == 1 and re.fullmatch(
        r'br i1 %"\.\d+", label %"unary_minus_int", label %"unary_minus_error"',
        chk[0]), chk
    numeric = re.fullmatch(r'br i1 %("\.\d+"), label %"unary_minus_int", '
                           r'label %"unary_minus_error"', chk[0]).group(1)
    numeric = "%" + numeric
    _one(blocks["unary_minus_ok"], re.escape(numeric)
         + r' = or i1 %"\.\d+", %"\.\d+"')
    assert not any('label %"unary_minus_int"' in ln
                   for label, ins in blocks.items() if label != "unary_minus_int_chk"
                   for ln in ins)


def test_the_dynamic_backend_negates_through_the_same_checked_arm():
    """`_create_unary_minus` lives in the runtime mixin and has two
    callers: the typed converter (above) and the opt-in dynamic backend
    SiluToLLVMConverter, which has no typed mixin. Its module carries
    the same checked arm - and is valid IR (the first cut of this fix
    called the typed mixin from the shared emitter: AttributeError in
    every test of the dynamic backend that negated)."""
    llvm_ir = SiluToLLVMConverter().convert(
        json.dumps(SiluIRGenerator().visit(ast.parse(STRUCT_NEG_SRC))))
    try:
        llvm.initialize()
    except RuntimeError:
        pass  # llvmlite >= 0.44 initializes automatically
    llvm.parse_assembly(llvm_ir).verify()
    body = _function_text(llvm_ir, "f")
    blocks = dict(_blocks(body))
    assert " = sub i64 " not in body
    assert body.count('@"llvm.ssub.with.overflow.i64"(i64 0, i64 ') == 1, body
    int_ins = blocks["unary_minus_int"]
    assert len(int_ins) == 8, int_ins
    overflowed = _defined(int_ins[6])
    assert int_ins[-1] == ("br i1 " + overflowed
                           + ', label %"unary_minus_overflow", '
                           'label %"unary_minus_int_ok"'), int_ins
    assert _string_globals("\n".join(blocks["unary_minus_overflow"])) == {
        "str.OverflowError_3a_20integer_20overflow_20in_20sub"}
    assert blocks["unary_minus_overflow"][-1] == "unreachable"
    assert blocks["unary_minus_int_ok"][-1] == 'br label %"unary_minus_merge"'
    phis = [ln for ln in blocks["unary_minus_merge"] if " phi " in ln]
    assert len(phis) == 1, phis
    assert '%"unary_minus_int_ok"' in phis[0] and "null" not in phis[0], phis[0]


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_int_pow_checked_lives_in_the_prefix_before_pyobj_pow(
        modules, snapshot, plane):
    """The Rust oracle emits `snapshot + user functions` for a plain
    program: a runtime function a user program can reach, its overflow
    message included, has to be inside the snapshot. A string global is
    printed right after the function that creates it, and pyobj_pow is
    the LAST function of the const prefix - int_pow_checked (which
    carries its message) is therefore emitted before it."""
    const, tagged = snapshot
    assert 'define i64 @"int_pow_checked"(' in const
    assert 'define {i32, i8*}* @"pyobj_pow"(' in const
    int_at = const.index('define i64 @"int_pow_checked"(')
    pow_at = const.rindex("\ndefine ")
    assert int_at < pow_at, "int_pow_checked must precede the last function"
    assert const[pow_at + 1:].startswith('define {i32, i8*}* @"pyobj_pow"('), (
        "the const prefix must end on pyobj_pow's closing brace")
    assert const.rstrip("\n").endswith("}"), (
        "the const prefix must end on pyobj_pow's closing brace")
    assert const.rindex('" = constant') < pow_at, (
        "a global after the last function would not reach a plain "
        "program of the Rust oracle")

    plain = _host_independent(modules["plain"][plane])
    assert plain.startswith(const + "\n"), plain[:200]
    # what follows the snapshot is user code, never a runtime global
    assert plain[len(const) + 1:].startswith("define "), (
        plain[len(const) - 80:len(const) + 120])
    tagged_mod = _host_independent(modules["tagged"][plane])
    assert tagged_mod.startswith(const + "\n" + tagged + "\n")


def test_the_prefix_check_is_host_independent():
    """The same assertion with a linux header in place of the mac one:
    the first CI run of the wave 6 file was red on the linux runner only."""
    mac = ('; ModuleID = "silu_module"\ntarget triple = "arm64-apple-darwin24.6.0"\n'
           'target datalayout = "e-m:o-p270:32:32-p271:32:32-p272:64:64-i64:64"\n'
           'define void @"f"() {\nret void\n}\n')
    linux = mac.replace('target triple = "arm64-apple-darwin24.6.0"',
                        'target triple = "x86_64-unknown-linux-gnu"').replace(
        'target datalayout = "e-m:o-p270', 'target datalayout = "e-m:e-p270')
    assert not linux.startswith(mac)
    assert _host_independent(linux).startswith(_host_independent(mac))


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_every_string_global_the_module_uses_is_defined(modules, plane):
    """The overflow messages are globals like any other; the module
    that references them must also define them."""
    for name, _src in STRUCT_SOURCES:
        ll = modules[name][plane]
        used = set(re.findall(r'@"(str\.[^"]+)"', ll))
        defined = set(re.findall(r'^@"(str\.[^"]+)" = ', ll, re.M))
        assert used <= defined, (name, sorted(used - defined))


def test_both_planes_emit_the_same_bytes_for_the_changed_shapes():
    conv = ap.plane_ll("conv", ALL_SHAPES_SRC.encode("utf-8"))
    pyll = ap.plane_ll("pyll", ALL_SHAPES_SRC.encode("utf-8"))
    assert conv.rstrip("\n") == pyll.rstrip("\n")
