"""Wave 8: star items in the reference interpreter's sequence patterns.

`case [a, *b]` never matched a subject of another length than the
pattern's item count: the interpreter counted the star item as ONE item
and required `len(subject) == len(patterns)`, so `match [1, 2, 3]` fell
through to `case _` where CPython binds `a = 1`, `b = [2, 3]` (the
sweep's finding R1: 8 of 12 star variants wrong; the compiled planes
refuse a sequence pattern on a dynamic subject, so only the reference
plane was wrong - and `silu verify` takes it as the reference).

Now the items before the star match from the left, the items after it
from the right, and the star takes what is left as a new list, as
CPython does; a bare `*_` discards it. Expected values come from real
CPython at test time.
"""

import pytest

from tests import test_semantics_vs_cpython as sem

STAR_PATTERNS = [
    ("star_at_the_end",
     'xs = [1, 2, 3]\nmatch xs:\n    case [a, *b]:\n        print("m", a, b)\n'
     '    case _:\n        print("other")\n'),
    ("star_at_the_start",
     'xs = (1, 2, 3)\nmatch xs:\n    case [*b, a]:\n        print("m", b, a)\n'
     '    case _:\n        print("other")\n'),
    ("star_in_the_middle",
     'xs = [1, 2, 3, 4]\nmatch xs:\n    case [a, *b, c]:\n'
     '        print("m", a, b, c)\n    case _:\n        print("other")\n'),
    ("too_short_for_the_fixed_items",
     'xs = [1]\nmatch xs:\n    case [a, b, *rest]:\n        print("m", a, b, rest)\n'
     '    case _:\n        print("other")\n'),
    ("exactly_the_fixed_items",
     'xs = [1, 2]\nmatch xs:\n    case [a, b, *rest]:\n'
     '        print("m", a, b, rest)\n    case _:\n        print("other")\n'),
    ("empty_subject",
     'xs = []\nmatch xs:\n    case [a, *rest]:\n        print("m", a, rest)\n'
     '    case [*rest]:\n        print("empty", rest)\n'),
    ("unnamed_star_with_a_guard",
     'xs = [1, 2]\nmatch xs:\n    case [1, *rest] if len(rest) > 1:\n'
     '        print("first", rest)\n    case [1, *_]:\n        print("second")\n'
     '    case _:\n        print("other")\n'),
    ("guard_reads_the_star_binding",
     'xs = [1, 2, 3]\nmatch xs:\n    case [a, b, *rest] if rest:\n'
     '        print("first", a, b, rest)\n    case [a, *rest]:\n'
     '        print("second", a, rest)\n'),
    ("in_a_function",
     "def f(xs):\n    match xs:\n        case [a, *b]:\n            return (a, b)\n"
     "    return None\nprint(f([1, 2, 3]), f([]))\n"),
    ("nested_sequence",
     'xs = [1, [2, 3]]\nmatch xs:\n    case [a, [b, *c]]:\n'
     '        print("m", a, b, c)\n'),
    ("inside_an_or_pattern",
     'xs = [1, 2]\nmatch xs:\n    case [3, *c] | [1, *c]:\n        print("m", c)\n'
     '    case _:\n        print("other")\n'),
    ("a_str_is_not_a_sequence",
     'match "ab":\n    case [x, y]:\n        print("seq")\n    case _:\n'
     '        print("other")\n'),
    ("the_binding_is_a_list_for_a_tuple_subject",
     "match (1, 2):\n    case [x, *y]:\n        print(\"m\", x, y, y == [])\n"
     '    case _:\n        print("other")\n'),
    ("longer_and_shorter_patterns_first",
     'xs = [1, 2, 3]\nmatch xs:\n    case [1, 2, 3, 4]:\n        print("four")\n'
     '    case [_]:\n        print("one")\n    case _:\n        print("other")\n'),
    # the shapes without a star, as they were
    ("no_star_exact",
     'match [1, 2]:\n    case [1, 2]:\n        print("pair")\n    case _:\n'
     '        print("other")\n'),
    ("no_star_tuple_pattern_on_a_list",
     'match [1, 2]:\n    case (1, x):\n        print("m", x)\n    case _:\n'
     '        print("other")\n'),
    ("a_wildcard_and_a_literal",
     "for xs in [[0], [1], [1, 2]]:\n    match xs:\n        case [1]:\n"
     '            print("one")\n        case [_]:\n            print("other one")\n'
     '        case _:\n            print("more")\n'),
]


@pytest.mark.parametrize("cid,src", STAR_PATTERNS,
                         ids=[c[0] for c in STAR_PATTERNS])
def test_interpreter_matches_cpython(cid, src):
    want = sem._cpython(src)
    assert sem._interp(src) == want, f"{cid}: interpreter != CPython"
