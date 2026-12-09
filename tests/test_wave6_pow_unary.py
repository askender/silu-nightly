"""Wave 6: `**` on non-numeric boxes, bools under `**` and `& | ^`, and
unary minus on a non-number.

Four wrong answers of the compiled planes, the same on the Python
converter (`silu build`) and on the self-hosted twin (`siluc1`):

1. `pyobj_pow` read the tag words of its two boxes and then ignored
   them while it loaded the payload of ANY box as two doubles:
   `print([1, 2] ** [1, 2])` printed `4.0`, `print("a" ** 2)` `1.0`,
   `print(2 ** "a")` `2.0` (CPython: `TypeError: unsupported operand
   type(s) for ** or pow(): 'list' and 'list'`), and a None operand - a
   null box - died reading the tag word (SIGSEGV). `pyobj_pow_check`,
   the first instruction of `pyobj_pow`, now validates both operands
   before any payload is loaded, in the shape of the unboxers: a null
   box or a tag that is not int/float/bool is CPython's TypeError with
   the two type names (`pyobj_type_name` + `pyobj_panic_fmt`, NoneType
   for a null box).
2. `bool **` answered a float: `True ** 1` printed `1.0`, `2 ** True`
   `2.0`, `False ** 0` `1.0`. A bool IS an int in Python, so the
   operands take the integer path (exact, overflow-checked). A constant
   negative exponent stays on the float path, where CPython's answer is
   a float (`True ** -1` is `1.0`) and the int path refuses loudly.
3. unary minus on a non-number printed None (`print(-[1, 2])`): the
   error block of `_create_unary_minus` branched to the merge with a
   null result, and a null operand died reading the tag word. The null
   test now comes first and the error block is CPython's
   `TypeError: bad operand type for unary -: '<type>'`.
4. `&`/`|`/`^` of two bools answered an int (`True & True` printed
   `1`): the integer path promoted the pair to i64 first. Two bools now
   answer a bool; with an int on either side the result is an int
   (`True & 3` is `1`), and so is every shift.

Expected messages and outputs come from real CPython at test time.

Found while probing, NOT fixed here (outside the emitters this work
owns) - nothing below asserts them. The first and the third were fixed
the next day (wave 7, tests/test_wave7_boxed_arith.py):
- the DYNAMIC bitwise operations (`pyobj_bitand` / `pyobj_bitor` /
  `pyobj_bitxor`, one factory for every numeric binop) still answered an
  int box for two bools. Reached by a module variable that is the
  target of an augmented assignment (it is a dynamic global:
  `a = True; a &= True` printed 1), an object-typed value, a container
  element, an unannotated parameter. FIXED in wave 7;
- unary minus on a record instance (`p = P(1); print(-p)`) negates the
  pointer - the typed arm coerces an instance to i64 as a word - and
  prints an address-derived number where CPython raises TypeError;
- the boxed pow computed through a double (`x: object = 3; x ** 37`
  printed 450283905890997376 for ...363; `x: object = 2; x ** 63`
  saturated) and the dynamic unary minus wrapped on INT64_MIN where
  the typed arm is a loud OverflowError. Both FIXED in wave 7 - which
  is why the int arm above now ends in an overflow check;
- `+x`, `~x` and `abs(x)` are compile-time refusals (not in Silu's
  compiled subset), and so are `-"ab"` / `-f` on a statically typed
  str / function value (a refusal in the converter's own words).
"""

import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))

from tests import asan_programs as ap  # noqa: E402
from tests import test_semantics_vs_cpython as sem  # noqa: E402

asan_run = ap.asan_run

PLANES = ["python", "selfhosted"]
WORKERS = min(6, (os.cpu_count() or 2) * 2)

# ---------------------------------------------------------------------------
# 1. CPython raises: both planes raise the same TypeError, same wording
# ---------------------------------------------------------------------------
# `**`: a non-numeric operand on either side, and a None OPERAND (a null
# box) through a dynamic variable, a parameter, a function
POW_BAD_OPERAND = [
    ("pow_list_list", 'print([1, 2] ** [1, 2])\n'),
    ("pow_dict_str", 'print({"a": 1} ** "ab")\n'),
    ("pow_str_int", 'print("a" ** 2)\n'),
    ("pow_int_str", 'print(2 ** "a")\n'),
    ("pow_var_list", 'xs = [1, 2]\nprint(xs ** 2)\n'),
    ("pow_var_list_exp", 'xs = [1, 2]\nprint(2 ** xs)\n'),
    ("pow_var_dict", 'd = {"a": 1}\nprint(d ** d)\n'),
    ("pow_var_str_base", "s = 7\ns = 'ab'\nprint(s ** 2)\n"),
    ("pow_tuple_int", 'print((1, 2) ** 2)\n'),
    ("pow_set_int", 'print({1, 2} ** 2)\n'),
    ("pow_none_base", 'x = None\nprint(x ** 2)\n'),
    ("pow_none_exp", 'x = None\nprint(2 ** x)\n'),
    ("pow_none_both", 'x = None\ny = None\nprint(x ** y)\n'),
    ("pow_none_param", 'def p(b, e):\n    return b ** e\nprint(p(None, 3))\n'),
    ("pow_none_param_exp", 'def p(b, e):\n    return b ** e\nprint(p(3, None))\n'),
    ("pow_none_float_exp", 'x = None\nprint(x ** 2.5)\n'),
    ("pow_none_in_fn", 'def f(o):\n    return o ** 2\nprint(f(None))\n'),
    ("pow_list_in_fn", 'def f(o):\n    return o ** 2\nprint(f([1, 2]))\n'),
    ("pow_two_bad", "print([1] ** 'ab')\n"),
    ("pow_order_base_effect", "def b():\n    print('base')\n    return [1]\nprint(b() ** 2)\n"),
    ("pow_order_both_effects", "def b():\n    print('base')\n    return [1]\ndef e():\n    print('exp')\n    return 'x'\nprint(b() ** e())\n"),
    ("pow_stdout_before_panic", "print('a')\nprint('b')\nprint([1] ** 2)\n"),
]

# unary minus: a non-number, and None through a variable / a parameter
NEG_BAD_OPERAND = [
    ("neg_list", 'xs = [1, 2]\nprint(-xs)\n'),
    ("neg_dict", 'd = {"a": 1}\nprint(-d)\n'),
    ("neg_lit_list", 'print(-[1, 2])\n'),
    ("neg_lit_dict", 'print(-{"a": 1})\n'),
    ("neg_lit_str", 'print(-"ab")\n'),
    ("neg_none_var", 'x = None\nprint(-x)\n'),
    ("neg_none_in_fn", 'def f(o):\n    return -o\nprint(f(None))\n'),
    ("neg_tuple", 't = (1, 2)\nprint(-t)\n'),
    ("neg_set", 's = {1, 2}\nprint(-s)\n'),
    ("neg_param", 'def f(o):\n    return -o\nprint(f([1, 2]))\n'),
    ("neg_twice", 'xs = [1, 2]\nprint(--xs)\n'),
    ("neg_after_stdout", "print('a')\nxs = [1, 2]\nprint(-xs)\n"),
    ("neg_effect_order", "def v():\n    print('val')\n    return [1]\nprint(-v())\n"),
    ("neg_in_arithmetic", 'xs = [1, 2]\nprint(1 + -xs)\n'),
    ("neg_assign_then_print", 'xs = [1, 2]\ny = -xs\nprint(y)\n'),
]

# ---------------------------------------------------------------------------
# 2. Values: byte for byte CPython's
# ---------------------------------------------------------------------------
MATCH_CPYTHON = [
    ("pow_dyn_int_int", 'x = 2\nprint(x ** 3, x ** 0, x ** 1)\n'),
    ("pow_dyn_int_neg_result", 'x = -2\nprint(x ** 3, x ** 2)\n'),
    ("pow_dyn_float", 'x = 2.0\nprint(x ** 2, x ** 0.5, x ** -1)\n'),
    ("pow_dyn_mixed", 'x = 2\ny = 0.5\nprint(x ** y, y ** x)\n'),
    ("pow_dyn_bool_base", 'x = True\nprint(x ** 2, x ** 0)\n'),
    ("pow_dyn_bool_exp", 'x = False\nprint(2 ** x, 0 ** x)\n'),
    ("pow_dyn_bool_both", 'x = True\ny = False\nprint(x ** y, y ** x)\n'),
    ("pow_dyn_param_int", 'def p(b, e):\n    return b ** e\nprint(p(2, 10), p(-3, 3), p(0, 0))\n'),
    ("pow_dyn_param_float", 'def p(b, e):\n    return b ** e\nprint(p(2.0, 2), p(2, 0.5), p(9, 0.5))\n'),
    ("pow_dyn_param_bool", 'def p(b, e):\n    return b ** e\nprint(p(True, 3), p(3, False))\n'),
    ("pow_dyn_then_use", 'x = 5\ny = x ** 2\nprint(y + 1, y * 2)\n'),
    ("pow_dyn_float_bits", 'x = 2.0\nprint(x ** 10, (x ** 0.5) ** 2)\n'),
    ("pow_bool_lit_int", 'print(True ** 1, False ** 2)\n'),
    ("pow_bool_lit_bool", 'print(True ** True, False ** False)\n'),
    ("pow_false_zero", 'print(False ** 0)\n'),
    ("pow_true_zero", 'print(True ** 0, False ** 1, False ** 3)\n'),
    ("pow_int_bool", 'print(2 ** True, (-2) ** True, 3 ** False)\n'),
    ("pow_zero_false", 'print(0 ** False, 0 ** True)\n'),
    ("pow_float_bool", 'print(0.0 ** False, 2.0 ** True, 2.5 ** False)\n'),
    ("pow_bool_var", 'b = True\nprint(b ** 3, b ** 0)\n'),
    ("pow_bool_var_exp", 'b = False\nprint(2 ** b, 7 ** b, 0 ** b)\n'),
    ("pow_bool_var_both", 'b = True\nc = False\nprint(b ** c, c ** b, b ** b)\n'),
    ("pow_bool_annotated", 'b: bool = True\nprint(b ** 2, 2 ** b)\n'),
    ("pow_bool_cmp", 'print((1 < 2) ** 3, 2 ** (1 == 1), (3 > 4) ** 0)\n'),
    ("pow_bool_in_fn", 'def p(b: bool, n: int) -> int:\n    return b ** n\nprint(p(True, 4), p(False, 4), p(True, 0))\n'),
    ("pow_bool_runtime_exp", 'def p(b: bool, n: int):\n    return b ** n\nprint(p(True, 3), p(False, 2))\n'),
    ("pow_bool_big_exp", 'print(True ** 1000, False ** 1000, True ** 64)\n'),
    ("pow_bool_result_is_int", 'print(True ** 2 + 1, (False ** 2) + 1)\n'),
    ("pow_bool_result_type_check", 'print(True ** 2 == 1, False ** 2 == 0, True ** 2 is True)\n'),
    ("pow_bool_overflow_base", 'print(True ** 3, 2 ** True)\n'),
    ("pow_bool_and_int_chain", 'print((True ** 2) ** 2, (False ** 1) ** 0)\n'),
    ("pow_bool_neg_exp_const", 'print(True ** -1)\n'),
    ("pow_bool_result_in_list", 'xs = [True ** 2, False ** 2]\nprint(xs)\n'),
    ("pow_bool_result_printed_in_list", 'xs = [True & True, True | False, True ^ True]\nprint(xs)\n'),
    ("neg_int_var", 'x = 2\nprint(-x)\n'),
    ("neg_float_var", 'x = 2.5\nprint(-x)\n'),
    ("neg_bool_var", 'x = True\nprint(-x)\n'),
    ("neg_false_var", 'x = False\nprint(-x)\n'),
    ("neg_neg_zero", 'x = -0.0\nprint(-x)\n'),
    ("neg_param_number", 'def f(o):\n    return -o\nprint(f(3), f(2.5), f(True), f(-7))\n'),
    ("neg_in_fn_int", 'def f(n):\n    return -n\nprint(f(5), f(-5))\n'),
    ("neg_typed_int", 'x: int = 4\nprint(-x)\n'),
    ("neg_typed_float", 'x: float = 1.5\nprint(-x)\n'),
    ("neg_literal", 'print(-5, -2.5, -True)\n'),
    ("bit_bool_both", 'print(True & True, True | False, True ^ True)\n'),
    ("bit_bool_all", 'print(True & True, True & False, False & True, False & False)\n'),
    ("bit_bool_or_all", 'print(True | True, True | False, False | True, False | False)\n'),
    ("bit_bool_xor_all", 'print(True ^ True, True ^ False, False ^ True, False ^ False)\n'),
    ("bit_bool_var", 'a = True\nb = False\nprint(a & b, a | b, a ^ b)\n'),
    ("bit_bool_annotated", 'a: bool = True\nb: bool = False\nprint(a & b, a | b, a ^ b)\n'),
    ("bit_bool_cmp", 'print((1 < 2) & (2 < 3), (1 < 2) | (2 < 3), (1 < 2) ^ (2 < 3))\n'),
    ("bit_bool_in_list", 'print([True & True, True | False, True ^ True])\n'),
    ("bit_bool_result_used", 'x = True & True\nprint(x, not x)\n'),
    ("bit_bool_is_cmp", 'print((True & True) is True, (True ^ True) is False)\n'),
    ("bit_bool_chain", 'print(True & True & True, True | False | False, True ^ True ^ True)\n'),
    ("bit_bool_mixed_int", 'print(True & 3, True | 2, True ^ 1)\n'),
    ("bit_bool_mixed_int2", 'print(False & 3, False | 2, False ^ 1)\n'),
    ("bit_bool_mixed_var", 'a = True\nn = 3\nprint(a & n, a | n, a ^ n)\n'),
    ("bit_bool_mixed_rev", 'a = True\nprint(3 & a, 2 | a, 1 ^ a)\n'),
    ("bit_bool_shifts", 'print(True << 1, True >> 1, False << 5)\n'),
    ("bit_bool_cmp_result_int", 'print((1 < 2) & 1, 1 & (1 < 2))\n'),
    ("bit_bool_fn", 'def f(a: bool, b: bool) -> bool:\n    return a & b\nprint(f(True, True), f(True, False))\n'),
    ("bit_bool_fn_runtime", 'def f(a: bool, b: bool):\n    return a ^ b\nprint(f(True, False), f(False, False))\n'),
    ("bit_int_int_unchanged", 'print(6 & 3, 6 | 3, 6 ^ 3, -6 & 3)\n'),
    ("bit_int_var_unchanged", 'a = 6\nb = 3\nprint(a & b, a | b, a ^ b)\n'),
    ("bit_bool_in_cond", "a = True\nb = False\nif a & True:\n    print('yes')\nelse:\n    print('no')\n"),
    ("x_minus_true", 'print(-True, -False)\n'),
    ("x_pow_zerofloat_false", 'print(0.0 ** False)\n'),
    ("x_pow_onefloat_neg1", 'print(1.0 ** -1)\n'),
    ("x_pow_nan_zero", "print(float('nan') ** 0)\n"),
    ("x_dyn_neg_true", 'x = True\nprint(-x)\n'),
    ("x_dyn_neg_false", 'x = False\nprint(-x)\n'),
    ("x_dyn_neg_float", 'x = 2.5\nprint(-x, -(-x))\n'),
    ("x_dyn_neg_int", 'x = 7\nprint(-x)\n'),
    ("x_dyn_neg_twice", 'x = 7\nprint(--x)\n'),
    ("dyn_bit_mixed_int", 'o: object = True\nprint(o & 3, o | 2, o ^ 1)\n'),
    ("bit_bool_mixed_aug_int_target", 'a = 5\nb = True\nprint(a & b, a | b, a ^ b)\n'),
    ("neg_dyn_obj_result_used", 'x: object = 5\ny = -x\nprint(y + 1, y)\n'),
    ("neg_dyn_obj_bool", 'o: object = True\nprint(-o, -(-o))\n'),
    ("pow_bool_neg2_alone", 'print(True ** -2)\n'),
]

# `False ** -1`: the float path's loud ZeroDivisionError, in CPython's words
RAISE_OTHER = [
    ("pow_bool_false_neg1_alone", "print(False ** -1)\n", "ZeroDivisionError: "),
]

# The integer path's documented rule (docs/python_differences.md: `2 **
# -1` panics) is what a bool base follows for a negative RUN-TIME
# exponent - the static result kind cannot become float half way - and
# what an int base follows for a constant one. CPython answers a float
# in all three; the plane's text is the documented one.
KEEP_LOUD = [
    ("int_base_const_neg_exponent", "print(2 ** -1)\n",
     "TypeError: int pow with negative exponent"),
    ("int_base_runtime_neg_exponent",
     "def p(b: int, n: int):\n    return b ** n\nn = 0 - 1\nprint(p(2, n))\n",
     "TypeError: int pow with negative exponent"),
    ("bool_base_runtime_neg_exponent",
     "def p(b: bool, n: int):\n    return b ** n\nn = 0 - 1\nprint(p(True, n))\n",
     "TypeError: int pow with negative exponent"),
]

# ---------------------------------------------------------------------------
# 3. Real ASan on the run-time-checked paths: passing and panicking
# ---------------------------------------------------------------------------
ASAN_CASES = [
    ("asan_pow_numbers_pass",
     "def p(b, e):\n    return b ** e\n"
     "print(p(2, 10), p(-3, 3), p(2.0, 2), p(9, 0.5), p(True, 3), p(3, False), "
     "p(True, False))\n"),
    ("asan_pow_bool_bitwise_pass",
     "b = True\nprint(b ** 3, 2 ** b, True & True, True | False, True ^ True)\n"),
    ("asan_neg_numbers_pass",
     "def f(o):\n    return -o\nprint(f(3), f(2.5), f(True), f(-7), f(-0.0))\n"),
    ("asan_pow_list_list", "print([1, 2] ** [1, 2])\n"),
    ("asan_pow_var_list", "xs = [1, 2]\nprint(xs ** 2)\n"),
    ("asan_pow_str_base", 'print("a" ** 2)\n'),
    ("asan_pow_none_base", "x = None\nprint(x ** 2)\n"),
    ("asan_pow_none_exp", "x = None\nprint(2 ** x)\n"),
    ("asan_pow_none_both_in_function",
     "def f(b, e):\n    return b ** e\nprint(f(None, None))\n"),
    ("asan_neg_list", "xs = [1, 2]\nprint(-xs)\n"),
    ("asan_neg_none", "x = None\nprint(-x)\n"),
    ("asan_neg_str_literal", 'print(-"ab")\n'),
    ("asan_neg_stdout_then_panic", "print('a')\nxs = [1, 2]\nprint(-xs)\n"),
]

# every changed shape in one module: the two converter planes must
# emit the same bytes for it (the ll gate's comparison, off the corpus)
ALL_SHAPES_SRC = (
    "def pw(b, e):\n    return b ** e\n"
    "def neg(o):\n    return -o\n"
    "b = True\n"
    "print(pw(2, 10), pw(2.0, 2), pw(True, 3), pw(3, False), pw(True, False))\n"
    "print(b ** 3, 2 ** b, b ** b, False ** 0, True ** -1)\n"
    "print(True & True, True | False, True ^ True, True & 3, 3 | True, 1 ^ True)\n"
    "o: object = 5\n"
    "print(neg(o), neg(2.5), neg(True))\n"
)

# the modules the structural assertions read
STRUCT_POW_SRC = ("def p(b, e):\n    return b ** e\n"
                  "print(p(2, 10), p(2.0, 2), p(True, 3), p(3, False))\n")
STRUCT_NEG_PASS_SRC = "def f(o):\n    return -o\nx: object = 5\nprint(f(x))\n"
STRUCT_NEG_FAIL_SRC = "def f(o):\n    return -o\nprint(f([1, 2]))\n"
STRUCT_PLAIN_SRC = "print([1] ** [2])\n"
STRUCT_TAGGED_SRC = 'n: int = 3\nv: Json = json_int(n * 2)\nprint(json_tag(v), n)\n'

STRUCT_SOURCES = [
    ("pow", STRUCT_POW_SRC), ("neg_pass", STRUCT_NEG_PASS_SRC),
    ("neg_fail", STRUCT_NEG_FAIL_SRC), ("plain", STRUCT_PLAIN_SRC),
    ("tagged", STRUCT_TAGGED_SRC),
]

_LINE_SUFFIX = re.compile(r" \(line \d+\)$")
# an instruction with an SSA result: %".N" = <opcode ...>
_SSA = r'^%"\.\d+" = '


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


def _assert_cpythons_error(res, cid, exc="TypeError: "):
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
        assert prefix == c_out, f"{cid} [{plane}]: stdout before the error {prefix!r} != CPython {c_out!r}"
        assert panic == c_err, f"{cid} [{plane}]: {panic!r} != CPython {c_err!r}"


@pytest.fixture(scope="module")
def plain_results():
    """CPython and both compiled planes for every non-ASan program, and
    CPython for the ASan programs."""
    sem._ensure_siluc1()
    jobs = {}
    for group, cases in (("pow", POW_BAD_OPERAND), ("neg", NEG_BAD_OPERAND),
                         ("ok", MATCH_CPYTHON), ("loud", KEEP_LOUD),
                         ("raise", [c[:2] for c in RAISE_OTHER]),
                         ("shape", [("all_shapes", ALL_SHAPES_SRC)])):
        for case in cases:
            jobs[(group, case[0])] = case[1]
    for cid, src in ASAN_CASES:
        jobs[("asan", cid)] = src

    def run_one(item):
        key, src = item
        return key, {"cpy": _cpython(src),
                     "python": sem._build_and_run(src),
                     "selfhosted": sem._selfhosted_and_run(src)}

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        return dict(ex.map(run_one, jobs.items()))


@pytest.mark.parametrize("cid,src", POW_BAD_OPERAND,
                         ids=[c[0] for c in POW_BAD_OPERAND])
def test_pow_bad_operand_is_cpythons_typeerror(plain_results, cid, src):
    _assert_cpythons_error(plain_results[("pow", cid)], cid)


@pytest.mark.parametrize("cid,src", NEG_BAD_OPERAND,
                         ids=[c[0] for c in NEG_BAD_OPERAND])
def test_unary_minus_bad_operand_is_cpythons_typeerror(plain_results, cid, src):
    _assert_cpythons_error(plain_results[("neg", cid)], cid)


@pytest.mark.parametrize("cid,src,exc", RAISE_OTHER, ids=[c[0] for c in RAISE_OTHER])
def test_other_loud_errors_keep_cpythons_text(plain_results, cid, src, exc):
    _assert_cpythons_error(plain_results[("raise", cid)], cid, exc)


@pytest.mark.parametrize("cid,src", MATCH_CPYTHON,
                         ids=[c[0] for c in MATCH_CPYTHON])
@pytest.mark.parametrize("plane", PLANES)
def test_values_match_cpython(plain_results, cid, src, plane):
    res = plain_results[("ok", cid)]
    c_rc, c_out, c_err = res["cpy"]
    assert c_rc == 0, f"{cid}: CPython failed: {c_err}"
    assert res[plane] == (0, c_out), (
        f"{cid} [{plane}]: {res[plane]!r} != CPython {(0, c_out)!r}")


@pytest.mark.parametrize("plane", PLANES)
def test_every_changed_shape_in_one_module(plain_results, plane):
    res = plain_results[("shape", "all_shapes")]
    assert res["cpy"][0] == 0, res["cpy"][2]
    assert res[plane] == (0, res["cpy"][1])


@pytest.mark.parametrize("cid,src,text", KEEP_LOUD,
                         ids=[c[0] for c in KEEP_LOUD])
@pytest.mark.parametrize("plane", PLANES)
def test_negative_exponent_keeps_the_int_paths_loud_rule(
        plain_results, cid, src, text, plane):
    res = plain_results[("loud", cid)]
    c_rc, c_out, _c_err = res["cpy"]
    assert c_rc == 0 and "." in c_out, (
        f"{cid}: CPython answers a float, got rc={c_rc} {c_out!r}")
    rc, out = res[plane]
    assert rc is not None and rc > 0, f"{cid} [{plane}]: got {rc!r} {out!r}"
    _prefix, panic = _split_runtime_panic(out)
    assert panic == text, f"{cid} [{plane}]: {panic!r}"


# ---------------------------------------------------------------------------
# 4. Real ASan on both planes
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
def test_checked_paths_are_asan_clean(
        asan_built, plain_results, cid, src, plane):
    _work, asan_bin, plain_bin = asan_built[(cid, plane)]
    c_rc, c_out, c_err = plain_results[("asan", cid)]["cpy"]
    result = asan_run.run(asan_bin, b"", timeout=120)
    assert result.kind is None, (
        f"{cid} [{plane}]: ASan reported {result.summary}\n{result.stderr[-2000:]}")
    plain = ap.run_plain(plain_bin, b"")
    assert (result.returncode, result.stdout) == plain, (
        f"{cid} [{plane}]: ASan {(result.returncode, result.stdout)!r} != plain {plain!r}")
    out = result.stdout.decode("utf-8", "replace")
    if c_rc == 0:
        assert result.returncode == 0 and out == c_out, (
            f"{cid} [{plane}]: {result.returncode} {out!r} != CPython {c_out!r}")
    else:
        assert c_err.startswith("TypeError: "), c_err
        assert result.returncode is not None and result.returncode > 0, (
            f"{cid} [{plane}]: expected the loud error, got {result.returncode}")
        prefix, panic = _split_runtime_panic(out)
        assert (prefix, panic) == (c_out, c_err), (
            f"{cid} [{plane}]: {(prefix, panic)!r} != CPython {(c_out, c_err)!r}")


# ---------------------------------------------------------------------------
# 5. Structure of the emitted code
# ---------------------------------------------------------------------------
def _function_text(ll, name):
    """The body lines of `define ... @"name"(...) { ... }`."""
    m = re.search(r'^define [^\n]*@"%s"\([^\n]*\n\{\n(.*?)\n\}\n'
                  % re.escape(name), ll, re.S | re.M)
    assert m, f"function {name} is not emitted"
    return m.group(1)


def _lines(body):
    return [ln.strip() for ln in body.split("\n") if ln.strip()]


def _block(lines, label):
    """The lines of one basic block, up to its terminator."""
    start = lines.index(label + ":")
    end = next(i for i in range(start + 1, len(lines))
               if lines[i].endswith(":"))
    return lines[start + 1:end]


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
    with open(os.path.join(REPO, "reference", "rust", "const_prefix.ll"),
              encoding="utf-8") as h:
        const = h.read()
    with open(os.path.join(REPO, "reference", "rust", "tagged_prefix.ll"),
              encoding="utf-8") as h:
        return const, h.read()


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_pyobj_pow_checks_its_operands_first(modules, plane):
    ll = modules["pow"][plane]
    pow_lines = _lines(_function_text(ll, "pyobj_pow"))
    assert re.match(r'^call void @"pyobj_pow_check"\('
                    r'\{i32, i8\*\}\* %"\.\d+", \{i32, i8\*\}\* %"\.\d+"\)$',
                    pow_lines[1]), pow_lines[:3]

    chk = _function_text(ll, "pyobj_pow_check")
    lines = _lines(chk)
    # the base: the null test is the first instruction, the tag word is
    # read only in the block it guards
    assert re.match(_SSA + r'icmp ne \{i32, i8\*\}\* %"\.\d+", null$',
                    lines[1]), lines[:3]
    assert re.match(r'^br i1 %"\.\d+", label %"pow_base_tag", label %"pow_bad"$',
                    lines[2]), lines[:3]
    # only the two tag words are ever loaded: no payload is addressed
    loads = [ln for ln in lines if " = load " in ln]
    assert len(loads) == 2 and all(
        re.match(_SSA + r'load i32, i32\* %"\.\d+"$', ln) for ln in loads), loads
    assert "i32 0, i32 1" not in chk
    # the exponent: its null test, then its tag word
    exp_null = _block(lines, "pow_exp_null")
    assert any(re.match(_SSA + r'icmp ne \{i32, i8\*\}\* %"\.\d+", null$', ln)
               for ln in exp_null), exp_null
    assert not any(" = load " in ln or "getelementptr" in ln for ln in exp_null)
    assert lines.index("pow_exp_tag:") < lines.index(loads[1])
    assert lines.index("pow_base_tag:") < lines.index(loads[0])
    assert lines.index(loads[0]) < lines.index("pow_exp_null:")
    # ONE error block: CPython's message, both type names, then no way out
    bad = chk.split("pow_bad:", 1)[1]
    assert re.search(r'call i8\* @"pyobj_type_name"\(\{i32, i8\*\}\* %"\.\d+"\)',
                     bad)
    assert re.search(r'call void @"pyobj_panic_fmt"\('
                     r'\{i32, i8\*\}\* %"\.\d+", i8\* %"\.\d+", i8\* %"\.\d+"\)',
                     bad)
    assert bad.rstrip().endswith("unreachable")
    assert chk.count("unreachable") == 1 and "br " not in bad
    assert chk.count("call void @\"pyobj_panic_fmt\"") == 1
    # the message is CPython's, with two %s
    fmt_name = re.search(r'\* @"(str\.[^"]+)"', bad).group(1)
    fmt = re.search(r'^@"%s" = constant \[\d+ x i8\] c"(.*)"$'
                    % re.escape(fmt_name), ll, re.M).group(1)
    text = fmt.replace("\\'", "'").rstrip("\\00")
    assert text == ("TypeError: unsupported operand type(s) for ** or pow(): "
                    "'%s' and '%s'"), text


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


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_the_pow_and_subscript_checks_live_in_the_prefix(modules, snapshot, plane):
    """The Rust oracle emits `snapshot + user functions` for a plain
    program: every runtime function a user program can reach, the two
    operand checks and their string globals included, has to be inside
    the snapshot. A string global is printed right after the function
    that creates it, and pyobj_pow is the LAST function of the const
    prefix - a global first created there would fall outside it."""
    const, tagged = snapshot
    assert 'define void @"pyobj_pow_check"(' in const
    assert 'define void @"pyobj_subscript_key"(' in const
    last_fn = const[const.rindex("\ndefine ") + 1:]
    assert last_fn.startswith('define {i32, i8*}* @"pyobj_pow"(')
    assert last_fn.rstrip("\n").endswith("}"), (
        "the const prefix must end on pyobj_pow's closing brace")
    pow_at = const.rindex("\ndefine ")
    assert const.rindex('" = constant') < pow_at, (
        "a global after the last function would not reach a plain "
        "program of the Rust oracle")

    const = _host_independent(const)
    plain = _host_independent(modules["plain"][plane])
    assert plain.startswith(const + "\n")
    # what follows the snapshot is user code, never a runtime global
    assert plain[len(const) + 1:].startswith("define "), (
        plain[len(const) - 80:len(const) + 120])
    tagged_mod = _host_independent(modules["tagged"][plane])
    assert tagged_mod.startswith(const + "\n" + _host_independent(tagged) + "\n")


def test_the_prefix_check_is_host_independent():
    """The same assertion with a linux header in place of the mac one:
    the first CI run of this file was red on the linux runner only."""
    mac = ('; ModuleID = "silu_module"\ntarget triple = "arm64-apple-darwin24.6.0"\n'
           'target datalayout = "e-m:o-p270:32:32-p271:32:32-p272:64:64-i64:64"\n'
           'define void @"f"() {\nret void\n}\n')
    linux = mac.replace('target triple = "arm64-apple-darwin24.6.0"',
                        'target triple = "x86_64-unknown-linux-gnu"').replace(
        'target datalayout = "e-m:o-p270', 'target datalayout = "e-m:e-p270')
    assert not linux.startswith(mac)
    assert _host_independent(linux).startswith(_host_independent(mac))


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_unary_minus_has_no_null_valued_exit(modules, plane):
    for name in ("neg_pass", "neg_fail"):
        body = _function_text(modules[name][plane], "f")
        lines = _lines(body)
        for label in ("unary_minus_ok", "unary_minus_float",
                      "unary_minus_int_chk", "unary_minus_int",
                      "unary_minus_error", "unary_minus_merge"):
            assert label + ":" in lines, (name, label)
        # the null test comes before the tag word is read (the unboxers'
        # order): the tag word is addressed only inside the guarded block
        guard = next(i for i, ln in enumerate(lines)
                     if ln.startswith("br ") and 'label %"unary_minus_ok"' in ln)
        assert re.match(_SSA + r'icmp ne \{i32, i8\*\}\* %"\.\d+", null$',
                        lines[guard - 1]), lines[guard - 1]
        assert lines[guard].endswith(
            ', label %"unary_minus_ok", label %"unary_minus_error"'), lines[guard]
        # before it: no tag-word address, no i32 load (the parameter's own
        # slot load and the line marker are all that precede)
        assert not any("i32 0, i32 0" in ln or " = load i32," in ln
                       for ln in lines[:guard]), lines[:guard]
        assert "i32 0, i32 0" in lines[guard + 2], lines[guard + 1:guard + 4]
        # exactly the two results reach the merge: the error block has no
        # incoming value there - it panics. The int result arrives from
        # the ok block of its overflow check (wave 7: 0 - INT64_MIN is a
        # loud OverflowError), not from unary_minus_int itself
        phis = [ln for ln in lines if " phi " in ln]
        assert len(phis) == 1, phis
        assert phis[0].count("[") == 2, phis[0]
        assert "null" not in phis[0] and "unary_minus_error" not in phis[0]
        assert '%"unary_minus_float"' in phis[0]
        assert '%"unary_minus_int_ok"' in phis[0]
        assert '%"unary_minus_int"' not in phis[0]
        error = body.split("unary_minus_error:", 1)[1].split(
            "unary_minus_merge:", 1)[0]
        assert "unary_minus_merge" not in error and "br " not in error
        assert re.search(r'call void @"pyobj_panic_fmt"\('
                         r'\{i32, i8\*\}\* %"\.\d+", i8\* %"\.\d+", i8\* %"\.\d+"\)',
                         error)
        assert error.rstrip().endswith("unreachable")
        # two ways out that never return: the type error, and the int
        # arm's OverflowError (wave 7)
        assert body.count("unreachable") == 2


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_every_string_global_the_module_uses_is_defined(modules, plane):
    """pyobj_pow's error message is a global like any other; the module
    that references it must also define it."""
    for name, _src in STRUCT_SOURCES:
        ll = modules[name][plane]
        used = set(re.findall(r'@"(str\.[^"]+)"', ll))
        defined = set(re.findall(r'^@"(str\.[^"]+)" = ', ll, re.M))
        assert used <= defined, (name, sorted(used - defined))


def test_both_planes_emit_the_same_bytes_for_the_changed_shapes():
    conv = ap.plane_ll("conv", ALL_SHAPES_SRC.encode("utf-8"))
    pyll = ap.plane_ll("pyll", ALL_SHAPES_SRC.encode("utf-8"))
    assert conv.rstrip("\n") == pyll.rstrip("\n")
