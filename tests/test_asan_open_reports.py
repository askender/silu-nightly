"""ASan reports that are open on main, pinned - FAST layer (twelve
tiny builds, about ten seconds of CPU).

Every other gate here is green. This one HELD the programs that made
a real AddressSanitizer report and had to keep doing so visibly: a
report that is not pinned is a report nobody owns. Each was found on
2026-12-05 while widening the gates and minimised by hand to two lines
or fewer.

None is open now (2026-12-24). The last one was `subscript_none`:
`None` is a NULL `pyobj*`, and the boxed runtime read the tag word of
its receiver or argument before it checked for one. The runtime
functions that read a box's tag first now start with an entry guard
(`_null_entry_guard` in silu/pyobj_runtime.py: pyobj_subscript,
pyobj_subscript_set, pyobj_contains, pyobj_iter_keys; pyobj_add, the
arithmetic template and the orderings carry their own; pyobj_fn_callN
in silu/typed_codegen.py) and answer CPython's TypeError. The same
guards closed two SILENT answers: an ordering against a run-time None
answered False, and under the driver's LTO link the folded null read
let `None + 1` print nothing and exit 0 (the runtime_none rows of
tests/test_dynamic_semantics.py).

Five programs that used to be pinned here are ordinary tests now:

- `d.update()` is a valid no-op in CPython (the argument-count gate of
  silu/typed_call.py no longer pads it with a null the runtime read);
- a method on the None literal is refused at compile time;
- `add_none` (`print(None + 1)`) and `iterate_none` (`for c in None`)
  are refused at compile time since 2026-12-09: the None LITERAL as a
  dynamic operand (a binary operand, an iterable, the container of an
  `in`, a subscripted object, an ordering comparison) is a TypeError in
  CPython's words, in the converter's `_refuse_none_node` /
  `_refuse_none_binop` (tests/test_wave5_none_literal.py). The gate
  keeps asserting that these two stay refusals;
- `subscript_none`: a None that is only a RUN-TIME value (a parameter,
  a container element), answered by the runtime's entry guard.

`x: str = None` is the same family one layer up: the converter stores
None into a typed str slot. It is an ordinary test below.

The contract is the one the language promises for an invalid program:
a loud, explained, non-zero exit - never a report, never a signal. A
compile-time refusal counts (the gate then has nothing to build). The
pins are strict: the fix turns them red (XPASS) until the pin is
dropped. Dropping = setting the entry's last column to None: the
program stays in the gate as an ordinary test, so the path that used
to crash keeps running under the sanitizer.
"""

import tempfile

import pytest

from tests import asan_programs as ap  # noqa: E402

PLANE = "conv"

# (id, source, first frame of today's report, what CPython answers,
#  why it is open - None once fixed: the entry is then an ordinary test)
OPEN = [
    ("str_slot_holds_none",
     "x: str = None\nprint(len(x))\n",
     "main + 32 (len of the typed slot loads the header of a null handle)",
     "TypeError: object of type 'NoneType' has no len()",
     None),
    ("subscript_none",
     "o: object = None\nprint(o[0])\n",
     "pyobj_subscript + 12 (tag word of a null receiver)",
     "TypeError: 'NoneType' object is not subscriptable",
     None),
    ("add_none",
     "print(None + 1)\n",
     "pyobj_add + 28 (tag word of a null operand)",
     "TypeError: unsupported operand type(s) for +: 'NoneType' and 'int'",
     None),
    ("iterate_none",
     "for c in None:\n    print(c)\n",
     "pyobj_iter_keys + 32 (tag word of a null iterable)",
     "TypeError: 'NoneType' object is not iterable",
     None),
    ("method_on_none",
     "print(None.upper())\n",
     "main + 28 (the receiver's tag word, inlined)",
     "AttributeError: 'NoneType' object has no attribute 'upper'",
     None),
]

def _pin(case):
    """An OPEN entry as a test case: xfail(strict) while the last
    column says why, an ordinary test once it is None."""
    if case[4] is None:
        return pytest.param(*case, id=case[0])
    return pytest.param(*case,
                        # raises: only the report itself is "still
                        # open" - a missing binary or a failed build
                        # is an error (on CI the six pins were xfailed
                        # by a FileNotFoundError and nobody saw it)
                        marks=pytest.mark.xfail(strict=True,
                                               raises=AssertionError,
                                               reason=case[4]),
                        id=case[0])


PINS = [_pin(case) for case in OPEN]


@pytest.fixture(scope="module")
def state():
    """{id: (workdir, asan binary, plain binary) or None for a
    compile-time refusal - an acceptable end state, not an error."""
    out = {}
    for pid, src, _frame, _cpython, _why in OPEN:
        try:
            ll = ap.plane_ll(PLANE, src.encode("utf-8"))
        except ap.PlaneRefused:
            out[pid] = None
            continue
        work = tempfile.mkdtemp(prefix="silu_asan_open_")
        out[pid] = (work,) + ap.build_pair(ll, work)
    yield out
    for value in out.values():
        if value is not None:
            ap.remove_quietly(value[0])


@pytest.mark.parametrize("pid,src,frame,cpython,why", PINS)
def test_invalid_program_fails_loudly_not_by_report(state, pid, src, frame,
                                                    cpython, why):
    built = state[pid]
    if built is None:
        return  # refused at compile time: nothing left to check
    result, plain = ap.verdict(built[1], built[2])
    assert result.kind is None, "%s: %s (%s)\n%s" % (
        pid, result.summary, frame, result.stderr[-3000:])
    assert plain[0] not in (0, None) and plain[1], (
        "%s: the plain build must explain itself (CPython: %s); got %r"
        % (pid, cpython, plain))
    assert (result.returncode, result.stdout) == plain
