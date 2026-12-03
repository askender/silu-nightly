"""Structural IR invariant gates: prevent whole bug classes from recurring.

Every assertion here corresponds to a real root-cause bug previously fixed
in the compiler runtime or text emitter:
  1. Dead / unreachable basic blocks in runtime IR (rawstr_repr_escape's
     esc_hex was dead code; pyobj bitwise ops carried dead float_op blocks).
  2. Loop-body allocas in runtime IR (dict_rehash::reh_scan_live grew the
     stack per live entry, risking stack overflow on large dynamic dicts).
  3. One-sided signed `i8` `<` / `<=` comparisons in runtime IR (every
     UTF-8 byte >= 0x80 is negative as signed i8; rawstr_repr_escape
     misclassified every non-ASCII byte as a control character).
  4. Silent default returns in llvmlite_text predicate tables (fcmp "uno"
     silently became "uge", turning every float into "nan").
  5. Silent no-op / null fallbacks in typed_codegen (unknown attribute read
     on a typed value, aug_assign on an undefined name).
"""

import json
import os
import re
import subprocess
import sys

import pytest

from silu import llvmlite_text, typed_codegen
from silu.importer import parse_with_imports
from silu.ir_generator import SiluIRGenerator

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _parse_functions(ll_text):
    """Yield (name, [(label, [lines])]) for every defined function."""
    for chunk in re.split(r"(?m)^(?=define )", ll_text):
        if not chunk.startswith("define "):
            continue
        m = re.match(r'define .*?@"([^"]+)"', chunk)
        if not m:
            continue
        fname = m.group(1)
        body = chunk[chunk.index("{\n") + 2 : chunk.rindex("\n}")]
        blocks = []
        cur_lbl = None
        cur_lines = []
        for line in body.splitlines():
            if line and not line.startswith(" ") and line.endswith(":"):
                if cur_lbl is not None:
                    blocks.append((cur_lbl, cur_lines))
                cur_lbl = line[:-1]
                cur_lines = []
            else:
                cur_lines.append(line)
        if cur_lbl is not None:
            blocks.append((cur_lbl, cur_lines))
        yield fname, blocks


def _runtime_ll_python():
    tree = parse_with_imports("pass\n")
    ir_json = json.dumps(SiluIRGenerator().visit(tree))
    return typed_codegen.TypedCodegen().convert(ir_json)


@pytest.fixture(scope="module")
def runtime_ir():
    return _runtime_ll_python()


def test_runtime_has_no_dead_basic_blocks(runtime_ir):
    """Every basic block in every runtime function must be reachable from entry."""
    dead = []
    for fname, blocks in _parse_functions(runtime_ir):
        if fname == "main" or not blocks:
            continue
        succs = {
            lbl: {
                a or b
                for a, b in re.findall(
                    r'label %"([^"]+)"|label %([A-Za-z0-9_.$]+)',
                    "\n".join(lines),
                )
            }
            for lbl, lines in blocks
        }
        entry = blocks[0][0]
        vis = {entry}
        stack = [entry]
        while stack:
            u = stack.pop()
            for v in succs.get(u, ()):
                if v not in vis:
                    vis.add(v)
                    stack.append(v)
        for lbl, _ in blocks:
            if lbl not in vis:
                dead.append(f"{fname}::{lbl}")
    assert not dead, f"Dead basic blocks in runtime IR: {dead}"


def test_runtime_has_no_loop_body_allocas(runtime_ir):
    """No runtime function may execute an alloca inside a loop (stack overflow)."""
    loop_allocas = []
    for fname, blocks in _parse_functions(runtime_ir):
        if fname == "main" or len(blocks) <= 1:
            continue
        succs = {
            lbl: {
                a or b
                for a, b in re.findall(
                    r'label %"([^"]+)"|label %([A-Za-z0-9_.$]+)',
                    "\n".join(lines),
                )
            }
            for lbl, lines in blocks
        }
        for idx, (lbl, lines) in enumerate(blocks):
            if idx == 0:
                continue
            allocas = [ln.strip() for ln in lines if "= alloca " in ln]
            if not allocas:
                continue
            seen = set()
            stack = list(succs.get(lbl, ()))
            while stack:
                u = stack.pop()
                if u == lbl:
                    loop_allocas.append(f"{fname}::{lbl}: {allocas}")
                    break
                if u not in seen:
                    seen.add(u)
                    stack.extend(succs.get(u, ()))
    assert not loop_allocas, f"Loop-body allocas in runtime IR: {loop_allocas}"


def test_runtime_has_no_one_sided_signed_i8_upper_bound(runtime_ir):
    """Every `icmp slt/sle i8 %x, C` (without a matching `sge/sgt` lower bound
    on the same register in the same block) misclassifies UTF-8 bytes >= 0x80
    as negative. Use `icmp_unsigned` for byte comparisons."""
    suspects = []
    for fname, blocks in _parse_functions(runtime_ir):
        if fname == "main":
            continue
        for lbl, lines in blocks:
            # Collect registers that have a non-negative lower bound in this block
            bounded_lo = set()
            for ln in lines:
                m1 = re.search(r'icmp s(ge|gt) i8 (%"[^"]+"), (\d+)', ln)
                if m1:
                    bounded_lo.add(m1.group(2))
                m2 = re.search(r'icmp s(le|lt) i8 (\d+), (%"[^"]+")', ln)
                if m2:
                    bounded_lo.add(m2.group(3))
            for ln in lines:
                m = re.search(r'icmp s(lt|le) i8 (%"[^"]+"), (\d+)', ln)
                if m and m.group(2) not in bounded_lo:
                    suspects.append(f"{fname}::{lbl}: {ln.strip()}")
    assert not suspects, (
        "One-sided signed i8 upper-bound comparison (misclassifies UTF-8 bytes "
        f">= 0x80): {suspects}"
    )


def test_llvmlite_text_rejects_unknown_predicates():
    """Predicate helpers must raise loudly instead of falling back to ge/sge/uge."""
    with pytest.raises(ValueError, match="unknown fcmp predicate"):
        llvmlite_text._fcmp_pred("u", "bogus")
    with pytest.raises(ValueError, match="unknown icmp predicate"):
        llvmlite_text._icmp_signed_pred("bogus")
    with pytest.raises(ValueError, match="unknown icmp predicate"):
        llvmlite_text._icmp_unsigned_pred("bogus")
    assert llvmlite_text._fcmp_pred("u", "uno") == "uno"
    assert llvmlite_text._fcmp_pred("o", "ord") == "ord"


@pytest.mark.parametrize(
    "src,expected_fragment",
    [
        ("x: int = 5\nprint(x.nope)\n", "is not supported"),
        ("s: str = 'hi'\nprint(s.nope)\n", "is not supported"),
        ("nope += 1\n", "is not defined"),
    ],
)
def test_no_silent_null_fallback_in_converter(tmp_path, src, expected_fragment):
    """Unsupported attribute reads and undefined aug_assign must fail loudly."""
    p = tmp_path / "bad.si"
    p.write_text(src)
    r = subprocess.run(
        [sys.executable, "-m", "silu", "build", str(p), "-o", str(tmp_path / "out")],
        capture_output=True,
        text=True,
        cwd=REPO,
        timeout=120,
    )
    assert r.returncode != 0, f"expected loud error, got rc=0: {r.stdout}"
    assert expected_fragment in (r.stderr + r.stdout), (r.stderr, r.stdout)
