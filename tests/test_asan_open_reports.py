"""ASan reports that are open on main, pinned - FAST layer (twelve
tiny builds, about ten seconds of CPU).

Every other gate here is green. This one holds the programs that make
a real AddressSanitizer report on today's compiler and must keep doing
so visibly: a report that is not pinned is a report nobody owns. Each
was found on 2026-12-05 while widening the gates and minimised by hand
to two lines or fewer.

None of the root causes is a runtime emitter, so none was fixed here:

- `None` is a NULL `pyobj*`, and the boxed runtime reads the tag word
  of its receiver or argument before it checks for one (`SEGV on
  unknown address 0x0`, first frame in the table). The fix is an entry
  check on every pointer-taking runtime function with a loud TypeError
  - the "null pointer entry check" item of reference/STATUS.md, a user
  decision that touches four implementations. `x: str = None` is the
  same family one layer up: the converter stores None into a typed str
  slot.

ONE report is still open and pinned: `subscript_none` (`o: object =
None; print(o[0])`) - a None that is only a RUN-TIME value.

Four programs that used to be pinned here are ordinary tests now:

- `d.update()` is a valid no-op in CPython (the argument-count gate of
  silu/typed_call.py no longer pads it with a null the runtime read);
- a method on the None literal is refused at compile time;
- `add_none` (`print(None + 1)`) and `iterate_none` (`for c in None`)
  are refused at compile time since 2026-12-09: the None LITERAL as a
  dynamic operand (a binary operand, an iterable, the container of an
  `in`, a subscripted object, an ordering comparison) is a TypeError in
  CPython's words, in the converter's `_refuse_none_node` /
  `_refuse_none_binop` (tests/test_wave5_none_literal.py). Their pins
  were dropped the documented way - last column None - so the gate
  keeps asserting that these two stay refusals. No entry check was
  added to any runtime function: a None that only appears at run time
  (`o: object = None`, a parameter, a container element) still fails
  the old way, by design, until the user decides that item.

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

NONE_FAMILY = (
    "`None` is a NULL pyobj* and the boxed runtime reads a tag word "
    "before it checks for one (SEGV on address 0x0). Fix = an entry "
    "check on every pointer-taking runtime function with a loud "
    "TypeError, the null-pointer entry-check item of "
    "reference/STATUS.md (four implementations); for the typed str slot "
    "a compile-time refusal of `x: str = None`.")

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
     NONE_FAMILY),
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
