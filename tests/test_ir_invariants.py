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
  6. Allocas outside the entry block in user functions: an alloca in a
     loop body is a dynamic one that grows the stack on every iteration.
     `int(s)` in a two-million-iteration loop segfaulted at every -O level
     (its out-parameter escapes into a call, so no optimizer removes it).
     Pinned on the whole corpus, on a program nesting every loop slot
     inside another loop, and at the source level.
"""

import ast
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
sys.path.insert(0, os.path.join(REPO, "reference"))

import diff_harness as dh  # noqa: E402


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


# --- user functions: every alloca lives in the entry block ---------------
# A user-codegen alloca is fine wherever it sits only until the statement
# moves into a loop: `int(s)` in a two-million-iteration loop grew the
# stack 8 bytes per iteration and segfaulted on every plane, at every -O
# level. The hoist is one helper (_entry_alloca), so the rule is pinned
# three ways: on the IR of real programs, on a program that nests every
# loop slot inside another loop, and on the converter source itself.

def _user_ll(src: str) -> str:
    """Full .ll of a Silu source through the Python converter."""
    tree = parse_with_imports(src)
    ir_json = json.dumps(SiluIRGenerator().visit(tree))
    return typed_codegen.TypedCodegen().convert(ir_json)


@pytest.fixture(scope="module")
def runtime_names(runtime_ir):
    return {name for name, _ in _parse_functions(runtime_ir)}


def _non_entry_allocas(ll_text, runtime_names):
    """`fn::block: line` for every alloca outside the entry block of a
    function the runtime prefix does not define (main included)."""
    out = []
    for fname, blocks in _parse_functions(ll_text):
        if fname in runtime_names:
            continue
        for lbl, lines in blocks[1:]:
            out += [f"{fname}::{lbl}: {ln.strip()}"
                    for ln in lines if "= alloca " in ln]
    return out


@pytest.mark.parametrize("rel", dh.CORPUS_LL, ids=dh.CORPUS_LL)
def test_corpus_user_functions_keep_allocas_in_entry(runtime_names, rel):
    """The whole .ll corpus: no alloca outside an entry block. 123 sat in
    loop bodies before the hoist (100 sc_result, 22 iter_idx, 1 riter_idx)."""
    with open(os.path.join(REPO, rel)) as h:
        ll = _user_ll(h.read())
    assert not _non_entry_allocas(ll, runtime_names)


# every construct that owns a loop slot, nested inside another loop (where
# an inline alloca would execute once per outer iteration)
LOOP_SLOT_SHAPES = """\
def shapes(xs: list, d: dict, s: str, n: int, e: int) -> int:
    ti: list[int] = [1, 2, 3]
    ts: list[str] = ["a", "bb"]
    di: dict[int, int] = {1: 2, 3: 4}
    ds: dict[str, int] = {"k": 5, "j": 6}
    acc = 0
    for x in xs:
        for y in xs:
            acc = acc + int("42")
            acc = acc + int(float("1.5"))
            t = x and y
            u = x or y
            b = (n > 1) and (n < 5)
            if b:
                acc = acc + 1
            acc = acc + n ** e
            acc = acc + len([x] * n)
            acc = acc + len([q for q in xs])
            acc = acc + len(list(xs))
            tl: list[int] = [7] * n
            acc = acc + len(tl)
            for c in s:
                acc = acc + 1
            for k in d:
                acc = acc + 1
            for v in ti:
                acc = acc + v
            for w in ts:
                acc = acc + len(w)
            for k in di:
                acc = acc + k
            for k in ds:
                acc = acc + len(k)
            for i in range(n):
                acc = acc + i
            for i in range(n, 0, e):
                acc = acc + i
            for i, q in enumerate(xs):
                acc = acc + i
    return acc

print(shapes([1, 2, 3], {"a": 1, "b": 2}, "hi", 3, 1))
"""

# one name per hoisted site; the program above must still reach each of
# them, or the coverage check would pass without testing anything
LOOP_SLOT_NAMES = {
    "sc_result", "iter_idx", "riter_idx", "siter_off", "siter_seq",
    "range_counter", "range_step", "lc_i", "ival", "fval", "pow_base",
    "pow_exp", "pow_res", "ctor_i", "fill_list", "fill_i", "dict_iter_idx",
}


def test_every_loop_slot_shape_is_hoisted(runtime_names):
    ll = _user_ll(LOOP_SLOT_SHAPES)
    assert not _non_entry_allocas(ll, runtime_names)
    seen = set()
    for _fname, blocks in _parse_functions(ll):
        for ln in blocks[0][1]:
            if "= alloca " in ln:
                # sc_result.1 -> sc_result: a name scoped twice is numbered
                seen.add(re.sub(r"\.\d+$", "",
                                re.search(r'%"([^"]+)"', ln).group(1)))
    assert LOOP_SLOT_NAMES <= seen, f"shape program lost: {LOOP_SLOT_NAMES - seen}"


# `.alloca(` outside the runtime emitters (_emit* / _create*, held by the
# runtime gates above) is allowed only at these entry-block sites.
ENTRY_BLOCK_SITES = {
    "silu/typed_codegen.py": {
        "_entry_alloca": 1,
        "_declare_var": 1,  # positions at the start of entry first
        "_cursor_slot": 2,  # slot at the start of entry, seed at its end
        "_generate_dynamic_function_body": 2,  # parameter prologue
    },
    "silu/typed_expr.py": {},
    "silu/typed_call.py": {},
    "silu/typed_match.py": {},
}


def _alloca_owners(path):
    """{enclosing function: number of `.alloca(` calls in it}."""
    with open(path) as h:
        tree = ast.parse(h.read())
    parent = {child: node for node in ast.walk(tree)
              for child in ast.iter_child_nodes(node)}
    counts = {}
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "alloca"):
            scope = parent.get(node)
            while scope is not None and not isinstance(scope, ast.FunctionDef):
                scope = parent.get(scope)
            name = scope.name if scope is not None else "<module>"
            counts[name] = counts.get(name, 0) + 1
    return counts


@pytest.mark.parametrize("rel,allowed", sorted(ENTRY_BLOCK_SITES.items()))
def test_user_codegen_allocates_only_in_entry_block(rel, allowed):
    stray = {}
    for fn, n in _alloca_owners(os.path.join(REPO, rel)).items():
        if fn in allowed:
            assert n == allowed[fn], f"{fn}: {n} allocas, expected {allowed[fn]}"
        elif not fn.startswith(("_emit", "_create")):
            stray[fn] = n
    assert not stray, (
        f"{rel}: {stray} allocate mid-block; inside a loop that grows "
        "the stack per iteration - allocate through _entry_alloca")
