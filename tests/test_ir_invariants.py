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
  7. Writes into the shared single-code-point pool (`c = s[0]; c += "x"`
     rewrote the pool entry, so every later "x" printed as "cx"): the two
     runtime writers build a fresh block for an immortal target, the
     callers keep the pointer rawstr_append answers, and a reused str
     buffer drops its code-point-offset cache entry before it changes.
  8. An unguarded signed 64-bit divide / remainder (`INT64_MIN // -1`
     wrapped, answered a leftover register, or trapped; `INT64_MIN % -1`
     was poison for the bare srem): `//` keeps its overflow branch in
     front of the sdiv, `%` divides by 1 whenever the divisor is -1.
  9. None crossing into a str slot: the boundary unbox answered the empty
     string for a null box (and `x: str = None` stored a null pointer);
     it panics with the one message, compile time and run time.
  10. An attribute of None: the dynamic dispatch head loaded the tag
     through the null box (SIGSEGV on `x.foo`, `x.foo = v`, `x.m()`).
  11. A local read before any statement assigning it ran: the typed
      planes read the slot (an int: a stray number, `8661696536` for
      `x`; a str: a null dereference) where CPython raises
      UnboundLocalError. Every read the definite-assignment analysis
      (_bind_checks) finds maybe-unbound is preceded by the check of a
      flag that every binding of the name lowers; a function whose
      locals are definitely assigned has no flag at all.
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
        # an attribute read on a name of a known scalar / str kind is
        # CPython's own text (the reference interpreter's too): it used
        # to be "attribute '.nope' is not supported on i64" - which a
        # name whose stale class record had just been dropped answered
        # as well (wave 7: the elements of a list[Class])
        ("x: int = 5\nprint(x.nope)\n", "'int' object has no attribute 'nope'"),
        ("s: str = 'hi'\nprint(s.nope)\n",
         "'str' object has no attribute 'nope'"),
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


@pytest.fixture(scope="module")
def corpus_ll():
    """The whole .ll corpus through the Python converter, converted once
    for every structural gate below."""
    return {rel: _user_ll(open(os.path.join(REPO, rel)).read())
            for rel in dh.CORPUS_LL}


@pytest.mark.parametrize("rel", dh.CORPUS_LL, ids=dh.CORPUS_LL)
def test_corpus_user_functions_keep_allocas_in_entry(runtime_names, corpus_ll, rel):
    """The whole .ll corpus: no alloca outside an entry block. 123 sat in
    loop bodies before the hoist (100 sc_result, 22 iter_idx, 1 riter_idx)."""
    assert not _non_entry_allocas(corpus_ll[rel], runtime_names)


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
        "_declare_unbound_flag": 1,  # ditto: the flag and its init store
        "_cursor_slot": 2,  # slot at the start of entry, seed at its end
        "_generate_dynamic_function_body": 2,  # parameter prologue
    },
    "silu/silu_ir_to_llvm.py": {
        "_entry_alloca": 1,
        "_generate_function_body": 1,  # parameter prologue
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


# --- every list-index check tests BOTH bounds -----------------------------
# The same bounds check was hand-written eight times; three tested
# `0 <= adj < len`, five tested only `adj < len`. An index below -len adjusts
# to a negative effective index, passed the one-sided check, and read or
# wrote memory before the list's items (list[int] printed heap words; the
# write was silent). A ninth path, `l[i] += v`, had no check and no
# negative-index normalisation at all: `l[-1] += v` wrote in front of the
# array on valid code. One helper (_index_in_range) owns the rule and one
# (_inline_list_slot) every inline access. This gate reads the IR itself: a
# branch into a list IndexError panic block must test a lower AND an upper
# bound of the same register. The source-level gate below keeps the next
# inline access from bypassing the shared slot.

def _list_index_guards(ll_text):
    """[(fn::block, tests_both_bounds)] for every conditional branch
    whose true or false edge leads to a list IndexError panic block."""
    out = []
    for fname, blocks in _parse_functions(ll_text):
        defs, body = {}, {}
        for lbl, lines in blocks:
            body[lbl] = [ln.strip() for ln in lines if ln.strip()]
            for ln in body[lbl]:
                m = re.match(r'%"([^"]+)" = (.+)$', ln)
                if m:
                    defs[m.group(1)] = m.group(2)
        # the panic block, and pass-through blocks that only branch to it
        # (string globals are content-addressed: ":" is _3a_, " " is _20)
        panic = {lbl for lbl, lines in body.items()
                 if any(re.search(r'@"silu_panic"\(', ln) for ln in lines)
                 and any(re.search(r'@"str\.IndexError_3a_20list_(20assignment_)?'
                                   r'20index_20out_20of_20range"', ln)
                         for ln in lines)}
        grew = True
        while grew:
            grew = False
            for lbl, lines in body.items():
                m = (re.fullmatch(r'br label %"([^"]+)"', lines[-1])
                     if lbl not in panic and lines else None)
                if m and m.group(1) in panic:
                    panic.add(lbl)
                    grew = True
        for lbl, lines in body.items():
            m = (re.fullmatch(
                r'br i1 %"([^"]+)", label %"([^"]+)", label %"([^"]+)"',
                lines[-1]) if lines else None)
            if not m or not (m.group(2) in panic or m.group(3) in panic):
                continue
            parts = [defs.get(m.group(1), "")]
            both = re.fullmatch(r'and i1 %"([^"]+)", %"([^"]+)"', parts[0])
            if both:
                parts = [defs.get(both.group(1), ""), defs.get(both.group(2), "")]
            low = any(re.match(r'icmp (sge|uge) i64 %"[^"]+", 0$', p)
                      or re.match(r'icmp ult i64 %"[^"]+", ', p) for p in parts)
            high = any(re.match(r'icmp slt i64 %"[^"]+", ', p) for p in parts)
            out.append((f"{fname}::{lbl}", bool(low and high)))
    return out


# inline typed-list reads, writes and read-modify-writes (int, float and
# instance elements): the three user-codegen sites, distinct from the
# runtime helpers
LIST_INDEX_SHAPES = """\
class Tok:
    kind: int

def shapes(i: int) -> int:
    xs: list[int] = [1, 2, 3]
    lf: list[float] = [1.5, 2.5]
    ts: list[Tok] = [Tok(1), Tok(2)]
    xs[-3] = xs[i] + xs[-1]
    lf[i] = lf[-2] + lf[i]
    ts[-1].kind = ts[i].kind
    return xs[5] + ts[0].kind

print(shapes(1))
"""

# the same function plus two read-modify-writes: `xs[-1] += xs[i]` checks
# its right-hand side read and its own slot, `lf[-2] *= 2.0` one slot
LIST_INDEX_AUG_SHAPES = LIST_INDEX_SHAPES.replace(
    "    return xs[5]", "    xs[-1] += xs[i]\n    lf[-2] *= 2.0\n    return xs[5]")


def test_runtime_list_index_checks_test_both_bounds(runtime_ir):
    guards = _list_index_guards(runtime_ir)
    assert len(guards) >= 8, "runtime lost its list bounds checks?"
    assert not [g for g, ok in guards if not ok], [g for g, ok in guards if not ok]


@pytest.mark.parametrize("rel", dh.CORPUS_LL, ids=dh.CORPUS_LL)
def test_corpus_list_index_checks_test_both_bounds(corpus_ll, rel):
    assert not [g for g, ok in _list_index_guards(corpus_ll[rel]) if not ok]


def test_inline_list_index_checks_test_both_bounds():
    guards = _list_index_guards(_user_ll(LIST_INDEX_SHAPES))
    inline = [g for g, _ in guards if g.startswith("shapes::")]
    # xs[i], xs[-1], lf[-2], lf[i], ts[i] reads; xs[-3], lf[i], ts[-1]
    # writes
    assert len(inline) >= 8, f"shape program lost its inline checks: {inline}"
    assert not [g for g, ok in guards if not ok], [g for g, ok in guards if not ok]


def test_aug_assign_on_a_typed_list_is_checked_like_a_read_and_a_write():
    # `l[i] += v` used to gep the raw index: no check, and a negative index
    # wrote in front of the array. It must add exactly the checks of the
    # read it performs (right-hand side, then its own element) - no more
    # (a duplicated guard would mean the shared slot is bypassed in part)
    # and no fewer.
    base = _list_index_guards(_user_ll(LIST_INDEX_SHAPES))
    with_aug = _list_index_guards(_user_ll(LIST_INDEX_AUG_SHAPES))
    added = len(with_aug) - len(base)
    assert added == 3, f"l[i] += v added {added} checks, expected 3"
    assert not [g for g, ok in with_aug if not ok], [g for g, ok in with_aug if not ok]


# user code that addressing a typed list's items directly, without the
# checked slot: function -> why it is still safe
DIRECT_ITEM_ACCESS = {
    "_convert_rawlist_for_loop":
        "the index is the loop counter, bounded by the cond block "
        "(index < rawlist_len) on every iteration",
}


def _item_access_owners(path):
    """{method of TypedCodegen: (geps into the items array, uses
    _inline_list_slot)}"""
    with open(path) as h:
        tree = ast.parse(h.read())
    out = {}
    for cls in tree.body:
        if not (isinstance(cls, ast.ClassDef) and cls.name == "TypedCodegen"):
            continue
        for fn in cls.body:
            if not isinstance(fn, ast.FunctionDef):
                continue
            geps, via_slot = 0, False
            for node in ast.walk(fn):
                if not (isinstance(node, ast.Call)
                        and isinstance(node.func, ast.Attribute)):
                    continue
                first = node.args[0] if node.args else None
                if (node.func.attr == "gep" and isinstance(first, ast.Name)
                        and first.id.startswith("items")):
                    geps += 1
                via_slot = via_slot or node.func.attr == "_inline_list_slot"
            if geps:
                out[fn.name] = (geps, via_slot)
    return out


def test_user_codegen_touches_list_items_only_through_the_checked_slot():
    # the runtime emitters (_emit*/_create* and the join helper) build the
    # library functions that own their own loop bounds
    def runtime(fn):
        return fn.startswith(("_emit", "_create", "_join_item"))

    stray = {fn: n for fn, (n, via_slot) in
             _item_access_owners(os.path.join(REPO, "silu/typed_codegen.py")).items()
             if not via_slot and not runtime(fn) and fn not in DIRECT_ITEM_ACCESS}
    assert not stray, (
        f"{stray} address a typed list's items directly; an unchecked gep "
        "with the raw index is how `l[-1] += v` wrote in front of the array "
        "- go through _inline_list_slot")


# --- pooled single code points ------------------------------------------
# `c = s[0]` stores a block of the shared single-code-point pool in an
# owned str slot (cap < 0 marks it immortal). Two runtime writers used to
# write such a block in place: rawstr_append (`c += "x"` rewrote the pool
# entry, so every later "x" printed as "cx") and rawlist_str_copy_into
# (`c = words[i]` realloc'd a static buffer). Both build a fresh block
# now, which only holds if rawstr_append's callers keep the pointer it
# answers; and copy_into drops the destination's code-point-offset cache
# entry before overwriting it (a same-shaped replacement, "aé" -> "éa",
# validated the old entry and sliced at the old boundaries).

def _toks(line):
    return [t.rstrip(",") for t in line.split()]


def _runtime_block(runtime_ir, fname, label):
    for name, blocks in _parse_functions(runtime_ir):
        if name == fname:
            return dict(blocks)[label]
    raise AssertionError(f"{fname} lost its {label} block")


def _fresh_names(lines):
    """SSA names (without llvmlite's quotes) produced from this block's
    own struct allocation."""
    fresh, grew = set(), True
    while grew:
        grew = False
        for ln in lines:
            name, _, rhs = ln.strip().partition(" = ")
            if not rhs:
                continue
            used = {u[1:-1] for u in re.findall(r'%("[^"]+")', rhs)}
            if '= call i8* @"malloc"(i64 32)' in ln or fresh & used:
                grew = grew or name[2:-1] not in fresh
                fresh.add(name[2:-1])
    return fresh


def test_runtime_appends_copy_a_pooled_block_instead_of_writing_it(runtime_ir):
    entry = _runtime_block(runtime_ir, "rawstr_append", "entry")
    # the capacity test is the branch's own operand: no store stands
    # between the two on either side of the copy-on-write fork
    cap_test = [i for i, ln in enumerate(entry) if "icmp slt i64" in ln]
    assert len(cap_test) == 1, entry
    test, branch = _toks(entry[cap_test[0]]), _toks(entry[cap_test[0] + 1])
    assert test[-1] == "0", entry
    assert branch[:5] == ["br", "i1", test[0], "label", '%"copy_on_write"'], branch

    cow = _runtime_block(runtime_ir, "rawstr_append", "copy_on_write")
    assert not [ln for ln in cow if '"realloc"' in ln], cow
    fresh = _fresh_names(cow)
    # every store lands in the block's own allocation, never in the
    # receiver, and that fresh block is the answer
    stores = [_toks(ln) for ln in cow if ln.startswith("  store")]
    assert len(stores) == 4, cow
    assert all(ln[-1][2:-1] in fresh for ln in stores), (stores, fresh)
    ret = _toks(cow[-1])
    assert ret[:2] == ["ret", "i8*"] and ret[2][2:-1] in fresh, ret
    assert _runtime_block(runtime_ir, "rawstr_append", "append_done") == [
        '  ret i8* %".1"']


def test_runtime_copies_into_a_pooled_slot_build_a_fresh_block(runtime_ir):
    owned = _runtime_block(runtime_ir, "rawlist_str_copy_into", "owned")
    # a negative capacity (the pool) is the branch's own operand
    test, branch = (_toks(ln) for ln in owned[-2:])
    assert test[1:4] == ["=", "icmp", "slt"] and test[-1] == "0", owned
    assert branch[:5] == ["br", "i1", test[0], "label", '%"fresh"'], owned
    fit = _runtime_block(runtime_ir, "rawlist_str_copy_into", "fit")
    # the reused block's cache entry goes before its first byte changes
    assert fit[0].startswith('  call void @"cpoff_purge"(i8* '), fit


# `c = s[0]` then both narrow windows, on a function-local and a global
# str slot: the append may answer a block other than the slot's own
APPEND_SLOT_SHAPES = """\
def f(s: str) -> str:
    c: str = s[0]
    c += "x"
    c = c + "y"
    return c

g: str = "ab"
h: str = g[1]
h += "z"
h = h + "w"
print(f("abc"), h)
"""


def _appends_not_stored_back(ll_text, runtime_names):
    """(appends on a str slot, `fn::block: line -> next line` for each
    one whose answer is not stored into the slot it was loaded from)."""
    out, seen = [], 0
    load_re = re.compile(r'^\s*%"([^"]+)" = load i8\*, i8\*\* (.+)$')
    call_re = re.compile(
        r'^\s*%"([^"]+)" = call i8\* @"rawstr_append"\(i8\* %"([^"]+)", ')
    for fname, blocks in _parse_functions(ll_text):
        if fname in runtime_names:
            continue
        for lbl, lines in blocks:
            slot_of = {}
            for i, ln in enumerate(lines):
                m = load_re.match(ln)
                if m:
                    slot_of[m.group(1)] = m.group(2)
                    continue
                m = call_re.match(ln)
                if not m or m.group(2) not in slot_of:
                    continue
                seen += 1
                nxt = lines[i + 1].strip() if i + 1 < len(lines) else ""
                if nxt != f'store i8* %"{m.group(1)}", i8** {slot_of[m.group(2)]}':
                    out.append(f"{fname}::{lbl}: {ln.strip()} -> {nxt}")
    return seen, out


def test_an_append_on_a_str_slot_keeps_the_buffer_it_answers(runtime_names):
    seen, stray = _appends_not_stored_back(
        _user_ll(APPEND_SLOT_SHAPES), runtime_names - {"main"})
    assert seen == 4, f"shape program lost its slot appends: {seen}"
    assert not stray, (
        f"{stray}: rawstr_append answers the buffer that holds the result "
        "- the slot's own unless it held a pooled single character; a "
        "caller that keeps the loaded pointer loses the appended text")


# --- augmented assignment order -----------------------------------------
# `xs op= v` reads its target first - the object, the index, the current
# value (so an out-of-range index raises at once) - then evaluates the
# right-hand side, and stores last: CPython's order. The right-hand side
# used to be converted before the target, so in `xs[idx[0]] += f()` an f
# that reassigned idx wrote through the new index.

AUG_ORDER_SHAPES = """\
def key():
    print("k")
    return 0

def val():
    print("v")
    return 1

xs = [10, 20]
xs[key()] += val()
li: list[int] = [10, 20]
li[key()] *= val()
d = {"a": "x"}
d["a"] += "y"
"""


def _user_calls(ll_text, runtime_names, fname):
    """The user functions `fname` calls, in the order their calls appear
    (a call spans one line in the emitted IR)."""
    out = []
    for name, blocks in _parse_functions(ll_text):
        if name != fname:
            continue
        for _lbl, lines in blocks:
            for ln in lines:
                m = re.match(r'^\s+(?:%("[^"]+") = )?call [^ ]+ @"([^"(]+)"\(', ln)
                if m and m.group(2) not in runtime_names:
                    out.append(m.group(2))
    return out


def test_aug_assign_reads_the_target_before_the_right_hand_side(runtime_names):
    calls = _user_calls(_user_ll(AUG_ORDER_SHAPES), runtime_names - {"main"},
                        "main")
    assert calls == ["key", "val", "key", "val"], (
        f"{calls}: the right-hand side of an augmented assignment ran "
        "before its target was read")


# --- a function never stores into a module global -------------------------
# Silu has no `global` statement: any assignment inside a function makes
# the name local. So no function other than main (the module scope) ever
# stores into a module global. The Rust oracle used to store a
# function-local `xs = [2, 3]` straight into the module-level xs (len(xs)
# answered 2 2 for CPython's 2 1); the Python plane kept the store local
# but let the name keep the module global's KIND (`n = 1` above a
# function-local `n = "x"` answered len(n) == 0) - that side is pinned by
# value in tests/test_semantics_vs_cpython.py.

SHADOW_SLOT_SHAPES = """\
g_n = 5
g_xs = [1]
g_s = "a"
g_x = 1.5


def f(k: int) -> int:
    n = 7
    xs = [2, 3]
    s = "b"
    x = k
    n = n + k
    return n + len(xs) + len(s) + x


print(f(1), g_n, len(g_xs), g_s, g_x)
"""


def _module_global_stores(ll_text, runtime_names):
    """`fn: line` for every store whose pointer operand is a module
    global, inside a function the runtime prefix does not define (main
    is the module scope and stores into module globals by design)."""
    out = []
    for fname, blocks in _parse_functions(ll_text):
        if fname in runtime_names or fname == "main":
            continue
        for _lbl, lines in blocks:
            for ln in lines:
                s = ln.strip()
                if not s.startswith("store "):
                    continue
                m = re.search(r'(@(?:"[^"]+"|\S+))\s*$', s)
                if m and m.group(1) != '@"__silu_line"':
                    out.append(f"{fname}: {s}")
    return out


@pytest.mark.parametrize("rel", dh.CORPUS_LL, ids=dh.CORPUS_LL)
def test_corpus_functions_never_store_into_a_module_global(runtime_names, corpus_ll, rel):
    assert not _module_global_stores(corpus_ll[rel], runtime_names)


def test_a_rebound_name_is_stored_into_a_function_local_slot(runtime_names):
    ll = _user_ll(SHADOW_SLOT_SHAPES)
    assert not _module_global_stores(ll, runtime_names)
    for fname, blocks in _parse_functions(ll):
        if fname == "f":
            body = "\n".join(ln for _lbl, lines in blocks for ln in lines)
            break
    slots = set(re.findall(r'^\s*(%"[^"]+") = alloca ', body, re.M))
    assert {f'%"{n}"' for n in ("n", "xs", "s", "x")} <= slots, (
        f"{sorted(slots)}: a function-local binding has no slot of its own")


def test_the_global_store_detector_sees_a_module_slot_written_from_a_function(runtime_names):
    """The detector itself, on a function body bent back into the oracle's
    old shape: the rebound name's alloca replaced by the module slot."""
    ll = _user_ll(SHADOW_SLOT_SHAPES)
    assert 'store i64 7, i64* %"n"' in ll
    bent = ll.replace('store i64 7, i64* %"n"', 'store i64 7, i64* @"g_n"', 1)
    assert _module_global_stores(bent, runtime_names) == [
        'f: store i64 7, i64* @"g_n"'], (
        "a store into a module global inside a function went unnoticed")


# --- INT64_MIN // -1 and INT64_MIN % -1 -----------------------------------
# CPython answers OverflowError for the first and 0 for the second. For
# LLVM an EXECUTED `sdiv i64 INT64_MIN, -1` / `srem i64 INT64_MIN, -1` is
# undefined: the quotient wrapped, answered a leftover register, or
# trapped. A select AFTER the srem does not help - the srem still runs.
# So every signed 64-bit divide and remainder with a divisor that could
# be -1 has one of two guards in front of it: `//` branches to a panic
# when the divisor is -1 and the dividend INT64_MIN (its own srem sits
# behind that branch); `%` divides by 1 whenever the divisor is -1 - the
# remainder is 0 either way. The only other divides are the slice-length
# computations, whose dividend is the difference of two indices clamped
# to [0, len].

_MIN64 = "-9223372036854775808"
_REG = r'%"[^"]+"'
_SDIV_LINE = re.compile(
    rf"^\s*({_REG}) = (sdiv|srem) i64 ({_REG}|-?\d+), ({_REG}|-?\d+)$")
_SUBSTITUTED_DIVISOR = re.compile(
    rf"^select  i1 ({_REG}), i64 1, i64 ({_REG}|-?\d+)$")
_AND_LINE = re.compile(rf"^\s*({_REG}) = and i1 ({_REG}), ({_REG})$")
_BR_LINE = re.compile(rf"^\s*br i1 ({_REG}), label ({_REG}), label {_REG}")

SLICE_LENGTH_DIVISIONS = {"pyobj_str_slice", "pyobj_list_slice"}


def _defs(lines):
    """`register -> right-hand side` of a function's register defs
    (registers without llvmlite's quotes)."""
    return {
        m.group(1)[2:-1]: m.group(2)
        for ln in lines
        for m in [re.match(rf"^\s*({_REG}) = (.+)$", ln)]
        if m
    }


def _unguarded_divisions(ll_text, skip=frozenset()):
    """(sites, `fn::block: line`): the signed 64-bit divides and
    remainders whose divisor could be -1 (a register, or the constant),
    and those of them that neither divide by the substituted divisor nor
    sit behind INT64_MIN's branch."""
    out, seen = [], 0
    for fname, blocks in _parse_functions(ll_text):
        if fname in skip:
            continue
        lines = [(lbl, ln) for lbl, ls in blocks for ln in ls]
        defs = _defs([ln for _lbl, ln in lines])
        by_label = dict(blocks)
        for i, (lbl, ln) in enumerate(lines):
            m = _SDIV_LINE.match(ln)
            if not m:
                continue
            op, a, b = m.group(2), m.group(3), m.group(4)
            if not (b.startswith('%"') or b == "-1"):
                continue
            seen += 1
            # `%`: the divisor register is 1 whenever it is -1
            if op == "srem" and b.startswith('%"'):
                sub = _SUBSTITUTED_DIVISOR.fullmatch(defs.get(b[2:-1], ""))
                if sub and defs.get(sub.group(1)[2:-1]) == (
                        f"icmp eq i64 {sub.group(2)}, -1"):
                    continue
            # `//`: the `and` of the two tests, its branch to the panic
            for j in range(i - 2, 0, -1):
                g = _AND_LINE.match(lines[j][1])
                if not g or g.group(2) == g.group(3):
                    continue
                br = _BR_LINE.match(lines[j + 1][1])
                if not br or br.group(1) != g.group(1):
                    continue
                tests = {defs.get(t[2:-1]) for t in (g.group(2), g.group(3))}
                if tests != {f"icmp eq i64 {b}, -1", f"icmp eq i64 {a}, {_MIN64}"}:
                    continue
                panic = by_label.get(br.group(2)[2:-1]) or []
                if any('"silu_panic"' in t for t in panic) and any(
                        "OverflowError" in t for t in panic):
                    break
            else:
                out.append(f"{fname}::{lbl}: {ln.strip()}")
    return seen, out


def test_runtime_division_by_minus_one_never_reaches_sdiv_or_srem(runtime_ir):
    seen, stray = _unguarded_divisions(runtime_ir)
    assert seen == 7, "the runtime's divides changed: revisit the rule"
    assert {s.split("::")[0] for s in stray} == SLICE_LENGTH_DIVISIONS, (
        f"{stray}: INT64_MIN // -1 is undefined for a bare sdiv, "
        "INT64_MIN % -1 for a bare srem")


@pytest.mark.parametrize("rel", dh.CORPUS_LL, ids=dh.CORPUS_LL)
def test_corpus_int_division_sits_behind_the_overflow_guard(
        runtime_names, corpus_ll, rel):
    _seen, stray = _unguarded_divisions(corpus_ll[rel], runtime_names - {"main"})
    assert not stray, (
        f"{stray}: INT64_MIN // -1 is undefined for a bare sdiv, "
        "INT64_MIN % -1 for a bare srem")


# every emitter form: register and constant operands, the two operators,
# the augmented forms, a literal at module scope
DIVISION_SHAPES = """\
def d(x: int, y: int) -> int:
    return x // y

def m(x: int, y: int) -> int:
    return x % y

def dc(x: int) -> int:
    return x // -1

def mc(x: int) -> int:
    return x % -1

def dm(y: int) -> int:
    return -9223372036854775808 // y

def mm(y: int) -> int:
    return -9223372036854775808 % y

def a(x: int, y: int) -> int:
    x //= y
    x %= y
    return x

print(d(7, 2), m(7, 2), dc(7), mc(7), dm(3), mm(3), a(7, 2))
print(-9223372036854775808 // -1, -9223372036854775808 % -1)
"""


def test_user_int_division_sits_behind_the_overflow_guard(runtime_names):
    seen, stray = _unguarded_divisions(
        _user_ll(DIVISION_SHAPES), runtime_names - {"main"})
    assert seen == 15, f"shape program lost its divides: {seen}"
    assert not stray, stray


def test_the_division_guard_detector_sees_a_bare_divide(runtime_names):
    """The detector itself, on the IR the fixes replaced: `//` without
    its overflow branch (the bare sdiv), `%` dividing by its own -1."""
    ll = _user_ll(DIVISION_SHAPES)
    names = runtime_names - {"main"}
    # no `and` of the two tests: every `//` is unguarded - its sdiv and
    # the srem behind it - while every `%` keeps its substituted divisor
    seen, stray = _unguarded_divisions(
        re.sub(r'(?m)^\s+%"[^"]+" = and i1 .*\n', "", ll), names)
    assert seen == 15, seen
    assert sorted(x.split("::")[0] for x in stray) == [
        "a", "a", "d", "d", "dc", "dc", "dm", "dm", "main", "main"], stray
    # the substituted divisor is the -1 itself again: every `%` unguarded
    _seen, stray = _unguarded_divisions(
        ll.replace(", i64 1, i64 ", ", i64 -1, i64 "), names)
    assert sorted(x.split("::")[0] for x in stray) == [
        "a", "m", "main", "mc", "mm"], stray


# --- None crossing into a str slot ----------------------------------------
# A str slot is never None. `x: str = None` used to store the null
# pointer (print(x) died), and the paths that went through the boundary
# unbox answered the empty rawstr: `v = d.get("missing")` printed "" where
# Python has None, silently, on every plane. The literal shapes are
# refused at compile time now (the converters, the interpreter's preflight
# - pinned by value in test_dynamic_semantics); a None that only appears
# at run time is the boundary unbox's panic, with the same words.

NONE_STR_SLOT = "v = None\ns: str = v\nprint(s)\n"


def test_runtime_str_unbox_refuses_none_and_never_answers_an_empty_str(
        runtime_ir):
    # a None that reaches a str slot only at run time crosses the
    # boundary unbox - the one place that can refuse it
    ll = _user_ll(NONE_STR_SLOT)
    main = ll[ll.index('define i32 @"main"()'):]
    calls = [ln.strip() for ln in main.splitlines()
             if 'call i8* @"pystr_to_rawstr"(' in ln]
    assert calls == ['%".6" = call i8* @"pystr_to_rawstr"({i32, i8*}* %".5")'], (
        calls, "the store into the str slot must cross pystr_to_rawstr")
    entry = _runtime_block(runtime_ir, "pystr_to_rawstr", "entry")
    test, branch = (_toks(ln) for ln in entry)
    # the receiver is tested for null first: before any load through it
    assert test[2:4] == ["icmp", "eq"] and test[-2:] == ['%".1"', "null"], entry
    assert branch == ["br", "i1", test[0], "label", '%"none_error"',
                      "label", '%"ok"'], branch
    none = _runtime_block(runtime_ir, "pystr_to_rawstr", "none_error")
    assert "TypeError_3a_20None_20cannot_20be_20used_20as_20str" in none[0], none
    assert (none[1].startswith('  call void @"silu_panic"(')
            and none[2] == "  unreachable"), none
    # one way out of the function: the fresh block of a real str (it
    # used to return the interned "" for an empty str, and null for None)
    rets = [lbl for name, blocks in _parse_functions(runtime_ir)
            if name == "pystr_to_rawstr"
            for lbl, lines in blocks for ln in lines
            if ln.strip().startswith("ret ")]
    assert rets == ["str_ok"], rets
    ok = _runtime_block(runtime_ir, "pystr_to_rawstr", "str_ok")
    assert len([ln for ln in ok if ln.startswith("  store")]) == 4, ok


# --- an attribute of None -------------------------------------------------
# None is a null box. `x.foo`, `x.foo = v` and a user-class method call on
# a dynamic receiver loaded the tag through that null pointer: SIGSEGV /
# SIGTRAP on every compiled plane, where CPython raises AttributeError.
# The dynamic dispatch head tests its receiver for null first and panics
# (a test AFTER a load through the pointer is one LLVM may fold away).

NONE_ATTRIBUTE_SHAPES = """\
class P:
    n: int

    def bump(self) -> int:
        self.n += 1
        return self.n

def f(x):
    print(x.foo)

def g(x, v):
    x.foo = v

def h(x):
    return x.bump()

x = None
d = {"a": 1}
print(d.foo)
x.bar = 3
print(h(P(1)))
"""

_TAG_LOAD = re.compile(
    r'^\s*%"[^"]+" = getelementptr \{i32, i8\*\}, \{i32, i8\*\}\* (%"[^"]+"), i32 0, i32 0$')
_NONE_ATTRIBUTE = "AttributeError_3a_20_27NoneType_27_20object_20has_20no_20attribute_20"


def _tag_loads_without_a_null_test(ll_text, runtime_names):
    """(heads, `fn::block`): every `dyn_tag` block of user code - the tag
    load of a dynamic receiver - and those not entered through a null
    test on the very register they load from, with the panic of None's
    AttributeError on the other arm."""
    out, seen = [], 0
    for fname, blocks in _parse_functions(ll_text):
        if fname in runtime_names:
            continue
        lines = [ln for _lbl, ls in blocks for ln in ls]
        defs = _defs(lines)
        by_label = dict(blocks)
        for lbl, ls in blocks:
            if not lbl.startswith("dyn_tag"):
                continue
            seen += 1
            suffix = lbl[len("dyn_tag"):]
            load = _TAG_LOAD.match(ls[0]) if ls else None
            entered = [m for ln in lines for m in [re.match(
                rf'^\s*br i1 ({_REG}), label %"dyn_null{re.escape(suffix)}", '
                rf'label %"dyn_tag{re.escape(suffix)}"$', ln)] if m]
            panic = by_label.get("dyn_null" + suffix) or []
            if not (
                load is not None
                and len(entered) == 1
                and defs.get(entered[0].group(1)[2:-1])
                == f"icmp eq {{i32, i8*}}* {load.group(1)}, null"
                and len(panic) == 3
                and _NONE_ATTRIBUTE in panic[0]
                and panic[1].startswith('  call void @"silu_panic"(')
                and panic[2] == "  unreachable"
            ):
                out.append(f"{fname}::{lbl}")
    return seen, out


def test_an_attribute_access_tests_its_receiver_for_none_first(runtime_names):
    seen, stray = _tag_loads_without_a_null_test(
        _user_ll(NONE_ATTRIBUTE_SHAPES), runtime_names - {"main"})
    assert seen == 5, f"shape program lost its dynamic heads: {seen}"
    assert not stray, (
        f"{stray}: None is a null box - its tag must not be loaded")


def test_the_null_test_detector_sees_a_tag_load_on_a_null_box(runtime_names):
    """The detector itself, on the head the fix replaced: the branch into
    the tag load without its test."""
    ll = _user_ll(NONE_ATTRIBUTE_SHAPES)
    assert 'br i1 %".6", label %"dyn_null", label %"dyn_tag"' in ll
    bent = ll.replace(
        'br i1 %".6", label %"dyn_null", label %"dyn_tag"',
        'br label %"dyn_tag"', 1)
    assert _tag_loads_without_a_null_test(
        bent, runtime_names - {"main"}) == (5, ["f::dyn_tag"])


MAYBE_UNBOUND = (
    "def f(n: int) -> int:\n"
    "    if n:\n"
    "        x = 1\n"
    "    return x\n"
    "print(f(0))\n"
)


def _function_body(ll_text, name):
    a = ll_text.index(f'@"{name}"(')
    return ll_text[ll_text.rfind("\n", 0, a) + 1:ll_text.index("\n}\n", a) + 3]


def test_a_maybe_unbound_read_checks_a_flag_its_binding_lowers():
    body = _function_body(_user_ll(MAYBE_UNBOUND), "f")
    flag = '%"unbound x"'
    # the flag lives in the entry block and starts as "unbound"
    entry = body[:body.index("if_then:")]
    assert f"{flag} = alloca i1\n  store i1 1, i1* {flag}" in entry
    # the one statement that binds x lowers it
    assert body.count(f"store i1 0, i1* {flag}") == 1
    then_block = body[body.index("if_then:"):body.index("if_else:")]
    assert then_block.index("store i64 1, i64* %\"x\"") < \
        then_block.index(f"store i1 0, i1* {flag}")
    # the read is checked first, and the failure is CPython's
    merge = body[body.index("if_merge:"):]
    check = merge.index(f"load i1, i1* {flag}")
    assert check < merge.index("load i64, i64* %\"x\"")
    # (a string constant is named by its escaped content)
    assert '@"str.UnboundLocalError_3a_20cannot_20access_20local_20variable' \
        '_20_27x_27_20where_20it_20is_20not_20associated_20with_20a_20value"' in body
    bad = body[body.index("panic_bad:"):body.index("panic_ok:")]
    assert 'call void @"silu_panic"' in bad


@pytest.mark.parametrize("src", [
    # assigned on every path before it is read
    "def f(n: int) -> int:\n    if n:\n        x = 1\n    else:\n        x = 2\n"
    "    return x\nprint(f(0))\n",
    # a range of literal bounds runs; its target is bound after the loop
    "def f() -> int:\n    for i in range(3):\n        pass\n    return i\nprint(f())\n",
    # a loop over a name bound once to a non-empty literal runs too
    "def f() -> int:\n    xs = [1, 2]\n    for x in xs:\n        pass\n    return x\n"
    "print(f())\n",
])
def test_a_definitely_assigned_function_has_no_flag(src):
    assert "unbound " not in _user_ll(src)


# --- statement-walker and comprehension-tag coverage invariants -----------
# Definite-assignment analysis (_locals_of, _read_nodes, _flow_stmt) and
# scope/signature walks (_collect_rebound_names, rebound_names, find_returns)
# all walk the same IR statement/expression vocabulary. Omitting a tag in any
# one walker silently dropped shadowing, return types, or unbound checks
# (e.g. dict_comp/set_comp target shadowing in _read_nodes; tuple_assign /
# multi_assign / match in _collect_rebound_names and rebound_names; match in
# find_returns).

REQUIRED_BINDING_STMT_TAGS = {
    "assign",
    "ann_assign",
    "aug_assign",
    "tuple_assign",
    "multi_assign",
    "for",
    "match",
}
REQUIRED_COMP_TAGS = {"list_comp", "dict_comp", "set_comp"}
REQUIRED_RETURN_WALKER_TAGS = {"return", "if", "while", "for", "match"}


def _own_compared_str_literals(fn_node: ast.FunctionDef) -> set:
    """String literals appearing in `ast.Compare` nodes owned directly by
    `fn_node` (not descending into nested function definitions)."""
    out = set()

    def walk(node):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return
        if isinstance(node, ast.Compare):
            for part in [node.left] + list(node.comparators):
                if isinstance(part, ast.Constant) and isinstance(part.value, str):
                    out.add(part.value)
                elif isinstance(part, (ast.Tuple, ast.List, ast.Set)):
                    for elt in part.elts:
                        if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                            out.add(elt.value)
        for child in ast.iter_child_nodes(node):
            walk(child)

    for stmt in fn_node.body:
        walk(stmt)
    return out


def _typed_codegen_functions():
    """All FunctionDef nodes in silu/typed_codegen.py keyed by name
    (values are lists since nested helpers like `find_returns` can appear
    more than once)."""
    path = os.path.join(REPO, "silu", "typed_codegen.py")
    tree = ast.parse(open(path, encoding="utf-8").read())
    by_name = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            by_name.setdefault(node.name, []).append(node)
    return by_name


def test_read_nodes_covers_all_comprehension_tags():
    funcs = _typed_codegen_functions()
    assert "_read_nodes" in funcs and len(funcs["_read_nodes"]) == 1
    tags = _own_compared_str_literals(funcs["_read_nodes"][0])
    missing = REQUIRED_COMP_TAGS - tags
    assert not missing, f"_read_nodes missing comprehension tags: {sorted(missing)}"


@pytest.mark.parametrize(
    "fn_name",
    ["_locals_of", "_flow_stmt", "_collect_rebound_names", "rebound_names"],
)
def test_binding_statement_walkers_cover_all_binding_tags(fn_name):
    funcs = _typed_codegen_functions()
    assert fn_name in funcs and len(funcs[fn_name]) == 1, fn_name
    tags = _own_compared_str_literals(funcs[fn_name][0])
    missing = REQUIRED_BINDING_STMT_TAGS - tags
    assert not missing, f"{fn_name} missing statement tags: {sorted(missing)}"


def test_find_returns_walkers_cover_match():
    funcs = _typed_codegen_functions()
    assert "find_returns" in funcs and len(funcs["find_returns"]) >= 1
    for fn in funcs["find_returns"]:
        tags = _own_compared_str_literals(fn)
        missing = REQUIRED_RETURN_WALKER_TAGS - tags
        assert not missing, (
            f"find_returns (line {fn.lineno}) missing tags: {sorted(missing)}"
        )


def test_direct_load_var_callers_guard_reads_with_check_name_read():
    """Any method calling `self._load_var(...)` directly (bypassing
    `_convert_node`'s `name` arm) must also call `self._check_name_read`,
    so fast paths like `s = s + rhs` and `ch = s[i]` never skip
    UnboundLocalError / late-module checks."""
    exempt = {"_char_alias_kill_all"}  # disabled alias path
    funcs = _typed_codegen_functions()
    stray = []
    for name, nodes in funcs.items():
        if name in exempt:
            continue
        for fn in nodes:
            calls = {
                n.func.attr
                for n in ast.walk(fn)
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
            }
            if "_load_var" in calls and "_check_name_read" not in calls:
                stray.append(f"{name} (line {fn.lineno})")
    assert not stray, (
        f"{stray}: calls _load_var directly without _check_name_read"
    )


def test_pyobj_truthy_uses_unordered_float_ne_for_nan():
    """pyobj_truthy must use `fcmp une` (unordered != 0.0) so NaN is truthy."""
    body = _function_body(_runtime_ll_python(), "pyobj_truthy")
    assert body, "pyobj_truthy not found in runtime IR"
    assert not re.search(r"fcmp\s+one\s+double\s+[^,]+,\s*(?:0\.0|0x0)\b", body), (
        "pyobj_truthy uses fcmp one double ..., 0.0 (makes NaN falsy)"
    )
    assert re.search(r"fcmp\s+une\s+double\s+[^,]+,\s*(?:0\.0|0x0)\b", body), (
        "pyobj_truthy missing fcmp une double ..., 0.0"
    )


@pytest.mark.parametrize("fn_name", ["unbox_int", "unbox_float", "unbox_bool"])
def test_unbox_helpers_check_tag_before_loading_payload(fn_name):
    """unbox_int/float/bool must load and check PyObject tag (field 0)
    before dereferencing the payload pointer (field 1)."""
    body = _function_body(_runtime_ll_python(), fn_name)
    assert body, f"{fn_name} not found in runtime IR"
    m_tag_gep = re.search(r"getelementptr\s+.*,\s*i32\s+0,\s*i32\s+0\b", body)
    m_tag_load = re.search(r"load\s+i32,\s*i32\*", body)
    m_tag_cmp = re.search(r"icmp\s+eq\s+i32\b", body)
    m_data_gep = re.search(r"getelementptr\s+.*,\s*i32\s+0,\s*i32\s+1\b", body)
    assert m_tag_gep and m_tag_load and m_tag_cmp, (
        f"{fn_name} missing tag check (GEP field 0 + load i32 + icmp eq i32)"
    )
    assert m_data_gep, f"{fn_name} missing payload GEP (field 1)"
    assert m_tag_gep.start() < m_tag_load.start() < m_tag_cmp.start() < m_data_gep.start(), (
        f"{fn_name} must check tag before loading payload field 1"
    )


def test_pyobj_iter_keys_panics_on_non_iterable():
    """pyobj_iter_keys must panic with TypeError on non-iterable tags
    instead of silently returning an empty list - naming the box's
    type, CPython's own wording (wave 10)."""
    ll = _runtime_ll_python()
    body = _function_body(ll, "pyobj_iter_keys")
    assert body, "pyobj_iter_keys not found in runtime IR"
    assert "pyobj_panic_fmt" in body, (
        "pyobj_iter_keys must name the box's type on unknown tags")
    assert "TypeError: '%s' object is not iterable" in ll, (
        "runtime IR missing \"TypeError: '%s' object is not iterable\""
    )


FLOAT_TRUTHY_SHAPE = """\
def is_truthy(x: float) -> int:
    if x:
        return 1
    return 0

print(is_truthy(float("nan")))
"""


def test_typed_float_truthiness_uses_unordered_not_equal():
    """Typed F64 truthiness in _to_i1_cond must emit `fcmp une` (not
    `fcmp one`), so `float("nan")` is truthy like CPython."""
    body = _function_body(_user_ll(FLOAT_TRUTHY_SHAPE), "is_truthy")
    assert "fcmp une double" in body, body
    assert "fcmp one double" not in body, body
