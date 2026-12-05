"""Invariant: every runtime function is reachable from a program the
ASan gates run. SLOW layer (CI `gates` job, listed after the ASan
modules it sums up). Static: one compile per gate cell and no
sanitizer build, and a cell another ASan module compiled earlier in
the same pytest session is free - which is what makes it cheap there
and costly in the fast job: that job ignores the three slow modules,
so this one would have to compile their cells itself (about 200: the
reachability of MUST_PANIC and of the battery's probes is what those
modules exist to build). It was a fast-layer module for a day, at
about 84 s of children CPU in a job that was at 26.5 of its 30
minutes on 2026-12-05. `python3 tools/runtime_reach.py` prints the
same table without pytest.

The runtime prefix of the emitted .ll - 237 functions on the day this
was written - is byte-pinned by every parity gate. Being pinned says
the text is the same on every plane, not that any of it ever ran under
a sanitizer. A runtime function that no gate program can reach from
`main` has never executed instrumented: when five boxed bit operations
were rewritten two days before this invariant existed, the ASan gate
could not have seen a mistake in them, and the whole Json/tagged layer
had never run under ASan at all.

The rule: over the (program, plane) cells the gates build - each
gate's `gate_programs()`, the same list the sanitizer runs - the union
of the functions reachable from `main` must cover the prefix, minus an
explicit allowlist that may only shrink:

- a NEW runtime function no gate program reaches fails this test. Add a
  program that reaches it to tests/test_asan_reachers.py (and say
  which functions it reaches there);
- an allowlisted function that becomes reachable, or disappears from
  the prefix, fails too: drop the entry. The entries are the functions
  no converter can call today - dead code kept in the prefix - with the
  evidence for that claim.

Reachability is static (tools/runtime_reach.py): a cold branch counts,
and nothing here says which branch inside a function ran. What it does
say exactly is the opposite - an unreached function has not run.
"""

import os
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))

import runtime_reach as rr  # noqa: E402
from tests import asan_programs as ap  # noqa: E402
from tests import (  # noqa: E402
    test_asan_battery, test_asan_panics, test_asan_reachers,
    test_asan_runtime,
)

# every gate that builds .ll modules under the sanitizer
GATES = (test_asan_runtime, test_asan_reachers, test_asan_panics,
         test_asan_battery)

# Functions reachable from no gate program, and why that is accepted.
# Only names the evidence below was checked for; drop an entry when a
# gate program reaches the function (the test says which) or the
# function leaves the prefix.
UNREACHED = {
    "rawlist_set":
        "no caller in any converter (silu/*.py, the flat twin, "
        "silu-conv.rs): typed list stores go through the inlined "
        "_inline_list_slot since 58d77b4. Dead.",
    "rawlist_str_ptr":
        "no caller in any converter; reference/STATUS.md already lists "
        "it as a dead function. Dead.",
    "tagged_bits":
        "no caller in any converter: json_int and friends read through "
        "json_unwrap_int, never the generic accessors. Dead.",
    "tagged_ptr":
        "no caller in any converter (see tagged_bits). Dead.",
    "pyobj_iter_len":
        "its only caller is the opt-in SILU_CODEGEN=dynamic backend "
        "(silu/silu_ir_to_llvm.py); the typed converter, the flat twin "
        "and the Rust oracle never call it. Dead on every shipping plane.",
    "pyobj_fn_self":
        "live in the emitter (the self-first arm of the funcref "
        "dispatch) but no program reaches the arm: a bound method taken "
        "as a value falls through to a null box and answers None - "
        "pinned strict in tests/test_asan_reachers.py. Blocked by that "
        "bug, not dead.",
}


class Coverage:
    """{runtime function: {pid}} over every gate cell, plus the number
    of (program, plane) cells the gates build."""

    def __init__(self, reached_by, cells):
        self.reached_by, self.cells = reached_by, cells

    def by(self, name):
        return sorted(self.reached_by.get(name, ()))


@pytest.fixture(scope="module")
def coverage():
    """{pid: {runtime function}} over every gate cell a plane accepts."""
    ap.ensure_siluc1()
    cells = [(pid, plane, src) for gate in GATES
             for pid, src, _stdin, planes in gate.gate_programs()
             for plane in planes]

    def reach(cell):
        pid, plane, src = cell
        try:
            return pid, set(ap.reached(plane, src))
        except ap.PlaneRefused:
            return pid, set()

    reached_by = {}
    with ThreadPoolExecutor(max_workers=ap.WORKERS) as ex:
        # a list, not a dict by id: the runtime gate pins one name with
        # two different sources
        for pid, names in ex.map(reach, cells):
            for name in names:
                reached_by.setdefault(name, set()).add(pid)
    yield Coverage(reached_by, cells)


def test_the_checker_sees_a_call():
    """Control for the analysis itself: a called function is reachable,
    a merely defined one is not, and a module without main reaches
    nothing."""
    module = ('define void @"a"(i64 %".1") {\ncall void @"b"(i64 1)\nret void\n}\n'
              'define void @"b"(i64 %".1") {\nret void\n}\n'
              'define i32 @"main"() {\ncall void @"a"(i64 0)\nret i32 0\n}\n')
    assert rr.reachable(module) == {"main", "a", "b"}
    assert rr.reachable('define void @"lonely"() {\nret void\n}\n') == set()


def test_the_snapshots_are_the_emitted_prefix():
    """The function list this invariant uses is the prefix the
    toolchain emits right now (the Rust oracle's snapshots of it)."""
    assert rr.runtime_functions() == rr.live_runtime()


def test_every_runtime_function_is_reached(coverage):
    prefix = rr.runtime_functions()
    missing = sorted(prefix - set(coverage.reached_by) - set(UNREACHED),
                     key=lambda f: (rr.family(f), f))
    assert not missing, (
        "%d runtime function(s) are reachable from no program of the ASan "
        "gates: %s\nReach them with a program in tests/test_asan_reachers.py; "
        "allowlist only a function no converter can call (UNREACHED, with "
        "the evidence)." % (len(missing), missing))


@pytest.mark.parametrize("name", sorted(UNREACHED), ids=sorted(UNREACHED))
def test_allowlisted_function_is_still_unreached(coverage, name):
    """The allowlist only shrinks: an entry must still exist in the
    prefix and still be unreached."""
    assert name in rr.runtime_functions(), (
        "STALE: %s is no longer a runtime function - drop it from UNREACHED"
        % name)
    assert name not in coverage.reached_by, (
        "STALE: %s is now reached by %s - drop it from UNREACHED"
        % (name, coverage.by(name)))
