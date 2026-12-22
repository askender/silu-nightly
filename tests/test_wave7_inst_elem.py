"""Wave 7: the elements of a `list[Class]` and the class records.

An element of a `list[C]` rides as an i64 word (the instance pointer)
and the converter knows its class only from name-keyed records. Before
this wave both typed planes accepted, identically:

  * an instance under a binary operator: `xl[0] + 1`, `t + 1` for
    `t = xl[0]`, `xl[0] += 1`, `[t + 1 for t in xl]` printed the heap
    ADDRESS (wave 6's gate read the node for ordering and unary minus
    only; `_typed_binop` saw the value);
  * anything stored into a `list[C]`: `xl.append(5)`, `xl[0] = 9`,
    `xl = [8]` - the next field read SIGSEGV'd (i6, i7);
  * a stale record: `t = xl[0]; t = 7; print(t.x)` read address 7
    (SIGSEGV, i5);
  * `c == 1.5` was refused by the float coercion, `print(xl[0])`,
    `isinstance(xl[0], C)`, `isinstance(xl[0], int)`, `int(xl[0])`,
    `range(xl[0])` (a hang), `xs[xl[0]]`, `xs.append(xl[0])` for a
    `list[int]` - all on the address;
  * a `list[C]` parameter took `f([1, 2])`, `f(xs)` and any dynamic
    list unchecked.

Now the class of an element is a checked fact:

  * the value is classed where it is produced - `_note_instance_word`
    notes the class beside the SSA value (`_word_class`), so the
    consumers of a bare value (the box, the coercions, print, int(),
    len(), isinstance, `is`, count/index) see an instance; the
    representation stays the i64 word, so every corpus program's `.ll`
    is byte-identical;
  * the binary gate, pow and the augmented forms read the operand's
    node: an instance operand is CPython's TypeError, the class named;
  * `_instance_elem_word` is the one place a value enters an
    instance-element list: statically not an instance of the class is
    a compile-time TypeError, a dynamic value is unboxed as one at run
    time; `xs += v` and a `list[C]` parameter are checked at the call
    site;
  * an instance is never coerced to i64 (`_coerce` refuses it), and
    the word paths are explicit;
  * a name's class record follows what its slot holds
    (`_rebind_class_record`): bound to an int, the record goes.

Expected messages: CPython's own TypeError text at test time for every
program CPython refuses (each record class gets the `__init__` that
assigns its fields in declaration order, as in test_wave6_inst_ops).
For the programs CPython RUNS - Python does not enforce a `list[C]`
annotation - the text is Silu's own (`cannot coerce i64 to
instance:C`): the contract is a compile-time refusal, one text on both
planes, naming what was stored and where.

A list[Class] that crosses into the dynamic world (`print(xl)`, `ys =
xl`, `f(xl)` for an object parameter, `xl + [C(3)]`) is a list of its
instances now (`_box_instance_list`): rawlist_to_pylist made an int box
of every element word, i.e. of the address - `print(xl)` printed
`[5737824448, 5737824464]`. With it, a list name's element class
follows its binding (`_rebind_list_record`): a typed list[int] is
refused, a `-> list[C]` function must return the class or a dynamic
list.

A DYNAMIC list enters a list[C] where the record is - a `list[C]`
parameter at the call, a `list[C]` name at its declaration or a
rebinding, a `-> list[C]` return - through one run-time conversion
(`_pylist_instance_words`): every element must be an instance of the
class, or `TypeError: expected an instance of C` where it enters
(STORE_RUNTIME). The list unboxer took any instance box's pointer of
whatever class, and the record was dropped with the binding: the name
was a list[int] from there, its field reads refused (the stale record
made `ys[0].x` SIGSEGV). The probe battery pins a program of the shape
(`xs = [jstr('u'), jstr('v')]; jarr(xs)`).

Still refused, by name, although CPython runs the program
(REFUSED_BUT_CPYTHON_RUNS): a slice of a `list[C]` (the slice path
holds the elements as ints), `insert` / `extend` on a typed list
(unsupported on any typed list), a typed list[int] returned by a
`-> list[C]` function, and an instance word for a parameter that the
inference typed as int (`f(t)` for an unannotated `t`).

A dynamic value enters a slot DECLARED with a class - a name (`e: C =
di`), an instance field, a parameter, a return - only as an instance
OF THAT class (`_unbox` for a class's kind, `pyobj_unwrap_instance_of`,
emitted on first use): the tag-only unbox took any instance, so one of
ANOTHER class kept the class record and the next field read went
through the wrong record - out of a record with fewer fields
(STORE_RUNTIME, "store_runtime_declared_*", "store_runtime_param_*").
None stays the null instance there (the documented open report).

A dynamic callee that changes a `list[Class]` it was given (`put(xl)`)
writes the list back from the boxed one: an element that is not an
instance of the class is `TypeError: expected an instance of <class>` at
run time (STORE_RUNTIME) - an instance of ANOTHER class too: its fields
are not the class's. The programs that keep working also run under real
ASan on the `.ll` of both planes - the first write-back gave
`rawlist_new` a length where it takes an element size, and three
elements wrote past the block.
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
import test_wave6_inst_ops as w6  # noqa: E402
from silu.ir_generator import SiluIRGenerator  # noqa: E402
from silu.typed_codegen import TypedCodegen  # noqa: E402

PLANES = w6.PLANES
WORKERS = w6.WORKERS
_LINE_NO = w6._LINE_NO
_INSTANCE_NAME = w6._INSTANCE_NAME

_HEAD = (
    "class C:\n"
    "    x: int\n"
    "class D:\n"
    "    y: int\n"
    "class H:\n"
    "    inner: C\n"
    "    items: list[C]\n"
    "class M:\n"
    "    z: int\n"
    "    def twice(self) -> int:\n"
    "        return self.z * 2\n"
    "c = C(1)\n"
    "c2 = C(2)\n"
    "d = D(1)\n"
    "h = H(C(5), [C(6), C(7)])\n"
    "m = M(4)\n"
    "xl: list[C] = [C(1), C(2)]\n"
    "yl: list[C] = []\n"
    "xs: list[int] = [1, 2]\n"
    "n: int = 1\n"
    "fl: float = 1.5\n"
    "flag: bool = True\n"
    "s = 's'\n"
    "def pick(v):\n"
    "    return v\n"
    "_a = pick(1)\n"
    "_b = pick('x')\n"
    "dyn = pick(1)\n"
    "di = pick(C(3))\n"
    "dl = pick([1, 2])\n"
    "def use(items: list[C]) -> int:\n"
    "    total: int = 0\n"
    "    for it in items:\n"
    "        total += it.x\n"
    "    return total\n"
    "def size(items: list[C]) -> int:\n"
    "    return len(items)\n"
)

# ---------------------------------------------------------------------------
# 1. Every binary / ordering operator, and unary minus, on an element
#    reached by a subscript, by pop(), through a name bound from one, as
#    a comprehension target, and through a holder's list field: CPython's
#    TypeError text, verbatim, on both planes
# ---------------------------------------------------------------------------
_ELEMS = [("subscript", "xl[0]"), ("pop", "xl.pop()"), ("name", "e")]
_BINOPS = ["+", "-", "*", "/", "//", "%", "**", "<<", ">>", "&", "|", "^"]
_ORDER = ["<", "<=", ">", ">="]
_OPID = {"+": "add", "-": "sub", "*": "mul", "/": "truediv", "//": "floordiv",
         "%": "mod", "**": "pow", "<<": "lshift", ">>": "rshift", "&": "bitand",
         "|": "bitor", "^": "bitxor", "<": "lt", "<=": "le", ">": "gt",
         ">=": "ge"}


def _operator_programs():
    out = []
    for tag, expr in _ELEMS:
        pre = "e = xl[0]\n" if tag == "name" else ""
        for op in _BINOPS + _ORDER:
            out.append((f"{tag}_{_OPID[op]}_right",
                        pre + f"print({expr} {op} 1)\n"))
            out.append((f"{tag}_{_OPID[op]}_left",
                        pre + f"print(1 {op} {expr})\n"))
        out.append((f"{tag}_neg", pre + f"print(-{expr})\n"))
    for op in _BINOPS + _ORDER:
        out.append((f"target_{_OPID[op]}_right",
                    f"print([t {op} 1 for t in xl])\n"))
        out.append((f"target_{_OPID[op]}_left",
                    f"print([1 {op} t for t in xl])\n"))
    out.append(("target_neg", "print([-t for t in xl])\n"))
    out.append(("field_subscript_add", "print(h.items[0] + 1)\n"))
    out.append(("field_subscript_neg", "print(-h.items[0])\n"))
    out.append(("field_pop_add", "print(h.items.pop() + 1)\n"))
    out.append(("elem_and_field_list_elem", "print(xl[0] + h.items[0])\n"))
    return out


OPERATORS = _operator_programs()

# ---------------------------------------------------------------------------
# 2. Augmented on an element / on a name bound from one: the same
#    refusal, naming the plain operator (CPython says `+=`)
# ---------------------------------------------------------------------------
AUGMENTED = [
    ("aug_subscript_add", "xl[0] += 1\nprint(xl[0].x)\n"),
    ("aug_subscript_mul", "xl[0] *= 2\nprint(xl[0].x)\n"),
    ("aug_subscript_var_index", "xl[n] <<= 1\nprint(xl[0].x)\n"),
    ("aug_subscript_by_elem", "xl[0] += xl[1]\nprint(xl[0].x)\n"),
    ("aug_subscript_by_instance", "xl[0] += c\nprint(xl[0].x)\n"),
    ("aug_field_list_elem", "h.items[0] -= 1\nprint(h.items[0].x)\n"),
    ("aug_name_add", "e = xl[0]\ne += 1\nprint(e.x)\n"),
    ("aug_name_floordiv", "e = xl[0]\ne //= 1\nprint(e.x)\n"),
    ("aug_name_bitor", "e = xl[0]\ne |= 1\nprint(e.x)\n"),
    ("aug_name_by_instance", "e = xl[0]\ne += c\nprint(e.x)\n"),
    ("aug_loop_target", "for t in xl:\n    t += 1\nprint('done')\n"),
]

# ---------------------------------------------------------------------------
# 3. The record is enforced where the value ENTERS the list[Class]: a
#    compile-time TypeError on both planes. CPython runs every one of
#    them (an annotation is not a run-time check).
# ---------------------------------------------------------------------------
STORE_REFUSED = [
    # --- list literals
    ("literal_int", "z: list[C] = [C(1), 5]\nprint(len(z))\n",
     "cannot coerce i64 to instance:C"),
    ("literal_int_first", "z: list[C] = [5, C(1)]\nprint(len(z))\n",
     "cannot coerce i64 to instance:C"),
    ("literal_all_ints", "z: list[C] = [1, 2]\nprint(len(z))\n",
     "cannot coerce i64 to instance:C"),
    ("literal_float", "z: list[C] = [C(1), 1.5]\n",
     "cannot coerce f64 to instance:C"),
    ("literal_bool", "z: list[C] = [C(1), True]\n",
     'cannot coerce i1 to instance:C'),
    ("literal_str", "z: list[C] = [C(1), 's']\n",
     'cannot coerce rawstr to instance:C'),
    ("literal_other_class", "z: list[C] = [C(1), D(1)]\n",
     "cannot coerce instance:D to instance:C"),
    ("literal_int_var", "z: list[C] = [C(1), n]\n",
     "cannot coerce i64 to instance:C"),
    ("literal_typed_list", "z: list[C] = [C(1), xs]\n",
     'cannot coerce rawlist_i64 to instance:C'),
    ("literal_none", "z: list[C] = [C(1), None]\n",
     "'NoneType' object cannot be stored in a list[C]"),
    ("literal_in_function",
     "def f() -> int:\n    z: list[C] = [C(1), 5]\n    return len(z)\nprint(f())\n",
     "cannot coerce i64 to instance:C"),
    ("literal_rebind", "xl = [8]\nprint(len(xl))\n",
     "cannot coerce i64 to instance:C"),
    ("literal_times_count", "z: list[C] = [C(1), 2] * 3\n",
     "cannot coerce i64 to instance:C"),
    # --- a holder's list field, at construction and at assignment
    ("field_ctor_int", "h2 = H(C(5), [C(6), 7])\n",
     "cannot coerce i64 to instance:C"),
    ("field_assign_int", "h.items = [C(6), 7]\n",
     "cannot coerce i64 to instance:C"),
    ("field_assign_other_class", "h.items = [D(1)]\n",
     "cannot coerce instance:D to instance:C"),
    # --- subscript store
    ("store_int", "xl[0] = 9\nprint(len(xl))\n",
     "cannot coerce i64 to instance:C"),
    ("store_other_class", "xl[0] = D(1)\n",
     "cannot coerce instance:D to instance:C"),
    ("store_float", "xl[0] = 1.5\n",
     "cannot coerce f64 to instance:C"),
    ("store_str", "xl[0] = 's'\n",
     'cannot coerce rawstr to instance:C'),
    ("store_none", "xl[0] = None\n",
     "'NoneType' object cannot be stored in a list[C]"),
    ("store_field_elem", "h.items[1] = 9\n",
     "cannot coerce i64 to instance:C"),
    ("store_in_function",
     "def f(items: list[C]) -> int:\n    items[0] = 9\n    return len(items)\nprint(f(xl))\n",
     "cannot coerce i64 to instance:C"),
    # --- append
    ("append_int", "xl.append(5)\nprint(len(xl))\n",
     "cannot coerce i64 to instance:C"),
    ("append_int_expr", "xl.append(n + 1)\n",
     "cannot coerce i64 to instance:C"),
    ("append_call_returning_int",
     "def five() -> int:\n    return 5\nxl.append(five())\n",
     'cannot coerce i64 to instance:C'),
    ("append_other_class", "xl.append(D(1))\n",
     "cannot coerce instance:D to instance:C"),
    ("append_float", "xl.append(1.5)\n",
     "cannot coerce f64 to instance:C"),
    ("append_str", "xl.append('s')\n",
     'cannot coerce rawstr to instance:C'),
    ("append_none", "xl.append(None)\n",
     "'NoneType' object cannot be stored in a list[C]"),
    ("append_typed_list", "xl.append(xs)\n",
     'cannot coerce rawlist_i64 to instance:C'),
    ("append_field_list", "h.items.append(5)\n",
     "cannot coerce i64 to instance:C"),
    ("append_in_function",
     "def f(items: list[C]) -> int:\n    items.append(5)\n    return len(items)\nprint(f(xl))\n",
     "cannot coerce i64 to instance:C"),
    ("append_method_param_list",
     "class MM:\n    z: int\n    def put(self, items: list[C]) -> int:\n"
     "        items.append(5)\n        return len(items)\n"
     "m = MM(1)\nprint(m.put(xl))\n",
     "cannot coerce i64 to instance:C"),
    # --- insert / extend: not supported on a typed list at all, so the
    #     element is never stored unchecked
    ("insert_int", "xl.insert(0, 5)\n", "method 'insert' is not supported on list[C]"),
    ("insert_instance", "xl.insert(0, C(3))\n", "method 'insert' is not supported on list[C]"),
    ("extend_ints", "xl.extend([5])\n", "method 'extend' is not supported on list[C]"),
    ("extend_instances", "xl.extend([C(3)])\n", "method 'extend' is not supported on list[C]"),
    ("extend_field_list", "h.items.extend([5])\n", "method 'extend' is not supported on list[C]"),
    # --- `xs += v`
    ("aug_list_ints", "xl += [5]\n", "'+=' on a list[C] takes a list literal of C instances or another list[C] - append each element"),
    ("aug_list_other_class", "xl += [D(1)]\n", "'+=' on a list[C] takes a list literal of C instances or another list[C] - append each element"),
    ("aug_list_int_list", "xl += xs\n", "'+=' on a list[C] takes a list literal of C instances or another list[C] - append each element"),
    ("aug_list_mixed", "xl += [C(3), 5]\n", "'+=' on a list[C] takes a list literal of C instances or another list[C] - append each element"),
    ("aug_list_dynamic", "xl += dl\n", "'+=' on a list[C] takes a list literal of C instances or another list[C] - append each element"),
    ("aug_list_field", "h.items += [5]\n", "'+=' on a list[C] takes a list literal of C instances or another list[C] - append each element"),
    # --- a list[C] parameter: only a list provably of the class
    ("param_int_literal", "print(size([1, 2]))\n", 'cannot pass a list holding a value that is not a C to a list[C] parameter'),
    ("param_int_list", "print(size(xs))\n", 'cannot pass a list[int] to a list[C] parameter'),
    ("param_mixed_literal", "print(size([C(1), 5]))\n", 'cannot pass a list holding a value that is not a C to a list[C] parameter'),
    ("param_other_class", "print(size([D(1)]))\n", 'cannot pass a list holding a value that is not a C to a list[C] parameter'),
    ("param_in_function",
     "def f() -> int:\n    return size([1, 2])\nprint(f())\n", 'cannot pass a list holding a value that is not a C to a list[C] parameter'),
    # --- a typed list[int] bound to a list[C] name
    ("bind_int_list", "ys2: list[C] = xs\nprint(len(ys2))\n",
     "cannot coerce list[int] to list[C]"),
]

# a dynamic value that is not an instance of the class reaches the
# list: the program compiles, and fails loudly at run time, one text on
# both planes - never a record of another class behind a list[C] name
STORE_RUNTIME = [
    ("store_runtime_int", "xl.append(dyn)\nprint(len(xl))\n"),
    ("store_runtime_subscript", "xl[0] = dyn\nprint(len(xl))\n"),
    ("store_runtime_none", "xl.append(pick(None))\nprint(len(xl))\n"),
    ("store_runtime_call",
     "def five() -> int:\n    return 5\nxl.append(pick(five()))\n"),
    ("store_runtime_literal", "z: list[C] = [C(1), dyn]\nprint(len(z))\n"),
    ("store_runtime_field_list", "h.items.append(dyn)\n"),
    ("store_runtime_str", "xl.append(pick(s))\nprint(len(xl))\n"),
    # an instance of ANOTHER class: its fields are not the class's
    ("store_runtime_other_class", "dd = pick(d)\nyl.append(dd)\nprint(len(yl))\n"),
    ("store_runtime_other_class_store",
     "dd = pick(d)\nxl[0] = dd\nprint(len(xl))\n"),
    ("store_runtime_other_class_literal",
     "dd = pick(d)\nz: list[C] = [C(1), dd]\nprint(len(z))\n"),
    # a dynamic callee appends to the list it was given
    ("store_runtime_dynamic_callee",
     "def put(o):\n    o.append(5)\nput(xl)\nprint(len(xl))\n"),
    ("store_runtime_dynamic_callee_other_class",
     "def put(o):\n    o.append(D(9))\nput(xl)\nprint(len(xl))\n"),
    ("store_runtime_dynamic_callee_none",
     "def put(o):\n    o.append(None)\nput(xl)\nprint(len(xl))\n"),
    # a whole dynamic list enters a list[C] - a parameter, a name, a
    # return: every element is checked where it enters
    ("store_runtime_param_dynamic_list", "print(size(dl))\n"),
    ("store_runtime_param_literal_dynamic_int",
     "print(size([C(1), dyn]))\n"),
    ("store_runtime_rebind_dynamic_ints", "yl = dl\nprint(len(yl))\n"),
    ("store_runtime_declared_from_dynamic_ints",
     "ys2: list[C] = dl\nprint(len(ys2))\n"),
    ("store_runtime_concat_dynamic_ints",
     "yl = yl + dl\nprint(len(yl))\n"),
    ("store_runtime_declared_from_list_call_ints",
     "ys2: list[C] = list(dl)\nprint(len(ys2))\n"),
    ("store_runtime_declared_from_conditional_ints",
     "ys2: list[C] = dl if n else xl\nprint(len(ys2))\n"),
    ("store_runtime_function_returns_dynamic",
     "def g() -> list[C]:\n    return dl\nys = g()\nprint(len(ys))\n"),
    # a dynamic instance of another class into a slot DECLARED with the
    # class - a name, a field, a parameter, a return, a loop variable
    # that iterated a list[C]: through the wrong record, a field read
    # of the 2-field C left the 1-field D's record
    # (E has C's field too, so CPython runs each of these to the end:
    # the value is an E wherever the program says C)
    ("store_runtime_declared_name_other_class",
     "class E:\n    x: int\nev = pick(E(7))\n"
     "c3: C = ev\nprint(c3.x)\n"),
    ("store_runtime_field_other_class",
     "class E:\n    x: int\nev = pick(E(7))\n"
     "h.inner = ev\nprint(h.inner.x)\n"),
    ("store_runtime_constructor_field_other_class",
     "class E:\n    x: int\nev = pick(E(7))\n"
     "h2 = H(ev, [])\nprint(h2.inner.x)\n"),
    ("store_runtime_param_other_class",
     "class E:\n    x: int\nev = pick(E(7))\n"
     "def g(p: C) -> int:\n    return p.x\nprint(g(ev))\n"),
    ("store_runtime_method_param_other_class",
     "class MM:\n    z: int\n"
     "    def get(self, p: C) -> int:\n        return p.x\n"
     "m2 = MM(1)\nclass E:\n    x: int\nev = pick(E(7))\n"
     "print(m2.get(ev))\n"),
    ("store_runtime_return_other_class",
     "def g() -> C:\n    return ev\nclass E:\n    x: int\nev = pick(E(7))\n"
     "print(g().x)\n"),
    ("store_runtime_loop_target_other_class",
     "class E:\n    x: int\nev = pick(E(7))\n"
     "for t in xl:\n    pass\nfor t in pick([ev]):\n    print(t.x)\n"),
    ("store_runtime_loop_target_int",
     "for t in xl:\n    pass\nfor t in [1, 2]:\n    pass\nprint(len(xl))\n"),
]

# ---------------------------------------------------------------------------
# 4. Refused by name although CPython runs the program: loud, one text
#    on both planes. Each is a shape the converter cannot compile
#    correctly today - never an approximation of it.
# ---------------------------------------------------------------------------
REFUSED_BUT_CPYTHON_RUNS = [
    # a slice of a list[Class]: the slice path boxes the elements as ints
    ("slice_store", "ys = xl[0:1]\nprint(ys[0].x)\n",
     "slicing a list[C] is not supported (a slice would hold its "
     "instances as ints) - copy the elements in a loop"),
    ("slice_compare", "ys = xl[0:1]\nprint(ys == xl, ys[0].x)\n",
     "slicing a list[C] is not supported (a slice would hold its "
     "instances as ints) - copy the elements in a loop"),
    ("slice_field_list", "print(len(h.items[0:1]))\n",
     "slicing a list[C] is not supported (a slice would hold its "
     "instances as ints) - copy the elements in a loop"),
    # an instance word for a parameter the inference typed as int (the
    # call-site inference resolves an element of a list[Class] to int)
    ("unannotated_param_elem",
     "def f(o) -> int:\n    return o.x\nprint(f(xl[0]))\n",
     "cannot coerce instance:C to i64"),
    ("unannotated_param_word",
     "def f(o) -> int:\n    return o.x\ne = xl[0]\nprint(f(e))\n",
     "cannot coerce instance:C to i64"),
    # typed list += typed list is refused for every element kind
    ("plus_eq_other_list", "yl += xl\nprint(len(yl))\n",
     "cannot coerce rawlist_i64 to i64"),
    # a loop variable that iterated a list[C], rebound by a loop over
    # a list of another class's instances: its slot is the class's
    ("loop_target_other_class_literal",
     "for t in xl:\n    pass\nfor t in [d]:\n    print(t.y)\n",
     "'C' object has no attribute 'y'"),
    # a typed list[int] returned by a `-> list[C]` function
    ("function_returns_list_int",
     "def g() -> list[C]:\n    return xs\nys = g()\nprint(len(ys))\n",
     "cannot return a list whose elements are not known to be C from a "
     "function annotated -> list[C]"),
]

# ---------------------------------------------------------------------------
# 5. The class records are exact. The three programs that SIGSEGV'd on
#    both planes (i5, i6, i7) end in a compile-time refusal; the
#    interpreter raises the same AttributeError at run time.
# ---------------------------------------------------------------------------
_I5 = "t = xl[0]\nt = 7\nprint(t.x)\n"
_I6 = "xl = [8]\nprint(xl[0].x)\n"
_I7 = "xl.append(5)\nprint(xl[2].x)\n"
STALE_RECORD = [
    ("i5_name_rebound_to_int", _I5, "'int' object has no attribute 'x'"),
    ("i6_list_rebound_to_ints", _I6, "cannot coerce i64 to instance:C"),
    ("i7_int_appended", _I7, "cannot coerce i64 to instance:C"),
    ("name_rebound_to_int_method", "e = xl[0]\ne = 7\nprint(e.twice)\n",
     "'int' object has no attribute 'twice'"),
    ("loop_int_after_word", "t = xl[0]\nfor t in [1, 2]:\n    pass\nprint(t.x)\n",
     "'int' object has no attribute 'x'"),
    ("loop_range_after_word", "t = xl[0]\nfor t in range(2):\n    pass\nprint(t.x)\n",
     "'int' object has no attribute 'x'"),
    ("tuple_after_word", "t = xl[0]\nt, k = 7, 1\nprint(t.x)\n",
     "'int' object has no attribute 'x'"),
    ("multi_after_word", "t = xl[0]\nt = k = 7\nprint(t.x)\n",
     "'int' object has no attribute 'x'"),
    ("match_int_after_word",
     "t = xl[0]\nmatch n:\n    case 1:\n        t = 7\nprint(t.x)\n",
     "'int' object has no attribute 'x'"),
    ("word_other_class_field", "e = xl[0]\ne = d\nprint(e.x)\n",
     "'D' object has no attribute 'x'"),
    ("dynamic_int_after_word", "e = xl[0]\ne = dyn\nprint(e.x)\n",
     "'int' object has no attribute 'x'"),
    # (a dynamic list bound to a list[C] name is checked at run time
    # now: STORE_RUNTIME - the stale record SIGSEGV'd on both planes)
]

# ---------------------------------------------------------------------------
# 6. What must work, like the interpreter (and CPython)
# ---------------------------------------------------------------------------
KEEP_WORKING = [
    # the comprehension target is the class: a field read, methods
    ("comprehension_field_read", "print([t.x for t in xl])\n"),
    ("comprehension_method",
     "def twice(v: C) -> int:\n    return v.x * 2\n"
     "print([twice(t) for t in xl])\n"),
    ("comprehension_filtered", "print([t.x for t in xl if t.x > 1])\n"),
    ("comprehension_of_words", "ys = [t for t in xl]\nprint(len(ys), ys[0].x)\n"),
    ("field_read", "print(xl[0].x, xl[1].x, xl.pop().x)\n"),
    ("field_read_name", "e = xl[0]\nprint(e.x)\n"),
    ("field_read_name_chain", "e = xl[0]\ne2 = e\nprint(e2.x, e2 is e, e2 == xl[0])\n"),
    ("method_call", "class MM:\n    z: int\n    def add(self, k: int) -> int:\n"
     "        return self.z + k\n"
     "ml: list[MM] = [MM(3)]\nprint(ml[0].add(4))\n"),
    ("field_read_holder_list", "print(h.items[0].x, h.items[1].x)\n"),
    ("field_arith", "print(xl[0].x + 1, xl[0].x * 2, -xl[0].x)\n"),
    ("field_list_pass", "print(use(h.items))\n"),
    ("list_pass", "print(use(xl), use(yl))\n"),
    ("list_literal_pass", "print(use([C(4), C(9)]))\n"),
    ("class_param", "def f(t: C) -> int:\n    return t.x\nprint(f(c), f(xl[0]))\n"),
    ("class_param_from_name",
     "def f(t: C) -> int:\n    return t.x\ne = xl[0]\ne2 = e\nprint(f(e), f(e2))\n"),
    ("class_param_other_function_result",
     "def f(t: C) -> int:\n    return t.x\ndef g() -> C:\n    return c\nprint(f(g()))\n"),
    ("loop_fields", "total = 0\nfor t in xl:\n    total += t.x\nprint(total)\n"),
    ("loop_with_index", "total = 0\nfor i in range(len(xl)):\n    total += xl[i].x\nprint(total)\n"),
    ("append_instances", "yl.append(C(3))\nyl.append(xl[0])\ne = xl[1]\nyl.append(e)\n"
     "print(len(yl), yl[0].x, yl[1].x, yl[2].x)\n"),
    ("store_instances", "xl[0] = C(9)\nxl[1] = xl[0]\nprint(xl[0].x, xl[1].x)\n"),
    ("aug_list_instances", "xl += [C(3)]\nprint(len(xl), xl[2].x)\n"),
    ("store_field_instance", "h.items[0] = C(8)\nprint(h.items[0].x)\n"),
    ("append_field_instance", "h.items.append(C(8))\nprint(len(h.items))\n"),
    ("store_dynamic_instance", "xl.append(di)\nprint(len(xl))\n"),
    ("store_dynamic_instance_store", "xl[0] = di\nprint(xl[0].x)\n"),
    ("store_dynamic_function_result",
     "def mk() -> C:\n    return C(3)\nyl.append(pick(mk()))\nprint(len(yl), yl[0].x)\n"),
    ("rebind_word_to_instance", "e = xl[0]\ne = C(7)\nprint(e.x)\n"),
    ("rebind_word_to_other_word", "e = xl[0]\ne = xl[1]\nprint(e.x)\n"),
    ("rebind_annotated_word_to_instance", "e: C = xl[0]\ne = C(7)\nprint(e.x)\n"),
    ("rebind_word_tuple", "e = xl[0]\ne, k = C(7), 3\nprint(e.x, k)\n"),
    ("rebind_word_call", "def g() -> C:\n    return C(4)\ne = xl[0]\ne = g()\nprint(e.x)\n"),
    ("rebind_word_other_class", "e = xl[0]\ne = h.inner\nprint(e.x)\n"),
    ("int_name_rebound_to_word", "k = 5\nk = xl[0]\nprint(k.x, k is xl[0])\n"),
    ("word_other_class_then_own_field", "e = xl[0]\ne = d\nprint(e.y)\n"),
    # --- == / != against every other kind, and between instances
    ("eq_self", "print(c == c, c != c)\n"),
    ("eq_alias", "c3 = c\nprint(c == c3, c != c3, c3 is c)\n"),
    ("eq_other_instance", "print(c == c2, c != c2)\n"),
    ("eq_int", "print(c == 1, c != 1)\n"),
    ("eq_float", "print(c == 1.5, c != 1.5)\n"),
    ("eq_bool", "print(c == True, c != True)\n"),
    ("eq_str", "print(c == 's', c != 's', c == s)\n"),
    ("eq_none", "print(c == None, c != None)\n"),
    ("eq_other_class", "print(c == d, c != d)\n"),
    ("eq_typed_list", "print(c == xs, c != xs)\n"),
    ("eq_instance_list", "print(c == xl, c != xl)\n"),
    ("eq_dynamic_int", "print(c == dyn, c != dyn)\n"),
    ("eq_chain", "print(c == c == c, c == c2 == c)\n"),
    ("eq_elem_float", "print(xl[0] == 1.5, xl[0] != 1.5)\n"),
    ("eq_elem_int", "print(xl[0] == 1, xl[0] != 1, xl[0] == True)\n"),
    ("eq_elem_str", "print(xl[0] == 's', xl[0] != s)\n"),
    ("eq_elem_none", "print(xl[0] == None, xl[0] != None)\n"),
    ("eq_elem_self", "print(xl[0] == xl[0], xl[0] != xl[0], xl[0] == xl[1])\n"),
    ("eq_elem_and_instance", "print(xl[0] == c, xl[0] != c, c == xl[0])\n"),
    ("eq_name_float", "e = xl[0]\nprint(e == 1.5, e != 1.5, e == e, e == xl[0])\n"),
    ("eq_pop", "print(xl.pop() == c2, xl.pop() == c)\n"),
    ("eq_instance_field", "print(h.inner == C(5), h.inner == h.inner)\n"),
    ("eq_comprehension", "print([t == xl[0] for t in xl])\n"),
    # --- is / is not
    ("is_elem", "print(xl[0] is xl[0], xl[0] is xl[1], xl[0] is not None)\n"),
    ("is_elem_and_var", "print(xl[0] is c, c is xl[0], xl[0] is not c)\n"),
    ("is_name", "e = xl[0]\nprint(e is xl[0], e is c, e is None)\n"),
    ("is_field_list_elem", "print(h.items[0] is h.items[0], h.items[0] is c)\n"),
    # --- instances in dynamic containers
    ("dynamic_list_of_instances", "l = [c, c2]\nprint(l[0] == c, l[0] is c, l[1] == c)\n"),
    ("dynamic_list_eq", "print([c] == [c], [c] == [c2], [c] == [1])\n"),
    ("dynamic_dict_value", "dd = {1: c}\nprint(dd[1] == c, dd[1] is c)\n"),
    ("dynamic_dict_key", "dd = {}\ndd[c] = 5\nprint(dd[c], len(dd))\n"),
    ("dynamic_word_key", "e = xl[0]\ndd = {}\ndd[e] = 5\nprint(dd[e], len(dd))\n"),
    ("dynamic_instance_eq", "print(di == c, di == 1, di == 1.5)\n"),
    ("dynamic_container_holds_word", "e = xl[0]\nl = [e]\nprint(l[0] is xl[0], l[0] == c)\n"),
    ("in_dynamic_list", "print(c in [c], c in [c2], c not in [c])\n"),
    ("count_index", "print(xl.count(xl[0]), xl.index(xl[1]), xl.count(c))\n"),
    ("count_word", "e = xl[0]\nprint(xl.count(e), xl.index(e))\n"),
    # --- the word is an instance wherever a bare value is consumed
    ("isinstance_elem", "print(isinstance(xl[0], C), isinstance(xl[0], int))\n"),
    ("isinstance_name", "e = xl[0]\nprint(isinstance(e, C), isinstance(e, D))\n"),
    # --- the list itself crosses into the dynamic world: a list of
    #     its instances
    ("alias_field_read", "ys2 = xl\nprint(ys2[0].x, ys2[1].x, len(ys2))\n"),
    ("alias_elem_eq", "ys2 = xl\nprint(ys2[0] == xl[0], ys2 == xl)\n"),
    ("alias_loop", "ys2 = xl\nfor t in ys2:\n    print(t.x)\n"),
    ("alias_to_dynamic_function",
     "def f(o) -> int:\n    return o[0].x\nprint(f(xl))\n"),
    ("alias_field_write_through_dynamic_function",
     "def f(o) -> int:\n    o[0].x = 9\n    return o[0].x\nprint(f(xl), xl[0].x)\n"),
    ("concat_then_field", "z = xl + [C(3)]\nprint(z[0].x, z[2].x, len(z))\n"),
    ("list_eq_literal", "print(xl == [C(1), C(2)], xl == xl, yl == [])\n"),
    ("cond_list", "ys2 = xl if n else yl\nprint(ys2[0].x)\n"),
    # --- a dynamic list enters a list[C] where the record is: every
    #     element is checked at run time, and it is a list[C] after
    ("param_dynamic_instances", "print(use(pick([C(4), C(5)])))\n"),
    ("param_comprehension", "print(use([C(i) for i in range(2)]))\n"),
    ("param_literal_dynamic_element", "print(use([C(1), di]))\n"),
    ("param_function_result",
     "def mk():\n    return [C(7), C(8)]\nprint(use(mk()))\n"),
    ("param_empty_dynamic", "print(use(pick([])))\n"),
    ("param_list_call", "print(use(list([C(4), C(5)])))\n"),
    ("param_conditional", "print(use(pick([C(4)]) if n else yl))\n"),
    ("param_dynamic_other_function",
     "def show(items: list[C], tag) -> int:\n    total = 0\n"
     "    for it in items:\n        total += it.x\n"
     "    print(tag, len(items))\n    return total\n"
     "print(show(pick([C(4), C(5)]), 'n'))\n"),
    ("param_method_dynamic",
     "class MM:\n    z: int\n"
     "    def total(self, items: list[C]) -> int:\n"
     "        t = 0\n        for it in items:\n            t += it.x\n"
     "        return t\nm2 = MM(0)\nprint(m2.total(pick([C(4), C(5)])))\n"),
    ("declared_from_dynamic_instances", "ys2: list[C] = pick([C(7)])\nprint(ys2[0].x)\n"),
    ("rebind_to_dynamic_instances", "yl = pick([C(7), C(8)])\nprint(yl[1].x, len(yl))\n"),
    ("concat_dynamic_instances", "z = xl + pick([C(3)])\nprint(len(z), z[2].x)\n"),
    ("function_returns_dynamic_instances",
     "def g() -> list[C]:\n    return pick([C(7)])\nys = g()\nprint(ys[0].x)\n"),
    ("function_returns_comprehension",
     "def g() -> list[C]:\n    return [C(i) for i in range(2)]\nprint(g()[1].x)\n"),
    ("function_param_callee_appends",
     "def put(items: list[C]) -> None:\n    items.append(C(9))\n"
     "z: list[C] = [C(1)]\nput(z)\nprint(len(z), z[1].x)\n"),
    # --- a dynamic instance OF the class into a slot declared with it
    ("dynamic_into_declared_name", "e: C = di\nprint(e.x)\n"),
    ("dynamic_into_field", "h.inner = di\nprint(h.inner.x)\n"),
    ("dynamic_into_constructor_field", "h2 = H(di, [])\nprint(h2.inner.x)\n"),
    ("dynamic_into_param",
     "def g(p: C) -> int:\n    return p.x\nprint(g(di))\n"),
    ("dynamic_into_method_param",
     "class MM:\n    z: int\n"
     "    def get(self, p: C) -> int:\n        return p.x\n"
     "m2 = MM(1)\nprint(m2.get(di))\n"),
    ("dynamic_into_return",
     "def g() -> C:\n    return di\nprint(g().x)\n"),
    ("dynamic_into_typed_function",
     "def g(p: C) -> int:\n    return p.x\nprint(g(pick(c)))\n"),
    ("loop_target_two_classed_lists",
     "class MM:\n    z: int\nml: list[MM] = [MM(4)]\n"
     "for t in xl:\n    print(t.x)\nfor t in ml:\n    print(t.z)\n"),
    ("loop_target_word_name_ints",
     "t = xl[0]\nfor t in [1, 2]:\n    pass\nprint(t + 1)\n"),
    ("dynamic_callee_appends_instance",
     "def put(o):\n    o.append(C(9))\nput(xl)\nprint(len(xl), xl[2].x)\n"),
    ("dynamic_callee_reads_only",
     "def counter(o) -> int:\n    return len(o)\nprint(counter(xl), xl[0].x)\n"),
    ("function_returns_its_list_param",
     "def g(items: list[C]) -> list[C]:\n    return items\n"
     "ys2 = g(xl)\nprint(ys2[0].x)\nys3: list[C] = g(xl)\nprint(ys3[1].x)\n"),
    ("function_returns_list_literal",
     "def g() -> list[C]:\n    return [C(4), C(5)]\nprint(g()[1].x)\n"),
    ("rebind_back_to_class_list",
     "ys2: list[C] = pick([C(7)])\nys2 = xl\nprint(ys2[0].x)\n"),
    ("pop_field_read", "print(xl.pop().x, len(xl))\n"),
    ("concat_lists", "z = xl + [C(3)]\nprint(len(z), z[2].x)\n"),
    ("len_of_list", "print(len(xl), len(yl))\n"),
    ("truthiness", "print(not xl[0])\nif xl[0]:\n    print('yes')\n"),
    ("word_indexed_by_field", "print(xs[xl[0].x])\n"),
]

# the programs of KEEP_WORKING that also run under real ASan, on the
# .ll of both planes
ASAN_NAMES = {
    "comprehension_field_read", "comprehension_of_words", "field_read",
    "method_call", "list_pass", "list_literal_pass", "class_param",
    "loop_fields", "append_instances", "store_instances",
    "aug_list_instances", "rebind_word_to_instance", "eq_elem_float",
    "eq_self", "is_elem_and_var", "alias_field_read", "alias_loop",
    "dynamic_callee_appends_instance", "dynamic_dict_key",
    "isinstance_elem", "concat_then_field",
    "function_returns_its_list_param", "param_dynamic_instances",
    "param_comprehension", "declared_from_dynamic_instances",
    "rebind_to_dynamic_instances", "function_returns_dynamic_instances",
    "function_param_callee_appends", "param_method_dynamic",
    "dynamic_into_declared_name", "dynamic_into_field",
    "dynamic_into_constructor_field", "dynamic_into_param",
    "dynamic_into_return", "loop_target_two_classed_lists",
}
ASAN_PROGRAMS = [p for p in KEEP_WORKING if p[0] in ASAN_NAMES]
assert len(ASAN_PROGRAMS) == len(ASAN_NAMES)


def _cases():
    """(key, body) of every program."""
    out = []
    for key, lst in (("op", OPERATORS), ("aug", AUGMENTED),
                     ("panic", STORE_RUNTIME), ("keep", KEEP_WORKING)):
        out += [((key, n), b) for n, b in lst]
    for key, lst in (("store", STORE_REFUSED), ("stale", STALE_RECORD),
                     ("refused", REFUSED_BUT_CPYTHON_RUNS)):
        out += [((key, n), b) for n, b, _t in lst]
    names = [k[1] for k, _b in out]
    assert len(names) == len(set(names)), "duplicate program name"
    return out


@pytest.fixture(scope="module")
def results():
    """Run every program on CPython, both compiled planes and the
    interpreter, once, in parallel."""
    sem._ensure_siluc1()
    cases = _cases()

    def run_one(item):
        (kind, name), body = item
        src = _HEAD + body
        cpy = w6._cpython_full(w6._cpython_twin(src))
        py = w6._or_hung(sem._build_and_run, src)
        s1 = w6._or_hung(sem._selfhosted_and_run, src)
        try:
            interp = w6._interp_full(src)
        except subprocess.TimeoutExpired:
            interp = w6._HUNG + ("",)
        return (kind, name), {"cpy": cpy, "python": py, "selfhosted": s1,
                              "interp": interp}

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        return dict(ex.map(run_one, cases))


def _assert_cpython_type_error(res, cid):
    c_rc, _c_out, c_err = res["cpy"]
    assert c_rc != 0 and c_err.startswith("TypeError: "), (
        f"{cid}: expected CPython TypeError, got rc={c_rc} err={c_err!r}"
    )
    return c_err[len("TypeError: "):]


def _assert_refused(res, cid):
    """Both planes refused the program before running it - never a
    signal, never a run - with one message body, returned."""
    msgs = {}
    for plane in PLANES:
        rc, out = res[plane]
        assert rc is None, (
            f"{cid} [{plane}]: expected a compile-time refusal, got "
            f"rc={rc} out={out!r}"
        )
        msgs[plane] = w6._norm_refusal(out)
    raw_s1 = (res["selfhosted"][1] or "").strip().splitlines()[-1:]
    assert raw_s1 and re.match(r"^[A-Za-z]+Error: ", raw_s1[0]), raw_s1
    assert msgs["python"] == msgs["selfhosted"], (
        f"{cid}: the two planes refuse differently:\n"
        f"  pybuild: {msgs['python']!r}\n  siluc1: {msgs['selfhosted']!r}"
    )
    return msgs["python"]


def _assert_interpreter_raises_like_cpython(res, cid, plain_op=False):
    """The reference interpreter raises where CPython raises, the same
    text modulo the record class's name (and the operator of an
    augmented one: the interpreter evaluates `x op= y` through `op`)."""
    c_rc, _c_out, c_err = res["cpy"]
    i_rc, _i_out, i_err = res["interp"]
    assert i_rc != w6._HUNG[0], f"{cid}: the interpreter did not exit"
    assert i_rc != 0, f"{cid}: the interpreter ran a program CPython refuses"
    last = (i_err.strip().splitlines() or [""])[-1]
    assert last.startswith("Runtime Error: "), last
    got = _INSTANCE_NAME.sub("<instance>", last[len("Runtime Error: "):])
    want = _INSTANCE_NAME.sub("<instance>", c_err[len("TypeError: "):])
    if plain_op:
        want = w6._AUG_OP.sub(r"for \1", want)
    assert got == want, f"{cid}: interpreter {last!r} != CPython {c_err!r}"


# --- 1. every operator, every way of reaching the element

@pytest.mark.parametrize("name,body", OPERATORS,
                         ids=[p[0] for p in OPERATORS])
def test_operator_refused_with_cpython_text(results, name, body):
    res = results[("op", name)]
    expected = _assert_cpython_type_error(res, name)
    _assert_interpreter_raises_like_cpython(res, name)
    got = _assert_refused(res, name)
    assert got == expected, f"{name}: refusal {got!r} != CPython {expected!r}"


@pytest.mark.parametrize("name,body", AUGMENTED,
                         ids=[p[0] for p in AUGMENTED])
def test_augmented_refused_naming_the_plain_operator(results, name, body):
    """CPython says `+=`; the converter's binary gate names the operator
    it is given (`+`), as wave 6 documents."""
    res = results[("aug", name)]
    expected = _assert_cpython_type_error(res, name)
    _assert_interpreter_raises_like_cpython(res, name, plain_op=True)
    got = _assert_refused(res, name)
    # CPython's `for +=:` is the converter's `for +:`
    want = re.sub(r"^unsupported operand type\(s\) for (\S+)=:",
                  r"unsupported operand type(s) for \1:", expected)
    assert got == want, f"{name}: refusal {got!r} != {want!r}"
    assert "'C'" in got, f"{name}: the refusal does not name the class: {got!r}"


# --- 3. the store

@pytest.mark.parametrize("name,body,expected", STORE_REFUSED,
                         ids=[p[0] for p in STORE_REFUSED])
def test_store_refused_at_compile_time(results, name, body, expected):
    """CPython runs the program (a `list[C]` annotation is no run-time
    check); both planes refuse it where the value enters the list, with
    one text."""
    res = results[("store", name)]
    c_rc, _c_out, c_err = res["cpy"]
    assert c_rc == 0, f"{name}: CPython did not run it: {c_err!r}"
    got = _assert_refused(res, name)
    assert got == expected, f"{name}: refusal {got!r} != {expected!r}"
    assert "C" in got, f"{name}: the refusal does not name the class: {got!r}"


@pytest.mark.parametrize("name,body", STORE_RUNTIME,
                         ids=[p[0] for p in STORE_RUNTIME])
def test_dynamic_store_fails_loudly_at_run_time(results, name, body):
    """A dynamic value is checked when it enters the list: an instance
    of the class, or `TypeError: expected an instance of <class>` - one
    text on both planes, exit 1 - never a signal, never a wrong list."""
    res = results[("panic", name)]
    c_rc, _c_out, c_err = res["cpy"]
    assert c_rc == 0, f"{name}: CPython did not run it: {c_err!r}"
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
    assert outs["python"] == outs["selfhosted"], outs
    assert outs["python"] == "TypeError: expected an instance of C", outs


# --- 4. refused although CPython runs it: by name, one text

@pytest.mark.parametrize("name,body,expected", REFUSED_BUT_CPYTHON_RUNS,
                         ids=[p[0] for p in REFUSED_BUT_CPYTHON_RUNS])
def test_refused_by_name_although_cpython_runs_it(results, name, body,
                                                  expected):
    res = results[("refused", name)]
    c_rc, _c_out, c_err = res["cpy"]
    assert c_rc == 0, f"{name}: CPython did not run it: {c_err!r}"
    got = _assert_refused(res, name)
    assert got == expected, f"{name}: refusal {got!r} != {expected!r}"


# --- 5. exact records

@pytest.mark.parametrize("name,body,expected", STALE_RECORD,
                         ids=[p[0] for p in STALE_RECORD])
def test_stale_record_is_a_loud_error(results, name, body, expected):
    """A name with a class record that is bound to something else is
    that something else afterwards: both planes refuse the field read
    at compile time, or run the program - never a stale record."""
    res = results[("stale", name)]
    c_rc, _c_out, c_err = res["cpy"]
    assert c_rc != 0 and c_err.startswith(("TypeError: ", "AttributeError: ")), (
        f"{name}: expected CPython to raise, got rc={c_rc} err={c_err!r}"
    )
    i_rc, _i_out, i_err = res["interp"]
    assert i_rc != 0, f"{name}: the interpreter ran a program CPython refuses"
    got = _assert_refused(res, name)
    assert got == expected, f"{name}: refusal {got!r} != {expected!r}"


# --- 6. what must keep working

@pytest.mark.parametrize("name,body", KEEP_WORKING,
                         ids=[p[0] for p in KEEP_WORKING])
def test_that_keeps_working(results, name, body):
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
            f"{name} [{plane}]: got ({rc}, {out!r}), expected ({i_rc}, {i_out!r})"
        )


# --- the refusal is a TypeError of the Python plane, and says what the
#     CLI said

from tests import refusal_words  # noqa: E402


@pytest.mark.parametrize("name,body,expected", STORE_REFUSED,
                         ids=[p[0] for p in STORE_REFUSED])
def test_python_plane_store_refusal_text(name, body, expected):
    """The Python plane raises the text the CLI printed (a TypeError, or
    a NotImplementedError for a method a typed list does not have)."""
    src = _HEAD + body
    ir_tree = SiluIRGenerator().visit(ast.parse(src))
    with pytest.raises((TypeError, NotImplementedError)) as excinfo:
        TypedCodegen().convert(json.dumps(ir_tree))
    assert refusal_words(str(excinfo.value)) == expected


def test_rawlist_new_is_given_an_element_size():
    """rawlist_new(elem_size) allocates elem_size * 4 bytes for a list
    that starts empty with capacity 4. A call site that passes a LENGTH
    allocates n * 4 bytes for n words - and three elements wrote past
    the block (found by ASan on the list[Class] writeback). So every
    call site names the element size: the constant 8, or the one the
    list's element kind asks for - never a run-time value."""
    with open(os.path.join(REPO, "silu", "typed_codegen.py"),
              encoding="utf-8") as h:
        source = h.read()
    args = re.findall(r"self\.rawlist_new,\s*\[([^\]]*)\]", source)
    assert len(args) >= 8, "rawlist_new call sites not found"
    for arg in args:
        assert re.fullmatch(
            r"ir\.const_\((?:ir\.IntType\(64\)|i64), "
            r"(?:8|elem_size|_rawlist_elem_size\(\w+\))\)", arg.strip()), arg


# --- real ASan on the .ll of both planes, for the shapes that keep working

def test_asan_control():
    sys.path.insert(0, os.path.join(REPO, "tools"))
    import asan_run

    assert asan_run.control() == "heap-buffer-overflow"


@pytest.mark.parametrize("name,body", ASAN_PROGRAMS,
                         ids=[p[0] for p in ASAN_PROGRAMS])
def test_asan_clean(name, body):
    sys.path.insert(0, os.path.join(REPO, "tools"))
    import asan_run

    src = _HEAD + body
    i_rc, i_out, i_err = w6._interp_full(src)
    assert i_rc == 0, f"{name}: silu interpret failed: {i_err}"
    for plane, emit in (("pyll", w6._emit_ll_py),
                        ("siluc1", w6._emit_ll_siluc1)):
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
