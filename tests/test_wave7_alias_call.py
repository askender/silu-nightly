"""Wave 7: a container that crosses between the typed and the dynamic
world at a call was a COPY nobody wrote back.

On the compiled planes a typed container (`a: list[int]`) and a dynamic
one (`ys = [1, 2]`) are different representations. At a call the
argument was converted into the callee's representation by COPYING
(`_box`: rawlist_to_pylist / rawdict_to_pydict; `_unbox`:
pylist_to_rawlist), and a change the callee made to its copy never
reached the caller's object - on the Python converter (`silu build`)
and on the self-hosted twin (`siluc1`) alike:

    def g(xs: list[int]):
        xs[0] = 7
    ys = [1, 2]
    g(ys)
    print(ys)               # printed [1, 2]; CPython: [7, 2]

The one write-back that existed (`_rawlist_writeback`) covered a typed
list handed to a dynamic parameter only: after the call it converted
the box back into a NEW raw list and, when the length had changed,
stored that into the caller's SLOT - so the callee's `append` was
visible through one name, an in-place change (`a[1] += 5`) was not, a
second name of the list never was, and nothing at all was written back
for a dynamic list handed to a typed parameter, for any dict, for a
method call or inside a function.

Now a compile-time walk classifies, per function and parameter, what
the callee does to the object (read only / changed in place / given
out of the call), through the functions it calls (a fixed point over
the call graph). At the call:

- a callee that only READS the parameter gets exactly the code it
  always had (the corpus is byte-identical);
- a callee that changes it gets its copy written back INTO the
  caller's object after the call, in place - the typed list keeps its
  `{len, cap, items}` header, the dynamic one its box, the typed dict
  its header - so every name sees the change: `pylist_replace_from_
  rawlist[_str]` (dynamic -> typed) and `rawlist_replace_from_pylist[_
  f64|_str]`, `rawdict_replace_from_pydict_int|_str` (typed ->
  dynamic), all in the runtime prefix before pyobj_pow;
- a callee that gives the copy OUT of the call (returns it, stores
  it), or that may reach the caller's object a second time (the same
  list as another argument, a module-level name, an instance field of
  the same kind, an object the walk cannot place), is refused at
  compile time, naming function, parameter and argument: its two views
  of one object could not be merged, and the copy-back would silently
  drop one of them.

A parameter that lands in a field of a freshly constructed record is
not such an escape: a typed field cannot hold a dynamic object, the
copy is the conversion every typed field makes, and the callee changed
nothing (pinned below with the `jarr(xs)` shape of the semantics
gate).

An argument that is OWN - nobody else can reach its object - is not the
object the callee reaches a second time: an expression that built it (a
literal, a comprehension, a slice, a concatenation, a builtin's new
container), or a name of the scope every assignment to which is such an
expression and that never gave its object away (it is nobody's
right-hand side, argument of a call that may keep it, element, stored
value or result). A parameter is never own. So `g(a, b)` with two lists
the module built itself compiles when the callee changes both, and so
does a callee that appends to its parameter and to a module-level typed
container of the same kind, or to an instance field; `g(a, a)`,
`g(acc)` (the callee changes `acc`), `b: list[int] = acc; g(b)` and
`def h(a: list[int]): g(a)` are refused as before.

Also refused: a callee that READS the caller's object a second time
after it changed its copy - through another parameter, a module-level
name, an instance field or an object the walk cannot place (a call's
answer, an element of a dynamic container) - because it would answer
the state from before the change. An element of a typed container is a
scalar and counts for nothing. Of several applicable refusals the first
in a fixed order is named (a parameter by position, a module-level name
by name, an instance-field kind by kind): the Python converter, its
self-hosted twin and the Rust oracle close the call graph in different
orders and still print the same message.

Still out of scope here (probes of the same family, not asserted):
a typed container assigned to an unannotated name (`b = a`, also
`b: list[int] = a`: the names do not share the object), and a dynamic
callee that rebinds `xs += [...]` (every plane, the reference
interpreter included, answers a new list where CPython extends).

Expected values come from real CPython at test time; the record-class
programs (CPython has no implicit record constructor) from the
reference interpreter.
"""

import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))

from tests import asan_programs as ap  # noqa: E402
from tests import refusal_words  # noqa: E402
from tests import test_semantics_vs_cpython as sem  # noqa: E402

asan_run = ap.asan_run

PLANES = ["python", "selfhosted"]
WORKERS = min(6, (os.cpu_count() or 2) * 2)

# the runtime functions of the copy-backs
COPY_BACKS = (
    "pylist_replace_from_rawlist", "pylist_replace_from_rawlist_str",
    "rawlist_replace_from_pylist", "rawlist_replace_from_pylist_f64",
    "rawlist_replace_from_pylist_str",
    "rawdict_replace_from_pydict_int", "rawdict_replace_from_pydict_str",
)

# ---------------------------------------------------------------------------
# 1. Values: byte for byte CPython's
# ---------------------------------------------------------------------------
# dynamic -> typed (the callee's typed copy goes back into the box)
MATCH_CPYTHON = [
    ("dt_set", "def g(xs: list[int]):\n    xs[0] = 7\nys = [1, 2]\ng(ys)\nprint(ys)\n"),
    ("dt_set_then_append", "def g(xs: list[int]):\n    xs[0] = 7\n    xs.append(9)\nys = [1, 2]\ng(ys)\nprint(ys)\n"),
    ("dt_append_then_set", "def g(xs: list[int]):\n    xs.append(9)\n    xs[0] = 7\nys = [1, 2]\ng(ys)\nprint(ys)\n"),
    ("dt_through_a_call", "def g(n):\n    return n + 1\ndef h(xs: list[int]):\n    xs[0] = g(xs[0])\nys = [1, 2]\nh(ys)\nprint(ys)\n"),
    ("dt_alias_sees_it", "def g(xs: list[int]):\n    xs[0] = 7\n    xs.append(9)\nys = [1, 2]\nalias = ys\ng(ys)\nprint(ys, alias)\n"),
    ("dt_str", 'def g(xs: list[str]):\n    xs[0] = "z"\n    xs.append("c")\nws = []\nws.append("a")\nws.append("b")\ng(ws)\nprint(ws)\n'),
    ("dt_bool_element", "def g(xs: list[int]):\n    xs[0] = 7\nys = [True, 2]\ng(ys)\nprint(ys)\n"),
    ("dt_clear", "def g(xs: list[int]):\n    xs.clear()\nys = [1, 2]\ng(ys)\nprint(ys)\n"),
    ("dt_in_a_function", "def g(xs: list[int]):\n    xs[0] = 7\ndef f():\n    ys = [1, 2]\n    g(ys)\n    return ys[0]\nprint(f())\n"),
    ("dt_in_a_loop", "def g(xs: list[int], v):\n    xs.append(v)\nys = []\ni = 0\nwhile i < 4:\n    g(ys, i * i)\n    i = i + 1\nprint(ys, len(ys))\n"),
    ("dt_two_branches", "def g(xs: list[int], n):\n    if n > 1:\n        xs[0] = 7\n    else:\n        xs[1] = 4\nys = [1, 2]\ng(ys, 3)\nprint(ys)\nzs = [1, 2]\ng(zs, 0)\nprint(zs)\n"),
    ("dt_two_callees", "def g(xs: list[int]):\n    xs[0] = 7\ndef h(xs: list[int]):\n    xs.append(9)\ndef k(xs: list[int]):\n    return xs[0]\nys = [1, 2]\ng(ys)\nh(ys)\nprint(k(ys), ys)\n"),
    ("dt_same_list_read_in_the_other_parameter", "def g(a: list[int], b: list[int]):\n    a[0] = b[0] + b[1]\nys = [1, 2]\ng(ys, ys)\nprint(ys)\n"),
    ("dt_str_method_result_changed", 'def g(xs: list[int], line: str):\n    parts = line.split(",")\n    xs.append(len(parts))\nys = [1, 2]\ng(ys, "x,y,z")\nprint(ys)\n'),
    ("dt_rebound_inside", "def g(xs: list[int]):\n    xs[0] = 7\n    xs = xs + [9]\n    xs[0] = 100\nys = [1, 2]\ng(ys)\nprint(ys)\n"),
    ("dt_fresh_slice_and_concat", "def g(xs: list[int]):\n    xs[0] = 7\nys = [1, 2]\ng(ys[:])\ng(ys + [5])\nprint(ys)\n"),
    ("dt_module_list_of_str_changed_too", 'log: list[str] = []\ndef g(xs: list[int]):\n    xs.append(1)\n    log.append("x")\nys = [1, 2]\ng(ys)\nprint(ys, log)\n'),
    # typed -> dynamic (the callee's box goes back into the typed list)
    ("td_set", "def g(xs):\n    xs[0] = 7\nys: list[int] = [1, 2]\ng(ys)\nprint(ys)\n"),
    ("td_float", "def g(xs):\n    xs[0] = 7.5\na: list[float] = [1.5, 2.5]\ng(a)\nprint(a)\n"),
    ("td_str", 'def g(xs):\n    xs[0] = "z"\n    xs.append("c")\na: list[str] = ["a", "b"]\ng(a)\nprint(a)\n'),
    ("td_augmented_subscript", "def g(xs):\n    xs[1] += 5\na: list[int] = [1, 2]\ng(a)\nprint(a)\n"),
    ("td_through_a_call", "def h(xs):\n    xs[0] = 7\ndef g(xs):\n    h(xs)\na: list[int] = [1, 2]\ng(a)\nprint(a)\n"),
    ("td_chain_typed_dynamic_typed", "def inner(xs: list[int]):\n    xs[0] = 7\ndef mid(xs):\n    inner(xs)\na: list[int] = [1, 2]\nmid(a)\nprint(a)\n"),
    ("td_chain_with_a_value", "def inner(xs: list[int]):\n    xs.append(9)\n    xs[0] = 7\ndef mid(xs, n):\n    inner(xs)\n    return n + len(xs)\na: list[int] = [1, 2]\nr = mid(a, 1)\nprint(a, r)\n"),
    ("td_second_typed_name", "def g(xs):\n    xs[0] = 7\na: list[int] = [1, 2]\nb: list[int] = a\ng(b)\nprint(a, b)\n"),
    ("td_two_callees", "def g(xs):\n    xs[0] = 7\ndef h(xs):\n    xs.append(9)\na: list[int] = [1, 2]\ng(a)\nh(a)\nprint(a)\n"),
    ("td_in_a_function", "def g(xs):\n    xs[0] = 7\ndef f():\n    a: list[int] = [1, 2]\n    g(a)\n    return a[0]\nprint(f())\n"),
    ("td_in_a_loop", "def g(xs, v):\n    xs.append(v)\na: list[int] = []\ni = 0\nwhile i < 4:\n    g(a, i * i)\n    i = i + 1\nprint(a, len(a))\n"),
    ("td_pop_then_set", "def g(xs):\n    xs.pop()\n    xs[0] = 7\na: list[int] = [1, 2, 3]\ng(a)\nprint(a)\n"),
    ("td_keyword_arguments", "def g(n, xs):\n    xs[0] = n\na: list[int] = [1, 2]\ng(xs=a, n=7)\nprint(a)\n"),
    ("td_returns_something_else", "def g(xs):\n    xs[0] = 7\n    return [len(xs)]\na: list[int] = [1, 2]\nr = g(a)\nprint(a, r)\n"),
    ("td_read_only_callee", "def total(xs):\n    s = 0\n    for x in xs:\n        s = s + x\n    return s\na: list[int] = [1, 2]\nprint(total(a), a)\n"),
    # typed dict -> dynamic (every family the boundary converters know)
    ("dd_str_int", 'def g(d):\n    d["a"] = 7\n    d["c"] = 9\n    del d["b"]\nd: dict[str, int] = {"a": 1, "b": 2}\ng(d)\nprint(d["a"], d.get("c"), len(d), "b" in d)\n'),
    ("dd_int_int", "def g(d):\n    d[1] = 7\n    d[3] = 9\nd: dict[int, int] = {1: 1, 2: 2}\ng(d)\nprint(d[1], d[2], d[3], len(d))\n"),
    ("dd_str_float", 'def g(d):\n    d["a"] = 7.5\n    d["b"] = d["b"] + 1\nd: dict[str, float] = {"a": 1.5, "b": 2.5}\ng(d)\nprint(d["a"], d["b"])\n'),
    ("dd_int_float", "def g(d):\n    d[1] = 7.5\nd: dict[int, float] = {1: 1.5, 2: 2.5}\ng(d)\nprint(d[1], d[2])\n"),
    ("dd_str_str", 'def g(d):\n    d["a"] = "zed"\n    d["c"] = "see"\nd: dict[str, str] = {"a": "ay", "b": "bee"}\ng(d)\nprint(d["a"], d["b"], d["c"], len(d))\n'),
    ("dd_read_only_callee", "def total(d):\n    s = 0\n    for k in d:\n        s = s + d[k]\n    return s\nd: dict[str, int] = {\"a\": 1, \"b\": 2}\nprint(total(d), len(d), d[\"a\"])\n"),
    ("dd_in_a_function", 'def g(d):\n    d["a"] = 7\ndef f():\n    d: dict[str, int] = {"a": 1, "b": 2}\n    g(d)\n    return d["a"] + 10 * len(d)\nprint(f())\n'),
    ("dd_clear_then_set", "def g(d):\n    d.clear()\n    d[\"x\"] = 1\nd: dict[str, int] = {\"a\": 1, \"b\": 2}\ng(d)\nprint(len(d), d[\"x\"])\n"),
    ("dd_pop_then_set", 'def g(d):\n    v = d.pop("a")\n    d["b"] = v + 6\nd: dict[str, int] = {"a": 1, "b": 2}\ng(d)\nprint(len(d), d["b"])\n'),
    # the callee's parameter has the name of a module-level container.
    # Another one than the argument: the copy-back follows the argument,
    # whatever the parameter is called. The very name of the argument:
    # the callee changes its own copy of it, which goes back into it
    ("td_parameter_named_like_another_list",
     "def g(xs):\n    xs[0] = 7\n"
     "xs: list[int] = [1, 2]\ne: list[int] = [1, 2]\ng(e)\nprint(xs[0], e[0])\n"),
    ("td_parameter_named_like_another_dict",
     "def g(d):\n    d[\"a\"] = 7\n"
     "d: dict[str, int] = {\"a\": 1}\ne: dict[str, int] = {\"a\": 1}\ng(e)\n"
     "print(d[\"a\"], e[\"a\"])\n"),
    ("td_parameter_named_like_the_argument_list",
     "def g(xs):\n    xs[0] = 7\nxs: list[int] = [1, 2]\ng(xs)\nprint(xs[0])\n"),
    ("td_parameter_named_like_the_argument_dict",
     "def g(d):\n    d[\"a\"] = 7\n"
     "d: dict[str, int] = {\"a\": 1, \"b\": 2}\ng(d)\nprint(d[\"a\"], d[\"b\"])\n"),
    # an OWN argument - an object nobody else can reach - is not the
    # object of another parameter, of a module-level name or of an
    # instance field the callee changes or reads as well
    ("td_two_own_lists_changed",
     "def g(xs, ys):\n    xs.append(1)\n    ys.append(2)\n"
     "a: list[int] = [0]\nb: list[int] = [9]\ng(a, b)\nprint(a, b)\n"),
    ("td_own_list_beside_a_module_level_list_changed_in_place",
     "total: list[int] = [0]\ndef g(xs):\n    xs.append(5)\n"
     "    total[0] = total[0] + 1\na: list[int] = [1]\ng(a)\nprint(a, total)\n"),
    ("td_own_list_beside_a_module_level_list_read_after_the_change",
     "acc: list[int] = []\ndef g(xs):\n    acc.append(xs[0])\n    xs.append(5)\n"
     "a: list[int] = [1]\ng(a)\nprint(a, acc)\n"),
    ("td_own_list_changed_by_two_calls",
     "counter: list[int] = [0]\ndef bump(xs):\n"
     "    counter[0] = counter[0] + 1\n    xs.append(counter[0])\n"
     "a: list[int] = []\nbump(a)\nbump(a)\nprint(a, counter)\n"),
    ("td_own_names_of_a_function",
     "def g(xs, ys):\n    xs.append(1)\n    ys.append(2)\n"
     "def h():\n    a: list[int] = [0]\n    b: list[int] = [9]\n    g(a, b)\n"
     "    return a[0] * 10 + b[0]\nprint(h())\n"),
    ("dt_two_own_lists",
     "def g(xs: list[int], ys: list[int]):\n    xs[0] = 7\n    ys[1] = 9\n"
     "ys = [1, 2]\nzs = [3, 4]\ng(ys, zs)\nprint(ys, zs)\n"),
    # a slice builds its own list: the name stays own whatever it held
    ("td_own_name_rebound_to_a_slice",
     "acc: list[int] = [0]\ndef g(xs):\n    acc.append(1)\n    xs.append(5)\n"
     "a: list[int] = [1]\na = acc[0:]\ng(a)\nprint(a, acc)\n"),
    ("td_fresh_expressions_beside_a_module_level_list",
     "acc: list[int] = [0]\ndef g(xs):\n    acc.append(1)\n    xs.append(2)\n"
     "g([5])\ng([6] + [7])\nprint(acc)\n"),
    ("td_own_list_beside_another_module_level_list_read",
     "stock: list[int] = [3, 4]\ndef g(xs):\n    xs.append(len(stock))\n"
     "a: list[int] = [1]\ng(a)\nprint(a, stock)\n"),
    ("td_own_list_read_after_another_one_changed",
     "def g(xs, ys):\n    xs[0] = 5\n    return ys[0]\n"
     "a: list[int] = [1, 2]\nb: list[int] = [7, 8]\nprint(g(a, b), a, b)\n"),
    ("td_own_list_and_a_module_level_list_read_after_the_change",
     "a: list[int] = [1]\nstock: list[int] = [3]\n"
     "def g(xs):\n    xs.append(len(a))\n    return len(a)\n"
     "print(g(stock), a, stock)\n"),
    ("td_module_level_list_read_in_a_loop_after_the_change",
     "acc: list[int] = [1]\ndef g(xs):\n    i = 0\n    while i < 2:\n"
     "        n = len(acc)\n        xs.append(n)\n        i = i + 1\n"
     "a: list[int] = [5]\ng(a)\nprint(a, acc)\n"),
    ("td_object_the_walk_cannot_place_read_after_the_change",
     "def mk():\n    return [9, 9]\ndef g(xs):\n    t = mk()\n"
     "    xs.append(1)\n    return t[0]\na: list[int] = [1]\n"
     "print(g(a), a)\n"),
    ("td_object_the_walk_cannot_place_changed_beside_the_copy",
     "def mk():\n    return [9, 9]\ndef g(xs):\n    t = mk()\n"
     "    t.append(1)\n    xs.append(2)\na: list[int] = [1]\ng(a)\nprint(a)\n"),
    ("td_fresh_lists_through_a_wrapper_read_before_the_change",
     "def g(xs, ys):\n    n = ys[0]\n    xs[0] = 5\n    return n\n"
     "def h(a: list[int], b: list[int]):\n    return g(a, b)\n"
     "print(h([1, 2], [7, 8]))\n"),
    # an element of a typed container is a scalar: nobody's object
    ("td_element_of_a_typed_list_of_another_family_read_after_the_change",
     "words: list[str] = [\"a\", \"b\"]\nbase: list[int] = [9]\n"
     "a: list[int] = base\n"
     "def g(xs):\n    xs.append(5)\n    print(words[0])\n"
     "g(a)\nprint(a, words)\n"),
    ("td_typed_list_iterated_after_the_change",
     "words: list[str] = [\"a\", \"b\"]\nbase: list[int] = [9]\n"
     "a: list[int] = base\n"
     "def g(xs):\n    xs.append(5)\n    for w in words:\n        print(w)\n"
     "g(a)\nprint(a, words)\n"),
]

# one module with a call of every direction and family: the decisions
# are per call site, not per function
ALL_SHAPES_SRC = (
    "def set0(xs: list[int]):\n    xs[0] = 7\n\n"
    "def upstr(xs: list[str]):\n    xs[0] = 'zed'\n\n"
    "def chg(xs):\n    xs[0] = 7\n    xs.append(9)\n\n"
    "def chf(xs):\n    xs[0] = 7.5\n\n"
    "def chs(xs):\n    xs[0] = 'zed'\n\n"
    "def chdi(d):\n    d[1] = 7\n\n"
    "def chds(d):\n    d['a'] = 7\n\n"
    "def ro(xs):\n    return xs[0] + xs[1]\n\n"
    "ys = [1, 2]\nset0(ys)\nws = []\nws.append('ay')\nws.append('bee')\n"
    "upstr(ws)\n"
    "a: list[int] = [1, 2]\nchg(a)\nb: list[float] = [1.5, 2.5]\nchf(b)\n"
    "c: list[str] = ['ay', 'bee']\nchs(c)\n"
    "di: dict[int, int] = {1: 1, 2: 2}\nchdi(di)\n"
    "ds: dict[str, int] = {'a': 1, 'b': 2}\nchds(ds)\n"
    "print(ys, ws, a, b, c)\nprint(di[1], di[2], ds['a'], ds['b'])\n"
    "print(ro([3, 4]), ro(a))\n"
)

# ---------------------------------------------------------------------------
# 2. Loud at compile time: the copy would detach, or two views of one
#    object could not be merged
# ---------------------------------------------------------------------------
# (id, source, a fragment of the converter's message)
REFUSED = [
    ("escape_return_dynamic_to_typed",
     "def g(xs: list[int]):\n    xs[0] = 7\n    return xs\n"
     "ys = [1, 2]\nr = g(ys)\nr[1] = 5\nprint(ys, r)\n",
     "the function gives that copy out of the call"),
    ("escape_stored_typed_to_dynamic",
     "out = []\ndef g(xs):\n    out.append(xs)\n"
     "a: list[int] = [1, 2]\ng(a)\nprint(len(out), a)\n",
     "the function gives that copy out of the call"),
    ("escape_stored_dynamic_to_typed",
     "out = []\ndef g(xs: list[int]):\n    out.append(xs)\n"
     "ys = [1, 2]\ng(ys)\nprint(len(out), ys)\n",
     "the function gives that copy out of the call"),
    ("escape_through_a_callee",
     "def keep(xs):\n    return xs\ndef g(xs: list[int]):\n    return keep(xs)\n"
     "ys = [1, 2]\nr = g(ys)\nr[1] = 5\nprint(ys, r)\n",
     "the function gives that copy out of the call"),
    ("escape_dict",
     'out = []\ndef g(d):\n    out.append(d)\nd: dict[str, int] = {"a": 1}\n'
     "g(d)\nprint(len(out), d)\n",
     "a dict of another representation"),
    ("same_dynamic_list_twice",
     "def g(a: list[int], b: list[int]):\n    a[0] = 7\n    b[1] = 9\n"
     "ys = [1, 2]\ng(ys, ys)\nprint(ys)\n",
     "changes its parameter 'b' in place as well"),
    ("same_typed_list_twice",
     "def g(a, b):\n    a[0] = 7\n    b[1] = 9\n"
     "x: list[int] = [1, 2]\ny: list[int] = x\ng(x, y)\nprint(x)\n",
     "changes its parameter 'b' in place as well"),
    ("same_typed_dict_twice",
     'def g(a, b):\n    a["x"] = 1\n    b["y"] = 2\n'
     'd: dict[str, int] = {}\ne: dict[str, int] = d\ng(d, e)\nprint(d)\n',
     "changes its parameter 'b' in place as well"),
    # the same callee, an argument that is NOT own: somebody else can
    # reach its object (it is the module-level name the callee changes,
    # another name of it, a parameter, or it gave its object away)
    ("own_the_module_level_name_itself",
     "acc: list[int] = [0]\ndef g(xs):\n    acc.append(1)\n    xs.append(5)\n"
     "g(acc)\nprint(acc)\n",
     "changes the module-level name 'acc' in place"),
    ("own_another_name_of_the_module_level_list",
     "acc: list[int] = [0]\ndef g(xs):\n    acc.append(1)\n    xs.append(5)\n"
     "b: list[int] = acc\ng(b)\nprint(acc, b)\n",
     "changes the module-level name 'acc' in place"),
    ("own_a_parameter",
     "acc: list[int] = [0]\ndef g(xs):\n    acc.append(1)\n    xs.append(5)\n"
     "def h(a: list[int]):\n    g(a)\nh([1])\nprint(acc)\n",
     "changes the module-level name 'acc' in place"),
    ("own_a_name_that_has_an_alias",
     "acc: list[int] = [0]\ndef g(xs):\n    acc.append(1)\n    xs.append(5)\n"
     "a: list[int] = [1]\nalias = a\ng(a)\nprint(a, alias)\n",
     "changes the module-level name 'acc' in place"),
    ("own_a_name_stored_in_a_container",
     "out = []\nacc: list[int] = [0]\n"
     "def g(xs):\n    acc.append(1)\n    xs.append(5)\n"
     "a: list[int] = [1]\nout.append(a)\ng(a)\nprint(len(out))\n",
     "changes the module-level name 'acc' in place"),
    ("own_a_name_a_function_of_the_module_returns",
     "acc: list[int] = []\ndef g(xs):\n    acc.append(1)\n    xs.append(2)\n"
     "def f():\n    return a\na: list[int] = [1]\ng(a)\nprint(a, acc)\n",
     "changes the module-level name 'acc' in place"),
    ("own_a_name_a_function_returns_after_the_call",
     "acc: list[int] = [0]\ndef g(xs):\n    acc.append(1)\n    xs.append(5)\n"
     "def h():\n    a: list[int] = [1]\n    g(a)\n    return a\nprint(h())\n",
     "changes the module-level name 'acc' in place"),
    ("own_a_name_rebound_to_another_objects_slice",
     "acc: list[int] = [0]\ndef g(xs):\n    acc.append(1)\n    xs.append(5)\n"
     "b: list[int] = [1]\nb = acc\ng(b)\nprint(b, acc)\n",
     "changes the module-level name 'acc' in place"),
    ("own_a_name_given_to_a_constructor",
     "class K:\n    items: list[int]\nacc: list[int] = []\n"
     "def g(xs):\n    acc.append(1)\n    xs.append(2)\n"
     "a: list[int] = [1]\nk = K(a)\ng(a)\nprint(a, acc)\n",
     "changes the module-level name 'acc' in place"),
    # reading the caller's object a second time, after the change: the
    # callee would answer the state from before it
    ("read_the_other_parameter_after_the_change",
     "def g(xs, ys):\n    xs[0] = 5\n    return ys[0]\n"
     "a: list[int] = [1, 2]\nprint(g(a, a), a)\n",
     "reads its parameter 'ys' after changing its copy"),
    ("read_a_module_level_name_after_the_change",
     "a: list[int] = [1]\ndef g(xs):\n    xs.append(len(a))\n    return len(a)\n"
     "r = g(a)\nprint(a, r)\n",
     "reads the module-level name 'a' after changing its copy"),
    ("read_the_other_parameter_through_a_callee_after_the_change",
     "def h(ys):\n    return ys[0]\ndef g(xs, ys):\n    xs[0] = 5\n"
     "    return h(ys)\na: list[int] = [1, 2]\nprint(g(a, a), a)\n",
     "reads its parameter 'ys' after changing its copy"),
    ("read_the_module_level_name_through_a_callee_after_the_change",
     "def g(xs):\n    xs[0] = 5\n    return helper()\n"
     "def helper():\n    return xs[0]\n"
     "xs: list[int] = [1, 2]\nprint(g(xs), xs)\n",
     "reads the module-level name 'xs' after changing its copy"),
    ("read_a_module_level_name_in_a_loop_after_the_change",
     "acc: list[int] = [1]\ndef g(xs):\n    i = 0\n    while i < 2:\n"
     "        n = len(acc)\n        xs.append(n)\n        i = i + 1\n"
     "g(acc)\nprint(acc)\n",
     "reads the module-level name 'acc' after changing its copy"),
    ("read_the_other_typed_parameter_after_the_change",
     "def g(xs: list[int], ys: list[int]):\n    xs[0] = 5\n    return ys[0]\n"
     "ys = [1, 2]\nprint(g(ys, ys), ys)\n",
     "reads its parameter 'ys' after changing its copy"),
    ("read_through_a_wrapper_after_the_change",
     "def g(xs, ys):\n    xs[0] = 5\n    return ys[0]\n"
     "def h(a: list[int], b: list[int]):\n    return g(a, b)\n"
     "print(h([1, 2], [7, 8]))\n",
     "reads its parameter 'ys' after changing its copy"),
    ("read_an_element_of_a_typed_list_of_the_same_family_after_the_change",
     "acc: list[int] = [7]\nbase: list[int] = [9]\na: list[int] = base\n"
     "def g(xs):\n    xs.append(5)\n    print(acc[0])\n"
     "g(a)\nprint(a, acc)\n",
     "reads the module-level name 'acc' after changing its copy"),
    ("read_an_element_of_a_call_result_after_the_change",
     "def make():\n    return [1]\nbase: list[int] = [9]\na: list[int] = base\n"
     "def g(xs):\n    xs.append(5)\n    print(make()[0])\n"
     "g(a)\nprint(a)\n",
     "reads a container this analysis cannot place"),
    ("read_an_element_of_an_element_after_the_change",
     "base: list[int] = [9]\na: list[int] = base\n"
     "def g(xs, grid):\n    xs.append(5)\n    print(grid[0][0])\n"
     "g(a, [[1]])\nprint(a)\n",
     "reads a container this analysis cannot place"),
    # the caller's list inside a dynamic container the callee gets too
    ("reach_the_list_through_an_element_of_a_dynamic_parameter",
     "a = [1]\ndef g(xs: list[int], d):\n    xs.append(5)\n"
     "    d[0].append(7)\ng(a, [a])\nprint(a)\n",
     "changes its parameter 'd' in place as well"),
    ("reach_the_list_through_a_module_level_dynamic_list",
     "a = [1]\nbox = [a]\ndef g(xs: list[int]):\n    xs.append(5)\n"
     "    box[0].append(7)\ng(a)\nprint(a, box[0] is a)\n",
     "changes the module-level name 'box' in place"),
    ("read_the_list_through_an_element_of_a_dynamic_parameter",
     "a = [1]\ndef g(xs: list[int], d):\n    xs.append(5)\n    print(d[0])\n"
     "g(a, [a])\nprint(a)\n",
     "reads its parameter 'd' after changing its copy"),
    ("reach_the_list_through_a_value_of_a_dynamic_dict",
     "a = [1]\ndef g(xs: list[int], d):\n    xs.append(5)\n"
     "    d[\"k\"].append(7)\ng(a, {\"k\": a})\nprint(a)\n",
     "changes its parameter 'd' in place as well"),
    # of several applicable refusals the first in a fixed order is named
    ("refusal_order_another_parameter_by_position",
     "src: list[int] = [0]\nb: list[int] = src\nc: list[int] = src\n"
     "def g(xs, ys, zs):\n    xs.append(1)\n    zs.append(2)\n    ys.append(3)\n"
     "base: list[int] = [9]\na: list[int] = base\ng(a, b, c)\nprint(a, b, c)\n",
     "changes its parameter 'ys' in place as well"),
    ("refusal_order_a_module_level_name_by_name",
     "zz: list[int] = []\naa: list[int] = []\n"
     "def g(xs):\n    zz.append(1)\n    xs.append(2)\n    aa.append(3)\n"
     "base: list[int] = [9]\na: list[int] = base\ng(a)\nprint(a, aa, zz)\n",
     "changes the module-level name 'aa' in place"),
    ("refusal_order_a_module_level_name_read_by_name",
     "zz: list[int] = [5]\naa: list[int] = [6]\n"
     "def g(xs):\n    xs.append(2)\n    print(zz[0])\n    print(aa[0])\n"
     "base: list[int] = [9]\na: list[int] = base\ng(a)\nprint(a, aa, zz)\n",
     "reads the module-level name 'aa' after changing its copy"),
    ("refusal_order_a_parameter_by_position_read",
     "src: list[int] = [0]\nb: list[int] = src\nc: list[int] = src\n"
     "def g(xs, ys, zs):\n    xs.append(1)\n    print(zs[0])\n    print(ys[0])\n"
     "base: list[int] = [9]\na: list[int] = base\ng(a, b, c)\nprint(a)\n",
     "reads its parameter 'ys' after changing its copy"),
    ("refusal_order_the_change_before_the_read",
     "src: list[int] = [0]\nb: list[int] = src\nc: list[int] = src\n"
     "def g(xs, ys, zs):\n    xs.append(1)\n    print(zs[0])\n    ys.append(2)\n"
     "base: list[int] = [9]\na: list[int] = base\ng(a, b, c)\nprint(a)\n",
     "changes its parameter 'ys' in place as well"),
    ("refusal_order_through_a_chain_of_callees",
     "zz: list[int] = [5]\naa: list[int] = [6]\n"
     "def k3(p):\n    print(zz[0])\ndef k2(p):\n    k3(p)\n"
     "def k1(p):\n    k2(p)\n"
     "def far(xs):\n    xs.append(1)\n    k1(xs)\n"
     "def near(xs):\n    xs.append(1)\n    print(aa[0])\n"
     "def g(xs):\n    far(xs)\n    near(xs)\n"
     "base: list[int] = [9]\na: list[int] = base\ng(a)\nprint(a, aa, zz)\n",
     "reads the module-level name 'aa' after changing its copy"),
    ("instance_field_changed_beside_a_module_level_list",
     "class Bag:\n    items: list[int]\nmm: list[int] = []\n"
     "def g(xs, k):\n    k.items.append(1)\n    mm.append(2)\n    xs.append(3)\n"
     "base: list[int] = [9]\na: list[int] = base\ng(a, Bag([]))\nprint(a, mm)\n",
     "changes the module-level name 'mm' in place"),
    ("read_an_instance_field_after_the_change_of_the_field_itself",
     "class Bag:\n    items: list[int]\n"
     "def g(xs, k: Bag):\n    xs.append(5)\n    print(k.items[0])\n"
     "k = Bag([7])\ng(k.items, k)\nprint(k.items)\n",
     "reads an instance field of kind 'rawlist_i64' after changing its copy"),
    ("read_an_instance_field_after_the_change_through_a_method",
     "class K:\n    items: list[int]\n"
     "    def m(self, xs):\n        xs[0] = 5\n        return self.items[0]\n"
     "def h(b, a: list[int]):\n    return b.m(a)\n"
     "b = K([1, 2])\nprint(h(b, [3, 4]))\n",
     "reads an instance field of kind 'rawlist_i64' after changing its copy"),
]

# A callee that gives its parameter's copy out in its ANSWER only is not
# refused at the call any more (wave 11: the detached-alias check follows
# the copy the call answered). The program that then sees the two apart
# is still refused, by that check - in its own words.
REFUSED_ANSWER = [
    ("escape_return_typed_to_dynamic",
     "def g(xs):\n    xs[0] = 7\n    return xs\n"
     "a: list[int] = [1, 2]\nr = g(a)\nr[1] = 5\nprint(a, r)\n",
     ["cannot compile the call of 'g'", "its answer is a detached COPY of 'a'",
      "the program changes that copy in place and then reads 'a'"]),
]

# min, max and any only read their argument (they are in the read table
# for the day the planes compile them). None of the planes compiles them
# yet: the builtin's own refusal has to be the one printed - an alias
# refusal in front of it would blame the wrong thing.
NOT_COMPILED_BUILTINS = [
    ("min",
     "def g(xs):\n    print(min(xs), max(xs), sum(xs))\n    xs.append(len(xs))\n\n"
     "a: list[int] = [3, 1, 2]\ng(a)\nprint(a)\n"),
    ("any",
     "def g(xs):\n    print(any(xs), min(xs), max(xs), all(xs))\n\n"
     "a: list[int] = [3, 1, 2]\ng(a)\nprint(a)\n"),
]

# ---------------------------------------------------------------------------
# 3. Record classes: the reference interpreter is the oracle
# ---------------------------------------------------------------------------
# a list[Class] crossing either way: the copy holds the class's
# instances, and only those go back into the typed list (the elements'
# class id rides with the copy-back)
INSTANCE_LIST_CASES = [
    ("instance_list_typed_to_dynamic_append",
     "class C:\n    x: int\n\ndef g(xs):\n    xs.append(C(9))\n\n"
     "q: list[C] = [C(1), C(2)]\ng(q)\nprint(len(q), q[2].x)\n"),
    ("instance_list_typed_to_dynamic_set_and_pop",
     "class C:\n    x: int\n\ndef g(xs):\n    xs[0] = C(7)\n    xs.pop()\n\n"
     "q: list[C] = [C(1), C(2)]\ng(q)\nprint(len(q), q[0].x)\n"),
    ("instance_list_dynamic_to_typed_append",
     "class C:\n    x: int\n\ndef g(ys: list[C]):\n    ys.append(C(9))\n\n"
     "q = [C(1), C(2)]\ng(q)\nprint(len(q), q[2].x)\n"),
]

# a dynamic parameter of a method gets the copy-back like any other
RECORD_CASES = INSTANCE_LIST_CASES + [
    ("method_typed_to_dynamic",
     "class Box:\n    v: int\n\n    def run(self, xs):\n        xs[0] = self.v\n\n"
     "b = Box(7)\na: list[int] = [1, 2]\nb.run(a)\nprint(a)\n"),
    ("method_dynamic_to_typed",
     "class Box:\n    v: int\n\n    def put(self, xs: list[int]) -> int:\n"
     "        xs[0] = self.v\n        return len(xs)\n\n"
     "def mk(v):\n    b = Box(v)\n    ys = [1, 2]\n    n = b.put(ys)\n"
     "    return n + ys[0]\n\nprint(mk(7))\n"),
    ("method_dict_typed_to_dynamic",
     'class Box:\n    v: int\n\n    def put(self, d):\n        d["a"] = self.v\n\n'
     'b = Box(7)\nd: dict[str, int] = {"a": 1, "b": 2}\nb.put(d)\n'
     'print(d["a"], d["b"])\n'),
    # a parameter stored into a field of a fresh record is the typed
    # field's own conversion, not an escape (the `jarr(xs)` shape of the
    # semantics gate): the call compiles and answers what it always did
    ("parameter_into_a_record_field",
     "class JValue:\n    s: str\n    arr: list[JValue]\n\n"
     "def jstr(v: str) -> JValue:\n    return JValue(v, None)\n\n"
     "def jarr(items: list[JValue]) -> JValue:\n    return JValue('', items)\n\n"
     "def tag(node: JValue) -> str:\n    head: JValue = node.arr[0]\n"
     "    return head.s\n\n"
     "xs = [jstr('u'), jstr('v')]\nprint(tag(jarr(xs)))\n"),
    # an own argument beside an instance field of the same kind the
    # callee changes or reads: no field holds an own object
    ("own_argument_beside_an_instance_field_changed",
     "class Box:\n    xs: list[int]\n\n"
     "def g(b: Box, xs):\n    b.xs.append(2)\n    xs[0] = 7\n\n"
     "x = Box([1])\na: list[int] = [1, 2]\ng(x, a)\nprint(x.xs, a)\n"),
    ("own_argument_beside_the_methods_own_field_changed",
     "class Bag:\n    items: list[int]\n"
     "    def m(self, xs):\n        self.items.append(1)\n        xs.append(2)\n"
     "b = Bag([0])\na: list[int] = [9]\nb.m(a)\nprint(a, b.items)\n"),
    ("own_argument_beside_an_instance_field_read_after_the_change",
     "class Bag:\n    items: list[int]\n"
     "def g(xs, k: Bag):\n    xs.append(5)\n    print(k.items[0])\n"
     "a: list[int] = []\ng(a, Bag([7]))\nprint(a)\n"),
]

# ---------------------------------------------------------------------------
# 4. Real ASan on the new runtime paths (both planes)
# ---------------------------------------------------------------------------
# (id, source): every copy-back function, growth and shrinkage of the
# typed list, the int box widened into a float list, every dict family
ASAN_CASES = [
    ("dt_int_grows",
     "def g(xs: list[int]) -> int:\n    i = 0\n    while i < 12:\n"
     "        xs.append(i * i)\n        i = i + 1\n    xs[0] = 7\n    return 0\n\n"
     "ys = [1, 2]\ng(ys)\nprint(len(ys), ys[0], ys[11], ys)\n"),
    ("dt_str",
     'def g(xs: list[str]) -> int:\n    xs[0] = "zed"\n    xs.append("see")\n'
     "    return 0\n\nws = []\nws.append(\"ay\")\nws.append(\"bee\")\n"
     "g(ws)\nprint(ws)\n"),
    ("td_int_grows_and_shrinks",
     "def g(xs) -> int:\n    xs[0] = 7\n    i = 0\n    while i < 10:\n"
     "        xs.append(i)\n        i = i + 1\n    xs.pop()\n    return 0\n\n"
     "a: list[int] = [1, 2]\ng(a)\nprint(a, len(a))\n"),
    ("td_float",
     "def g(xs) -> int:\n    xs[0] = 7.5\n    return 0\n\n"
     "b: list[float] = [1.5, 2.5]\ng(b)\nprint(b)\n"),
    ("td_str_grows",
     "def g(xs) -> int:\n    xs[0] = 'zed'\n    xs.append('see')\n    return 0\n\n"
     "c: list[str] = ['ay', 'bee']\ng(c)\nprint(c)\n"),
    ("dd_int_int",
     "def g(d) -> int:\n    d[1] = 7\n    d[3] = 9\n    return 0\n\n"
     "di: dict[int, int] = {1: 1, 2: 2}\ng(di)\nprint(di[1], di[2], di[3], len(di))\n"),
    ("dd_int_float",
     "def g(d) -> int:\n    d[1] = 7.5\n    return 0\n\n"
     "dif: dict[int, float] = {1: 1.5, 2: 2.5}\ng(dif)\nprint(dif[1], dif[2])\n"),
    ("dd_str_three_families",
     "def gi(d) -> int:\n    d['a'] = 7\n    d['c'] = 9\n    return 0\n\n"
     "def gf(d) -> int:\n    d['a'] = 7.5\n    return 0\n\n"
     "def gs(d) -> int:\n    d['a'] = 'zed'\n    d['c'] = 'see'\n    return 0\n\n"
     "dsi: dict[str, int] = {'a': 1, 'b': 2}\ngi(dsi)\n"
     "dsf: dict[str, float] = {'a': 1.5, 'b': 2.5}\ngf(dsf)\n"
     "dss: dict[str, str] = {'a': 'ay', 'b': 'bee'}\ngs(dss)\n"
     "print(dsi['a'], dsi['c'], dsf['a'], dss['a'], dss['c'])\n"),
    # two own lists changed by one call: two copy-backs after one call
    ("td_two_own_lists_grow",
     "def g(xs, ys) -> int:\n    xs.append(1)\n    ys.append(2)\n    return 0\n\n"
     "a: list[int] = [0]\nb: list[int] = [9]\ng(a, b)\nprint(a, b)\n"),
]

# a dynamic parameter or local under the name of a module-level typed
# container: the name is the function's own, as in CPython (the Rust
# oracle emits the twin's module for these programs - see the oracle
# tests below and tests/test_wave8_oracle_scope.py)
SHADOWING_SOURCE = [
    ("shadow_list_store_own_name",
     "def g(xs):\n    xs[0] = 7\n\nxs: list[int] = [1, 2]\ng(xs)\nprint(xs[0])\n"),
    ("shadow_list_append_own_name",
     "def g(xs):\n    xs.append(9)\n\nxs: list[int] = [1, 2]\ng(xs)\n"
     "print(len(xs), xs[0], xs[2])\n"),
    ("shadow_list_store_another_name",
     "def g(xs):\n    xs[0] = 7\n\nxs: list[int] = [1, 2]\ne: list[int] = [1, 2]\n"
     "g(e)\nprint(xs[0], e[0])\n"),
    ("shadow_list_store_dynamic_argument",
     "def g(xs):\n    xs[0] = 5\n\nxs: list[int] = [1, 2]\ne = [1, 2]\ng(e)\n"
     "print(e[0], xs[0])\n"),
    ("shadow_dict_store_own_name",
     'def g(d):\n    d["a"] = 7\n\nd: dict[str, int] = {"a": 1, "b": 2}\ng(d)\n'
     'print(d["a"], d["b"])\n'),
    ("shadow_dict_store_dynamic_argument",
     'def g(d):\n    d["a"] = 7\n\nd: dict[str, int] = {"a": 1}\ne = {"a": 1}\n'
     'g(e)\nprint(e["a"], d["a"])\n'),
    ("shadow_dict_read_dynamic_argument",
     'def g(d):\n    print(d["a"])\n\nd: dict[str, int] = {"a": 1}\ng({"a": 5})\n'),
    ("shadow_list_read_dynamic_argument",
     "def g(xs):\n    print(xs[0])\n\nxs: list[int] = [1, 2]\ng([5, 6])\n"),
    ("shadow_dynamic_local",
     "xs: list[int] = [1, 2]\n\ndef g():\n    xs = [5, 6]\n    print(xs[0])\n\ng()\n"),
    ("shadow_declared_after_the_function",
     "def g():\n    xs = [5, 6]\n    print(xs[0])\n\nxs: list[int] = [1, 2]\ng()\n"),
]

MATCH_CPYTHON = MATCH_CPYTHON + SHADOWING_SOURCE

# a callee that puts a value of another kind into its copy: the
# copy-back validates every element the way the unboxers do (Silu's
# typed answer - CPython has no typed lists; the texts are the ones the
# write-back always raised, tests/test_wave5_typed_slots.py)
ASAN_PANIC = [
    ("td_str_into_int_list",
     "def g(xs):\n    xs.append('x')\nq: list[int] = [1]\ng(q)\nprint(q)\n",
     "TypeError: expected an int value"),
    ("td_str_into_float_list",
     "def g(xs):\n    xs.append('x')\nfs: list[float] = [1.5]\ng(fs)\nprint(fs)\n",
     "TypeError: expected a float value"),
    ("td_int_into_str_list",
     "def g(xs):\n    xs.append(5)\nws: list[str] = ['a']\ng(ws)\nprint(ws)\n",
     "TypeError: expected str"),
    # an int in the copy of a list[C]: its word used to be stored as an
    # element, and the next field read dereferenced it (SIGSEGV)
    ("td_int_into_instance_list",
     "class C:\n    x: int\n\ndef g(xs):\n    xs.append(9)\n\n"
     "q: list[C] = [C(1)]\ng(q)\nprint(len(q))\n",
     "TypeError: expected an instance of C"),
]

# ---------------------------------------------------------------------------
# 5. Structure of the emitted code
# ---------------------------------------------------------------------------
STRUCT_SOURCES = [
    ("dt_mut",
     "def g(xs: list[int]) -> int:\n    xs[0] = 7\n    return 0\n\n"
     "ys = [1, 2]\ng(ys)\nprint(ys)\n"),
    ("dt_ro",
     "def g(xs: list[int]) -> int:\n    return xs[0] + xs[1]\n\n"
     "ys = [1, 2]\nprint(g(ys), ys)\n"),
    ("td_mut",
     "def g(xs) -> int:\n    xs[0] = 7\n    return 0\n\n"
     "a: list[int] = [1, 2]\ng(a)\nprint(a)\n"),
    ("td_str_ro",
     "def total(xs) -> str:\n    s = ''\n    for x in xs:\n        s = s + x\n"
     "    return s\n\na: list[str] = ['a', 'b']\nprint(total(a), a[0])\n"),
    ("td_str_mut",
     "def g(xs) -> int:\n    xs[0] = 'z'\n    xs.append('c')\n    return 0\n\n"
     "a: list[str] = ['a', 'b']\ng(a)\nprint(a[0], a[1], a[2], len(a))\n"),
    ("tagged", "n: int = 3\nv: Json = json_int(n * 2)\nprint(json_tag(v), n)\n"),
]

_SSA = r'%("?\.\d+"?)'
_LINE_MARKER_RE = re.compile(r'^store i64 \d+, i64\* @"__silu_line"$')
_LINE_SUFFIX = re.compile(r" \(line \d+\)$")


def _cpython(src):
    return sem._cpython(src)


def _function_text(ll, name):
    """The body lines of `define ... @"name"(...) { ... }`."""
    m = re.search(r'^define [^\n]*@"%s"\([^\n]*\n\{\n(.*?)\n\}\n'
                  % re.escape(name), ll, re.S | re.M)
    assert m, f"function {name} is not emitted"
    return m.group(1)


def _main_lines(ll):
    """main's instructions, without the line markers and labels."""
    body = _function_text(ll, "main")
    return [ln.strip() for ln in body.split("\n")
            if ln.strip() and not ln.strip().endswith(":")
            and not _LINE_MARKER_RE.match(ln.strip())]


def _after_call(lines, callee):
    """The first instruction after the (one) call of `callee`."""
    at = [i for i, ln in enumerate(lines)
          if re.search(r'call [^\n]* @"%s"\(' % re.escape(callee), ln)]
    assert len(at) == 1, (callee, [lines[i] for i in at])
    return at[0], lines[at[0] + 1]


def _host_independent(text):
    """The module (or the prefix snapshot) with the two host header
    lines - `target triple` / `target datalayout` name the machine the
    module was emitted for - replaced by fixed words; byte-exact
    everywhere else."""
    out = []
    for line in text.split("\n"):
        if line.startswith("target triple"):
            line = "target triple = <host>"
        elif line.startswith("target datalayout"):
            line = "target datalayout = <host>"
        out.append(line)
    return "\n".join(out)


@pytest.fixture(scope="module")
def plain_results():
    """CPython, the reference interpreter and both compiled planes for
    every non-ASan program, and both of them for the ASan programs."""
    sem._ensure_siluc1()
    jobs = {}
    for group, cases in (("ok", MATCH_CPYTHON), ("refused", REFUSED),
                         ("refused_answer",
                          [(c[0], c[1]) for c in REFUSED_ANSWER]),
                         ("record", RECORD_CASES),
                         ("builtin", NOT_COMPILED_BUILTINS),
                         ("asan", ASAN_CASES + [c[:2] for c in ASAN_PANIC])):
        for case in cases:
            jobs[(group, case[0])] = case[1]
    jobs[("ok", "all_shapes")] = ALL_SHAPES_SRC

    def run_one(item):
        key, src = item
        return key, {"cpy": _cpython(src),
                     "interp": sem._interp(src),
                     "python": sem._build_and_run(src),
                     "selfhosted": sem._selfhosted_and_run(src)}

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        return dict(ex.map(run_one, jobs.items()))


@pytest.mark.parametrize("cid,src", MATCH_CPYTHON, ids=[c[0] for c in MATCH_CPYTHON])
@pytest.mark.parametrize("plane", PLANES)
def test_values_match_cpython(plain_results, cid, src, plane):
    res = plain_results[("ok", cid)]
    c_rc, c_out = res["cpy"]
    assert c_rc == 0, f"{cid}: CPython failed"
    assert res[plane] == (0, c_out), (
        f"{cid} [{plane}]: {res[plane]!r} != CPython {(0, c_out)!r}")


@pytest.mark.parametrize("plane", PLANES)
def test_every_direction_and_family_in_one_module(plain_results, plane):
    res = plain_results[("ok", "all_shapes")]
    assert res["cpy"][0] == 0
    assert res[plane] == (0, res["cpy"][1]), (
        f"[{plane}]: {res[plane]!r} != CPython {(0, res['cpy'][1])!r}")


@pytest.mark.parametrize("cid,src,fragment", REFUSED, ids=[c[0] for c in REFUSED])
@pytest.mark.parametrize("plane", PLANES)
def test_a_detaching_copy_is_refused_at_compile_time(
        plain_results, cid, src, fragment, plane):
    """CPython runs the program (it is valid Python); each plane refuses
    it before emitting anything and says why, naming the function, the
    parameter and the argument."""
    res = plain_results[("refused", cid)]
    if "class " not in src:
        # (a record class has no constructor in CPython)
        assert res["cpy"][0] == 0, f"{cid}: expected a program CPython runs"
    rc, message = res[plane]
    assert rc is None, (
        f"{cid} [{plane}]: the call was compiled and answered {message!r}")
    assert "is a copy): " in message, f"{cid} [{plane}]: {message!r}"
    assert fragment in message, f"{cid} [{plane}]: {message!r}"
    callee = re.search(r"call of '([^']+)'", message).group(1)
    # (a method is named Class__method)
    assert ("def %s(" % callee) in src or (
        "__" in callee and ("def %s(" % callee.split("__")[-1]) in src), (
        cid, message)


@pytest.mark.parametrize("cid,src,fragments", REFUSED_ANSWER,
                         ids=[c[0] for c in REFUSED_ANSWER])
@pytest.mark.parametrize("plane", PLANES)
def test_the_answer_copy_the_program_sees_apart_is_refused(
        plain_results, cid, src, fragments, plane):
    """The copy comes back in the answer (wave 11) and the program then
    changes it and reads the source: the detached-alias check refuses the
    call, naming the function and the argument it is a copy of."""
    res = plain_results[("refused_answer", cid)]
    assert res["cpy"][0] == 0, f"{cid}: expected a program CPython runs"
    rc, message = res[plane]
    assert rc is None, (
        f"{cid} [{plane}]: the call was compiled and answered {message!r}")
    for fragment in fragments:
        assert fragment in message, f"{cid} [{plane}]: {message!r}"


@pytest.mark.parametrize("name,src", NOT_COMPILED_BUILTINS,
                         ids=[c[0] for c in NOT_COMPILED_BUILTINS])
@pytest.mark.parametrize("plane", PLANES)
def test_a_builtin_the_planes_do_not_compile_is_refused_by_its_own_name(
        plain_results, name, src, plane):
    res = plain_results[("builtin", name)]
    assert res["cpy"][0] == 0, f"{name}: expected a program CPython runs"
    rc, message = res[plane]
    assert rc is None, f"{name} [{plane}]: {message!r}"
    assert "call to unknown function '%s'" % name in message, (
        f"{name} [{plane}]: {message!r} - the planes compile it now: "
        f"drop this test, the read table already knows the builtin")
    assert "another representation" not in message, (name, plane, message)


@pytest.mark.parametrize("cid,src", RECORD_CASES, ids=[c[0] for c in RECORD_CASES])
@pytest.mark.parametrize("plane", PLANES)
def test_record_class_shapes_match_the_interpreter(plain_results, cid, src, plane):
    res = plain_results[("record", cid)]
    i_rc, i_out = res["interp"]
    assert i_rc == 0, f"{cid}: the reference interpreter failed"
    assert res[plane] == (0, i_out), (
        f"{cid} [{plane}]: {res[plane]!r} != interpreter {(0, i_out)!r}")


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
             for cid, src in ASAN_CASES + [c[:2] for c in ASAN_PANIC]
             + INSTANCE_LIST_CASES]
    built = ap.build_cells(cells)
    yield built
    ap.discard(built)


@pytest.mark.parametrize("cid,src", INSTANCE_LIST_CASES,
                         ids=[c[0] for c in INSTANCE_LIST_CASES])
@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_instance_list_copy_backs_are_asan_clean(
        asan_built, plain_results, cid, src, plane):
    """A list[Class] whose changed copy goes back into it: every element
    is read as an instance of the class, under the sanitizer, and the
    answer is the reference interpreter's."""
    _work, asan_bin, plain_bin = asan_built[(cid, plane)]
    i_rc, i_out = plain_results[("record", cid)]["interp"]
    assert i_rc == 0, f"{cid}: the reference interpreter failed"
    result = asan_run.run(asan_bin, b"", timeout=120)
    assert result.kind is None, (
        f"{cid} [{plane}]: ASan reported {result.summary}\n{result.stderr[-2000:]}")
    plain = ap.run_plain(plain_bin, b"")
    assert (result.returncode, result.stdout) == plain, (
        f"{cid} [{plane}]: ASan {(result.returncode, result.stdout)!r} != "
        f"plain {plain!r}")
    assert result.returncode == 0, f"{cid} [{plane}]: {result.stdout!r}"
    assert result.stdout.decode("utf-8", "replace") == i_out, (
        f"{cid} [{plane}]: {result.stdout!r} != interpreter {i_out!r}")


@pytest.mark.parametrize("cid,src", ASAN_CASES, ids=[c[0] for c in ASAN_CASES])
@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_copy_backs_are_asan_clean(asan_built, plain_results, cid, src, plane):
    _work, asan_bin, plain_bin = asan_built[(cid, plane)]
    c_rc, c_out = plain_results[("asan", cid)]["cpy"]
    assert c_rc == 0
    result = asan_run.run(asan_bin, b"", timeout=120)
    assert result.kind is None, (
        f"{cid} [{plane}]: ASan reported {result.summary}\n{result.stderr[-2000:]}")
    plain = ap.run_plain(plain_bin, b"")
    assert (result.returncode, result.stdout) == plain, (
        f"{cid} [{plane}]: ASan {(result.returncode, result.stdout)!r} != "
        f"plain {plain!r}")
    assert result.returncode == 0, f"{cid} [{plane}]: {result.stdout!r}"
    assert result.stdout.decode("utf-8", "replace") == c_out, (
        f"{cid} [{plane}]: {result.stdout!r} != CPython {c_out!r}")


@pytest.mark.parametrize("cid,src,text", ASAN_PANIC, ids=[c[0] for c in ASAN_PANIC])
@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_a_wrong_kind_in_the_copy_panics_asan_clean(
        asan_built, plain_results, cid, src, text, plane):
    _work, asan_bin, plain_bin = asan_built[(cid, plane)]
    result = asan_run.run(asan_bin, b"", timeout=120)
    assert result.kind is None, (
        f"{cid} [{plane}]: ASan reported {result.summary}\n{result.stderr[-2000:]}")
    plain = ap.run_plain(plain_bin, b"")
    assert (result.returncode, result.stdout) == plain
    assert result.returncode is not None and result.returncode > 0
    out = result.stdout.decode("utf-8", "replace")
    last = _LINE_SUFFIX.sub("", out.rstrip().split("\n")[-1])
    assert last == text, f"{cid} [{plane}]: {out!r}"


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_the_asan_programs_reach_every_copy_back(plane, plain_results):
    """The sanitized runs above really execute each new function
    (static reachability from main; a cell another test compiled
    earlier is free)."""
    reached = set()
    for cid, src in ASAN_CASES:
        reached |= ap.reached(plane, src.encode("utf-8"))
    missing = sorted(set(COPY_BACKS) - reached)
    assert not missing, f"[{plane}]: no ASan program reaches {missing}"


# ---------------------------------------------------------------------------
# Structure of the emitted code
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def modules():
    """{name: {plane: module text}} for the structural sources."""
    return {name: {plane: ap.plane_ll(plane, src.encode("utf-8"))
                   for plane in ap.PLANE_NAMES}
            for name, src in STRUCT_SOURCES}


@pytest.fixture(scope="module")
def snapshot():
    with open(os.path.join(REPO, "reference", "rust", "const_prefix.ll"),
              encoding="utf-8") as h:
        const = h.read()
    with open(os.path.join(REPO, "reference", "rust", "tagged_prefix.ll"),
              encoding="utf-8") as h:
        return const, h.read()


def _no_copy_back(lines):
    return not [ln for ln in lines if re.search(r'call void @"[a-z_]*replace_from_', ln)]


_BACK_DT = (r'call void @"pylist_replace_from_rawlist"\(\{i32, i8\*\}\* '
            + _SSA + r', i8\* ' + _SSA + r', i64 0\)')
# the elements' class id (0: an int list) and the text of its refusal
_BACK_TD = (r'call void @"rawlist_replace_from_pylist"\(i8\* ' + _SSA
            + r', \{i32, i8\*\}\* ' + _SSA + r', i64 0, i8\* ' + _SSA + r'\)')
_TD_MSG = (r' = getelementptr \[33 x i8\], \[33 x i8\]\* '
           r'@"str\.TypeError_3a_20expected_20an_20int_20value", i32 0, i32 0')


def _all_match(*pairs):
    """fullmatch every (pattern, text); answers the matches."""
    out = [re.fullmatch(pattern, text) for pattern, text in pairs]
    for m, (pattern, text) in zip(out, pairs):
        assert m, (text, pattern)
    return out


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_dynamic_to_typed_copy_back_follows_the_call(modules, plane):
    """The box is loaded once, unboxed into the copy, the copy is the
    argument, and the copy goes back into that same box right after
    the call - the caller's slot is never replaced."""
    lines = _main_lines(modules["dt_mut"][plane])
    at, back = _after_call(lines, "g")
    box_load, unbox, call = lines[at - 2], lines[at - 1], lines[at]
    m_load, m_unbox, m_call, m_back = _all_match(
        (_SSA + r' = load \{i32, i8\*\}\*, \{i32, i8\*\}\*\* @"ys"', box_load),
        (_SSA + r' = call i8\* @"pylist_to_rawlist"\(\{i32, i8\*\}\* ' + _SSA + r'\)', unbox),
        (_SSA + r' = call [^\n]* @"g"\(i8\* ' + _SSA + r'\)', call),
        (_BACK_DT, back),
    )
    box, copy = m_load.group(1), m_unbox.group(1)
    assert m_unbox.group(2) == box
    assert m_call.group(2) == copy
    assert m_back.group(1, 2) == (box, copy)
    # the slot keeps its box: nothing stores into it after the call
    assert not [ln for ln in lines[at:] if ln.startswith("store ")
                and ln.endswith('@"ys"')], lines[at:]


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_typed_to_dynamic_copy_back_follows_the_call(modules, plane):
    """The typed list is loaded once and boxed; the box is the argument,
    and its content goes back into that same list right after the call
    - no new raw list, no store into the caller's slot."""
    lines = _main_lines(modules["td_mut"][plane])
    at, msg = _after_call(lines, "g")
    back = lines[at + 2]
    load, length, box, call = (lines[at - 3], lines[at - 2],
                              lines[at - 1], lines[at])
    m_load, m_len, m_box, m_call, m_msg, m_back = _all_match(
        (_SSA + r' = load i8\*, i8\*\* @"a"', load),
        (_SSA + r' = call i64 @"rawlist_len"\(i8\* ' + _SSA + r'\)', length),
        (_SSA + r' = call \{i32, i8\*\}\* @"rawlist_to_pylist"\(i8\* ' + _SSA
         + r', i64 ' + _SSA + r'\)', box),
        (_SSA + r' = call [^\n]* @"g"\(\{i32, i8\*\}\* ' + _SSA + r'\)', call),
        (_SSA + _TD_MSG, msg),
        (_BACK_TD, back),
    )
    raw = m_load.group(1)
    assert m_len.group(2) == raw
    assert m_box.group(2, 3) == (raw, m_len.group(1))
    assert m_call.group(2) == m_box.group(1)
    assert m_back.group(1, 2, 3) == (raw, m_box.group(1), m_msg.group(1))
    assert not [ln for ln in lines[at:] if ln.startswith("store ")
                and ln.endswith('@"a"')], lines[at:]


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_a_read_only_callee_keeps_the_code_it_always_had(modules, plane):
    """A callee that only reads the parameter needs no copy-back: its
    call site carries none (the corpus is byte-identical through this
    rule). The typed str list keeps the length-compare write-back the
    call always had - select into the slot, no copy-back."""
    assert _no_copy_back(_main_lines(modules["dt_ro"][plane]))
    assert any('call i8* @"pylist_to_rawlist"(' in ln
               for ln in _main_lines(modules["dt_ro"][plane]))
    ro = _main_lines(modules["td_str_ro"][plane])
    assert _no_copy_back(ro)
    assert any('call i8* @"pylist_to_rawlist_str"(' in ln for ln in ro)
    assert any(" = select  i1 " in ln for ln in ro)
    assert any(ln.startswith("store i8* ") and ln.endswith('@"a"') for ln in ro)
    mut = _main_lines(modules["td_str_mut"][plane])
    assert not any('call i8* @"pylist_to_rawlist_str"(' in ln for ln in mut)
    _at, back = _after_call(mut, "g")
    assert back.startswith('call void @"rawlist_replace_from_pylist_str"('), back


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_the_copy_backs_live_in_the_prefix(modules, snapshot, plane):
    """The Rust oracle emits `snapshot + user functions` for a plain
    program: the copy-back functions, and the string globals of their
    checks, have to be inside the snapshot, before pyobj_pow (the LAST
    function of the const prefix). The snapshot and the module are
    compared without the two host header lines - they name the machine
    the module was emitted for - and byte for byte everywhere else."""
    const, tagged = snapshot
    for name in COPY_BACKS:
        assert 'define void @"%s"(' % name in const, name
    last_fn = const[const.rindex("\ndefine ") + 1:]
    assert last_fn.startswith('define {i32, i8*}* @"pyobj_pow"('), last_fn[:60]
    pow_at = const.rindex("\ndefine ")
    first_back = const.index('define void @"pylist_replace_from_rawlist"(')
    assert first_back < pow_at
    assert const.rindex('" = constant') < pow_at, (
        "a global after the last function would not reach a plain "
        "program of the Rust oracle")

    const_h = _host_independent(const)
    plain = _host_independent(modules["dt_mut"][plane])
    assert plain.startswith(const_h + "\n"), (
        plain[len(const_h) - 80:len(const_h) + 120])
    assert plain[len(const_h) + 1:].startswith("define "), (
        "what follows the snapshot is user code, never a runtime global")
    mod = _host_independent(modules["tagged"][plane])
    assert mod.startswith(
        const_h + "\n" + _host_independent(tagged) + "\n")


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_every_string_global_the_module_uses_is_defined(modules, plane):
    for name, _src in STRUCT_SOURCES:
        ll = modules[name][plane]
        used = set(re.findall(r'@"(str\.[^"]+)"', ll))
        defined = set(re.findall(r'^@"(str\.[^"]+)" = ', ll, re.M))
        assert used <= defined, (name, sorted(used - defined))


def test_both_planes_emit_the_same_bytes_for_the_changed_shapes():
    src = ALL_SHAPES_SRC.encode("utf-8")
    conv = ap.plane_ll("conv", src)
    pyll = ap.plane_ll("pyll", src)
    assert conv.rstrip("\n") == pyll.rstrip("\n")


def test_the_rust_oracle_agrees_on_the_bytes_it_can_emit(tmp_path):
    """silu-conv emits the same call sites for the dynamic -> typed
    shapes it supports (a list NAME handed to a typed list parameter):
    the module is the snapshot followed by the same user functions."""
    rust = os.path.join(REPO, "reference", "rust", "target", "debug",
                        "silu-conv")
    if not os.path.exists(rust):
        pytest.skip("silu-conv is not built")
    src = ("def g(xs: list[int]) -> int:\n    xs[0] = 7\n    return 0\n\n"
           "def h(xs: list[int]) -> int:\n    return xs[0] + xs[1]\n\n"
           "ys = [1, 2]\nprint(g(ys), h(ys), ys)\n")
    path = tmp_path / "p.si"
    path.write_text(src, encoding="utf-8")
    r = subprocess.run([rust, str(path)], capture_output=True, text=True,
                       cwd=REPO, timeout=600)
    assert r.returncode == 0, r.stderr[-400:]
    with open(os.path.join(REPO, "reference", "rust", "const_prefix.ll"),
              encoding="utf-8") as h:
        const = h.read()
    const_h = _host_independent(const)
    rust_ll = _host_independent(r.stdout)
    assert rust_ll.startswith(const_h + "\n")
    twin = _host_independent(ap.plane_ll("conv", src.encode("utf-8")))
    assert rust_ll[len(const_h) + 1:] == twin[len(const_h) + 1:]


# ---------------------------------------------------------------------------
# The Rust oracle and a dynamic name that shadows a module-level container
# ---------------------------------------------------------------------------
# Inside a function the oracle used to answer a DYNAMIC parameter or
# local that has the name of a module-level typed list or dict with the
# MODULE object wherever a container dispatch asked the module registries
# first (a subscript read or store, get, pop, ...), and with the
# function's own value everywhere else: `def g(d): print(d["a"])` beside
# a module-level `d: dict[str, int]`, called as `g({"a": 5})`, printed
# `1` for `5`; `def g(xs): xs[0] = 5` beside `xs: list[int]`, called as
# `g(xs)`, lost the store. Such a function was then refused wholesale.
# Now every name the function rebinds is taken out of the module
# registries at the function's entry (the Python plane's
# `_forget_module_bindings`): the oracle emits the twin's module for
# these programs, and it answers what CPython answers. (The property
# itself - the program and the same program with the module's binding
# renamed give the same module - is held by
# tests/test_wave8_oracle_scope.py over a matrix of shapes.)

# the same names on a TYPED parameter: right on the oracle as well; and
# a dynamic local of that name the function never uses as a container
# (the semantics gate's `local_shadows_global_str_list_with_list`)
ORACLE_TYPED_PARAMETER_OK = [
    ("dynamic_local_len_only",
     'ws = ["a"]\ndef f() -> int:\n    ws = [1, 2]\n    return len(ws)\n'
     'print(f(), len(ws))\n'),
    ("typed_param_pop_and_store",
     "def g(xs: list[int]):\n    xs.pop()\n    xs[0] = 7\n\n"
     "xs: list[int] = [1, 2, 3]\ng(xs)\nprint(len(xs), xs[0])\n"),
    ("typed_param_store",
     "def g(xs: list[int]):\n    xs[0] = 7\n\nxs: list[int] = [1, 2]\ng(xs)\nprint(xs[0])\n"),
    ("typed_param_append",
     "def g(xs: list[int]):\n    xs.append(9)\n\nxs: list[int] = [1, 2]\ng(xs)\n"
     "print(len(xs), xs[2])\n"),
]


def _oracle():
    """silu-conv, or None when it is not built."""
    rust = os.path.join(REPO, "reference", "rust", "target", "debug",
                        "silu-conv")
    return rust if os.path.exists(rust) else None


@pytest.mark.parametrize("cid,src", SHADOWING_SOURCE,
                         ids=[c[0] for c in SHADOWING_SOURCE])
def test_the_oracle_compiles_a_function_that_shadows_a_module_container(
        tmp_path, asan_control, cid, src):
    """The refusal is gone: the module is the self-hosted twin's, byte
    for byte (host lines aside), and it answers what CPython answers,
    sanitizer-clean - never again a read or a change that lands on the
    module object."""
    rust = _oracle()
    if rust is None:
        pytest.skip("silu-conv is not built")
    path = tmp_path / "p.si"
    path.write_text(src, encoding="utf-8")
    r = subprocess.run([rust, str(path)], capture_output=True, text=True,
                       cwd=REPO, timeout=600)
    assert r.returncode == 0, r.stderr[-400:]
    twin = _host_independent(ap.plane_ll("conv", src.encode("utf-8")))
    assert _host_independent(r.stdout).rstrip("\n") == twin.rstrip("\n")
    result = asan_run.run(asan_run.build(r.stdout, str(tmp_path)), b"",
                          timeout=120)
    assert result.kind is None, (result.summary, result.stderr[-2000:])
    assert result.returncode == 0, (cid, result.stdout, result.stderr[-800:])
    _rc, c_out = _cpython(src)
    assert result.stdout.decode("utf-8", "replace") == c_out


@pytest.mark.parametrize("cid,src", ORACLE_TYPED_PARAMETER_OK,
                         ids=[c[0] for c in ORACLE_TYPED_PARAMETER_OK])
def test_the_oracle_still_converts_a_typed_parameter_of_that_name(
        tmp_path, asan_control, cid, src):
    """A typed parameter (or a dynamic local the function never uses as
    a container) that has the name of a module-level typed container is
    the function's own value; the oracle's name reads ask the function's
    slot first, so the program prints what CPython prints,
    sanitizer-clean."""
    rust = _oracle()
    if rust is None:
        pytest.skip("silu-conv is not built")
    path = tmp_path / "p.si"
    path.write_text(src, encoding="utf-8")
    r = subprocess.run([rust, str(path)], capture_output=True, text=True,
                       cwd=REPO, timeout=600)
    assert r.returncode == 0, r.stderr[-400:]
    result = asan_run.run(asan_run.build(r.stdout, str(tmp_path)), b"",
                          timeout=120)
    assert result.kind is None, (result.summary, result.stderr[-2000:])
    _rc, c_out = _cpython(src)
    assert result.stdout.decode("utf-8", "replace") == c_out


# ---------------------------------------------------------------------------
# The Rust oracle and the refinement: own arguments, reads after the change
# ---------------------------------------------------------------------------
# the oracle's own alphabet stops these programs before the call is
# converted (a typed dict as a parameter, a typed container printed by
# name, ...). When it learns the shape and reaches the call, the test
# below holds it to the Python plane's words - and asks for the entry to
# be dropped here.
ORACLE_CANNOT_REACH_THE_CALL = {
    "own_a_name_rebound_to_another_objects_slice": "assign to container",
    "same_typed_dict_twice": "dict init",
    "own_a_name_a_function_returns_after_the_call": "local list literal elem",
    "escape_dict": "print instance",
    "own_a_parameter": "print instance",
    "read_the_module_level_name_through_a_callee_after_the_change":
        "print instance",
    # the method's base `b` is h's dynamic parameter under the name of a
    # module-level instance: the oracle used to take the MODULE's
    # instance for it (the root cause of wave 8) and so reached the
    # call; `b` is the dynamic value it is now, and a method call on a
    # dynamic base is not in its alphabet
    "read_an_instance_field_after_the_change_through_a_method":
        "method base type",
    "read_an_instance_field_after_the_change_of_the_field_itself":
        "print instance",
}


def _oracle_words(src, tmp_path):
    """silu-conv's exit code and its last line without the plane's prefix."""
    path = tmp_path / "p.si"
    path.write_text(src, encoding="utf-8")
    r = subprocess.run([_oracle(), str(path)], capture_output=True,
                       text=True, cwd=REPO, timeout=600)
    assert r.stdout == "", r.stdout[:200]
    return r.returncode, r.stderr.rstrip("\n").split("\n")[-1].replace(
        "silu-conv: unsupported in R2 milestone: ", "", 1)


@pytest.mark.parametrize("cid,src,fragment", REFUSED, ids=[c[0] for c in REFUSED])
def test_the_oracle_refuses_the_same_calls_in_the_same_words(
        tmp_path, plain_results, cid, src, fragment):
    """Every program the Python planes refuse, the oracle refuses too;
    where its alphabet reaches the call, with the very same message (a
    method named Class__method). The Python plane used to put
    `in function 'h':` in front of a refusal raised inside a function,
    a lead neither the oracle nor the self-hosted plane had; the lead is
    gone since 2026-12-23, so nothing is stripped here but the line."""
    if _oracle() is None:
        pytest.skip("silu-conv is not built")
    rc, words = _oracle_words(src, tmp_path)
    assert rc == 3, (rc, words)
    if "another representation" not in words:
        assert cid in ORACLE_CANNOT_REACH_THE_CALL, (
            f"{cid}: the oracle stops before the call and says {words!r} - "
            f"add it to ORACLE_CANNOT_REACH_THE_CALL")
        return
    python = plain_results[("refused", cid)]["python"][1]
    python = refusal_words(re.sub(r"^Error building \S+: ", "", python))
    assert words == python, (words, python)


@pytest.mark.parametrize("cid,src,fragments", REFUSED_ANSWER,
                         ids=[c[0] for c in REFUSED_ANSWER])
def test_the_oracle_says_it_does_not_follow_the_answer(
        tmp_path, plain_results, cid, src, fragments):
    """The Python planes decide the call with the answer check (wave 11);
    the oracle does not follow an answer out of a call and says so, with
    the argument, the parameter and the function named."""
    if _oracle() is None:
        pytest.skip("silu-conv is not built")
    rc, words = _oracle_words(src, tmp_path)
    assert rc == 3, (rc, words)
    assert "a list of another representation" in words, words
    assert "does not follow an answer out of a call" in words, words


# (id, source) programs of the own-argument shapes in the words the
# oracle compiles: it cannot print a typed container by name, so these
# print elements and lengths. Values from real CPython.
ORACLE_OWN_OK = [
    ("two_own_lists_changed",
     "def g(xs, ys):\n    xs.append(1)\n    ys.append(2)\n\n"
     "a: list[int] = [0]\nb: list[int] = [9]\ng(a, b)\n"
     "print(a[0], len(a), b[0], b[1])\n"),
    ("own_list_beside_a_module_level_list_changed",
     "total: list[int] = [0]\ndef g(xs):\n    xs.append(5)\n"
     "    total[0] = total[0] + 1\n\n"
     "a: list[int] = [1]\ng(a)\nprint(a[0], a[1], total[0])\n"),
    ("own_list_changed_by_two_calls",
     "counter: list[int] = [0]\ndef bump(xs):\n"
     "    counter[0] = counter[0] + 1\n    xs.append(counter[0])\n\n"
     "a: list[int] = []\nbump(a)\nbump(a)\nprint(a[0], a[1], counter[0])\n"),
]


@pytest.mark.parametrize("cid,src", ORACLE_OWN_OK, ids=[c[0] for c in ORACLE_OWN_OK])
def test_the_oracle_compiles_an_own_argument_like_the_python_planes(
        tmp_path, asan_control, cid, src):
    """The call the coarser rule refused, the oracle compiles now too: the
    snapshot followed by the user functions the self-hosted twin emits
    (byte for byte), and the program answers what CPython answers."""
    if _oracle() is None:
        pytest.skip("silu-conv is not built")
    path = tmp_path / "p.si"
    path.write_text(src, encoding="utf-8")
    r = subprocess.run([_oracle(), str(path)], capture_output=True,
                       text=True, cwd=REPO, timeout=600)
    assert r.returncode == 0, r.stderr[-400:]
    with open(os.path.join(REPO, "reference", "rust", "const_prefix.ll"),
              encoding="utf-8") as h:
        const_h = _host_independent(h.read())
    rust_ll = _host_independent(r.stdout)
    assert rust_ll.startswith(const_h + "\n")
    twin = _host_independent(ap.plane_ll("conv", src.encode("utf-8")))
    assert rust_ll[len(const_h) + 1:] == twin[len(const_h) + 1:]
    result = asan_run.run(asan_run.build(r.stdout, str(tmp_path)), b"",
                          timeout=120)
    assert result.kind is None, (result.summary, result.stderr[-2000:])
    assert result.returncode == 0, (cid, result.stdout, result.stderr[-800:])
    _rc, c_out = _cpython(src)
    assert result.stdout.decode("utf-8", "replace") == c_out
