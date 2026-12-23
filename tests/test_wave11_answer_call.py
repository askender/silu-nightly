"""Wave 11: a typed container handed to a dynamic-ABI callee that gives
its parameter out of the call in its ANSWER.

On the compiled planes a typed container (`t: list[int]`) and a dynamic
one are two representations of one object: at a call the argument is
CONVERTED by copying (`_box`), and wave 7 wrote the callee's copy back
into the caller's object after the call. A callee that gave that copy
OUT of the call - `def get(v): return v` hands it back as its answer -
was refused at the call site, whatever the caller did with the answer:

    def get(v):
        return v
    t: list[int] = [7]
    print(get(t)[0])        # refused: "the function gives that copy out
                            # of the call", CPython prints 7

Wave 9 follows the answer of a call that may be a detached copy
(`_detach_answer` / `_detach_answer_at`): what the answer is a copy of,
what the caller binds it to, changes it through, reads it after a change
of its source, keeps or hands on. That tracking is more precise than the
blanket refusal, and it now decides these calls:

- a callee that gives the copy out in its ANSWER only (`esc` without
  `kpt`: it does not store it where it lives on) and names the argument
  among the sources of its answer (`_detach_answer`) leaves the decision
  to the check. The copy is unchanged, so there is nothing to write back
  and the call site emits no copy-back at all;
- the program compiles when nothing can see the copy and its source
  apart: the answer only read (printed, indexed, `len`, iterated, bound
  and then only read, handed to a callee that only reads), the source
  unchanged, the answer dropped;
- it is refused, naming the function and the name, where the program
  changes one and reads the other, keeps the answer where a change can
  reach it, or leaves the answer in a place the check cannot follow.

The other direction is unchanged (`def g(xs: list[int]): return xs` and a
dynamic argument: the copy comes to be in the callee and its answer is
another one - the box of a typed parameter), and so is a callee that
STORES the copy (`keep.append(v)`, `o.items = v`): that copy lives on
outside the call and this check follows only the answer.

A binding through a tuple target (`r, z = get(t), 5`) hands the answer
copy to the target name like any other binding: the answer record used
to be dropped there (`_alias_unpack` handed the element to nobody), so
`r[0] = 9; print(t[0])` answered 7 where CPython answers 9.

The same drop - in other shapes, all silent on main before - is closed by
one rule, the KEEPER rule: a value that keeps what its calls answer is
walked first, then the names that keep it are bound, then they take over
every copy the walk made (`U` / `u` notes, `_detach_answer_keepers`):

- a container the caller binds - a literal, a comprehension
  (`x = [get(t) for _ in range(2)]`), the operands of an `if` expression
  (`x = [get(t) if n else 0, 1]`): its elements' copies were entered only
  when an element WAS a call, and a literal was walked after its target
  was re-bound (the read of the stale old value in `x = [show(x), 1]` was
  not seen);
- a value unpacked into names (`r, z = get(t)` answering `return v, 5`):
  the target at the place of the answer that keeps the copy holds it
  (`_detach_answer_places`), every target when the place cannot be said.

Expectations come from real CPython; the record-class programs (CPython
has no implicit record constructor) and the `x += [...]` shapes (every
Silu plane re-binds the name - a language decision, the AUG_AFTER_ALIAS
cases of tests/test_wave8_alias_assign.py) from the reference
interpreter. The Rust oracle bails on the newly accepted calls with its
own reason: it does not follow an answer out of a call.
"""

import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))

from tests import test_semantics_vs_cpython as sem  # noqa: E402

PLANES = ["python", "selfhosted"]
WORKERS = min(4, (os.cpu_count() or 2) * 2)

_GET = "def get(v):\n    return v\n"
# a function of the dynamic ABI answering a module-level container: every
# call of it answers a detached copy
_FORMS = "a2: list[int] = [3]\n\ndef get():\n    return a2\n\nc = 1\n\n"
_SRC = "t: list[int] = [7]\n"
_HEAD = _GET + _SRC

# ---------------------------------------------------------------------------
# 1. Values: byte for byte CPython's - the answer only read
# ---------------------------------------------------------------------------
MATCH_CPYTHON = [
    # the answer dropped, printed, indexed, measured, iterated
    ("discard", _HEAD + "get(t)\nprint(t)\n"),
    ("print_answer", _HEAD + "r = get(t)\nprint(r)\n"),
    ("index_and_len", _HEAD + "r = get(t)\nprint(r[0], len(r))\n"),
    ("both_names", _HEAD + "r = get(t)\nprint(r, t)\n"),
    ("loop_over_the_answer",
     _HEAD + "r = get(t)\ns = 0\nfor x in r:\n    s += x\nprint(s, t)\n"),
    ("answer_compared", _HEAD + "r = get(t)\nprint(r == t, r != [])\n"),
    ("answer_element_in_arithmetic",
     _HEAD + "r = get(t)\nprint(r[0] + t[0])\n"),
    ("two_answers", _HEAD + "r = get(t)\nz = get(t)\nprint(r[0], z[0], t[0])\n"),
    ("answer_of_an_answer", _HEAD + "r = get(get(t))\nprint(r[0], t[0])\n"),
    ("answer_in_a_loop_condition",
     _HEAD + "r = get(t)\ni = 0\nwhile i < len(r):\n    i += 1\nprint(i)\n"),
    ("answer_in_a_function",
     _HEAD + "def f():\n    z = get(t)\n    return z[0]\nprint(f(), t)\n"),
    ("answer_read_on_one_path",
     _HEAD + "n = 1\nif n > 0:\n    r = get(t)\n    print(r[0])\nprint(t[0])\n"),
    ("answer_read_each_round",
     _HEAD + "i = 0\ns = 0\nwhile i < 2:\n    r = get(t)\n    s += r[0]\n"
     "    i += 1\nprint(s, t[0])\n"),
    ("answer_rebound_away", _HEAD + "r = get(t)\nr = [9]\nprint(r[0], t[0])\n"),
    ("answer_aliased_and_read",
     _HEAD + "r = get(t)\nz = r\nprint(z[0], t[0])\n"),
    ("answer_read_before_the_change",
     _HEAD + "r = get(t)\nprint(t[0])\nr[0] = 9\n"),
    # the answer changed, and only the answer read afterwards
    ("answer_changed_read", _HEAD + "r = get(t)\nr[0] = 9\nprint(r[0])\n"),
    ("answer_changed_printed", _HEAD + "r = get(t)\nr[0] = 9\nprint(r)\n"),
    ("answer_appended", _HEAD + "r = get(t)\nr.append(9)\nprint(len(r))\n"),
    ("answer_appended_after_a_change",
     _HEAD + "r = get(t)\nr[0] = 9\nr.append(5)\nprint(len(r), r[0])\n"),
    ("answer_cleared", _HEAD + "r = get(t)\nr.clear()\nprint(len(r))\n"),
    # a typed name bound from the answer
    ("typed_name", _HEAD + "s: list[int] = get(t)\nprint(s)\n"),
    ("typed_name_both", _HEAD + "s: list[int] = get(t)\nprint(s, t)\n"),
    ("typed_name_changed", _HEAD + "s: list[int] = get(t)\ns[0] = 9\nprint(s)\n"),
    # the answer kept by somebody else, read and changed there
    ("answer_kept", _HEAD + "keep = []\nkeep.append(get(t))\n"
     "print(len(keep), t)\n"),
    ("answer_kept_and_changed",
     _HEAD + "keep = []\nkeep.append(get(t))\nkeep[0][0] = 9\n"
     "print(keep[0][0])\n"),
    # handed to a callee that only reads
    ("read_only_callee",
     _HEAD + "def show(v):\n    print(v)\nshow(get(t))\nprint(t)\n"),
    # a callee that changes the copy and answers it: the copy goes back,
    # and the answer is read (the change reaches the source)
    ("changed_copy_answered_len",
     "def g(xs):\n    xs.append(9)\n    return xs\n" + _SRC
     + "r = g(t)\nprint(len(r), t)\n"),
    ("changed_copy_answered_t",
     "def g(xs):\n    xs.append(9)\n    return xs\n" + _SRC
     + "r = g(t)\nprint(t)\n"),
    ("changed_copy_answered_read",
     "def g(xs):\n    xs.append(9)\n    return xs\n" + _SRC
     + "print(len(g(t)))\n"),
    # a helper answers it, a branch answers it, a typed local answers it
    ("through_a_helper",
     "def h(v):\n    return v\ndef g(xs):\n    return h(xs)\n" + _SRC
     + "r = g(t)\nprint(r[0], t[0])\n"),
    ("through_a_typed_local",
     "def g(v):\n    w: list[int] = v\n    return w\n" + _SRC
     + "r = g(t)\nprint(r[0], t[0])\n"),
    ("through_a_branch",
     "def g(xs):\n    if n > 0:\n        return xs\n    return [5]\n"
     "n: int = 1\nt: list[int] = [7]\nr = g(t)\nprint(r[0], t[0])\n"),
    # a tuple target binds the answer like any other binding
    ("tuple_target",
     _HEAD + "r, z = get(t), 5\nprint(r[0], z, t[0])\n"),
    ("tuple_target_changed_read",
     _HEAD + "r, z = get(t), 5\nr[0] = 9\nprint(r[0], z)\n"),
    # the answer as a new container's element
    ("new_container_keeps_it",
     "def g(xs):\n    return [xs]\n" + _SRC
     + "r = g(t)\nprint(r[0][0], t[0])\n"),
    ("new_container_changed_read_it",
     "def g(xs):\n    return [xs]\n" + _SRC
     + "r = g(t)\nr[0][0] = 9\nprint(r[0][0])\n"),
    # every family of the boundary converters
    ("list_str",
     "def get(v):\n    return v\nw: list[str] = [\"x\", \"y\"]\n"
     "r = get(w)\nprint(r[0].upper(), len(r), w)\n"),
    ("list_float",
     "def get(v):\n    return v\nf: list[float] = [1.5, 2.5]\n"
     "r = get(f)\nprint(r[0] + 1.0, len(r), f)\n"),
    ("dict_str_int",
     "def get(v):\n    return v\nd: dict[str, int] = {\"a\": 1}\n"
     "r = get(d)\nprint(r[\"a\"] + 1, len(r), d)\n"),
    ("dict_get_and_membership",
     "def get(v):\n    return v\nd: dict[str, int] = {\"a\": 1}\n"
     "r = get(d)\nprint(r.get(\"a\"), \"a\" in r, d)\n"),
    # the argument is a typed parameter, a typed field
    ("typed_parameter_argument",
     _GET + "def f(a: list[int]):\n    r = get(a)\n    print(r[0], a[0])\n"
     "f([7])\n"),
    # the source is re-bound: the old object is nobody's
    ("source_rebound", _HEAD + "r = get(t)\nt = [9]\nprint(r[0], t[0])\n"),
    # a container the CALLER builds keeps the answer: unpacked (`r, z =
    # get()` answering `return v, 5` - the target at the place of the
    # answer that keeps it), a list literal unpacked, a comprehension
    ("unpack_answer_read",
     "def get(v):\n    return v, 5\n" + _SRC
     + "r, z = get(t)\nprint(r[0], z, t[0])\n"),
    ("unpack_module_answer_read",
     "a2: list[int] = [3]\n\ndef get():\n    return a2, 5\n\n"
     "r, z = get()\nprint(r[0], z, a2[0])\n"),
    ("unpack_scalar_sibling_after_the_change",
     "def get(v):\n    return v, 5\n" + _SRC
     + "r, z = get(t)\nt[0] = 9\nprint(z)\n"),
    ("unpack_copy_changed_scalar_read",
     "def get(v):\n    return v, 5\n" + _SRC
     + "r, z = get(t)\nr[0] = 9\nprint(z)\n"),
    ("unpack_list_literal_read",
     _HEAD + "r, z = [get(t), 5]\nprint(r[0], z, t[0])\n"),
    ("comprehension_keeps_the_answer_read",
     _HEAD + "x = [get(t) for _ in range(2)]\nprint(x[0][0], x[1][0], t[0])\n"),
    # the literal's element reads its own target: before any change
    ("literal_reads_its_target",
     "def show(v):\n    print(v[0])\n    return v\n" + _SRC
     + "x = show(t)\nx = [show(x), 1]\nprint(x[0][0], t[0])\n"),
    ("conditional_operand_read",
     _HEAD + "n = 1\nx = [t] if n else []\nprint(x[0][0], t[0])\n"),
    # dynamic to dynamic: one object, nothing to follow
    ("unpack_dynamic_answer_changed",
     "def get(v):\n    return v, 5\nys = [1, 2]\nr, z = get(ys)\n"
     "r.append(3)\nprint(ys[0], len(ys), z)\n"),
    # a container the program BUILDS around the copy, read only
    ("form_concat_read_only",
     _FORMS + "x = [get()] + []\nprint(x[0][0], a2[0])\n"),
    ("form_repeat_read_only",
     _FORMS + "x = [get()] * 2\nprint(x[1][0], a2[0])\n"),
    ("form_list_call_read_only",
     _FORMS + "x = list([get()])\nprint(x[0][0], a2[0])\n"),
    ("form_slice_read_only",
     _FORMS + "x = [get()][0:]\nprint(x[0][0], a2[0])\n"),
    ("form_index_read_only",
     _FORMS + "x = [[get()], []][0]\nprint(x[0][0], a2[0])\n"),
    ("form_values_loop_read_only",
     _FORMS + "for v in {'k': get()}.values():\n    print(v[0], a2[0])\n"),
    ("form_conditional_loop_read_only",
     _FORMS + "for v in [get()] if c else []:\n    print(v[0], a2[0])\n"),
    ("form_derived_after_the_change",
     _FORMS + "a2[0] = 5\nx = [get()] + []\nprint(x[0][0], a2[0])\n"),
    ("form_second_hand_read_only",
     _FORMS + "y = [get()]\nx = y + []\nprint(x[0][0], a2[0])\n"),
    # a copy CONSUMED by a call that only reads it is nobody's: the
    # name bound keeps nothing of it
    ("form_consumed_in_a_literal",
     _FORMS + "x = [len(get())]\na2[0] = 5\nprint(x[0], a2[0])\n"),
    ("form_consumed_in_a_derived_value",
     _FORMS + "x = len([get()]) + 1\na2[0] = 5\nprint(x, a2[0])\n"),
    # the copy ITSELF concatenated or repeated: its elements are
    # scalars, the new container keeps nothing anybody reaches
    ("form_copy_itself_concatenated",
     _FORMS + "y = get()\nx = y + []\na2[0] = 5\nprint(x[0], a2[0])\n"),
    ("form_copy_itself_repeated",
     _FORMS + "y = get()\nx = y * 2\na2[0] = 5\nprint(x[1], a2[0])\n"),
    # a store through an element of a plain dynamic list
    ("form_nested_store_without_a_copy",
     _FORMS + "x = [[3]]\nx[0][0] = 9\nprint(x[0][0])\n"),
    ("answer_in_a_dict_read",
     _HEAD + "box = {}\nbox[\"k\"] = get(t)\n"),
    ("unpack_concat_read_only",
     _FORMS + "r, z = [get(), 5] + []\nprint(r[0], z, a2[0])\n"),
    ("unpack_conditional_read_only",
     _FORMS + "r, z = [get(), 5] if c else (0, 0)\nprint(r[0], z, a2[0])\n"),
    ("unpack_conditional_second_target_read_only",
     _FORMS + "r, z = (0, 0) if not c else [5, get()]\nprint(r, z[0], a2[0])\n"),
    ("unpack_comprehension_read_only",
     _FORMS + "r, z = [get() for _ in range(1)] + [5]\nprint(r[0], z, a2[0])\n"),
    ("unpack_nested_literal_read_only",
     _FORMS + "r, z = [[get()], 5]\nprint(r[0][0], z, a2[0])\n"),
    ("unpack_list_call_read_only",
     _FORMS + "r, z = list([5, get()])\nprint(r, z[0], a2[0])\n"),
    ("unpack_repeat_one_object",
     _FORMS + "r, z = [get()] * 2\nz[0] = 9\nprint(r[0])\n"),
    ("unpack_after_the_source_change",
     _FORMS + "a2[0] = 5\nr, z = [get(), 5] if c else (0, 0)\nprint(r[0], z, a2[0])\n"),
    ("keeper_append_beside",
     _FORMS + "x = [get()]\nx.append(7)\nprint(a2[0], len(x), x[0][0])\n"),
    ("keeper_alias_append_beside",
     _FORMS + "x = [get()]\ny = x\ny.append(7)\nprint(a2[0], len(y), y[0][0])\n"),
    ("keeper_store_beside",
     _FORMS + "x = [0, 1]\nx[0] = get()\nx[1] = 5\nprint(a2[0], len(x))\n"),
    ("keeper_delete_beside",
     _FORMS + "x = [get(), 1]\ndel x[1]\nprint(a2[0], len(x), x[0][0])\n"),
    ("keeper_dict_update_beside",
     _FORMS + "d = {'k': get()}\nd.update({'j': 2})\nprint(a2[0], len(d), d['k'][0])\n"),
    ("stored_append_beside",
     _FORMS + "y = get()\nk2 = []\nk2.append(y)\nk2.append(7)\nprint(a2[0], len(k2), len(k2[0]))\n"),
    ("stored_insert_beside",
     _FORMS + "k2 = []\nk2.append(get())\nk2.insert(0, 5)\nprint(a2[0], len(k2), len(k2[1]))\n"),
    ("stored_in_a_loop_beside",
     _FORMS + "k2 = []\nfor v in [get()]:\n    k2.append(v)\nk2.append(7)\nprint(a2[0], len(k2), len(k2[0]))\n"),
    ("concat_keeper_append_beside",
     _FORMS + "x = [get()] + []\nx.append(7)\nprint(a2[0], len(x), x[0][0])\n"),
    ("keeper_of_keeper_beside",
     _FORMS + "y = get()\nk2 = []\nk2.append(y)\nk3 = [k2]\nk3.append(7)\nk2.append(7)\nprint(a2[0], len(k3), len(k2), len(k2[0]))\n"),
    ("keeper_replace_beside",
     _FORMS + "x = [get()]\nx[0] = 5\nprint(a2[0], x)\n"),
    ("function_stored_append_beside",
     _FORMS + "def f(n):\n    y = get()\n    k2 = []\n    k2.append(y)\n    k2.append(7)\n    return len(k2)\nprint(f(1), a2[0])\n"),
]

# ---------------------------------------------------------------------------
# 2. Refused: the program would see the copy and its source apart
# ---------------------------------------------------------------------------
# (id, source, fragments of the message)
REFUSED = [
    ("answer_changed_read_source",
     _HEAD + "r = get(t)\nr[0] = 9\nprint(t[0])\n",
     ["cannot compile the call of 'get'", "a detached COPY of 't'",
      "the program changes that copy in place and then reads 't'"]),
    ("answer_changed_in_a_loop",
     _HEAD + "i = 0\nwhile i < 2:\n    r = get(t)\n    r[0] = i\n    i += 1\n"
     "print(t[0])\n",
     ["cannot compile the call of 'get'", "changes that copy in place"]),
    ("answer_changed_in_a_branch",
     _HEAD + "n = 1\nif n > 0:\n    r = get(t)\n    r[0] = 5\nprint(t[0])\n",
     ["cannot compile the call of 'get'", "changes that copy in place"]),
    ("answer_changed_at_the_call_site",
     _HEAD + "get(t)[0] = 9\nprint(t)\n",
     ["cannot compile the call of 'get'", "changes that copy in place"]),
    ("answer_deleted",
     _HEAD + "r = get(t)\ndel r[0]\nprint(len(t))\n",
     ["cannot compile the call of 'get'", "changes that copy in place"]),
    ("answer_augmented",
     _HEAD + "r = get(t)\nr[0] += 1\nprint(t[0])\n",
     ["cannot compile the call of 'get'", "changes that copy in place"]),
    ("answer_appended_source_read",
     _HEAD + "r = get(t)\nr.append(9)\nprint(t)\n",
     ["cannot compile the call of 'get'", "changes that copy in place"]),
    ("source_changed_answer_read",
     _HEAD + "r = get(t)\nt[0] = 9\nprint(r[0])\n",
     ["cannot compile the call of 'get'", "changes 't' in place and then "
      "reads that copy"]),
    ("source_changed_answer_read_later",
     _HEAD + "r = get(t)\nprint(r[0])\nt[0] = 9\nprint(r[0])\n",
     ["cannot compile the call of 'get'", "changes 't' in place"]),
    ("source_changed_answer_in_a_function",
     _HEAD + "r = get(t)\ndef f():\n    return r[0]\nt[0] = 9\nprint(f())\n",
     ["cannot compile the call of 'get'", "changes 't' in place"]),
    ("source_appended_answer_read",
     _HEAD + "r = get(t)\nt.append(5)\nprint(len(r))\n",
     ["cannot compile the call of 'get'", "changes 't' in place"]),
    ("source_changed_answer_len",
     _HEAD + "r = get(t)\nt[0] = 9\nprint(len(r))\n",
     ["cannot compile the call of 'get'", "changes 't' in place"]),
    ("typed_name_changed_source_read",
     _HEAD + "s: list[int] = get(t)\ns[0] = 9\nprint(t[0])\n",
     ["cannot compile the call of 'get'", "detached COPY of 't'"]),
    ("two_names_of_the_answer",
     _HEAD + "r = get(t)\nz = r\nz[0] = 9\nprint(t[0])\n",
     ["cannot compile the call of 'get'", "changes that copy in place"]),
    ("two_answers_one_changed",
     _HEAD + "r = get(t)\nz = get(t)\nr[0] = 9\nprint(z[0])\n",
     ["cannot compile the call of 'get'", "changes"]),
    ("helper_chain_changed",
     "def h(v):\n    return v\ndef g(v):\n    return v\n" + _SRC
     + "r = g(h(t))\nr[0] = 9\nprint(t[0])\n",
     ["cannot compile the call of 'g'", "changes that copy in place"]),
    # kept by a dynamic container of the program: changed there, read here
    ("keeper_changed_source_read",
     _HEAD + "keep = []\nkeep.append(get(t))\nkeep[0][0] = 9\nprint(t[0])\n",
     ["cannot compile the call of 'get'", "kept by the dynamic name 'keep'",
      "changes that copy in place"]),
    ("source_changed_keeper_read",
     _HEAD + "keep = []\nkeep.append(get(t))\nt[0] = 9\nprint(keep[0][0])\n",
     ["cannot compile the call of 'get'", "kept by the dynamic name 'keep'",
      "changes 't' in place and then reads that copy"]),
    # (the wave-7 pin `answer_in_a_dict_read` - the store itself was counted
    # as a change of the stored copy - is a value now: MATCH_CPYTHON)
    ("answer_in_a_dict_changed_source_read",
     _HEAD + "box = {}\nbox[\"k\"] = get(t)\nbox[\"k\"][0] = 9\nprint(t[0])\n",
     ["cannot compile the call of 'get'", "kept by the dynamic name 'box'"]),
    ("tuple_target_changed_source_read",
     _HEAD + "r, z = get(t), 5\nr[0] = 9\nprint(t[0])\n",
     ["cannot compile the call of 'get'", "a detached COPY of 't'"]),
    # the change of the copy is dropped: the source read afterwards
    ("changed_copy_dropped",
     "def g(xs):\n    xs.append(9)\n    return xs\n" + _SRC
     + "r = g(t)\nr[0] = 3\nprint(t[0], r[0])\n",
     ["cannot compile the call of 'g'", "changes that copy in place"]),
    # the callee STORES the copy instead of only answering it: unchanged
    # from wave 7 (the copy lives on outside the call)
    ("stored_by_the_callee",
     "def g(xs):\n    out.append(xs)\nout = []\n" + _SRC
     + "g(t)\nprint(len(out), t)\n",
     ["cannot compile the call of 'g'", "a list of another representation",
      "the function gives that copy out of the call"]),
    ("stored_and_answered",
     "def g(xs):\n    out.append(xs)\n    return xs\nout = []\n" + _SRC
     + "r = g(t)\nr[0] = 9\nprint(t[0], out[0][0])\n",
     ["cannot compile the call of 'g'", "the function gives that copy out"]),
    # ... and a function it calls keeps it: the summary carries that on
    ("stored_by_a_helper_of_the_callee",
     "def h(v):\n    out.append(v)\ndef g(xs):\n    h(xs)\n    return xs\n"
     "out = []\n" + _SRC + "r = g(t)\nr[0] = 9\nprint(t[0], out[0][0])\n",
     ["cannot compile the call of 'g'",
      "the function gives that copy out of the call"]),
    # the other direction: the copy comes to be in the callee, and its
    # answer is another one (the box of the typed parameter)
    ("dynamic_argument_to_a_typed_parameter",
     "def g(xs: list[int]):\n    return xs\nys = [7]\nr = g(ys)\n"
     "r[0] = 9\nprint(ys[0], r[0])\n",
     ["cannot compile the call of 'g'", "the function gives that copy out"]),
    ("dynamic_argument_typed_return",
     "def g(xs: list[int]) -> list[int]:\n    return xs\nys = [7]\n"
     "r = g(ys)\nr[0] = 9\nprint(ys[0], r[0])\n",
     ["cannot compile the call of 'g'", "the function gives that copy out"]),
    # what the CALLER builds keeps the answer, and the program sees the
    # copy and its source apart (the `keeper_` shapes: the Rust oracle
    # refuses each of them too - test_the_oracle_refuses_the_keeper_shapes)
    ("keeper_unpack_answer_changed_source_read",
     "def get(v):\n    return v, 5\n" + _SRC
     + "r, z = get(t)\nr[0] = 9\nprint(t[0], r[0], z)\n",
     ["cannot compile the call of 'get'", "a detached COPY of 't'",
      "kept by the dynamic name 'r'",
      "the program changes that copy in place and then reads 't'"]),
    ("keeper_unpack_source_changed_answer_read",
     "def get(v):\n    return v, 5\n" + _SRC
     + "r, z = get(t)\nt[0] = 9\nprint(t[0], r[0], z)\n",
     ["cannot compile the call of 'get'", "kept by the dynamic name 'r'",
      "the program changes 't' in place and then reads that copy"]),
    ("keeper_unpack_module_source_changed_read",
     "a2: list[int] = [3]\n\ndef get():\n    return a2, 5\n\n"
     "r, z = get()\nr[0] = 9\nprint(a2[0], r[0], z)\n",
     ["cannot compile the call of 'get'", "a detached COPY of 'a2'",
      "kept by the dynamic name 'r'",
      "the program changes that copy in place and then reads 'a2'"]),
    ("keeper_unpack_list_literal_changed_source_read",
     _HEAD + "r, z = [get(t), 5]\nr[0] = 9\nprint(t[0], r[0], z)\n",
     ["cannot compile the call of 'get'", "kept by the dynamic name 'r'",
      "changes that copy in place and then reads 't'"]),
    ("keeper_unpack_conditional_all_targets",
     "def get(v):\n    return v, 5\n" + _SRC
     + "n = 1\nr, z = get(t) if n else (None, 0)\nt[0] = 9\nprint(r[0], z)\n",
     ["cannot compile the call of 'get'", "kept by the dynamic name 'r'",
      "the program changes 't' in place and then reads that copy"]),
    ("keeper_comprehension_changed_source_read",
     _HEAD + "x = [get(t) for _ in range(2)]\nx[0][0] = 9\nprint(t[0])\n",
     ["cannot compile the call of 'get'", "kept by the dynamic name 'x'",
      "changes that copy in place"]),
    ("keeper_comprehension_source_changed_answer_read",
     _HEAD + "x = [get(t) for _ in range(2)]\nt[0] = 9\nprint(x[0][0])\n",
     ["cannot compile the call of 'get'", "kept by the dynamic name 'x'",
      "changes 't' in place and then reads that copy"]),
    ("keeper_comprehension_conditional_element",
     _HEAD + "n = 1\nx = [get(t) if n else 0 for _ in range(1)]\n"
     "t[0] = 9\nprint(x[0][0])\n",
     ["cannot compile the call of 'get'", "kept by the dynamic name 'x'",
      "changes 't' in place and then reads that copy"]),
    ("keeper_literal_conditional_element",
     _HEAD + "n = 1\nx = [get(t) if n else 0, 1]\nt[0] = 9\nprint(x[0][0])\n",
     ["cannot compile the call of 'get'", "kept by the dynamic name 'x'",
      "changes 't' in place and then reads that copy"]),
    # the literal's element reads its own target after the source changed:
    # the read used to come after the re-binding, and the stale copy was
    # not seen (`3` where CPython prints 5)
    ("keeper_literal_reads_its_stale_target",
     "def show(v):\n    print(v[0])\n    return v\n" + _SRC
     + "x = show(t)\nt[0] = 5\nx = [show(x), 1]\nprint(x[0][0])\n",
     ["cannot compile the call of 'show'", "a detached COPY of 't'",
      "bound to the name 'x'", "the program changes 't' in place"]),
    # an `if` expression's operands are its value: kept by the name bound
    ("keeper_conditional_value_changed_copy_read",
     _HEAD + "n = 1\nx = [t] if n else []\nx[0][0] = 9\nprint(t[0], x[0][0])\n",
     ["cannot compile the keeping of 't'", "through the dynamic name 'x'",
      "the program changes that copy in place and then reads 't'"]),
    ("keeper_typed_name_in_a_comprehension",
     _HEAD + "x = [t for _ in range(2)]\nt[0] = 5\nprint(t[0], x[0][0])\n",
     ["cannot compile the keeping of 't'", "through the dynamic name 'x'",
      "the program changes 't' in place and then reads that copy"]),
    ("form_concat_changed",
     _FORMS + "x = [get()] + []\nx[0][0] = 9\nprint(a2[0])\n",
     ["a detached COPY of 'a2'"]),
    ("form_concat_read_after_the_change",
     _FORMS + "x = [get()] + []\na2[0] = 5\nprint(x[0][0])\n",
     ["a detached COPY of 'a2'"]),
    ("form_repeat_changed",
     _FORMS + "x = [get()] * 2\nx[1][0] = 9\nprint(a2[0])\n",
     ["a detached COPY of 'a2'"]),
    ("form_list_call_read_after_the_change",
     _FORMS + "x = list([get()])\na2[0] = 5\nprint(x[0][0])\n",
     ["a detached COPY of 'a2'"]),
    ("form_slice_changed",
     _FORMS + "x = [get()][0:]\nx[0][0] = 9\nprint(a2[0])\n",
     ["a detached COPY of 'a2'"]),
    ("form_index_changed",
     _FORMS + "x = [[get()], []][0]\nx[0][0] = 9\nprint(a2[0])\n",
     ["a detached COPY of 'a2'"]),
    ("form_concat_structural",
     _FORMS + "x = [get()] + []\nx[0].append(7)\nprint(len(a2))\n",
     ["a detached COPY of 'a2'"]),
    ("form_concat_source_structural",
     _FORMS + "x = [get()] + []\na2.append(7)\nprint(len(x[0]))\n",
     ["a detached COPY of 'a2'"]),
    ("form_nested_store",
     _FORMS + "x = [[get()]]\nx[0][0][0] = 9\nprint(a2[0])\n",
     ["a detached COPY of 'a2'"]),
    ("form_nested_append",
     _FORMS + "x = [[get()]]\nx[0][0].append(7)\nprint(len(a2))\n",
     ["a detached COPY of 'a2'"]),
    ("form_dict_of_list_store",
     _FORMS + "x = {'k': [get()]}\nx['k'][0][0] = 9\nprint(a2[0])\n",
     ["a detached COPY of 'a2'"]),
    ("form_tuple_of_tuple_store",
     _FORMS + "x = [((get(),),)]\nx[0][0][0][0] = 9\nprint(a2[0])\n",
     ["a detached COPY of 'a2'"]),
    ("form_loop_conditional_iterable_changed",
     _FORMS + "for v in [get()] if c else []:\n    v[0] = 9\nprint(a2[0])\n",
     ["a detached COPY of 'a2'"]),
    ("form_loop_conditional_iterable_read",
     _FORMS + "for v in [get()] if c else []:\n    pass\na2[0] = 5\nprint(v[0])\n",
     ["a detached COPY of 'a2'"]),
    ("form_loop_values_changed",
     _FORMS + "for v in {'k': get()}.values():\n    v[0] = 9\nprint(a2[0])\n",
     ["a detached COPY of 'a2'"]),
    ("form_loop_concat_changed",
     _FORMS + "for v in [get()] + []:\n    v[0] = 9\nprint(a2[0])\n",
     ["a detached COPY of 'a2'"]),
    ("form_loop_list_call_read",
     _FORMS + "for v in list([get()]):\n    pass\na2[0] = 5\nprint(v[0])\n",
     ["a detached COPY of 'a2'"]),
    ("form_loop_comprehension_iterable_changed",
     _FORMS + "for v in [w for w in [get()]]:\n    v[0] = 9\nprint(a2[0])\n",
     ["a detached COPY of 'a2'"]),
    ("form_loop_slice_changed",
     _FORMS + "for v in [[get()]][:]:\n    v[0] = 9\nprint(a2[0])\n",
     ["a detached COPY of 'a2'"]),
    ("form_second_hand_concat_changed",
     _FORMS + "y = [get()]\nx = y + []\nx[0][0] = 9\nprint(a2[0])\n",
     ["a detached COPY of 'a2'"]),
    ("form_second_hand_concat_read",
     _FORMS + "y = [get()]\nx = y + []\na2[0] = 5\nprint(x[0][0])\n",
     ["a detached COPY of 'a2'"]),
    ("form_second_hand_list_call_read",
     _FORMS + "y = [get()]\nx = list(y)\na2[0] = 5\nprint(x[0][0])\n",
     ["a detached COPY of 'a2'"]),
    ("form_second_hand_loop_changed",
     _FORMS + "y = [get()]\nfor v in y + []:\n    v[0] = 9\nprint(a2[0])\n",
     ["a detached COPY of 'a2'"]),
    ("form_copy_kept_in_a_concatenation",
     _FORMS + "y = get()\nx = [y] + []\na2.append(7)\nprint(len(x[0]))\n",
     ["a detached COPY of 'a2'"]),
    ("form_copy_kept_in_a_concatenation_changed",
     _FORMS + "y = get()\nx = [y] + []\nx[0][0] = 9\nprint(a2[0])\n",
     ["a detached COPY of 'a2'"]),
    ("form_function_concat_changed",
     _FORMS + "def f(n):\n    x = [get()] + []\n    x[0][0] = 9\n    return 0\nf(1)\nprint(a2[0])\n",
     ["a detached COPY of 'a2'"]),
    ("form_function_nested_store",
     _FORMS + "def f(n):\n    x = [[get()]]\n    x[0][0][0] = 9\n    return 0\nf(1)\nprint(a2[0])\n",
     ["a detached COPY of 'a2'"]),
    ("form_function_loop_values_read",
     _FORMS + "def f(n):\n    for v in {'k': get()}.values():\n        pass\n    a2[0] = 5\n    return v[0]\nprint(f(1))\n",
     ["a detached COPY of 'a2'"]),
    ("form_function_stored_then_structural",
     _FORMS + "def f(n):\n    y = get()\n    k2 = []\n    k2.append(y)\n    x = k2\n    a2.append(7)\n    return len(x[0])\nprint(f(1))\n",
     ["a detached COPY of 'a2'"]),
    ("unpack_conditional_changed",
     _FORMS + "r, z = [get(), 5] if c else (0, 0)\nr[0] = 9\nprint(a2[0])\n",
     ["a detached COPY of 'a2'"]),
    ("unpack_conditional_changed_back",
     _FORMS + "r, z = [get(), 5] if c else (0, 0)\na2[0] = 5\nprint(r[0])\n",
     ["a detached COPY of 'a2'"]),
    ("unpack_conditional_second_changed",
     _FORMS + "r, z = (0, 0) if not c else [5, get()]\nz[0] = 9\nprint(a2[0])\n",
     ["a detached COPY of 'a2'"]),
    ("unpack_concat_changed",
     _FORMS + "r, z = [get(), 5] + []\nr.append(7)\nprint(len(a2))\n",
     ["a detached COPY of 'a2'"]),
    ("unpack_concat_right_changed",
     _FORMS + "r, z = [5] + [get()]\nz[0] = 9\nprint(a2[0])\n",
     ["a detached COPY of 'a2'"]),
    ("unpack_comprehension_changed",
     _FORMS + "r, z = [get() for _ in range(1)] + [5]\nr[0] = 9\nprint(a2[0])\n",
     ["a detached COPY of 'a2'"]),
    ("unpack_and_changed",
     _FORMS + "r, z = c and [get(), 5]\nr.append(7)\nprint(len(a2))\n",
     ["a detached COPY of 'a2'"]),
    ("unpack_or_changed",
     _FORMS + "r, z = None or [5, get()]\nz[0] = 9\nprint(a2[0])\n",
     ["a detached COPY of 'a2'"]),
    ("unpack_slice_changed",
     _FORMS + "r, z = [get(), 5][:]\nr[0] = 9\nprint(a2[0])\n",
     ["a detached COPY of 'a2'"]),
    ("unpack_list_call_changed",
     _FORMS + "r, z = list([get(), 5])\nr[0] = 9\nprint(a2[0])\n",
     ["a detached COPY of 'a2'"]),
    ("unpack_nested_literal_changed",
     _FORMS + "r, z = [[get()], 5]\nr[0][0] = 9\nprint(a2[0])\n",
     ["a detached COPY of 'a2'"]),
    ("unpack_conditional_element_changed",
     _FORMS + "r, z = [get() if c else [], 5]\nr[0] = 9\nprint(a2[0])\n",
     ["a detached COPY of 'a2'"]),
    ("loop_conditional_append_changed",
     _FORMS + "for v in [get()] if c else []:\n    v.append(7)\nprint(len(a2))\n",
     ["a detached COPY of 'a2'"]),
    ("loop_tuple_target_changed",
     _FORMS + "for r, z in [[get(), 5]]:\n    r[0] = 9\nprint(a2[0])\n",
     ["a detached COPY of 'a2'"]),
    ("loop_keeper_changed",
     _FORMS + "y = get()\nk2 = [y]\nfor v in k2:\n    v[0] = 9\nprint(a2[0])\n",
     ["a detached COPY of 'a2'"]),
    ("loop_second_hand_append_changed",
     _FORMS + "y = get()\nfor v in [y]:\n    v.append(7)\nprint(len(a2))\n",
     ["a detached COPY of 'a2'"]),
    ("loop_values_append_changed",
     _FORMS + "for v in {'k': get()}.values():\n    v.append(7)\nprint(len(a2))\n",
     ["a detached COPY of 'a2'"]),
    ("comprehension_target_changed",
     _FORMS + "x = [(w.append(7), len(a2)) for w in [get()]]\nprint(x)\n",
     ["a detached COPY of 'a2'"]),
    ("keeper_deep_store_changed",
     _FORMS + "x = [[get()]]\nx[0][0] = 9\nprint(a2[0])\n",
     ["a detached COPY of 'a2'"]),
    ("keeper_deep_delete_changed",
     _FORMS + "x = [[get()]]\ndel x[0][0]\nprint(len(a2))\n",
     ["a detached COPY of 'a2'"]),
    ("keeper_read_then_changed",
     _FORMS + "x = [get()]\nx.append(7)\nv = x[0]\nv[0] = 9\nprint(a2[0])\n",
     ["a detached COPY of 'a2'"]),
    ("keeper_alias_element_changed",
     _FORMS + "x = [get()]\ny = x\ny[0][0] = 9\nprint(a2[0])\n",
     ["a detached COPY of 'a2'"]),
    ("keeper_stored_then_element_changed",
     _FORMS + "y = get()\nk2 = []\nk2.append(y)\nk2[0][0] = 9\nprint(a2[0])\n",
     ["a detached COPY of 'a2'"]),
    ("keeper_stored_read_after_the_change",
     _FORMS + "y = get()\nk2 = []\nk2.append(y)\na2[0] = 5\nprint(k2[0][0])\n",
     ["a detached COPY of 'a2'"]),
    ("function_unpack_conditional_changed",
     _FORMS + "def f(n):\n    r, z = [get(), 5] if c else (0, 0)\n    r[0] = 9\n    return 0\nf(1)\nprint(a2[0])\n",
     ["a detached COPY of 'a2'"]),
    ("function_loop_conditional_append_changed",
     _FORMS + "def f(n):\n    for v in [get()] if c else []:\n        v.append(7)\n    return 0\nf(1)\nprint(len(a2))\n",
     ["a detached COPY of 'a2'"]),
]

# ---------------------------------------------------------------------------
# 3. Record classes (the interpreter is the reference) and the `+=` shapes
#    every Silu plane re-binds (a language decision)
# ---------------------------------------------------------------------------
# (id, source, refused-in-these-words or None when it compiles)
RECORD_CASES = [
    ("method_answers_the_argument",
     "class Box:\n    v: int\n\n    def get(self, xs):\n        return xs\n\n"
     "b = Box(7)\nt: list[int] = [7]\nr = b.get(t)\nprint(r[0], t[0])\n",
     None),
    ("method_answers_then_the_source_read",
     "class Box:\n    v: int\n\n    def get(self, xs):\n        return xs\n\n"
     "b = Box(7)\nt: list[int] = [7]\nr = b.get(t)\nr[0] = 9\nprint(t[0])\n",
     ["cannot compile the call of 'get'", "a detached COPY of 't'"]),
    ("self_field_argument_changed",
     "class Bag:\n    items: list[int]\n"
     "    def run(self):\n        r = get(self.items)\n        r[0] = 9\n"
     "        return self.items[0]\n"
     "def get(v):\n    return v\nb = Bag([7])\nprint(b.run(), b.items[0])\n",
     ["cannot compile the call of 'get'",
      "a detached COPY of a typed container field of an instance"]),
    ("self_field_argument_read",
     "class Bag:\n    items: list[int]\n"
     "    def run(self):\n        r = get(self.items)\n        return r[0]\n"
     "def get(v):\n    return v\nb = Bag([7])\nprint(b.run(), b.items[0])\n",
     None),
    ("typed_field_argument_read",
     "class Bag:\n    items: list[int]\n"
     "def get(v):\n    return v\n"
     "def f(b: Bag):\n    r = get(b.items)\n    print(r[0], b.items[0])\n"
     "x = Bag([7])\nf(x)\n",
     None),
]

# `x += [...]` re-binds the name on every Silu plane (a language decision)
AUG_CASES = [
    ("aug_on_the_answer",
     _HEAD + "r = get(t)\nr += [9]\nprint(len(r), len(t))\n"),
    ("aug_on_the_answer_read_r",
     _HEAD + "r = get(t)\nr += [9]\nprint(len(r), r[0], r[1])\n"),
]

# ---------------------------------------------------------------------------
# The emitted code: an answer-only callee needs no copy-back
# ---------------------------------------------------------------------------
STRUCT_SOURCES = [
    ("answer_only",
     _HEAD + "r = get(t)\nprint(r[0], t[0])\n"),
    ("changed_and_answered",
     "def g(xs) -> int:\n    xs.append(9)\n    return 0\n" + _SRC
     + "g(t)\nprint(len(t))\n"),
]

_COPY_BACK = re.compile(r'call void @"[a-z_]*replace_from_')

# the runtime prefix has copy-back calls of its own now (the wave-11 dict
# unboxers call rawdict_replace_from_pydict_*), so the copy-back check
# below looks at the program's own functions only
_USER_MARK = '@"get"('


def _user_part(text):
    """the module from the program's own first function on"""
    i = text.find(_USER_MARK)
    assert i >= 0, "the program's function 'get' is not in the module"
    return text[text.rfind("define", 0, i):]


def _cpython(src):
    return sem._cpython(src)


def _oracle():
    rust = os.path.join(REPO, "reference", "rust", "target", "debug",
                        "silu-conv")
    return rust if os.path.exists(rust) else None


@pytest.fixture(scope="module")
def results():
    sem._ensure_siluc1()
    jobs = {}
    for group, cases in (("ok", [(c[0], c[1]) for c in MATCH_CPYTHON]),
                         ("refused", [(c[0], c[1]) for c in REFUSED]),
                         ("record", [(c[0], c[1]) for c in RECORD_CASES]),
                         ("aug", [(c[0], c[1]) for c in AUG_CASES])):
        for case in cases:
            jobs[(group, case[0])] = case[1]

    def run_one(item):
        key, src = item
        return key, {"cpy": _cpython(src),
                     "interp": sem._interp(src),
                     "python": sem._build_and_run(src),
                     "selfhosted": sem._selfhosted_and_run(src)}

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        return dict(ex.map(run_one, jobs.items()))


@pytest.mark.parametrize("cid,src", MATCH_CPYTHON,
                         ids=[c[0] for c in MATCH_CPYTHON])
@pytest.mark.parametrize("plane", PLANES)
def test_values_match_cpython(results, cid, src, plane):
    res = results[("ok", cid)]
    c_rc, c_out = res["cpy"]
    assert c_rc == 0, f"{cid}: CPython failed"
    assert res[plane] == (0, c_out), (
        f"{cid} [{plane}]: {res[plane]!r} != CPython {(0, c_out)!r}")


@pytest.mark.parametrize("cid,src,fragments", REFUSED,
                         ids=[c[0] for c in REFUSED])
@pytest.mark.parametrize("plane", PLANES)
def test_the_copy_the_program_sees_apart_is_refused(
        results, cid, src, fragments, plane):
    res = results[("refused", cid)]
    assert res["cpy"][0] == 0, f"{cid}: expected a program CPython runs"
    rc, message = res[plane]
    assert rc is None, (
        f"{cid} [{plane}]: the program was compiled and answered {message!r}")
    for fragment in fragments:
        assert fragment in message, (
            f"{cid} [{plane}]: {fragment!r} not in {message!r}")


def test_both_planes_refuse_in_the_same_words(results):
    # word for word: the Python plane used to put `in function 'f':` in
    # front of a refusal raised inside a function, and the line was
    # stripped from both here; both planes name the line since
    # 2026-12-23 and neither has the lead
    for cid, _src, _fragments in REFUSED:
        python = results[("refused", cid)]["python"][1]
        twin = results[("refused", cid)]["selfhosted"][1]
        python = re.sub(r"^Error building \S+: ", "", python)
        twin = re.sub(r"^[A-Za-z]+Error: ", "", twin)
        assert twin == python, (cid, python, twin)


@pytest.mark.parametrize("cid,src,refused", RECORD_CASES,
                         ids=[c[0] for c in RECORD_CASES])
@pytest.mark.parametrize("plane", PLANES)
def test_record_class_shapes_against_the_interpreter(
        results, cid, src, refused, plane):
    res = results[("record", cid)]
    i_rc, i_out = res["interp"]
    assert i_rc == 0, f"{cid}: the reference interpreter failed"
    if refused is not None:
        rc, message = res[plane]
        assert rc is None, (
            f"{cid} [{plane}]: compiled, answered {message!r}")
        for fragment in refused:
            assert fragment in message, (
                f"{cid} [{plane}]: {fragment!r} not in {message!r}")
        return
    assert res[plane] == (0, i_out), (
        f"{cid} [{plane}]: {res[plane]!r} != interpreter {(0, i_out)!r}")


@pytest.mark.parametrize("cid,src", AUG_CASES, ids=[c[0] for c in AUG_CASES])
@pytest.mark.parametrize("plane", PLANES)
def test_an_aug_after_the_answer_answers_as_the_interpreter(
        results, cid, src, plane):
    res = results[("aug", cid)]
    i_rc, i_out = res["interp"]
    assert i_rc == 0, f"{cid}: the reference interpreter failed"
    assert res[plane] == (0, i_out), (
        f"{cid} [{plane}]: {res[plane]!r} != interpreter {(0, i_out)!r}")


@pytest.fixture(scope="module")
def modules():
    from tests import asan_programs as ap
    ap.ensure_siluc1()
    return {name: {plane: ap.plane_ll(plane, src.encode("utf-8"))
                   for plane in ap.PLANE_NAMES}
            for name, src in STRUCT_SOURCES}


@pytest.mark.parametrize("plane", ("conv", "pyll"))
def test_an_answer_only_callee_gets_no_copy_back(modules, plane):
    lines = modules["answer_only"][plane]
    user = _user_part(lines)
    assert not _COPY_BACK.search(user), (
        "the callee changed nothing: there is nothing to write back")
    assert 'pylist' in user and '@"get"(' in user


@pytest.mark.parametrize("plane", ("conv", "pyll"))
def test_a_changing_callee_still_gets_its_copy_back(modules, plane):
    lines = modules["changed_and_answered"][plane]
    assert _COPY_BACK.search(lines), lines


def test_both_planes_emit_the_same_bytes():
    from tests import asan_programs as ap
    for name, src in STRUCT_SOURCES:
        conv = ap.plane_ll("conv", src.encode("utf-8"))
        pyll = ap.plane_ll("pyll", src.encode("utf-8"))
        assert conv.rstrip("\n") == pyll.rstrip("\n"), name


# ---------------------------------------------------------------------------
# The Rust oracle: it does not follow an answer out of a call - it bails
# with its own reason where the Python planes decide, and its wave-7
# words are unchanged for the copies somebody keeps
# ---------------------------------------------------------------------------
def _oracle_words(src, tmp_path):
    import subprocess
    path = tmp_path / "p.si"
    path.write_text(src, encoding="utf-8")
    r = subprocess.run([_oracle(), str(path)], capture_output=True,
                       text=True, cwd=REPO, timeout=600)
    assert r.stdout == "", r.stdout[:200]
    return r.returncode, r.stderr.rstrip("\n").split("\n")[-1]


ANSWER_ONLY_SOURCES = [
    ("identity", _HEAD + "r = get(t)\nprint(r[0], t[0])\n"),
    ("discarded", _HEAD + "get(t)\nprint(t)\n"),
    ("through_a_helper",
     "def h(v):\n    return v\ndef g(xs):\n    return h(xs)\n" + _SRC
     + "r = g(t)\nprint(r[0])\n"),
    ("dict", "def get(v):\n    return v\nd: dict[str, int] = {\"a\": 1}\n"
     "r = get(d)\nprint(r[\"a\"], len(d))\n"),
]


@pytest.mark.parametrize("cid,src", ANSWER_ONLY_SOURCES,
                         ids=[c[0] for c in ANSWER_ONLY_SOURCES])
def test_the_oracle_bails_on_a_call_it_cannot_follow(tmp_path, cid, src):
    """The Python planes follow the copy the call answered; this oracle
    does not - it says so, instead of emitting bytes its check did not
    make."""
    if _oracle() is None:
        pytest.skip("silu-conv is not built")
    rc, words = _oracle_words(src, tmp_path)
    assert rc == 3, (rc, words)
    assert "does not follow an answer out of a call" in words, words


@pytest.mark.parametrize("cid,src,fragments", [
    c for c in REFUSED
    if c[0].startswith("stored") or c[0].startswith("dynamic_argument")
], ids=[c[0] for c in REFUSED
        if c[0].startswith("stored") or c[0].startswith("dynamic_argument")])
def test_the_oracle_keeps_its_wave_7_words_for_a_kept_copy(
        tmp_path, cid, src, fragments):
    """A callee that stores the copy, and the other direction, are refused
    in the same words on every plane (wave 7)."""
    if _oracle() is None:
        pytest.skip("silu-conv is not built")
    rc, words = _oracle_words(src, tmp_path)
    assert rc == 3, (rc, words)
    assert "the function gives that copy out of the call" in words, words
    assert "does not follow an answer out of a call" not in words, words


KEEPER_CASES = [(c[0], c[1]) for c in REFUSED if c[0].startswith("keeper_")]


@pytest.mark.parametrize("cid,src", KEEPER_CASES, ids=[c[0] for c in KEEPER_CASES])
def test_the_oracle_refuses_the_keeper_shapes(tmp_path, cid, src):
    """What the caller builds keeps a copy: an unpacking (`r, z = get()`
    answering `return v, 5`), a comprehension, an operand of an `if`
    expression. This oracle follows a copy by name, and it used to answer
    several of these shapes (`5 3 3` where CPython answers `5 5 5`); it
    refuses each of them now - in its own words, never wrong bytes."""
    if _oracle() is None:
        pytest.skip("silu-conv is not built")
    rc, words = _oracle_words(src, tmp_path)
    assert rc == 3, (rc, words)
    assert words.strip() != ""


# The oracle followed the copy a name keeps only while the function that
# changes its source was called as a statement of its own (`g(n)`). In
# an expression (`y = g(n)`, `print(g(n))`, an operand) the call changed
# nothing in its eyes, and it answered the stale copy (`3 5` where
# CPython answers `5 5`); nor did it see the copy a comprehension reads
# off a literal iterable (`x = [v for v in [get()]]`).
_CALLEE_CHANGE_HEAD = (
    "a: list[int] = [3]\n\n"
    "def get():\n    return a\n\n"
    "def g(n):\n    a[0] = 5\n    return n\n\n"
    "def h(n):\n    return g(n) + 0\n\n"
)
_CALLEE_CHANGE_SOURCES = [
    ("bound_answer",
     _CALLEE_CHANGE_HEAD + "def f(n):\n    x = [get()]\n    y = g(n)\n"
     "    return x[0][0]\n\nprint(f(1), a[0])\n"),
    ("operand",
     _CALLEE_CHANGE_HEAD + "def f(n):\n    x = [get()]\n    y = g(n) + 1\n"
     "    return x[0][0]\n\nprint(f(1), a[0])\n"),
    ("print_argument",
     _CALLEE_CHANGE_HEAD + "def f(n):\n    x = [get()]\n    print(g(n), x[0][0])\n"
     "    return 0\n\nf(1)\n"),
    ("through_a_helper",
     _CALLEE_CHANGE_HEAD + "def f(n):\n    x = [get()]\n    y = h(n)\n"
     "    return x[0][0]\n\nprint(f(1), a[0])\n"),
    ("comprehension_iterable",
     _CALLEE_CHANGE_HEAD + "def f(n):\n    x = [v for v in [get()]]\n    g(n)\n"
     "    return x[0][0]\n\nprint(f(1), a[0])\n"),
    ("module_comprehension_iterable",
     _CALLEE_CHANGE_HEAD + "x = [v for v in [get()]]\ng(1)\n"
     "print(a[0], x[0][0])\n"),
]


@pytest.mark.parametrize("cid,src", _CALLEE_CHANGE_SOURCES,
                         ids=[c[0] for c in _CALLEE_CHANGE_SOURCES])
def test_the_oracle_refuses_a_change_made_by_a_call_in_an_expression(
        tmp_path, cid, src):
    """A call anywhere in a statement's expressions changes what its
    callee's summary says it changes - as the statement of a bare call
    does; a copy a comprehension reads off its iterable is kept by the
    result, as a literal keeps its elements."""
    if _oracle() is None:
        pytest.skip("silu-conv is not built")
    rc, words = _oracle_words(src, tmp_path)
    assert rc == 3, (cid, rc, words)
    assert words.strip() != ""


def _oracle_runs(src, tmp_path):
    """(rc, stdout) of the oracle's module of `src`, through clang, then
    run."""
    import subprocess
    path = tmp_path / "p.si"
    path.write_text(src, encoding="utf-8")
    r = subprocess.run([_oracle(), str(path)], capture_output=True,
                       text=True, cwd=REPO, timeout=600)
    assert r.returncode == 0, r.stderr[-400:]
    ll = tmp_path / "p.ll"
    ll.write_text(r.stdout, encoding="utf-8")
    bin_ = tmp_path / "p"
    c = subprocess.run(["clang", "-O1", str(ll), "-lm", "-o", str(bin_)],
                       capture_output=True, text=True, timeout=300)
    assert c.returncode == 0, c.stderr[-800:]
    p = subprocess.run([str(bin_)], stdin=subprocess.DEVNULL,
                       capture_output=True, timeout=60)
    return p.returncode, p.stdout.decode("utf-8", "replace")


# The precise side of the same rule: a callee that only ANSWERS a
# container (`return a`, `return v`) changes nothing. Refusing its call
# would refuse every program that keeps such an answer and reads it.
_ORACLE_KEPT_CONTROLS = [
    ("read_only",
     _CALLEE_CHANGE_HEAD + "def f(n):\n    x = [get()]\n    return x[0][0]\n\n"
     "print(f(1), a[0])\n"),
    ("comprehension_read_only",
     _CALLEE_CHANGE_HEAD + "def f(n):\n    x = [v for v in [get()]]\n"
     "    return x[0][0]\n\nprint(f(1), a[0])\n"),
    ("change_before_the_copy",
     _CALLEE_CHANGE_HEAD + "def f(n):\n    g(n)\n    x = [get()]\n"
     "    return x[0][0]\n\nprint(f(1), a[0])\n"),
    ("a_callee_that_answers_a_scalar",
     _CALLEE_CHANGE_HEAD + "def q(n):\n    return n\n\n"
     "def f(n):\n    x = [get()]\n    y = q(n)\n    return x[0][0]\n\n"
     "print(f(1), a[0])\n"),
]


@pytest.mark.parametrize("cid,src", _ORACLE_KEPT_CONTROLS,
                         ids=[c[0] for c in _ORACLE_KEPT_CONTROLS])
def test_the_oracle_still_compiles_a_keeper_that_is_only_read(tmp_path, cid, src):
    """The copy is only read: the oracle's module runs and says what
    CPython says."""
    if _oracle() is None:
        pytest.skip("silu-conv is not built")
    want = _cpython(src)
    assert want[0] == 0, (cid, want)
    got = _oracle_runs(src, tmp_path)
    assert got == want, (cid, got, want)
