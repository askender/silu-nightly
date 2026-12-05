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
"""

import os
import sys

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))
sys.path.insert(0, os.path.join(REPO, "tests"))

from tests import asan_programs as ap  # noqa: E402
from tests import test_semantics_vs_cpython as sem  # noqa: E402


def gate_programs():
    """(id, source bytes, stdin, planes): every MUST_PANIC program."""
    return [("panic/" + name, src.encode("utf-8"), b"", ap.PLANE_NAMES)
            for name, src, _before, _text in sem.MUST_PANIC]


@pytest.fixture(scope="module")
def built():
    pairs = ap.build_cells(gate_programs())
    yield pairs
    ap.discard(pairs)


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
@pytest.mark.parametrize("name,src,before,text", sem.MUST_PANIC,
                         ids=[case[0] for case in sem.MUST_PANIC])
def test_panic_path_is_memory_safe(built, name, src, before, text, plane):
    _work, asan_binary, plain_binary = built[("panic/" + name, plane)]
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
