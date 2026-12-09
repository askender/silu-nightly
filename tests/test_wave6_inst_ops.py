"""Wave 6: an instance operand of an arithmetic / ordering operator, or of
unary minus, is refused at compile time - never its heap address.

Silu classes are records and the language has no operator overloading,
so in CPython every one of these is a TypeError::

    c + 1        TypeError: unsupported operand type(s) for +: 'C' and 'int'
    c < 1        TypeError: '<' not supported between instances of 'C' and 'int'
    -c           TypeError: bad operand type for unary -: 'C'

Both typed planes used to accept them. An instance pointer coerces to
i64 (a `list[Class]` stores its elements as words), so `_typed_binop`
and `_typed_compare` fell into the integer promote and computed with
the heap ADDRESS (`c + 1` printed it, `c < 1` compared it, `-c` negated
it), identically on pybuild and siluc1.

Now an operand that is statically an instance - of the instance kind,
or an expression whose class is on record - is refused at compile time
with CPython's text, naming the class; the two planes print the same
text. `==` / `!=` / `is` / `is not` on instances keep their behaviour,
and so does every use of a FIELD (`c.x + 1`, `-c.x`): a field read is an
int. An operand that is only dynamic stays on the run-time path.

Expected messages come from real CPython at test time. CPython cannot
build a Silu record class, so each program's CPython twin is the same
source with every record class given the `__init__` that assigns its
fields in declaration order - which is what the record constructor
does; the TypeError texts name the class either way.

Documented Silu wording (CPython raises TypeError too, with another
text): an operand that is only a dynamic value is named `object`; an
augmented assignment names the plain operator (`+`, where CPython and
the None-literal refusal say `+=` - `_typed_binop` does not know it is
augmented); `**` on an instance and an instance next to a string
LITERAL under `+` are refused by the kind coercion with its own text.

An element of a `list[Class]` and a call whose return class is on
record are instances whose VALUE is not of the instance kind (an i64
word, a dynamic box). The comparison gate and unary minus see the
operand's node, so they refuse those too (`-xl[0]`, `xl[0] < 1`,
`-mk()`); `_typed_binop` receives values only.

Known limitation, pinned (DECLARED_CLASS_REFUSED): that node-level
class is a declaration, not a checked fact. A `list[Class]` takes int
elements (an int is an i64 word too) and a name bound from one of its
elements takes an int, and the class stays on record - so an ordering
operator or unary minus on such an int is refused as the declared
class although CPython runs the program. Before the gate these few
programs ran. The same stale record makes `t.x` after `t = xl[0];
t = 7` read address 7: enforcing the record where the int is stored
is the real fix, and not this gate's.

Still open, pinned as strict xfail so the pin goes red when one is
fixed (then delete it): an element of a `list[Class]` in a BINARY
operator and a comprehension target over such a list are i64 words
without their class at the operator (`xl[0] + 1` still prints the
address). The run-time unary minus / pow of the dynamic path answer
`None` / `1.0` for an instance box no longer: their emitters were fixed
in the same wave, so those programs are in RUNTIME_TYPE_ERROR (the box
carries no class: the message names `instance`).
"""

import ast
import json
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
from silu.ir_generator import SiluIRGenerator  # noqa: E402
from silu.typed_codegen import TypedCodegen  # noqa: E402

PLANES = ["python", "selfhosted"]
WORKERS = min(8, (os.cpu_count() or 2) * 2)

_PATH_PREFIX = re.compile(r"^Error building \S+?: ")
_ERR_CLASS = re.compile(r"^[A-Za-z]+Error: ")
_LINE_NO = re.compile(r" \(line \d+\)$")
# the interpreter names every record type 'SiluInstance' where CPython
# names the class
_INSTANCE_NAME = re.compile(r"[\"'](C|D|M|SiluInstance)[\"']")
# the interpreter evaluates `x op= y` through the operator `op`
_AUG_OP = re.compile(r"for ([+\-*/%&|^]|//|<<|>>)=")

# The classes and the operands of every static kind each program needs.
# `pick` keeps `dyn` (an int) and `di` (an instance) dynamic: called
# with mixed kinds, it keeps the PyObject ABI.
_HEAD = (
    "class C:\n"
    "    x: int\n"
    "class D:\n"
    "    y: int\n"
    "class H:\n"
    "    inner: C\n"
    "c = C(1)\n"
    "d = D(1)\n"
    "c2 = C(2)\n"
    "n: int = 1\n"
    "fl: float = 1.5\n"
    "flag: bool = True\n"
    "s = 's'\n"
    "xs: list[int] = [1]\n"
    "xl: list[C] = [C(1), C(2)]\n"
    "h = H(C(1))\n"
    "ca: C = C(1)\n"
    "def mk():\n"
    "    return C(2)\n"
    "def pick(v):\n"
    "    return v\n"
    "_a = pick(1)\n"
    "_b = pick('x')\n"
    "dyn = pick(1)\n"
    "di = pick(C(3))\n"
)

_RECORD_CLASS = re.compile(
    r"^(?P<ind>[ ]*)class (?P<name>\w+):\n"
    r"(?P<fields>(?:(?P=ind)    \w+: [^\n=]+\n)+)", re.M)


def _cpython_twin(src: str) -> str:
    """The same program for CPython: every record class gets the
    `__init__` that assigns its fields in declaration order."""
    def with_init(m):
        ind = m.group("ind")
        fields = [ln.strip().split(":")[0]
                  for ln in m.group("fields").splitlines()]
        params = ", ".join(["self"] + fields)
        body = "\n".join(ind + "        self." + f + " = " + f
                         for f in fields)
        return (m.group(0) + ind + "    def __init__(" + params + "):\n"
                + body + "\n")
    return _RECORD_CLASS.sub(with_init, src)


def _norm_refusal(msg: str) -> str:
    """The message body without the plane's framing (`Error building
    <path>: ` on pybuild, `TypeError: ` from the twin's top-level
    exception printer)."""
    s = _PATH_PREFIX.sub("", (msg or "").strip())
    return _ERR_CLASS.sub("", s).strip()


_HUNG = ("TIMEOUT", "the program did not exit within the plane's limit")


def _or_hung(fn, src):
    """A plane's (rc, stdout) - or _HUNG when its program never exits
    (`while -c:` looped forever on the address: a hang must fail the
    one test that owns the program, not the whole module)."""
    try:
        return fn(src)
    except subprocess.TimeoutExpired:
        return _HUNG


def _cpython_full(src: str):
    """(rc, stdout, last stderr line) of real CPython."""
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "p.py")
        with open(path, "w", encoding="utf-8") as h:
            h.write(src)
        r = subprocess.run(
            [sys.executable, path], capture_output=True, text=True,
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
            stdin=subprocess.DEVNULL, capture_output=True, text=True,
            cwd=REPO, timeout=120,
        )
        return r.returncode, r.stdout, r.stderr


# ---------------------------------------------------------------------------
# 1. Refusals whose message is CPython's TypeError text verbatim
# ---------------------------------------------------------------------------
REFUSE_CPYTHON_TEXT = [
    # --- the instance on the LEFT: + - * / // % << >> & | ^
    ("add_int_left", "print(c + 1)\n"),
    ("sub_int_left", "print(c - 1)\n"),
    ("mul_int_left", "print(c * 2)\n"),
    ("truediv_int_left", "print(c / 2)\n"),
    ("floordiv_int_left", "print(c // 2)\n"),
    ("mod_int_left", "print(c % 2)\n"),
    ("lshift_left", "print(c << 1)\n"),
    ("rshift_left", "print(c >> 1)\n"),
    ("bitand_left", "print(c & 1)\n"),
    ("bitor_left", "print(c | 1)\n"),
    ("bitxor_left", "print(c ^ 1)\n"),
    # --- ... against an int / float / bool / str / typed list / None
    ("add_int_var_left", "print(c + n)\n"),
    ("add_float_left", "print(c + 1.5)\n"),
    ("sub_float_var_left", "print(c - fl)\n"),
    ("add_bool_left", "print(c + True)\n"),
    ("add_bool_var_left", "print(c + flag)\n"),
    ("add_str_var_left", "print(c + s)\n"),
    ("sub_str_var_left", "print(c - s)\n"),
    ("add_typed_list_left", "print(c + xs)\n"),
    ("add_none_left", "print(c + None)\n"),
    # --- two instances
    ("add_same_class", "print(c + c2)\n"),
    ("sub_other_class", "print(c - d)\n"),
    ("mul_same_class", "print(c * c2)\n"),
    ("bitand_other_class", "print(d & c)\n"),
    ("add_ctor_and_var", "print(C(3) + c)\n"),
    # --- the instance on the RIGHT
    ("add_int_right", "print(1 + c)\n"),
    ("sub_int_right", "print(1 - c)\n"),
    ("mul_int_right", "print(2 * c)\n"),
    ("truediv_int_right", "print(2 / c)\n"),
    ("floordiv_int_right", "print(2 // c)\n"),
    ("mod_int_right", "print(2 % c)\n"),
    ("lshift_right", "print(1 << c)\n"),
    ("rshift_right", "print(1 >> c)\n"),
    ("bitand_right", "print(1 & c)\n"),
    ("bitor_right", "print(1 | c)\n"),
    ("bitxor_right", "print(1 ^ c)\n"),
    ("sub_float_right", "print(1.5 - c)\n"),
    ("add_bool_right", "print(True + c)\n"),
    ("add_none_right", "print(None + c)\n"),
    ("mul_other_class_right", "print(d * c)\n"),
    # --- every expression form that is an instance: a constructor
    #     result, an instance field, an annotated name, a parenthesised
    #     operand
    ("add_ctor", "print(C(1) + 1)\n"),
    ("sub_ctor_right", "print(1 - C(2))\n"),
    ("mul_ctor", "print(C(1) * 2)\n"),
    ("add_instance_field", "print(h.inner + 1)\n"),
    ("sub_instance_field_right", "print(1 - h.inner)\n"),
    ("mul_instance_field", "print(h.inner * 2)\n"),
    ("add_annotated", "print(ca + 1)\n"),
    ("add_annotated_right", "print(1 + ca)\n"),
    ("add_parenthesised", "print((c) + 1)\n"),
    ("sub_parenthesised_right", "print(1 - (c))\n"),
    # --- ordering: < <= > >=, the instance on either side
    ("lt_int_left", "print(c < 1)\n"),
    ("le_int_left", "print(c <= 1)\n"),
    ("gt_int_left", "print(c > 1)\n"),
    ("ge_int_left", "print(c >= 1)\n"),
    ("lt_int_right", "print(1 < c)\n"),
    ("le_int_right", "print(1 <= c)\n"),
    ("gt_int_right", "print(1 > c)\n"),
    ("ge_int_right", "print(1 >= c)\n"),
    ("lt_float_left", "print(c < 1.5)\n"),
    ("ge_float_right", "print(fl >= c)\n"),
    ("lt_bool_left", "print(c < True)\n"),
    ("lt_bool_var_right", "print(flag < c)\n"),
    ("lt_str_var_left", "print(c < s)\n"),
    ("lt_typed_list_left", "print(c < xs)\n"),
    ("lt_none_left", "print(c < None)\n"),
    ("gt_none_right", "print(None > c)\n"),
    ("lt_same_class", "print(c < c2)\n"),
    ("le_same_class", "print(c <= c2)\n"),
    ("gt_other_class", "print(c > d)\n"),
    ("ge_other_class", "print(c >= d)\n"),
    ("lt_other_class_right", "print(d < c)\n"),
    ("lt_ctor", "print(C(1) < 1)\n"),
    ("lt_ctor_right", "print(1 < C(1))\n"),
    ("lt_instance_field", "print(h.inner < 1)\n"),
    ("lt_annotated", "print(ca < 1)\n"),
    # a call whose return class is on record is a dynamic VALUE here,
    # but its class is static: refused the same way
    ("lt_fn_result", "print(mk() < 1)\n"),
    ("le_fn_result_right", "print(1 <= mk())\n"),
    # an element of a list[Class] is an i64 word: the node carries the class
    ("lt_elem", "print(xl[0] < 1)\n"),
    ("gt_elem_right", "print(1 > xl[0])\n"),
    ("lt_elem_both", "print(xl[0] < xl[1])\n"),
    ("lt_elem_to_name", "t = xl[0]\nprint(t < 1)\n"),
    # chained comparisons stop at the first link that is not defined
    ("chain_middle", "print(0 < c < 2)\n"),
    ("chain_start", "print(c < 1 < 2)\n"),
    ("chain_end", "print(0 < 1 < c)\n"),
    ("chain_fn_result", "print(0 < mk() < 2)\n"),
    ("chain_elem", "print(0 < xl[0] < 2)\n"),
    # --- unary minus
    ("neg_var", "print(-c)\n"),
    ("neg_other_class", "print(-d)\n"),
    ("neg_ctor", "print(-C(1))\n"),
    ("neg_ctor_expr_arg", "print(-C(n))\n"),
    ("neg_fn_result", "print(-mk())\n"),
    ("neg_instance_field", "print(-h.inner)\n"),
    ("neg_annotated", "print(-ca)\n"),
    ("neg_parenthesised", "print(-(c))\n"),
    ("neg_double", "print(--c)\n"),
    ("neg_elem", "print(-xl[0])\n"),
    ("neg_elem_expr_index", "print(-xl[n])\n"),
    ("neg_elem_to_name", "t = xl[0]\nprint(-t)\n"),
    ("neg_in_sum", "print(-c + 1)\n"),
    ("neg_in_sum_right", "print(1 + -c)\n"),
    ("neg_assigned", "v = -c\nprint(v)\n"),
    ("neg_conditional", "print(-c if n else 0)\n"),
    ("neg_while_condition", "while -c:\n    print('no')\n"),
    # --- inside functions, methods, loops
    ("fn_local_add", "def f() -> int:\n    t = C(1)\n    return t + 1\nprint(f())\n"),
    ("fn_param_add", "def f(t: C) -> int:\n    return t + 1\nprint(f(C(1)))\n"),
    ("fn_param_mul_other_class", "def f(t: D) -> int:\n    return t * 2\nprint(f(D(1)))\n"),
    ("fn_param_lt", "def f(t: C) -> bool:\n    return t < 1\nprint(f(C(1)))\n"),
    ("fn_local_neg", "def f() -> int:\n    t = C(1)\n    return -t\nprint(f())\n"),
    ("fn_param_neg", "def f(t: C) -> int:\n    return -t\nprint(f(C(1)))\n"),
    ("method_self_add", "class M:\n    z: int\n    def add(self) -> int:\n        return self + 1\nm = M(1)\nprint(m.add())\n"),
    ("method_self_neg", "class M:\n    z: int\n    def neg(self) -> int:\n        return -self\nm = M(1)\nprint(m.neg())\n"),
    ("loop_var_add", "for t in xl:\n    print(t + 1)\n"),
    ("loop_var_neg", "for t in xl:\n    print(-t)\n"),
    ("if_condition", "if c + 1:\n    print('yes')\n"),
    ("while_condition", "while c < 1:\n    print('yes')\n    break\n"),
    ("assigned", "v = c + 1\nprint(v)\n"),
]

# ---------------------------------------------------------------------------
# 2. CPython raises TypeError too; Silu's wording differs, by design
# ---------------------------------------------------------------------------
REFUSE_PLANE_TEXT = [
    # an augmented assignment: `_typed_binop` names the plain operator
    # (CPython: "... for +=: ...")
    ("aug_add", "c += 1\nprint(c.x)\n",
     "unsupported operand type(s) for +: 'C' and 'int'"),
    ("aug_sub", "c -= 1\nprint(c.x)\n",
     "unsupported operand type(s) for -: 'C' and 'int'"),
    ("aug_mul", "c *= 2\nprint(c.x)\n",
     "unsupported operand type(s) for *: 'C' and 'int'"),
    ("aug_floordiv", "c //= 1\nprint(c.x)\n",
     "unsupported operand type(s) for //: 'C' and 'int'"),
    ("aug_bitor", "c |= 1\nprint(c.x)\n",
     "unsupported operand type(s) for |: 'C' and 'int'"),
    ("aug_lshift", "c <<= 1\nprint(c.x)\n",
     "unsupported operand type(s) for <<: 'C' and 'int'"),
    ("aug_int_var", "n += c\nprint(n)\n",
     "unsupported operand type(s) for +: 'int' and 'C'"),
    ("aug_int_field", "c.x += c\nprint(c.x)\n",
     "unsupported operand type(s) for +: 'int' and 'C'"),
    ("aug_instance_field", "h.inner += 1\nprint(h.inner.x)\n",
     "unsupported operand type(s) for +: 'C' and 'int'"),
    ("aug_list_int_elem", "xs[0] += c\nprint(xs)\n",
     "unsupported operand type(s) for +: 'int' and 'C'"),
    ("aug_dict_value", "dd: dict[str, int] = {'k': 1}\ndd['k'] += c\nprint(dd)\n",
     "unsupported operand type(s) for +: 'int' and 'C'"),
    ("aug_loop_var", "for t in xl:\n    t += 1\nprint('done')\n",
     "unsupported operand type(s) for +: 'C' and 'int'"),
    ("aug_elem_and_var", "xl[0] += c\nprint(xl[0].x)\n",
     "unsupported operand type(s) for +: 'int' and 'C'"),
    ("aug_dynamic_operand", "c += dyn\nprint(c.x)\n",
     "unsupported operand type(s) for +: 'C' and 'object'"),
    # an operand that is only a dynamic value is named 'object'
    # (CPython names the value's type)
    ("add_dynamic_operand", "print(c + dyn)\n",
     "unsupported operand type(s) for +: 'C' and 'object'"),
    ("add_dynamic_operand_right", "print(dyn + c)\n",
     "unsupported operand type(s) for +: 'object' and 'C'"),
    ("bitor_dynamic_operand", "print(c | dyn)\n",
     "unsupported operand type(s) for |: 'C' and 'object'"),
    ("lt_dynamic_operand", "print(c < dyn)\n",
     "'<' not supported between instances of 'C' and 'object'"),
    ("gt_dynamic_operand_right", "print(dyn > c)\n",
     "'>' not supported between instances of 'object' and 'C'"),
    # a string LITERAL is a dynamic value outside the concat path
    ("mul_str_literal", "print(c * 'ab')\n",
     "unsupported operand type(s) for *: 'C' and 'object'"),
    ("mul_str_literal_right", "print('ab' * c)\n",
     "unsupported operand type(s) for *: 'object' and 'C'"),
    ("lt_str_literal", "print(c < 'ab')\n",
     "'<' not supported between instances of 'C' and 'object'"),
    # CPython has a text of its own for a sequence operand
    # (`can't multiply sequence by non-int of type 'C'`, ...)
    ("mul_str_var", "print(c * s)\n",
     "unsupported operand type(s) for *: 'C' and 'str'"),
    ("mul_str_var_right", "print(s * c)\n",
     "unsupported operand type(s) for *: 'str' and 'C'"),
    ("mod_str_var_right", "print(s % c)\n",
     "unsupported operand type(s) for %: 'str' and 'C'"),
    ("add_str_var_right", "print(s + c)\n",
     "unsupported operand type(s) for +: 'str' and 'C'"),
    ("add_typed_list_right", "print(xs + c)\n",
     "unsupported operand type(s) for +: 'list' and 'C'"),
    ("sub_typed_list_right", "print(xs - c)\n",
     "unsupported operand type(s) for -: 'list' and 'C'"),
    ("mul_typed_list", "print(c * xs)\n",
     "unsupported operand type(s) for *: 'C' and 'list'"),
    # the element of a list[Class] next to an instance-kind operand: the
    # word is named by its kind (the operator has no node for it)
    ("add_elem_and_var", "print(c + xl[0])\n",
     "unsupported operand type(s) for +: 'C' and 'int'"),
    ("add_elem_right", "print(xl[0] + c)\n",
     "unsupported operand type(s) for +: 'int' and 'C'"),
]

# ---------------------------------------------------------------------------
# 2b. The refusal is by static kind: code CPython never runs is refused
#     too (the policy of every kind mismatch the converter reports)
# ---------------------------------------------------------------------------
DEAD_CODE_REFUSED = [
    ("dead_branch", "if False:\n    print(c + 1)\nprint('done')\n",
     "unsupported operand type(s) for +: 'C' and 'int'"),
    ("never_called_function",
     "def f(t: C) -> int:\n    return t - 1\nprint('done')\n",
     "unsupported operand type(s) for -: 'C' and 'int'"),
]

# ---------------------------------------------------------------------------
# 2c. Known limitation: the class of an i64 word is a declaration. These
#     programs run on CPython and ran before the gate; both planes now
#     refuse them on the declared class (see the module docstring)
# ---------------------------------------------------------------------------
DECLARED_CLASS_REFUSED = [
    ("declared_elem_after_int_append",
     "xl.append(5)\nprint(xl[2] < 1)\n",
     "'<' not supported between instances of 'C' and 'int'"),
    ("declared_elem_after_int_store",
     "xl[0] = 5\nprint(xl[0] < 1)\n",
     "'<' not supported between instances of 'C' and 'int'"),
    ("declared_elem_after_int_list_rebind",
     "xl = [1, 2]\nprint(-xl[0])\n",
     "bad operand type for unary -: 'C'"),
    ("declared_name_after_int_rebind",
     "t = xl[0]\nt = 7\nprint(-t)\n",
     "bad operand type for unary -: 'C'"),
    ("declared_name_after_int_rebind_order",
     "t = xl[0]\nt = 7\nprint(t < 1)\n",
     "'<' not supported between instances of 'C' and 'int'"),
]

# ---------------------------------------------------------------------------
# 3. Refused at compile time on both planes, as a TypeError naming the
#    class, with one text on both - the text is Silu's own:
#    `**` goes through _typed_pow, a string literal under `+` through
#    the concat pre-coercion; both refuse on the kind
# ---------------------------------------------------------------------------
REFUSE_LOUD = [
    ("pow_int", "print(c ** 2)\n"),
    ("pow_int_right", "print(2 ** c)\n"),
    ("pow_float", "print(c ** 2.0)\n"),
    ("pow_bool", "print(c ** flag)\n"),
    ("pow_other_class_right", "print(2 ** d)\n"),
    ("pow_both", "print(c ** c2)\n"),
    ("pow_ctor", "print(C(1) ** 2)\n"),
    ("add_str_literal", "print(c + 'x')\n"),
    ("add_str_literal_right", "print('x' + c)\n"),
]

# ---------------------------------------------------------------------------
# 4. An instance that is only DYNAMIC stays on the run-time path: the
#    program compiles and fails loudly with one text on both planes
# ---------------------------------------------------------------------------
RUNTIME_TYPE_ERROR = [
    ("dyn_add", "print(di + 1)\n"),
    ("dyn_add_right", "print(1 + di)\n"),
    ("dyn_sub", "print(di - 1)\n"),
    ("dyn_mul", "print(di * 2)\n"),
    ("dyn_lshift", "print(di << 1)\n"),
    ("dyn_bitand", "print(di & 1)\n"),
    ("dyn_both", "print(di + di)\n"),
    ("dyn_lt", "print(di < 1)\n"),
    ("dyn_aug", "di += 1\nprint('ok')\n"),
    ("dyn_param", "def f(t):\n    return t + 1\nprint(f(C(1)))\n"),
    ("fn_result_add", "print(mk() + 1)\n"),
    # the run-time unary minus / pow of the dynamic path: their error
    # blocks used to answer None / 1.0 for an instance box
    ("dyn_unary_minus", "print(-di)\n"),
    ("dyn_unannot_param_neg", "def f(t):\n    return -t\nprint(f(C(1)))\n"),
    ("dyn_pow", "print(di ** 2)\n"),
    ("fn_result_pow", "print(mk() ** 2)\n"),
    ("static_pow_dynamic_operand", "print(c ** dyn)\n"),
]

# ---------------------------------------------------------------------------
# 5. Open: CPython raises TypeError, a plane still exits 0
# ---------------------------------------------------------------------------
OPEN_WORD = ("an element of a list[Class] (and a comprehension target "
             "over one) is an i64 word without its class where the "
             "operator only sees the value")
OPEN_REPORTS = [
    ("open_elem_add", "print(xl[0] + 1)\n", OPEN_WORD),
    ("open_elem_add_right", "print(1 + xl[0])\n", OPEN_WORD),
    ("open_elem_to_name_add", "t = xl[0]\nprint(t + 1)\n", OPEN_WORD),
    ("open_elem_with_field_add", "print(c.x + xl[0])\n", OPEN_WORD),
    ("open_comprehension_add", "print([t + 1 for t in xl])\n", OPEN_WORD),
    ("open_comprehension_neg", "print([-t for t in xl])\n", OPEN_WORD),
    ("open_elem_aug", "xl[0] += 1\nprint(xl[0].x)\n", OPEN_WORD),
    ("open_elem_to_name_aug", "t = xl[0]\nt += 1\nprint(t.x)\n", OPEN_WORD),
]

# ---------------------------------------------------------------------------
# 6. What must keep working: ==, !=, is, is not on instances, every
#    operator on a FIELD, instances passed around
# ---------------------------------------------------------------------------
KEEP_WORKING = [
    ("eq_self", "print(c == c)\n"),
    ("ne_self", "print(c != c)\n"),
    ("eq_int", "print(c == 1)\n"),
    ("ne_int", "print(c != 1)\n"),
    ("eq_other_instance", "print(c == c2)\n"),
    ("ne_other_instance", "print(c != c2)\n"),
    ("eq_other_class", "print(c == d)\n"),
    ("eq_chain", "print(c == c == c)\n"),
    ("eq_none", "print(c == None)\n"),
    ("ne_none", "print(c != None)\n"),
    ("eq_elem", "print(xl[0] == xl[1], xl[0] == xl[0])\n"),
    ("is_self", "print(c is c)\n"),
    ("is_other_instance", "print(c is c2, c is not c2)\n"),
    ("is_none", "print(c is None, c is not None)\n"),
    ("is_elem", "print(xl[0] is xl[1])\n"),
    ("field_add", "print(c.x + 1)\n"),
    ("field_order", "print(c.x < 2, c.x <= 1, c.x > 0, c.x >= 1)\n"),
    ("field_every_operator",
     "print(c.x + 1, c.x - 1, c.x * 2, c.x // 1, c.x % 1, c.x ** 2, "
     "c.x << 1, c.x >> 1, c.x & 1, c.x | 1, c.x ^ 1)\n"),
    ("field_neg", "c.x = 5\nprint(-c.x)\n"),
    ("field_neg_expression", "print(-(c.x + 2))\n"),
    ("field_neg_through_name", "k = c.x\nprint(-k)\n"),
    ("field_aug", "c.x += 1\nprint(c.x)\n"),
    ("field_aug_by_field", "c.x += c.x\nprint(c.x)\n"),
    ("print_field", "print(c.x)\n"),
    ("field_order_in_condition", "print(c.x > 0 and c.x < 5)\n"),
    ("pass_to_function", "def f(t: C) -> int:\n    return t.x\nprint(f(c))\n"),
    ("pass_to_dynamic_function", "def f(t):\n    return t.x\nprint(f(c))\n"),
    ("ctor_field_add", "print(C(5).x + 1)\n"),
    ("fn_field_add", "print(mk().x + 1)\n"),
    ("fn_field_neg", "print(-mk().x)\n"),
    ("elem_field_add", "print(xl[0].x + 1)\n"),
    ("elem_field_neg", "print(-xl[0].x)\n"),
    ("elem_field_order", "print(xl[0].x < 2)\n"),
    ("method_result_add",
     "class M:\n    z: int\n    def twice(self) -> int:\n        return self.z * 2\n"
     "m = M(4)\nprint(m.twice() + 1)\n"),
    ("method_neg_field",
     "class M:\n    z: int\n    def neg(self) -> int:\n        return -self.z\n"
     "m = M(4)\nprint(m.neg())\n"),
    ("method_field_order",
     "class M:\n    z: int\n    def lt(self) -> bool:\n        return self.z < 1\n"
     "m = M(4)\nprint(m.lt())\n"),
    ("loop_fields", "t = 0\nfor t2 in xl:\n    t = t + t2.x\nprint(t)\n"),
    ("scan_list_param",
     "def scan(items: list[C]) -> int:\n    total: int = 0\n    i: int = 0\n"
     "    while i < len(items):\n        it: C = items[i]\n"
     "        total += it.x\n        i += 1\n    return total\n"
     "print(scan([C(4), C(9)]))\n"),
    ("list_len", "print(len(xl))\n"),
    ("dynamic_instance_eq", "print(di == c, di == 1, di == di)\n"),
    ("uncalled_function_dynamic_param", "def f(t):\n    return t + 1\nprint('done')\n"),
    ("truthiness", "print(not c)\nif c:\n    print('yes')\n"),
]

# the programs of KEEP_WORKING that also run under real ASan, on the
# .ll of both planes
ASAN_NAMES = {
    "eq_self", "is_self", "field_neg", "field_every_operator",
    "field_aug_by_field", "pass_to_function", "pass_to_dynamic_function",
    "elem_field_neg", "method_neg_field", "loop_fields", "scan_list_param",
    "dynamic_instance_eq",
}
ASAN_PROGRAMS = [c for c in KEEP_WORKING if c[0] in ASAN_NAMES]
assert len(ASAN_PROGRAMS) == len(ASAN_NAMES)


def _all_refusals():
    """(key, body) of every program both planes must refuse."""
    return ([(("cpy", n), b) for n, b in REFUSE_CPYTHON_TEXT]
            + [(("plane", n), b) for n, b, _t in REFUSE_PLANE_TEXT]
            + [(("dead", n), b) for n, b, _t in DEAD_CODE_REFUSED]
            + [(("declared", n), b) for n, b, _t in DECLARED_CLASS_REFUSED]
            + [(("loud", n), b) for n, b in REFUSE_LOUD])


@pytest.fixture(scope="module")
def results():
    """Run every program on CPython, both compiled planes and (where it
    is the reference) the interpreter, once, in parallel."""
    sem._ensure_siluc1()
    cases = {}
    for key, body in _all_refusals():
        cases[key] = body
    for n, b in RUNTIME_TYPE_ERROR:
        cases[("panic", n)] = b
    for n, b in KEEP_WORKING:
        cases[("keep", n)] = b
    for n, b, _why in OPEN_REPORTS:
        cases[("open", n)] = b

    def run_one(item):
        (kind, name), body = item
        src = _HEAD + body
        cpy = _cpython_full(_cpython_twin(src))
        py = _or_hung(sem._build_and_run, src)
        s1 = _or_hung(sem._selfhosted_and_run, src)
        try:
            interp = _interp_full(src)
        except subprocess.TimeoutExpired:
            interp = _HUNG + ("",)
        return (kind, name), {"cpy": cpy, "python": py, "selfhosted": s1,
                              "interp": interp}

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        return dict(ex.map(run_one, cases.items()))


@pytest.mark.parametrize("key,body", _all_refusals(),
                         ids=[k[1] for k, _b in _all_refusals()])
def test_reference_interpreter_agrees(results, key, body):
    """`silu interpret` is the reference plane: it raises on every live
    shape CPython raises on - the same text, every record type named
    'SiluInstance', the plain operator where CPython says '+=' - and it
    runs what CPython runs (the dead code, the declared-class cases)."""
    res = results[key]
    c_rc, c_out, c_err = res["cpy"]
    i_rc, i_out, i_err = res["interp"]
    assert i_rc != _HUNG[0], f"{key[1]}: the interpreter did not exit"
    if c_rc == 0:
        assert (i_rc, i_out) == (c_rc, c_out), (
            f"{key[1]}: CPython runs it, the interpreter does not:\n"
            f"  interpret: ({i_rc}, {i_out!r}) {i_err.strip()[-200:]}"
        )
        return
    assert i_rc != 0 and i_out == c_out, (
        f"{key[1]}: CPython raises, the interpreter answered "
        f"({i_rc}, {i_out!r})"
    )
    last = (i_err.strip().splitlines() or [""])[-1]
    assert last.startswith("Runtime Error: "), last
    got = _INSTANCE_NAME.sub("<instance>", last[len("Runtime Error: "):])
    want = c_err[len("TypeError: "):]
    plain_op = _AUG_OP.sub(r"for \1", want)
    assert got in (_INSTANCE_NAME.sub("<instance>", want),
                   _INSTANCE_NAME.sub("<instance>", plain_op)), (
        f"{key[1]}: interpreter {last!r} != CPython {c_err!r}"
    )


def _assert_cpython_type_error(res, cid):
    c_rc, _c_out, c_err = res["cpy"]
    assert c_rc != 0 and c_err.startswith("TypeError: "), (
        f"{cid}: expected CPython TypeError, got rc={c_rc} err={c_err!r}"
    )
    return c_err[len("TypeError: "):]


def _assert_refused(res, cid):
    """Both planes refused the program before running it; their message
    bodies are returned (equal on both planes), after checking that
    the self-hosted plane's line is a TypeError."""
    msgs = {}
    for plane in PLANES:
        rc, out = res[plane]
        assert rc is None, (
            f"{cid} [{plane}]: expected compile-time refusal, got rc={rc} "
            f"out={out!r}"
        )
        msgs[plane] = _norm_refusal(out)
    raw_s1 = (res["selfhosted"][1] or "").strip().splitlines()[-1:]
    assert raw_s1 and raw_s1[0].startswith("TypeError: "), raw_s1
    assert msgs["python"] == msgs["selfhosted"], (
        f"{cid}: the two planes refuse differently:\n"
        f"  pybuild: {msgs['python']!r}\n  siluc1:  {msgs['selfhosted']!r}"
    )
    return msgs["python"]


@pytest.mark.parametrize("name,body", REFUSE_CPYTHON_TEXT,
                         ids=[c[0] for c in REFUSE_CPYTHON_TEXT])
def test_refuse_matches_cpython_message(results, name, body):
    res = results[("cpy", name)]
    expected = _assert_cpython_type_error(res, name)
    got = _assert_refused(res, name)
    assert got == expected, (
        f"{name}: refusal {got!r} != CPython {expected!r}"
    )
    assert "'C'" in got or "'D'" in got or "'M'" in got, (
        f"{name}: the refusal does not name the class: {got!r}"
    )


@pytest.mark.parametrize("name,body,expected", REFUSE_PLANE_TEXT,
                         ids=[c[0] for c in REFUSE_PLANE_TEXT])
def test_refuse_plane_wording_consistent(results, name, body, expected):
    res = results[("plane", name)]
    _assert_cpython_type_error(res, name)
    got = _assert_refused(res, name)
    assert got == expected, (
        f"{name}: refusal {got!r} != {expected!r}"
    )


@pytest.mark.parametrize("name,body,expected", DEAD_CODE_REFUSED,
                         ids=[c[0] for c in DEAD_CODE_REFUSED])
def test_refusal_is_by_static_kind_dead_code_too(results, name, body,
                                                 expected):
    """CPython runs the program (the operator is never reached); the
    converter converts every branch and refuses on the static kind."""
    res = results[("dead", name)]
    c_rc, c_out, c_err = res["cpy"]
    assert (c_rc, c_out) == (0, "done\n"), (
        f"{name}: CPython did not run the program: rc={c_rc} err={c_err!r}"
    )
    got = _assert_refused(res, name)
    assert got == expected, f"{name}: refusal {got!r} != {expected!r}"


@pytest.mark.parametrize("name,body,expected", DECLARED_CLASS_REFUSED,
                         ids=[c[0] for c in DECLARED_CLASS_REFUSED])
def test_refused_on_the_declared_class_of_an_i64_word(results, name, body,
                                                      expected):
    """CPython runs the program; both planes refuse it on the declared
    class. A change here must be deliberate: either the int is refused
    where it is stored into the list[Class] / the element-bound name
    (better), or the gate learned not to trust the record."""
    res = results[("declared", name)]
    c_rc, _c_out, c_err = res["cpy"]
    assert c_rc == 0, f"{name}: CPython did not run it: {c_err!r}"
    got = _assert_refused(res, name)
    assert got == expected, f"{name}: refusal {got!r} != {expected!r}"


@pytest.mark.parametrize("name,body", REFUSE_LOUD,
                         ids=[c[0] for c in REFUSE_LOUD])
def test_refuse_loud_naming_the_class(results, name, body):
    """The text is Silu's own (`cannot coerce instance:C to f64`); what
    the contract fixes is that it is a compile-time refusal, the same
    one on both planes, naming the class."""
    res = results[("loud", name)]
    _assert_cpython_type_error(res, name)
    got = _assert_refused(res, name)
    assert re.search(r"('C'|'D'|instance:[CD])", got), (
        f"{name}: the refusal does not name the class: {got!r}"
    )


@pytest.mark.parametrize("key,body", _all_refusals(),
                         ids=[k[1] for k, _b in _all_refusals()])
def test_python_plane_raises_type_error(results, key, body):
    """The Python plane's refusal IS a TypeError (the CLI prints the
    message without the class) and says what the CLI said."""
    src = _HEAD + body
    ir_tree = SiluIRGenerator().visit(ast.parse(src))
    with pytest.raises(TypeError) as excinfo:
        TypedCodegen().convert(json.dumps(ir_tree))
    assert str(excinfo.value) == _norm_refusal(results[key]["python"][1])


@pytest.mark.parametrize("name,body", RUNTIME_TYPE_ERROR,
                         ids=[c[0] for c in RUNTIME_TYPE_ERROR])
def test_dynamic_instance_fails_loudly_at_run_time(results, name, body):
    """A dynamic instance operand is not refused at compile time: the
    boxed operator raises at run time - one text on both planes, never
    a number."""
    res = results[("panic", name)]
    _assert_cpython_type_error(res, name)
    outs = {}
    for plane in PLANES:
        rc, out = res[plane]
        assert rc is not None and isinstance(rc, int) and rc >= 0, (
            f"{name} [{plane}]: refused at compile time, hung or died by "
            f"signal: rc={rc} out={out!r}"
        )
        assert rc == 1, f"{name} [{plane}]: exit {rc}, output {out!r}"
        last = (out.strip().splitlines() or [""])[-1]
        assert last.startswith("TypeError: "), (
            f"{name} [{plane}]: {out!r} is not a TypeError"
        )
        outs[plane] = _LINE_NO.sub("", last)
    assert outs["python"] == outs["selfhosted"], (
        f"{name}: the two planes describe the failure differently:\n"
        f"  pybuild: {outs['python']!r}\n  siluc1:  {outs['selfhosted']!r}"
    )


@pytest.mark.xfail(strict=True,
                   reason="an element of a list[Class] is an i64 word at "
                          "a binary operator / comprehension target / "
                          "augmented subscript: still the address")
@pytest.mark.parametrize("name,body,why", OPEN_REPORTS,
                         ids=[c[0] for c in OPEN_REPORTS])
def test_open_report_fails_loudly(results, name, body, why):
    """The contract every report above must end in: the planes refuse
    the program or fail at run time with a TypeError - they must not
    exit 0 (they print the heap address, `None` or `1.0` today)."""
    res = results[("open", name)]
    _assert_cpython_type_error(res, name)
    for plane in PLANES:
        rc, out = res[plane]
        assert rc is None or (rc == 1 and out.strip().startswith("TypeError:")), (
            f"{name} [{plane}]: still a silent answer ({why}): "
            f"rc={rc} out={out!r}"
        )


@pytest.mark.parametrize("name,body", KEEP_WORKING,
                         ids=[c[0] for c in KEEP_WORKING])
def test_instance_uses_that_keep_working(results, name, body):
    res = results[("keep", name)]
    c_rc, c_out, c_err = res["cpy"]
    assert c_rc == 0, f"{name}: CPython failed: {c_err}"
    i_rc, i_out, i_err = res["interp"]
    assert i_rc == 0, f"{name}: silu interpret failed: {i_err}"
    assert (i_rc, i_out) == (c_rc, c_out), (
        f"{name}: the interpreter and CPython disagree:\n"
        f"  interpret: {i_out!r}\n  CPython:    {c_out!r}"
    )
    for plane in PLANES:
        rc, out = res[plane]
        assert rc is not None and isinstance(rc, int) and rc >= 0, (
            f"{name} [{plane}]: refused at compile time, hung or died by "
            f"signal: rc={rc} out={out!r}"
        )
        assert (rc, out) == (i_rc, i_out), (
            f"{name} [{plane}]: got ({rc}, {out!r}), "
            f"expected ({i_rc}, {i_out!r})"
        )


# --- real ASan on the .ll of both planes, for the shapes that keep working

def _emit_ll_py(src: str) -> str:
    ir_tree = SiluIRGenerator().visit(ast.parse(src))
    return str(TypedCodegen().convert(json.dumps(ir_tree)))


def _emit_ll_siluc1(src: str) -> str:
    r = subprocess.run(
        [sem.SILUC1], input=src, capture_output=True, text=True,
        cwd=REPO, timeout=600,
    )
    assert r.returncode == 0, f"siluc1 failed:\n{r.stderr}\n{r.stdout}"
    return r.stdout


def test_asan_control():
    sys.path.insert(0, os.path.join(REPO, "tools"))
    import asan_run

    assert asan_run.control() == "heap-buffer-overflow"


@pytest.mark.parametrize("name,body", ASAN_PROGRAMS,
                         ids=[c[0] for c in ASAN_PROGRAMS])
def test_asan_clean(name, body):
    sys.path.insert(0, os.path.join(REPO, "tools"))
    import asan_run

    src = _HEAD + body
    i_rc, i_out, i_err = _interp_full(src)
    assert i_rc == 0, f"{name}: silu interpret failed: {i_err}"
    for plane, emit in (("pyll", _emit_ll_py), ("siluc1", _emit_ll_siluc1)):
        ll_text = emit(src)
        with tempfile.TemporaryDirectory() as td:
            binary = asan_run.build(ll_text, td)
            res = asan_run.run(binary)
        out = res.stdout.decode("utf-8", "replace")
        assert res.kind is None, (
            f"ASan {res.kind} on {name} ({plane}): {res.summary}\n"
            f"{res.stderr[-1500:]}"
        )
        assert res.returncode == 0, (
            f"{name} ({plane}) exited {res.returncode}: {out!r}"
        )
        assert out == i_out, f"{name} ({plane}): got {out!r}, want {i_out!r}"
