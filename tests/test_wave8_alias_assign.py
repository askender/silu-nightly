"""Wave 8: a typed container that reached an unannotated name was a
detached COPY, not an alias.

On the compiled planes a typed container (`a: list[int]`) and a dynamic
one are different representations. An unannotated name took the dynamic
representation whenever its right-hand side was one, so the assignment
CONVERTED (`_box`: rawlist_to_pylist / rawdict_to_pydict) - a copy -
on the Python converter (`silu build`) and on the self-hosted twin
(`siluc1`) alike:

    a: list[int] = [1, 2]
    b = a
    b[0] = 9
    print(a)                # printed [1, 2]; CPython: [9, 2]

The same conversion made the copy wherever else a typed container
crossed into the dynamic world: as the answer of a function of the
dynamic ABI (`def get(): return a2`), and as an element a dynamic
container keeps (`for b in [a]`, `xs = [a]`, `xs.append(a)`, a loop
over what came out of it). CPython, the reference interpreter, ir2c
and the wasm backend share one object through all of these.

Now:

- an unannotated name whose every assignment yields one and the same
  typed list or dict takes that kind: `b = a` is a `load` and a
  `store` of the one pointer, for every family (list[int], list[float],
  list[str], dict[int, int], dict[str, int], dict[str, str]), at module
  level and in a function, through a chain (`b = c = a`), a tuple
  assignment and a re-assignment (`b = a2`). The corpus and the probe
  battery are byte-identical: no program of either had the shape;
- a name with another kind as well (`b = None; b = a`, `b = a; b = 5`)
  stays dynamic, and so does a typed container kept by a dynamic
  container. A compile-time walk follows those copies by name - what
  is changed in place, what is read, through which names (an element of
  the keeper, a loop variable over it, a name assigned from one of
  those), and what a called function does to them - and refuses, naming
  the names, every copy the program can see: a copy changed in place
  and its source read afterwards, a source changed and the copy read
  afterwards. A copy nothing changes is left alone (`xs = [a]` that is
  only printed);
- the answer of a function of the dynamic ABI is a detached COPY of
  the typed container it answers (a module-level name, an instance
  field, its parameter's, a copy a name holds); a container only the
  function made is not. The copy is followed from each call like every
  other copy (wave 9 - it used to be refused at the return, whatever
  the caller did with it): `print(f())`, a name bound to the answer and
  only read, a chain of calls that only read it, and a typed name bound
  to it - the very name the callee hands back included
  (`lit = flush(out, lit)`) - are what the program says. A copy the
  program sees twice is refused at the call, naming the names: changed
  and its source read, its source changed and it read, a copy or a
  keeper's copy of it, a typed alias of the name that holds it, one
  changed at the call site or by the callee and handed on, one changed
  in a function and dropped while what it is a copy of lives on, one
  stored in a typed container field;
- a detached copy the module's own code leaves in a module-level name
  lives on into every call after it: the check of each function starts
  from it (a function that changes it or its source in place, or that
  may change anything, is refused);
- `b += [x]` after `b = a` re-binds the name, as on every plane. Up to
  the aug the name is the alias; of the typed lists, list[int] and
  list[str] keep their kind across it. An alias of a list[float] is a
  dynamic copy instead - the aug's answer cannot go back into a typed
  float list - and is refused when something sees it before the aug
  re-binds it.

The Rust oracle emits the alias byte for byte for every family it can
read, follows a kept copy the crude way (by names, over the statements
that follow) and refuses what it cannot look into closer.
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
from tests import refusal_words  # noqa: E402
from tests import test_semantics_vs_cpython as sem  # noqa: E402

asan_run = ap.asan_run

PLANES = ["python", "selfhosted"]
WORKERS = min(6, (os.cpu_count() or 2) * 2)

# kind -> (annotation, literal `a`, literal `a2`, an in-place change
# made through a name, the noun)
KINDS = {
    "li": ("list[int]", "[1, 2]", "[5, 6]", "{n}[0] = 9", "list"),
    "lf": ("list[float]", "[1.5, 2.5]", "[5.5, 6.5]", "{n}[0] = 9.5", "list"),
    "ls": ("list[str]", '["x", "y"]', '["u", "v"]', '{n}[0] = "z"', "list"),
    "dii": ("dict[int, int]", "{0: 1, 1: 2}", "{0: 6, 1: 7}", "{n}[0] = 9", "dict"),
    "dsi": ("dict[str, int]", '{"k": 1, "m": 2}', '{"k": 6, "m": 7}',
            '{n}["k"] = 9', "dict"),
    "dss": ("dict[str, str]", '{"k": "1", "m": "2"}', '{"k": "6", "m": "7"}',
            '{n}["k"] = "9"', "dict"),
}


def _head(k):
    ann, lit, lit2, _ch, _noun = KINDS[k]
    return "a: %s = %s\na2: %s = %s\n" % (ann, lit, ann, lit2)


def _change(k, name):
    return KINDS[k][3].format(n=name)


def _els(k, name):
    if k == "dii":
        return "%s[0], %s[1]" % (name, name)
    if k in ("dsi", "dss"):
        return '%s["k"], %s["m"]' % (name, name)
    return "%s[0], %s[1]" % (name, name)


# ---------------------------------------------------------------------------
# 1. Values: byte for byte CPython's
# ---------------------------------------------------------------------------
MATCH_CPYTHON = []
for _k in KINDS:
    # the alias shares the object: changed through one name, read through both
    MATCH_CPYTHON.append((
        "alias_" + _k,
        _head(_k) + "b = a\n" + _change(_k, "b") + "\nprint(%s, %s, len(b))\n"
        % (_els(_k, "a"), _els(_k, "b"))))
    MATCH_CPYTHON.append((
        "readonly_" + _k,
        _head(_k) + "b = a\nprint(%s, len(b), len(a))\n" % _els(_k, "b")))
    MATCH_CPYTHON.append((
        "realias_" + _k,
        _head(_k) + "b = a\n" + _change(_k, "b") + "\nb = a2\n" + _change(_k, "b")
        + "\nprint(%s, %s, %s, len(b))\n"
        % (_els(_k, "a"), _els(_k, "a2"), _els(_k, "b"))))
    # a literal a dynamic container: read only, the copy is seen by nobody
    MATCH_CPYTHON.append((
        "for_read_" + _k,
        _head(_k) + "for b in [a]:\n    print(%s)\nprint(%s)\n"
        % (_els(_k, "b"), _els(_k, "a"))))
    MATCH_CPYTHON.append((
        "store_read_" + _k,
        _head(_k) + "xs = [a, a2]\nprint(%s, %s, len(xs))\n"
        % (_els(_k, "xs[0]"), _els(_k, "xs[1]"))))

_L = _head("li")
MATCH_CPYTHON += [
    ("chain_li", _L + "b = c = a\nc[1] = 7\nprint(a[0], a[1], b[1], len(c))\n"),
    ("tuple_li", _L + "b, c = a, a2\nb[0] = 3\nprint(a[0], c[0], b[1], len(c))\n"),
    ("two_aliases_li",
     _L + "b = a\nc = b\nc[0] = 9\nprint(a[0], b[0], c[0], a[1])\n"),
    # a name of two kinds stays dynamic: bound to the container last, only read
    ("none_init_read_li", _L + "b = None\nb = a\nprint(b[0], a[1], len(b))\n"),
    ("rebind_harmless_li", _L + "b = a\nb = 5\nprint(a[0], a[1], b)\n"),
    ("rebind_dynamic_li", _L + "b = a\nb = [7]\nb[0] = 9\nprint(a[0], b[0])\n"),
    ("conditional_read_li",
     _L + "b = None\nif len(a) > 1:\n    b = a\nprint(b[0], a[1])\n"),
    # in a function: the parameter's object through a local name
    ("fn_local_li",
     _L + "def f(xs: list[int]) -> int:\n    ys = xs\n    ys[0] = 5\n"
          "    return xs[0] * 10 + len(ys)\nprint(f(a), a[1])\n"),
    ("fn_realias_li",
     _L + "def f(xs: list[int]) -> int:\n    ys: list[int] = [7, 8]\n"
          "    r = xs\n    r[0] = 3\n    r = ys\n    r[1] = 4\n"
          "    return r[0] + ys[1] + xs[0]\nprint(f(a), a[1])\n"),
    # the answer of a typed-ABI function
    ("fn_answer_li",
     "def make() -> list[int]:\n    out: list[int] = [7, 8]\n    return out\n"
     "b = make()\nb[0] = 9\nprint(b[0], b[1], len(b))\n"),
    ("fn_answer_ls",
     'def make() -> list[str]:\n    out: list[str] = ["u", "v"]\n'
     '    return out\nb = make()\nb[0] = "w"\nprint(b[0], b[1], len(b))\n'),
    ("fn_answer_changed_inside_li",
     "def make() -> list[int]:\n    out: list[int] = [7, 8]\n"
     "    out[1] = 5\n    return out\nb = make()\nb[0] = 9\nprint(b[0], b[1])\n"),
    # a dynamic container keeping the copy: changed through another name only
    ("comp_read_li", _L + "bs = [b for b in [a]]\nprint(bs, a)\n"),
    ("store_ok_unrelated_li",
     _L + "xs = [a]\nys = []\nys.append(1)\nprint(a[0], xs, ys)\n"),
    ("store_ok_rebound_li", _L + "xs = [a]\nxs = []\na[0] = 9\nprint(xs, a)\n"),
    # a function of the dynamic ABI answering a container only it made
    ("ret_own_li",
     "def make():\n    out: list[int] = []\n    out.append(7)\n    return out\n"
     "b = make()\nb[0] = 9\nprint(b[0], len(b))\n"),
    ("ret_split_ls",
     'def words(s: str):\n    parts: list[str] = s.split(",")\n'
     '    return parts\nw = words("x,y")\nw[0] = "z"\nprint(w[0], w[1])\n'),
    # a module-level copy a function only reads
    ("module_copy_read_fn_li",
     _L + "b = None\nb = a\ndef h():\n    return b[0]\nprint(h(), a[0])\n"),
    # a function changing something else the module-level names keep
    ("module_copy_unrelated_fn_li",
     _L + "b = None\nb = a\nys = []\ndef k():\n    ys.append([1])\n"
          "    ys[0][0] = 1\nk()\nprint(a[0], b[0], ys)\n"),
    # the alias is live up to an aug, which then re-binds the name (the
    # source is read, the aug's answer is not: CPython answers the same)
    ("aug_change_li", _L + "b = a\nb[0] = 9\nb += [5]\nprint(a[0], len(b))\n"),
    ("aug_change_ls",
     _head("ls") + 'b = a\nb[0] = "z"\nb += ["w"]\nprint(a[0], len(b))\n'),
]

# the answer of a function of the dynamic ABI is a detached COPY of the
# typed container it answers: followed from the call like every other
# copy. One the program only reads - printed, indexed, bound to a name
# and read, passed on to a callee that only reads it, forwarded by
# another such function, bound to a typed name and read - is what the
# program says (the CI's `tests/test_rust_return_types.py`: the getters
# there were refused at their return before wave 9)
_L = _head("li")
_G = "def get():\n    return a2\n"
_ID = "def idem(v):\n    return v\n"
_HOP = "def f(t: list[int]) -> object:\n    return t\ndef h() -> object:\n    return f(a2)\n"
_FLUSH = (
    "def flush(out: object, lit: list[str]) -> list[str]:\n"
    "    if len(lit) > 0:\n"
    '        out.append("x")\n'
    "        empty: list[str] = []\n"
    "        return empty\n"
    "    return lit\n\n"
)
MATCH_CPYTHON += [
    ("ret_answer_print_li", _L + _G + "print(get())\n"),
    ("ret_answer_print_dsi",
     'd2: dict[str, int] = {"k": 5}\ndef get():\n    return d2\nprint(get(), d2["k"])\n'),
    ("ret_answer_read_li", _L + _G + "b = get()\nprint(b[0], b[1], len(b), a2[0])\n"),
    ("ret_answer_read_dss",
     'd2: dict[str, str] = {"k": "5"}\ndef get():\n    return d2\nb = get()\n'
     'print(b["k"], len(b))\n'),
    ("ret_answer_elem_li", _L + _G + "print(get()[0], get()[1], a2[0])\n"),
    ("ret_answer_chain_li",
     _L + _G + "def g(xs):\n    return len(xs)\nprint(g(get()), a2[0])\n"),
    ("ret_answer_forward_li", _L + _G + "def h():\n    return get()\nprint(h(), a2)\n"),
    ("ret_answer_loop_li", _L + _G + "for x in get():\n    print(x)\nprint(a2)\n"),
    # a loop over the answer that only reads it (the oracle compiles it
    # now: read_only_block), and the answer's element read at the call
    ("ret_answer_loop_read_li",
     _L + _G + "b = get()\nfor x in get():\n    print(x)\nprint(b[0], b[1])\n"),
    ("ret_answer_loop_dsi",
     'd2: dict[str, int] = {"k": 5, "m": 6}\ndef get():\n    return d2\n'
     'for k in get():\n    print(k, get()[k])\nprint(d2["k"])\n'),
    ("ret_answer_module_read_fn_dsi",
     'd2: dict[str, int] = {"k": 5, "m": 6}\ndef get():\n    return d2\n'
     'b = get()\ndef h():\n    return d2["k"]\n'
     'print(b["k"], h(), len(b))\n'),
    # a module-level name a function reads, bound by a call before any
    # statement that reaches that function (the late-name analysis
    # follows what each callee reads)
    ("late_call_binds_module_name",
     "def f():\n    return [5, 6]\nb = f()\ndef h():\n    return b[0]\n"
     "print(h(), len(b))\n"),
    # bound to a typed name and read
    ("ret_answer_typed_read_li", _L + _G + "c: list[int] = get()\nprint(c, a2)\n"),
    ("ret_answer_changed_read_copy_li", _L + _G + "b = get()\nb.append(3)\nprint(b)\n"),
    ("ret_answer_aug_read_copy_li", _L + _G + "b = get()\nb += [9]\nprint(b)\n"),
    ("ret_answer_rebind_li", _L + _G + "b = get()\nb = []\na2[0] = 9\nprint(a2, b)\n"),
    ("ret_answer_two_calls_li", _L + _G + "b = get()\nc = get()\nprint(b, c, a2)\n"),
    # the CI's shape: an unannotated getter of a module-level typed
    # container, with and without a parameter
    ("ret_answer_param_li", "z: list[int] = [1, 2]\ndef f(x):\n    return z\nprint(f(1))\n"),
    ("ret_answer_list_str",
     'z: list[str] = ["a", "b"]\ndef f():\n    return z\nb = f()\nprint(b, len(b))\n'),
    ("ret_answer_in_fn_read_li",
     _L + _G + "def h():\n    d = get()\n    print(d, a2)\nh()\nprint(a2)\n"),
    # the self-hosted front end's shape: the callee hands the caller's
    # own list back (`lit = fe_flush_text(items, lit, ...)`); the old
    # object is nobody's from the binding on
    ("ret_answer_flush_li",
     _FLUSH + "items = []\nlit: list[str] = []\nfor c in \"abc\":\n"
     '    if c == "b":\n        lit = flush(items, lit)\n    else:\n'
     "        lit.append(c)\nlit = flush(items, lit)\nprint(items, lit)\n"),
    # the typed hop: a dynamic-ABI function returning what a typed-ABI
    # function answers boxes that - a detached COPY of what it is (wave 9:
    # a silent wrong answer before - `5 9` for `9 9` - main included).
    # The copy, only read or changed and read itself: as CPython
    ("ret_hop_read_li", _L + _HOP + "b = h()\nprint(b[0], len(b), a2)\n"),
    ("ret_hop_changed_read_copy_li", _L + _HOP + "b = h()\nb[0] = 9\nprint(b[0], b[1])\n"),
    ("ret_hop_elem_li", _L + _HOP + "print(h()[0], h()[1])\n"),
    ("ret_hop_print_li", _L + _HOP + "print(h(), a2)\n"),
    ("ret_hop_rebind_li", _L + _HOP + "b = h()\nb = []\na2[0] = 9\nprint(a2, b)\n"),
    # a function of the TYPED ABI answering what a function of the dynamic
    # ABI answers: its callers take the answer for the container itself,
    # so the copy is refused where they would see it apart from what it is
    # a copy of (ret_typed_abi_li below). A copy of a container the
    # function made itself and gave to nobody is the only one left after
    # the answer. (Wave 9: the first form of that check refused every
    # such answer - `function_returns_dynamic_instances` of
    # tests/test_wave7_inst_elem.py went red on it.)
    ("ret_typed_lit_li",
     _L + _ID + "def g() -> list[int]:\n    return idem([7])\nb = g()\nb[0] = 9\n"
     "print(b, a)\n"),
    ("ret_typed_two_calls_li",
     _L + _ID + "def g() -> list[int]:\n    return idem([7])\nb = g()\nc = g()\n"
     "c[0] = 9\nprint(b, c)\n"),
    ("ret_typed_local_li",
     _L + _ID + "def g() -> list[int]:\n    t = [7]\n    return idem(t)\n"
     "b = g()\nb.append(9)\nprint(b)\n"),
    ("ret_typed_via_li",
     _L + _ID + "def g() -> list[int]:\n    t = [7]\n    ys = idem(t)\n"
     "    return ys\nprint(g())\n"),
    ("ret_typed_viatyped_li",
     _L + _ID + "def g() -> list[int]:\n    t = [7]\n    ys: list[int] = idem(t)\n"
     "    return ys\nb = g()\nb[0] = 9\nprint(b)\n"),
    ("ret_typed_changed_inside_li",
     _L + _ID + "def g() -> list[int]:\n    t = [7]\n    ys = idem(t)\n"
     "    ys.append(9)\n    return ys\nprint(g())\n"),
    # the container the argument builds itself: a comprehension, a
    # slice, a concatenation
    ("ret_typed_comp_li",
     _L + _ID + "def g() -> list[int]:\n    return idem([x for x in a])\n"
     "b = g()\nb[0] = 9\nprint(b, a)\n"),
    ("ret_typed_slice_li",
     _L + _ID + "def g() -> list[int]:\n    return idem(a[:])\n"
     "b = g()\nb[0] = 9\nprint(b, a)\n"),
    ("ret_typed_concat_li",
     _L + _ID + "def g() -> list[int]:\n    return idem(a + [9])\nprint(g(), a)\n"),
    ("comp_typed_change_li",
     _L + _ID + "def h():\n    ys: list[int] = idem([x for x in a])\n    ys[0] = 9\n"
     "    print(ys, a)\nh()\n"),
    ("slice_typed_change_li",
     _L + _ID + "def h():\n    ys: list[int] = idem(a[:])\n    ys[0] = 9\n"
     "    print(ys, a)\nh()\n"),
]
del _L

ALL_SHAPES_SRC = (
    "a: list[int] = [1, 2]\na2: list[int] = [5, 6]\nb = a\nb[0] = 9\nc = b\nc[1] = 7\n"
    "d, e = a, a2\nb = a2\nb[1] = 3\n"
    "def f(xs: list[int]) -> int:\n    ys = xs\n    ys[0] = 5\n    return xs[0]\n"
    "def make() -> list[int]:\n    out: list[int] = [7, 8]\n    return out\n"
    "m = make()\nm[0] = 1\n"
    "print(a[0], a[1], b[0], b[1], d[1], e[0], f(a), m[0])\n")

# ---------------------------------------------------------------------------
# 2. Refusals: every copy the program can see, named
# ---------------------------------------------------------------------------
REFUSED = []
for _k in KINDS:
    # two kinds: dynamic, so the first binding was a copy - changed, then
    # the source read
    REFUSED.append((
        "none_init_" + _k,
        _head(_k) + "b = None\nb = a\n" + _change(_k, "b") + "\nprint(%s, %s)\n"
        % (_els(_k, "a"), _els(_k, "b")),
        ["assignment of 'a' (a typed %s) to the name 'b'" % KINDS[_k][4],
         "detached COPY"]))
    # a literal keeps the copy in its loop variable
    REFUSED.append((
        "for_change_" + _k,
        _head(_k) + "for b in [a]:\n    " + _change(_k, "b")
        + "\nprint(%s)\n" % _els(_k, "a"),
        ["keeping of 'a' (a typed %s) through the dynamic name 'b'" % KINDS[_k][4],
         "detached COPY"]))

_L = _head("li")
_G = "def get():\n    return a2\n"
_FLUSH = (
    "def flush(out: object, lit: list[str]) -> list[str]:\n"
    "    if len(lit) > 0:\n"
    '        out.append("x")\n'
    "        empty: list[str] = []\n"
    "        return empty\n"
    "    return lit\n\n"
)
REFUSED += [
    ("stale_read_li", _L + "b = None\nb = a\na[0] = 9\nprint(b[0], b[1])\n",
     ["to the name 'b'", "changes 'a' in place", "reads 'b'"]),
    ("rebind_after_li", _L + "b = a\nb[0] = 9\nb = 5\nprint(a[0], b)\n",
     ["to the name 'b'", "detached COPY"]),
    ("rebind_before_li", _L + "b = 5\nb = a\nb[0] = 9\nprint(a[0], b[1])\n",
     ["to the name 'b'", "detached COPY"]),
    ("escape_store_li",
     _L + "b = a\nxs = [b]\nb = 5\nxs[0][0] = 9\nprint(a[0])\n",
     # the keeping of the escaped typed alias is what the walk refuses
     # first: the same program, the same words on both planes
     ["keeping of 'a'", "through the dynamic name 'xs'", "detached COPY"]),
    ("fn_two_kinds_li",
     _L + "def f(xs: list[int]) -> int:\n    r = xs\n    r[0] = 3\n    r = 5\n"
          "    return xs[0]\nprint(f(a), a[1])\n",
     ["to the name 'r'", "detached COPY"]),
    ("field_changed_li",
     "class Box:\n    items: list[int]\n\nh = Box([1, 2])\nb = h.items\nb[0] = 9\n"
     "print(h.items[0], b[1])\n",
     ["the field 'items' of an instance", "to the name 'b'", "detached COPY"]),
    # kept by a dynamic container
    ("for_stale_li", _L + "for b in [a]:\n    a[0] = 9\n    print(b[0])\n",
     ["keeping of 'a'", "through the dynamic name 'b'"]),
    ("for_two_li", _L + "for b in [a, a2]:\n    b[0] = 9\nprint(a[0], a2[0])\n",
     ["keeping of 'a'", "through the dynamic name 'b'"]),
    # (the copy is kept by the comprehension's own name; the change
    # through an element of its result is one this walk cannot place)
    ("comp_change_li",
     _L + "bs = [b for b in [a]]\nbs[0][0] = 9\nprint(a[0], bs)\n",
     ["keeping of 'a'", "through the dynamic name 'b'"]),
    ("store_direct_li", _L + "xs = [a]\nxs[0][0] = 9\nprint(a[0])\n",
     ["keeping of 'a'", "through the dynamic name 'xs'"]),
    ("store_elem_li", _L + "xs = [a]\nx = xs[0]\nx[0] = 9\nprint(a[0])\n",
     ["keeping of 'a'", "through the dynamic name 'xs'"]),
    ("store_iter_li", _L + "xs = [a]\nfor x in xs:\n    x[0] = 9\nprint(a[0])\n",
     ["keeping of 'a'", "through the dynamic name 'xs'"]),
    ("store_two_hops_li",
     _L + "xs = [a]\nx = xs[0]\ny = x\ny[0] = 9\nprint(a[0])\n",
     ["keeping of 'a'", "through the dynamic name 'xs'"]),
    ("store_stale_li", _L + "xs = [a]\na[0] = 9\nprint(xs)\n",
     ["keeping of 'a'", "through the dynamic name 'xs'", "reads that copy"]),
    ("append_li", _L + "xs = []\nxs.append(a)\nxs[0][0] = 9\nprint(a[0])\n",
     ["keeping of 'a'", "through the dynamic name 'xs'"]),
    ("sub_store_li", _L + "xs = [a2]\nxs[0] = a\nxs[0][0] = 9\nprint(a[0])\n",
     ["keeping of 'a'", "through the dynamic name 'xs'"]),
    ("dict_store_dss",
     'a: dict[str, str] = {"k": "1"}\nd = {"x": a}\nd["x"]["k"] = "9"\nprint(a)\n',
     ["keeping of 'a' (a typed dict)", "through the dynamic name 'd'"]),
    ("callee_elem_li",
     _L + "def g(ws):\n    ws[0][0] = 9\nxs = [a]\ng(xs)\nprint(a[0])\n",
     ["keeping of 'a'", "through the dynamic name 'xs'"]),
    # the answer of a function of the dynamic ABI is a detached COPY of
    # the typed container it answers. Wave 9: refused where the program
    # sees the copy, at the call (these four used to pin the refusal at
    # the return - "return of 'a2' (a typed list) from the function
    # 'get'" - which also refused every caller that only reads the
    # answer, the self-hosted front end's `lit = fe_flush_text(items,
    # lit, ...)` included and the getters of
    # tests/test_rust_return_types.py)
    ("ret_module_li",
     _L + "def get():\n    return a2\nb = get()\nb[0] = 9\nprint(a2[0], b[1])\n",
     ["call of 'get'", "detached COPY of 'a2' (a typed list)",
      "bound to the name 'b'", "changes that copy in place and then reads 'a2'"]),
    ("ret_module_dsi",
     'd2: dict[str, int] = {"k": 5}\ndef get():\n    return d2\nb = get()\n'
     'b["k"] = 9\nprint(d2["k"], b["k"])\n',
     ["call of 'get'", "detached COPY of 'd2' (a typed dict)",
      "bound to the name 'b'", "changes that copy in place and then reads 'd2'"]),
    ("ret_copy_li",
     _L + "def f():\n    b = None\n    b = a\n    return b\nc = f()\n"
          "c[0] = 9\nprint(a[0])\n",
     ["call of 'f'", "detached COPY of 'a' (a typed list)",
      "bound to the name 'c'", "changes that copy in place and then reads 'a'"]),
    ("ret_field_li",
     "class Box:\n    items: list[int]\n\nh = Box([1, 2])\n"
     "def f(h2: Box):\n    return h2.items\nc = f(h)\nc[0] = 9\n"
     "print(h.items[0])\n",
     ["call of 'f'", "detached COPY of the field 'items' of an instance",
      "bound to the name 'c'", "changes that copy in place and then reads "
      "the field 'items' of an instance"]),
    # its source changed, the copy read
    ("ret_stale_li", _L + _G + "b = get()\na2[0] = 9\nprint(b[0], b[1])\n",
     ["call of 'get'", "detached COPY of 'a2' (a typed list)",
      "bound to the name 'b'", "changes 'a2' in place and then reads that copy"]),
    # changed in place at the call site, where nobody keeps it
    ("ret_call_site_store_li", _L + _G + "get()[0] = 9\nprint(a2[0])\n",
     ["call of 'get'", "detached COPY of 'a2' (a typed list)",
      "changes that copy in place at the call site"]),
    # kept by a dynamic container, changed through what keeps it
    ("ret_kept_changed_li",
     _L + _G + "xs = []\nxs.append(get())\nd = xs[0]\nd[0] = 9\nprint(a2[0])\n",
     ["call of 'get'", "detached COPY of 'a2' (a typed list)",
      "kept by the dynamic name 'xs'", "changes that copy in place and then reads 'a2'"]),
    # a function changes the copy and gives the change to nobody
    ("ret_fn_change_li",
     _L + _G + "def h():\n    d = get()\n    d[0] = 9\n    print(d)\nh()\nprint(a2[0])\n",
     ["function 'h'", "changes in place a detached COPY of 'a2' (a typed list)",
      "answer of the function 'get'", "gives the change to nobody"]),
    # the callee changed its copy before answering it
    ("ret_callee_changed_li",
     _L + _G + "def f():\n    d = get()\n    d[0] = 9\n    return d\nprint(f()[0], a2[0])\n",
     ["return of 'd' from the function 'f'", "detached COPY of the list 'a2'",
      "changed in place"]),
    # a function of the typed ABI must not answer such a copy
    ("ret_typed_abi_li",
     _L + "def f():\n    return a2\ndef g() -> list[int]:\n    return f()\nc = g()\n"
          "c[0] = 9\nprint(a2[0])\n",
     # wave 10: the answer of g's call is followed at each call site now
     # (the copy of a2 exists from g's return on) - the refusal names
     # the call of 'g' and the typed name 'c' that holds the copy
     ["call of 'g'", "detached COPY of 'a2' (a typed list)",
      "held by the typed name 'c'"]),
    # bound to a typed name: the copy is the name's object from there
    ("ret_typed_changed_li", _L + _G + "c: list[int] = get()\nc[0] = 9\nprint(a2[0])\n",
     ["call of 'get'", "detached COPY of 'a2' (a typed list)",
      "changes that copy in place and then reads 'a2'"]),
    ("ret_typed_alias_changed_li",
     _L + _G + "c: list[int] = get()\ny: list[int] = c\ny[0] = 9\nprint(a2[0])\n",
     ["call of 'get'", "detached COPY of 'a2' (a typed list)",
      "changes that copy in place and then reads 'a2'"]),
    # ... a copy of it is a copy of what IT is a copy of
    ("ret_copy_of_copy_li",
     _L + _G + "c: list[int] = get()\nb = None\nb = c\nb[0] = 9\nprint(a2[0])\n",
     ["assignment of 'c' (a typed list) to the name 'b'",
      "answer of the function 'get'", "detached COPY of 'a2' (a typed list)",
      "copy of that copy", "changes 'b' in place and then reads 'a2'"]),
    ("ret_copy_of_copy_stale_li",
     _L + _G + "c: list[int] = get()\nb = None\nb = c\na2[0] = 9\nprint(b[0])\n",
     ["assignment of 'c' (a typed list) to the name 'b'",
      "detached COPY of 'a2' (a typed list)", "changes 'a2' in place and then reads 'b'"]),
    ("ret_kept_typed_changed_li",
     _L + _G + "c: list[int] = get()\nxs = []\nxs.append(c)\nxs[0][0] = 9\nprint(a2[0])\n",
     ["keeping of 'c' (a typed list) through the dynamic name 'xs'",
      "detached COPY of 'a2' (a typed list)", "changes that copy in place and then reads 'a2'"]),
    ("ret_kept_typed_stale_li",
     _L + _G + "c: list[int] = get()\nxs = []\nxs.append(c)\na2[0] = 9\nprint(xs[0][0])\n",
     ["keeping of 'c' (a typed list) through the dynamic name 'xs'",
      "detached COPY of 'a2' (a typed list)", "changes 'a2' in place and then reads that copy"]),
    # a copy stored in a typed container field: whoever reaches the
    # instance would reach it (refused at the store)
    ("ret_typed_field_store_li",
     "class Box:\n    v: list[int]\n\n" + _L + _G
     + "c: list[int] = get()\nbox = Box(None)\nbox.v = c\nbox.v[0] = 9\nprint(a2[0])\n",
     ["storing of the answer of 'get'", "field 'v'", "detached COPY of 'a2' (a typed list)"]),
    # an append on the copy, then the source read
    ("ret_append_copy_read_src_li",
     _L + _G + "b = get()\nb.append(3)\nprint(b, len(a2))\n",
     ["call of 'get'", "detached COPY of 'a2' (a typed list)", "bound to the name 'b'",
      "changes that copy in place and then reads 'a2'"]),
    # a typed parameter of a function of the dynamic ABI is a copy too
    # (it has a parameter of the dynamic representation, whatever its
    # return annotation says): silent wrong answers before wave 9
    ("ret_typed_param_answer_li",
     "def f(t: list[int], o: object) -> list[int]:\n    return t\n" + _L
     + "d = f(a2, None)\nd[0] = 9\nprint(a2[0], d[0])\n",
     ["call of 'f'", "detached COPY of 'a2' (a typed list)",
      "held by the typed name 'd'", "changes that copy in place and then reads 'a2'"]),
    ("ret_typed_param_answer_stale_li",
     "def f(t: list[int], o: object) -> list[int]:\n    return t\n" + _L
     + "d = f(a2, None)\na2[0] = 9\nprint(d[0])\n",
     ["call of 'f'", "detached COPY of 'a2' (a typed list)",
      "held by the typed name 'd'", "changes 'a2' in place and then reads that copy"]),
    ("ret_field_answer_li",
     "class Box:\n    v: list[int]\n\n"
     "def f(t: list[int], o: object) -> list[int]:\n    return t\n"
     "c = Box([1, 2])\nd = f(c.v, None)\nd[0] = 9\nprint(c.v[0], d[0])\n",
     ["call of 'f'", "detached COPY", "typed container field of an instance",
      "changes that copy in place"]),
    # the callee hands the name's own list back - but a typed alias of
    # the name still reaches the list it was
    ("ret_flush_alias_li",
     _FLUSH + "items = []\ndef f() -> object:\n    lit: list[str] = []\n    b: list[str] = lit\n"
     "    lit = flush(items, lit)\n    lit.append(\"c\")\n    return b\nprint(f())\n",
     ["call of 'flush'", "detached COPY of 'lit' (a typed list)",
      "changes that copy in place and then reads 'lit'"]),
    # a function's own copy of a module-level container, changed and
    # dropped: the change would be lost (a silent wrong answer before
    # wave 9: nothing puts it back after the call, as a parameter's
    # copy-back does) - found by the probes of the answer tracking
    ("fn_local_copy_changed_dropped_li",
     _L + "def h():\n    b = None\n    b = a2\n    b[0] = 9\nh()\nprint(a2[0], a2[1])\n",
     ["function 'h'", "detached COPY of the list 'a2'", "gives the change to nobody"]),
    # a module-level copy a function changes
    ("live_copy_changed_in_fn_li",
     _L + "b = None\nb = a\ndef f():\n    b[0] = 9\nf()\nprint(a[0], b[1])\n",
     ["detached COPY"]),
    ("live_source_changed_in_fn_li",
     _L + "b = None\nb = a\ndef g():\n    a[0] = 9\ng()\nprint(a[0], b[1])\n",
     ["detached COPY"]),
    # an alias of a typed float list is a dynamic name (the aug's answer
    # cannot go back into a typed float list): changed before the aug
    # re-binds it, then the source read
    ("aug_change_lf",
     _head("lf") + "b = a\nb[0] = 9.5\nb += [3.5]\nprint(a[0], len(b))\n",
     ["assignment of 'a' (a typed list) to the name 'b'", "detached COPY"]),
]
del _L

# ---------------------------------------------------------------------------
# 3. Record classes (no constructor in CPython): the interpreter is the
#    reference. A typed field read into a dynamic name is a copy that is
#    only read here: compiled.
# ---------------------------------------------------------------------------
RECORD_CASES = [
    ("field_read_li",
     "class Box:\n    items: list[int]\n\nh = Box([1, 2])\nb = h.items\n"
     "print(b, h.items[0])\n"),
    ("field_read_ls",
     'class Box:\n    items: list[str]\n\nh = Box(["x", "y"])\nb = h.items\n'
     'print(b, h.items[1])\n'),
    ("field_read_dsi",
     'class Box:\n    items: dict[str, int]\n\nh = Box({"k": 1})\nb = h.items\n'
     'print(b, h.items["k"])\n'),
]

# ---------------------------------------------------------------------------
# A typed container kept by a function: what keeps it holds a copy that
# lives on after the call, beside the one the caller holds under its own
# name. The walk cannot follow it there, so the function is refused by
# name - whichever holder it chose, harmless or not.
# ---------------------------------------------------------------------------
_XS = "xs = []\n"
REFUSED += [
    ("cross_keep_param_li",
     _XS + "def keep(a: list[int]) -> None:\n    xs.append(a)\n"
           "a: list[int] = [1, 2]\nkeep(a)\na.append(9)\nprint(len(xs[0]))\n",
     ["function 'keep'", "its parameter 'a'", "dynamic name 'xs'",
      "detached COPY"]),
    ("cross_keep_param_copy_changed_li",
     _XS + "def keep(a: list[int]) -> None:\n    xs.append(a)\n"
           "a: list[int] = [1, 2]\nkeep(a)\nxs[0].append(9)\nprint(len(a))\n",
     ["function 'keep'", "its parameter 'a'", "dynamic name 'xs'"]),
    ("cross_keep_param_dict_li",
     "d = {}\ndef keep(k: str, a: list[int]) -> None:\n    d[k] = a\n"
     "a: list[int] = [1, 2]\nkeep(\"k\", a)\na.append(9)\nprint(len(d[\"k\"]))\n",
     ["function 'keep'", "its parameter 'a'", "dynamic name 'd'"]),
    ("cross_keep_module_name_li",
     _XS + "a: list[int] = [1, 2]\ndef keep() -> None:\n    xs.append(a)\n"
           "keep()\na.append(9)\nprint(len(xs[0]))\n",
     ["function 'keep'", "the module-level name 'a'", "dynamic name 'xs'"]),
    ("cross_keep_local_container_li",
     "def keep(a: list[int]) -> list:\n    ys = []\n    ys.append(a)\n"
     "    return ys\na: list[int] = [1, 2]\nb = keep(a)\nb[0].append(9)\n"
     "print(len(a))\n",
     ["function 'keep'", "its parameter 'a'", "dynamic name 'ys'"]),
    ("cross_keep_param_readonly_li",
     _XS + "def keep(a: list[int]) -> None:\n    xs.append(a)\n"
           "a: list[int] = [1, 2]\nkeep(a)\nprint(len(xs[0]), len(a))\n",
     ["function 'keep'", "its parameter 'a'", "dynamic name 'xs'"]),
    ("cross_keep_loop_target_li",
     "def f(a: list[int]) -> None:\n    for b in [a]:\n        b[0] = 9\n"
     "    print(a[0])\na: list[int] = [1, 2]\nf(a)\n",
     ["function 'f'", "its parameter 'a'", "dynamic name 'b'"]),
    ("cross_keep_nested_li",
     _XS + "def inner(b: list[int]) -> None:\n    xs.append(b)\n"
           "def outer(a: list[int]) -> None:\n    inner(a)\n    a.append(9)\n"
           "    print(len(xs[0]))\na: list[int] = [1, 2]\nouter(a)\n",
     ["function 'inner'", "its parameter 'b'", "dynamic name 'xs'"]),
    # an instance field
    ("cross_keep_field_li",
     "class Box:\n    f: list\n\n    def set(self, a: list[int]) -> None:\n"
     "        self.f = a\n\nc = Box(None)\na: list[int] = [1, 2]\nc.set(a)\n"
     "c.f.append(9)\nprint(len(a))\n",
     ["function 'Box__set'", "its parameter 'a'",
      "the field 'f' of the dynamic name 'self'"]),
    # an instance the function makes
    ("cross_keep_ctor_li",
     "class Box:\n    f: list\n\ndef keep(a: list[int]) -> Box:\n    return Box(a)\n"
     "a: list[int] = [1, 2]\nc = keep(a)\nc.f.append(9)\nprint(len(a))\n",
     ["function 'keep'", "its parameter 'a'", "in an instance it makes"]),
    # the module's own constructor call: followed by name, seen
    ("module_ctor_keep_li",
     "class Box:\n    f: list\n\na: list[int] = [1, 2]\nc = Box(a)\n"
     "c.f.append(9)\nprint(len(a))\n",
     ["keeping of 'a'", "through the dynamic name 'c'"]),
    # the function's own container, kept in a field of the instance and
    # changed through it
    ("own_kept_field_changed_li",
     "class Box:\n    f: list\n\n    def set(self) -> None:\n"
     "        a: list[int] = [1, 2]\n        self.f = a\n        self.f.append(9)\n"
     "        print(len(a))\n\nc = Box(None)\nc.set()\n",
     ["keeping of 'a'", "through the dynamic name 'self'"]),
    # ... and answered by the typed ABI beside the copy the field keeps
    ("own_kept_and_answered_li",
     "class Box:\n    f: list\n\n    def set(self) -> list[int]:\n"
     "        a: list[int] = [1, 2]\n        self.f = a\n        return a\n"
     "\nc = Box(None)\nb = c.set()\nc.f.append(9)\nprint(len(b))\n",
     ["return of 'a'", "answers the list itself", "detached COPY"]),
    # a typed container FIELD stored in a dynamic container: a copy the
    # check has no name to follow
    ("field_store_direct_li",
     "class Box:\n    v: list[int]\n\nc = Box([1, 2])\nxs = []\nxs.append(c.v)\n"
     "c.v.append(9)\nprint(len(xs[0]))\n",
     ["storing of the field 'v' of 'c'", "dynamic name 'xs'", "detached COPY"]),
    ("field_store_direct_fn_li",
     "class Box:\n    v: list[int]\n\ndef f(c: Box) -> None:\n    xs = []\n"
     "    xs.append(c.v)\n    c.v.append(9)\n    print(len(xs[0]))\n"
     "\nb = Box([1, 2])\nf(b)\n",
     ["storing of the field 'v' of 'c'", "dynamic name 'xs'"]),
    # an instance a function answers (the class comes from the
    # signature inference's record)
    ("field_store_factory_li",
     "class Box:\n    v: list[int]\n\ndef make() -> Box:\n    return Box([1, 2])\n"
     "xs = []\nc = make()\nxs.append(c.v)\nc.v.append(9)\nprint(len(xs[0]))\n",
     ["storing of the field 'v' of 'c'", "dynamic name 'xs'"]),
    # ... into a field of the dynamic representation of an instance the
    # scope makes
    ("field_store_ctor_dynamic_li",
     "class Box:\n    v: list[int]\n\nclass Holder:\n    f: list\n\n"
     "a = Box([1, 2])\nh = Holder(a.v)\na.v.append(9)\nprint(len(h.f))\n",
     ["storing of the field 'v' of 'a'", "in an instance it makes"]),
    # a name of the typed kind bound from a field, kept in a function
    ("field_alias_kept_fn_li",
     "class Box:\n    v: list[int]\n\ndef f(c: Box) -> None:\n    t = c.v\n"
     "    out = []\n    out.append(t)\n    c.v.append(9)\n"
     "    print(len(out[0]))\n\nb = Box([1, 2])\nf(b)\n",
     ["function 'f'", "a typed container field of an instance",
      "dynamic name 'out'"]),
]

# ---------------------------------------------------------------------------
# Typed container FIELDS: a typed container goes into a typed field as it
# is (one object), a method of the typed ABI answers the field itself, and
# the name bound to that answer shares it. (Record classes: the reference
# is the interpreter.)
# ---------------------------------------------------------------------------
REFUSED += [
    # the typed hop (wave 9): the copy a dynamic-ABI function answers of
    # what a typed-ABI function answers - changed, then its source read;
    # the source changed, then the copy read; through one more function
    ("ret_hop_changed_li",
     _head("li") + _HOP + "b = h()\nb[0] = 9\nprint(a2[0], b[0])\n",
     ["call of 'h'", "detached COPY of 'a2' (a typed list)", "bound to the name 'b'",
      "changes that copy in place and then reads 'a2'"]),
    ("ret_hop_stale_li",
     _head("li") + _HOP + "b = h()\na2[0] = 9\nprint(b[0])\n",
     ["call of 'h'", "detached COPY of 'a2' (a typed list)", "bound to the name 'b'",
      "changes 'a2' in place and then reads that copy"]),
    ("ret_hop_forward_li",
     _head("li") + _HOP + "def h2() -> object:\n    return h()\nb = h2()\nb[0] = 9\n"
     "print(a2[0], b[0])\n",
     ["call of 'h2'", "detached COPY of 'a2' (a typed list)", "bound to the name 'b'",
      "changes that copy in place and then reads 'a2'"]),
    ("ret_hop_fn_changed_li",
     _head("li") + _HOP + "def k():\n    b = h()\n    b[0] = 9\n    print(b)\nk()\n"
     "print(a2)\n",
     ["changes in place a detached COPY of 'a2' (a typed list)",
      "the answer of the function 'h'", "gives the change to nobody"]),
    ("ret_hop_fn_changed_read_li",
     _head("li") + _HOP + "def k():\n    b = h()\n    b[0] = 9\n    print(b, a2[0])\nk()\n",
     ["call of 'h'", "detached COPY of 'a2' (a typed list)", "bound to the name 'b'",
      "changes that copy in place and then reads 'a2'"]),
    # a method's typed field: of a dynamic-ABI method directly, or of a
    # typed-ABI method through a dynamic-ABI function (`return self.v` of
    # the callee is the receiver's field at the call - dropped before)
    ("ret_method_field_changed",
     "class Box:\n    v: list[int]\n\n"
     "    def get(self, o: object) -> object:\n        return self.v\n"
     "box = Box([1, 2])\nb = box.get(None)\nb[0] = 9\nprint(box.v[0], b[0])\n",
     ["call of 'get'", "detached COPY of the field 'v' of an instance (a typed list)",
      "bound to the name 'b'",
      "changes that copy in place and then reads the field 'v' of an instance"]),
    ("ret_hop_method_field_changed",
     "class Box:\n    v: list[int]\n\n"
     "    def get_v(self) -> list[int]:\n        return self.v\n\n"
     "def h(c: Box) -> object:\n    return c.get_v()\n"
     "box = Box([1, 2])\nb = h(box)\nb[0] = 9\nprint(box.v[0], b[0])\n",
     ["call of 'h'", "detached COPY of the field 'v' of an instance (a typed list)",
      "bound to the name 'b'",
      "changes that copy in place and then reads the field 'v' of an instance"]),
]

RECORD_CASES += [
    # a method's typed field answered and only read: of a dynamic-ABI
    # method, and of a typed-ABI method through a dynamic-ABI function
    ("ret_method_field_read",
     "class Box:\n    v: list[int]\n\n"
     "    def get(self, o: object) -> object:\n        return self.v\n"
     "box = Box([1, 2])\nb = box.get(None)\nprint(b, box.v)\n"),
    ("ret_hop_method_field_read",
     "class Box:\n    v: list[int]\n\n"
     "    def get_v(self) -> list[int]:\n        return self.v\n\n"
     "def h(c: Box) -> object:\n    return c.get_v()\n"
     "box = Box([1, 2])\nb = h(box)\nprint(b, box.v)\n"),
    ("typed_field_param_alias",
     "class Box:\n    v: list[int]\n\n    def set(self, a: list[int]) -> None:\n"
     "        self.v = a\n\n\nc = Box([5, 6])\na: list[int] = [1, 2]\nc.set(a)\n"
     "c.v.append(9)\nprint(len(a), c.v[2])\n"),
    ("typed_field_own_local",
     "class Box:\n    v: list[int]\n\n    def set(self) -> None:\n"
     "        a: list[int] = [1, 2]\n        self.v = a\n        self.v.append(9)\n"
     "        print(len(a))\n\n\nc = Box([5, 6])\nc.set()\n"),
    ("ctor_typed_field_alias",
     "class Box:\n    v: list[int]\n\n\na: list[int] = [1, 2]\nc = Box(a)\n"
     "c.v.append(9)\nprint(len(a), c.v[0])\n"),
    ("getter_answer_is_shared",
     "class Box:\n    v: list[int]\n\n    def get(self) -> list[int]:\n"
     "        return self.v\n\n\nc = Box([1, 2])\nb = c.get()\nb[0] = 9\n"
     "print(c.v[0], len(b))\n"),
    ("getter_answer_sees_the_field",
     "class Box:\n    v: list[int]\n\n    def get(self) -> list[int]:\n"
     "        return self.v\n\n\nc = Box([1, 2])\nb = c.get()\nc.v.append(9)\n"
     "print(len(b), b[2])\n"),
    ("getter_answer_readonly",
     "class Box:\n    v: list[int]\n\n    def get(self) -> list[int]:\n"
     "        return self.v\n\n\nc = Box([1, 2])\nb = c.get()\n"
     "print(b[0], len(b))\n"),
    # a typed container field handed to a constructor field of its own
    # kind (the self-hosted converter's `Gen(..., g.lits, ...)`)
    ("ctor_typed_field_from_field",
     "class Box:\n    v: list[int]\n\n    def get(self) -> list[int]:\n"
     "        return self.v\n\na = Box([1, 2])\nb = Box(a.v)\n"
     "a.v.append(9)\nprint(len(b.v), b.get()[2])\n"),
]

# ---------------------------------------------------------------------------
# `b += [x]` after the alias. The aug re-binds a list on every Silu
# plane, the reference interpreter included (a language decision - the
# MATCH_INTERPRETER cases of tests/test_semantics_vs_cpython.py), so the
# interpreter is the reference here, and CPython's answer is not.
# ---------------------------------------------------------------------------
AUG_AFTER_ALIAS = [
    ("aug_li", _head("li") + "b = a\nb += [5]\nprint(len(a), len(b))\n"),
    ("aug_ls", _head("ls") + 'b = a\nb += ["z"]\nprint(len(a), len(b))\n'),
    ("aug_lf", _head("lf") + "b = a\nb += [3.5]\nprint(len(a), len(b))\n"),
    ("aug_then_change_li",
     _head("li") + "b = a\nb += [5]\nb[0] = 9\nprint(a[0], len(b))\n"),
    ("aug_fn_lf",
     _head("lf") + "def f() -> int:\n    b = a\n    b += [3.5]\n"
                   "    return len(a) * 10 + len(b)\nprint(f())\n"),
    # the same of the copy a call answered (wave 9: the aug re-binds the
    # name, whatever it held; the copy is nobody's from there)
    ("aug_answer_li", _head("li") + _G + "b = get()\nb += [9]\nprint(b[0], b[2], a2[0], len(a2))\n"),
    ("aug_answer_fn_li",
     _head("li") + _G + "def f():\n    d = get()\n    d += [9]\n    return d\n"
               "print(f()[0], f()[2], a2[0], len(a2))\n"),
    ("aug_answer_typed_li",
     _head("li") + _G + "c: list[int] = get()\nc += [9]\nprint(c[0], c[2], a2[0], len(a2))\n"),
]

# ---------------------------------------------------------------------------
# Real ASan on both planes: the aliases share one object and the
# function's own container outlives the call
# ---------------------------------------------------------------------------
ASAN_IDS = (
    ["alias_" + k for k in KINDS] + ["realias_" + k for k in KINDS]
    + ["store_read_" + k for k in KINDS]
    + ["chain_li", "tuple_li", "two_aliases_li", "fn_local_li", "fn_realias_li",
       "fn_answer_li", "fn_answer_ls", "comp_read_li", "ret_own_li", "ret_split_ls",
       "module_copy_read_fn_li", "none_init_read_li", "store_ok_unrelated_li",
       "module_copy_unrelated_fn_li", "aug_change_li", "aug_change_ls",
       "ret_answer_print_li", "ret_answer_read_li", "ret_answer_flush_li",
       "ret_hop_read_li", "ret_hop_changed_read_copy_li"])
ASAN_CASES = [c for c in MATCH_CPYTHON if c[0] in ASAN_IDS]
assert sorted(c[0] for c in ASAN_CASES) == sorted(ASAN_IDS), [
    c[0] for c in ASAN_CASES]

# the programs the Rust oracle can read (they print elements: it cannot
# print a typed container by name, call a function with a typed dict
# parameter, or compile an annotated list literal inside a function)
ORACLE_BYTE_IDS = (
    ["alias_" + k for k in KINDS] + ["readonly_" + k for k in KINDS]
    + ["realias_" + k for k in KINDS]
    + ["for_read_li", "for_read_dii", "fn_local_li"]
    # the answer of a function of the dynamic ABI, only read (wave 9)
    + ["ret_answer_print_li", "ret_answer_print_dsi", "ret_answer_chain_li"]
    # a loop over an answer that only reads it, the answer's element read
    # at the call, the module's copy of an answer read by a function,
    # and a module name a function reads that a call bound first
    + ["ret_answer_elem_li", "ret_answer_loop_read_li", "ret_answer_loop_dsi",
       "ret_answer_module_read_fn_dsi", "late_call_binds_module_name"])

# (id, source, what the oracle says) of the refusals the oracle can
# reach: the programs print elements. `None` where its own alphabet
# stops it earlier (the words it stops with).
ORACLE_REFUSED = [
    ("o_none_init_li",
     _head("li") + "b = None\nb = a\nb[0] = 9\nprint(a[0], b[1])\n",
     ["assignment of 'a' (a typed list) to the name 'b'", "detached COPY"]),
    ("o_none_init_dss",
     _head("dss") + "b = None\nb = a\nb[\"k\"] = \"9\"\nprint(a[\"k\"], b[\"m\"])\n",
     ["assignment of 'a' (a typed dict) to the name 'b'", "detached COPY"]),
    ("o_rebind_after_li",
     _head("li") + "b = a\nb[0] = 9\nb = 5\nprint(a[0], b)\n",
     ["'b' is assigned a value of another kind as well", "detached COPY"]),
    ("o_for_change_li",
     _head("li") + "for b in [a]:\n    b[0] = 9\nprint(a[0], a[1])\n",
     ["detached COPY of the typed list 'a'", "read of 'a'"]),
    ("o_for_change_dsi",
     _head("dsi") + "for b in [a]:\n    b[\"k\"] = 9\nprint(a[\"k\"], len(b))\n",
     ["detached COPY of the typed dict 'a'", "read of 'a'"]),
    ("o_for_stale_li",
     _head("li") + "for b in [a]:\n    a[0] = 9\n    print(b[0])\n",
     ["detached COPY of the typed list 'a'", "read of 'b'"]),
    ("o_store_stale_li",
     _head("li") + "xs = [a]\na[0] = 9\nprint(xs[0][0], xs[0][1])\n",
     ["detached COPY of the typed list 'a'", "read of 'xs'"]),
    ("o_store_elem_li",
     _head("li") + "xs = [a]\nx = xs[0]\nx[0] = 9\nprint(a[0], a[1])\n",
     ["detached COPY of the typed list 'a'", "read of 'a'"]),
    # the answer of a function of the dynamic ABI (wave 9): followed by
    # the names of the copy and of its source, as every copy
    ("o_ret_module_li",
     _head("li") + "def get():\n    return a2\nb = get()\nb[0] = 9\n"
     "print(a2[0], b[1])\n",
     ["detached COPY of the typed list 'a2'", "read of 'a2'"]),
    ("o_ret_stale_li",
     _head("li") + "def get():\n    return a2\nb = get()\na2[0] = 9\nprint(b[0], b[1])\n",
     ["detached COPY of the typed list 'a2'", "read of 'b'"]),
    ("o_ret_call_site_store_li",
     _head("li") + "def get():\n    return a2\nget()[0] = 9\nprint(a2[0], a2[1])\n",
     ["store through the answer of 'get'", "detached COPY"]),
    ("o_ret_fn_change_li",
     _head("li") + "def get():\n    return a2\n"
     "def h():\n    d = get()\n    d[0] = 9\n    print(d[0])\nh()\nprint(a2[0])\n",
     ["function 'h'", "detached COPY of the typed list 'a2'",
      "gives the change to nobody"]),
    ("o_ret_typed_param_answer_li",
     "def f(t: list[int], o: object) -> list[int]:\n    return t\n" + _head("li")
     + "d = f(a2, None)\nd[0] = 9\nprint(a2[0], d[0])\n",
     ["detached COPY of the typed list 'a2'", "read of 'a2'"]),
    ("o_ret_typed_param_answer_stale_li",
     "def f(t: list[int], o: object) -> list[int]:\n    return t\n" + _head("li")
     + "d = f(a2, None)\na2[0] = 9\nprint(d[0])\n",
     ["detached COPY of the typed list 'a2'", "read of 'd'"]),
    # a typed container field given to a typed parameter: a copy this
    # oracle cannot place
    ("o_ret_field_answer_li",
     "class Box:\n    v: list[int]\n\n"
     "def f(t: list[int], o: object) -> list[int]:\n    return t\n"
     "c = Box([1, 2])\nd = f(c.v, None)\nd[0] = 9\nprint(c.v[0], d[0])\n",
     ["binding of the answer of 'f'", "detached COPY"]),
    # the callee hands the name's own list back while a typed alias of
    # the name still reaches the list it was
    ("o_ret_flush_alias_li",
     _FLUSH + "items = []\ndef f() -> object:\n    lit: list[str] = []\n    b: list[str] = lit\n"
     "    lit = flush(items, lit)\n    lit.append(\"c\")\n    return b\nprint(f())\n",
     ["typed container name 'lit'", "a typed alias of the name"]),
    ("o_field_changed_li",
     "class Box:\n    items: list[int]\n\nh = Box([1, 2])\nb = h.items\nb[0] = 9\n"
     "print(h.items[0], b[1])\n",
     ["the field 'items' of an instance", "detached COPY"]),
    # the typed hop (wave 9): what a typed-ABI function answers, returned
    # by a dynamic-ABI function - a detached copy of it
    ("o_ret_hop_changed_li",
     _head("li") + "a2: list[int] = [5, 6]\n" + _HOP
     + "b = h()\nb[0] = 9\nprint(a2[0], b[0])\n",
     ["detached COPY of the typed list 'a2'", "read of 'a2'"]),
    # oracle cannot place
    ("o_ret_hop_method_field_changed",
     "class Box:\n    v: list[int]\n\n"
     "    def get_v(self) -> list[int]:\n        return self.v\n\n"
     "def h(c: Box) -> object:\n    return c.get_v()\n"
     "box = Box([1, 2])\nb = h(box)\nb[0] = 9\nprint(box.v[0], b[0])\n",
     ["binding of the answer of 'h'", "detached COPY"]),
    ("o_live_copy_changed_in_fn_li",
     _head("li") + "b = None\nb = a\ndef f():\n    b[0] = 9\nf()\n"
     "print(a[0], b[1])\n",
     ["assignment of 'a' (a typed list) to the name 'b'", "detached COPY"]),
    # its own alphabet: a store into an element of a dynamic container
    ("o_store_direct_li",
     _head("li") + "xs = [a]\nxs[0][0] = 9\nprint(a[0], a[1])\n",
     None),
    ("o_append_li",
     _head("li") + "xs = []\nxs.append(a)\nxs[0][0] = 9\nprint(a[0])\n",
     None),
    # a function keeps a typed container somebody else reaches as well
    ("o_cross_keep_param_li",
     "xs = []\ndef keep(a: list[int]) -> None:\n    xs.append(a)\n"
     "a: list[int] = [1, 2]\nkeep(a)\na.append(9)\nprint(len(xs[0]))\n",
     ["cannot convert the function 'keep'", "its parameter 'a'",
      "the dynamic name 'xs'", "detached COPY"]),
    ("o_cross_keep_module_name_li",
     "xs = []\na: list[int] = [1, 2]\ndef keep() -> None:\n    xs.append(a)\n"
     "keep()\na.append(9)\nprint(len(xs[0]))\n",
     ["cannot convert the function 'keep'", "the module-level name 'a'",
      "the dynamic name 'xs'"]),
    ("o_cross_keep_ctor_li",
     "class Box:\n    f: list\n\na: list[int] = [1, 2]\nc = Box(a)\n"
     "c.f.append(9)\nprint(len(a))\n",
     ["constructor call of 'Box'", "its argument 'a'", "the field 'f'",
      "detached COPY"]),
    # a typed container field stored in a dynamic container
    ("o_field_store_direct_li",
     "class Box:\n    v: list[int]\n\nc = Box([1, 2])\nxs = []\nxs.append(c.v)\n"
     "c.v.append(9)\nprint(len(xs[0]))\n",
     ["storing of the field 'v' of 'c'", "detached COPY"]),
]

# (id, source, what the oracle says) of the shapes the Python planes
# compile right and the oracle refused to miscompile: a method called on
# a typed container field, a loop over one. Its method dispatch read
# such a field as a str field (`AttributeError: 'str' object has no
# attribute 'append'`, a loop that ran zero times) - wrong bytes older
# than this work, met by the detached-alias probes. Reference: the
# interpreter (record classes).
ORACLE_MISREAD = [
    ("o_typed_field_method_li",
     "class Box:\n    v: list[int]\n\nc = Box([5, 6])\nc.v.append(7)\n"
     "print(c.v[2])\n",
     ["call of the method 'append' on the field 'v' of 'c'"]),
    ("o_typed_field_method_self_li",
     "class Box:\n    v: list[int]\n\n    def push(self, x: int) -> int:\n"
     "        self.v.append(x)\n        return self.v[2]\n\n"
     "c = Box([5, 6])\nprint(c.push(7))\n",
     ["call of the method 'append' on the field 'v' of 'self'"]),
    ("o_typed_field_loop_li",
     "class Box:\n    v: list[int]\n\nc = Box([5, 6])\nfor x in c.v:\n"
     "    print(x)\n",
     ["loop over the field 'v' of 'c'"]),
]

_SSA = r'%("?\.\d+"?)'
_LINE_MARKER_RE = re.compile(r'^store i64 \d+, i64\* @"__silu_line"$')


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


def _words(message):
    """A plane's refusal without its lead (`Error building <path>: `,
    the exception class the self-hosted plane prints)."""
    message = re.sub(r"^Error building \S+: ", "", message)
    return refusal_words(re.sub(r"^[A-Za-z]+Error: ", "", message))


@pytest.fixture(scope="module")
def plain_results():
    """CPython, the reference interpreter and both compiled planes for
    every program."""
    sem._ensure_siluc1()
    jobs = {}
    for group, cases in (("ok", MATCH_CPYTHON), ("refused", REFUSED),
                         ("record", RECORD_CASES), ("aug", AUG_AFTER_ALIAS)):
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
def test_every_shape_in_one_module(plain_results, plane):
    res = plain_results[("ok", "all_shapes")]
    assert res["cpy"][0] == 0
    assert res[plane] == (0, res["cpy"][1]), (
        f"[{plane}]: {res[plane]!r} != CPython {(0, res['cpy'][1])!r}")


@pytest.mark.parametrize("cid,src,fragments", REFUSED, ids=[c[0] for c in REFUSED])
@pytest.mark.parametrize("plane", PLANES)
def test_a_detached_copy_the_program_sees_is_refused(
        plain_results, cid, src, fragments, plane):
    """CPython runs the program (it is valid Python; a record class has
    no constructor there); each plane refuses it before emitting
    anything and says why, naming the names."""
    res = plain_results[("refused", cid)]
    if "class " not in src:
        assert res["cpy"][0] == 0, f"{cid}: expected a program CPython runs"
    rc, message = res[plane]
    assert rc is None, (
        f"{cid} [{plane}]: the program was compiled and answered {message!r}")
    for fragment in fragments:
        assert fragment in message, f"{cid} [{plane}]: {fragment!r} not in {message!r}"
    for name in re.findall(r"'([A-Za-z_][A-Za-z_0-9]*)'", " ".join(fragments)):
        assert "'" + name + "'" in message, (cid, plane, name, message)


def test_both_planes_refuse_in_the_same_words(plain_results):
    for cid, _src, _fragments in REFUSED:
        python = _words(plain_results[("refused", cid)]["python"][1])
        twin = _words(plain_results[("refused", cid)]["selfhosted"][1])
        assert twin == python, (cid, python, twin)


@pytest.mark.parametrize("cid,src", RECORD_CASES, ids=[c[0] for c in RECORD_CASES])
@pytest.mark.parametrize("plane", PLANES)
def test_record_class_shapes_match_the_interpreter(plain_results, cid, src, plane):
    res = plain_results[("record", cid)]
    i_rc, i_out = res["interp"]
    assert i_rc == 0, f"{cid}: the reference interpreter failed"
    assert res[plane] == (0, i_out), (
        f"{cid} [{plane}]: {res[plane]!r} != interpreter {(0, i_out)!r}")


@pytest.mark.parametrize("cid,src", AUG_AFTER_ALIAS,
                         ids=[c[0] for c in AUG_AFTER_ALIAS])
@pytest.mark.parametrize("plane", PLANES)
def test_an_aug_after_the_alias_answers_as_the_interpreter(
        plain_results, cid, src, plane):
    """The alias is compiled across the aug (it used to be refused for a
    typed float list: `cannot unbox into rawlist_f64`) and answers what
    the reference interpreter answers."""
    res = plain_results[("aug", cid)]
    i_rc, i_out = res["interp"]
    assert i_rc == 0, f"{cid}: the reference interpreter failed"
    assert res[plane] == (0, i_out), (
        f"{cid} [{plane}]: {res[plane]!r} != interpreter {(0, i_out)!r}")


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_an_alias_takes_the_rules_of_its_kind(plane):
    """`b += [5]` on a name of the typed str list - the alias of one, or
    one annotated: the same loud failure on both planes (the aug's
    answer holds an int), where the alias used to be a dynamic copy that
    took the int."""
    alias = _head("ls") + "b = a\nb += [5]\nprint(b)\n"
    annotated = 'b: list[str] = ["x", "y"]\nb += [5]\nprint(b)\n'
    answers = []
    for src in (alias, annotated):
        with tempfile.TemporaryDirectory() as td:
            binary = ap.build_plain(ap.plane_ll(plane, src.encode("utf-8")), td)
            r = subprocess.run([binary], capture_output=True, text=True,
                               timeout=60)
        # a panic of the compiled planes prints its text on stdout
        answers.append((r.returncode, re.sub(r" \(line \d+\)", "", r.stdout),
                        r.stderr))
    assert answers[0][0] != 0 and "TypeError: expected str" in answers[0][1], (
        plane, answers[0])
    assert answers[0] == answers[1], (plane, answers)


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
def test_the_aliases_are_asan_clean(asan_built, plain_results, cid, src, plane):
    """One object behind two names, and a function's own container
    outliving its call, under the real sanitizer: no report, the plain
    binary's answer, CPython's output."""
    _work, asan_bin, plain_bin = asan_built[(cid, plane)]
    c_rc, c_out = plain_results[("ok", cid)]["cpy"]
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


# ---------------------------------------------------------------------------
# Structure of the emitted code
# ---------------------------------------------------------------------------
_ALIAS_LOAD = re.compile(r'^(%(".+")) = load i8\*, i8\*\* @"a"$')
_BOX = re.compile(r'call \{i32, i8\*\}\* @"(rawlist_to_pylist[a-z_0-9]*|rawdict_to_pydict[a-z_0-9]*|pylist_to_rawlist[a-z_0-9]*|rawdict_[a-z_]*from_pydict[a-z_]*)\(')


def _alias_store(lines, source, target):
    """`load i8*, i8** @source` at once followed by `store i8* <it>, i8** @target`."""
    for i, ln in enumerate(lines[:-1]):
        m = _ALIAS_LOAD.match(ln)
        if m and lines[i + 1] == 'store i8* %s, i8** @"%s"' % (m.group(1), target):
            return True
    return False


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
@pytest.mark.parametrize("kind", list(KINDS))
def test_an_alias_is_one_pointer_not_a_box(plane, kind):
    """`b = a` is a load and a store of the container's pointer: no
    conversion into the dynamic representation, and `b` is a global of
    the typed representation (`i8* null`), not a pyobj box."""
    src = _head(kind) + "b = a\nprint(%s, len(b))\n" % _els(kind, "b")
    ll = ap.plane_ll(plane, src.encode("utf-8"))
    lines = _main_lines(ll)
    assert _alias_store(lines, "a", "b"), (plane, kind, lines)
    assert not [ln for ln in lines if _BOX.search(ln)], (plane, kind, lines)
    assert '\n@"b" = global i8* null\n' in ll, (plane, kind)
    assert '\n@"b" = global {i32, i8*}* null\n' not in ll, (plane, kind)


def test_an_alias_in_a_function_is_a_load_and_a_store_of_the_parameter():
    src = ("def f(xs: list[int]) -> int:\n    ys = xs\n    return ys[0] + len(ys)\n"
           "print(f([3, 4]))\n")
    for plane in ap.PLANE_NAMES:
        body = _function_text(ap.plane_ll(plane, src.encode("utf-8")), "f")
        lines = [ln.strip() for ln in body.split("\n") if ln.strip()]
        load_xs = re.compile(r'^(%("\.\d+")) = load i8\*, i8\*\* %"xs"$')
        loads = [i for i, ln in enumerate(lines) if load_xs.match(ln)]
        assert len(loads) == 1, (plane, lines)
        i = loads[0]
        expected = "store i8* " + load_xs.match(lines[i]).group(1) + ', i8** %"ys"'
        assert lines[i + 1] == expected, (plane, lines)
        assert not [ln for ln in lines if _BOX.search(ln)], (plane, lines)


def test_both_planes_emit_the_same_bytes_for_the_changed_shapes():
    src = ALL_SHAPES_SRC.encode("utf-8")
    conv = _host_independent(ap.plane_ll("conv", src))
    pyll = _host_independent(ap.plane_ll("pyll", src))
    assert conv.rstrip("\n") == pyll.rstrip("\n")


# ---------------------------------------------------------------------------
# The Rust oracle
# ---------------------------------------------------------------------------
def _oracle():
    """silu-conv, or None when it is not built."""
    rust = os.path.join(REPO, "reference", "rust", "target", "debug",
                        "silu-conv")
    return rust if os.path.exists(rust) else None


def _snapshot():
    with open(os.path.join(REPO, "reference", "rust", "const_prefix.ll"),
              encoding="utf-8") as h:
        return _host_independent(h.read()) + "\n"


def _oracle_words(src, tmp_path):
    """silu-conv's exit code and its last line without the plane's prefix."""
    path = tmp_path / "p.si"
    path.write_text(src, encoding="utf-8")
    r = subprocess.run([_oracle(), str(path)], capture_output=True,
                       text=True, cwd=REPO, timeout=600)
    assert r.stdout == "", r.stdout[:200]
    return r.returncode, r.stderr.rstrip("\n").split("\n")[-1].replace(
        "silu-conv: unsupported in R2 milestone: ", "", 1)


def test_the_late_name_walk_names_the_builtins_it_knows():
    """`_BUILTIN_CALLEES` is the nested-hoist builtin list: a builtin the
    walk forgot would be taken for a value of unknown provenance, and
    every module function calling it would count as reading the module's
    late names (over-refusal, never a wrong byte)."""
    from silu.nested_hoist import _BUILTIN_NAMES
    from silu.typed_codegen import _BUILTIN_CALLEES
    assert sorted(_BUILTIN_CALLEES) == sorted(_BUILTIN_NAMES)


def test_the_rust_oracle_refuses_a_late_module_read_it_cannot_lower(tmp_path):
    """A function that reads a module name the module binds only after
    it is called: CPython raises NameError at the call. The Python planes
    lower it as a run-time flag (compiled; rc 1 and the NameError); the
    oracle has no flag, so it refuses by name - the boundary of the
    refined late-name analysis (`_late_module_names` accepts the shapes
    where the callee reads nothing the module has not bound)."""
    if _oracle() is None:
        pytest.skip("silu-conv is not built")
    src = "def h():\n    return b[0]\nprint(h())\nb = [1, 2]\n"
    rc, out = sem._build_and_run(src)
    assert rc == 1 and "NameError" in out, (rc, out)
    twin_rc, twin_out = sem._selfhosted_and_run(src)
    assert twin_rc == 1 and "NameError" in twin_out, (twin_rc, twin_out)
    orc_rc, words = _oracle_words(src, tmp_path)
    assert orc_rc == 3, (orc_rc, words[:300])
    assert "a module variable may be read before" in words, words
    assert "(b)" in words, words


@pytest.mark.parametrize("cid", ORACLE_BYTE_IDS)
def test_the_rust_oracle_emits_the_alias_byte_for_byte(tmp_path, cid):
    """Every family the oracle can read: its module is the snapshot
    followed by exactly what the Python converter and its twin emit."""
    if _oracle() is None:
        pytest.skip("silu-conv is not built")
    src = dict((c[0], c[1]) for c in MATCH_CPYTHON)[cid]
    path = tmp_path / "p.si"
    path.write_text(src, encoding="utf-8")
    r = subprocess.run([_oracle(), str(path)], capture_output=True,
                       text=True, cwd=REPO, timeout=600)
    assert r.returncode == 0, (cid, r.stderr[-400:])
    snapshot = _snapshot()
    rust_ll = _host_independent(r.stdout)
    assert rust_ll.startswith(snapshot), cid
    rest = rust_ll[len(snapshot):].rstrip("\n")
    for plane in ap.PLANE_NAMES:
        twin = _host_independent(ap.plane_ll(plane, src.encode("utf-8")))
        assert twin.startswith(snapshot), (cid, plane)
        assert rest == twin[len(snapshot):].rstrip("\n"), (cid, plane)


@pytest.mark.parametrize("cid,src,fragments", ORACLE_REFUSED,
                         ids=[c[0] for c in ORACLE_REFUSED])
def test_the_rust_oracle_refuses_what_the_python_planes_refuse(
        tmp_path, fragments, cid, src):
    """Every program the Python planes refuse, the oracle refuses too:
    naming the names around a detached COPY where its walk reaches, or
    stopped earlier by a construct of its own alphabet (never a module
    with the wrong copy in it)."""
    if _oracle() is None:
        pytest.skip("silu-conv is not built")
    py_rc = sem._build_and_run(src)
    assert py_rc[0] is None, (cid, "the Python plane compiles it now", py_rc)
    twin_rc = sem._selfhosted_and_run(src)
    assert twin_rc[0] is None, (cid, twin_rc)
    rc, words = _oracle_words(src, tmp_path)
    assert rc == 3, (cid, rc, words[:300])
    if fragments is None:
        # its own alphabet: a store into an element of a dynamic container
        assert "subscript_assign base" in words, (cid, words)
        return
    for fragment in fragments:
        assert fragment in words, (cid, fragment, words)


@pytest.mark.parametrize("cid,src,fragments", ORACLE_MISREAD,
                         ids=[c[0] for c in ORACLE_MISREAD])
def test_the_rust_oracle_refuses_what_it_would_misread(
        tmp_path, fragments, cid, src):
    """The Python planes answer what the interpreter answers; the oracle
    refuses, naming the field - never the module it used to emit."""
    if _oracle() is None:
        pytest.skip("silu-conv is not built")
    want = sem._interp(src)
    assert want[0] == 0, (cid, want)
    for plane in PLANES:
        got = (sem._build_and_run(src) if plane == "python"
               else sem._selfhosted_and_run(src))
        assert got == want, (cid, plane, got, want)
    rc, words = _oracle_words(src, tmp_path)
    assert rc == 3, (cid, rc, words[:300])
    for fragment in fragments:
        assert fragment in words, (cid, fragment, words)


def test_the_rust_oracle_follows_a_harmless_kept_copy(tmp_path):
    """A copy nothing can see is compiled by the oracle too (the bytes
    of the Python planes); the program answers what CPython answers."""
    if _oracle() is None:
        pytest.skip("silu-conv is not built")
    src = dict((c[0], c[1]) for c in MATCH_CPYTHON)["for_read_li"]
    path = tmp_path / "p.si"
    path.write_text(src, encoding="utf-8")
    r = subprocess.run([_oracle(), str(path)], capture_output=True,
                       text=True, cwd=REPO, timeout=600)
    assert r.returncode == 0, r.stderr[-400:]
    snapshot = _snapshot()
    rust_ll = _host_independent(r.stdout)
    assert rust_ll.startswith(snapshot)
    twin = _host_independent(ap.plane_ll("conv", src.encode("utf-8")))
    assert rust_ll[len(snapshot):].rstrip("\n") == twin[len(snapshot):].rstrip("\n")
