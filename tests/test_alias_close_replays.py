#!/usr/bin/env python3
"""
Structural pins for the work the alias closure does
(silu/typed_codegen.py, _alias_close): the summaries it replays grow
with the call graph the program actually has - linear in the functions
of a call chain - and not with the square of them, and statements that
add no call add no replays.

The counts are exact and machine-independent (a subclass counts the
_alias_replay calls); the compile seconds they stand for are not.
Measured on this machine at the change that introduced the worklist
(the count is of one conversion of the program, Python plane): the
every-summary replay it replaced needed 90 / 324 replays for chains of
12 / 24 functions and grew ~3.6x per doubling (a 10,000-line chain
cost 30.0 CPU seconds user time where the front end of fe86f42
compiled the same shape in 10.1; at 25,000 lines the every-summary
binary ballooned past 12 GB of resident memory and died without
output). The worklist needs 34 / 70 / 142 for 12 / 24 / 48 (~2x per
doubling), and the same chain compiles in 13.9 s. A module-level tail
of 400 call-free statements leaves the chain's count where it was
(70 with the tail at 20 and at 400 alike).
"""

import ast
import json

from silu.ir_generator import SiluIRGenerator
from silu.typed_codegen import TypedCodegen


class _CountingCodegen(TypedCodegen):
    """The converter, counting the closure's summary replays."""

    def __init__(self):
        super().__init__()
        self.replays = 0

    def _alias_replay(self, rec):
        self.replays += 1
        return super()._alias_replay(rec)


def _chain_source(n: int, tail: int = 0) -> str:
    """A call chain f0 -> f1 -> ... over one list, plus `tail`
    module-level statements that bind and read lists but call
    nothing."""
    lines = []
    for i in range(n):
        lines.append("def f%d(a: list[int]) -> int:" % i)
        lines.append("    a[%d %% 4] = a[%d %% 4] + %d" % (i % 4, i % 4, i))
        if i + 1 < n:
            lines.append("    b = f%d(a)" % (i + 1))
            lines.append("    return b + 1")
        lines.append("    return a[0]")
    lines.append("xs: list[int] = [1, 2, 3, 4]")
    lines.append("print(f0(xs))")
    for i in range(tail):
        lines.append("m%d: list[int] = [%d, %d]" % (i, i, i + 1))
    for i in range(tail):
        lines.append("u%d = m%d[0] + m%d[1]" % (i, i, i))
    return "\n".join(lines) + "\n"


def _replays(n: int, tail: int = 0) -> int:
    tree = ast.parse(_chain_source(n, tail))
    ir_result = SiluIRGenerator().visit(tree)
    conv = _CountingCodegen()
    out = conv.convert(json.dumps(ir_result))
    assert len(out) > 1000
    return conv.replays


def test_chain_replays_grow_linearly():
    small = _replays(12)
    big = _replays(24)
    # the worklist replays a summary when it is new or when a callee's
    # summary changed under it: per chain link a constant number of
    # replays (~3 per function measured). The every-summary replay this
    # replaced was at 90 / 324 here - 3.6x per doubling, i.e. quadratic
    assert big <= 2.5 * small
    # and the constant is small: at most a handful of replays per
    # function of the chain (34 and 70 measured)
    assert small <= 4 * 12
    assert big <= 4 * 24


def test_replays_ignore_call_free_statements():
    """Statements that bind and read containers but call nothing add no
    closure work: the chain's replay count is the same with a tail of
    20 and of 400 of them."""
    short = _replays(24, tail=20)
    long = _replays(24, tail=400)
    assert long == short


def test_chain_replays_stay_linear_past_two_doublings():
    """The same rule four sizes out: 24 -> 48 functions doubles the
    summaries and the edges, and the replays follow (142 measured for
    48; the every-summary replay needed ~1300 there)."""
    assert _replays(48) <= 2.5 * _replays(24)
