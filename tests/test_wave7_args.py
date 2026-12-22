"""Wave 7: silent wrong answers at builtin / method argument boundaries.

Five shapes answered wrong on the compiled planes - the same on the
Python converter (`silu build`) and on the self-hosted twin (`siluc1`).
Expected messages and outputs come from real CPython at test time.

1. An unhashable needle. `print([1, 2] in {"a": 1})` printed False (and
   `not in` True): the dynamic dict probe hashed the box's payload word
   (a list's length) and simply missed; a typed dict's probe answered a
   constant False for any non-str needle. `pyobj_hash_key` - now the
   first instruction of `dict_find_probe`, of `pyobj_contains`'s set
   case and of `pyobj_set_discard` - raises CPython's
   `TypeError: unhashable type: 'list'` for a list, dict or set box
   (recursively through a tuple's elements). A typed dict checks its
   DYNAMIC needle the same way in its `mbr_nn` block, and a statically
   known one (a literal, a comprehension, a typed list / dict name) is
   refused at compile time with the same text - as the key of any other
   typed-dict operation is (pop, get, setdefault, a subscript, the
   counting idiom). A string-constant needle of a typed dict emits
   nothing extra: it is a str box by construction (the corpus's pinned
   sites stay byte-identical).
2. A None index. `xs.pop(None)` printed 3 (the last element: the None
   box is the null pointer the uniform ABI pads an omitted argument
   with), `xs.insert(None, 9)` died reading the null box. The pop
   dispatch is told how many arguments the call supplied;
   `pyobj_int_arg` - the first instruction after `list_insert`'s
   receiver gate and of the pop's index path - raises
   `TypeError: '<type>' object cannot be interpreted as an integer` for
   anything that is not an int or a bool. `dict.pop(None)` answers
   `KeyError: None` (dynamic dicts, and typed ones through a dynamic
   key); a typed dict's `get` / 2-arg `pop` answer their default for a
   None key. The None LITERAL key of a str-keyed typed dict stays the
   compile-time refusal it already was (`None cannot be used as str`).
   The pop of a dynamic list also names its IndexError the way CPython
   does (`[1].pop(5)` said "pop from empty list").
3. `dict(x)` with something that is neither a mapping nor an iterable
   of pairs printed `{}`: `dict_update` skipped a null source and read
   any box as a dict. It now validates its source there - a dict, an
   iterable of pairs - and answers CPython's
   `TypeError: '<type>' object is not iterable` /
   `cannot convert dictionary update sequence element #N to a sequence`
   / `ValueError: dictionary update sequence element #N has length L;
   2 is required`. `dict(None)` is refused at compile time.
   `d.update(x)` shares that walk - and `update(None)` on a dict or a
   set was a silent no-op (the null box of a None argument read as "no
   argument"): the update dispatch is told how many arguments the call
   supplied, as the pop dispatch is, and a set receiver checks its
   source before it iterates it.
4. None as a slice bound was refused (`xs[None:2]`: `TypeError: expected
   an int value`). None means an open end - the literal and a None box
   read at run time - on the typed and the dynamic path, with and
   without a step: `_slice_bound` reads every bound of every slice site
   through the one slice-index rule (`_index_argument`, the rule the
   start / end of a str search already used). A statically known float
   or str bound is refused there too (`xs[1.0:2]` used to answer
   `xs[1:2]` silently) - and the STEP of a slice likewise (`xs[::1.0]`
   used to answer `xs[::1]`). A None STEP is the step 1, as in CPython
   (`xs[::None]` is `xs[::1]`, `xs[::n]` with `n = None` too - it used
   to be the loud `TypeError: expected an int value`): `_step_is_one`
   says whether a step is 1 by its node alone (omitted, the None
   literal, the int literal 1) at every site that compiles the unstepped
   form, and a dynamic step is read through the same rule with 1 as its
   None value. The step must be an int there: the dict-key view, the
   membership view and the counting idiom used to read the float literal
   `1.0` as that `1` (`d[s[0:2:1.0]]` printed a value). A dynamic step of
   another kind is CPython's TypeError and 0 its ValueError, as before.
5. Function values compared through dynamic names. `f = mk; g = f`:
   `print(f == g, f != g)` printed `False True` - `pyobj_deep_eq` fell
   through to `false` for two tag-7 boxes and `pyobj_eq` / `pyobj_ne`
   built their answer on it. `pyobj_fn_eq` answers the identity of the
   function the two boxes denote (and of the bound receiver).

Found while probing, NOT fixed here - nothing below asserts them:
- storing a None key into a typed dict (`d[n] = 5`, `d.setdefault(n,
  5)`, the counting idiom) stays a loud refusal
  (`TypeError: expected str key`), where CPython stores the key.
- the None LITERAL as a key of a str-keyed typed dict (`d.get(None)`,
  `d.pop(None)`, `d[None]`, `del d[None]`) is refused at compile time
  with `None cannot be used as str`, where CPython answers None / raises
  KeyError: None at run time (pinned below: never a value, never a
  crash, the same words on both planes).
- two function values compared through their direct names
  (`a == b`) is a compile-time refusal (`cannot coerce func:a to i64`);
  the equality works where at least one side is a dynamic name.
- the arity messages of `pop` / `dict` are worded differently from
  CPython's (`pop() takes at most 1 argument (2 given)` vs `pop expected
  at most 1 argument, got 2`).
- `print(a, b, c)` prints each argument as it is evaluated, so with a
  later argument raising, the planes have printed the earlier ones
  where CPython printed nothing (docs/python_differences.md).
- in the Rust oracle, `k: object = {}` keeps the raw dict where a box
  is needed (`{} in d` answers False for a needle read from such a
  name).
- `d |= None` dies on a signal where every other unsupported operand of
  `|` is a loud TypeError (`|` / `|=` on dicts and sets is not
  implemented: `d | {"b": 2}` refuses too) - the None-operand policy the
  repository owner has reserved.
- a DYNAMIC dict stores a None key (`d[None] = 2`: `None in d` is True,
  `len(d)` is 1) but prints itself as `{}`; `d.update([[None, 2]])`
  drops the pair silently.
- a set prints in insertion order (`{1}` after `update("ab")` prints
  `{1, 'a', 'b'}`, CPython hash order).
- other None arguments are loud with another text (`del xs[None]`,
  `chr(None)`, `int("5", None)` say `expected an int value`;
  `xs.index(2, None)` is refused with `must be str, not int`).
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

# ---------------------------------------------------------------------------
# 1. CPython raises: both planes raise the same error, same wording
# ---------------------------------------------------------------------------
UNHASHABLE_NEEDLE = [
    ("list_lit_in_dyn_dict", 'print([1, 2] in {"a": 1})\n'),
    ("dict_lit_in_dyn_dict", 'print({} in {"a": 1})\n'),
    ("not_in_dyn_dict", 'd = {"a": 1}\nprint([1] not in d)\n'),
    ("list_in_dyn_set", "print([1] in {1, 2})\n"),
    ("dict_in_dyn_set", "print({} in {1, 2})\n"),
    ("var_list_needle", 'xs = [1, 2]\nd = {"a": 1}\nprint(xs in d)\n'),
    ("obj_list_needle", 'k: object = [1]\nd = {"a": 1}\nprint(k in d)\n'),
    ("param_needle",
     'def f(k, d):\n    return k in d\nprint(f([1], {"a": 1}))\n'),
    ("param_dict_needle",
     'def f(k, d):\n    return k in d\nprint(f({}, {"a": 1}))\n'),
    ("elem_needle",
     'ks = [None, [1]]\nd = {"a": 1}\nprint(ks[0] in d)\nprint(ks[1] in d)\n'),
    ("comprehension_needle",
     'd = {"a": 1}\nprint([x for x in [1]] in d)\n'),
    ("tuple_with_list_in_dyn_dict", 'd = {(1, 2): 5}\nprint((1, [2]) in d)\n'),
    ("dict_get_list_key", 'd = {"a": 1}\nprint(d.get([1]))\n'),
    ("dict_pop_list_key", 'd = {"a": 1}\nprint(d.pop([1]))\n'),
    ("dyn_dict_store", "d = {}\nd[[1]] = 2\nprint(d)\n"),
    ("dyn_dict_store_dict_key", "d = {}\nd[{}] = 2\nprint(d)\n"),
    ("set_add", "s = {1}\ns.add([1])\nprint(s)\n"),
    ("set_discard", "s = {1, 2}\ns.discard([1])\nprint(s)\n"),
    ("typed_str_dict_var_needle",
     'xs = [1, 2]\nd: dict[str, int] = {"a": 1}\nprint(xs in d)\n'),
    ("typed_str_dict_obj_needle",
     'd: dict[str, int] = {"a": 1}\nk: object = [1]\nprint(k in d)\n'),
    ("typed_int_dict_obj_needle",
     'd: dict[int, int] = {1: 1}\nk: object = [1]\nprint(k in d)\n'),
    ("typed_param_needle",
     'd: dict[str, int] = {"a": 1}\ndef f(k):\n    return k in d\nprint(f([1]))\n'),
    ("typed_param_dict_needle",
     'd: dict[str, int] = {"a": 1}\ndef f(d, k):\n    return k in d\nprint(f(d, {}))\n'),
    ("typed_elem_needle",
     'd: dict[str, int] = {"a": 1}\nks = [None, [1]]\n'
     "for k in ks:\n    print(k in d)\n"),
    ("after_stdout",
     "print('a')\nprint('b')\nd = {'a': 1}\nprint([1] in d)\n"),
    ("effect_order",
     "def k():\n    print('key')\n    return [1]\n"
     "def d():\n    print('dict')\n    return {'a': 1}\nprint(k() in d())\n"),
]

# (id, source, error class) - a None key of a dict is a missing key
NONE_INDEX = [
    ("pop_none_lit", "xs = [1, 2, 3]\nprint(xs.pop(None))\n", "TypeError: "),
    ("pop_none_var", "xs = [1, 2, 3]\nn = None\nprint(xs.pop(n))\n", "TypeError: "),
    ("pop_none_param",
     "def f(xs, i):\n    return xs.pop(i)\nprint(f([1, 2, 3], None))\n", "TypeError: "),
    ("pop_none_obj",
     "def g() -> object:\n    return None\nxs = [1, 2, 3]\nprint(xs.pop(g()))\n",
     "TypeError: "),
    ("pop_none_elem", "ns = [None]\nxs = [1, 2, 3]\nprint(xs.pop(ns[0]))\n",
     "TypeError: "),
    ("pop_empty_none", "xs = []\nprint(xs.pop(None))\n", "TypeError: "),
    ("pop_str_index", 'xs = [1, 2, 3]\nprint(xs.pop("a"))\n', "TypeError: "),
    ("pop_float_index", "xs = [1, 2, 3]\nprint(xs.pop(1.5))\n", "TypeError: "),
    ("pop_list_index", "xs = [1, 2, 3]\nprint(xs.pop([1]))\n", "TypeError: "),
    ("pop_out_of_range", "xs = [1]\nprint(xs.pop(5))\n", "IndexError: "),
    ("pop_from_empty", "xs = []\nprint(xs.pop())\n", "IndexError: "),
    ("insert_none_lit", "xs = [1, 2, 3]\nxs.insert(None, 9)\nprint(xs)\n",
     "TypeError: "),
    ("insert_none_var", "xs = [1, 2, 3]\nn = None\nxs.insert(n, 9)\nprint(xs)\n",
     "TypeError: "),
    ("insert_none_param",
     "def f(xs, i):\n    xs.insert(i, 9)\n    return xs\nprint(f([1, 2, 3], None))\n",
     "TypeError: "),
    ("insert_str_index", 'xs = [1, 2, 3]\nxs.insert("a", 9)\nprint(xs)\n',
     "TypeError: "),
    ("insert_float_index", "xs = [1, 2, 3]\nxs.insert(1.5, 9)\nprint(xs)\n",
     "TypeError: "),
    ("pop_none_effect_order",
     "def i():\n    print('idx')\n    return None\nxs = [1, 2, 3]\nprint(xs.pop(i()))\n",
     "TypeError: "),
    ("typed_str_dict_pop_none_var",
     'd: dict[str, int] = {"a": 1}\nn = None\nprint(d.pop(n))\n', "KeyError: "),
    ("typed_int_dict_pop_none_var",
     "d: dict[int, int] = {1: 1}\nn = None\nprint(d.pop(n))\n", "KeyError: "),
    ("typed_int_dict_pop_none_literal",
     "d: dict[int, int] = {1: 1}\nprint(d.pop(None))\n", "KeyError: "),
    ("typed_str_dict_sub_none_var",
     'd: dict[str, int] = {"a": 1}\nn = None\nprint(d[n])\n', "KeyError: "),
    ("typed_int_dict_sub_none_var",
     "d: dict[int, int] = {1: 1}\nn = None\nprint(d[n])\n", "KeyError: "),
    ("typed_int_dict_sub_none_literal",
     "d: dict[int, int] = {1: 1}\nprint(d[None])\n", "KeyError: "),
    ("typed_str_dict_del_none_var",
     'd: dict[str, int] = {"a": 1}\nn = None\ndel d[n]\n', "KeyError: "),
    ("typed_str_dict_aug_none_var",
     'd: dict[str, int] = {"a": 1}\nn = None\nd[n] += 1\n', "KeyError: "),
    ("typed_str_dict_pop_none_param",
     'def f(d: dict[str, int], k):\n    return d.pop(k)\n'
     'd: dict[str, int] = {"a": 1}\nprint(f(d, None))\n', "KeyError: "),
    ("dyn_pop_none_lit", 'd = {"a": 1}\nprint(d.pop(None))\n', "KeyError: "),
    ("dyn_pop_none_var", 'd = {"a": 1}\nn = None\nprint(d.pop(n))\n', "KeyError: "),
    ("dyn_pop_none_param",
     'def f(d, k):\n    return d.pop(k)\nprint(f({"a": 1}, None))\n', "KeyError: "),
]

# (id, source, error class)
DICT_BAD_SOURCE = [
    # (a statically known wrong kind - a literal, a name of a known
    # scalar kind, a parameter always given one, the answer of a
    # function whose body says int, a function value - is a
    # compile-time refusal now: see REFUSED and REFUSED_OWN_NAME)
    ("elem", "xs = [5]\nprint(dict(xs[0]))\n", "TypeError: "),
    ("list_of_ints", "print(dict([1]))\n", "TypeError: "),
    ("list_two_ints", "print(dict([1, 2]))\n", "TypeError: "),
    ("list_int_after_pair", "print(dict([('a', 1), 2]))\n", "TypeError: "),
    ("str_two_chars", 'print(dict("ab"))\n', "ValueError: "),
    ("str_three_chars", 'print(dict("abc"))\n', "ValueError: "),
    ("pair_len1", "print(dict([(1,)]))\n", "ValueError: "),
    ("pair_len3", "print(dict([(1, 2, 3)]))\n", "ValueError: "),
    # a dynamic None meets the same rule (dict(None), the literal, is
    # refused at compile time - see REFUSED)
    ("none_var", "n = None\nprint(dict(n))\n", "TypeError: "),
    ("none_param", "def f(x):\n    return dict(x)\nprint(f(None))\n", "TypeError: "),
    ("none_elem", "ns = [None]\nprint(dict(ns[0]))\n", "TypeError: "),
    # the same source walk behind d.update(x): the argument count tells
    # `update()` (a no-op) from `update(None)` (which used to do nothing
    # too - a None box is the null pointer the ABI pads an omitted
    # argument with)
    ("update_none_lit", 'd = {"a": 1}\nd.update(None)\nprint(d)\n', "TypeError: "),
    ("update_none_var", 'd = {"a": 1}\nn = None\nd.update(n)\nprint(d)\n',
     "TypeError: "),
    ("update_none_param",
     'def f(x):\n    d = {"a": 1}\n    d.update(x)\n    return d\nprint(f(None))\n',
     "TypeError: "),
    ("update_int", 'd = {"a": 1}\nd.update(5)\nprint(d)\n', "TypeError: "),
    ("set_update_none", "s = {1}\nn = None\ns.update(n)\nprint(s)\n", "TypeError: "),
    ("set_update_int", "s = {1}\ns.update(5)\nprint(s)\n", "TypeError: "),
    ("set_update_float", "s = {1}\ns.update(3.5)\nprint(s)\n", "TypeError: "),
]

# a dynamic bound that is not an int: the run-time half of the
# slice-index rule
SLICE_BAD_BOUND = [
    ("dyn_str_bound", 'x: object = "a"\nxs = [1, 2, 3]\nprint(xs[x:2])\n'),
    ("dyn_float_bound", 'x: object = 1.5\ns = "abcde"\nprint(s[1:x])\n'),
]

# the step goes through the same rule: a dynamic step that is neither
# an int nor None is CPython's TypeError (a statically known one is
# refused at compile time - REFUSED), and 0 is its ValueError. The None
# call site keeps the parameter dynamic; it prints on its own line, so
# the planes' one-argument-at-a-time print is not what is compared
SLICE_BAD_STEP = [
    ("dyn_float_step",
     "def f(xs, k):\n    return xs[::k]\n"
     "print(f([1, 2, 3], None))\nprint(f([1, 2, 3], 1.5))\n", "TypeError: "),
    ("dyn_str_step",
     'def f(xs, k):\n    return xs[::k]\n'
     'print(f([1, 2, 3], None))\nprint(f([1, 2, 3], "a"))\n', "TypeError: "),
    ("dyn_list_step",
     "def f(xs, k):\n    return xs[::k]\n"
     "print(f([1, 2, 3], None))\nprint(f([1, 2, 3], [1]))\n", "TypeError: "),
    ("dyn_float_step_of_str",
     'def f(s, k):\n    return s[::k]\n'
     'print(f("abc", None))\nprint(f("abc", 1.5))\n', "TypeError: "),
    ("dyn_float_step_typed_list",
     "def f(xs: list[int], k):\n    return xs[::k]\n"
     "print(f([1, 2, 3], None))\nprint(f([1, 2, 3], 1.5))\n", "TypeError: "),
    ("dyn_float_step_typed_str",
     'def f(s: str, k):\n    return s[::k]\n'
     'print(f("abc", None))\nprint(f("abc", 1.5))\n', "TypeError: "),
    ("zero_step_lit", "xs = [1, 2, 3]\nprint(xs[::0])\n", "ValueError: "),
    ("zero_step_var", "xs = [1, 2, 3]\nn = 0\nprint(xs[::n])\n", "ValueError: "),
    ("zero_step_str", 'print("abc"[::0])\n', "ValueError: "),
    ("zero_step_typed_list", "xs: list[int] = [1, 2, 3]\nprint(xs[::0])\n",
     "ValueError: "),
]

RAISE_CASES = (
    [("unhash", cid, src, "TypeError: ") for cid, src in UNHASHABLE_NEEDLE]
    + [("index",) + case for case in NONE_INDEX]
    + [("dict",) + case for case in DICT_BAD_SOURCE]
    + [("slice", cid, src, "TypeError: ") for cid, src in SLICE_BAD_BOUND]
    + [("step",) + case for case in SLICE_BAD_STEP]
)

# ---------------------------------------------------------------------------
# 2. Values: byte for byte CPython's
# ---------------------------------------------------------------------------
MATCH_CPYTHON = [
    # --- hashable needles, and what was never wrong
    ("tuple_needle_dyn", "d = {(1, 2): 5}\nprint((1, 2) in d, (1, 3) in d)\n"),
    ("tuple_needle_typed",
     'd: dict[str, int] = {"a": 1}\nprint((1, 2) in d, () in d)\n'),
    ("none_needle",
     'd = {"a": 1}\ndt: dict[str, int] = {"a": 1}\n'
     "print(None in d, None not in d, None in dt)\n"),
    ("scalar_needles_typed_str_dict",
     'd: dict[str, int] = {"a": 1}\nprint("a" in d, "b" in d, 1 in d, True in d)\n'),
    ("scalar_needles_typed_int_dict",
     'd: dict[int, int] = {1: 1}\nprint(1 in d, 2 in d, "a" in d, None in d)\n'),
    ("typed_key_var",
     'd: dict[str, int] = {"a": 1}\nk: str = "a"\nnk: str = "zz"\n'
     "print(k in d, nk in d)\n"),
    ("list_container_needles",
     'xs = [1, 2]\nprint([1] in [[1], 2], 1 in xs, "a" in ["a"])\n'),
    ("set_scalar_needles",
     "s = {1, 2}\nprint(1 in s, 3 in s, (1, 2) in {(1, 2)})\n"),
    # --- pop / insert with an index that is an int, a bool, negative
    ("pop_no_index", "xs = [1, 2, 3]\nprint(xs.pop(), xs)\n"),
    ("pop_int_index", "xs = [1, 2, 3]\nprint(xs.pop(0), xs.pop(True), xs.pop(-1), xs)\n"),
    ("pop_negative_index", "xs = [1, 2, 3]\nprint(xs.pop(-1), xs.pop(-2), xs)\n"),
    ("pop_bool_index", "xs = [1, 2, 3]\nprint(xs.pop(True), xs.pop(False), xs)\n"),
    ("pop_param_int",
     "def f(xs, i):\n    return xs.pop(i)\nprint(f([1, 2, 3], 1))\n"),
    ("insert_int", "xs = [1, 2, 3]\nxs.insert(1, 8)\nxs.insert(-1, 9)\n"
     "xs.insert(99, 7)\nprint(xs)\n"),
    ("insert_bool", "xs = [1, 2, 3]\nxs.insert(True, 8)\nprint(xs)\n"),
    # --- typed dicts: str keys, and a None key that is an absent key
    ("typed_pop_str_key",
     'd: dict[str, int] = {"a": 1, "b": 2}\nprint(d.pop("a"), d.pop("zz", -1), d)\n'),
    ("typed_get_str_key",
     'd: dict[str, int] = {"a": 1}\nk: str = "a"\nprint(d.get(k), d.get("zz", 5))\n'),
    ("typed_pop_default_none_key",
     'd: dict[str, int] = {"a": 1}\nn = None\nprint(d.pop(n, -1))\n'),
    ("typed_get_none_key",
     'd: dict[str, int] = {"a": 1}\nn = None\nprint(d.get(n), d.get(n, 5))\n'),
    ("typed_int_dict_none_key_defaults",
     "d: dict[int, int] = {1: 1}\nn = None\n"
     "print(d.pop(n, -1), d.get(n), d.get(n, 5))\n"),
    ("typed_none_key_in_loop",
     'd: dict[str, int] = {"a": 1}\nfor k in [None, "a", None]:\n'
     "    print(d.get(k, -1))\n"),
    ("typed_pop_param_none_key",
     'def f(d: dict[str, int], n):\n    return d.pop(n, -1)\n'
     'd: dict[str, int] = {"a": 1}\nprint(f(d, None), f(d, "zz"))\n'),
    ("typed_get_param_none_key",
     'def f(d: dict[str, int], n):\n    return d.get(n)\n'
     'd: dict[str, int] = {"a": 1}\nprint(f(d, None), f(d, "a"))\n'),
    ("typed_mixed_keys",
     'd: dict[str, int] = {"a": 1}\nk: str = "a"\nn = None\n'
     "print(d.get(k), d.get(n, 5), d.pop(n, -1), k in d, n in d)\n"),
    ("dyn_pop_ok",
     'd = {"a": 1, "b": 2}\nprint(d.pop("a"), d.pop("zz", 0), d.pop(None, -1), d)\n'),
    ("dyn_get_none_key", 'd = {"a": 1}\nn = None\nprint(d.get(n), d.get(n, 5))\n'),
    # --- dict(x): a mapping, an iterable of pairs, keyword arguments
    ("dict_from_dict", 'd = {"a": 1}\ne = dict(d)\ne["b"] = 2\nprint(d, e)\n'),
    ("dict_from_dict_kw", 'd = {"a": 1}\nprint(dict(d, b=2), dict(d, a=5))\n'),
    ("dict_from_empty_list", 'print(dict([]), dict([("k", 3)]))\n'),
    ("dict_from_pairs", "print(dict([[1, 2], (3, 4)]), dict([(1, 2), (1, 3)]))\n"),
    ("dict_from_list_of_strs", 'print(dict(["ab", "cd"]))\n'),
    ("dict_no_args", "print(dict(), dict(a=1))\n"),
    ("dict_kw_only", "print(dict(a=1, b=2))\n"),
    ("dict_from_typed_dict", 'd: dict[str, int] = {"a": 1}\nprint(dict(d))\n'),
    ("dict_update_pairs",
     'd = {"a": 1}\nd.update([["b", 2]])\nd.update({"c": 3})\nprint(d)\n'),
    ("update_no_args", 'd = {"a": 1}\nd.update()\nprint(d)\n'),
    ("update_sources",
     'd = {"a": 1}\nd.update({"b": 2})\nd.update([("c", 3)])\nd.update([["d", 4]])\n'
     'd.update([["e", 5]])\nd.update()\nprint(d)\n'),
    ("set_update_sources",
     "s = {1}\ns.update()\ns.update([2])\ns.update((3,))\ns.update({4})\n"
     "print(s, len(s), 3 in s)\nt = set()\nt.update(\"ab\")\n"
     "print(len(t), \"a\" in t, \"c\" in t)\n"),
    ("dict_of_lists_of_pairs", 'print(dict([["a", 1], ["b", 2]]))\n'),
    # --- slices: None is an open end
    ("slice_none_lit_list",
     "xs = [1, 2, 3]\nprint(xs[None:2], xs[1:None], xs[None:None])\n"),
    ("slice_none_var_list", "xs = [1, 2, 3]\nn = None\nprint(xs[n:2], xs[1:n], xs[n:n])\n"),
    ("slice_none_step",
     "xs = [1, 2, 3]\nn = None\nprint(xs[n::-1], xs[::-1], xs[1:n:-1])\n"),
    ("slice_none_step2",
     "xs = [1, 2, 3, 4, 5]\nn = None\nprint(xs[n:n:2], xs[1:n:2], xs[n:3:2])\n"),
    ("slice_none_negative_hi",
     "xs = [1, 2, 3, 4]\nn = None\nprint(xs[:n], xs[:n:-1], xs[n:n:-2], xs[n:n])\n"),
    ("slice_none_typed_list",
     "xs: list[int] = [1, 2, 3]\nn = None\n"
     "print(xs[n:2], xs[1:n], xs[n::-1], xs[n:n:2])\n"),
    ("slice_none_typed_list_lit",
     "xs: list[int] = [1, 2, 3]\nprint(xs[None:2], xs[1:None], xs[None:None])\n"),
    ("slice_none_param",
     "def f(xs, i, j):\n    return xs[i:j]\n"
     "print(f([1, 2, 3], None, 2), f([1, 2, 3], 1, None))\n"),
    ("slice_none_param_typed",
     "def f(xs: list[int], i, j):\n    return xs[i:j]\n"
     "print(f([1, 2, 3], None, 2), f([1, 2, 3], 1, None))\n"),
    ("slice_none_param_step",
     "def f(xs, i, j, k):\n    return xs[i:j:k]\n"
     "print(f([1, 2, 3], None, None, -1), f([1, 2, 3, 4, 5], 1, None, 2))\n"),
    ("slice_none_elem", "ns = [None, 1]\nxs = [1, 2, 3]\nprint(xs[ns[0]:2])\n"),
    ("slice_none_str", 's = "abc"\nn = None\nprint(s[n:2], s[1:n], s[n:n])\n'),
    ("slice_none_str_lit",
     'print("abc"[None:2], "abc"[1:None], "abc"[None:None])\n'),
    ("slice_none_typed_str",
     's: str = "abc"\nn = None\nprint(s[n:2], s[1:n], s[n:n])\n'),
    ("slice_none_typed_str_lit",
     's: str = "abc"\nprint(s[None:2], s[1:None], s[None:None])\n'),
    ("slice_none_str_step",
     's: str = "abc"\nn = None\nprint(s[n::-1], s[1:n:-1], s[n:n:2])\n'),
    ("slice_none_str_step_lit",
     'print("abc"[None:None:2], "abc"[None:None:-1], "abc"[1:None:-1])\n'),
    ("slice_none_param_str",
     'def f(s, i, j):\n    return s[i:j]\n'
     'print(f("abc", None, 2), f("abc", 1, None))\n'),
    ("slice_none_param_typed_str",
     'def f(s: str, i, j):\n    return s[i:j]\n'
     'print(f("abc", None, 2), f("abc", 1, None))\n'),
    ("slice_none_tuple",
     "t = (1, 2, 3)\nn = None\nprint(t[n:2], t[1:n], t[n::-1])\n"),
    ("slice_none_big_bounds",
     's: str = "hello"\nn = None\nprint(s[n:99], s[-99:n], s[n:-1], s[1:n])\n'),
    ("slice_none_in_loop",
     "def f(xs, n):\n    out = []\n    for i in range(4):\n"
     "        out.append(xs[n:i])\n        out.append(xs[i:n])\n    return out\n"
     "print(f([1, 2, 3], None))\n"),
    ("slice_none_other_kinds",
     'a: list[str] = ["a", "b", "c"]\nf: list[float] = [1.5, 2.5, 3.5]\nn = None\n'
     "print(a[n:2], a[1:n], f[n:n], f[n::-1])\n"),
    ("slice_none_function_bounds",
     "def lo():\n    return None\ndef hi():\n    return 2\nxs = [1, 2, 3]\n"
     "print(xs[lo():hi()], xs[hi():lo():-1], xs[lo():lo():-1])\n"),
    ("slice_none_after_stdout",
     'print("before")\nxs = [1, 2, 3]\nn = None\nprint(xs[:n:-3])\n'),
    ("slice_none_key_view",
     'd: dict[str, int] = {"ab": 1, "cd": 2, "xa": 3, "b": 4}\ns = "xab"\n'
     "print(d[s[None:2]], d[s[1:None]], d[s[1:None:1]], d[s[2:None]])\n"),
    ("slice_none_key_view_dyn",
     'd: dict[str, int] = {"ab": 1, "cd": 2, "xa": 3, "d": 4, "a": 5, "bcd": 6}\n'
     's = "xabcd"\ni = 1\nn = None\n'
     "print(d[s[i:2]], d[s[1:i + 2]], d[s[n:2]], d[s[2:None]], "
     "d.get(s[i:None], -1), d.get(s[n:None], -1))\n"),
    # --- slices with int / bool bounds: unchanged
    ("slice_int_bounds",
     "xs = [1, 2, 3, 4, 5]\nprint(xs[1:3], xs[:2], xs[3:], xs[::2], xs[::-1], xs[-2:])\n"),
    ("slice_int_bounds_str",
     's = "abcde"\nprint(s[1:3], s[:2], s[3:], s[::2], s[::-1], s[-2:])\n'),
    ("slice_bool_bounds", "xs = [1, 2, 3]\nprint(xs[True:2], xs[False:2])\n"),
    ("slice_var_int_bounds",
     's = "abcde"\ni = 1\nj = 4\nprint(s[i:j], s[i:], s[:j])\n'),
    ("slice_step_one_literal",
     'xs: list[int] = [1, 2, 3, 4, 5]\nprint(xs[1:4:1], "abcde"[1:4:1])\n'),
    ("slice_steps_keep_working",
     "xs = [1, 2, 3, 4, 5]\nprint(xs[::2], xs[::-1], xs[1:4:1], xs[True::2])\n"),
    # --- a None STEP is the step 1 (CPython: `xs[::None]` is `xs[::1]`),
    # the literal and a None box alike; lists and strings, typed and
    # dynamic, with and without explicit bounds. It used to be the loud
    # `TypeError: expected an int value`
    ("none_step_list_lit",
     "xs = [1, 2, 3]\n"
     "print(xs[::None], xs[None:2:None], xs[1:None:None], xs[None:None:None])\n"),
    ("none_step_list_var",
     "xs = [1, 2, 3]\nn = None\nprint(xs[::n], xs[n:2:n], xs[1:n:n], xs[n:n:n])\n"),
    ("none_step_probe_wg6",
     "xs = [1, 2, 3]\n"
     "print(xs[None:2], xs[1:None], xs[None:None], "
     "xs[::None] if False else xs[None:2:None])\n"),
    ("none_step_int_bounds",
     "xs = [1, 2, 3, 4, 5]\n"
     "print(xs[1:4:None], xs[1::None], xs[:3:None], xs[-2::None], xs[:-1:None])\n"),
    ("none_step_empty", 'print([][::None], [][1:2:None], ""[::None])\n'),
    ("none_step_typed_list",
     "xs: list[int] = [1, 2, 3]\nn = None\n"
     "print(xs[::None], xs[1:None:None], xs[::n], xs[1:n:n], xs[n:2:n])\n"),
    ("none_step_other_elem_kinds",
     'ws: list[str] = ["a", "b", "c"]\nf: list[float] = [1.5, 2.5, 3.5]\nn = None\n'
     "print(ws[::None], f[1::n], f[::-1])\n"),
    ("none_step_param",
     "def f(xs, k):\n    return xs[::k]\n"
     "print(f([1, 2, 3], None), f([1, 2, 3], 2), f([1, 2, 3], -1), "
     "f([1, 2, 3], True))\n"),
    ("none_step_param_bounds",
     "def f(xs, i, j, k):\n    return xs[i:j:k]\n"
     "print(f([1, 2, 3, 4, 5], None, None, None), "
     "f([1, 2, 3, 4, 5], 1, None, None), f([1, 2, 3, 4, 5], None, 3, None))\n"),
    ("none_step_call",
     'def g():\n    print("g")\n    return None\nxs = [1, 2, 3]\nprint(xs[::g()])\n'),
    ("none_step_in_loop",
     "xs = [1, 2, 3]\nfor x in xs[::None]:\n    print(x)\n"
     "print([x for x in xs[::None]])\n"),
    ("none_step_str_lit",
     'print("abcde"[::None], "abcde"[1:None:None], "abcde"[None:3:None], '
     '"abcde"[::-1])\n'),
    ("none_step_str_var",
     's = "abcde"\nn = None\nprint(s[::None], s[1:4:None], s[::n], s[1:4:n], s[n:3:n])\n'),
    ("none_step_str_utf8",
     's = "aébcdè"\nn = None\nprint(s[::None], s[1::None], s[::n], s[::-1])\n'),
    ("none_step_typed_str",
     's: str = "abcde"\nn = None\n'
     "print(s[::None], s[1:None:None], s[None:3:None], s[::n], s[1:4:n], s[n:3:n])\n"),
    ("none_step_typed_str_utf8",
     's: str = "aébcdè"\nn = None\nprint(s[::None], s[1::None], s[::n])\n'),
    ("none_step_str_param",
     'def f(s, k):\n    return s[1:4:k]\n'
     'print(f("abcde", None), f("abcde", 2), f("abcde", -1))\n'),
    ("none_step_typed_str_param",
     'def f(s: str, k):\n    return s[::k]\n'
     'print(f("abcde", None), f("abcde", 2), f("aébcdè", None))\n'),
    ("none_step_tuple", "t = (1, 2, 3)\nn = None\nprint(t[::None], t[::n], t[1::None])\n"),
    # ... as a dict key too: the view of the base's bytes, the counting
    # idiom, membership and a store
    ("none_step_key_view",
     'd: dict[str, int] = {"ab": 1, "bcd": 6, "bd": 7}\ns = "xabcde"\nn = None\n'
     "print(d[s[1:3:None]], d[s[2:5:None]], d[s[2:5:1]], d[s[2:5:n]], "
     "d.get(s[1:3:None], -1))\n"),
    ("none_step_key_view_counting",
     'd: dict[str, int] = {"bcd": 1}\ns = "abcdef"\nn = None\n'
     "d[s[1:4:None]] = d.get(s[1:4:None], 0) + 1\n"
     "d[s[1:4:n]] = d.get(s[1:4:n], 0) + 1\n"
     'print(d.get("bcd", -1))\n'),
    ("none_step_membership_key",
     'd: dict[str, int] = {"bcd": 1, "bd": 7}\ns = "abcdef"\nn = None\n'
     "print(s[1:4:None] in d, s[1:3:None] in d, s[1:4:n] in d, s[1:4:2] in d)\n"),
    ("none_step_store_key",
     'd: dict[str, int] = {"bcd": 1, "bd": 7}\ns = "abcdef"\nn = None\n'
     "d[s[1:4:None]] = 5\nd[s[1:4:n]] = 6\nprint(d.get(\"bcd\", -1), d.get(\"bd\", -1))\n"),
    # an int step next to a None one: unchanged
    ("none_step_keeps_int_steps",
     "xs = [1, 2, 3, 4, 5]\nn = 2\nprint(xs[::n], xs[1::n], xs[::-n], xs[::True])\n"),
    # --- function values: equal iff they denote the same function
    ("fn_eq_alias",
     "def mk():\n    return 1\nf = mk\ng = f\nprint(f == g, f != g, f == mk, f != mk)\n"),
    ("fn_eq_self", "def mk():\n    return 1\nf = mk\nprint(f == f, f != f)\n"),
    ("fn_eq_two_functions",
     "def a():\n    return 1\ndef b():\n    return 2\ndef c():\n    return 1\n"
     "x = a\ny = b\nz = a\nprint(x == y, x == z, y == z, x != z, y != c)\n"),
    ("fn_eq_param",
     "def mk():\n    return 1\ndef same(x, y):\n    return x == y\n"
     "print(same(mk, mk), same(mk, 1))\n"),
    ("fn_eq_param_diff",
     "def a():\n    return 1\ndef b():\n    return 2\ndef same(x, y):\n"
     "    return x == y\nprint(same(a, b), same(b, b))\n"),
    ("fn_eq_assigned_in_fn",
     "def mk():\n    return 1\ndef f():\n    g = mk\n    return g == mk\n"
     "g = mk\nprint(f(), g == mk)\n"),
    ("fn_eq_in_list",
     "def mk():\n    return 1\nf = mk\nprint([f] == [mk], [f] == [1], f in [mk], f in [1])\n"),
    ("fn_eq_dict_value",
     'def mk():\n    return 1\nf = mk\nprint({"k": f} == {"k": mk})\n'),
    ("fn_vs_none", "def mk():\n    return 1\nf = mk\nprint(f == None, f != None)\n"),
    ("fn_vs_int", 'def mk():\n    return 1\nf = mk\nprint(f == 1, f != 1, f == "a")\n'),
    ("fn_hash_key",
     "def mk():\n    return 1\nf = mk\ng = f\nd = {f: 7}\n"
     "print(g in d, d[g], d == {g: 7}, len(d))\n"),
    ("fn_hash_key_two",
     "def a():\n    return 1\ndef b():\n    return 2\nx = a\ny = b\nd = {x: 1}\n"
     "print(y in d, x in d, d.pop(y, -1), d.pop(x))\n"),
    ("fn_set",
     "def mk():\n    return 1\nf = mk\ng = f\ns = {f}\n"
     "print(g in s, f in s, len(s), g == f)\n"),
]

# ---------------------------------------------------------------------------
# 3. Compile-time refusals, the same words on both planes
# ---------------------------------------------------------------------------
REFUSED = [
    # dict() of a statically known non-iterable: the builtin kind gate
    # refuses it at the call site in CPython's words (the art of the
    # run-time error is the same; only its moment moves)
    ("dict_int_lit", "print(dict(5))\n", "'int' object is not iterable"),
    ("dict_float_lit", "print(dict(1.5))\n", "'float' object is not iterable"),
    ("dict_bool_lit", "print(dict(True))\n", "'bool' object is not iterable"),
    ("dict_int_var", "x = 5\nprint(dict(x))\n", "'int' object is not iterable"),
    ("dict_param", "def f(x):\n    return dict(x)\nprint(f(5))\n",
     "'int' object is not iterable"),
    ("dict_int_obj", "def g() -> object:\n    return 5\nprint(dict(g()))\n",
     "'int' object is not iterable"),
    ("dict_after_stdout", "print('a')\nprint(dict(5))\n",
     "'int' object is not iterable"),
    ("dict_effect_order",
     "def a():\n    print('arg')\n    return 5\nprint(dict(a()))\n",
     "'int' object is not iterable"),
    ("typed_needle_list_lit", 'd: dict[str, int] = {"a": 1}\nprint([1] in d)\n',
     "unhashable type: 'list'"),
    ("typed_needle_dict_lit", "d: dict[int, int] = {1: 1}\nprint({} in d)\n",
     "unhashable type: 'dict'"),
    ("typed_needle_not_in", 'd: dict[str, int] = {"a": 1}\nprint([1] not in d)\n',
     "unhashable type: 'list'"),
    ("typed_needle_comprehension",
     'd: dict[str, int] = {"a": 1}\nprint([x for x in [1]] in d)\n',
     "unhashable type: 'list'"),
    ("typed_needle_typed_list",
     'd: dict[str, int] = {"a": 1}\nxs: list[int] = [1]\nprint(xs in d)\n',
     "unhashable type: 'list'"),
    ("typed_needle_typed_dict",
     "d: dict[int, int] = {1: 1}\ne: dict[int, int] = {1: 1}\nprint(e in d)\n",
     "unhashable type: 'dict'"),
    # ... and no key of a typed dict's operation either (the tag check
    # used to say "expected str key" at run time)
    ("typed_pop_list_key", 'd: dict[str, int] = {"a": 1}\nprint(d.pop([1]))\n',
     "unhashable type: 'list'"),
    ("typed_get_list_key", 'd: dict[str, int] = {"a": 1}\nprint(d.get([1]))\n',
     "unhashable type: 'list'"),
    ("typed_get2_list_key", 'd: dict[str, int] = {"a": 1}\nprint(d.get([1], 5))\n',
     "unhashable type: 'list'"),
    ("typed_setdefault_list_key",
     'd: dict[str, int] = {"a": 1}\nprint(d.setdefault([1], 5))\n',
     "unhashable type: 'list'"),
    ("typed_sub_list_key", 'd: dict[str, int] = {"a": 1}\nprint(d[[1]])\n',
     "unhashable type: 'list'"),
    ("typed_del_list_key", 'd: dict[str, int] = {"a": 1}\ndel d[[1]]\n',
     "unhashable type: 'list'"),
    ("typed_aug_list_key", 'd: dict[str, int] = {"a": 1}\nd[[1]] += 1\n',
     "unhashable type: 'list'"),
    ("typed_store_list_key", 'd: dict[int, int] = {1: 1}\nd[[1]] = 2\n',
     "unhashable type: 'list'"),
    ("typed_count_list_key",
     'd: dict[str, int] = {"a": 1}\nd[[1]] = d.get([1], 0) + 1\n',
     "unhashable type: 'list'"),
    ("typed_typed_list_key",
     'd: dict[str, int] = {"a": 1}\nxs: list[int] = [1]\nprint(d.get(xs))\n',
     "unhashable type: 'list'"),
    ("dict_none_literal", "print(dict(None))\n",
     "'NoneType' object is not iterable"),
    ("slice_float_bound", "xs = [1, 2, 3]\nprint(xs[1.0:2])\n",
     "slice indices must be integers or None or have an __index__ method"),
    ("slice_float_bound_typed", "xs: list[int] = [1, 2, 3]\nprint(xs[1.0:2])\n",
     "slice indices must be integers or None or have an __index__ method"),
    ("slice_float_bound_str", 's = "abc"\nprint(s[1:2.0])\n',
     "slice indices must be integers or None or have an __index__ method"),
    ("slice_str_bound", 'xs = [1, 2, 3]\nprint(xs["a":2])\n',
     "slice indices must be integers or None or have an __index__ method"),
    ("slice_str_bound_of_str_param",
     'def f(s: str, i):\n    return s[i:2]\nprint(f("abc", "a"))\n',
     "slice indices must be integers or None or have an __index__ method"),
    # the step goes through the same rule: a float or a str step is
    # refused like a bound (`xs[::1.0]` used to be `xs[::1]`). A None
    # step is the step 1 - MATCH_CPYTHON
    ("slice_float_step", "xs = [1, 2, 3, 4, 5]\nprint(xs[::1.0])\n",
     "slice indices must be integers or None or have an __index__ method"),
    ("slice_float_step_typed_str", 'print("abcde"[::1.0])\n',
     "slice indices must be integers or None or have an __index__ method"),
    ("slice_float_step_var",
     "xs: list[int] = [1, 2, 3]\nf = 1.0\nprint(xs[::f])\n",
     "slice indices must be integers or None or have an __index__ method"),
    ("slice_str_step", 'xs = [1, 2, 3]\ns = "a"\nprint(xs[::s])\n',
     "slice indices must be integers or None or have an __index__ method"),
    # ... as a dict key too (the key view's step gate used to read the
    # float literal 1.0 as the int 1), and through a parameter whose
    # only call site supplies a float
    ("slice_float_step_key_view", 's = "abcde"\nd = {"ab": 1}\nprint(d[s[0:2:1.0]])\n',
     "slice indices must be integers or None or have an __index__ method"),
    ("slice_float_step_param",
     "def f(xs, k: object):\n    return xs[::k]\nprint(f([1, 2, 3], 1.5))\n",
     "slice indices must be integers or None or have an __index__ method"),
]

# loud, whatever the wording: `pop` with two arguments on a list (a
# list takes no default - `xs.pop(0, None)` used to pop), and the None
# literal index of a TYPED list (a refusal the converter already had)
LOUD_ONLY = [
    ("pop_two_args", "xs = [1, 2, 3]\nprint(xs.pop(0, 9))\n", "TypeError: "),
    ("pop_index_and_none_default", "xs = [1, 2, 3]\nprint(xs.pop(0, None))\n",
     "TypeError: "),
    ("typed_list_pop_none_literal",
     "xs: list[int] = [1, 2, 3]\nprint(xs.pop(None))\n", "TypeError: "),
    ("pop_no_args_on_dict", 'd = {"a": 1}\nprint(d.pop())\n', "TypeError: "),
]

# (id, source, CPython's error - "" when CPython answers a value)
# The None LITERAL as a key of a str-keyed typed dict meets the str-key
# check first (`None cannot be used as str`, a refusal both planes already
# had) where CPython raises KeyError: None - or, for `get`, answers None.
# A DYNAMIC None key takes the paths the tables above pin.
NONE_LITERAL_STR_KEY = [
    ("sub_none_literal", 'd: dict[str, int] = {"a": 1}\nprint(d[None])\n',
     "KeyError: None"),
    ("del_none_literal", 'd: dict[str, int] = {"a": 1}\ndel d[None]\n',
     "KeyError: None"),
    ("pop_none_literal", 'd: dict[str, int] = {"a": 1}\nprint(d.pop(None))\n',
     "KeyError: None"),
    ("get_none_literal", 'd: dict[str, int] = {"a": 1}\nprint(d.get(None))\n', ""),
]

# ---------------------------------------------------------------------------
# 4. Real ASan on the run-time-checked paths: passing and panicking
# ---------------------------------------------------------------------------
ASAN_CASES = [
    # pyobj_hash_key
    ("asan_unhash_list_in_dyn_dict", 'd = {"a": 1}\nprint([1, 2] in d)\n'),
    ("asan_unhash_typed_dyn_needle",
     'xs = [1, 2]\nd: dict[str, int] = {"a": 1}\nprint(xs in d)\n'),
    ("asan_unhash_tuple_elem", "d = {(1, 2): 5}\nprint((1, [2]) in d)\n"),
    ("asan_hashable_tuple", "d = {(1, 2): 5}\nprint((1, 2) in d, (1, 3) in d)\n"),
    ("asan_unhash_set_discard", "s = {1, 2}\ns.discard([1])\nprint(s)\n"),
    ("asan_unhash_dict_store", "d = {}\nd[[1]] = 2\nprint(d)\n"),
    ("asan_none_needle", 'd = {"a": 1}\nprint(None in d)\n'),
    ("asan_unhash_pop_list_key", 'd = {"a": 1}\nprint(d.pop([1]))\n'),
    # pyobj_int_arg / the pop dispatch
    ("asan_pop_none", "xs = [1, 2, 3]\nprint(xs.pop(None))\n"),
    ("asan_pop_none_var", "xs = [1, 2, 3]\nn = None\nprint(xs.pop(n))\n"),
    ("asan_insert_none", "xs = [1, 2, 3]\nxs.insert(None, 9)\nprint(xs)\n"),
    ("asan_insert_str", 'xs = [1, 2, 3]\nxs.insert("a", 9)\nprint(xs)\n'),
    ("asan_pop_insert_pass",
     "xs = [1, 2, 3]\nxs.insert(1, 9)\nprint(xs.pop(0), xs.pop(), xs)\n"),
    ("asan_pop_out_of_range", "xs = [1]\nprint(xs.pop(5))\n"),
    ("asan_typed_pop_none_key",
     'd: dict[str, int] = {"a": 1}\nn = None\nprint(d.pop(n))\n'),
    ("asan_typed_get_none_key",
     'd: dict[str, int] = {"a": 1}\nn = None\n'
     "print(d.get(n), d.get(n, 5), d.pop(n, -1))\n"),
    ("asan_typed_sub_none_key",
     'd: dict[str, int] = {"a": 1}\nn = None\nprint(d[n])\n'),
    ("asan_dyn_pop_none", 'd = {"a": 1}\nprint(d.pop(None))\n'),
    ("asan_dyn_pop_none_default", 'd = {"a": 1}\nn = None\nprint(d.pop(n, -1))\n'),
    ("asan_pop_no_index", "xs = [1, 2, 3]\nprint(xs.pop(), xs)\n"),
    # dict_update's validation
    ("asan_dict_list", "print(dict([1]))\n"),
    ("asan_dict_str_one_char", 'print(dict("a"))\n'),
    ("asan_dict_pass",
     'd = {"a": 1}\nprint(dict(d), dict(d, b=2), dict([]), dict([("k", 3)]))\n'),
    ("asan_dict_list_of_strs", 'print(dict(["ab", "cd"]))\n'),
    # pyobj_update_dispatch's source check
    ("asan_update_none", 'd = {"a": 1}\nn = None\nd.update(n)\nprint(d)\n'),
    ("asan_set_update_none", "s = {1}\nn = None\ns.update(n)\nprint(s)\n"),
    ("asan_set_update_int", "s = {1}\ns.update(5)\nprint(s)\n"),
    ("asan_update_pass",
     'd = {"a": 1}\nd.update({"b": 2})\nd.update([("c", 3)])\nd.update()\n'
     "print(d)\ns = {1}\ns.update([2])\ns.update()\nprint(s)\n"),
    # pyobj_fn_eq
    ("asan_fn_eq",
     "def a():\n    return 1\ndef b():\n    return 2\nf = a\ng = f\n"
     "print(f == g, f == b, f != b, f in [b, a])\n"),
    # the step read through pyobj_index_arg (a None box is the step 1)
    ("asan_slice_none_step",
     "xs = [1, 2, 3]\nn = None\nprint(xs[::None], xs[::n], xs[1:None:n], xs[::2])\n"),
    ("asan_slice_none_step_str",
     's: str = "aébcd"\nn = None\nprint(s[::None], s[::n], s[1:3:n], s[::-1])\n'),
    ("asan_slice_typed_list_none_step",
     "xs: list[int] = [1, 2, 3]\nn = None\nprint(xs[::n], xs[n:2:n], xs[1:n:n])\n"),
    ("asan_slice_bad_step",
     "def f(xs, k):\n    return xs[::k]\n"
     "print(f([1, 2, 3], None))\nprint(f([1, 2, 3], 1.5))\n"),
    ("asan_slice_zero_step", "xs = [1, 2, 3]\nprint(xs[::0])\n"),
]

# every changed shape in one module: the two converter planes must
# emit the same bytes for it (the ll gate's comparison, off the corpus)
ALL_SHAPES_SRC = (
    "def same(f, g):\n    return f == g\n"
    "def pop_it(xs, i):\n    return xs.pop(i)\n"
    "def cut(xs, i, j, k):\n    return xs[i:j:k]\n"
    "def mk(n):\n    return n\n"
    'd = {"a": 1}\n'
    "n = None\n"
    "print(n in d, (1, 2) in d)\n"
    "print(d.get(n), d.get(n, 5), d.pop(n, -1))\n"
    "xs = [1, 2, 3]\n"
    "print(pop_it(xs, 1), xs, cut(xs, n, 2, 1), cut(xs, 1, n, 1), cut(xs, n, n, -1))\n"
    "print(cut(xs, n, 2, n), cut(xs, 1, None, 2))\n"
    'ts: str = "abcde"\n'
    "print(ts[::None], ts[1:None:None], ts[::n], ts[n:2:n])\n"
    'dt: dict[str, int] = {"bcd": 6, "bd": 7}\n'
    "print(dt[ts[1:4:None]], dt.get(ts[1:4:n], -1))\n"
    'dt: dict[str, int] = {"a": 1}\n'
    'k: object = "a"\n'
    "print(k in dt, dt.get(n), dt.pop(n, -1))\n"
    'print(dict(d), dict(d, b=2), dict([("k", 3)]))\n'
    'd.update({"c": 3})\nd.update()\ns = {1}\ns.update([2])\ns.update()\n'
    "print(d, s)\n"
    "f = mk\ng = f\n"
    "print(same(f, g), same(f, same), f in [g])\n"
)

# the modules the structural assertions read
STRUCT_MEMBER_SRC = ('xs = [1, 2]\nd: dict[str, int] = {"a": 1}\n'
                     'k: object = [1]\nprint(xs in d, "a" in d, k in d)\n')
STRUCT_POP_SRC = "xs = [1, 2, 3]\nn = None\nprint(xs.pop(None), xs.pop())\n"
STRUCT_TYPED_POP_SRC = 'd: dict[str, int] = {"a": 1}\nn = None\nprint(d.pop(n))\n'
STRUCT_TYPED_GET_SRC = 'd: dict[str, int] = {"a": 1}\nn = None\nprint(d.get(n, 5))\n'
STRUCT_UPDATE_SRC = (
    'd = {"a": 1}\nn = None\nd.update({"b": 2})\nd.update(n)\nd.update()\nprint(d)\n')
STRUCT_CUT_SRC = (
    "def cut(xs, i, j, k):\n    return xs[i:j:k]\n"
    "n = None\nxs = [1, 2, 3]\n"
    "print(cut(xs, n, 2, 1), cut(xs, 1, n, 1), cut(xs, n, n, -1))\n")
# the step: a dynamic one (read by the slice-index rule), the None
# literal and the int literal 1 (the same const), on a list and on a
# typed str
STRUCT_STEP_SRC = (
    "def cut(xs, k):\n    return xs[::k]\n"
    "def one(xs):\n    return xs[::None]\n"
    "def one_int(xs):\n    return xs[::1]\n"
    "n = None\nxs = [1, 2, 3]\n"
    "print(cut(xs, n), cut(xs, 2), one(xs), one_int(xs))\n"
    's: str = "abcde"\n'
    "print(s[::None], s[::n], s[::1])\n")
STRUCT_PLAIN_SRC = "xs = [1, 2, 3]\nprint(xs[0])\n"
STRUCT_TAGGED_SRC = 'n: int = 3\nv: Json = json_int(n * 2)\nprint(json_tag(v), n)\n'

STRUCT_SOURCES = [
    ("member", STRUCT_MEMBER_SRC), ("pop", STRUCT_POP_SRC),
    ("typed_pop", STRUCT_TYPED_POP_SRC), ("typed_get", STRUCT_TYPED_GET_SRC),
    ("update", STRUCT_UPDATE_SRC),
    ("cut", STRUCT_CUT_SRC), ("step", STRUCT_STEP_SRC),
    ("plain", STRUCT_PLAIN_SRC),
    ("tagged", STRUCT_TAGGED_SRC),
]

_LINE_SUFFIX = re.compile(r" \(line \d+\)$")
_PATH_PREFIX = re.compile(r"^Error building \S+: ")
_ERR_CLASS = re.compile(r"^[A-Za-z]+Error: ")
# an instruction with an SSA result: %".N" = <opcode ...>
_SSA = r'^%"\.\d+" = '
_BOX = r'\{i32, i8\*\}\* %"\.\d+"'  # an anonymous PObj* register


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


def _norm_refusal(msg):
    """Strip the plane-specific wrappers (`Error building <path>: ` on
    the Python plane, the `TypeError: ` of the twin's top-level printer)
    so both planes' refusal bodies compare directly."""
    return refusal_words(
        _ERR_CLASS.sub("", _PATH_PREFIX.sub("", (msg or "").strip())).strip())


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
        assert panic == c_err, f"{cid} [{plane}]: {panic!r} != CPython {c_err!r}"
        assert prefix == c_out, (
            f"{cid} [{plane}]: stdout before the error {prefix!r} != "
            f"CPython {c_out!r}")


@pytest.fixture(scope="module")
def plain_results():
    """CPython and both compiled planes for every non-ASan program, and
    CPython for the ASan programs."""
    sem._ensure_siluc1()
    jobs = {}
    for group, cid, src, _exc in RAISE_CASES:
        jobs[(group, cid)] = src
    for group, cases in (("ok", MATCH_CPYTHON),
                         ("only", LOUD_ONLY), ("refuse", REFUSED),
                         ("refuse_own", REFUSED_OWN_NAME),
                         ("strkey", NONE_LITERAL_STR_KEY),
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


@pytest.mark.parametrize("group,cid,src,exc", RAISE_CASES,
                         ids=[f"{g}:{c}" for g, c, _s, _e in RAISE_CASES])
def test_cpython_raises_and_both_planes_say_the_same(plain_results, group, cid,
                                                     src, exc):
    _assert_cpythons_error(plain_results[(group, cid)], cid, exc)


REFUSED_OWN_NAME = [
    # a function value passed where an iterable goes: the typed planes
    # know the argument's slot kind (object) and name it, CPython names
    # the value ("function"); both say "... object is not iterable"
    ("dict_fn_arg", "def f():\n    return 0\nprint(dict(f))\n",
     "'object' object is not iterable", "object is not iterable"),
]


@pytest.mark.parametrize("cid,src,text,cpython_tail", REFUSED_OWN_NAME,
                         ids=[c[0] for c in REFUSED_OWN_NAME])
def test_a_compile_time_refusal_naming_the_slot_kind(plain_results, cid, src,
                                                     text, cpython_tail):
    res = plain_results[("refuse_own", cid)]
    c_rc, _c_out, c_err = res["cpy"]
    assert c_rc != 0 and c_err.endswith(cpython_tail), (
        f"{cid}: CPython's error is {c_err!r}, not ...{cpython_tail!r}")
    msgs = {}
    for plane in PLANES:
        rc, out = res[plane]
        assert rc is None, (
            f"{cid} [{plane}]: expected a compile-time refusal, got "
            f"rc={rc} out={out!r}")
        msgs[plane] = _norm_refusal(out)
        assert msgs[plane] == text, (
            f"{cid} [{plane}]: refusal {msgs[plane]!r} != {text!r}")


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


@pytest.mark.parametrize("cid,src,text", REFUSED,
                         ids=[c[0] for c in REFUSED])
def test_compile_time_refusals_agree_with_cpython_and_each_other(
        plain_results, cid, src, text):
    """CPython raises the same error at run time; both planes refuse
    before running anything and word it the same."""
    res = plain_results[("refuse", cid)]
    c_rc, _c_out, c_err = res["cpy"]
    assert c_rc != 0 and c_err.endswith(text), (
        f"{cid}: CPython's error is {c_err!r}, not ...{text!r}")
    msgs = {}
    for plane in PLANES:
        rc, out = res[plane]
        assert rc is None, (
            f"{cid} [{plane}]: expected a compile-time refusal, got "
            f"rc={rc} out={out!r}")
        msgs[plane] = _norm_refusal(out)
        assert msgs[plane] == text, (
            f"{cid} [{plane}]: refusal {msgs[plane]!r} != {text!r}")
    assert msgs["python"] == msgs["selfhosted"]


@pytest.mark.parametrize("cid,src,cpy_error", NONE_LITERAL_STR_KEY,
                         ids=[c[0] for c in NONE_LITERAL_STR_KEY])
def test_a_none_literal_str_key_is_refused_before_the_operation_runs(
        plain_results, cid, src, cpy_error):
    """A documented difference, pinned: both planes refuse the None
    literal as a str key at compile time - never a value, never a
    crash - with the same words."""
    res = plain_results[("strkey", cid)]
    c_rc, _c_out, c_err = res["cpy"]
    assert (c_rc != 0) == bool(cpy_error) and c_err == cpy_error, res["cpy"]
    for plane in PLANES:
        rc, out = res[plane]
        assert rc is None, (
            f"{cid} [{plane}]: expected a compile-time refusal, got "
            f"rc={rc} out={out!r}")
        assert _norm_refusal(out) == "None cannot be used as str", out


@pytest.mark.parametrize("cid,src,exc", LOUD_ONLY,
                         ids=[c[0] for c in LOUD_ONLY])
@pytest.mark.parametrize("plane", PLANES)
def test_wrong_arity_and_typed_none_stay_loud(plain_results, cid, src, exc, plane):
    """CPython raises; the plane refuses at compile time or at run time -
    never a value. (The wording of the pop arity error is not
    CPython's: a documented difference, not asserted here.)"""
    res = plain_results[("only", cid)]
    assert res["cpy"][0] != 0 and res["cpy"][2].startswith(exc), res["cpy"]
    rc, out = res[plane]
    assert rc is None or rc > 0, f"{cid} [{plane}]: got a value: {out!r}"
    if rc is None:
        assert _norm_refusal(out), out
    else:
        assert _split_runtime_panic(out)[1].startswith(exc), out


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
        assert c_err.startswith(("TypeError: ", "ValueError: ",
                                 "KeyError: ", "IndexError: ")), c_err
        assert result.returncode is not None and result.returncode > 0, (
            f"{cid} [{plane}]: expected the loud error, got {result.returncode}")
        prefix, panic = _split_runtime_panic(out)
        assert (prefix, panic) == (c_out, c_err), (
            f"{cid} [{plane}]: {(prefix, panic)!r} != CPython {(c_out, c_err)!r}")


# ---------------------------------------------------------------------------
# 6. Structure of the emitted code
# ---------------------------------------------------------------------------
def _function_text(ll, name):
    """(the define line, the body) of `define ... @"name"(...)`."""
    m = re.search(r'^(define [^\n]*@"%s"\([^\n]*)\n\{\n(.*?)\n\}\n'
                  % re.escape(name), ll, re.S | re.M)
    assert m, f"function {name} is not emitted"
    return m.group(1), m.group(2)


def _args(sig):
    """The parameter registers of a define line, in order."""
    return re.findall(r'(%"\.\d+")', sig)


_LABEL = re.compile(r"^[A-Za-z$._0-9-]+:$")


def _blocks(body):
    """{label: [stripped instruction lines]} of a function body, in
    textual order. The block before the first label (LLVM's implicit
    entry block) is `"entry"`; a block's lines run up to its
    terminator, branches included."""
    out = {"entry": []}
    last = out["entry"]
    for raw in body.split("\n"):
        line = raw.strip()
        if not line:
            continue
        if _LABEL.match(line):
            last = out.setdefault(line[:-1], [])
        else:
            last.append(line)
    if not out["entry"]:
        del out["entry"]
    return out


def _entry(blocks):
    """The block a function starts in."""
    return blocks["entry"] if "entry" in blocks else blocks[next(iter(blocks))]


def _typed(reg):
    """A PObj* operand as the .ll text spells it."""
    return "{i32, i8*}* " + reg


def _count_calls(blocks, call):
    """How many instructions of a body are `call` (with a result)."""
    return sum(_rhs(ln).startswith(call) for ln in _all(blocks) if " = call " in ln)


def _rhs(line):
    """The right-hand side of an instruction that defines a register."""
    return line.split(" = ", 1)[1]


def _all(blocks):
    """Every instruction line of a body, textual order."""
    return [ln for lines in blocks.values() for ln in lines]


def _global_text(ll, name):
    m = re.search(r'^@"%s" = constant \[\d+ x i8\] c"(.*)"$' % re.escape(name),
                  ll, re.M)
    assert m, f"string global {name} is not defined"
    text = m.group(1)
    assert text.endswith("\\00"), (name, text)
    return text[:-3].replace('\\"', '"').replace("\\\\", "\\")


def _message_text(lines, ll):
    """The text of the first string global a block references."""
    for line in lines:
        m = re.search(r'\* @"(str\.[^"]+)"', line)
        if m:
            return _global_text(ll, m.group(1))
    raise AssertionError(f"no message in {lines}")


def _defined(block, reg):
    """The right-hand side that defines register `reg` in `block`."""
    found = [ln.split(" = ", 1)[1] for ln in block if ln.startswith(reg + " = ")]
    assert len(found) == 1, (reg, found)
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
    with open(os.path.join(REPO, "reference", "rust", "const_prefix.ll"),
              encoding="utf-8") as h:
        const = h.read()
    with open(os.path.join(REPO, "reference", "rust", "tagged_prefix.ll"),
              encoding="utf-8") as h:
        return const, h.read()


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_the_dict_probe_checks_its_key_first(modules, plane):
    ll = modules["plain"][plane]
    sig, body = _function_text(ll, "dict_find_probe")
    args = _args(sig)
    assert len(args) == 3, sig
    assert _entry(_blocks(body))[0] == (
        f'call void @"pyobj_hash_key"({_typed(args[1])})')
    # every path into a dynamic dict's table goes through the probe
    for name in ("pyobj_dict_eq", "dict_get_or", "dict_set", "dict_pop",
                 "dict_pop_def", "dict_setdefault", "pyobj_contains",
                 "pyobj_subscript"):
        _sig, caller = _function_text(ll, name)
        assert 'call i64 @"dict_find_probe"(' in caller, name


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_pyobj_hash_key_never_reads_through_a_null_box(modules, plane):
    ll = modules["plain"][plane]
    sig, body = _function_text(ll, "pyobj_hash_key")
    blocks = _blocks(body)
    key = _args(sig)[0]
    # the null test is the ONLY thing the entry block does
    entry = _entry(blocks)
    assert len(entry) == 2, entry
    assert re.match(_SSA + r'icmp ne \{i32, i8\*\}\* ' + re.escape(key)
                    + r', null$', entry[0]), entry
    assert entry[1].endswith(', label %"hk_have", label %"hk_ok"'), entry[1]
    # the tag word is addressed only behind it
    have = blocks["hk_have"]
    assert _rhs(have[0]) == (f'getelementptr {{i32, i8*}}, {{i32, i8*}}* {key}, '
                             'i32 0, i32 0'), have
    tag = re.match(r'^(%"\.\d+") = load i32, i32\* %"\.\d+"$', have[1])
    assert tag, have[1]
    for value in (4, 5, 8):
        assert f'icmp eq i32 {tag.group(1)}, {value}' in [
        _rhs(ln) for ln in have if " = " in ln], have
    assert have[-1].endswith(
        ', label %"hk_bad", label %"hk_tuple_chk"'), have[-1]
    assert blocks["hk_tuple_chk"][-1].endswith(
        ', label %"hk_tuple", label %"hk_ok"')
    # a tuple is checked through its elements, by this same function
    loop = blocks["hk_body"]
    elem = re.match(r'^(%"\.\d+") = load \{i32, i8\*\}\*, \{i32, i8\*\}\*\* ', loop[1])
    assert elem, loop
    assert loop[2] == f'call void @"pyobj_hash_key"({{i32, i8*}}* {elem.group(1)})', loop
    assert body.count('call void @"pyobj_hash_key"(') == 1
    # the only payload read is the tuple's own (its length and items)
    payload = [_rhs(ln) for ln in _all(blocks) if "i32 0, i32 1" in ln]
    assert payload == [f'getelementptr {{i32, i8*}}, {{i32, i8*}}* {key}, '
                       'i32 0, i32 1'], payload
    assert "i32 0, i32 1" in blocks["hk_tuple"][0]
    # ONE error block: CPython's message, then no way out
    bad = blocks["hk_bad"]
    assert re.fullmatch(r'call void @"pyobj_panic_fmt"\(' + _BOX
                        + r', i8\* %"\.\d+", i8\* %"\.\d+"\)', bad[2]), bad
    assert bad[-1] == "unreachable"
    assert [ln for ln in _all(blocks) if ln == "unreachable"] == ["unreachable"]
    assert _message_text(bad, ll) == "TypeError: unhashable type: '%s'"


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_sets_and_discard_check_their_item(modules, plane):
    ll = modules["plain"][plane]
    sig, body = _function_text(ll, "pyobj_contains")
    item = _args(sig)[1]
    # the set case IS the check; the scan a list gets follows it
    assert _blocks(body)["set_case"] == [
        f'call void @"pyobj_hash_key"({_typed(item)})',
        'br label %"list_case"'], _blocks(body)["set_case"]
    # no other case of it does (a dict's probe checks for itself; a
    # list compares by equality)
    assert body.count('call void @"pyobj_hash_key"(') == 1
    sig, body = _function_text(ll, "pyobj_set_discard")
    entry = _blocks(body)["sd_entry"]
    assert _rhs(entry[0]).startswith("getelementptr ")
    assert entry[1].startswith('call void @"pyobj_require_tag"(')
    assert entry[2] == (
        f'call void @"pyobj_hash_key"({_typed(_args(sig)[1])})'), entry[:3]
    assert not any(" = load " in ln for ln in entry[:3]), entry[:3]


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_a_typed_dict_membership_checks_its_dynamic_needle(modules, plane):
    """`xs in d` and `k in d` (dynamic needles) open their mbr_nn block
    with the check; `"a" in d` (a string constant, a str box by
    construction) emits no check at all - the pinned corpus sites stay
    byte-identical."""
    _sig, body = _function_text(modules["member"][plane], "main")
    blocks = _blocks(body)
    lines = _all(blocks)
    guards = [i for i, ln in enumerate(lines)
              if re.match(r'^br i1 %"\.\d+", label %"mbr_nn(\.\d+)?", '
                          r'label %"mbr_merge(\.\d+)?"$', ln)]
    assert len(guards) == 3, guards
    checked = []
    for i in guards:
        # the needle box's null test - never a tag word - is all that
        # opens the block
        test = re.match(r'^(%"\.\d+") = icmp ne \{i32, i8\*\}\* (%"\.\d+"), '
                        r'null$', lines[i - 1])
        assert test, lines[i - 1:i + 1]
        flag, box = test.groups()
        assert lines[i].startswith(f'br i1 {flag}, '), lines[i]
        assert re.match(_SSA + r'(load|call) ', lines[i - 2]), lines[i - 2]
        target = re.search(r'label %"(mbr_nn(?:\.\d+)?)"', lines[i]).group(1)
        first = blocks[target][0]
        if first.startswith('call void @"pyobj_hash_key"('):
            assert first == f'call void @"pyobj_hash_key"({_typed(box)})', first
            checked.append(target)
    assert len(checked) == 2, checked
    assert body.count('call void @"pyobj_hash_key"(') == 2


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_the_index_argument_check_comes_first(modules, plane):
    ll = modules["plain"][plane]
    sig, body = _function_text(ll, "pyobj_int_arg")
    blocks = _blocks(body)
    arg = re.escape(_args(sig)[0])
    entry = _entry(blocks)
    assert len(entry) == 2, entry
    assert re.match(_SSA + r'icmp ne \{i32, i8\*\}\* ' + arg + r', null$',
                    entry[0]), entry
    assert entry[1].endswith(
        ', label %"int_arg_have", label %"int_arg_bad"'), entry[1]
    bad = blocks["int_arg_bad"]
    assert bad[-1] == "unreachable"
    assert _message_text(bad, ll) == (
        "TypeError: '%s' object cannot be interpreted as an integer")
    # the tag is read only behind the null test
    have = blocks["int_arg_have"]
    assert re.fullmatch(r'getelementptr \{i32, i8\*\}, \{i32, i8\*\}\* ' + arg
                        + r', i32 0, i32 0', _rhs(have[0])), have
    assert have[-1].endswith(
        ', label %"int_arg_ok", label %"int_arg_bad"'), have[-1]
    assert blocks["int_arg_ok"] == ["ret void"]
    # list_insert: right after the receiver's own gate, before any load
    sig, ins = _function_text(ll, "list_insert")
    entry = _entry(_blocks(ins))
    assert entry[1].startswith('call void @"pyobj_require_tag"('), entry[:3]
    assert entry[2] == (
        f'call void @"pyobj_int_arg"({_typed(_args(sig)[1])})'), entry[:3]
    assert not any(" = load " in ln for ln in entry[:3]), entry[:3]
    # the pop dispatch's index path too - and only that path: with no
    # index given there is nothing to check
    sig, pop = _function_text(ll, "pyobj_pop_dispatch")
    blocks = _blocks(pop)
    assert blocks["pop_bounds"][0] == (
        f'call void @"pyobj_int_arg"({_typed(_args(sig)[1])})'), blocks["pop_bounds"]
    assert not any("pyobj_int_arg" in ln for ln in blocks["pop_idx"])
    assert pop.count('call void @"pyobj_int_arg"(') == 1


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_the_pop_dispatch_is_told_how_many_arguments_were_given(modules, plane):
    """`xs.pop(None)` and `xs.pop()` pass the same null box for the
    index: only the count tells them apart."""
    _sig, body = _function_text(modules["pop"][plane], "main")
    calls = re.findall(
        r'call \{i32, i8\*\}\* @"pyobj_pop_dispatch"\(\{i32, i8\*\}\* %"\.\d+", '
        r'\{i32, i8\*\}\* null, \{i32, i8\*\}\* null, i64 (\d)\)', body)
    assert calls == ["1", "0"], calls
    ll = modules["plain"][plane]
    sig, pop = _function_text(ll, "pyobj_pop_dispatch")
    blocks = _blocks(pop)
    count = re.escape(_args(sig)[3])
    # a list takes one argument at most, a dict needs its key
    cmps = [m.groups() for ln in _all(blocks)
            for m in [re.match(r'%"\.\d+" = icmp (\w+) i64 ' + count
                               + r', (\d+)$', ln)] if m]
    assert ("sgt", "1") in cmps and ("eq", "0") in cmps, cmps
    for label in ("pop_two_args", "pop_no_key"):
        blk = blocks[label]
        assert len(blk) == 3 and blk[-1] == "unreachable", blk
        assert _message_text(blk, ll).startswith("TypeError: pop"), blk
    # no index given: the last element; an index: checked, then unboxed
    assert blocks["pop_form"][-1].endswith(
        ', label %"pop_idx", label %"pop_bounds"')
    assert blocks["pop_idx"][-1] == 'br label %"pop_bad"'
    assert blocks["pop_bounds"][-1] == 'br label %"pop_bad"'
    # CPython's two IndexErrors, each on its own condition
    assert _message_text(blocks["pop_empty"], ll) == (
        "IndexError: pop from empty list")
    assert _message_text(blocks["pop_range"], ll) == (
        "IndexError: pop index out of range")
    assert blocks["pop_bad"][-1].endswith(
        ', label %"pop_empty", label %"pop_range_chk"'), blocks["pop_bad"]
    assert blocks["pop_range_chk"][-1].endswith(
        ', label %"pop_ok", label %"pop_range"')
    # the 2-arg domain: a list never pops, whatever the default is
    _sig, popd = _function_text(ll, "pyobj_pop_def_dispatch")
    list_case = _blocks(popd)["list_case"]
    assert len(list_case) == 3 and list_case[-1] == "unreachable", list_case
    assert _message_text(list_case, ll).startswith("TypeError: pop")


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_a_none_key_of_a_typed_dict_is_answered_before_its_tag_is_read(
        modules, plane):
    for name, answer in (("typed_pop", "raise"), ("typed_get", "default")):
        ll = modules[name][plane]
        _sig, body = _function_text(ll, "main")
        blocks = _blocks(body)
        lines = _all(blocks)
        guard = next(i for i, ln in enumerate(lines)
                     if ln.endswith(', label %"dk_none", label %"dk_have"'))
        box = re.match(_SSA + r'icmp eq \{i32, i8\*\}\* (%"\.\d+"), null$',
                       lines[guard - 1])
        assert box, lines[guard - 1]
        flag = re.match(r'^(%"\.\d+") = ', lines[guard - 1]).group(1)
        assert lines[guard].startswith(f'br i1 {flag}, '), lines[guard]
        # the key box: loaded, then immediately tested - and since the
        # statement began (its line marker) no tag word was addressed
        assert re.match(_SSA + r'load \{i32, i8\*\}\*, \{i32, i8\*\}\*\* '
                        + r'@"[^"]+"$', lines[guard - 2]), lines[guard - 2]
        marker = max(i for i, ln in enumerate(lines[:guard])
                     if ln.startswith("store i64 ") and "__silu_line" in ln)
        assert not any("i32 0, i32 0" in ln or " = load i32," in ln
                       for ln in lines[marker + 1:guard - 1]), lines[marker:guard]
        # the tag word is addressed only inside the guarded block
        have = blocks["dk_have"]
        assert _rhs(have[0]) == (f'getelementptr {{i32, i8*}}, {{i32, i8*}}* '
                                f'{box.group(1)}, i32 0, i32 0'), have
        assert _rhs(have[1]).startswith("load i32,"), have[:2]
        none = blocks["dk_none"]
        if answer == "raise":
            # KeyError: None, and no way to the continuation
            assert none[-1] == "unreachable", none
            assert not any("dk_merge" in ln for ln in none), none
            assert _message_text(none, ll) == "KeyError: None"
        else:
            # the None key is an absent key: the operation's own default
            assert none == ['br label %"dk_merge"'], none
            merge = blocks["dk_merge"]
            assert re.match(_SSA + r'phi  i64 \[%"\.\d+", %"key_str_ok(\.\d+)?"\], '
                            r'\[5, %"dk_none"\]$', merge[0]), merge[:2]


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_dict_update_validates_its_source(modules, plane):
    ll = modules["plain"][plane]
    sig, body = _function_text(ll, "dict_update")
    blocks = _blocks(body)
    src = re.escape(_args(sig)[1])
    entry = _entry(blocks)
    assert len(entry) == 2, entry
    assert re.match(_SSA + r'icmp eq \{i32, i8\*\}\* ' + src + r', null$',
                    entry[0]), entry
    assert entry[1].endswith(
        ', label %"upd_not_iterable", label %"upd_have_src"'), entry[1]
    # the source's tag word is addressed only behind the null test
    assert _rhs(blocks["upd_have_src"][0]) == (
        f'getelementptr {{i32, i8*}}, {{i32, i8*}}* {_args(sig)[1]}, i32 0, i32 0'
    ), blocks["upd_have_src"][:2]
    bad = blocks["upd_not_iterable"]
    assert bad[-1] == "unreachable", bad
    assert _message_text(bad, ll) == "TypeError: '%s' object is not iterable"
    # every element of a pair sequence is loaded and null-tested before
    # anything else is read of it
    pair = blocks["upd_pair_body"]
    assert len(pair) == 4, pair
    elem = re.match(r'^(%"\.\d+") = load \{i32, i8\*\}\*, \{i32, i8\*\}\*\* '
                    + r'%"\.\d+"$', pair[1])
    assert elem, pair[1]
    assert re.fullmatch(r'%"\.\d+" = icmp eq \{i32, i8\*\}\* '
                        + re.escape(elem.group(1)) + r', null', pair[2]), pair
    assert pair[3].endswith(', label %"upd_pair_bad", label %"upd_pair_have"'), pair[3]
    # ... and its tag word only inside the guarded block
    assert _rhs(blocks["upd_pair_have"][0]) == (
        f'getelementptr {{i32, i8*}}, {{i32, i8*}}* {elem.group(1)}, i32 0, i32 0'
    ), blocks["upd_pair_have"][:2]
    # CPython's three messages
    assert _message_text(blocks["upd_pair_bad"], ll) == (
        "TypeError: cannot convert dictionary update sequence element #%lld "
        "to a sequence")
    assert _message_text(blocks["upd_pair_len_bad"], ll) == (
        "ValueError: dictionary update sequence element #%lld has length "
        "%lld; 2 is required")
    assert 'call void @"dict_set"(' in body


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_the_update_dispatch_is_told_how_many_arguments_were_given(modules, plane):
    """`d.update()` and `d.update(None)` pass the same null box for the
    source: only the count tells them apart. A dict hands its source to
    dict_update, which validates it; a set reads the source's tag only
    behind its own null test."""
    _sig, body = _function_text(modules["update"][plane], "main")
    calls = re.findall(
        r'call \{i32, i8\*\}\* @"pyobj_update_dispatch"\(\{i32, i8\*\}\* %"\.\d+", '
        r'(\{i32, i8\*\}\* [^,]+), i64 (\d)\)', body)
    assert [given for _src, given in calls] == ["1", "1", "0"], calls
    assert calls[-1][0] == "{i32, i8*}* null", calls
    ll = modules["plain"][plane]
    sig, upd = _function_text(ll, "pyobj_update_dispatch")
    assert re.search(r'i64 %"\.\d+"\)$', sig), sig
    dst, src, count = _args(sig)
    blocks = _blocks(upd)
    entry = blocks["entry"]
    assert len(entry) == 4, entry
    assert _rhs(entry[0]).startswith("getelementptr "), entry
    assert entry[1].startswith('call void @"pyobj_require_tag"('), entry
    assert _rhs(entry[2]) == f'icmp eq i64 {count}, 0', entry
    assert entry[3].endswith(
        ', label %"ud_noop", label %"ud_have_src"'), entry[3]
    assert blocks["ud_noop"] == [f'ret {{i32, i8*}}* {dst}']
    assert blocks["ud_dict"] == [
        f'call void @"dict_update"({_typed(dst)}, {_typed(src)})',
        f'ret {{i32, i8*}}* {dst}'], blocks["ud_dict"]
    # a set: the source is null-tested before anything reads it
    set_blk = blocks["ud_set"]
    assert len(set_blk) == 2, set_blk
    assert _rhs(set_blk[0]) == f'icmp ne {{i32, i8*}}* {src}, null', set_blk
    assert set_blk[1].endswith(
        ', label %"ud_src_tag", label %"ud_not_iterable"'), set_blk[1]
    assert _rhs(blocks["ud_src_tag"][0]) == (
        f'getelementptr {{i32, i8*}}, {{i32, i8*}}* {src}, i32 0, i32 0'
    ), blocks["ud_src_tag"][:2]
    bad = blocks["ud_not_iterable"]
    assert bad[-1] == "unreachable", bad
    assert _message_text(bad, ll) == "TypeError: '%s' object is not iterable"
    assert _rhs(blocks["ud_iter"][0]).startswith('call {i32, i8*}* @"pyobj_iter_keys"('), blocks["ud_iter"]


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_a_none_slice_bound_opens_the_end(modules, plane):
    """Each dynamic bound is read by pyobj_index_arg (None answers the
    open bound, anything but an int is CPython's TypeError); the null
    test right after it tells the boxed slice helper the bound was not
    given."""
    ll = modules["cut"][plane]
    _sig, body = _function_text(ll, "cut")
    entry = _entry(_blocks(body))
    call = entry[-2]
    result = re.match(
        r'(%"\.\d+") = call \{i32, i8\*\}\* @"pyobj_slice_any"\((.*)\)$', call)
    assert result, entry[-2:]
    assert entry[-1] == f'ret {{i32, i8*}}* {result.group(1)}', entry[-2:]
    ops = re.fullmatch(
        r'\{i32, i8\*\}\* %"\.\d+", i64 (%"\.\d+"), i64 (%"\.\d+"), '
        r'i64 (%"\.\d+"), i1 (%"\.\d+"), i1 (%"\.\d+")', result.group(2))
    assert ops, call
    for value, flag, slot in ((ops.group(1), ops.group(4), "i"),
                              (ops.group(2), ops.group(5), "j")):
        # the bound's value: the box, read through the one slice-index
        # rule; the flag: that same box's null test
        rule = re.fullmatch(
            r'call i64 @"pyobj_index_arg"\(\{i32, i8\*\}\* (%"\.\d+"), '
            r'i64 0\)', _defined(entry, value))
        assert rule, (value, _defined(entry, value))
        box = rule.group(1)
        assert _defined(entry, box) == f'load {{i32, i8*}}*, {{i32, i8*}}** %"{slot}"'
        assert _defined(entry, flag) == f'icmp ne {{i32, i8*}}* {box}, null'
    # an int step is a plain int: the parameter's i64 slot, read as is
    # (a dynamic step: the next test)
    assert _defined(entry, ops.group(3)) == 'load i64, i64* %"k"'
    # the rule itself
    sig, idx = _function_text(ll, "pyobj_index_arg")
    blocks = _blocks(idx)
    arg = re.escape(_args(sig)[0])
    entry = _entry(blocks)
    assert len(entry) == 2, entry
    assert re.match(_SSA + r'icmp eq \{i32, i8\*\}\* ' + arg + r', null$',
                    entry[0]), entry
    assert entry[1].endswith(', label %"ia_null", label %"ia_have"'), entry[1]
    # None answers the caller's open bound; anything else must be an int
    assert blocks["ia_null"] == [f'ret i64 {_args(sig)[1]}']
    assert blocks["ia_bad"][-1] == "unreachable"
    assert _message_text(blocks["ia_bad"], ll) == (
        "TypeError: slice indices must be integers or None or have an "
        "__index__ method")


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_a_none_step_is_the_step_one(modules, plane):
    """The step of a slice is read by the slice-index rule too. A
    dynamic one is `pyobj_index_arg(box, 1)`: the None value is the step
    1, as CPython reads it. The None LITERAL is the same const 1 as the
    int literal 1, so it takes the unstepped form everywhere - a typed
    str slices through rawstr_slice, as `s[::1]` does."""
    ll = modules["step"][plane]
    rule = 'call i64 @"pyobj_index_arg"('
    # a dynamic step: the box read by the rule, after the receiver
    _sig, body = _function_text(ll, "cut")
    blocks = _blocks(body)
    entry = _entry(blocks)
    result = re.match(
        r'(%"\.\d+") = call \{i32, i8\*\}\* @"pyobj_slice_any"\((.*)\)$',
        entry[-2])
    assert result, entry[-2:]
    assert entry[-1] == f'ret {{i32, i8*}}* {result.group(1)}', entry[-2:]
    ops = re.fullmatch(
        r'\{i32, i8\*\}\* (%"\.\d+"), i64 0, i64 0, i64 (%"\.\d+"), '
        r'i1 false, i1 false', result.group(2))
    assert ops, entry[-2]
    assert _defined(entry, ops.group(1)) == (
        'load {i32, i8*}*, {i32, i8*}** %"xs"')
    step = re.fullmatch(
        r'call i64 @"pyobj_index_arg"\(\{i32, i8\*\}\* (%"\.\d+"), i64 1\)',
        _defined(entry, ops.group(2)))
    assert step, _defined(entry, ops.group(2))
    assert _defined(entry, step.group(1)) == (
        'load {i32, i8*}*, {i32, i8*}** %"k"')
    assert _rhs(entry[-3]) == _defined(entry, ops.group(2)), entry[-4:]
    assert _count_calls(blocks, rule) == 1
    # the None literal and the int literal 1: one const, no rule call
    for fn in ("one", "one_int"):
        _sig, body = _function_text(ll, fn)
        blocks = _blocks(body)
        entry = _entry(blocks)
        m = re.fullmatch(
            r'(%"\.\d+") = call \{i32, i8\*\}\* @"pyobj_slice_any"\('
            r'\{i32, i8\*\}\* (%"\.\d+"), i64 0, i64 0, i64 1, '
            r'i1 false, i1 false\)', entry[-2])
        assert m, (fn, entry[-2:])
        assert entry[-1] == f'ret {{i32, i8*}}* {m.group(1)}', (fn, entry[-2:])
        assert _count_calls(blocks, rule) == 0, fn
    # a typed str: `s[::None]` and `s[::1]` are the same rawstr_slice;
    # only `s[::n]` boxes through pyobj_str_slice, its step read by the rule
    _sig, body = _function_text(ll, "main")
    blocks = _blocks(body)
    entry = _entry(blocks)
    assert len(blocks) == 1, list(blocks)
    assert _count_calls(blocks, 'call i8* @"rawstr_slice"(') == 2
    assert _count_calls(blocks, 'call {i32, i8*}* @"pyobj_str_slice"(') == 1
    stepped = [ln for ln in entry
               if 'call {i32, i8*}* @"pyobj_str_slice"(' in ln]
    m = re.fullmatch(
        r'%"\.\d+" = call \{i32, i8\*\}\* @"pyobj_str_slice"\('
        r'\{i32, i8\*\}\* %"\.\d+", i64 0, i64 0, i64 (%"\.\d+"), '
        r'i1 false, i1 false\)', stepped[0])
    assert m, stepped
    step = re.fullmatch(
        r'call i64 @"pyobj_index_arg"\(\{i32, i8\*\}\* (%"\.\d+"), i64 1\)',
        _defined(entry, m.group(1)))
    assert step, _defined(entry, m.group(1))
    assert _defined(entry, step.group(1)) == (
        'load {i32, i8*}*, {i32, i8*}** @"n"')
    assert _count_calls(blocks, rule) == 1


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_function_boxes_compare_by_the_function_they_denote(modules, plane):
    ll = modules["plain"][plane]
    sig, body = _function_text(ll, "pyobj_fn_eq")
    blocks = _blocks(body)
    a, b = _args(sig)
    # the first thing the function does is ask both boxes which
    # function they denote: no payload is read before the indexes are
    # known to be equal
    entry = _entry(blocks)
    assert len(entry) == 4, entry
    for line, box in zip(entry, (a, b)):
        assert re.fullmatch(r'%"\.\d+" = call i64 @"pyobj_fn_index"\('
                            + r'\{i32, i8\*\}\* ' + re.escape(box) + r'\)', line), line
    assert entry[3].endswith(
        ', label %"fn_eq_idx_ok", label %"fn_eq_merge"'), entry[3]
    assert _count_calls(blocks, 'call i64 @"pyobj_fn_index"(') == 2
    assert _count_calls(blocks, 'call {i32, i8*}* @"pyobj_fn_self"(') == 2
    # ... and then only the receivers they are bound to are compared
    ok = blocks["fn_eq_idx_ok"]
    selfs = []
    for line, box in zip(ok, (a, b)):
        m = re.fullmatch(r'(%"\.\d+") = call \{i32, i8\*\}\* @"pyobj_fn_self"\('
                         + r'\{i32, i8\*\}\* ' + re.escape(box) + r'\)', line)
        assert m, line
        selfs.append(m.group(1))
    assert f'icmp eq {{i32, i8*}}* {selfs[0]}, {selfs[1]}' in [
        ln.split(" = ", 1)[1] for ln in ok if " = icmp " in ln], ok
    # one way out: the identity answer merged over every path
    merge = blocks["fn_eq_merge"]
    assert len(merge) == 2 and merge[1].startswith("ret i1 "), merge
    assert re.fullmatch(
        r'phi  i1 \[0, %"fn_eq_entry"\], \[%"\.\d+", %"fn_eq_recv_null"\], '
        r'\[%"\.\d+", %"fn_eq_recv_tags"\], \[%"\.\d+", %"fn_eq_recv_inst"\]',
        _rhs(merge[0])), merge
    assert merge[1] == f'ret i1 {merge[0].split(" = ", 1)[0]}'
    # no other block returns
    assert sum(ln.startswith("ret ") for ln in _all(blocks)) == 1
    # the deep equality hands a pair of function boxes to it
    _sig, deep = _function_text(ll, "pyobj_deep_eq")
    blocks = _blocks(deep)
    assert blocks["dict_gate"][-1].endswith(
        ', label %"dict_eq", label %"fn_gate"'), blocks["dict_gate"]
    gate = blocks["fn_gate"]
    assert len(gate) == 1, gate
    cond = re.fullmatch(r'br i1 (%"\.\d+"), label %"fn_eq", label %"eq_false"',
                        gate[0])
    assert cond, gate
    # ... whichever of the two operands is the function box pair
    assert re.fullmatch(r'icmp eq i32 %"\.\d+", 7',
                        _defined(blocks["dict_gate"], cond.group(1)))
    assert re.fullmatch(r'call i1 @"pyobj_fn_eq"\(' + _BOX + r', ' + _BOX + r'\)',
                        _rhs(blocks["fn_eq"][0])), blocks["fn_eq"]
    # == / != answer it directly (negated for !=)
    for name, negated in (("pyobj_eq", False), ("pyobj_ne", True)):
        _sig, cmp_body = _function_text(ll, name)
        blocks = _blocks(cmp_body)
        assert blocks["fn_gate"][-1].endswith(
            ', label %"fn_op", label %"error"'), blocks["fn_gate"]
        op = blocks["fn_op"]
        assert re.fullmatch(r'call i1 @"pyobj_fn_eq"\(' + _BOX + r', ' + _BOX
                            + r'\)', _rhs(op[0])), op
        assert len(op) == (4 if negated else 3), op
        value = op[0].split(" = ")[0]
        rest = [ln.split(" = ", 1)[1] for ln in op[1:-1]]
        if negated:
            assert rest[0] == f'xor i1 {value}, -1', op
        else:
            assert rest == [f'call {{i32, i8*}}* @"create_bool"(i1 {value})'], op
        assert re.fullmatch(r'call \{i32, i8\*\}\* @"create_bool"\(i1 %"\.\d+"\)',
                            rest[-1]), op
        assert op[-1] == f'ret {{i32, i8*}}* {op[-2].split(" = ")[0]}', op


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
def test_the_new_runtime_lives_in_the_prefix(modules, snapshot, plane):
    """The Rust oracle emits `snapshot + user functions` for a plain
    program: every runtime function a user program can reach, its
    string globals included, has to be inside the snapshot - and the
    new ones come BEFORE pyobj_pow, the LAST function of the const
    prefix (a global first created after it falls outside)."""
    const, tagged = snapshot
    defines = [(m.start(), m.group(1))
               for m in re.finditer(r'^define [^\n]*?"([^"]+)"\(', const, re.M)]
    names = [n for _at, n in defines]
    pow_at = max(at for at, n in defines if n == "pyobj_pow")
    for name in ("pyobj_hash_key", "pyobj_int_arg", "pyobj_fn_eq",
                 "dict_update", "list_insert", "pyobj_pop_dispatch",
                 "pyobj_pop_def_dispatch", "pyobj_update_dispatch",
                 "pyobj_index_arg", "dict_find_probe"):
        assert name in names, name
    for name in ("pyobj_hash_key", "pyobj_int_arg", "pyobj_fn_eq",
                 "dict_update"):
        assert next(at for at, n in defines if n == name) < pow_at, name
    assert const[pow_at:].rstrip("\n").endswith("}"), (
        "the const prefix must end on pyobj_pow's closing brace")
    assert const.rindex('" = constant') < pow_at, (
        "a global after the last function would not reach a plain "
        "program of the Rust oracle")

    norm = _host_independent(const)
    plain = _host_independent(modules["plain"][plane])
    assert plain.startswith(norm + "\n")
    # what follows the snapshot is user code, never a runtime global
    assert plain[len(norm) + 1:].startswith("define "), (
        plain[len(norm) - 80:len(norm) + 120])
    tagged_mod = _host_independent(modules["tagged"][plane])
    assert tagged_mod.startswith(norm + "\n" + _host_independent(tagged) + "\n")


def test_the_prefix_check_is_host_independent():
    """The same assertion with a linux header in place of the mac one."""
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
    for name, _src in STRUCT_SOURCES:
        ll = modules[name][plane]
        used = set(re.findall(r'@"(str\.[^"]+)"', ll))
        defined = set(re.findall(r'^@"(str\.[^"]+)" = ', ll, re.M))
        assert used <= defined, (name, sorted(used - defined))


def test_both_planes_emit_the_same_bytes_for_the_changed_shapes():
    conv = ap.plane_ll("conv", ALL_SHAPES_SRC.encode("utf-8"))
    pyll = ap.plane_ll("pyll", ALL_SHAPES_SRC.encode("utf-8"))
    assert conv.rstrip("\n") == pyll.rstrip("\n")
