"""SLOW LAYER. The probe battery's programs under a real AddressSanitizer.

tools/probe_battery.py is the repo's widest execution check: real Python
programs on six planes against CPython. None of them had ever run under
a sanitizer - every plane there links with a plain clang. The battery
proves answers; it cannot see a runtime that reads one byte past a
buffer, frees early, or walks past the end of an exact-size allocation
when the answer happens to stay right.

Scope: every battery probe the compiled plane accepts, with the probe's
own stdin. Acceptance is decided when the gate runs, by `siluc1` - the
compiler core inside `siluc` - and a refused probe is SKIPPED, with the
compiler's message as the reason (there is nothing to run). A probe
whose source another ASan gate already builds is not built twice: the
semantic gate's tables are pinned into the battery verbatim, and
tests/test_asan_runtime.py and test_asan_panics.py run those on both
planes.

The contract for an accepted probe: no sanitizer report, and the same
exit status and stdout as the uninstrumented build of the same module.
Not "matches CPython" - that is the battery's own verdict (MATCH or
PANIC); this gate adds the memory-safety half.

Skipping on refusal can make a gate pass vacuously: a compiler that
refused every probe would be all-skips and green. The canaries rule
that out - a few probes from different families that the plane accepts
today and must keep accepting.
"""

import os
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))

import probe_battery as pb  # noqa: E402
from tests import asan_programs as ap  # noqa: E402
from tests import test_asan_panics, test_asan_runtime  # noqa: E402

PLANE = "conv"
# probes the plane accepts today, one per family of the language
CANARIES = ("str/slice_and_index", "list/typed_int", "dict/basic",
            "func/recursion", "int/bitwise", "io/input",
            "class/record_methods", "tuple/basic")


def gated_elsewhere():
    """Source bytes another ASan gate already builds."""
    sources = set()
    for gate in (test_asan_runtime, test_asan_panics):
        for _pid, src, _stdin, _planes in gate.gate_programs():
            sources.add(src)
    return sources


def probes():
    """The battery's probes that no other ASan gate builds."""
    already = gated_elsewhere()
    return [p for p in pb._pinned() + pb.EXPLORATORY
            if p.src.encode("utf-8") not in already]


def cell(probe):
    return ("battery/" + probe.key, probe.src.encode("utf-8"),
            (probe.stdin or "").encode("utf-8"), (PLANE,))


def gate_programs():
    """The candidate cells (a probe the plane refuses yields no module
    there, so it contributes nothing to the reachability invariant)."""
    return [cell(p) for p in probes()]


class Accepted:
    """{(pid, plane): builds} of the accepted probes and {key: why} of
    the refused ones."""

    def __init__(self, pairs, refused):
        self.pairs, self.refused = pairs, refused


@pytest.fixture(scope="module")
def accepted():
    def accept(probe):
        try:
            ap.plane_ll(PLANE, probe.src.encode("utf-8"))
            return probe, None
        except ap.PlaneRefused as exc:
            # one line, the compiler's last words first
            return probe, " ".join(str(exc).split())[-200:]
    with ThreadPoolExecutor(max_workers=ap.WORKERS) as ex:
        verdicts = list(ex.map(accept, probes()))
    ok = [probe for probe, why in verdicts if why is None]
    pairs = ap.build_cells([cell(p) for p in ok])
    yield Accepted(pairs, {p.key: why for p, why in verdicts if why})
    ap.discard(pairs)


@pytest.mark.parametrize("probe", probes(), ids=[p.key for p in probes()])
def test_probe_is_memory_safe(accepted, probe):
    if (cell(probe)[0], PLANE) not in accepted.pairs:
        pytest.skip("the compiled plane refuses this probe: "
                    + accepted.refused[probe.key])
    _work, asan_binary, plain_binary = accepted.pairs[(cell(probe)[0], PLANE)]
    stdin = cell(probe)[2]
    result, plain = ap.verdict(asan_binary, plain_binary, stdin)
    assert result.kind is None, "%s: %s\n%s" % (
        probe.key, result.summary, result.stderr[-3000:])
    assert (result.returncode, result.stdout) == plain, (
        "%s: instrumented run %r, plain %r" % (
            probe.key, (result.returncode, result.stdout), plain))


def test_the_plane_still_accepts_the_canaries(accepted):
    """Without this, a compiler that refuses every probe turns the
    whole module into skips."""
    lost = {key: accepted.refused[key] for key in CANARIES
            if ("battery/" + key, PLANE) not in accepted.pairs}
    assert not lost, "the compiled plane refuses probes it must accept: %s" % lost
