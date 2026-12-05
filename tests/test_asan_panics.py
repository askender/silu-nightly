"""SLOW LAYER. The MUST_PANIC programs under a real AddressSanitizer,
on both converter planes.

tests/test_semantics_vs_cpython.py MUST_PANIC are the programs that
must fail loudly: out-of-range indices, missing keys, a zero range
step, shift counts, i64 overflow, int()/float() of malformed text,
mutating a dict under its own loop. Those paths are where the runtime's
checks sit - and before this gate none of them had ever run
instrumented: the ASan gate took the MATCH tables only. A check that
reads one byte past its buffer before it fires looks exactly like a
correct check in every byte gate.

The contract under the sanitizer is the semantic gate's contract, plus
two clauses:

- the program dies by ITS OWN panic: non-zero exit, the pinned prefix on
  stdout, the pinned message after it, and no sanitizer report;
- stdout and exit status equal those of the uninstrumented build of the
  same module - the message is not merely "some panic", it is the one.

The prefix check is what makes "no report BEFORE the panic" exact: a
report would abort the program with the sanitizer's exit status and an
explanation on stderr instead of the panic line on stdout.

A program a plane produces no module for is skipped, showing the
plane's message: a refusal at compile time is a loud failure too, and
nothing ran that could be checked. The semantic gate owns whether that
is acceptable for a given program (a converter that dies on it is a
bug there); this gate only refuses to go quiet wholesale - the
canaries below must keep producing a module on both planes.
"""

import os
import sys

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))
sys.path.insert(0, os.path.join(REPO, "tests"))

from tests import asan_programs as ap  # noqa: E402
from tests import test_semantics_vs_cpython as sem  # noqa: E402

# one per family of check: arithmetic, range, the typed container
# bounds, the dict watch
CANARIES = ("pow_overflow_panics", "range_zero_step_runtime",
            "typed_list_index_miss_panics", "dynamic_dict_insert_under_loop")


def gate_programs():
    """(id, source bytes, stdin, planes): every MUST_PANIC program."""
    return [("panic/" + name, src.encode("utf-8"), b"", ap.PLANE_NAMES)
            for name, src, _before, _text in sem.MUST_PANIC]


@pytest.fixture(scope="module")
def built():
    """({(id, plane): builds}, {(id, plane): why the plane produced no
    module}) - compiled once for the whole module."""
    modules, refused = ap.compile_accepted(gate_programs())
    for name in CANARIES:
        silent = sorted(plane for pid, plane in refused
                        if pid == "panic/" + name)
        assert not silent, (
            "%s produces no module on %s - the panic paths are leaving "
            "the runtime: %s" % (name, silent, refused))
    binaries = ap.build_modules(modules)
    yield binaries, refused
    ap.discard(binaries)


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
@pytest.mark.parametrize("name,src,before,text", sem.MUST_PANIC,
                         ids=[case[0] for case in sem.MUST_PANIC])
def test_panic_path_is_memory_safe(built, name, src, before, text, plane):
    binaries, refused = built
    key = ("panic/" + name, plane)
    if key not in binaries:
        pytest.skip("the plane produces no module for it: " + refused[key])
    _work, asan_binary, plain_binary = binaries[key]
    result, plain = ap.verdict(asan_binary, plain_binary)
    assert result.kind is None, "%s[%s]: %s\n%s" % (
        name, plane, result.summary, result.stderr[-3000:])
    before = before.encode("utf-8")
    assert plain[0] != 0 and plain[1].startswith(before), (
        "%s[%s]: the plain build no longer panics: %r" % (name, plane, plain))
    assert text.encode("utf-8") in plain[1][len(before):], plain[1]
    assert (result.returncode, result.stdout) == plain, (
        "%s[%s]: instrumented run %r, plain %r" % (
            name, plane, (result.returncode, result.stdout), plain))
