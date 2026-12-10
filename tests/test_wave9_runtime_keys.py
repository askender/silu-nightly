"""Wave 9: three families of silent wrong answers in the shared runtime.

1. find / rfind / index / startswith / endswith with start and end
   (S10). Both converters clamped the two bounds inline, in their own
   words, and handed the runtime BYTE offsets. The clamp lost
   `start > end`, and an empty needle was answered with its byte
   offset: `"hello".find("", 6)` answered 5 and `"hello".find("", 3, 1)`
   answered 3 where CPython answers -1, `"".find("", 1)` answered 0,
   `"a\\u00e9b".find("", 3)` answered 4 (a byte count) and
   `"hello".index("", 6)` did not raise at all; the Rust oracle's copy
   of the clamp read past the end of the buffer on a bound beyond the
   string (`"hello".rfind("", 0, 100)` printed 103). Now the
   call sites pass the arguments as given, in code points, and the
   rules live once in the runtime: `rawstr_adjust_range` is CPython's
   ADJUST_INDICES (a negative bound counts from the end, end clamps
   into [0, len], start clamps at 0 only) and `rawstr_cp_bounds` turns
   the window into bytes in one bounded walk. An empty needle is found
   at the start (find) or the end (rfind) of the window, and every
   answer is an absolute code point index.

2. List methods on a tuple (S9). `list_append` was the `.append`
   method shim AND the builder primitive tuples were made of (the
   gate admitted lists, sets and tuples): `t = (1, 2); t.append(3)`
   printed `(1, 2, 3)` on both converter planes and on the oracle,
   and `t.count(1)` / `t.index(2)` did not compile (a refusal at
   compile time on the two planes, `method base type` on the oracle).
   The builder is
   now its own primitive, `pyobj_push`; `list_append` is the method of
   a list alone, count and index admit tuples, and item assignment /
   deletion / every other list method on a tuple fails like CPython:
   `TypeError: 'tuple' object does not support item assignment`,
   `TypeError: 'tuple' object doesn't support item deletion` (it was
   an AttributeError naming `__delitem__`),
   `AttributeError: 'tuple' object has no attribute 'append'`.

3. Numeric keys of a dynamic dict (S13). The hash of a float key was
   its bit pattern, so `{1: "a"}` and `{1.0: "a"}` were two dicts and
   `1.0 in {1: "a"}` was False (CPython: equal numbers are one key).
   An integral float is now hashed as its integer, and the comparison
   a CONTAINER makes between a member and a probe is CPython's
   PyObject_RichCompareBool - equal for one and the same object before
   it compares values (`nan in [nan]` is True where `nan == nan` is
   not) - where a dict, a list, a tuple and a set used the plain `==`.

Known boundary, pinned as it is below: the text of a KeyError differs
(`KeyError: key not found` against CPython's `KeyError: <key>`), so a
lookup that must fail compares the class only.

Expected values come from real CPython at test time.
"""

import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

import pytest

from tests import asan_programs as ap
from tests import test_semantics_vs_cpython as sem
from tests import test_wave7_alias_call as wave7

asan_run = ap.asan_run

RUST = os.path.join(sem.REPO, "reference", "rust", "target", "debug",
                    "silu-conv")
PLANES = ["python", "selfhosted"]
# four compilers at a time at most: other trees gate in parallel
WORKERS = min(4, os.cpu_count() or 2)

_MB = '"a\\u00e9b"'
_CJK = '"\\u4e2d\\u6587abc"'
_ASTRAL = '"ab\\U0001F600c"'
# two-byte, three-byte and four-byte characters around ASCII ones
_WALK = '"a\\u00e9b\\u4e2d\\u6587\\U0001F600c"'

# ---------------------------------------------------------------------------
# 1. find / rfind / index / startswith / endwith with start and end
# ---------------------------------------------------------------------------
FIND_MATCH = [
    ("empty_needle_at_and_beyond_the_length",
     's = "hello"\n'
     'print(s.find("", 5), s.find("", 6), s.find("", -1), s.rfind("", 5), '
     's.rfind("", 6))\n'),
    ("empty_needle_in_an_inverted_window",
     's = "hello"\n'
     'print(s.find("", 3, 1), s.find("", 4, 2), s.rfind("", 10, 5), '
     's.find("", 2, 4))\n'),
    ("empty_needle_clamped_ends",
     's = "hello"\n'
     'print(s.find("", 0), s.rfind("", 0, 100), s.rfind("", -100, -3), '
     's.find("", 0, 100))\n'),
    ("empty_string",
     's = ""\n'
     'print(s.find("", 1), s.rfind("", 1), s.find("", 0, 5), s.find("", 0), '
     's.rfind("", -5))\n'),
    ("multibyte_empty_needle_answers_code_points",
     's = ' + _MB + '\n'
     'print(s.find("", 3), s.find("", -1), s.find("", 2, 1), s.rfind("", 9, 1), '
     's.rfind("", 2))\n'),
    ("multibyte_window_ends_on_a_multibyte_character",
     's = ' + _CJK + '\n'
     'print(s.find("\\u4e2d", 0, -4), s.rfind("c", -3), '
     's.startswith("\\u4e2d\\u6587", 0, 2), s.find("", 1, 2))\n'),
    ("astral_character",
     's = ' + _ASTRAL + '\n'
     'print(s.find("ab\\U0001F600", -4), s.rfind("\\U0001F600", 0, 3), '
     's.startswith("\\U0001F600", 2), s.endswith("c", -2))\n'),
    ("needle_that_does_not_fit_the_window",
     's = "hello"\n'
     'print(s.find("l", 6), s.find("l", 3, 1), s.rfind("l", 10, 5), '
     's.find("x", 6), s.startswith("hello", 1))\n'),
    ("multibyte_needles_in_a_multibyte_string",
     's = ' + _MB + '\n'
     'print(s.find("\\u00e9b", 0, -1), s.rfind("a\\u00e9", 1, 9), '
     's.startswith("\\u00e9b", 1, 3), s.endswith("a\\u00e9", 0, 2), '
     's.find("b", 2, 9), s.find("\\u00e9", -2, -1))\n'),
    ("affixes_of_an_empty_needle",
     's = "hello"\n'
     'print(s.startswith("", 6), s.startswith("", 5), s.startswith("", 3, 1), '
     's.endswith("", 6), s.endswith("", 0, 100), s.endswith("", 3, 1))\n'),
    ("affixes_of_an_empty_string",
     'print("".startswith("", 1), "".endswith("", 1), "".startswith("", 0, 5), '
     '"".endswith("", 0))\n'),
    ("none_bounds",
     's = "hello"\n'
     'print(s.find("l", None), s.find("l", 2, None), s.rfind("l", None, None), '
     's.startswith("ell", None, None))\n'),
    ("index_at_the_end_of_the_string",
     's = "hello"\n'
     'print(s.index("", 5), s.index("o", -1), s.index("l", 3), '
     + _MB + '.index("", 3))\n'),
    ("bounds_from_variables",
     's = "hello"\n'
     'n = 6\n'
     'e = 1\n'
     'print(s.find("", n), s.rfind("", e, 3), s.find("l", e, n), '
     's.startswith("ell", e))\n'),
    ("typed_slot",
     's: str = ' + _MB + '\n'
     'print(s.find("", 3), s.find("", 2, 1), s.rfind("", 9, 1))\n'),
    ("function_result_and_loop_variable",
     'def pick(i):\n'
     '    if i:\n'
     '        return ' + _MB + '\n'
     '    return "hello"\n'
     'for i in range(2):\n'
     '    r = pick(i)\n'
     '    print(r.find("\\u00e9", 0, -1), r.rfind("", 1, 100), r.startswith("", 6))\n'
     'for w in ["", "x\\u00e9y"]:\n'
     '    print(w.find("", 9), w.rfind("a", 0, 100), w.endswith("", 3, 1))\n'),
    ("boxed_receivers",
     'def get() -> object:\n'
     '    return "abcabc"\n'
     'd = get()\n'
     'print(d.find("c", 3), d.startswith("b", 1), d.rfind("b", 0, 4), '
     'd.find("", 9))\n'
     'def f(t):\n'
     '    return t.find("", 3, 1)\n'
     'print(f("hello"), f(' + _MB + '))\n'
     'xs = ["hello", ' + _MB + ']\n'
     'print(xs[0].find("", 6), xs[1].rfind("", 9, 1), xs[1].endswith("b", 0, 100))\n'),
]

# each raises ValueError: substring not found
FIND_PANIC = [
    ("index_of_an_empty_needle_beyond_the_length",
     's = "hello"\nprint(s.index("", 6))\n'),
    ("index_in_an_inverted_window",
     's = "hello"\nprint(s.index("", 3, 1))\n'),
    ("index_on_an_empty_string",
     'print("".index("", 1))\n'),
    ("index_from_a_variable",
     's = "hello"\nn = 6\nprint(s.index("l", n))\n'),
    ("index_of_a_multibyte_needle_outside_the_window",
     's = ' + _MB + '\nprint(s.index("\\u00e9", 2, 3))\n'),
    ("index_on_a_boxed_receiver",
     'def f(t):\n    return t.index("", 3, 1)\nprint(f("hello"))\n'),
    ("output_before_the_failure_is_kept",
     's = "hello"\nprint(1)\nprint(s.index("", 6))\n'),
]

# ---------------------------------------------------------------------------
# 2. list methods on a tuple
# ---------------------------------------------------------------------------
TUPLE_MATCH = [
    ("count_and_index",
     't = (1, 2)\nprint(t.index(2), t.count(1))\n'),
    ("count_and_index_compare_by_value",
     't = (1, True, 1.0, "1")\n'
     'print(t.count(1), t.count("1"), t.count(True), t.index(1.0), t.index(True), '
     't.count(2.0), t.count(None))\n'),
    ("empty_tuple",
     't = ()\nprint(t.count(1), t.index(1) if t else -1, len(t))\n'),
    ("nested_and_mixed_elements",
     't = ((1, 2), [3], {"k": 4}, None, 2.5)\n'
     'print(t.count((1, 2)), t.index([3]), t.index({"k": 4}), t.count(None), '
     't.index(2.5))\n'),
    ("receivers_of_every_shape",
     'def f(t):\n'
     '    return t.count(2) + t.index(2)\n'
     't = (1, 2)\n'
     'print(f(t))\n'
     'o: object = (1, 2, 2)\n'
     'print(o.count(2), o.index(2))\n'
     'for t in [(1, 2), (2, 2)]:\n'
     '    print(t.count(2), t.index(2))\n'
     'ts = [(1, 2), (3, 4)]\n'
     'print(ts[0].count(1), ts[1].index(4))\n'
     'def g():\n'
     '    return (7, 7, 8)\n'
     'print(g().count(7), g().index(8))\n'
     'd = {"k": (5, 6)}\n'
     'p = d["k"]\n'
     'print(p.index(6))\n'),
    ("reading_a_tuple_is_unchanged",
     't = (1, 2)\n'
     'print(t + (3,), t * 2, t[1], t[-1], len(t), 1 in t, 5 in t)\n'
     'for x in t:\n'
     '    print(x)\n'
     'print(t == (1.0, 2.0), t < (1, 3))\n'),
    ("lists_still_append",
     'xs = [1, 2]\n'
     'xs.append(3)\n'
     'print(xs, len(xs))\n'
     'ys = []\n'
     'for i in range(3):\n'
     '    ys.append(i * 2)\n'
     'print(ys)\n'
     'def f(xs):\n'
     '    xs.append(9)\n'
     '    return xs\n'
     'zs = [1]\n'
     'print(f(zs), zs)\n'
     'd = {"k": [1]}\n'
     'd["k"].append(2)\n'
     'print(d)\n'
     'ws = [(1, 2)]\n'
     'ws.append((3, 4))\n'
     'print(ws)\n'),
    ("sets_still_add",
     's = {1, 2}\ns.add(3)\ns.add(3)\nprint(s, len(s), 3 in s)\n'
     'for x in [1, 4]:\n    s.add(x)\nprint(s)\n'),
    ("tuples_are_built_through_the_builder",
     't = ((1, 2), (3, 4), ())\n'
     'print(t, len(t), t[1][0])\n'
     'u = tuple([1, 2])\n'
     'w = tuple("ab")\n'
     'print(u, w, tuple([]))\n'
     'd = {"b": 2, "a": 1}\n'
     'for k, v in d.items():\n'
     '    print(k, v)\n'
     'print(list(d.items()))\n'
     'print({(1, 2): "t"}[(1, 2)])\n'
     'print(tuple(t))\n'),
    ("a_list_inside_a_tuple_still_appends",
     't = ([1], [2])\n'
     't[0].append(9)\n'
     'print(t)\n'
     'def make():\n'
     '    return (1, 2)\n'
     'ys = []\n'
     'ys.append(make())\n'
     'print(ys)\n'),
]

# (id, source, expected class: text)
TUPLE_PANIC = [
    ("append", 't = (1, 2)\nt.append(3)\nprint(t)\n',
     "AttributeError: 'tuple' object has no attribute 'append'"),
    ("append_through_a_parameter",
     'def f(xs):\n    xs.append(3)\n    return xs\nt = (1, 2)\nprint(f(t))\n',
     "AttributeError: 'tuple' object has no attribute 'append'"),
    ("append_to_a_function_result",
     'def g():\n    return (1, 2)\nt = g()\nt.append(3)\nprint(t)\n',
     "AttributeError: 'tuple' object has no attribute 'append'"),
    ("append_to_an_element",
     'ts = [(1, 2), (3, 4)]\nts[0].append(9)\nprint(ts)\n',
     "AttributeError: 'tuple' object has no attribute 'append'"),
    ("append_to_a_loop_variable",
     'for t in [(1, 2), (3, 4)]:\n    t.append(9)\nprint(t)\n',
     "AttributeError: 'tuple' object has no attribute 'append'"),
    ("append_to_a_dict_value",
     'd = {"k": (1, 2)}\nd["k"].append(9)\nprint(d)\n',
     "AttributeError: 'tuple' object has no attribute 'append'"),
    ("append_to_a_box",
     't: object = (1, 2)\nprint(t.count(1), t.index(2))\nt.append(3)\n',
     "AttributeError: 'tuple' object has no attribute 'append'"),
    ("append_to_a_set",
     's = {1, 2}\ns.append(3)\nprint(s)\n',
     "AttributeError: 'set' object has no attribute 'append'"),
    ("insert", 't = (1, 2)\nt.insert(0, 9)\nprint(t)\n',
     "AttributeError: 'tuple' object has no attribute 'insert'"),
    ("pop", 't = (1, 2)\nt.pop()\nprint(t)\n',
     "AttributeError: 'tuple' object has no attribute 'pop'"),
    ("clear", 't = (1, 2)\nt.clear()\nprint(t)\n',
     "AttributeError: 'tuple' object has no attribute 'clear'"),
    ("reverse", 't = (1, 2)\nt.reverse()\nprint(t)\n',
     "AttributeError: 'tuple' object has no attribute 'reverse'"),
    ("unknown_attribute", 't = (1, 2)\nprint(t.foo)\n',
     "AttributeError: 'tuple' object has no attribute 'foo'"),
    ("item_assignment", 't = (1, 2)\nt[0] = 9\nprint(t)\n',
     "TypeError: 'tuple' object does not support item assignment"),
    ("item_assignment_negative_index", 't = (1, 2, 3)\nt[-1] = 9\nprint(t)\n',
     "TypeError: 'tuple' object does not support item assignment"),
    ("augmented_item_assignment", 't = (1, 2, 3)\nt[0] += 5\nprint(t)\n',
     "TypeError: 'tuple' object does not support item assignment"),
    ("item_assignment_through_a_box", 't: object = (1, 2)\nt[1] = 9\n',
     "TypeError: 'tuple' object does not support item assignment"),
    ("item_deletion", 't = (1, 2)\ndel t[0]\nprint(t)\n',
     "TypeError: 'tuple' object doesn't support item deletion"),
    ("index_miss", 't = (1, 2)\nprint(t.index(9))\n',
     "ValueError: tuple.index(x): x not in tuple"),
    ("index_miss_on_a_boxed_tuple",
     'def f(t):\n    return t.index(9)\nprint(f((1, 2)))\n',
     "ValueError: tuple.index(x): x not in tuple"),
]

# ---------------------------------------------------------------------------
# 3. numeric keys of a dynamic dict
# ---------------------------------------------------------------------------
KEYS_MATCH = [
    ("int_key_found_by_the_float",
     'd = {1: "a"}\nprint(d == {1.0: "a"}, 1.0 in d)\n'),
    ("float_key_stored_over_the_int",
     'd = {1: "a"}\nd[1.0] = "b"\nprint(d, len(d))\n'),
    ("float_key_found_by_the_int",
     'd = {1.0: "a"}\nprint(d[1], 1 in d, d == {1: "a"})\n'),
    ("bool_key_is_the_int",
     'd = {True: "a"}\nprint(d[1], 1.0 in d, d == {1: "a"}, d == {1.0: "a"})\n'),
    ("non_integral_float_keys",
     'd = {2.5: "a"}\nprint(d == {2.5: "a"}, 2.5 in d)\n'),
    ("get_and_pop",
     'd = {1: "a"}\nprint(d.get(1.0), d.pop(1.0, "x"), d)\n'),
    ("zero_false_and_minus_zero",
     'd = {0: "a"}\nprint(d == {0.0: "a"}, d == {False: "a"}, -0.0 in d)\n'),
    ("large_keys",
     'd = {10 ** 18: "a"}\n'
     'print(d == {10.0 ** 18: "a"}, float(10 ** 18) in d)\n'),
    ("the_key_that_is_iterated_is_the_first_one",
     'd = {1: "a"}\nfor k in d:\n    print(k)\nprint(list(d.keys()) == [1])\n'),
    ("literal_merges_numeric_keys",
     'd = {1: "a", 1.0: "b", True: "c", 1.5: "d"}\n'
     'print(d, len(d))\n'
     'print(list(d.keys()), list(d.values()))\n'
     'for k in d:\n'
     '    print(k)\n'
     'print(d == {1.5: "d", 1: "c"}, d == {1: "c", 1.5: "d", 1.0: "x"})\n'),
    ("first_inserted_key_object_stays",
     'd = {1.0: "a", 2.5: "b", True: "c", 0: "d", 0.0: "e", -0.0: "f"}\n'
     'print(len(d), d)\n'
     'print(d == {1: "c", 2.5: "b", 0: "f"}, d[1], d[True], d[0], d[0.0], d[-0.0])\n'
     'print(d.pop(1), d.pop(2.5), d.pop(0.0, "x"), d)\n'
     'e = {1: "a"}\n'
     'e[1.0] = "b"\n'
     'e[True] = "c"\n'
     'print(e, len(e))\n'),
    ("unequal_dicts_stay_unequal_and_update_merges",
     'd = {1: "a"}\n'
     'print(d == {1.0: "a", 2.0: "b"}, d == {1: "a", 1.0: "b"}, '
     '{1.0: "a", 2.0: "b"} == d, {1.5: "x"} == d)\n'
     'e = {"k": 1}\n'
     'e.update({1.0: 9})\n'
     'print(e)\n'
     'e = {1: 1}\n'
     'e.update({1.0: 9})\n'
     'print(e)\n'),
    ("through_functions_and_containers",
     'def f(k):\n'
     '    return k in {1: "a"}\n'
     'print(f(1), f(1.0), f(True), f(2), f(2.0))\n'
     'def g():\n'
     '    return {3: 1}\n'
     'h = g()\n'
     'print(h == {3.0: 1}, 3.0 in h)\n'
     'xs = [{5: 1}, {5.0: 1}]\n'
     'print(xs[0] == xs[1], 5.0 in xs[0])\n'),
    ("the_edge_of_i64",
     'd = {2 ** 62: "a"}\n'
     'print(float(2 ** 62) in d, d == {float(2 ** 62): "a"}, '
     '4611686018427387904 in d)\n'
     'd = {9223372036854775807: "a"}\n'
     'print(9223372036854775807.0 in d, 4611686018427387904.0 in d)\n'
     'd = {-9223372036854775808: "a"}\n'
     'print(-9223372036854775808.0 in d, d == {-9223372036854775808.0: "a"})\n'
     'd = {1.5: "a"}\n'
     'print(1.5 in d, d == {1.5: "a"}, 1 in d, d[1.5])\n'
     'd = {float(4611686018427387904): "k"}\n'
     'print(d == {4611686018427387904: "k"}, len(d))\n'),
    ("every_reading_method",
     'd = {1: "a", 2: "b"}\n'
     'print(d == {1.0: "a", 2.0: "b"}, d == {True: "a", 2: "b"}, 1.0 in d, '
     'True in d, d[1.0], d[True], d.get(2.0), len(d))\n'),
    ("counting_idiom",
     'd = {}\n'
     'for k in [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 1.0, '
     '2.0, True, False, 0.0, -0.0, 16.0, 100.0, 2.5, -1.0, -2.0]:\n'
     '    d[k] = d.get(k, 0) + 1\n'
     'print(len(d))\n'
     'print(d)\n'
     'def count(xs):\n'
     '    d = {}\n'
     '    for k in xs:\n'
     '        d[k] = d.get(k, 0) + 1\n'
     '    return d\n'
     'print(count([1, 1.0, 2, 2.0, True, 3.5, 3.5]))\n'
     'e = {}\n'
     'ks = [1, 1.0, True, 2.0]\n'
     'for k in ks:\n'
     '    e[k] = e.get(k, 0) + 1\n'
     'print(e, len(e))\n'),
    ("negative_small_and_infinite_keys",
     'd = {-7.0: "x"}\n'
     'print(-7 in d, d == {-7: "x"}, d[-7])\n'
     'd = {123456789.0: "y"}\n'
     'print(123456789 in d, d == {123456789: "y"})\n'
     'd = {1e15: "a"}\n'
     'print(10 ** 15 in d, d == {10 ** 15: "a"}, 1000000000000000 in d)\n'
     'd = {float("inf"): "i", float("-inf"): "n"}\n'
     'print(float("inf") in d, float("-inf") in d, float("inf") in {float("-inf"): 1})\n'
     'print(d == {float("-inf"): "n", float("inf"): "i"}, d == {float("inf"): "i"})\n'),
    ("a_float_that_rounds_to_an_int_key_is_not_it",
     'd = {7: "a"}\n'
     'for k in [7.0, 7, True, 6.999999999999999, 7.5]:\n'
     '    print(k in d)\n'),
    ("nan_keys_are_found_by_identity",
     'nan = float("nan")\n'
     'd = {nan: 1}\n'
     'print(nan in d, d == {nan: 1}, d[nan])\n'
     'd[nan] = 2\n'
     'print(d, len(d))\n'),
    ("another_nan_is_another_key",
     'nan = float("nan")\n'
     'nan2 = float("nan")\n'
     'd = {nan: 1}\n'
     'print(nan2 in d, d == {nan2: 1})\n'
     'd[nan2] = 2\n'
     'print(len(d))\n'),
    ("nan_inside_containers",
     'nan = float("nan")\n'
     'print([nan] == [nan], nan in [nan], nan == nan, [nan] == [float("nan")], '
     '[1, nan] == [1, nan], nan in (nan,), nan in {nan})\n'),
    ("nan_and_inf_values_compare",
     'print(float("nan") == float("nan"), float("nan") != float("nan"), '
     'float("inf") == float("inf"), float("-inf") == float("-inf"))\n'
     'd = {float("inf"): 1}\n'
     'print(float("inf") in d, d == {float("inf"): 1}, float("-inf") in d)\n'),
]

# each raises KeyError; Silu's text differs from CPython's (a documented
# divergence), so the class is what is compared
KEYS_KEYERROR = [
    ("lookup_of_a_neighbour", 'd = {1: "a"}\nprint(d[1.5])\n'),
    ("lookup_of_another_int_through_a_float", 'd = {1: "a"}\nprint(d[2.0])\n'),
    ("a_float_below_int64_min",
     'd = {-9223372036854775808: "a"}\nprint(d[-1e19])\n'),
]

GROUPS = (("find", FIND_MATCH), ("find_panic", FIND_PANIC),
          ("tuple", TUPLE_MATCH), ("tuple_panic", TUPLE_PANIC),
          ("keys", KEYS_MATCH), ("keys_keyerror", KEYS_KEYERROR))


def _cases(group):
    if group == "tuple_panic":
        return [(cid, src) for cid, src, _text in TUPLE_PANIC]
    return dict(GROUPS)[group]


def _cpython(src):
    """(rc, stdout bytes, last stderr line) of the reference."""
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "p.py")
        with open(path, "w", encoding="utf-8") as h:
            h.write(src)
        r = subprocess.run([sys.executable, "-I", path],
                           capture_output=True, timeout=60)
    lines = [ln for ln in r.stderr.decode("utf-8", "replace").strip()
             .splitlines() if ln.strip()]
    return r.returncode, r.stdout, lines[-1] if lines else ""


@pytest.fixture(scope="module")
def plain_results():
    """CPython and both compiled planes for every program."""
    sem._ensure_siluc1()
    jobs = {(group, case[0]): _cases(group)[i][1]
            for group, _cases_ in GROUPS
            for i, case in enumerate(_cases(group))}
    jobs.update({("asan", case[0]): case[1]
                 for case in ASAN_CASES + ASAN_FAILING})

    def run_one(item):
        key, src = item
        return key, {"cpy": _cpython(src),
                     "python": sem._build_and_run(src),
                     "selfhosted": sem._selfhosted_and_run(src)}

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        return dict(ex.map(run_one, jobs.items()))


def _assert_matches_cpython(res, cid, plane):
    c_rc, c_out, c_err = res["cpy"]
    assert c_rc == 0, f"{cid}: CPython failed: {c_err}"
    got = res[plane]
    if got[0] is None:
        assert False, f"{cid} [{plane}]: refused: {got[1]}"
    rc, out = got
    assert (rc, out.encode("utf-8")) == (0, c_out), (
        f"{cid} [{plane}]: {(rc, out)!r} != CPython "
        f"{(0, c_out.decode('utf-8', 'replace'))!r}")


def _assert_fails_like_cpython(res, cid, plane, cls_only=False):
    """A runtime failure has CPython's class and text, after the output
    CPython printed before it; Silu prints `Class: text (line N)` on
    stdout and exits 1."""
    c_rc, c_out, c_err = res["cpy"]
    assert c_rc == 1, f"{cid}: CPython did not fail as expected: {c_err}"
    got = res[plane]
    if got[0] is None:
        assert False, f"{cid} [{plane}]: refused: {got[1]}"
    rc, out = got
    assert rc != 0, f"{cid} [{plane}]: no failure, printed {out!r}"
    assert out.startswith(c_out.decode("utf-8")), (
        f"{cid} [{plane}]: the output before the failure differs: {out!r}")
    tail = out[len(c_out.decode("utf-8")):].strip()
    m = re.fullmatch(r"(.+) \(line \d+\)", tail)
    assert m, f"{cid} [{plane}]: {out!r} is not a runtime failure"
    if cls_only:
        assert m.group(1).split(":")[0] == c_err.split(":")[0], (
            f"{cid} [{plane}]: {m.group(1)!r} is not a {c_err.split(':')[0]}")
    else:
        assert m.group(1) == c_err, (
            f"{cid} [{plane}]: {m.group(1)!r} != CPython {c_err!r}")


@pytest.mark.parametrize("cid,src", FIND_MATCH, ids=[c[0] for c in FIND_MATCH])
@pytest.mark.parametrize("plane", PLANES)
def test_find_with_start_and_end(plain_results, cid, src, plane):
    _assert_matches_cpython(plain_results[("find", cid)], cid, plane)


@pytest.mark.parametrize("cid,src", FIND_PANIC,
                         ids=[c[0] for c in FIND_PANIC])
@pytest.mark.parametrize("plane", PLANES)
def test_index_outside_the_window_raises(plain_results, cid, src, plane):
    res = plain_results[("find_panic", cid)]
    _assert_fails_like_cpython(res, cid, plane)
    assert res["cpy"][2] == "ValueError: substring not found"


@pytest.mark.parametrize("cid,src", TUPLE_MATCH, ids=[c[0] for c in TUPLE_MATCH])
@pytest.mark.parametrize("plane", PLANES)
def test_tuple_methods_and_the_builder(plain_results, cid, src, plane):
    _assert_matches_cpython(plain_results[("tuple", cid)], cid, plane)


@pytest.mark.parametrize("cid,src,text", TUPLE_PANIC,
                         ids=[c[0] for c in TUPLE_PANIC])
@pytest.mark.parametrize("plane", PLANES)
def test_a_list_method_on_a_tuple_fails_like_cpython(plain_results, cid, src,
                                                     text, plane):
    res = plain_results[("tuple_panic", cid)]
    assert res["cpy"][2] == text, f"{cid}: CPython changed: {res['cpy'][2]}"
    _assert_fails_like_cpython(res, cid, plane)


@pytest.mark.parametrize("cid,src", KEYS_MATCH, ids=[c[0] for c in KEYS_MATCH])
@pytest.mark.parametrize("plane", PLANES)
def test_numeric_keys_are_one_key(plain_results, cid, src, plane):
    _assert_matches_cpython(plain_results[("keys", cid)], cid, plane)


@pytest.mark.parametrize("cid,src", KEYS_KEYERROR,
                         ids=[c[0] for c in KEYS_KEYERROR])
@pytest.mark.parametrize("plane", PLANES)
def test_a_key_that_is_not_there_raises_keyerror(plain_results, cid, src,
                                                 plane):
    res = plain_results[("keys_keyerror", cid)]
    assert res["cpy"][2].startswith("KeyError: "), res["cpy"][2]
    _assert_fails_like_cpython(res, cid, plane, cls_only=True)


# ---------------------------------------------------------------------------
# The shape of the fix, in the runtime both planes emit
# ---------------------------------------------------------------------------
_FIND_RANGE_FUNCTIONS = (
    "rawstr_adjust_range", "rawstr_cp_bounds", "rawstr_find_range",
    "rawstr_rfind_range", "rawstr_starts_range", "rawstr_ends_range",
)
_TUPLE_FUNCTIONS = (
    "pyobj_push", "list_append", "list_count", "list_index",
    "pyobj_index_dispatch", "pyobj_subscript_set", "pyobj_delete_dispatch",
)
_KEY_FUNCTIONS = (
    "pyobj_float_is_int", "pyobj_same_or_eq", "pyobj_hash",
    "dict_find_probe", "pyobj_contains",
)


def _function_text(ll, name):
    m = re.search(
        r'^define [^\n]* @"' + name + r'"\(.*?\n\}\n', ll, re.S | re.M)
    assert m, f"{name} not found in the module"
    return m.group(0)


def _block(text, label):
    """The body of the basic block `label` of one function's text."""
    m = re.search(r'^' + re.escape(label) + r':\n(.*?)(?=[\w.]+:\n|\Z)',
                  text, re.S | re.M)
    assert m, f"block {label} not found:\n{text}"
    return m.group(1)


_FIND_MODULE = (
    'def f(s, a, b):\n'
    '    return s.find("x", a, b) + s.rfind("x", a, b) + s.index("x", a, b)\n'
    'def g(s, a, b):\n'
    '    return s.startswith("x", a, b) or s.endswith("x", a, b)\n'
    'def h(s):\n'
    '    return s.find("x", 1, -1) + s.rfind("x", 6, 3)\n'
    'print(f("axhello", 1, -1), g("xhello", 1, 9), h("xhellox"))\n'
)


@pytest.fixture(scope="module")
def runtime_text():
    src = _FIND_MODULE.encode("utf-8")
    return {name: {plane: _function_text(ap.plane_ll(plane, src), name)
                   for plane in ap.PLANE_NAMES}
            for name in _FIND_RANGE_FUNCTIONS + _TUPLE_FUNCTIONS
            + _KEY_FUNCTIONS}


@pytest.mark.parametrize("name",
                         _FIND_RANGE_FUNCTIONS + _TUPLE_FUNCTIONS
                         + _KEY_FUNCTIONS)
def test_both_planes_emit_the_same_runtime(runtime_text, name):
    assert runtime_text[name]["conv"] == runtime_text[name]["pyll"]


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_the_call_sites_pass_the_bounds_as_written(plane):
    """The converters hand start and end over untouched - `6, 3` stays
    an inverted window and `-1` stays negative - and clamp nothing and
    count no bytes themselves: the old call sites clamped inline and
    went through rawutf8_cp_offset for the byte offsets."""
    ll = ap.plane_ll(plane, _FIND_MODULE.encode("utf-8"))
    users = "".join(_function_text(ll, name) for name in ("f", "g", "h"))
    receiver = r'i8\* %[^,]+, i8\* %[^,]+, i64 1, '
    assert re.findall(r'call i64 @"rawstr_find_range"\(' + receiver
                      + r'i64 %[^,]+, i64 %[^)]+\)', users), users
    assert len(re.findall(r'@"rawstr_find_range"', users)) == 3
    assert len(re.findall(r'@"rawstr_rfind_range"', users)) == 2
    assert len(re.findall(r'@"rawstr_starts_range"', users)) == 1
    assert len(re.findall(r'@"rawstr_ends_range"', users)) == 1
    # h(s): the constant bounds arrive as they were written
    assert re.search(r'call i64 @"rawstr_find_range"\(i8\* %[^,]+, i8\* %[^,]+, '
                     r'i64 1, i64 1, i64 -1\)', _function_text(ll, "h"))
    assert re.search(r'call i64 @"rawstr_rfind_range"\(i8\* %[^,]+, i8\* %[^,]+, '
                     r'i64 1, i64 6, i64 3\)', _function_text(ll, "h"))
    for helper in ("rawstr_adjust_range", "rawstr_cp_bounds",
                   "rawutf8_cp_count"):
        assert ('@"%s"' % helper) not in users, helper
    # the walk the call sites used to clamp into themselves has no
    # caller left: it is not in the module any more
    assert "rawutf8_cp_offset" not in ll


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_the_clamp_is_one_function_without_a_call(runtime_text, plane):
    """rawstr_adjust_range is CPython's ADJUST_INDICES on the code point
    length: end clamps into [0, len] (one `>` test), start clamps at 0
    only (it is never compared with the length)."""
    adjust = runtime_text["rawstr_adjust_range"][plane]
    assert "call " not in adjust
    assert adjust.count("icmp slt") == 4
    assert adjust.count("icmp sgt") == 1
    assert adjust.count("select") == 5
    for name in ("rawstr_find_range", "rawstr_rfind_range",
                 "rawstr_starts_range", "rawstr_ends_range"):
        body = runtime_text[name][plane]
        assert 'call {i64, i64} @"rawstr_adjust_range"' in body, name
        assert 'call {i64, i64} @"rawstr_cp_bounds"' in body, name


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_the_empty_needle_is_the_window_edge(runtime_text, plane):
    """find answers the start of the window for an empty needle, rfind
    its end - and an inverted window finds nothing first."""
    find = runtime_text["rawstr_find_range"][plane]
    rfind = runtime_text["rawstr_rfind_range"][plane]
    assert "ret i64 -1" in _block(find, "fr_not_found")
    assert "ret i64 -1" in _block(rfind, "fr_not_found")
    assert re.search(r'br i1 %\S+, label %"fr_not_found", label %"fr_window"',
                     _block(find, "entry")), find
    assert re.search(r'ret i64 %\S+', _block(find, "fr_empty"))
    assert "memcmp" not in _block(find, "fr_empty")
    assert "cp_bounds" not in _block(find, "fr_empty")


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_the_window_walk_never_reads_past_the_buffer(runtime_text, plane):
    """rawstr_cp_bounds tests the buffer end in cb_cond and only then
    loads a byte in cb_guard; the three cursor allocas sit in the
    entry block (an alloca inside the loop would be re-executed by
    every iteration)."""
    walk = runtime_text["rawstr_cp_bounds"][plane]
    entry = walk[:walk.index("cb_ascii:")]
    assert entry.count(" alloca i64") == 3, entry
    cond = _block(walk, "cb_cond")
    guard = _block(walk, "cb_guard")
    # in_buffer (byte cursor < byte length) guards the branch
    assert re.search(r"icmp slt i64 %\S+, %\S+", cond), cond
    assert "br i1" in cond and cond.count("br i1") == 1
    assert " load i8" not in cond and "getelementptr" not in cond
    assert " load i8" in guard
    # the predicate of the code point count: (byte & 0xC0) != 0x80
    assert re.search(r"and i8 %\S+, 192", guard), guard
    assert re.search(r"icmp ne i8 %\S+, 128", guard), guard
    assert 'br label %"cb_cond"' in _block(walk, "cb_body")


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_the_append_method_is_a_list_s_and_the_builder_has_no_gate(
        runtime_text, plane):
    """list_append opens with the receiver gate of a list alone and
    hands the work to pyobj_push; pyobj_push trusts its caller (the
    tuple, set and items builders) and tests nothing."""
    method = runtime_text["list_append"][plane]
    builder = runtime_text["pyobj_push"][plane]
    assert re.search(r'call void @"pyobj_require_tag"\([^)]*i64 16,', method), method
    assert re.search(r'call \{i32, i8\*\}\* @"pyobj_push"\(', method)
    assert "pyobj_require_tag" not in builder
    assert "pyobj_panic" not in builder
    assert "create_tuple" not in method
    assert '"malloc"' in builder and '"malloc"' not in method


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_tuple_text_is_built_through_the_builder(plane):
    src = b't = (1, 2)\nxs = [1]\nxs.append(2)\nprint(t, xs)\n'
    main = _function_text(ap.plane_ll(plane, src), "main")
    made = re.search(r'(%"[^"]+") = call \{i32, i8\*\}\* @"create_tuple"\(\)',
                     main)
    assert made, main
    pushes = re.findall(
        r'call \{i32, i8\*\}\* @"pyobj_push"\(\{i32, i8\*\}\* (%"[^"]+")',
        main)
    # both elements of the literal are pushed onto the tuple just made
    assert len(pushes) == 2 and set(pushes) == {made.group(1)}, main
    assert main.count('@"list_append"') == 2, main
    assert '"pyobj_push"' not in "".join(
        line for line in main.splitlines() if '"list_append"' in line)


def _constant_of(ll, text):
    """The global that holds `text`: the runtime keeps its messages in
    named string constants."""
    m = re.search(r'^@"(str\.[\w.]+)" = constant \[\d+ x i8\] c"'
                  + re.escape(text) + r'\\00"', ll, re.M)
    assert m, f"no string constant holds {text!r}"
    return m.group(1)


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_the_tuple_failures_name_the_tuple(plane):
    """The three failures name the tuple as CPython does, by the
    receiver's own type name, and the gates admit the tuple (bit 9)
    where the branch exists."""
    ll = ap.plane_ll(plane, _FIND_MODULE.encode("utf-8"))
    deletion = _function_text(ll, "pyobj_delete_dispatch")
    # the gate lets a tuple IN: its branch is the TypeError below
    assert re.search(r'call void @"pyobj_require_tag"\([^)]*i64 560,',
                     deletion), deletion
    assert ('@"%s"' % _constant_of(
        ll, "TypeError: '%s' object doesn't support item deletion")) in deletion
    assert 'call void @"pyobj_panic_fmt"' in deletion
    assignment = _function_text(ll, "pyobj_subscript_set")
    assert ('@"%s"' % _constant_of(
        ll, "TypeError: '%s' object does not support item assignment"
    )) in assignment
    index = _function_text(ll, "pyobj_index_dispatch")
    # the tuple branch reuses list_index; its miss is its own message
    assert len(re.findall(r'@"list_index"', index)) == 2
    for text in ("ValueError: tuple.index(x): x not in tuple",
                 "ValueError: list.index(x): x not in list"):
        assert ('@"%s"' % _constant_of(ll, text)) in index, text
    gate = _block(index, "ix_tuple_gate")
    assert re.search(r"icmp eq i32 %\S+, 9", gate), gate
    for name in ("list_count", "list_index"):
        # the gate admits a list (bit 4) and a tuple (bit 9) - 528
        assert re.search(r'call void @"pyobj_require_tag"\([^)]*i64 528,',
                         _function_text(ll, name)), name


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_the_integral_float_is_decided_on_its_bits(runtime_text, plane):
    """No float instruction and no float constant in pyobj_float_is_int
    (the flat twin renders a float constant of that kind differently):
    the exponent and the fraction are read from the bits."""
    is_int = runtime_text["pyobj_float_is_int"][plane]
    for piece in ("lshr i64", "and i64", "sub i64", "icmp sge", "icmp sle",
                  "shl i64", "icmp slt i64"):
        assert piece in is_int, piece
    assert "select " in is_int
    assert " double" not in is_int
    assert "fcmp" not in is_int and "call " not in is_int
    hashing = runtime_text["pyobj_hash"][plane]
    assert 'call i1 @"pyobj_float_is_int"' in hashing
    assert "fptosi double" in hashing


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_containers_compare_by_identity_or_equality(runtime_text, plane):
    """pyobj_same_or_eq answers equal for one and the same object before
    it compares values; the dict probe, count and index use it, and the
    membership scan tests the pointer before the value."""
    same = runtime_text["pyobj_same_or_eq"][plane]
    assert re.search(r"icmp eq \{i32, i8\*\}\* %\S+, %\S+", same)
    assert 'call i1 @"pyobj_deep_eq"' in same
    assert same.index("icmp eq ") < same.index("pyobj_deep_eq")
    for name in ("dict_find_probe", "list_count", "list_index"):
        assert 'call i1 @"pyobj_same_or_eq"' in runtime_text[name][plane], name
    body = _block(runtime_text["pyobj_contains"][plane], "contains_body")
    assert re.search(r"icmp eq \{i32, i8\*\}\* %\S+, %\S+", body), body
    assert re.search(r"or i1 %\S+, %\S+", body), body
    assert '@"pyobj_eq"' in body


# ---------------------------------------------------------------------------
# The Rust oracle emits the twin's bytes for the shapes it can write
# ---------------------------------------------------------------------------
ORACLE_CASES = [
    ("find_inverted_window",
     's = "hello"\nprint(s.find("", 6), s.find("", 3, 1), s.rfind("", 10, 5))\n'),
    ("find_empty_needle",
     's = "hello"\n'
     'print(s.find("", 5), s.find("", 0), s.find("", -1), s.find("", 2, 4), '
     's.find("", 4, 2))\n'),
    ("find_rfind_empty_needle",
     's = "hello"\n'
     'print(s.rfind("", 6), s.rfind("", 5), s.rfind("", 0, 100), '
     's.rfind("", -100, -3))\n'),
    ("find_empty_string",
     's = ""\nprint(s.find("", 1), s.rfind("", 1), s.find("", 0, 5))\n'),
    ("find_multibyte",
     's = ' + _MB + '\nprint(s.find("", 3), s.find("", 2, 1), s.rfind("", 9, 1))\n'),
    ("find_needle_outside",
     's = "hello"\n'
     'print(s.find("l", 6), s.find("l", 3, 1), s.rfind("l", 10, 5), '
     's.find("x", 6))\n'),
    ("tuple_reading",
     't = (1, 2)\nprint(t + (3,), t * 2, t[1], t[-1], len(t), 1 in t)\n'),
    ("tuple_nested",
     't = ((1, 2), (3, 4), ())\nprint(t, len(t), t[1][0])\n'),
    # the dicts are built by stores: a dict LITERAL makes the two
    # converters differ for a reason older than this round (the Python
    # plane creates the value box before the key box, the oracle the key
    # box first, as CPython evaluates them)
    ("keys_int_found_by_float",
     'd = {}\nd[1] = "a"\nprint(1.0 in d)\n'),
    ("keys_float_stored_over_int",
     'd = {}\nd[1] = "a"\nd[1.0] = "b"\nprint(len(d), d)\n'),
    ("keys_float_found_by_int",
     'd = {}\nd[1.0] = "a"\nprint(d[1], 1 in d)\n'),
    ("keys_bool_is_the_int",
     'd = {}\nd[True] = "a"\nprint(d[1], d[1.0])\n'),
    ("keys_non_integral",
     'd = {}\nd[2.5] = "a"\nprint(2.5 in d, 2 in d)\n'),
    ("keys_first_key_is_iterated",
     'd = {}\nd[1] = "a"\nfor k in d:\n    print(k)\n'),
]


def _host_independent(text):
    return wave7._host_independent(text)


def _plane(plane, src):
    """(exit code, module text, last line) of a Python-plane converter
    (`conv`: the self-hosted twin, `pyll`: `silu build`'s converter)."""
    try:
        return 0, ap.plane_ll(plane, src.encode("utf-8")), ""
    except ap.PlaneRefused as refusal:
        return 1, "", str(refusal).strip().split("\n")[-1]


def _rust(src):
    """(exit code, module text, last line of stderr) of the oracle, or
    None when it is not built."""
    if not os.path.exists(RUST):
        return None
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "p.si")
        with open(path, "w", encoding="utf-8") as h:
            h.write(src)
        r = subprocess.run([RUST, path], capture_output=True, text=True,
                           cwd=sem.REPO, timeout=600)
    assert r.returncode == 0 or r.stdout == "", (r.returncode, r.stdout[:200])
    words = r.stderr.rstrip("\n").split("\n")[-1].replace(
        "silu-conv: unsupported in R2 milestone: ", "", 1)
    return r.returncode, r.stdout, words


def _same_module(left, right):
    return (_host_independent(left).rstrip("\n")
            == _host_independent(right).rstrip("\n"))


@pytest.mark.parametrize("cid,src", ORACLE_CASES, ids=[c[0] for c in ORACLE_CASES])
def test_the_oracle_emits_the_twins_bytes(cid, src):
    conv = _plane("conv", src)
    pyll = _plane("pyll", src)
    assert conv[0] == 0, f"{cid} [conv]: refused: {conv[2]}"
    assert _same_module(conv[1], pyll[1]), f"{cid}: conv != pyll"
    rust = _rust(src)
    if rust is None:
        pytest.skip("silu-conv is not built")
    if rust[0] != 0:
        pytest.skip(f"silu-conv cannot write this shape: {rust[2]}")
    assert _same_module(conv[1], rust[1]), f"{cid}: conv != rust"


# ---------------------------------------------------------------------------
# Real ASan on both planes
# ---------------------------------------------------------------------------
ASAN_CASES = [
    ("asan_find_walks",
     's = ' + _WALK + '\n'
     'for a in range(-9, 9):\n'
     '    for b in range(-9, 9):\n'
     '        print(s.find("\\u4e2d", a, b), s.rfind("", a, b), '
     's.startswith("", a, b), s.endswith("\\u00e9", a, b))\n'),
    ("asan_tuple_built_and_read",
     't = ((1, 2.5, [3], (4,)), "x")\n'
     'for i in range(50):\n'
     '    u = tuple([i, i + 1, i])\n'
     '    print(u.count(i), u.index(i + 1), t[0].count([3]))\n'
     'd = {"b": 2, "a": 1}\n'
     'for k, v in d.items():\n'
     '    print(k, v)\n'
     's = {1, 2}\n'
     'for i in range(20):\n'
     '    s.add(i)\n'
     'print(len(s))\n'),
    ("asan_numeric_and_nan_keys",
     'd = {}\n'
     'for k in [0, 1, 1.0, True, 2, 2.0, False, 0.0, -0.0, 2 ** 62, '
     'float(2 ** 62), 9223372036854775807, -9223372036854775808, 1e18, '
     '2.5, 1.5, -7, -7.0, float("inf"), float("nan")]:\n'
     '    d[k] = d.get(k, 0) + 1\n'
     'print(len(d))\n'
     'for k in [1.0, 3, 2.5, True, 9223372036854775807.0, -9223372036854775808.0]:\n'
     '    print(k in d, d.get(k))\n'
     'nan = float("nan")\n'
     'e = {nan: 1}\n'
     'print(nan in [nan], [nan] == [nan], e == {nan: 1})\n'),
    ("asan_count_and_index_loops",
     't = (1, 2, 3, "x", [1])\n'
     'for i in range(30):\n'
     '    u = tuple([i, i + 1, i])\n'
     '    print(u.count(i + 1), u.index(i), t.count(9), t.count("x"))\n'),
]
ASAN_FAILING = [
    # ends in the method gate's failure
    ("asan_append_to_a_tuple",
     't = (1, 2)\nprint(t.count(1))\nt.append(3)\nprint(t)\n',
     "AttributeError: 'tuple' object has no attribute 'append'"),
    # ends in the tuple branch of the index dispatch
    ("asan_index_miss_on_a_tuple",
     't = (1, 2)\nfor i in range(20):\n'
     '    u = tuple([i, i + 1])\n'
     '    print(u.count(i), u.index(i + 1))\n'
     'print(t.index(9))\n',
     "ValueError: tuple.index(x): x not in tuple"),
    # ends in the item assignment failure
    ("asan_item_assignment_to_a_tuple",
     't = (1, 2)\nprint(t + (3,))\nt[0] = 9\nprint(t)\n',
     "TypeError: 'tuple' object does not support item assignment"),
    # ends in the item deletion failure
    ("asan_item_deletion_on_a_tuple",
     't = (1, 2)\nprint(t * 2)\ndel t[0]\nprint(t)\n',
     "TypeError: 'tuple' object doesn't support item deletion"),
]


@pytest.fixture(scope="module")
def asan_control():
    """The proof that this toolchain really reports an over-read."""
    kind = asan_run.control()
    assert kind == "heap-buffer-overflow", (
        f"a silent sanitizer is worse than none: the control over-read "
        f"answered {kind!r}")


@pytest.fixture(scope="module")
def asan_built(asan_control):
    cells = [(case[0], case[1].encode("utf-8"), b"", ap.PLANE_NAMES)
             for case in ASAN_CASES + ASAN_FAILING]
    built = ap.build_cells(cells)
    yield built
    ap.discard(built)


@pytest.mark.parametrize("cid,src", ASAN_CASES, ids=[c[0] for c in ASAN_CASES])
@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_the_three_paths_are_asan_clean(asan_built, plain_results, cid, src,
                                        plane):
    _work, asan_bin, plain_bin = asan_built[(cid, plane)]
    c_rc, c_out, c_err = plain_results[("asan", cid)]["cpy"]
    assert c_rc == 0, f"{cid}: CPython failed: {c_err}"
    result = asan_run.run(asan_bin, b"", timeout=120)
    assert result.kind is None, (
        f"{cid} [{plane}]: ASan reported {result.summary}\n"
        f"{result.stderr[-2000:]}")
    plain = ap.run_plain(plain_bin, b"")
    assert (result.returncode, result.stdout) == plain, (
        f"{cid} [{plane}]: ASan {(result.returncode, result.stdout)!r} "
        f"!= plain {plain!r}")
    assert (result.returncode, result.stdout) == (0, c_out), f"{cid} [{plane}]"


@pytest.mark.parametrize("cid,src,text", ASAN_FAILING,
                         ids=[c[0] for c in ASAN_FAILING])
@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_the_failure_paths_are_asan_clean(asan_built, plain_results, cid, src,
                                          text, plane):
    """Each program ends in one of the tuple's failures: under the
    sanitizer it fails exactly like the plain build and like CPython -
    the same text after the same output - with no report."""
    _work, asan_bin, plain_bin = asan_built[(cid, plane)]
    c_rc, c_out, c_err = plain_results[("asan", cid)]["cpy"]
    assert (c_rc, c_err) == (1, text), f"{cid}: CPython: {c_err}"
    result = asan_run.run(asan_bin, b"", timeout=120)
    assert result.kind is None, (
        f"{cid} [{plane}]: ASan reported {result.summary}\n"
        f"{result.stderr[-2000:]}")
    plain = ap.run_plain(plain_bin, b"")
    assert (result.returncode, result.stdout) == plain, (
        f"{cid} [{plane}]: ASan {(result.returncode, result.stdout)!r} "
        f"!= plain {plain!r}")
    assert plain[0] == 1, f"{cid} [{plane}]: {plain!r}"
    assert plain[1].startswith(c_out), plain[1]
    tail = plain[1][len(c_out):].decode("utf-8").strip()
    assert re.fullmatch(re.escape(text) + r" \(line \d+\)", tail), (
        f"{cid} [{plane}]: {tail!r} != {text!r}")


NEW_RUNTIME_FUNCTIONS = (
    "rawstr_adjust_range", "rawstr_cp_bounds", "pyobj_push",
    "pyobj_float_is_int", "pyobj_same_or_eq",
)


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_every_new_runtime_function_is_reached(plane):
    """The gates' programs reach every function this round added
    (tests/test_runtime_reachability.py holds that invariant over all
    gates; a function only a refused or never-compiled program reaches
    would silently drop out of the sanitizer's sight)."""
    reached = set()
    for case in ASAN_CASES + ASAN_FAILING:
        reached |= ap.reached(plane, case[1].encode("utf-8"))
    missing = set(NEW_RUNTIME_FUNCTIONS) - reached
    assert not missing, f"{plane}: reached by none of the ASan programs: {sorted(missing)}"
