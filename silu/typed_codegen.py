"""Statically-typed LLVM code generation for Silu (no PyObject boxing).

Static type annotations drive the representation:

    int   -> i64 on the stack
    float -> double on the stack
    bool  -> i1 on the stack
    str / list / dict / unannotated -> PyObject* (the dynamic runtime)

Unannotated names stay on PyObject storage unless a conservative
pre-pass proves that every assignment to the name in one scope yields
the same raw scalar kind (literals, annotated names, and outer kinds
only - no method calls, no cross-scope analysis); any conflict keeps
the dynamic slot so rebinding a name to another type still works.
Expression kinds propagate by Python's own numeric semantics
(int+float promotes to float, ``/`` always yields float, range
variables are always int) - that is semantic propagation, not
guesswork. Values cross between the static and dynamic worlds at
explicit boundaries (print, containers, dynamic variables and calls)
through box/unbox steps.

Arithmetic follows the project panic policy: i64 add/sub/mul use the
llvm.s*.with.overflow intrinsics and division/modulo check for zero
divisors; both abort with a message instead of failing silently.

Select this backend with SILU_CODEGEN=typed (the default); set
SILU_CODEGEN=dynamic to restore the fully-dynamic PyObject backend.
"""

import os
from typing import Any, Dict, List, Optional, Tuple

from silu.ir_iface import ir

from .silu_ir_to_llvm import SiluToLLVMConverter

from silu.typed_helpers import *


from silu.typed_expr import TypedExprMixin
from silu.typed_match import TypedMatchMixin
from silu.typed_call import TypedCallMixin


# ---------------------------------------------------------------- bounds
# Definite assignment of a function's locals, over its IR statement tree.
# A read of a local that no assignment is guaranteed to have reached is
# a read of an uninitialised slot: the typed planes printed whatever sat
# in it (an int slot: a stray number; a str slot: a null dereference)
# where CPython raises UnboundLocalError. Every such read gets a
# run-time check of a flag that the statements binding the name lower
# (_bind_checks marks the tree; _unbound_check emits the check). A loop
# may run zero times, so its target is not bound after it - unless the
# loop provably runs (a range of literal bounds, a non-empty literal).
# A program whose locals are definitely assigned keeps its bytes.

_UNBOUND_MARK = "may-be-unbound"


def _names_with(names: List[str], more: Any) -> List[str]:
    """names plus the ones in `more` that were not there (a new list)"""
    out = list(names)
    for name in more:
        if name not in out:
            out.append(name)
    return out


def _names_both(a: List[str], b: List[str]) -> List[str]:
    """the names in both lists (the order of the first). b is looked
    up through a dict: scanning a list of names per name makes every
    if-statement quadratic in the number of names"""
    seen: Dict[str, bool] = {}
    for name in b:
        seen[name] = True
    out = []
    for name in a:
        if name in seen:
            out.append(name)
    return out


def _bound_names(target: Any, out: List[str]) -> None:
    """The names a binding target makes: a name (a string, or a name
    node), or a tuple / list / tuple_unpack of them"""
    if isinstance(target, str):
        out.append(target)
        return
    if not isinstance(target, (list, tuple)) or not target:
        return
    tag = target[0]
    if tag == "name" and len(target) == 2:
        out.append(target[1])
    elif tag in ("tuple", "list"):
        for part in target[1]:
            _bound_names(part, out)
    elif tag in ("tuple_assign", "tuple_unpack"):
        for name in target[1]:
            if isinstance(name, str):
                out.append(name)


def _locals_of(node: Any, out: List[str]) -> None:
    """every name the function binds anywhere: its locals"""
    if not isinstance(node, (list, tuple)) or not node:
        return
    if isinstance(node[0], str):
        tag = node[0]
        if tag in ("func_def", "class_def", "enum_def"):
            return
        if tag in ("assign", "ann_assign") and len(node) >= 2:
            if isinstance(node[1], str):
                out.append(node[1])
        elif tag in ("tuple_assign", "tuple_unpack") and len(node) >= 2:
            _bound_names(node, out)
        elif tag == "multi_assign" and len(node) >= 2:
            for sub in node[1]:
                _locals_of(sub, out)
            return
        elif tag == "aug_assign" and len(node) >= 2:
            _bound_names(node[1], out)
        elif tag == "for" and len(node) >= 2:
            _bound_names(node[1], out)
        elif tag == "match" and len(node) >= 3:
            for case in node[2]:
                if (
                    isinstance(case, (list, tuple))
                    and len(case) >= 4
                    and case[0] == "match_case"
                ):
                    _pattern_captures(case[1], out)
                    _locals_of(case[3], out)
            return
        elif tag == "match_as" and len(node) >= 3 and isinstance(node[2], str):
            out.append(node[2])
    for child in node:
        _locals_of(child, out)


# The walk's context is a 4-tuple (watch, marking, unbound, literals):
# the names of interest (the locals, then the flagged ones); whether
# reads are being marked; the name nodes read while unbound; the names
# bound once to a non-empty literal (a loop over one of them runs)


def _read_nodes(node: Any, out: List[Any], shadow: List[str]) -> None:
    """the name nodes an expression reads, in order. A call reads its
    callee (a function name is filtered out by the caller), its
    arguments and its keyword values. A comprehension's target belongs
    to its own scope: inside it, a read of such a name is not a read
    of the enclosing local (the iterable of a clause sees the targets of
    the clauses before it)"""
    if not isinstance(node, (list, tuple)) or not node:
        return
    if not isinstance(node[0], str):
        # a list of nodes (arguments, items)
        for child in node:
            _read_nodes(child, out, shadow)
        return
    tag = node[0]
    if tag == "name":
        if node[1] not in shadow:
            out.append(node)
        return
    if tag in ("const", "funcref"):
        return
    if tag == "call":
        _read_nodes(node[1], out, shadow)
        _read_nodes(node[2], out, shadow)
        for pair in node[3]:
            _read_nodes(pair[1], out, shadow)
        return
    if tag in ("list_comp", "dict_comp", "set_comp"):
        inner: List[str] = list(shadow)
        for gen in node[2]:
            _read_nodes(gen[1], out, inner)
            targets: List[str] = []
            _bound_names(gen[0], targets)
            inner = _names_with(inner, targets)
            _read_nodes(gen[2], out, inner)
        _read_nodes(node[1], out, inner)
        return
    for child in node[1:]:
        _read_nodes(child, out, shadow)


def _note_reads(node: Any, assigned: List[str], ctx: Any) -> None:
    """note every name node an expression reads: one of the watched
    names that is not definitely assigned here is read unbound"""
    nodes: List[Any] = []
    _read_nodes(node, nodes, [])
    for read in nodes:
        name = read[1]
        if ctx[1] and name in ctx[0] and name not in assigned and len(read) == 2:
            ctx[2].append(read)


def _note_pattern_reads(pattern: Any, assigned: List[str], ctx: Any) -> None:
    """note expression reads inside a match pattern (e.g. `case c.v:`),
    never treating capture names (`match_as`) as reads"""
    if not isinstance(pattern, (list, tuple)) or not pattern:
        return
    tag = pattern[0]
    if not isinstance(tag, str):
        return
    if tag == "match_value" and len(pattern) > 1:
        _note_reads(pattern[1], assigned, ctx)
    elif tag == "match_as" and len(pattern) > 1 and pattern[1] is not None:
        _note_pattern_reads(pattern[1], assigned, ctx)
    elif tag in ("match_or", "match_sequence") and len(pattern) > 1:
        for sub in pattern[1]:
            _note_pattern_reads(sub, assigned, ctx)
    elif tag == "match_mapping" and len(pattern) > 2:
        for key in pattern[1]:
            _note_reads(key, assigned, ctx)
        for sub in pattern[2]:
            _note_pattern_reads(sub, assigned, ctx)
    elif tag == "match_class" and len(pattern) > 2:
        _note_reads(pattern[1], assigned, ctx)
        for sub in pattern[2]:
            _note_pattern_reads(sub, assigned, ctx)
        if len(pattern) > 4:
            for sub in pattern[4]:
                _note_pattern_reads(sub, assigned, ctx)


def _is_nonempty_literal(value: Any) -> bool:
    """a list / dict / tuple / str literal with at least one element"""
    if not isinstance(value, (list, tuple)) or len(value) < 2:
        return False
    tag = value[0]
    if tag in ("list", "tuple"):
        return len(value[1]) > 0
    if tag == "dict":
        return len(value[1]) > 0
    if tag == "const":
        return isinstance(value[1], str) and len(value[1]) > 0
    return False


def _is_mutable_literal(value: Any) -> bool:
    """a list or dict literal (can be emptied in place without rebinding)"""
    if not isinstance(value, (list, tuple)) or len(value) < 2:
        return False
    return value[0] in ("list", "dict")


def _note_escapes(node: Any, escaped: List[str]) -> None:
    """note names used in a way that could mutate or alias a mutable
    container (anything other than iterating it, checking len/in, or
    reading an element by subscript)"""
    if not isinstance(node, (list, tuple)) or not node:
        return
    if not isinstance(node[0], str):
        for child in node:
            _note_escapes(child, escaped)
        return
    tag = node[0]
    if tag == "name":
        if len(node) >= 2 and isinstance(node[1], str):
            escaped.append(node[1])
        return
    if tag in ("const", "funcref"):
        return
    if tag == "call":
        if (
            isinstance(node[1], (list, tuple))
            and len(node[1]) >= 2
            and node[1][0] == "name"
            and node[1][1] == "len"
            and len(node[2]) == 1
            and not node[3]
            and isinstance(node[2][0], (list, tuple))
            and len(node[2][0]) >= 2
            and node[2][0][0] == "name"
        ):
            return
        _note_escapes(node[1], escaped)
        _note_escapes(node[2], escaped)
        for pair in node[3]:
            if isinstance(pair, (list, tuple)) and len(pair) >= 2:
                _note_escapes(pair[1], escaped)
        return
    if tag == "subscript" and len(node) >= 3:
        if not (
            isinstance(node[1], (list, tuple))
            and len(node[1]) >= 2
            and node[1][0] == "name"
        ):
            _note_escapes(node[1], escaped)
        _note_escapes(node[2], escaped)
        return
    if tag in ("in", "not in") and len(node) >= 3:
        _note_escapes(node[1], escaped)
        if not (
            isinstance(node[2], (list, tuple))
            and len(node[2]) >= 2
            and node[2][0] == "name"
        ):
            _note_escapes(node[2], escaped)
        return
    if tag in ("list_comp", "dict_comp", "set_comp") and len(node) >= 3:
        for gen in node[2]:
            if not (
                isinstance(gen[1], (list, tuple))
                and len(gen[1]) >= 2
                and gen[1][0] == "name"
            ):
                _note_escapes(gen[1], escaped)
            _note_escapes(gen[2], escaped)
        _note_escapes(node[1], escaped)
        return
    for child in node[1:]:
        _note_escapes(child, escaped)


def _literal_bindings(
    node: Any,
    once: List[str],
    mutable: List[str],
    again: List[str],
    escaped: List[str],
) -> None:
    """note the bindings in a tree: `once` gets a name bound by an
    assignment of a non-empty literal, `mutable` those that are lists or
    dicts, `again` every other binding, and `escaped` any name used in a
    way that could mutate or alias a mutable container"""
    if not isinstance(node, (list, tuple)) or not node:
        return
    if isinstance(node[0], str):
        tag = node[0]
        if tag in ("func_def", "class_def", "enum_def"):
            if len(node) > 3:
                _note_escapes(node[3], escaped)
            return
        if tag in ("list_comp", "dict_comp", "set_comp"):
            _note_escapes(node, escaped)
            return
        if tag in ("assign", "ann_assign"):
            value = node[2] if len(node) > 2 else None
            if isinstance(node[1], str):
                name = node[1]
                if name in once:
                    again.append(name)
                elif _is_nonempty_literal(value):
                    once.append(name)
                    if _is_mutable_literal(value):
                        mutable.append(name)
                else:
                    again.append(name)
            else:
                _note_escapes(node[1], escaped)
            if value is not None:
                _note_escapes(value, escaped)
            return
        if tag in ("tuple_assign", "tuple_unpack"):
            _bound_names(node, again)
            if len(node) > 2:
                _note_escapes(node[2], escaped)
            return
        if tag == "multi_assign" and len(node) >= 2:
            for sub in node[1]:
                _locals_of(sub, again)
                if isinstance(sub, (list, tuple)) and len(sub) >= 2:
                    if isinstance(sub[1], str):
                        if len(sub) > 2 and sub[2] is not None:
                            _note_escapes(sub[2], escaped)
                    elif sub[0] == "tuple_assign":
                        if len(sub) > 2:
                            _note_escapes(sub[2], escaped)
                    else:
                        _note_escapes(sub, escaped)
            return
        if tag == "aug_assign" and len(node) >= 2:
            _bound_names(node[1], again)
            _note_escapes(node[1], escaped)
            if len(node) > 3:
                _note_escapes(node[3], escaped)
            return
        if tag == "for" and len(node) >= 4:
            _bound_names(node[1], again)
            if not (
                isinstance(node[2], (list, tuple))
                and len(node[2]) >= 2
                and node[2][0] == "name"
            ):
                _note_escapes(node[2], escaped)
            _literal_bindings(node[3], once, mutable, again, escaped)
            if len(node) > 4:
                _literal_bindings(node[4], once, mutable, again, escaped)
            return
        if tag == "if" and len(node) >= 3:
            _note_escapes(node[1], escaped)
            _literal_bindings(node[2], once, mutable, again, escaped)
            if len(node) > 3:
                _literal_bindings(node[3], once, mutable, again, escaped)
            return
        if tag == "while" and len(node) >= 3:
            _note_escapes(node[1], escaped)
            _literal_bindings(node[2], once, mutable, again, escaped)
            return
        if tag == "match" and len(node) >= 3:
            _note_escapes(node[1], escaped)
            for case in node[2]:
                if (
                    isinstance(case, (list, tuple))
                    and len(case) >= 4
                    and case[0] == "match_case"
                ):
                    _pattern_captures(case[1], again)
                    _note_escapes(case[1], escaped)
                    if case[2] is not None:
                        _note_escapes(case[2], escaped)
                    _literal_bindings(case[3], once, mutable, again, escaped)
            return
        if tag in ("line", "pass", "break", "continue", "mark_bound"):
            return
        _note_escapes(node, escaped)
        return
    for child in node:
        _literal_bindings(child, once, mutable, again, escaped)


def _literal_bound_names(body: Any, params: Any) -> List[str]:
    """The names of a body that exactly one statement binds - with a
    non-empty literal that is never mutated or aliased. A loop over one
    of them provably runs"""
    once: List[str] = []
    mutable: List[str] = []
    again: List[str] = _params_of(params)
    escaped: List[str] = []
    _literal_bindings(body, once, mutable, again, escaped)
    out: List[str] = []
    for name in once:
        if name not in again and not (name in mutable and name in escaped):
            out.append(name)
    return out


def _has_break(stmts: Any) -> bool:
    """True when `stmts` contains a `break` or `continue` at this loop's
    own level (inner loops and nested defs own theirs). A guaranteed-run
    `for` loop whose body can exit early before its assignments cannot
    guarantee those assignments ran."""
    if not isinstance(stmts, (list, tuple)):
        return False
    for st in stmts:
        if not isinstance(st, (list, tuple)) or not st or not isinstance(st[0], str):
            continue
        tag = st[0]
        if tag in ("break", "continue"):
            return True
        if tag in ("for", "while", "func_def", "class_def", "enum_def"):
            continue
        if tag == "if" and len(st) >= 3:
            if _has_break(st[2]):
                return True
            if len(st) > 3 and _has_break(st[3]):
                return True
        elif tag == "match" and len(st) >= 3:
            for case in st[2]:
                if (
                    isinstance(case, (list, tuple))
                    and len(case) > 3
                    and _has_break(case[3])
                ):
                    return True
    return False


def _pattern_captures(pattern: Any, out: List[str]) -> None:
    if not isinstance(pattern, (list, tuple)) or not pattern:
        return
    if isinstance(pattern[0], str):
        if (
            pattern[0] == "match_as"
            and len(pattern) >= 3
            and isinstance(pattern[2], str)
        ):
            out.append(pattern[2])
    for child in pattern:
        _pattern_captures(child, out)


def _loop_runs(iter_node: Any, literals: List[str]) -> bool:
    """does this loop provably run at least once?"""
    if not isinstance(iter_node, (list, tuple)) or len(iter_node) < 2:
        return False
    tag = iter_node[0]
    if tag == "name" and iter_node[1] in literals:
        return True
    if tag == "call" and iter_node[1] == ["name", "range"]:
        args = iter_node[2]
        vals = []
        for arg in args:
            if (
                isinstance(arg, (list, tuple))
                and arg[0] == "const"
                and isinstance(arg[1], int)
                and not isinstance(arg[1], bool)
            ):
                vals.append(arg[1])
            else:
                return False
        if len(vals) == 1:
            return vals[0] >= 1
        if len(vals) == 2:
            return vals[1] > vals[0]
        if len(vals) == 3:
            if vals[2] > 0:
                return vals[1] > vals[0]
            if vals[2] < 0:
                return vals[1] < vals[0]
        return False
    if tag in ("list", "tuple", "dict") and len(iter_node) > 1:
        return len(iter_node[1]) > 0
    if tag == "const" and isinstance(iter_node[1], str):
        return len(iter_node[1]) > 0
    return False


def _mark_bound_at_start(stmts: Any, names: List[str], ctx: Any) -> None:
    """In the second pass: a mark_bound statement at the top of a loop
    body (its target) or of a match case body (its captures) for the
    watched names among them - those are bound whenever the body runs"""
    if ctx[1] or not isinstance(stmts, list):
        return
    bound = []
    for name in names:
        if name in ctx[0]:
            bound.append(name)
    if bound:
        stmts.insert(0, ["mark_bound", bound])


def _flow_stmts(stmts: Any, assigned: List[str], ctx: Any) -> Tuple[bool, List[str]]:
    """(does control reach the end of the list, the names definitely
    assigned there). In the marking pass the unbound reads are noted; in
    the second one every statement that binds a watched name on the path
    being walked gets a mark_bound statement right after it"""
    if not isinstance(stmts, (list, tuple)):
        return True, assigned
    i = 0
    while i < len(stmts):
        st = stmts[i]
        before = assigned
        reaches, assigned = _flow_stmt(st, assigned, ctx)
        if reaches and not ctx[1] and len(assigned) != len(before):
            # the second pass only (the watched names are the flagged
            # few), and only where a binding happened: the scan below
            # is watched x bound names, per statement
            newly = []
            for name in ctx[0]:
                if name in assigned and name not in before:
                    newly.append(name)
            if newly:
                stmts.insert(i + 1, ["mark_bound", newly])
                i += 1
        if not reaches:
            return False, assigned
        i += 1
    return True, assigned


def _flow_stmt(st: Any, assigned: List[str], ctx: Any) -> Tuple[bool, List[str]]:
    if not isinstance(st, (list, tuple)) or not st or not isinstance(st[0], str):
        return True, assigned
    tag = st[0]
    if tag in ("line", "pass", "mark_bound"):
        return True, assigned
    if tag == "if":
        _note_reads(st[1], assigned, ctx)
        then_reaches, then_set = _flow_stmts(st[2], assigned, ctx)
        else_reaches, else_set = (
            _flow_stmts(st[3], assigned, ctx) if len(st) > 3
            else (True, assigned)
        )
        if then_reaches and else_reaches:
            return True, _names_both(then_set, else_set)
        if then_reaches:
            return True, then_set
        if else_reaches:
            return True, else_set
        return False, assigned
    if tag == "while":
        # the body may not run, and a later turn starts with whatever a
        # earlier one left: only what was bound before the loop is sure
        _note_reads(st[1], assigned, ctx)
        _flow_stmts(st[2], assigned, ctx)
        return True, assigned
    if tag == "for":
        _note_reads(st[2], assigned, ctx)
        targets: List[str] = []
        _bound_names(st[1], targets)
        body_set = _names_with(assigned, targets)
        _mark_bound_at_start(st[3], targets, ctx)
        body_reaches, body_out = _flow_stmts(st[3], body_set, ctx)
        if len(st) > 4:
            _flow_stmts(st[4], body_set, ctx)
        if _loop_runs(st[2], ctx[3]):
            # it runs: loop targets are bound, and body assignments too
            # only when no break/continue can exit before them
            if body_reaches and not _has_break(st[3]):
                return True, body_out
            return True, body_set
        return True, assigned
    if tag in ("assign", "ann_assign"):
        target = st[1]
        value = st[2] if len(st) > 2 else None
        if isinstance(target, str):
            if value is None:
                # `x: int` declares the local and binds nothing
                return True, assigned
            _note_reads(value, assigned, ctx)
            return True, _names_with(assigned, [target])
        # a subscript / attribute target reads its own operands
        _note_reads(target, assigned, ctx)
        if value is not None:
            _note_reads(value, assigned, ctx)
        return True, assigned
    if tag in ("tuple_assign", "tuple_unpack"):
        if len(st) > 2:
            _note_reads(st[2], assigned, ctx)
        names: List[str] = []
        _bound_names(st, names)
        return True, _names_with(assigned, names)
    if tag == "multi_assign":
        # e = f = expr: one assignment statement per target
        return _flow_stmts(st[1], assigned, ctx)
    if tag == "aug_assign":
        target = st[1]
        # the target (current value or container/index) and the RHS are
        # both read before the store binds the target
        _note_reads(target, assigned, ctx)
        if len(st) > 3:
            _note_reads(st[3], assigned, ctx)
        if (
            isinstance(target, (list, tuple))
            and target
            and target[0] == "name"
        ):
            return True, _names_with(assigned, [target[1]])
        return True, assigned
    if tag in ("return", "raise"):
        for value in st[1:]:
            _note_reads(value, assigned, ctx)
        return False, assigned
    if tag in ("break", "continue"):
        return False, assigned
    if tag == "match":
        _note_reads(st[1], assigned, ctx)
        # no case needs to match: what was bound before still is
        result = assigned
        cases = st[2] if len(st) > 2 else []
        for case in cases:
            if (
                not isinstance(case, (list, tuple))
                or not case
                or case[0] != "match_case"
            ):
                continue
            _note_pattern_reads(case[1], assigned, ctx)
            captures: List[str] = []
            _pattern_captures(case[1], captures)
            case_set = _names_with(assigned, captures)
            if len(case) > 2 and case[2] is not None:
                # the captures are bound before the guard runs
                _note_reads(case[2], case_set, ctx)
            if len(case) > 3:
                _mark_bound_at_start(case[3], captures, ctx)
                case_reaches, case_set = _flow_stmts(case[3], case_set, ctx)
                if case_reaches:
                    result = _names_both(result, case_set)
        return True, result
    if tag in ("func_def", "class_def", "enum_def"):
        return True, assigned
    _note_reads(st, assigned, ctx)
    return True, assigned


def _bind_checks(body: Any, params: Any, forced: Any) -> List[str]:
    """Mark a body for the unbound-read checks: every read of a local
    that no assignment is guaranteed to have reached gets the
    _UNBOUND_MARK (a third element on its name node), and every
    statement that binds such a local gets a mark_bound statement. The
    names in `forced` get the statements and the flag without a read
    here (the module's late names, which its functions read). Answers
    the names that need a flag, in order - none for a body whose locals
    are all definitely assigned, which leaves the body as it was"""
    if not isinstance(body, list):
        return []
    # the parameters are assigned when the function is entered
    assigned_at_entry = _params_of(params)
    locals_ = list(assigned_at_entry)
    _locals_of(body, locals_)
    forced_names: List[str] = list(forced) if forced is not None else []
    for name in forced_names:
        if name not in locals_:
            locals_.append(name)
    literals = _literal_bound_names(body, params)
    ctx: Any = (locals_, True, [], literals)
    _flow_stmts(body, assigned_at_entry, ctx)
    flagged: List[str] = []
    for node in ctx[2]:
        if node[1] not in flagged:
            flagged.append(node[1])
    for name in forced_names:
        if name not in flagged:
            flagged.append(name)
    if not flagged:
        return []
    _flow_stmts(body, assigned_at_entry, (flagged, False, [], literals))
    for node in ctx[2]:
        node.append(_UNBOUND_MARK)
    return flagged


def _params_of(params: Any) -> List[str]:
    out: List[str] = []
    for name in params:
        if isinstance(name, str):
            out.append(name)
    return out


def _reads_calling(node: Any, fns: Any) -> bool:
    """does this tree call one of the functions in `fns`, or a method?
    (a call to anything else - a builtin - reads no variable of the
    module unless its arguments call again, and those are met too)"""
    if not isinstance(node, (list, tuple)) or not node:
        return False
    if isinstance(node[0], str):
        if node[0] == "call":
            callee = node[1]
            if isinstance(callee, (list, tuple)) and callee[0] == "attribute":
                return True
            if isinstance(callee, (list, tuple)) and callee[0] == "name":
                if callee[1] in fns:
                    return True
        if node[0] in ("func_def", "class_def", "enum_def"):
            return False
    for child in node:
        if _reads_calling(child, fns):
            return True
    return False


def _names_functions_read(body: Any, out: List[str]) -> None:
    """the module-level names the module's functions read as free
    names (not a parameter, not a local of theirs)"""
    for st in body:
        if not isinstance(st, (list, tuple)) or not st:
            continue
        if st[0] == "class_def":
            _names_functions_read(st[3], out)
            continue
        if st[0] != "func_def":
            continue
        locals_: List[str] = _params_of(st[2])
        _locals_of(st[3], locals_)
        nodes: List[Any] = []
        _read_nodes(st[3], nodes, [])
        for read in nodes:
            if read[1] not in locals_ and read[1] not in out:
                out.append(read[1])


def _late_module_names(body: Any, fns: Any) -> List[str]:
    """The module's own variables that a function reads although no
    assignment is guaranteed to have reached them before the module's
    first statement that calls a function: called from there, the
    function reads them unbound (NameError). Functions and classes are
    bound when the module starts and are not among them"""
    bound: List[str] = []
    for st in body:
        if (
            not isinstance(st, (list, tuple))
            or not st
            or st[0] in ("func_def", "class_def", "enum_def")
        ):
            continue
        _locals_of(st, bound)
    read: List[str] = []
    _names_functions_read(body, read)
    late: List[str] = []
    for name in read:
        if name in bound and name not in late:
            late.append(name)
    if not late:
        return []
    assigned: List[str] = []
    none: Any = ([], False, [], _literal_bound_names(body, []))
    for st in body:
        if (
            not isinstance(st, (list, tuple))
            or not st
            or st[0] in ("func_def", "class_def", "enum_def")
        ):
            continue
        if _reads_calling(st, fns):
            still_unbound = []
            for name in late:
                if name not in assigned:
                    still_unbound.append(name)
            return still_unbound
        reaches, assigned = _flow_stmt(st, assigned, none)
        if not reaches:
            break
    return []


# ---------------------------------------------------------------- alias calls
# A typed container (list[int], dict[str, int], ...) and a dynamic one
# (a PyObject*) are two representations of one Python object. A call that
# hands one to a parameter of the other representation can only pass a
# COPY: boxing (rawlist_to_pylist...) copies out, unboxing
# (pylist_to_rawlist...) copies in. Python passes the object itself, so
# whatever the callee does to its parameter must reach the caller's
# object. After such a call the converter copies the callee's copy back
# INTO the caller's object (the same header, the same box: every alias
# sees it) - unless the callee only reads the parameter, in which case
# the emitted code is what it always was. Never compiled: a callee that
# lets the copy outlive the call, or that may reach the caller's object a
# second time - to change it again, or to read it once it has changed
# its copy - through another parameter, a module-level name, an instance
# field, an object this analysis cannot place: its two views of one
# object could not be merged, and one of them would answer stale values.
#
# The analysis is syntactic and conservative. Per function it records:
#   mut  - the parameters whose object the function changes in place
#   esc  - the parameters whose object may outlive the call (returned,
#          stored in a container or a field, handed to an unknown callee)
#   fg   - the other objects it changes in place: module-level names
#          ("g", name), instance fields of a typed container kind
#          ("k", kind)
#   fu   - it changes in place an object of unknown provenance
#   unk  - it has a construct this walk cannot read (a nested function,
#          a call through a function value): anything may happen in it
#   hz   - the ordered hazards: (parameter, tag) when the function
#          touches the object behind `tag` after it has (possibly)
#          changed the copy of that parameter - a loop body is walked
#          twice, so a touch before a change in the body is one after it
#          in the next round
# A name's provenance is followed statement by statement: ("p", j) the
# object of parameter j, ("g", name) a module-level name, ("k", kind) a
# typed field, ("u", None) unknown (a call result, an element of a
# dynamic container) - or none, which is a fresh literal or a scalar and
# can be nobody else's object.
# What a function does to a parameter through its own callees is closed
# over the call graph to a fixed point (_alias_close replays every
# function's events in order until nothing changes), so recursion and
# mutual recursion need no special case.
#
# The second-time rules are relaxed for an OWN argument - an object
# nobody else can reach: an expression that built it, or a name of the
# scope that is bound only to such expressions and never gave its object
# away (it is nobody's right-hand side, argument a callee may keep,
# element, stored value or result). Two own arguments are two objects,
# and no module-level name or instance field holds an own one. A
# parameter is never own, and a name that is itself the module-level
# container the function changes is refused whatever it owns.
#
# An element of a typed container is a scalar - nobody's object: reading
# one after the change is no second reach of the caller's list (a name
# or a field as the base says what it holds; a call's answer or an
# element of a dynamic container may hold anything). Of several
# applicable refusals the call site takes the first in a fixed order (a
# parameter by position, a module-level name by name, an instance-field
# kind by kind): the closure reaches the summaries in the order the
# functions are converted in, and the planes convert in different orders.

# builtins the call compiler knows whose arguments are only read (the
# dispatch of TypedCallMixin._convert_call; min, max and any read their
# argument too - the planes do not compile them yet and refuse them by
# name, which must not be masked by an alias refusal)
_ALIAS_READ_CALLEES = {
    "print": True, "len": True, "sum": True, "str": True, "repr": True,
    "fmt": True, "bool": True, "all": True, "sorted": True, "zip": True,
    "list": True, "tuple": True, "set": True, "dict": True,
    "isinstance": True, "require": True, "int": True, "float": True,
    "ord": True, "chr": True, "range": True, "input": True,
    "read_stdin": True, "file_exists": True, "read_file": True,
    "strbuf": True, "json_tag": True, "json_int": True, "json_float": True,
    "json_bool": True, "json_str": True, "json_list": True,
    "json_dict": True, "json_free": True, "enumerate": True,
    "min": True, "max": True, "any": True,
}
# builtins whose answer is a NEW container (a copy): nothing the callee
# does to a copy of it can be observed
_ALIAS_FRESH_CALLS = {
    "list": True, "tuple": True, "set": True, "dict": True,
    "sorted": True, "zip": True,
}
# builtin methods that only read their receiver (a method of any other
# name may change it; so may one of these when a class of the module
# defines a method of that name)
_ALIAS_READ_METHODS = {
    "index": True, "count": True, "get": True, "keys": True,
    "values": True, "items": True, "copy": True, "len": True,
    "find": True, "rfind": True, "startswith": True, "endswith": True,
    "split": True, "strip": True, "replace": True, "join": True,
    "upper": True, "lower": True, "isdigit": True, "isalpha": True,
    "isspace": True, "to_str": True, "__getitem__": True,
}
# methods that only read their ARGUMENTS (the receiver may change)
_ALIAS_READ_ARG_METHODS = {
    "index": True, "count": True, "join": True, "startswith": True,
    "endswith": True, "find": True, "rfind": True, "remove": True,
    "extend": True, "update": True, "get": True, "pop": True,
    "copy": True, "keys": True, "values": True, "items": True,
    "len": True, "split": True, "strip": True, "replace": True,
    "upper": True, "lower": True, "isdigit": True, "isalpha": True,
    "isspace": True, "to_str": True, "__getitem__": True,
    "__delitem__": True, "discard": True, "push": True,
}
# methods that store their ARGUMENT in the receiver
_ALIAS_STORE_ARG_METHODS = {
    "append": True, "insert": True, "add": True, "setdefault": True,
    "update": True, "extend": True, "push": True, "__setitem__": True,
}
# methods that answer an element of their receiver
_ALIAS_ELEM_METHODS = {
    "get": True, "pop": True, "setdefault": True, "__getitem__": True,
}
# methods that answer a new object (a copy of the receiver, or a view)
_ALIAS_FRESH_METHODS = {"copy": True, "keys": True, "values": True, "items": True}


class TypedCodegen(SiluToLLVMConverter, TypedExprMixin, TypedMatchMixin, TypedCallMixin):
    """LLVM backend with unboxed scalars driven by source annotations."""

    def _has_repr_value(self):
        return True

    def __init__(self):
        super().__init__()
        # OBJ kind's LLVM type is per-module (the PyObject struct
        # pointer); register it once the runtime layout exists
        LLVM_KIND_TYPES[OBJ] = ir.PointerType(self.pyobj.pyobj_type)
        # null constants for `x is None`: precomputed on self because
        # the is_null nested function in _convert_node_scoped must not
        # capture the ir module or LLVM_KIND_TYPES (Rust no-capture
        # semantics in the flattened .si)
        self._inst_null = ir.const_(LLVM_KIND_TYPES[INSTANCE], None)
        # None in a typed pointer slot (str, typed list or dict)
        self._raw_null = ir.const_(ir.PointerType(ir.IntType(8)), None)
        self._pyobj_null = ir.const_(
            ir.PointerType(self.pyobj.pyobj_type), None
        )
        self._class_ids = {}
        self._fn_dispatch_cache = {}
        # per function: the unbound-read flag of each local that has one
        # (_bind_checks, _declare_unbound_flag); per module: the flags of
        # the variables its functions read before the module binds them
        # (_declare_module_flags)
        self._unbound_flags: Dict[str, Any] = {}
        self._module_unbound_flags: Dict[str, Any] = {}
        self._fn_table: list = []
        self._fn_table_used = False
        # static functions referenced as values: name -> PObj-ABI thunk
        self._static_thunks: Dict[str, Any] = {}
        self._unbox_inst_cache = None
        self._unbox_inst_cls_cache = None
        self._char_idxerr = None
        # memoized _param_shared_names (None = not built yet; the .si
        # twin declares fields through these init assignments)
        self._shared_names_cache = None
        # memoized sorted class list for _dyn_member_classes (keyed on
        # len(_class_layouts): additions change the length)
        self._sorted_cls_cache = None
        self._sorted_cls_len = -1
        # the 28-entry method dispatch map in _call_method, built once
        # on first use (its values need the runtime emitters finished)
        self._method_map_cache = None
        self._module_vars: set = set()
        # names this function scope declared itself: a slot we created
        # is always safe to reuse for the same kind, even when a module
        # global shares the name (the module binding came from a match
        # capture; without this the second declare opened a SECOND slot
        # and the initializer's store vanished into the first)
        self._scope_local_vars: set = set()
        # names the function scope being converted rebinds: they are
        # local throughout it, so a read before the first assignment
        # has no storage to read (Python's UnboundLocalError)
        self._scope_rebound: set = set()
        # comprehension targets that had no slot before their
        # comprehension (_push_comprehension_scope / _pop_comprehension_scope):
        # name -> the slot the comprehension created. Python scopes a
        # comprehension's targets to the comprehension, so while a name
        # is in here it has a kind but no storage - a read of it is the
        # compile-time NameError of any never-defined name, and a later
        # real binding of the same name declares it again and takes the
        # slot back (no second @"q"). Function bodies work on their own
        # copy, like variables / var_kinds
        self._comp_retired: Dict[str, Any] = {}
        # the names retired at module level, as the functions converted
        # afterwards see them (they inherit the kind, not the slot)
        self._module_comp_retired: Dict[str, Any] = {}
        # str names whose slot holds a BORROWED buffer (function
        # parameters): reads are free, but in-place append is
        # forbidden - `s += x` rebinds via concat instead, exactly the
        # Python aliasing semantics the interpreter planes implement.
        # Plain assignment replaces the slot with an owned copy.
        self._borrowed_strs: set = set()
        self._owned_strs: set = set()
        # @export functions: external linkage, C-ABI callable
        self._exported_funcs: set = set()
        # from c import sqrt [as f]: alias -> C name
        self._c_externs: dict = {}
        # (cname, internal_decl_name, type_text) - materialized as
        # LLVM declares with the C symbol name before emission
        self._c_declares: list = []
        self._scope_depth = 0
        self.rawdict_to_pydict: Dict[str, Any] = {}
        # Overflow/precision panics and rawlist bounds branches follow
        # Rust's release profile: set SILU_CHECKS=0 to disable them
        # (values wrap, out-of-range access is UB). Zero-division
        # checks always stay on - Rust also always checks those.
        self.checks = os.environ.get("SILU_CHECKS", "1") != "0"
        # scalar cursor promotion (SILU_SCALARS=0 disables): a
        # list[int] used only as x[0] in a scope becomes a local i64
        self.scalar_cursors = os.environ.get("SILU_SCALARS", "1") != "0"
        # kind of every named variable in the current scope
        self.var_kinds: Dict[str, str] = {}
        # unannotated names promoted to raw storage by the assignment
        # pre-pass (only when every assignment provably yields the same
        # raw scalar kind); empty while converting dynamic code
        self._inferred_kinds: Dict[str, str] = {}
        # name -> (param_kinds, return_kind, llvm.Function) for
        # fully-annotated numeric functions (raw machine ABI)
        self.static_funcs: Dict[str, Tuple[List[str], Optional[str], ir.Function]] = {}
        self.current_ret_kind: Optional[str] = None
        # the element class of the list a `-> list[Class]` function
        # returns (None for every other function)
        self.current_ret_elem_class: Optional[str] = None
        # the class the current function's return annotation names
        self.current_ret_class_ann: Optional[str] = None
        # module statements and per-function signatures from the
        # cross-function inference pre-pass (run at declaration time)
        self._module_stmt_list: list = []
        self._inferred_sigs: Dict[str, Tuple[List[str], Optional[str]]] = {}
        # dynamic-ABI functions with raw-typed proven parameters
        self._dyn_func_kinds: Dict[str, List[str]] = {}
        # scope-local scalar cursor promotions: name -> element kind
        # (empty when SILU_SCALARS=0; per-scope, see the inference walk)
        self.cursor_kinds: Dict[str, str] = {}
        self._cursor_slots: Dict[Any, Any] = {}
        # char-view aliases (scope-local, see _char_alias_* methods):
        # alias name -> (parent str name, str TypedValue, index node).
        # Reads of an aliased name replay the view; any invalidating
        # statement materializes the copy first. Failure mode is the
        # plain boxed path.
        self._char_aliases: Dict[str, Any] = {}
        # str temp lifetime (owned-parent tracking), keyed by the SSA
        # value's NAME string: the Silu twin's dynamic dict cannot key
        # by object identity, while name strings are per-function unique
        # (llvmlite NameScope dedup) and work on both planes
        self._owned_str_fresh: Dict[str, bool] = {}
        self._owned_view_parent: Dict[str, Any] = {}
        # instance WORDS by SSA name (the same keying as the str temps:
        # per-function-unique name strings on both planes): an i64 value
        # that is the pointer of an instance of the class on record - an
        # element of a list[Class], `xs.pop()`, a name bound from either.
        # The representation stays the i64 word the list stores (the
        # bytes every corpus program was emitted with); the class rides
        # beside it, and the consumers of a bare value (the box, the
        # coercions) read it here. Cleared at every function boundary.
        self._word_class: Dict[str, str] = {}
        # the same for a list[Class] VALUE: SSA name -> element class,
        # noted where the list is read (a name, a holder's field, a call
        # result). The box turns every element word into the instance
        # it is (see _box_instance_list)
        self._list_class: Dict[str, str] = {}
        # P9 phase flag: 1 = the user conversion phase (registration/
        # free active); 0 = the runtime-prefix emission phase (the
        # conv's own runtime bodies are built in __init__ - their
        # concat arms must not register/free user-tracking names).
        # Plain int attribute: the .si twin's scope rules eat
        # annotated bool attrs and attribute-subscript assignment
        self._owned_user_phase = 0

        # class layouts (dataclass semantics): class name ->
        # {"fields": [(fname, kind, default_node, field_class)], "methods": ...};
        # _var_class is the scope-local variable -> class name side table
        # (INSTANCE kind says "some class", this says which one)
        self._class_layouts: Dict[str, Dict[str, Any]] = {}
        self._var_class: Dict[str, str] = {}
        # instance-element lists: variable -> element class
        # (toks: list[Token]); lets `for t in toks` bind t as INSTANCE
        self._list_elem_class: Dict[str, str] = {}
        # container FIELDS' element classes: (class, field) -> elem class
        # (class Node: children: list[Node])
        self._field_elem_class: Dict[Tuple[str, str], str] = {}
        # instance FIELDS' classes: (class, field) -> the class the field
        # is declared with (class H: inner: C) - the class a dynamic
        # value must be an instance of to go into it
        self._field_class: Dict[Tuple[str, str], str] = {}
        # function name -> class when every return expression is a
        # constructor of that one class (lets elem(node, i).s resolve)
        self._call_ret_class: Dict[str, str] = {}
        # function name -> element class of a `-> list[Class]` result
        # (every return in the function is checked against it)
        self._call_ret_elem_class: Dict[str, str] = {}
        # function name -> the class its WRITTEN return annotation names
        # (def f() -> C): a dynamic value returned must be an instance
        # of that class
        self._call_ret_class_ann: Dict[str, str] = {}
        # name of the list a for-loop is currently iterating (see
        # _convert_list_for_loop)
        self._current_for_iter_name: Optional[str] = None
        # mangled method name -> owning class (self param binding)
        self._method_class: Dict[str, str] = {}
        # function-reference locals: var name -> mangled function name
        self._funcref_var: Dict[str, str] = {}
        # alias calls (see the comment above the class): the effect
        # summaries of the functions walked so far, whether a new one
        # was walked since the last closure, and the kinds of the
        # module-level names once the module body is converted (a
        # function's own scope shadows them for the names it rebinds)
        self._alias_recs: Dict[str, Dict[str, Any]] = {}
        self._alias_dirty: bool = False
        self._module_kinds: Any = None
        # own names (see the comment above the class): per scope, the
        # names bound only to objects the scope built and never gave
        # away; the module's statements, that its table is computed from
        self._alias_own: Dict[str, Dict[str, bool]] = {}
        self._alias_module_body: Any = None
        self._enum_ctr_seq = 0
        self._multi_rhs_seq = 0
        # enums (class Color(Enum): RED = 1): name -> {member: int}
        # members fold to i64 constants at compile time
        self._enums: Dict[str, Dict[str, int]] = {}

        # math intrinsics / libc used by ** (sqrt fast path, general pow)
        sqrt_ty = ir.FunctionType(ir.DoubleType(), [ir.DoubleType()], False)
        self.sqrt_f64 = ir.func_(self.module, sqrt_ty, 'llvm.sqrt.f64')
        pow_ty = ir.FunctionType(
            ir.DoubleType(), [ir.DoubleType(), ir.DoubleType()], False
        )
        self.pow_f64 = ir.func_(self.module, pow_ty, 'pow')
        self._create_float_pow_checked_runtime()
        # the int twin of float_pow_checked, for the boxed `**`. Created
        # here, before pyobj_pow: a string global is printed right after
        # the function that creates it, pyobj_pow is the LAST function
        # of the Rust oracle's const prefix, and int_pow_checked carries
        # its own overflow message
        self._create_int_pow_checked_runtime()

        self._create_unbox_runtime()
        self._create_identity_eq_runtime()
        self._create_pop_dispatch_runtime()
        self._create_pop_def_dispatch_runtime()
        self._create_delete_dispatch_runtime()
        self._create_copy_dispatch_runtime()
        self._create_raw_list_runtime()
        # the alias-call copy-backs: after the raw-list runtime they
        # build on, before pyobj_pow (the end of the Rust const prefix)
        self._create_alias_sync_runtime()

        # void pyobj_pow_check(PyObject* base, PyObject* exp) - the first
        # instruction of pyobj_pow: both operands of ** must be int,
        # float or bool boxes. A null box (None) or any other tag takes
        # the error block - CPython's TypeError with the two type names
        # (NoneType for a null box) - BEFORE any payload is loaded, in
        # the shape of _emit_unbox_int / _emit_unbox_float. pyobj_pow
        # used to read the tags and then ignore them while it loaded the
        # payload of ANY box as doubles: `[1, 2] ** [1, 2]` printed 4.0
        # and a None operand died reading the tag word of a null box.
        # The check is its own function, emitted BEFORE pyobj_pow: a
        # string global is printed right after the function that creates
        # it, and pyobj_pow is the last function of the Rust oracle's
        # const prefix - a global created inside it would fall outside
        # the snapshot.
        i32t = ir.IntType(32)
        i64t = ir.IntType(64)
        pyobj_ptr = ir.PointerType(self.pyobj.pyobj_type)
        zero32 = ir.const_(i32t, 0)
        one32 = ir.const_(i32t, 1)
        three32 = ir.const_(i32t, 3)
        null_obj = ir.const_(pyobj_ptr, None)
        self.pyobj_pow_check = ir.func_(
            self.module,
            ir.FunctionType(ir.VoidType(), [pyobj_ptr, pyobj_ptr], False),
            'pyobj_pow_check',
        )
        entry = self.pyobj_pow_check.append_basic_block("entry")
        base_blk = self.pyobj_pow_check.append_basic_block("pow_base_tag")
        exp_blk = self.pyobj_pow_check.append_basic_block("pow_exp_null")
        exp_tag_blk = self.pyobj_pow_check.append_basic_block("pow_exp_tag")
        ok_block = self.pyobj_pow_check.append_basic_block("pow_ok")
        bad_block = self.pyobj_pow_check.append_basic_block("pow_bad")
        builder = ir.builder_(entry)
        base_arg, exp_arg = self.pyobj_pow_check.args
        builder.cbranch(
            builder.icmp_signed("!=", base_arg, null_obj), base_blk, bad_block
        )
        builder.position_at_end(base_blk)
        base_tag = builder.load(builder.gep(base_arg, [zero32, zero32]))
        base_num = builder.or_(
            builder.icmp_signed("==", base_tag, zero32),
            builder.or_(
                builder.icmp_signed("==", base_tag, one32),
                builder.icmp_signed("==", base_tag, three32),
            ),
        )
        builder.cbranch(base_num, exp_blk, bad_block)
        builder.position_at_end(exp_blk)
        builder.cbranch(
            builder.icmp_signed("!=", exp_arg, null_obj), exp_tag_blk, bad_block
        )
        builder.position_at_end(exp_tag_blk)
        exp_tag = builder.load(builder.gep(exp_arg, [zero32, zero32]))
        exp_num = builder.or_(
            builder.icmp_signed("==", exp_tag, zero32),
            builder.or_(
                builder.icmp_signed("==", exp_tag, one32),
                builder.icmp_signed("==", exp_tag, three32),
            ),
        )
        builder.cbranch(exp_num, ok_block, bad_block)
        builder.position_at_end(ok_block)
        builder.ret_void()

        # the first %s is the base's type name (pyobj_panic_fmt's own),
        # the second the exponent's
        builder.position_at_end(bad_block)
        exp_name = builder.call(self.pyobj_type_name, [exp_arg])
        builder.call(self.pyobj_panic_fmt, [
            base_arg,
            self._create_global_string_with_builder(
                "TypeError: unsupported operand type(s) for ** or pow(): "
                "'%s' and '%s'",
                builder,
            ),
            exp_name,
        ])
        builder.unreachable()

        # PyObject* pyobj_pow(PyObject* base, PyObject* exp), its
        # operands validated by pyobj_pow_check first. Both boxes int or
        # bool and the exponent not negative: the exact integer pow
        # (int_pow_checked, the typed path's loop) in an int box.
        # Everything else is the checked float pow in a float box: a
        # float box on either side, or a negative exponent - int **
        # negative int is a float in CPython (2 ** -1 is 0.5, and
        # 1 ** -1 is 1.0). Every pair used to go through the double and
        # the int box was kept whenever that looked integral: 3 ** 37
        # printed 450283905890997376 for ...363, 2 ** 63 saturated to
        # INT64_MAX, 2 ** 64 printed 1.8446744073709552e+19, and
        # 1 ** -1 printed 1.
        self.pyobj_pow = ir.func_(
            self.module,
            ir.FunctionType(pyobj_ptr, [pyobj_ptr, pyobj_ptr], False), 'pyobj_pow',

        )
        entry = self.pyobj_pow.append_basic_block("entry")
        exp_int_blk = self.pyobj_pow.append_basic_block("pow_exp_int")
        float_blk = self.pyobj_pow.append_basic_block("pow_float")
        int_blk = self.pyobj_pow.append_basic_block("pow_int")
        builder = ir.builder_(entry)
        base_arg, exp_arg = self.pyobj_pow.args
        builder.call(self.pyobj_pow_check, [base_arg, exp_arg])
        base_tag = builder.load(builder.gep(base_arg, [zero32, zero32]))
        exp_tag = builder.load(builder.gep(exp_arg, [zero32, zero32]))
        exp_is_float = builder.icmp_signed("==", exp_tag, one32)
        builder.cbranch(exp_is_float, float_blk, exp_int_blk)

        # an int/bool exponent: with a float base, or a negative one,
        # the result is a float
        builder.position_at_end(exp_int_blk)
        exp_i64 = self._load_number_as_i64(builder, exp_arg)
        base_is_float = builder.icmp_signed("==", base_tag, one32)
        exp_negative = builder.icmp_signed("<", exp_i64, ir.const_(i64t, 0))
        builder.cbranch(
            builder.or_(base_is_float, exp_negative), float_blk, int_blk
        )

        builder.position_at_end(float_blk)
        base_f64 = self._load_number_as_f64(builder, base_arg)
        exp_f64 = self._load_number_as_f64(builder, exp_arg)
        builder.ret(builder.call(self.create_float, [
            builder.call(self.float_pow_checked, [base_f64, exp_f64])
        ]))

        builder.position_at_end(int_blk)
        base_i64 = self._load_number_as_i64(builder, base_arg)
        builder.ret(builder.call(self.create_int, [
            builder.call(self.int_pow_checked, [base_i64, exp_i64])
        ]))

    # ================== runtime additions ==================

    def _create_float_pow_checked_runtime(self):
        """double float_pow_checked(double base, double exp): Python float**float.

        Panics loudly on 0.0 ** (negative), finite ** finite overflowing to inf,
        or negative finite ** fractional finite (complex in Python -> NaN in C).
        Infinite/NaN operands follow IEEE-754 / CPython rules.
        """
        f64 = ir.DoubleType()
        i64 = ir.IntType(64)
        fn = ir.func_(
            self.module,
            ir.FunctionType(f64, [f64, f64], False),
            'float_pow_checked',
        )
        entry = fn.append_basic_block("entry")
        zdiv_blk = fn.append_basic_block("zdiv")
        do_pow = fn.append_basic_block("do_pow")
        chk_res = fn.append_basic_block("chk_res")
        ovf_blk = fn.append_basic_block("ovf")
        chk_nan = fn.append_basic_block("chk_nan")
        cplx_blk = fn.append_basic_block("cplx")
        done = fn.append_basic_block("done")

        b = ir.builder_(entry)
        base, exp = fn.args
        mask = ir.const_(i64, 0x7fffffffffffffff)
        inf_bits = ir.const_(i64, 0x7ff0000000000000)
        z0 = ir.const_(f64, 0.0)
        is_zneg = b.and_(
            b.fcmp_ordered("==", base, z0),
            b.fcmp_ordered("<", exp, z0),
        )
        b.cbranch(is_zneg, zdiv_blk, do_pow)

        b.position_at_end(zdiv_blk)
        zmsg = self._create_global_string_with_builder(
            "ZeroDivisionError: 0.0 cannot be raised to a negative power", b
        )
        self._emit_panic(b, zmsg)

        b.position_at_end(do_pow)
        res = b.call(self.pow_f64, [base, exp])
        ab_b = b.and_(b.bitcast(base, i64), mask)
        ab_e = b.and_(b.bitcast(exp, i64), mask)
        both_fin = b.and_(
            b.icmp_unsigned("<", ab_b, inf_bits),
            b.icmp_unsigned("<", ab_e, inf_bits),
        )
        b.cbranch(both_fin, chk_res, done)

        b.position_at_end(chk_res)
        ab_r = b.and_(b.bitcast(res, i64), mask)
        is_inf = b.icmp_signed("==", ab_r, inf_bits)
        b.cbranch(is_inf, ovf_blk, chk_nan)

        b.position_at_end(ovf_blk)
        # CPython's message is `(errno, strerror(errno))` in the words of
        # the HOST's C library: 'Result too large' on macOS, 'Numerical
        # result out of range' on glibc. The text used to be spelled
        # here, so on a Linux host the planes said something else than
        # the CPython next to them.
        strerror = ir.func_(
            self.module,
            ir.FunctionType(ir.PointerType(ir.IntType(8)), [ir.IntType(32)], False),
            'strerror',
        )
        err_text = b.call(strerror, [ir.const_(ir.IntType(32), 34)])
        omsg = b.call(self.malloc, [ir.const_(i64, 192)])
        b.call(self.snprintf, [
            omsg, ir.const_(i64, 192),
            self._create_global_string_with_builder("OverflowError: (34, '%s')", b),
            err_text,
        ])
        self._emit_panic(b, omsg)

        b.position_at_end(chk_nan)
        is_nan = b.fcmp_unordered("uno", res, res)
        b.cbranch(is_nan, cplx_blk, done)

        b.position_at_end(cplx_blk)
        cmsg = self._create_global_string_with_builder(
            "ValueError: negative number cannot be raised to a fractional power", b
        )
        self._emit_panic(b, cmsg)

        b.position_at_end(done)
        b.ret(res)

        self.float_pow_checked = fn

    def _create_int_pow_checked_runtime(self):
        """i64 int_pow_checked(i64 base, i64 exponent): int ** int for
        int/bool boxes with a non-negative exponent - the exact,
        overflow-checked loop of the typed path (_emit_int_pow_loop),
        as one runtime function. A result outside i64 is the typed
        planes' own `OverflowError: integer overflow in mul` (`n = 64;
        print(2 ** n)`), never a number that was rounded or saturated.

        The three loop slots are allocated in the entry block: the loop
        runs up to 63 times and an alloca inside it would grow the
        stack on every iteration (tests/test_ir_invariants.py)."""
        i64 = ir.IntType(64)
        fn = ir.func_(
            self.module,
            ir.FunctionType(i64, [i64, i64], False),
            'int_pow_checked',
        )
        entry = fn.append_basic_block("entry")
        builder = ir.builder_(entry)
        base, exponent = fn.args
        base_ptr = builder.alloca(i64, None, "pow_base")
        exp_ptr = builder.alloca(i64, None, "pow_exp")
        res_ptr = builder.alloca(i64, None, "pow_res")
        result = self._emit_int_pow_loop(
            fn, builder, base, exponent, base_ptr, exp_ptr, res_ptr
        )
        builder.ret(result)
        self.int_pow_checked = fn

    def _create_identity_eq_runtime(self):
        """i1 pyobj_identity_eq(PObj* a, PObj* b) - `is` semantics over
        possibly-instance boxes: instance slots store raw pointers and
        every crossing wraps a FRESH tag-6 cell, so box-pointer compares
        would never match; two cells carrying one instance are the same
        object."""
        pyobj_ptr = ir.PointerType(self.pyobj.pyobj_type)
        i32 = ir.IntType(32)
        fn = ir.func_(
            self.module,
            ir.FunctionType(ir.IntType(1), [pyobj_ptr, pyobj_ptr], False),
            'pyobj_identity_eq',
        )
        entry = fn.append_basic_block("entry")
        tags_blk = fn.append_basic_block("tags")
        both_blk = fn.append_basic_block("both_inst")
        merge = fn.append_basic_block("merge")
        b = ir.builder_(entry)
        a_arg, b_arg = fn.args
        zero32 = ir.const_(i32, 0)
        ptr_eq = b.icmp_signed("==", a_arg, b_arg)
        null_obj = ir.const_(pyobj_ptr, None)
        either_null = b.or_(
            b.icmp_signed("==", a_arg, null_obj),
            b.icmp_signed("==", b_arg, null_obj),
        )
        # null operands carry no tag to load; null is only itself
        b.cbranch(either_null, merge, tags_blk)

        b.position_at_end(tags_blk)
        a_tag = b.load(b.gep(a_arg, [zero32, zero32]))
        b_tag = b.load(b.gep(b_arg, [zero32, zero32]))
        both = b.and_(
            b.icmp_signed("==", a_tag, ir.const_(i32, 6)),
            b.icmp_signed("==", b_tag, ir.const_(i32, 6)),
        )
        b.cbranch(both, both_blk, merge)

        b.position_at_end(both_blk)
        inst_eq = b.icmp_signed(
            "==",
            b.call(self.pyobj_instance_ptr, [a_arg]),
            b.call(self.pyobj_instance_ptr, [b_arg]),
        )
        b.branch(merge)

        b.position_at_end(merge)
        phi = b.phi(ir.IntType(1))
        phi.add_incoming(ptr_eq, entry)
        phi.add_incoming(ptr_eq, tags_blk)
        phi.add_incoming(inst_eq, both_blk)
        b.ret(phi)
        self.pyobj_identity_eq = fn

    def _create_pop_dispatch_runtime(self):
        """PObj* pyobj_pop_dispatch(PObj* obj, PObj* key, PObj* def,
        i64 nargs) - `pop` with one uniform ABI across containers; nargs
        is how many arguments the call supplied. A list receiver pops by
        index: none given, the last element; one given, it must be an
        int or a bool (pyobj_int_arg - a None box is the null pointer
        the ABI pads an omitted argument with, so `xs.pop(None)` used to
        pop the last element); two, CPython's arity error (a list takes
        no default). A dict receiver needs its key (pop() with none is
        CPython's TypeError) and goes to dict_pop, where a None key is
        an ordinary missing key: KeyError: None. The method map's single
        signature cannot know the receiver's tag at compile time."""
        pyobj_ptr = ir.PointerType(self.pyobj.pyobj_type)
        i32 = ir.IntType(32)
        i64 = ir.IntType(64)
        fn = ir.func_(
            self.module,
            ir.FunctionType(
                pyobj_ptr, [pyobj_ptr, pyobj_ptr, pyobj_ptr, i64], False
            ),
            'pyobj_pop_dispatch',
        )
        entry = fn.append_basic_block("entry")
        list_blk = fn.append_basic_block("list_case")
        dict_blk = fn.append_basic_block("dict_case")
        dict_chk = fn.append_basic_block("dict_check")
        bad_blk = fn.append_basic_block("bad_receiver")
        b = ir.builder_(entry)
        obj_arg, key_arg, def_arg, nargs_arg = fn.args
        zero32 = ir.const_(i32, 0)
        # a None receiver read its tag through the null pointer
        self._require_tag(b, obj_arg, (1 << 4) | (1 << 5), "pop")
        tag = b.load(b.gep(obj_arg, [zero32, zero32]))
        # tag 4 pops lists; only tag 5 reaches the dict path - a tuple
        # (tag 9) or any other receiver used to walk the DICT path on a
        # list struct (garbage pointers); now it panics like CPython's
        # AttributeError
        b.cbranch(
            b.icmp_signed("==", tag, ir.const_(i32, 4)), list_blk, dict_chk
        )
        b.position_at_end(dict_chk)
        b.cbranch(
            b.icmp_signed("==", tag, ir.const_(i32, 5)), dict_blk, bad_blk
        )
        b.position_at_end(bad_blk)
        bad_msg = self._create_global_string_with_builder(
            "AttributeError: pop is not supported on this value", b
        )
        self._emit_panic(b, bad_msg)

        b.position_at_end(dict_blk)
        # dict.pop() with no key is CPython's TypeError. The count, not
        # the key's null pointer, decides: a None ARGUMENT is the key None
        pop_blk = fn.append_basic_block("dict_pop")
        no_key_blk = fn.append_basic_block("pop_no_key")
        b.cbranch(
            b.icmp_signed("==", nargs_arg, ir.const_(i64, 0)),
            no_key_blk, pop_blk,
        )
        b.position_at_end(no_key_blk)
        no_key_msg = self._create_global_string_with_builder(
            "TypeError: " + _arity_error("pop", 1, 2, 0), b)
        self._emit_panic(b, no_key_msg)
        b.position_at_end(pop_blk)
        b.ret(b.call(self.dict_pop, [obj_arg, key_arg, def_arg]))

        # list: resolve the index (none given -> last), bounds-check,
        # read the element, shift the tail left, shrink
        b.position_at_end(list_blk)
        two_blk = fn.append_basic_block("pop_two_args")
        form_blk = fn.append_basic_block("pop_form")
        empty_blk = fn.append_basic_block("pop_empty")
        idx_blk = fn.append_basic_block("pop_idx")
        bounds_blk = fn.append_basic_block("pop_bounds")
        bad_blk = fn.append_basic_block("pop_bad")
        range_chk_blk = fn.append_basic_block("pop_range_chk")
        range_blk = fn.append_basic_block("pop_range")
        ok_blk = fn.append_basic_block("pop_ok")
        shift_cond = fn.append_basic_block("pop_shift_cond")
        shift_blk = fn.append_basic_block("pop_shift")
        done_blk = fn.append_basic_block("pop_done")
        struct_ptr = b.bitcast(
            b.load(b.gep(obj_arg, [zero32, ir.const_(i32, 1)])),
            ir.PointerType(self.list_struct_type),
        )
        length = b.load(b.gep(struct_ptr, [zero32, zero32]))
        # the 2-argument pop reaches a list only when a user class
        # defines its own pop (the builtin fallback arm): a list takes
        # no default, whatever its value (xs.pop(0, None) popped)
        b.cbranch(
            b.icmp_signed(">", nargs_arg, ir.const_(i64, 1)),
            two_blk, form_blk,
        )

        b.position_at_end(two_blk)
        two_msg = self._create_global_string_with_builder(
            "TypeError: " + _arity_error("pop", 0, 1, 2), b
        )
        self._emit_panic(b, two_msg)

        b.position_at_end(form_blk)
        b.cbranch(
            b.icmp_signed("==", nargs_arg, ir.const_(i64, 0)),
            idx_blk, bounds_blk,
        )

        b.position_at_end(idx_blk)
        last = b.sub(length, ir.const_(i64, 1))
        b.branch(bad_blk)

        b.position_at_end(bounds_blk)
        # the given index is checked before it is read (pyobj_int_arg)
        b.call(self.pyobj_int_arg, [key_arg])
        raw = self._load_number_as_i64(b, key_arg)
        adjusted = b.select(
            b.icmp_signed("<", raw, ir.const_(i64, 0)),
            b.add(raw, length),
            raw,
        )
        b.branch(bad_blk)

        # phi the index over the two resolution paths
        b.position_at_end(bad_blk)
        idx = b.phi(i64)
        idx.add_incoming(last, idx_blk)
        idx.add_incoming(adjusted, bounds_blk)
        in_range = b.and_(
            b.icmp_signed(">=", idx, ir.const_(i64, 0)),
            b.icmp_signed("<", idx, length),
        )
        # CPython's two messages: an empty list has nothing to pop,
        # a non-empty one refuses the index (`[1].pop(5)` used to say
        # "pop from empty list")
        empty = b.icmp_signed("==", length, ir.const_(i64, 0))
        b.cbranch(empty, empty_blk, range_chk_blk)

        b.position_at_end(empty_blk)
        msg = self._create_global_string_with_builder(
            "IndexError: pop from empty list", b
        )
        self._emit_panic(b, msg)

        b.position_at_end(range_chk_blk)
        b.cbranch(in_range, ok_blk, range_blk)

        b.position_at_end(range_blk)
        msg = self._create_global_string_with_builder(
            "IndexError: pop index out of range", b
        )
        self._emit_panic(b, msg)

        b.position_at_end(ok_blk)
        items = b.load(b.gep(struct_ptr, [zero32, ir.const_(i32, 2)]))
        value = b.load(b.gep(items, [idx]))
        b.store(
            b.sub(length, ir.const_(i64, 1)), b.gep(struct_ptr, [zero32, zero32])
        )
        # shift: i = idx; while i < len-1: items[i] = items[i+1]; i += 1
        i_ptr = b.alloca(i64, None, "pop_i")
        b.store(idx, i_ptr)
        b.branch(shift_cond)

        b.position_at_end(shift_cond)
        cur = b.load(i_ptr)
        b.cbranch(
            b.icmp_signed("<", cur, b.sub(length, ir.const_(i64, 1))),
            shift_blk,
            done_blk,
        )

        b.position_at_end(shift_blk)
        cur2 = b.load(i_ptr)
        moved = b.load(b.gep(items, [b.add(cur2, ir.const_(i64, 1))]))
        b.store(moved, b.gep(items, [cur2]))
        b.store(b.add(cur2, ir.const_(i64, 1)), i_ptr)
        b.branch(shift_cond)

        b.position_at_end(done_blk)
        b.ret(value)
        self.pyobj_pop_dispatch = fn

    def _create_pop_def_dispatch_runtime(self):
        """PObj* pyobj_pop_def_dispatch(PObj* obj, PObj* key, PObj* def) -
        the 2-arg pop domain: dict receivers go to dict_pop_def (a miss
        ALWAYS returns the default, CPython's 2-arg pop never raises - a
        None key included). A list receiver takes no default at all, so
        its arm is CPython's arity error whatever the default is:
        `xs.pop(0, None)` used to pop xs[0], because a null default read
        as "no default" (xs.pop(i, d) answered xs[i] before that)."""
        pyobj_ptr = ir.PointerType(self.pyobj.pyobj_type)
        i32 = ir.IntType(32)
        fn = ir.func_(
            self.module,
            ir.FunctionType(pyobj_ptr, [pyobj_ptr, pyobj_ptr, pyobj_ptr],
                            False),
            'pyobj_pop_def_dispatch',
        )
        entry = fn.append_basic_block("entry")
        list_blk = fn.append_basic_block("list_case")
        dict_blk = fn.append_basic_block("dict_case")
        dict_chk = fn.append_basic_block("dict_check")
        bad_blk = fn.append_basic_block("bad_receiver")
        b = ir.builder_(entry)
        obj_arg, key_arg, def_arg = fn.args
        zero32 = ir.const_(i32, 0)
        # a None receiver read its tag through the null pointer
        self._require_tag(b, obj_arg, (1 << 4) | (1 << 5), "pop")
        tag = b.load(b.gep(obj_arg, [zero32, zero32]))
        # tag 4 pops lists; only tag 5 reaches the dict path - a tuple
        # (tag 9) or any other receiver used to walk the DICT path on a
        # list struct (garbage pointers); now it panics like CPython's
        # AttributeError
        b.cbranch(
            b.icmp_signed("==", tag, ir.const_(i32, 4)), list_blk, dict_chk
        )
        b.position_at_end(dict_chk)
        b.cbranch(
            b.icmp_signed("==", tag, ir.const_(i32, 5)), dict_blk, bad_blk
        )
        b.position_at_end(bad_blk)
        bad_msg = self._create_global_string_with_builder(
            "AttributeError: pop is not supported on this value", b
        )
        self._emit_panic(b, bad_msg)

        b.position_at_end(dict_blk)
        b.ret(b.call(self.dict_pop_def, [obj_arg, key_arg, def_arg]))

        # list.pop(i, default): a list takes no default
        b.position_at_end(list_blk)
        def_msg = self._create_global_string_with_builder(
            "TypeError: " + _arity_error("pop", 0, 1, 2), b)
        self._emit_panic(b, def_msg)
        self.pyobj_pop_def_dispatch = fn

    def _create_delete_dispatch_runtime(self):
        """void pyobj_delete_dispatch(PObj* obj, PObj* key) - `del
        obj[key]` with one ABI: a list receiver deletes by index
        (IndexError outside 0..len-1, negative indices count from the
        end), a dict receiver goes to dict_pop with a null default
        (KeyError on a miss, CPython's del), anything else is a
        TypeError. `del l[i]` on a dynamic list used to run dict_pop on
        the list box - a SIGSEGV."""
        pyobj_ptr = ir.PointerType(self.pyobj.pyobj_type)
        i32 = ir.IntType(32)
        i64 = ir.IntType(64)
        fn = ir.func_(
            self.module,
            ir.FunctionType(ir.VoidType(), [pyobj_ptr, pyobj_ptr], False),
            'pyobj_delete_dispatch',
        )
        entry = fn.append_basic_block("entry")
        list_blk = fn.append_basic_block("list_case")
        dict_gate = fn.append_basic_block("dict_gate")
        dict_blk = fn.append_basic_block("dict_case")
        other_blk = fn.append_basic_block("unsupported")
        b = ir.builder_(entry)
        obj_arg, key_arg = fn.args
        zero32 = ir.const_(i32, 0)
        null_obj = ir.const_(pyobj_ptr, None)
        self._require_tag(b, obj_arg, (1 << 4) | (1 << 5), "__delitem__")
        tag = b.load(b.gep(obj_arg, [zero32, zero32]))
        b.cbranch(
            b.icmp_signed("==", tag, ir.const_(i32, 4)), list_blk, dict_gate
        )

        b.position_at_end(dict_gate)
        b.cbranch(
            b.icmp_signed("==", tag, ir.const_(i32, 5)), dict_blk, other_blk
        )

        b.position_at_end(dict_blk)
        b.call(self.dict_pop, [obj_arg, key_arg, null_obj])
        b.ret_void()

        b.position_at_end(other_blk)
        omsg = self._create_global_string_with_builder(
            "TypeError: cannot delete an item from this object", b
        )
        self._emit_panic(b, omsg)

        # list: resolve the index, bounds-check, shift the tail, shrink
        b.position_at_end(list_blk)
        ok_blk = fn.append_basic_block("del_ok")
        bad_blk = fn.append_basic_block("del_bad")
        shift_cond = fn.append_basic_block("del_shift_cond")
        shift_blk = fn.append_basic_block("del_shift")
        done_blk = fn.append_basic_block("del_done")
        struct_ptr = b.bitcast(
            b.load(b.gep(obj_arg, [zero32, ir.const_(i32, 1)])),
            ir.PointerType(self.list_struct_type),
        )
        length = b.load(b.gep(struct_ptr, [zero32, zero32]))
        raw = b.call(self.unbox_int, [key_arg])
        adjusted = b.select(
            b.icmp_signed("<", raw, ir.const_(i64, 0)),
            b.add(raw, length),
            raw,
        )
        in_range = b.and_(
            b.icmp_signed(">=", adjusted, ir.const_(i64, 0)),
            b.icmp_signed("<", adjusted, length),
        )
        b.cbranch(in_range, ok_blk, bad_blk)

        b.position_at_end(bad_blk)
        msg = self._create_global_string_with_builder(
            "IndexError: list assignment index out of range", b
        )
        self._emit_panic(b, msg)

        b.position_at_end(ok_blk)
        items = b.load(b.gep(struct_ptr, [zero32, ir.const_(i32, 2)]))
        i_ptr = b.alloca(i64, None, "del_i")
        b.store(adjusted, i_ptr)
        b.branch(shift_cond)

        b.position_at_end(shift_cond)
        cur = b.load(i_ptr)
        b.cbranch(
            b.icmp_signed("<", b.add(cur, ir.const_(i64, 1)), length),
            shift_blk,
            done_blk,
        )

        b.position_at_end(shift_blk)
        cur2 = b.load(i_ptr)
        b.store(
            b.load(b.gep(items, [b.add(cur2, ir.const_(i64, 1))])),
            b.gep(items, [cur2]),
        )
        b.store(b.add(cur2, ir.const_(i64, 1)), i_ptr)
        b.branch(shift_cond)

        b.position_at_end(done_blk)
        new_len = b.sub(length, ir.const_(i64, 1))
        b.store(new_len, b.gep(struct_ptr, [zero32, zero32]))
        b.store(null_obj, b.gep(items, [new_len]))
        b.ret_void()
        self.pyobj_delete_dispatch = fn

    def _create_copy_dispatch_runtime(self):
        """PObj* pyobj_copy_dispatch(PObj* obj) - `.copy()` with one
        ABI: lists go to list_copy, dicts build a fresh dict and pour
        the source in. The method map cannot know the receiver's tag at
        compile time (dict.copy routed to list_copy read the dict
        struct as a list header and crashed in memmove)."""
        pyobj_ptr = ir.PointerType(self.pyobj.pyobj_type)
        i32 = ir.IntType(32)
        fn = ir.func_(
            self.module,
            ir.FunctionType(pyobj_ptr, [pyobj_ptr], False),
            'pyobj_copy_dispatch',
        )
        entry = fn.append_basic_block("entry")
        dict_blk = fn.append_basic_block("dict_case")
        b = ir.builder_(entry)
        obj_arg = fn.args[0]
        # lists and dicts only: a set or tuple receiver used to come back
        # as a list copy (list_copy reads any list-structured box)
        self._require_tag(b, obj_arg, (1 << 4) | (1 << 5), "copy")
        zero32 = ir.const_(i32, 0)
        tag = b.load(b.gep(obj_arg, [zero32, zero32]))
        b.cbranch(
            b.icmp_signed("==", tag, ir.const_(i32, 5)), dict_blk,
            fn.append_basic_block("list_case"),
        )
        b.position_at_end(fn.blocks[-1])
        b.ret(b.call(self.list_copy, [obj_arg]))
        b.position_at_end(dict_blk)
        fresh = b.call(self.create_dict, [])
        b.call(self.dict_update, [fresh, obj_arg])
        b.ret(fresh)
        self.pyobj_copy_dispatch = fn

    def _create_raw_list_runtime(self):
        """Lists with unboxed elements: list[int] -> i64, list[float] -> double.

        Layout: {i64 length, i64 capacity, i8* items} where items is a
        raw array of machine values. Element values cross the boundary
        as pointers to stack slots so one runtime serves both widths.
        """
        self._emit_rawlist_core()
        self._emit_rawdict_core()
        self._emit_rawstr_core()
        self._emit_rawstr_index()
        self._emit_rawdict_probes()
        self._emit_rawlist_str_core()
        self._emit_rawstr_text()
        self._emit_rawstr_replace()
        # repr(x) as a value: needs the rawstr family above (append/
        # new_copy) and pyobj_str_conv from the pyobj runtime init
        self._create_pyobj_repr_value()
        self._emit_rawstr_count()
        self._emit_rawlist_str_access()
        self._emit_rawstr_convert()
        self._emit_rawdict_str()
        self._emit_rawlist_str_convert()
        self._emit_rawlist_access()

    def _create_alias_sync_runtime(self):
        """The copy-backs of the alias calls (see the comment above the
        class): after a call handed a COPY of a container to the callee
        (_box / _unbox made it), the callee's copy is copied back into
        the caller's object, in place - the typed list keeps its header
        {length, capacity, items}, the dynamic one its box - so every
        name of the container sees the change, as in Python.

        Runs after the raw-list runtime (the raw and the boxed accessors
        it builds on) and before pyobj_pow: a string global is printed
        right after the function that creates it, and pyobj_pow is the
        last function of the Rust oracle's const prefix - a global
        created later would fall outside the snapshot.

        Every function reads the callee's copy element by element and
        validates each one the way the unboxers do (a wrong tag panics
        before its payload is read); the only pointers followed are the
        two headers and the element arrays they name."""
        i32 = ir.IntType(32)
        i64 = ir.IntType(64)
        i8p = ir.PointerType(ir.IntType(8))
        pyobj_ptr = ir.PointerType(self.pyobj.pyobj_type)
        zero32 = ir.const_(i32, 0)
        one32 = ir.const_(i32, 1)
        zero64 = ir.const_(i64, 0)
        one64 = ir.const_(i64, 1)
        two64 = ir.const_(i64, 2)
        eight64 = ir.const_(i64, 8)
        null_box = ir.const_(pyobj_ptr, None)
        raw_struct_ptr = ir.PointerType(self.raw_list_struct_type)
        tag3 = ir.const_(i32, 3)
        tag6 = ir.const_(i32, 6)

        # ---- a dynamic list -> a typed parameter: the typed copy goes
        # back into the box ----

        # void pylist_replace_from_rawlist(PyObject* dst, i8* src, i64 cid)
        # src is the typed copy a callee may have changed (pylist_to_rawlist
        # made it); its elements replace dst's, in the same box, so every
        # name of the list sees them. cid is 0 for an int list (a word
        # boxes as an int); otherwise it is the elements' class id: an
        # element box that already wraps that instance is kept (identity
        # survives), the others are boxed anew. The box of an element
        # that is gone is dropped, never freed - the dynamic layer frees
        # no box. The items array grows like list_append's and the old
        # one is dropped the same way.
        self.pylist_replace_from_rawlist = ir.func_(
            self.module,
            ir.FunctionType(ir.VoidType(), [pyobj_ptr, i8p, i64], False),
            'pylist_replace_from_rawlist',
        )
        fn = self.pylist_replace_from_rawlist
        entry = fn.append_basic_block("entry")
        grow_block = fn.append_basic_block("rlr_grow")
        init_block = fn.append_basic_block("rlr_init")
        check_block = fn.append_basic_block("rlr_check")
        body_block = fn.append_basic_block("rlr_body")
        int_block = fn.append_basic_block("rlr_int")
        had_block = fn.append_basic_block("rlr_had")
        tag_block = fn.append_basic_block("rlr_tag")
        same_block = fn.append_basic_block("rlr_same")
        keep_block = fn.append_basic_block("rlr_keep")
        make_block = fn.append_basic_block("rlr_make")
        store_block = fn.append_basic_block("rlr_store")
        done_block = fn.append_basic_block("rlr_done")
        b = ir.builder_(entry)
        dst_arg, src_arg, cid_arg = fn.args
        src_struct = b.bitcast(src_arg, raw_struct_ptr)
        count = b.load(_struct_gep(b, src_struct, 0))
        src_items = b.bitcast(
            b.load(_struct_gep(b, src_struct, 2)), ir.PointerType(i64)
        )
        dst_struct = self._load_list_struct(b, dst_arg)
        old_len = b.load(_struct_gep(b, dst_struct, 0))
        old_items = b.load(_struct_gep(b, dst_struct, 2))
        capacity = b.load(_struct_gep(b, dst_struct, 1))
        b.cbranch(b.icmp_signed(">", count, capacity), grow_block, init_block)

        b.position_at_end(grow_block)
        doubled = b.mul(capacity, two64)
        new_capacity = b.select(
            b.icmp_signed("<", doubled, count), count, doubled
        )
        fresh = b.bitcast(
            b.call(self.malloc, [b.mul(new_capacity, eight64)]),
            ir.PointerType(pyobj_ptr),
        )
        b.store(new_capacity, _struct_gep(b, dst_struct, 1))
        b.store(fresh, _struct_gep(b, dst_struct, 2))
        b.branch(init_block)

        # the counter is allocated once, in a block on every path
        b.position_at_end(init_block)
        idx_ptr = b.alloca(i64, None, 'rlr_i')
        b.store(zero64, idx_ptr)
        b.branch(check_block)

        b.position_at_end(check_block)
        i_val = b.load(idx_ptr)
        b.cbranch(b.icmp_signed("<", i_val, count), body_block, done_block)

        b.position_at_end(body_block)
        word = b.load(b.gep(src_items, [i_val]))
        b.cbranch(b.icmp_signed("==", cid_arg, zero64), int_block, had_block)

        b.position_at_end(int_block)
        as_int = b.call(self.create_int, [word])
        b.branch(store_block)

        # an instance element: old_items[i] is read only for i < old_len
        # and only when it is an instance box
        b.position_at_end(had_block)
        b.cbranch(b.icmp_signed("<", i_val, old_len), tag_block, make_block)

        b.position_at_end(tag_block)
        old = b.load(b.gep(old_items, [i_val]))
        is_box = b.icmp_signed("!=", old, null_box)
        tag_ok = fn.append_basic_block("rlr_tag_ok")
        b.cbranch(is_box, tag_ok, make_block)
        b.position_at_end(tag_ok)
        old_tag = b.load(b.gep(old, [zero32, zero32]))
        b.cbranch(b.icmp_signed("==", old_tag, tag6), same_block, make_block)

        b.position_at_end(same_block)
        old_inst = b.call(self.pyobj_instance_ptr, [old])
        b.cbranch(
            b.icmp_signed("==", b.ptrtoint(old_inst, i64), word),
            keep_block, make_block,
        )

        b.position_at_end(keep_block)
        b.branch(store_block)

        b.position_at_end(make_block)
        made = b.call(self.pyobj_make_instance, [cid_arg, b.inttoptr(word, i8p)])
        b.branch(store_block)

        b.position_at_end(store_block)
        boxed = b.phi(pyobj_ptr)
        boxed.add_incoming(as_int, int_block)
        boxed.add_incoming(old, keep_block)
        boxed.add_incoming(made, make_block)
        items = b.load(_struct_gep(b, dst_struct, 2))
        b.store(boxed, b.gep(items, [i_val]))
        b.store(b.add(i_val, one64), idx_ptr)
        b.branch(check_block)

        b.position_at_end(done_block)
        b.store(count, _struct_gep(b, dst_struct, 0))
        b.ret_void()

        # void pylist_replace_from_rawlist_str(PyObject* dst, i8* src)
        # the list[str] twin: every element is a fresh str box (the raw
        # element stays the typed copy's)
        self.pylist_replace_from_rawlist_str = ir.func_(
            self.module,
            ir.FunctionType(ir.VoidType(), [pyobj_ptr, i8p], False),
            'pylist_replace_from_rawlist_str',
        )
        fn = self.pylist_replace_from_rawlist_str
        entry = fn.append_basic_block("entry")
        grow_block = fn.append_basic_block("rls_grow")
        init_block = fn.append_basic_block("rls_init")
        check_block = fn.append_basic_block("rls_check")
        body_block = fn.append_basic_block("rls_body")
        done_block = fn.append_basic_block("rls_done")
        b = ir.builder_(entry)
        dst_arg, src_arg = fn.args
        src_struct = b.bitcast(src_arg, raw_struct_ptr)
        count = b.load(_struct_gep(b, src_struct, 0))
        src_items = b.bitcast(
            b.load(_struct_gep(b, src_struct, 2)), ir.PointerType(i64)
        )
        dst_struct = self._load_list_struct(b, dst_arg)
        capacity = b.load(_struct_gep(b, dst_struct, 1))
        b.cbranch(b.icmp_signed(">", count, capacity), grow_block, init_block)

        b.position_at_end(grow_block)
        doubled = b.mul(capacity, two64)
        new_capacity = b.select(
            b.icmp_signed("<", doubled, count), count, doubled
        )
        fresh = b.bitcast(
            b.call(self.malloc, [b.mul(new_capacity, eight64)]),
            ir.PointerType(pyobj_ptr),
        )
        b.store(new_capacity, _struct_gep(b, dst_struct, 1))
        b.store(fresh, _struct_gep(b, dst_struct, 2))
        b.branch(init_block)

        b.position_at_end(init_block)
        idx_ptr = b.alloca(i64, None, 'rls_i')
        b.store(zero64, idx_ptr)
        b.branch(check_block)

        b.position_at_end(check_block)
        i_val = b.load(idx_ptr)
        b.cbranch(b.icmp_signed("<", i_val, count), body_block, done_block)

        b.position_at_end(body_block)
        word = b.load(b.gep(src_items, [i_val]))
        as_str = b.call(self.rawstr_to_pystr, [b.inttoptr(word, i8p)])
        items = b.load(_struct_gep(b, dst_struct, 2))
        b.store(as_str, b.gep(items, [i_val]))
        b.store(b.add(i_val, one64), idx_ptr)
        b.branch(check_block)

        b.position_at_end(done_block)
        b.store(count, _struct_gep(b, dst_struct, 0))
        b.ret_void()

        # ---- a typed container -> a dynamic parameter: the box's
        # content goes back into the typed object, which keeps its
        # header ----

        # void rawlist_replace_from_pylist(i8* dst, PyObject* src, i64 cid, i8* msg)
        # cid is 0 for a list[int] and the class id for a list[Class]:
        # list[int]: each element of the box is validated and read exactly
        # as pylist_to_rawlist does (a null box and a wrong tag take the
        # same error block; an instance box contributes its instance
        # pointer);
        # list[Class]: each element must be an instance OF THAT CLASS
        # (pyobj_instance_cid answers -1 for any other box, the null one
        # included). A change made to the copy that the typed list cannot
        # hold is refused here, at the copy-back: the int a callee
        # appended to a list[C] used to be stored as an element's word,
        # and the next field read through it dereferenced it (SIGSEGV).
        # `msg` is the TypeError's text. dst keeps its header; its items
        # array grows like rawlist_push's, which also drops the old one
        # without freeing it (a slot address taken before a call may
        # still point into it).
        self.rawlist_replace_from_pylist = ir.func_(
            self.module,
            ir.FunctionType(ir.VoidType(), [i8p, pyobj_ptr, i64, i8p], False),
            'rawlist_replace_from_pylist',
        )
        fn = self.rawlist_replace_from_pylist
        entry = fn.append_basic_block("entry")
        is_list_block = fn.append_basic_block("rpr_is_list")
        list_ok_block = fn.append_basic_block("rpr_ok")
        grow_block = fn.append_basic_block("rpr_grow")
        init_block = fn.append_basic_block("rpr_init")
        check_block = fn.append_basic_block("rpr_check")
        body_block = fn.append_basic_block("rpr_body")
        elem_tag_block = fn.append_basic_block("rpr_tag")
        elem_data_block = fn.append_basic_block("rpr_data")
        inst_block = fn.append_basic_block("rpr_inst")
        inst_word_block = fn.append_basic_block("rpr_inst_word")
        elem_word_block = fn.append_basic_block("rpr_word")
        store_block = fn.append_basic_block("rpr_store")
        done_block = fn.append_basic_block("rpr_done")
        bad_elem_block = fn.append_basic_block("rpr_bad_elem")
        bad_tag_block = fn.append_basic_block("rpr_bad_tag")
        b = ir.builder_(entry)
        dst_arg, src_arg, cid_arg, msg_arg = fn.args
        b.cbranch(
            b.icmp_signed("==", src_arg, null_box),
            bad_tag_block, is_list_block,
        )
        b.position_at_end(is_list_block)
        box_tag = b.load(b.gep(src_arg, [zero32, zero32]))
        b.cbranch(
            b.icmp_signed("==", box_tag, ir.const_(i32, 4)),
            list_ok_block, bad_tag_block,
        )

        b.position_at_end(list_ok_block)
        src_struct = self._load_list_struct(b, src_arg)
        count = b.load(_struct_gep(b, src_struct, 0))
        src_items = b.load(_struct_gep(b, src_struct, 2))
        dst_struct = b.bitcast(dst_arg, raw_struct_ptr)
        capacity = b.load(_struct_gep(b, dst_struct, 1))
        b.cbranch(b.icmp_signed(">", count, capacity), grow_block, init_block)

        b.position_at_end(grow_block)
        doubled = b.mul(capacity, two64)
        new_capacity = b.select(
            b.icmp_signed("<", doubled, count), count, doubled
        )
        fresh = b.call(self.malloc, [b.mul(new_capacity, eight64)])
        b.store(new_capacity, _struct_gep(b, dst_struct, 1))
        b.store(fresh, _struct_gep(b, dst_struct, 2))
        b.branch(init_block)

        b.position_at_end(init_block)
        idx_ptr = b.alloca(i64, None, 'rpr_i')
        b.store(zero64, idx_ptr)
        b.branch(check_block)

        b.position_at_end(check_block)
        i_val = b.load(idx_ptr)
        b.cbranch(b.icmp_signed("<", i_val, count), body_block, done_block)

        b.position_at_end(body_block)
        elem = b.load(b.gep(src_items, [i_val]))
        b.cbranch(
            b.icmp_signed("==", elem, null_box),
            bad_elem_block, elem_tag_block,
        )

        b.position_at_end(elem_tag_block)
        b.cbranch(
            b.icmp_signed("!=", cid_arg, zero64), inst_block, elem_data_block
        )

        b.position_at_end(inst_block)
        elem_cid = b.call(self.pyobj_instance_cid, [elem])
        b.cbranch(
            b.icmp_signed("==", elem_cid, cid_arg),
            inst_word_block, bad_elem_block,
        )

        b.position_at_end(inst_word_block)
        inst_word = b.ptrtoint(
            b.call(self.pyobj_instance_ptr, [elem]), i64
        )
        b.branch(store_block)

        b.position_at_end(elem_data_block)
        elem_tag = b.load(b.gep(elem, [zero32, zero32]))
        elem_data = b.load(b.gep(elem, [zero32, one32]))
        elem_ok = b.or_(
            b.icmp_signed("==", elem_tag, zero32),
            b.or_(
                b.icmp_signed("==", elem_tag, tag3),
                b.icmp_signed("==", elem_tag, tag6),
            ),
        )
        b.cbranch(elem_ok, elem_word_block, bad_elem_block)

        b.position_at_end(elem_word_block)
        # an instance box (tag 6) wraps a {class_id, instance} cell: its
        # word is the instance pointer, field 1 (see pylist_to_rawlist)
        elem_is_inst = b.icmp_signed("==", elem_tag, tag6)
        word_slot = b.select(
            elem_is_inst,
            b.bitcast(
                b.gep(
                    b.bitcast(
                        elem_data, ir.PointerType(ir.LiteralStructType([i64, i8p]))
                    ),
                    [zero32, one32],
                ),
                ir.PointerType(i64),
            ),
            b.bitcast(elem_data, ir.PointerType(i64)),
        )
        word = b.load(word_slot)
        b.branch(store_block)

        b.position_at_end(store_block)
        stored = b.phi(i64)
        stored.add_incoming(inst_word, inst_word_block)
        stored.add_incoming(word, elem_word_block)
        dst_items = b.bitcast(
            b.load(_struct_gep(b, dst_struct, 2)), ir.PointerType(i64)
        )
        b.store(stored, b.gep(dst_items, [i_val]))
        b.store(b.add(i_val, one64), idx_ptr)
        b.branch(check_block)

        b.position_at_end(done_block)
        b.store(count, _struct_gep(b, dst_struct, 0))
        b.ret_void()

        b.position_at_end(bad_elem_block)
        self._emit_panic(b, msg_arg)

        b.position_at_end(bad_tag_block)
        self._emit_panic(b, self._create_global_string_with_builder(
            "TypeError: expected a list", b))

        # void rawlist_replace_from_pylist_f64(i8* dst, PyObject* src)
        # list[float]: unbox_float widens an int or bool element and
        # refuses anything else, as pylist_to_rawlist_f64 does
        self.rawlist_replace_from_pylist_f64 = ir.func_(
            self.module,
            ir.FunctionType(ir.VoidType(), [i8p, pyobj_ptr], False),
            'rawlist_replace_from_pylist_f64',
        )
        fn = self.rawlist_replace_from_pylist_f64
        entry = fn.append_basic_block("entry")
        is_list_block = fn.append_basic_block("rpf_is_list")
        list_ok_block = fn.append_basic_block("rpf_ok")
        grow_block = fn.append_basic_block("rpf_grow")
        init_block = fn.append_basic_block("rpf_init")
        check_block = fn.append_basic_block("rpf_check")
        body_block = fn.append_basic_block("rpf_body")
        done_block = fn.append_basic_block("rpf_done")
        bad_tag_block = fn.append_basic_block("rpf_bad_tag")
        b = ir.builder_(entry)
        dst_arg, src_arg = fn.args
        b.cbranch(
            b.icmp_signed("==", src_arg, null_box),
            bad_tag_block, is_list_block,
        )
        b.position_at_end(is_list_block)
        box_tag = b.load(b.gep(src_arg, [zero32, zero32]))
        b.cbranch(
            b.icmp_signed("==", box_tag, ir.const_(i32, 4)),
            list_ok_block, bad_tag_block,
        )

        b.position_at_end(list_ok_block)
        src_struct = self._load_list_struct(b, src_arg)
        count = b.load(_struct_gep(b, src_struct, 0))
        src_items = b.load(_struct_gep(b, src_struct, 2))
        dst_struct = b.bitcast(dst_arg, raw_struct_ptr)
        capacity = b.load(_struct_gep(b, dst_struct, 1))
        b.cbranch(b.icmp_signed(">", count, capacity), grow_block, init_block)

        b.position_at_end(grow_block)
        doubled = b.mul(capacity, two64)
        new_capacity = b.select(
            b.icmp_signed("<", doubled, count), count, doubled
        )
        fresh = b.call(self.malloc, [b.mul(new_capacity, eight64)])
        b.store(new_capacity, _struct_gep(b, dst_struct, 1))
        b.store(fresh, _struct_gep(b, dst_struct, 2))
        b.branch(init_block)

        b.position_at_end(init_block)
        idx_ptr = b.alloca(i64, None, 'rpf_i')
        b.store(zero64, idx_ptr)
        b.branch(check_block)

        b.position_at_end(check_block)
        i_val = b.load(idx_ptr)
        b.cbranch(b.icmp_signed("<", i_val, count), body_block, done_block)

        b.position_at_end(body_block)
        elem = b.load(b.gep(src_items, [i_val]))
        bits = b.bitcast(b.call(self.unbox_float, [elem]), i64)
        dst_items = b.bitcast(
            b.load(_struct_gep(b, dst_struct, 2)), ir.PointerType(i64)
        )
        b.store(bits, b.gep(dst_items, [i_val]))
        b.store(b.add(i_val, one64), idx_ptr)
        b.branch(check_block)

        b.position_at_end(done_block)
        b.store(count, _struct_gep(b, dst_struct, 0))
        b.ret_void()

        b.position_at_end(bad_tag_block)
        self._emit_panic(b, self._create_global_string_with_builder(
            "TypeError: expected a list", b))

        # void rawlist_replace_from_pylist_str(i8* dst, PyObject* src)
        # list[str]: the list owns a copy of every element and readers
        # get their own (rawlist_str_push's contract), so the old
        # elements are released first and each new one is a fresh copy
        # of its box (pystr_to_rawstr panics on a non-str element).
        self.rawlist_replace_from_pylist_str = ir.func_(
            self.module,
            ir.FunctionType(ir.VoidType(), [i8p, pyobj_ptr], False),
            'rawlist_replace_from_pylist_str',
        )
        fn = self.rawlist_replace_from_pylist_str
        entry = fn.append_basic_block("entry")
        is_list_block = fn.append_basic_block("rps_is_list")
        list_ok_block = fn.append_basic_block("rps_ok")
        drop_check = fn.append_basic_block("rps_drop_check")
        drop_body = fn.append_basic_block("rps_drop_body")
        drop_done = fn.append_basic_block("rps_drop_done")
        grow_block = fn.append_basic_block("rps_grow")
        init_block = fn.append_basic_block("rps_init")
        check_block = fn.append_basic_block("rps_check")
        body_block = fn.append_basic_block("rps_body")
        done_block = fn.append_basic_block("rps_done")
        bad_tag_block = fn.append_basic_block("rps_bad_tag")
        b = ir.builder_(entry)
        dst_arg, src_arg = fn.args
        b.cbranch(
            b.icmp_signed("==", src_arg, null_box),
            bad_tag_block, is_list_block,
        )
        b.position_at_end(is_list_block)
        box_tag = b.load(b.gep(src_arg, [zero32, zero32]))
        b.cbranch(
            b.icmp_signed("==", box_tag, ir.const_(i32, 4)),
            list_ok_block, bad_tag_block,
        )

        b.position_at_end(list_ok_block)
        src_struct = self._load_list_struct(b, src_arg)
        count = b.load(_struct_gep(b, src_struct, 0))
        src_items = b.load(_struct_gep(b, src_struct, 2))
        dst_struct = b.bitcast(dst_arg, raw_struct_ptr)
        old_len = b.load(_struct_gep(b, dst_struct, 0))
        old_items = b.bitcast(
            b.load(_struct_gep(b, dst_struct, 2)), ir.PointerType(i8p)
        )
        capacity = b.load(_struct_gep(b, dst_struct, 1))
        drop_idx = b.alloca(i64, None, 'rps_d')
        b.store(zero64, drop_idx)
        b.branch(drop_check)

        b.position_at_end(drop_check)
        d_val = b.load(drop_idx)
        b.cbranch(b.icmp_signed("<", d_val, old_len), drop_body, drop_done)

        b.position_at_end(drop_body)
        b.call(self.rawstr_free, [b.load(b.gep(old_items, [d_val]))])
        b.store(b.add(d_val, one64), drop_idx)
        b.branch(drop_check)

        b.position_at_end(drop_done)
        b.cbranch(b.icmp_signed(">", count, capacity), grow_block, init_block)

        b.position_at_end(grow_block)
        doubled = b.mul(capacity, two64)
        new_capacity = b.select(
            b.icmp_signed("<", doubled, count), count, doubled
        )
        fresh = b.call(self.malloc, [b.mul(new_capacity, eight64)])
        b.store(new_capacity, _struct_gep(b, dst_struct, 1))
        b.store(fresh, _struct_gep(b, dst_struct, 2))
        b.branch(init_block)

        b.position_at_end(init_block)
        idx_ptr = b.alloca(i64, None, 'rps_i')
        b.store(zero64, idx_ptr)
        b.branch(check_block)

        b.position_at_end(check_block)
        i_val = b.load(idx_ptr)
        b.cbranch(b.icmp_signed("<", i_val, count), body_block, done_block)

        b.position_at_end(body_block)
        elem = b.load(b.gep(src_items, [i_val]))
        raw = b.call(self.pystr_to_rawstr, [elem])
        dst_items = b.bitcast(
            b.load(_struct_gep(b, dst_struct, 2)), ir.PointerType(i8p)
        )
        b.store(raw, b.gep(dst_items, [i_val]))
        b.store(b.add(i_val, one64), idx_ptr)
        b.branch(check_block)

        b.position_at_end(done_block)
        b.store(count, _struct_gep(b, dst_struct, 0))
        b.ret_void()

        b.position_at_end(bad_tag_block)
        self._emit_panic(b, self._create_global_string_with_builder(
            "TypeError: expected a list", b))

        # ---- typed dicts -> a dynamic parameter: the dynamic copy goes
        # back into the typed dict, which keeps its header (the table
        # and the entry arrays are the set functions' to reindex) ----

        dict_entry_type = ir.LiteralStructType([pyobj_ptr, pyobj_ptr])
        tag5 = ir.const_(i32, 5)

        # void rawdict_replace_from_pydict_int(i8* dst, PyObject* src, i64 as_float)
        # dict[int, int] (as_float 0) and dict[int, float] (as_float 1):
        # dst is cleared, then every live entry of the box is set again.
        # An int or bool key contributes its word, read exactly as
        # pylist_to_rawlist reads an element; another key tag panics. An
        # int value is read the same way, a float one through unbox_float
        # (which widens an int or bool box and refuses anything else).
        self.rawdict_replace_from_pydict_int = ir.func_(
            self.module,
            ir.FunctionType(ir.VoidType(), [i8p, pyobj_ptr, i64], False),
            'rawdict_replace_from_pydict_int',
        )
        fn = self.rawdict_replace_from_pydict_int
        entry = fn.append_basic_block("entry")
        is_dict_block = fn.append_basic_block("rdi_is_dict")
        dict_ok_block = fn.append_basic_block("rdi_ok")
        check_block = fn.append_basic_block("rdi_check")
        body_block = fn.append_basic_block("rdi_body")
        key_tag_block = fn.append_basic_block("rdi_key_tag")
        key_word_block = fn.append_basic_block("rdi_key_word")
        val_int_tag_block = fn.append_basic_block("rdi_int_tag")
        val_int_block = fn.append_basic_block("rdi_int")
        val_float_block = fn.append_basic_block("rdi_float")
        step_block = fn.append_basic_block("rdi_step")
        done_block = fn.append_basic_block("rdi_done")
        bad_tag_block = fn.append_basic_block("rdi_bad_tag")
        bad_key_block = fn.append_basic_block("rdi_bad_key")
        bad_val_block = fn.append_basic_block("rdi_bad_val")
        b = ir.builder_(entry)
        dst_arg, src_arg, mode_arg = fn.args
        b.cbranch(
            b.icmp_signed("==", src_arg, null_box),
            bad_tag_block, is_dict_block,
        )
        b.position_at_end(is_dict_block)
        box_tag = b.load(b.gep(src_arg, [zero32, zero32]))
        b.cbranch(b.icmp_signed("==", box_tag, tag5), dict_ok_block, bad_tag_block)

        b.position_at_end(dict_ok_block)
        _s, _c, used, _m, _t, entries = self._load_dict_parts(
            b, src_arg, zero32, one32
        )
        entries_typed = b.bitcast(entries, ir.PointerType(dict_entry_type))
        b.call(self.rawdict_clear, [dst_arg])
        # the counter is allocated once, in a block on every valid path
        idx_ptr = b.alloca(i64, None, 'rdi_i')
        b.store(zero64, idx_ptr)
        b.branch(check_block)

        b.position_at_end(check_block)
        i_val = b.load(idx_ptr)
        b.cbranch(b.icmp_signed("<", i_val, used), body_block, done_block)

        # a deleted entry keeps its slot with a null key
        b.position_at_end(body_block)
        entry_ptr = b.gep(entries_typed, [i_val])
        key = b.load(b.gep(entry_ptr, [zero32, zero32]))
        val = b.load(b.gep(entry_ptr, [zero32, one32]))
        b.cbranch(b.icmp_signed("==", key, null_box), step_block, key_tag_block)

        b.position_at_end(key_tag_block)
        key_tag = b.load(b.gep(key, [zero32, zero32]))
        b.cbranch(self._tag_is_intish(b, key_tag), key_word_block, bad_key_block)

        b.position_at_end(key_word_block)
        key_data = b.load(b.gep(key, [zero32, one32]))
        key_bits = b.load(b.bitcast(key_data, ir.PointerType(i64)))
        b.cbranch(
            b.icmp_signed("==", mode_arg, zero64), val_int_tag_block,
            val_float_block,
        )

        b.position_at_end(val_float_block)
        float_bits = b.bitcast(b.call(self.unbox_float, [val]), i64)
        b.call(self.rawdict_set, [dst_arg, key_bits, float_bits])
        b.branch(step_block)

        b.position_at_end(val_int_tag_block)
        val_tag = b.load(b.gep(val, [zero32, zero32]))
        b.cbranch(self._tag_is_intish(b, val_tag), val_int_block, bad_val_block)

        b.position_at_end(val_int_block)
        val_data = b.load(b.gep(val, [zero32, one32]))
        int_bits = b.load(b.bitcast(val_data, ir.PointerType(i64)))
        b.call(self.rawdict_set, [dst_arg, key_bits, int_bits])
        b.branch(step_block)

        b.position_at_end(step_block)
        b.store(b.add(i_val, one64), idx_ptr)
        b.branch(check_block)

        b.position_at_end(done_block)
        b.ret_void()

        b.position_at_end(bad_tag_block)
        self._alias_panic(b, "TypeError: expected a dict")
        b.position_at_end(bad_key_block)
        self._alias_panic(b, "TypeError: expected an int dict key")
        b.position_at_end(bad_val_block)
        self._alias_panic(b, "TypeError: expected an int value")

        # void rawdict_replace_from_pydict_str(i8* dst, PyObject* src, i64 vmode)
        # dict[str, int] (vmode 0), dict[str, float] (1) and dict[str, str]
        # (2): rawdict_str_clear releases the key copies and empties the
        # table (the str values are dropped the way every clear of a
        # dict[str, str] drops them), then every live entry of the box is
        # set again. pystr_to_rawstr panics on a non-str key or value; a
        # str value is the fresh copy the dict keeps, a key is only
        # passed to rawdict_str_set (which stores a copy of its own) and
        # released here.
        self.rawdict_replace_from_pydict_str = ir.func_(
            self.module,
            ir.FunctionType(ir.VoidType(), [i8p, pyobj_ptr, i64], False),
            'rawdict_replace_from_pydict_str',
        )
        fn = self.rawdict_replace_from_pydict_str
        entry = fn.append_basic_block("entry")
        is_dict_block = fn.append_basic_block("rds_is_dict")
        dict_ok_block = fn.append_basic_block("rds_ok")
        check_block = fn.append_basic_block("rds_check")
        body_block = fn.append_basic_block("rds_body")
        key_str_block = fn.append_basic_block("rds_key")
        val_int_tag_block = fn.append_basic_block("rds_int_tag")
        val_int_block = fn.append_basic_block("rds_int")
        val_kind_block = fn.append_basic_block("rds_kind")
        val_float_block = fn.append_basic_block("rds_float")
        val_str_block = fn.append_basic_block("rds_str")
        free_key_block = fn.append_basic_block("rds_free_key")
        step_block = fn.append_basic_block("rds_step")
        done_block = fn.append_basic_block("rds_done")
        bad_tag_block = fn.append_basic_block("rds_bad_tag")
        bad_val_block = fn.append_basic_block("rds_bad_val")
        b = ir.builder_(entry)
        dst_arg, src_arg, mode_arg = fn.args
        b.cbranch(
            b.icmp_signed("==", src_arg, null_box),
            bad_tag_block, is_dict_block,
        )
        b.position_at_end(is_dict_block)
        box_tag = b.load(b.gep(src_arg, [zero32, zero32]))
        b.cbranch(b.icmp_signed("==", box_tag, tag5), dict_ok_block, bad_tag_block)

        b.position_at_end(dict_ok_block)
        _s, _c, used, _m, _t, entries = self._load_dict_parts(
            b, src_arg, zero32, one32
        )
        entries_typed = b.bitcast(entries, ir.PointerType(dict_entry_type))
        b.call(self.rawdict_str_clear, [dst_arg])
        # the counter is allocated once, in a block on every valid path
        idx_ptr = b.alloca(i64, None, 'rds_i')
        b.store(zero64, idx_ptr)
        b.branch(check_block)

        b.position_at_end(check_block)
        i_val = b.load(idx_ptr)
        b.cbranch(b.icmp_signed("<", i_val, used), body_block, done_block)

        # a deleted entry keeps its slot with a null key
        b.position_at_end(body_block)
        entry_ptr = b.gep(entries_typed, [i_val])
        key = b.load(b.gep(entry_ptr, [zero32, zero32]))
        val = b.load(b.gep(entry_ptr, [zero32, one32]))
        b.cbranch(b.icmp_signed("==", key, null_box), step_block, key_str_block)

        b.position_at_end(key_str_block)
        key_raw = b.call(self.pystr_to_rawstr, [key])
        b.cbranch(
            b.icmp_signed("==", mode_arg, zero64), val_int_tag_block,
            val_kind_block,
        )

        b.position_at_end(val_kind_block)
        b.cbranch(
            b.icmp_signed("==", mode_arg, one64), val_float_block, val_str_block
        )

        b.position_at_end(val_float_block)
        float_bits = b.bitcast(b.call(self.unbox_float, [val]), i64)
        b.call(self.rawdict_str_set, [dst_arg, key_raw, float_bits])
        b.branch(free_key_block)

        b.position_at_end(val_str_block)
        val_raw = b.call(self.pystr_to_rawstr, [val])
        b.call(self.rawdict_str_set, [dst_arg, key_raw, b.ptrtoint(val_raw, i64)])
        b.branch(free_key_block)

        b.position_at_end(val_int_tag_block)
        val_tag = b.load(b.gep(val, [zero32, zero32]))
        b.cbranch(self._tag_is_intish(b, val_tag), val_int_block, bad_val_block)

        b.position_at_end(val_int_block)
        val_data = b.load(b.gep(val, [zero32, one32]))
        int_bits = b.load(b.bitcast(val_data, ir.PointerType(i64)))
        b.call(self.rawdict_str_set, [dst_arg, key_raw, int_bits])
        b.branch(free_key_block)

        b.position_at_end(free_key_block)
        b.call(self.rawstr_free, [key_raw])
        b.branch(step_block)

        b.position_at_end(step_block)
        b.store(b.add(i_val, one64), idx_ptr)
        b.branch(check_block)

        b.position_at_end(done_block)
        b.ret_void()

        b.position_at_end(bad_tag_block)
        self._alias_panic(b, "TypeError: expected a dict")
        b.position_at_end(bad_val_block)
        self._alias_panic(b, "TypeError: expected an int value")

    def _alias_panic(self, b, text):
        """a runtime check of the alias-call copy-backs failed"""
        self._emit_panic(b, self._create_global_string_with_builder(text, b))

    def _emit_rawlist_core(self):
        i64 = ir.IntType(64)
        i8p = ir.PointerType(ir.IntType(8))
        zero64 = ir.const_(i64, 0)
        one64 = ir.const_(i64, 1)

        self.raw_list_struct_type = ir.LiteralStructType([i64, i64, i8p])


        # i8* rawlist_new(i64 elem_size)
        self.rawlist_new = ir.func_(
            self.module, ir.FunctionType(i8p, [i64], False), 'rawlist_new'
        )
        builder = ir.builder_(self.rawlist_new.append_basic_block("entry"))
        (elem_size,) = self.rawlist_new.args
        struct_ptr = builder.call(self.malloc, [ir.const_(i64, 24)])
        struct_ptr = builder.bitcast(
            struct_ptr, ir.PointerType(self.raw_list_struct_type)
        )
        initial = builder.call(
            self.malloc, [builder.mul(elem_size, ir.const_(i64, 4))]
        )
        builder.store(ir.const_(i64, 0), _struct_gep(builder, struct_ptr, 0))
        builder.store(ir.const_(i64, 4), _struct_gep(builder, struct_ptr, 1))
        builder.store(initial, _struct_gep(builder, struct_ptr, 2))
        builder.ret(builder.bitcast(struct_ptr, i8p))

        # i64 rawlist_push(i8* list, <elem-width * elem_value>) -> new length
        # Element passed BY VALUE; call sites use the i64 flavor (double
        # values are bitcast - both are 8 bytes). One capacity check per
        # call, in-place element store, no temporary buffers.
        self.rawlist_push = ir.func_(
            self.module,
            ir.FunctionType(i64, [i8p, i64], False), 'rawlist_push',

        )
        entry = self.rawlist_push.append_basic_block("entry")
        grow_block = self.rawlist_push.append_basic_block("grow")
        copy_block = self.rawlist_push.append_basic_block("grow_copy")
        do_push = self.rawlist_push.append_basic_block("do_push")
        builder = ir.builder_(entry)
        list_arg, elem_arg = self.rawlist_push.args
        struct_ptr = builder.bitcast(
            list_arg, ir.PointerType(self.raw_list_struct_type)
        )
        length = builder.load(_struct_gep(builder, struct_ptr, 0))
        capacity = builder.load(_struct_gep(builder, struct_ptr, 1))
        needs_grow = builder.icmp_signed("==", length, capacity)
        builder.cbranch(needs_grow, grow_block, do_push)

        builder.position_at_end(grow_block)
        # capacity doubles; entries are fixed 8 bytes
        new_capacity = builder.mul(capacity, ir.const_(i64, 2))
        fresh = builder.call(
            self.malloc,
            [builder.mul(new_capacity, ir.const_(i64, 8))],
        )
        has_old = builder.icmp_signed(">", length, zero64)
        builder.cbranch(has_old, copy_block, do_push)

        builder.position_at_end(copy_block)
        old_items = builder.load(_struct_gep(builder, struct_ptr, 2))
        builder.call(
            self.memcpy,
            [
                fresh,
                old_items,
                builder.mul(length, ir.const_(i64, 8)),
                ir.const_(ir.IntType(1), 0),
            ],
        )
        builder.store(new_capacity, _struct_gep(builder, struct_ptr, 1))
        builder.store(fresh, _struct_gep(builder, struct_ptr, 2))
        builder.branch(do_push)

        builder.position_at_end(do_push)
        items = builder.load(_struct_gep(builder, struct_ptr, 2))
        length_now = builder.load(_struct_gep(builder, struct_ptr, 0))
        items_i64 = builder.bitcast(items, ir.PointerType(i64))
        slot = builder.gep(items_i64, [length_now])
        builder.store(elem_arg, slot)
        new_length = builder.add(length_now, one64)
        builder.store(new_length, _struct_gep(builder, struct_ptr, 0))
        builder.ret(new_length)

        # i64 rawlist_pop(i8* list) - remove and return the last element
        self.rawlist_pop = ir.func_(
            self.module, ir.FunctionType(i64, [i8p], False), 'rawlist_pop'
        )
        entry = self.rawlist_pop.append_basic_block("entry")
        empty_block = self.rawlist_pop.append_basic_block("pop_empty")
        ok_block = self.rawlist_pop.append_basic_block("pop_ok")
        builder = ir.builder_(entry)
        struct_ptr = builder.bitcast(
            self.rawlist_pop.args[0], ir.PointerType(self.raw_list_struct_type)
        )
        length = builder.load(_struct_gep(builder, struct_ptr, 0))
        is_empty = builder.icmp_signed("==", length, zero64)
        builder.cbranch(is_empty, empty_block, ok_block)

        builder.position_at_end(empty_block)
        msg = self._create_global_string_with_builder(
            "IndexError: pop from empty list", builder
        )
        self._emit_panic(builder, msg)

        builder.position_at_end(ok_block)
        items = builder.load(_struct_gep(builder, struct_ptr, 2))
        last_index = builder.sub(length, one64)
        items_i64 = builder.bitcast(items, ir.PointerType(i64))
        slot = builder.gep(items_i64, [last_index])
        value = builder.load(slot)
        # pop removes ONE element: the length decrements by 1 (the
        # old store of zero64 wiped the WHOLE list - l.pop() emptied
        # it instead of removing the last element)
        builder.store(
            builder.sub(length, one64), _struct_gep(builder, struct_ptr, 0)
        )
        builder.ret(value)

        # PyObject* rawlist_to_pylist(i8* list, i64 length)
        # box every element for the dynamic boundary
        self.rawlist_to_pylist = ir.func_(
            self.module,
            ir.FunctionType(ir.PointerType(self.pyobj.pyobj_type), [i8p, i64], False), 'rawlist_to_pylist',

        )
        entry = self.rawlist_to_pylist.append_basic_block("entry")
        loop_check = self.rawlist_to_pylist.append_basic_block("cvt_check")
        loop_body = self.rawlist_to_pylist.append_basic_block("cvt_body")
        loop_done = self.rawlist_to_pylist.append_basic_block("cvt_done")
        builder = ir.builder_(entry)
        list_arg, length_arg = self.rawlist_to_pylist.args
        src_struct = builder.bitcast(
            list_arg, ir.PointerType(self.raw_list_struct_type)
        )
        items = builder.load(_struct_gep(builder, src_struct, 2))
        result = builder.call(self.create_list, [])
        idx_ptr = builder.alloca(i64, None, 'cvt_i')
        builder.store(zero64, idx_ptr)
        builder.branch(loop_check)

        builder.position_at_end(loop_check)
        i_val = builder.load(idx_ptr)
        more = builder.icmp_signed("<", i_val, length_arg)
        builder.cbranch(more, loop_body, loop_done)

        builder.position_at_end(loop_body)
        # elements are 8 bytes: gep over i64*, not the i8* byte pointer
        items_i64 = builder.bitcast(items, ir.PointerType(i64))
        elem_bits = builder.load(builder.gep(items_i64, [i_val]))
        boxed = builder.call(self.create_int, [elem_bits])
        builder.call(self.list_append, [result, boxed])
        builder.store(builder.add(i_val, one64), idx_ptr)
        builder.branch(loop_check)

        builder.position_at_end(loop_done)
        builder.ret(result)

        # PyObject* rawlist_to_pylist_f64(i8* list, i64 length) - same
        # walk, but elements are f64 bit patterns boxed as floats
        self.rawlist_to_pylist_f64 = ir.func_(
            self.module,
            ir.FunctionType(ir.PointerType(self.pyobj.pyobj_type), [i8p, i64], False), 'rawlist_to_pylist_f64',

        )
        entry = self.rawlist_to_pylist_f64.append_basic_block("entry")
        loop_check = self.rawlist_to_pylist_f64.append_basic_block("cvt_check")
        loop_body = self.rawlist_to_pylist_f64.append_basic_block("cvt_body")
        loop_done = self.rawlist_to_pylist_f64.append_basic_block("cvt_done")
        builder = ir.builder_(entry)
        list_arg, length_arg = self.rawlist_to_pylist_f64.args
        src_struct = builder.bitcast(
            list_arg, ir.PointerType(self.raw_list_struct_type)
        )
        items = builder.load(_struct_gep(builder, src_struct, 2))
        result = builder.call(self.create_list, [])
        idx_ptr = builder.alloca(i64, None, 'cvt_i')
        builder.store(zero64, idx_ptr)
        builder.branch(loop_check)

        builder.position_at_end(loop_check)
        i_val = builder.load(idx_ptr)
        more = builder.icmp_signed("<", i_val, length_arg)
        builder.cbranch(more, loop_body, loop_done)

        builder.position_at_end(loop_body)
        items_i64 = builder.bitcast(items, ir.PointerType(i64))
        elem_bits = builder.load(builder.gep(items_i64, [i_val]))
        boxed = builder.call(
            self.create_float,
            [builder.bitcast(elem_bits, ir.DoubleType())],
        )
        builder.call(self.list_append, [result, boxed])
        builder.store(builder.add(i_val, one64), idx_ptr)
        builder.branch(loop_check)

        builder.position_at_end(loop_done)
        builder.ret(result)

        pyobj_ptr = ir.PointerType(self.pyobj.pyobj_type)
        zero32b = ir.const_(ir.IntType(32), 0)
        one32b = ir.const_(ir.IntType(32), 1)

        # i8* pylist_to_rawlist(PyObject* list) - unbox each element into
        # a fresh raw array: an int's value; an instance box rides as the
        # pointer word (list[Class] shares this list[int] representation).
        # The box must BE a list and every element an int, a bool or an
        # instance: each tag is validated before its payload is read, in
        # the shape of unbox_int (a null box and a wrong tag take the
        # same error block). Both reads used to be unchecked: a value of
        # another kind bound to a list[int] slot (a loop element, a dict
        # literal, a tuple) was read as a list struct - an int box as a
        # bogus pointer, a tuple (1, "a") printed as [1, 1], the "a"
        # being read as its own length
        self.pylist_to_rawlist = ir.func_(
            self.module, ir.FunctionType(i8p, [pyobj_ptr], False), 'pylist_to_rawlist'
        )
        entry = self.pylist_to_rawlist.append_basic_block("entry")
        is_list_block = self.pylist_to_rawlist.append_basic_block("p2r_is_list")
        list_ok_block = self.pylist_to_rawlist.append_basic_block("p2r_ok")
        loop_check = self.pylist_to_rawlist.append_basic_block("p2r_check")
        loop_body = self.pylist_to_rawlist.append_basic_block("p2r_body")
        elem_tag_block = self.pylist_to_rawlist.append_basic_block("p2r_tag")
        elem_word_block = self.pylist_to_rawlist.append_basic_block("p2r_word")
        loop_done = self.pylist_to_rawlist.append_basic_block("p2r_done")
        bad_elem_block = self.pylist_to_rawlist.append_basic_block("p2r_bad_elem")
        bad_tag_block = self.pylist_to_rawlist.append_basic_block("p2r_bad_tag")
        builder = ir.builder_(entry)
        (list_arg,) = self.pylist_to_rawlist.args
        null_box = ir.const_(pyobj_ptr, None)
        builder.cbranch(
            builder.icmp_signed("==", list_arg, null_box),
            bad_tag_block, is_list_block,
        )
        builder.position_at_end(is_list_block)
        box_tag = builder.load(builder.gep(list_arg, [zero32b, zero32b]))
        builder.cbranch(
            builder.icmp_signed("==", box_tag, ir.const_(ir.IntType(32), 4)),
            list_ok_block, bad_tag_block,
        )

        builder.position_at_end(list_ok_block)
        # the list struct lives behind the PyObject's data field
        struct_ptr = builder.bitcast(
            builder.load(builder.gep(list_arg, [zero32b, one32b])),
            ir.PointerType(self.list_struct_type),
        )
        length = builder.load(_struct_gep(builder, struct_ptr, 0))
        items = builder.load(_struct_gep(builder, struct_ptr, 2))
        raw = builder.call(self.rawlist_new, [ir.const_(i64, 8)])
        idx_ptr = builder.alloca(i64, None, 'p2r_i')
        builder.store(zero64, idx_ptr)
        builder.branch(loop_check)

        builder.position_at_end(loop_check)
        i_val = builder.load(idx_ptr)
        more = builder.icmp_signed("<", i_val, length)
        builder.cbranch(more, loop_body, loop_done)

        builder.position_at_end(loop_body)
        elem = builder.load(builder.gep(items, [i_val]))
        builder.cbranch(
            builder.icmp_signed("==", elem, null_box),
            bad_elem_block, elem_tag_block,
        )

        builder.position_at_end(elem_tag_block)
        elem_tag = builder.load(
            builder.gep(elem, [zero32b, zero32b])
        )
        elem_data = builder.load(
            builder.gep(elem, [zero32b, one32b])
        )
        # an element is an int (0), a bool (3) or an instance (6): what
        # unbox_int accepts, plus the instance word
        elem_is_int = builder.icmp_signed("==", elem_tag, zero32b)
        elem_is_bool = builder.icmp_signed(
            "==", elem_tag, ir.const_(ir.IntType(32), 3)
        )
        elem_is_inst = builder.icmp_signed(
            "==", elem_tag, ir.const_(ir.IntType(32), 6)
        )
        builder.cbranch(
            builder.or_(
                builder.or_(elem_is_int, elem_is_bool), elem_is_inst
            ),
            elem_word_block, bad_elem_block,
        )

        builder.position_at_end(elem_word_block)
        # An instance box (tag 6) wraps a {class_id, instance} cell: its
        # word is the instance pointer, field 1. The plain load took
        # field 0 - the class id - for the word, and the callee then read
        # a record through it (a list[JValue] parameter built from
        # [JValue(..)] handed emit_stmt the class id 1 as its node: fault
        # at 0x21, the id plus the .s offset). The address is chosen
        # BEFORE the load: an int's payload cell is 8 bytes.
        word_slot = builder.select(
            builder.icmp_signed(
                "==", elem_tag, ir.const_(ir.IntType(32), 6)
            ),
            builder.bitcast(
                builder.gep(
                    builder.bitcast(
                        elem_data,
                        ir.PointerType(ir.LiteralStructType([i64, i8p])),
                    ),
                    [zero32b, one32b],
                ),
                ir.PointerType(i64),
            ),
            builder.bitcast(elem_data, ir.PointerType(i64)),
        )
        elem_i64 = builder.load(word_slot)
        builder.call(self.rawlist_push, [raw, elem_i64])
        builder.store(builder.add(i_val, one64), idx_ptr)
        builder.branch(loop_check)

        builder.position_at_end(loop_done)
        builder.ret(raw)

        builder.position_at_end(bad_elem_block)
        msg = self._create_global_string_with_builder(
            "TypeError: expected an int value", builder
        )
        self._emit_panic(builder, msg)

        builder.position_at_end(bad_tag_block)
        msg = self._create_global_string_with_builder(
            "TypeError: expected a list", builder
        )
        self._emit_panic(builder, msg)

        # i8* pylist_to_rawlist_f64(PyObject* list) - unbox each float
        # element into a fresh raw array (doubles stored as bits). The
        # same two tag validations as pylist_to_rawlist (the box must be
        # a list; an element that is not a number panics), and an int or
        # bool element widens like unbox_float does - it used to be read
        # as a double off its int payload (a 9 appended by a dynamic
        # callee printed as 4.4e-323)
        self.pylist_to_rawlist_f64 = ir.func_(
            self.module, ir.FunctionType(i8p, [pyobj_ptr], False), 'pylist_to_rawlist_f64'
        )
        entry_f = self.pylist_to_rawlist_f64.append_basic_block("entry")
        is_list_f = self.pylist_to_rawlist_f64.append_basic_block("p2rf_is_list")
        list_ok_f = self.pylist_to_rawlist_f64.append_basic_block("p2rf_ok")
        check_f = self.pylist_to_rawlist_f64.append_basic_block("p2rf_check")
        body_f = self.pylist_to_rawlist_f64.append_basic_block("p2rf_body")
        tag_f = self.pylist_to_rawlist_f64.append_basic_block("p2rf_tag")
        int_chk_f = self.pylist_to_rawlist_f64.append_basic_block("p2rf_int_chk")
        load_f = self.pylist_to_rawlist_f64.append_basic_block("p2rf_load")
        from_int_f = self.pylist_to_rawlist_f64.append_basic_block("p2rf_from_int")
        push_f = self.pylist_to_rawlist_f64.append_basic_block("p2rf_push")
        done_f = self.pylist_to_rawlist_f64.append_basic_block("p2rf_done")
        bad_elem_f = self.pylist_to_rawlist_f64.append_basic_block("p2rf_bad_elem")
        bad_tag_f = self.pylist_to_rawlist_f64.append_basic_block("p2rf_bad_tag")
        builder = ir.builder_(entry_f)
        (list_arg_f,) = self.pylist_to_rawlist_f64.args
        null_box_f = ir.const_(pyobj_ptr, None)
        builder.cbranch(
            builder.icmp_signed("==", list_arg_f, null_box_f),
            bad_tag_f, is_list_f,
        )
        builder.position_at_end(is_list_f)
        box_tag_f = builder.load(builder.gep(list_arg_f, [zero32b, zero32b]))
        builder.cbranch(
            builder.icmp_signed("==", box_tag_f, ir.const_(ir.IntType(32), 4)),
            list_ok_f, bad_tag_f,
        )

        builder.position_at_end(list_ok_f)
        struct_ptr_f = builder.bitcast(
            builder.load(builder.gep(list_arg_f, [zero32b, one32b])),
            ir.PointerType(self.list_struct_type),
        )
        length_f = builder.load(_struct_gep(builder, struct_ptr_f, 0))
        items_f = builder.load(_struct_gep(builder, struct_ptr_f, 2))
        raw_f = builder.call(self.rawlist_new, [ir.const_(i64, 8)])
        idx_f = builder.alloca(i64, None, 'p2rf_i')
        builder.store(zero64, idx_f)
        builder.branch(check_f)
        builder.position_at_end(check_f)
        i_f = builder.load(idx_f)
        more_f = builder.icmp_signed("<", i_f, length_f)
        builder.cbranch(more_f, body_f, done_f)
        builder.position_at_end(body_f)
        elem_f = builder.load(builder.gep(items_f, [i_f]))
        builder.cbranch(
            builder.icmp_signed("==", elem_f, null_box_f), bad_elem_f, tag_f
        )

        builder.position_at_end(tag_f)
        elem_tag_f = builder.load(builder.gep(elem_f, [zero32b, zero32b]))
        is_flt = builder.icmp_signed("==", elem_tag_f, one32b)
        builder.cbranch(is_flt, load_f, int_chk_f)

        builder.position_at_end(int_chk_f)
        is_int = builder.icmp_signed("==", elem_tag_f, zero32b)
        is_bool = builder.icmp_signed(
            "==", elem_tag_f, ir.const_(ir.IntType(32), 3)
        )
        builder.cbranch(builder.or_(is_int, is_bool), from_int_f, bad_elem_f)

        builder.position_at_end(load_f)
        data_f = builder.load(builder.gep(elem_f, [zero32b, one32b]))
        dbl_f = builder.load(builder.bitcast(data_f, ir.PointerType(ir.DoubleType())))
        bits_f = builder.bitcast(dbl_f, i64)
        builder.branch(push_f)

        builder.position_at_end(from_int_f)
        data_w = builder.load(builder.gep(elem_f, [zero32b, one32b]))
        int_w = builder.load(
            builder.bitcast(data_w, ir.PointerType(i64))
        )
        bits_w = builder.bitcast(
            builder.sitofp(int_w, ir.DoubleType()), i64
        )
        builder.branch(push_f)

        builder.position_at_end(push_f)
        elem_bits = builder.phi(i64)
        elem_bits.add_incoming(bits_f, load_f)
        elem_bits.add_incoming(bits_w, from_int_f)
        builder.call(self.rawlist_push, [raw_f, elem_bits])
        builder.store(builder.add(i_f, one64), idx_f)
        builder.branch(check_f)
        builder.position_at_end(done_f)
        builder.ret(raw_f)

        builder.position_at_end(bad_elem_f)
        msg = self._create_global_string_with_builder(
            "TypeError: expected a float value", builder
        )
        self._emit_panic(builder, msg)

        builder.position_at_end(bad_tag_f)
        msg = self._create_global_string_with_builder(
            "TypeError: expected a list", builder
        )
        self._emit_panic(builder, msg)

        # i64 rawlist_len(i8* list)
        self.rawlist_len = ir.func_(
            self.module, ir.FunctionType(i64, [i8p], False), 'rawlist_len'
        )
        builder = ir.builder_(self.rawlist_len.append_basic_block("entry"))
        struct_ptr = builder.bitcast(
            self.rawlist_len.args[0], ir.PointerType(self.raw_list_struct_type)
        )
        builder.ret(builder.load(_struct_gep(builder, struct_ptr, 0)))

    def _emit_rawdict_core(self):
        i32 = ir.IntType(32)
        i64 = ir.IntType(64)
        i8p = ir.PointerType(ir.IntType(8))
        zero32 = ir.const_(i32, 0)
        zero64 = ir.const_(i64, 0)
        one64 = ir.const_(i64, 1)


        # ---- raw dicts: dict[int, int] / dict[int, float] ----
        # {i64 count, i64 filled, i64 entries_cap, i64 mask,
        #  i64* index_table, i64* keys, i64* values}
        # Open addressing with linear probing on machine words; index
        # slots hold entry_index+1 and 0 means empty. Entries are
        # append-only (no deletion in this first cut), so tombstones
        # never exist and the first empty slot ends every probe.
        self.raw_dict_struct_type = ir.LiteralStructType(
            [
                i64,
                i64,
                i64,
                i64,
                ir.PointerType(i64),
                ir.PointerType(i64),
                ir.PointerType(i64),
            ]
        )


        self._key_error_msg = self._panic_string("KeyError: key not found")

        self._str_index_error_msg = self._panic_string(
            "IndexError: string index out of range"
        )

        # i64 rawdict_int_entry_of(i8* d, i64 key) - entry-array index
        # of a live key, -1 when absent. A deleted int entry keeps its
        # stale key (0 is a valid key, so there is no null marker): the
        # entry is live exactly when the table still maps its key back
        # to that same index.
        self._entry_of_missing = ir.const_(i64, -1)
        self.rawdict_int_entry_of = self._emit_rawdict_probe(
            "rawdict_int_entry_of", i64, [i8p, i64],
            lambda b, func, entry_index, _slot, _table: b.ret(entry_index),
            lambda b, func: b.ret(self._entry_of_missing),
        )

        # void rawdict_reindex(i8* d, i64 new_size)
        # Rebuilds the index table at new_size and compacts the entries
        # arrays. Entries are walked in entry order (insertion order,
        # since inserts append) so compaction keeps it: live entries are
        # copied to fresh keys/values arrays, dead (deleted) entries are
        # dropped, and filled is reset to the live count. The old table
        # stays installed until the walk is over - liveness is asked of
        # it through rawdict_int_entry_of.
        self.rawdict_reindex = ir.func_(
            self.module,
            ir.FunctionType(ir.VoidType(), [i8p, i64], False), 'rawdict_reindex',

        )
        entry = self.rawdict_reindex.append_basic_block("entry")
        scan_cond = self.rawdict_reindex.append_basic_block("scan_cond")
        scan_body = self.rawdict_reindex.append_basic_block("scan_body")
        place_start = self.rawdict_reindex.append_basic_block("place_start")
        place_probe = self.rawdict_reindex.append_basic_block("place_probe")
        place_store = self.rawdict_reindex.append_basic_block("place_store")
        place_step = self.rawdict_reindex.append_basic_block("place_step")
        scan_step = self.rawdict_reindex.append_basic_block("scan_step")
        scan_done = self.rawdict_reindex.append_basic_block("scan_done")
        builder = ir.builder_(entry)
        dict_arg, new_size_arg = self.rawdict_reindex.args
        struct_ptr = builder.bitcast(dict_arg, ir.PointerType(self.raw_dict_struct_type))
        old_table = builder.load(_struct_gep(builder, struct_ptr, 4))
        old_keys = builder.load(_struct_gep(builder, struct_ptr, 5))
        old_vals = builder.load(_struct_gep(builder, struct_ptr, 6))
        old_filled = builder.load(_struct_gep(builder, struct_ptr, 1))
        entries_cap = builder.load(_struct_gep(builder, struct_ptr, 2))
        new_mask = builder.sub(new_size_arg, one64)
        fresh_table = builder.bitcast(
            builder.call(self.calloc, [new_size_arg, ir.const_(i64, 8)]),
            ir.PointerType(i64),
        )
        cap_bytes = builder.mul(entries_cap, ir.const_(i64, 8))
        fresh_keys = builder.bitcast(
            builder.call(self.malloc, [cap_bytes]), ir.PointerType(i64)
        )
        fresh_vals = builder.bitcast(
            builder.call(self.malloc, [cap_bytes]), ir.PointerType(i64)
        )
        idx_ptr = builder.alloca(i64, None, 're_i')
        live_ptr = builder.alloca(i64, None, 're_live')
        slot_ptr = builder.alloca(i64, None, 're_slot')
        builder.store(zero64, idx_ptr)
        builder.store(zero64, live_ptr)
        builder.branch(scan_cond)

        builder.position_at_end(scan_cond)
        idx = builder.load(idx_ptr)
        more = builder.icmp_signed("<", idx, old_filled)
        builder.cbranch(more, scan_body, scan_done)

        builder.position_at_end(scan_body)
        key_val = builder.load(builder.gep(old_keys, [idx]))
        found_at = builder.call(self.rawdict_int_entry_of, [dict_arg, key_val])
        is_live = builder.icmp_signed("==", found_at, idx)
        builder.cbranch(is_live, place_start, scan_step)

        builder.position_at_end(place_start)
        val_val = builder.load(builder.gep(old_vals, [idx]))
        live = builder.load(live_ptr)
        builder.store(key_val, builder.gep(fresh_keys, [live]))
        builder.store(val_val, builder.gep(fresh_vals, [live]))
        builder.store(builder.and_(key_val, new_mask), slot_ptr)
        builder.branch(place_probe)

        builder.position_at_end(place_probe)
        slot_now = builder.load(slot_ptr)
        taken = builder.load(builder.gep(fresh_table, [slot_now]))
        is_taken = builder.icmp_signed("!=", taken, zero64)
        builder.cbranch(is_taken, place_step, place_store)

        builder.position_at_end(place_store)
        builder.store(
            builder.add(live, one64), builder.gep(fresh_table, [slot_now])
        )
        builder.store(builder.add(live, one64), live_ptr)
        builder.branch(scan_step)

        builder.position_at_end(place_step)
        stepped = builder.and_(builder.add(slot_now, one64), new_mask)
        builder.store(stepped, slot_ptr)
        builder.branch(place_probe)

        builder.position_at_end(scan_step)
        builder.store(builder.add(idx, one64), idx_ptr)
        builder.branch(scan_cond)

        builder.position_at_end(scan_done)
        builder.store(new_mask, _struct_gep(builder, struct_ptr, 3))
        builder.store(fresh_table, _struct_gep(builder, struct_ptr, 4))
        builder.store(fresh_keys, _struct_gep(builder, struct_ptr, 5))
        builder.store(fresh_vals, _struct_gep(builder, struct_ptr, 6))
        builder.store(builder.load(live_ptr), _struct_gep(builder, struct_ptr, 1))
        builder.call(self.free, [builder.bitcast(old_table, i8p)])
        builder.call(self.free, [builder.bitcast(old_keys, i8p)])
        builder.call(self.free, [builder.bitcast(old_vals, i8p)])
        builder.ret_void()

        # i8* rawdict_new()
        self.rawdict_new = ir.func_(
            self.module, ir.FunctionType(i8p, [], False), 'rawdict_new'
        )
        builder = ir.builder_(self.rawdict_new.append_basic_block("entry"))
        struct_ptr = builder.bitcast(
            builder.call(self.malloc, [ir.const_(i64, 56)]),
            ir.PointerType(self.raw_dict_struct_type),
        )
        builder.store(ir.const_(i64, 0), _struct_gep(builder, struct_ptr, 0))
        builder.store(ir.const_(i64, 0), _struct_gep(builder, struct_ptr, 1))
        builder.store(ir.const_(i64, 8), _struct_gep(builder, struct_ptr, 2))
        builder.store(ir.const_(i64, 7), _struct_gep(builder, struct_ptr, 3))
        builder.store(
            builder.bitcast(
                builder.call(
                    self.calloc, [ir.const_(i64, 8), ir.const_(i64, 8)]
                ),
                ir.PointerType(i64),
            ),
            _struct_gep(builder, struct_ptr, 4),
        )
        builder.store(
            builder.bitcast(
                builder.call(self.malloc, [ir.const_(i64, 64)]),
                ir.PointerType(i64),
            ),
            _struct_gep(builder, struct_ptr, 5),
        )
        builder.store(
            builder.bitcast(
                builder.call(self.malloc, [ir.const_(i64, 64)]),
                ir.PointerType(i64),
            ),
            _struct_gep(builder, struct_ptr, 6),
        )
        builder.ret(builder.bitcast(struct_ptr, i8p))

        # void rawdict_set(i8* d, i64 key, i64 value_bits)
        self.rawdict_set = ir.func_(
            self.module,
            ir.FunctionType(ir.VoidType(), [i8p, i64, i64], False), 'rawdict_set',

        )
        entry = self.rawdict_set.append_basic_block("entry")
        rehash_block = self.rawdict_set.append_basic_block("rehash")
        size_check = self.rawdict_set.append_basic_block("size_check")
        size_grow = self.rawdict_set.append_basic_block("size_grow")
        size_done = self.rawdict_set.append_basic_block("size_done")
        start_block = self.rawdict_set.append_basic_block("probe_start")
        probe_test = self.rawdict_set.append_basic_block("probe_test")
        tomb_or_match = self.rawdict_set.append_basic_block("probe_tomb")
        tomb_note = self.rawdict_set.append_basic_block("tomb_note")
        tomb_store = self.rawdict_set.append_basic_block("tomb_store")
        match_check = self.rawdict_set.append_basic_block("probe_match")
        overwrite = self.rawdict_set.append_basic_block("overwrite")
        probe_step = self.rawdict_set.append_basic_block("probe_step")
        insert_check = self.rawdict_set.append_basic_block("insert_check")
        insert = self.rawdict_set.append_basic_block("insert")
        grow_block = self.rawdict_set.append_basic_block("grow")
        do_insert = self.rawdict_set.append_basic_block("do_insert")
        builder = ir.builder_(entry)
        dict_arg, key_arg, val_arg = self.rawdict_set.args
        struct_ptr = builder.bitcast(dict_arg, ir.PointerType(self.raw_dict_struct_type))
        slot_ptr = builder.alloca(i64, None, 'rd_slot')
        tomb_ptr = builder.alloca(i64, None, 'rd_tomb')
        size_ptr = builder.alloca(i64, None, 'rd_size')
        builder.branch(start_block)

        # Resize to the smallest power of two (>= 8) that keeps the live
        # count under the 2/3 load factor. Compaction in reindex drops
        # tombstones, so churn without growth does not grow the table.
        builder.position_at_end(rehash_block)
        live_count = builder.load(_struct_gep(builder, struct_ptr, 0))
        builder.store(ir.const_(i64, 8), size_ptr)
        builder.branch(size_check)

        builder.position_at_end(size_check)
        size_now = builder.load(size_ptr)
        need_more = builder.icmp_signed(
            ">",
            builder.mul(builder.add(live_count, one64), ir.const_(i64, 3)),
            builder.mul(size_now, ir.const_(i64, 2)),
        )
        builder.cbranch(need_more, size_grow, size_done)

        builder.position_at_end(size_grow)
        builder.store(builder.mul(size_now, ir.const_(i64, 2)), size_ptr)
        builder.branch(size_check)

        builder.position_at_end(size_done)
        builder.call(self.rawdict_reindex, [dict_arg, builder.load(size_ptr)])
        builder.branch(start_block)

        builder.position_at_end(start_block)
        builder.store(ir.const_(i64, -1), tomb_ptr)
        mask_now = builder.load(_struct_gep(builder, struct_ptr, 3))
        builder.store(builder.and_(key_arg, mask_now), slot_ptr)
        builder.branch(probe_test)

        builder.position_at_end(probe_test)
        table_now = builder.load(_struct_gep(builder, struct_ptr, 4))
        slot_now = builder.load(slot_ptr)
        slot_entry = builder.load(builder.gep(table_now, [slot_now]))
        is_empty = builder.icmp_signed("==", slot_entry, zero64)
        builder.cbranch(is_empty, insert_check, tomb_or_match)

        builder.position_at_end(tomb_or_match)
        is_tomb = builder.icmp_signed("==", slot_entry, ir.const_(i64, -1))
        builder.cbranch(is_tomb, tomb_note, match_check)

        builder.position_at_end(tomb_note)
        tomb_seen = builder.load(tomb_ptr)
        none_yet = builder.icmp_signed("==", tomb_seen, ir.const_(i64, -1))
        builder.cbranch(none_yet, tomb_store, probe_step)

        builder.position_at_end(tomb_store)
        builder.store(slot_now, tomb_ptr)
        builder.branch(probe_step)

        builder.position_at_end(match_check)
        entry_index = builder.sub(slot_entry, one64)
        keys_now = builder.load(_struct_gep(builder, struct_ptr, 5))
        stored_key = builder.load(builder.gep(keys_now, [entry_index]))
        is_match = builder.icmp_signed("==", stored_key, key_arg)
        builder.cbranch(is_match, overwrite, probe_step)

        builder.position_at_end(overwrite)
        vals_now = builder.load(_struct_gep(builder, struct_ptr, 6))
        builder.store(val_arg, builder.gep(vals_now, [entry_index]))
        builder.ret_void()

        builder.position_at_end(probe_step)
        mask_step = builder.load(_struct_gep(builder, struct_ptr, 3))
        builder.store(
            builder.and_(builder.add(slot_now, one64), mask_step), slot_ptr
        )
        builder.branch(probe_test)

        # The load check sits on the insert path only: an overwrite never
        # reindexes, so the entry array keeps its identity and its
        # indices across value stores (a for-loop walking the entries
        # relies on exactly that).
        builder.position_at_end(insert_check)
        filled_chk = builder.load(_struct_gep(builder, struct_ptr, 1))
        mask_chk = builder.load(_struct_gep(builder, struct_ptr, 3))
        load_would_exceed = builder.icmp_signed(
            ">",
            builder.mul(builder.add(filled_chk, one64), ir.const_(i64, 3)),
            builder.mul(builder.add(mask_chk, one64), ir.const_(i64, 2)),
        )
        builder.cbranch(load_would_exceed, rehash_block, insert)

        builder.position_at_end(insert)
        # reuse the first tombstone slot seen while probing, if any
        tomb_seen = builder.load(tomb_ptr)
        has_tomb = builder.icmp_signed("!=", tomb_seen, ir.const_(i64, -1))
        target_slot = builder.select(has_tomb, tomb_seen, builder.load(slot_ptr))
        builder.store(target_slot, slot_ptr)
        filled_now = builder.load(_struct_gep(builder, struct_ptr, 1))
        entries_cap = builder.load(_struct_gep(builder, struct_ptr, 2))
        needs_room = builder.icmp_signed("==", filled_now, entries_cap)
        builder.cbranch(needs_room, grow_block, do_insert)

        builder.position_at_end(grow_block)
        new_cap = builder.mul(entries_cap, ir.const_(i64, 2))
        byte_room = builder.mul(new_cap, ir.const_(i64, 8))
        old_keys = builder.load(_struct_gep(builder, struct_ptr, 5))
        old_vals = builder.load(_struct_gep(builder, struct_ptr, 6))
        fresh_keys = builder.bitcast(
            builder.call(self.malloc, [byte_room]), ir.PointerType(i64)
        )
        fresh_vals = builder.bitcast(
            builder.call(self.malloc, [byte_room]), ir.PointerType(i64)
        )
        copy_bytes = builder.mul(filled_now, ir.const_(i64, 8))
        builder.call(
            self.memcpy,
            [
                builder.bitcast(fresh_keys, i8p),
                builder.bitcast(old_keys, i8p),
                copy_bytes,
                ir.const_(ir.IntType(1), 0),
            ],
        )
        builder.call(
            self.memcpy,
            [
                builder.bitcast(fresh_vals, i8p),
                builder.bitcast(old_vals, i8p),
                copy_bytes,
                ir.const_(ir.IntType(1), 0),
            ],
        )
        builder.store(new_cap, _struct_gep(builder, struct_ptr, 2))
        builder.store(fresh_keys, _struct_gep(builder, struct_ptr, 5))
        builder.store(fresh_vals, _struct_gep(builder, struct_ptr, 6))
        builder.call(self.free, [builder.bitcast(old_keys, i8p)])
        builder.call(self.free, [builder.bitcast(old_vals, i8p)])
        builder.branch(do_insert)

        builder.position_at_end(do_insert)
        slot_free = builder.load(slot_ptr)
        keys_final = builder.load(_struct_gep(builder, struct_ptr, 5))
        vals_final = builder.load(_struct_gep(builder, struct_ptr, 6))
        builder.store(key_arg, builder.gep(keys_final, [filled_now]))
        builder.store(val_arg, builder.gep(vals_final, [filled_now]))
        table_final = builder.load(_struct_gep(builder, struct_ptr, 4))
        builder.store(
            builder.add(filled_now, one64), builder.gep(table_final, [slot_free])
        )
        builder.store(builder.add(filled_now, one64), _struct_gep(builder, struct_ptr, 1))
        count = builder.load(_struct_gep(builder, struct_ptr, 0))
        builder.store(builder.add(count, one64), _struct_gep(builder, struct_ptr, 0))
        builder.ret_void()

        # i64 rawdict_get(i8* d, i64 key) - panics KeyError when missing
        self.rawdict_get = ir.func_(
            self.module, ir.FunctionType(i64, [i8p, i64], False), 'rawdict_get'
        )
        entry = self.rawdict_get.append_basic_block("entry")
        probe_test = self.rawdict_get.append_basic_block("probe_test")
        tomb_or_match = self.rawdict_get.append_basic_block("probe_tomb")
        match_check = self.rawdict_get.append_basic_block("probe_match")
        found = self.rawdict_get.append_basic_block("found")
        probe_step = self.rawdict_get.append_basic_block("probe_step")
        missing = self.rawdict_get.append_basic_block("key_error")
        builder = ir.builder_(entry)
        dict_arg, key_arg = self.rawdict_get.args
        struct_ptr = builder.bitcast(dict_arg, ir.PointerType(self.raw_dict_struct_type))
        mask = builder.load(_struct_gep(builder, struct_ptr, 3))
        slot_ptr = builder.alloca(i64, None, 'rdg_slot')
        builder.store(builder.and_(key_arg, mask), slot_ptr)
        builder.branch(probe_test)

        builder.position_at_end(probe_test)
        table_now = builder.load(_struct_gep(builder, struct_ptr, 4))
        slot_now = builder.load(slot_ptr)
        slot_entry = builder.load(builder.gep(table_now, [slot_now]))
        is_empty = builder.icmp_signed("==", slot_entry, zero64)
        builder.cbranch(is_empty, missing, tomb_or_match)

        builder.position_at_end(tomb_or_match)
        is_tomb = builder.icmp_signed("==", slot_entry, ir.const_(i64, -1))
        builder.cbranch(is_tomb, probe_step, match_check)

        builder.position_at_end(match_check)
        entry_index = builder.sub(slot_entry, one64)
        keys_now = builder.load(_struct_gep(builder, struct_ptr, 5))
        stored_key = builder.load(builder.gep(keys_now, [entry_index]))
        is_match = builder.icmp_signed("==", stored_key, key_arg)
        builder.cbranch(is_match, found, probe_step)

        builder.position_at_end(found)
        vals_now = builder.load(_struct_gep(builder, struct_ptr, 6))
        builder.ret(builder.load(builder.gep(vals_now, [entry_index])))

        builder.position_at_end(probe_step)
        mask_step = builder.load(_struct_gep(builder, struct_ptr, 3))
        builder.store(
            builder.and_(builder.add(slot_now, one64), mask_step), slot_ptr
        )
        builder.branch(probe_test)

        builder.position_at_end(missing)
        msg_ptr = builder.gep(self._key_error_msg, [zero32, zero32])
        self._emit_panic(builder, msg_ptr)

        # i64 rawdict_del(i8* d, i64 key) - tombstones the slot, returns the
        # removed value's bits; panics KeyError when missing (Python del).
        self.rawdict_del = ir.func_(
            self.module, ir.FunctionType(i64, [i8p, i64], False), 'rawdict_del'
        )
        entry = self.rawdict_del.append_basic_block("entry")
        probe_test = self.rawdict_del.append_basic_block("probe_test")
        tomb_or_match = self.rawdict_del.append_basic_block("probe_tomb")
        match_check = self.rawdict_del.append_basic_block("probe_match")
        found = self.rawdict_del.append_basic_block("found")
        probe_step = self.rawdict_del.append_basic_block("probe_step")
        missing = self.rawdict_del.append_basic_block("key_error")
        builder = ir.builder_(entry)
        dict_arg, key_arg = self.rawdict_del.args
        struct_ptr = builder.bitcast(dict_arg, ir.PointerType(self.raw_dict_struct_type))
        mask = builder.load(_struct_gep(builder, struct_ptr, 3))
        slot_ptr = builder.alloca(i64, None, 'rdd_slot')
        builder.store(builder.and_(key_arg, mask), slot_ptr)
        builder.branch(probe_test)

        builder.position_at_end(probe_test)
        table_now = builder.load(_struct_gep(builder, struct_ptr, 4))
        slot_now = builder.load(slot_ptr)
        slot_entry = builder.load(builder.gep(table_now, [slot_now]))
        is_empty = builder.icmp_signed("==", slot_entry, zero64)
        builder.cbranch(is_empty, missing, tomb_or_match)

        builder.position_at_end(tomb_or_match)
        is_tomb = builder.icmp_signed("==", slot_entry, ir.const_(i64, -1))
        builder.cbranch(is_tomb, probe_step, match_check)

        builder.position_at_end(match_check)
        entry_index = builder.sub(slot_entry, one64)
        keys_now = builder.load(_struct_gep(builder, struct_ptr, 5))
        stored_key = builder.load(builder.gep(keys_now, [entry_index]))
        is_match = builder.icmp_signed("==", stored_key, key_arg)
        builder.cbranch(is_match, found, probe_step)

        builder.position_at_end(found)
        builder.store(
            ir.const_(i64, -1), builder.gep(table_now, [slot_now])
        )
        count = builder.load(_struct_gep(builder, struct_ptr, 0))
        builder.store(builder.sub(count, one64), _struct_gep(builder, struct_ptr, 0))
        vals_now = builder.load(_struct_gep(builder, struct_ptr, 6))
        builder.ret(builder.load(builder.gep(vals_now, [entry_index])))

        builder.position_at_end(probe_step)
        mask_step = builder.load(_struct_gep(builder, struct_ptr, 3))
        builder.store(
            builder.and_(builder.add(slot_now, one64), mask_step), slot_ptr
        )
        builder.branch(probe_test)

        builder.position_at_end(missing)
        msg_ptr = builder.gep(self._key_error_msg, [zero32, zero32])
        self._emit_panic(builder, msg_ptr)

        # PyObject* rawdict_to_pydict_{ii,if,si,sf}(i8* d) - boundary
        def box_int_key(b, bits):
            return b.call(self.create_int, [bits])

        # value boxing goes through a method: nested functions in the
        # flattened .si follow Rust no-capture semantics, so the lambdas
        # may not reference the ir module (types) directly
        for tag, make_key, value_is_float in (
            ("ii", box_int_key, False),
            ("if", box_int_key, True),
        ):
            func = ir.func_(
                self.module,
                ir.FunctionType(
                    ir.PointerType(self.pyobj.pyobj_type), [i8p], False
                ), f'rawdict_to_pydict_{tag}',

            )
            entry = func.append_basic_block("entry")
            loop_check = func.append_basic_block("cvt_check")
            loop_body = func.append_basic_block("cvt_body")
            emit_block = func.append_basic_block("cvt_emit")
            loop_step = func.append_basic_block("cvt_step")
            loop_done = func.append_basic_block("cvt_done")
            builder = ir.builder_(entry)
            (dict_arg,) = func.args
            struct_ptr = builder.bitcast(
                dict_arg, ir.PointerType(self.raw_dict_struct_type)
            )
            # walk the entry array (insertion order): deleted entries
            # keep their slot until the next reindex, so each one is
            # checked against the table before it is boxed
            filled = builder.load(_struct_gep(builder, struct_ptr, 1))
            result = builder.call(self.create_dict, [])
            idx_ptr = builder.alloca(i64, None, 'cvt_i')
            builder.store(zero64, idx_ptr)
            builder.branch(loop_check)

            builder.position_at_end(loop_check)
            idx = builder.load(idx_ptr)
            more = builder.icmp_signed("<", idx, filled)
            builder.cbranch(more, loop_body, loop_done)

            builder.position_at_end(loop_body)
            keys_now = builder.load(_struct_gep(builder, struct_ptr, 5))
            key_bits = builder.load(builder.gep(keys_now, [idx]))
            found_at = builder.call(self.rawdict_int_entry_of, [dict_arg, key_bits])
            is_live = builder.icmp_signed("==", found_at, idx)
            builder.cbranch(is_live, emit_block, loop_step)

            builder.position_at_end(emit_block)
            vals_now = builder.load(_struct_gep(builder, struct_ptr, 6))
            key_box = make_key(builder, key_bits)
            val_box = self._pydict_value_box(
                builder, builder.load(builder.gep(vals_now, [idx])),
                value_is_float,
            )
            builder.call(self.dict_set, [result, key_box, val_box])
            builder.branch(loop_step)

            builder.position_at_end(loop_step)
            builder.store(builder.add(idx, one64), idx_ptr)
            builder.branch(loop_check)

            builder.position_at_end(loop_done)
            builder.ret(result)
            self.rawdict_to_pydict[tag] = func

    def _pydict_value_box(self, b, bits, is_float):
        """Value box for rawdict_to_pydict: int passthrough or float
        bit reinterpretation. A method (not a nested function) so the
        ir module reference needs no capture."""
        if is_float:
            return b.call(
                self.create_float, [b.bitcast(bits, ir.DoubleType())]
            )
        return b.call(self.create_int, [bits])

    def _emit_rawstr_core(self):
        i32 = ir.IntType(32)
        i64 = ir.IntType(64)
        i8p = ir.PointerType(ir.IntType(8))
        zero64 = ir.const_(i64, 0)
        one64 = ir.const_(i64, 1)

        # {i64 byte_len, i64 cap, i8* data, i64 cp_len}. Every slot owns
        # its buffer exclusively (assignment copies), so appends may
        # realloc in place and grow amortized like Rust's String.
        # byte_len/cap are bytes; cp_len is the code point count - len(),
        # s[i], s[a:b] and for-iteration are all code point semantics
        # (Python); eq/cmp/contains stay byte-wise, which on UTF-8
        # equals code point semantics.
        self.rawstr_struct_type = ir.LiteralStructType([i64, i64, i8p, i64])

        # Single-code-point cache, the CPython latin-1 model:
        # _char1_pool[i] is the shared one-byte rawstr for code point
        # i in 0..255, filled lazily by rawstr_char_at. Pool blocks
        # carry cap = -1, the immortal sentinel rawstr_free refuses to
        # free, so slots may rebind them freely. The one-byte data
        # buffer is a private 2-byte allocation (byte + NUL), owned by
        # the immortal block and never freed.
        self._char1_pool_gv = ir.gvar_(
            self.module, ir.ArrayType(i8p, 256), "char1_pool"
        )
        self._char1_pool_gv.initializer = ir.const_(
            ir.ArrayType(i8p, 256), None
        )

        if self.realloc is None:
            self.realloc = ir.func_(
                self.module, ir.FunctionType(i8p, [i8p, i64], False), 'realloc'
            )





        # the one message for None in a str slot: the converter's
        # compile-time refusal (TypeError("None cannot be used as str")),
        # the interpreter's, and the run-time one below say the same
        self._type_error_msg = self._panic_string("TypeError: expected str")
        self._none_as_str_msg = self._panic_string(
            "TypeError: None cannot be used as str")

        # i64 rawutf8_cp_count(i8* data, i64 len) - code points = bytes
        # that are not continuation bytes ((b & 0xC0) != 0x80)
        self.rawutf8_cp_count = ir.func_(
            self.module, ir.FunctionType(i64, [i8p, i64], False), 'rawutf8_cp_count',

        )
        entry = self.rawutf8_cp_count.append_basic_block("entry")
        count_cond = self.rawutf8_cp_count.append_basic_block("count_cond")
        count_body = self.rawutf8_cp_count.append_basic_block("count_body")
        count_done = self.rawutf8_cp_count.append_basic_block("count_done")
        builder = ir.builder_(entry)
        data_arg, len_arg = self.rawutf8_cp_count.args
        idx_ptr = builder.alloca(i64, None, 'cpc_i')
        total_ptr = builder.alloca(i64, None, 'cpc_n')
        builder.store(zero64, idx_ptr)
        builder.store(zero64, total_ptr)
        builder.branch(count_cond)

        builder.position_at_end(count_cond)
        idx = builder.load(idx_ptr)
        more = builder.icmp_signed("<", idx, len_arg)
        builder.cbranch(more, count_body, count_done)

        builder.position_at_end(count_body)
        byte = builder.load(builder.gep(data_arg, [idx]))
        masked = builder.and_(byte, ir.const_(ir.IntType(8), 0xC0))
        is_lead = builder.icmp_signed(
            "!=", masked, ir.const_(ir.IntType(8), 0x80)
        )
        total_now = builder.load(total_ptr)
        bumped = builder.select(
            is_lead, builder.add(total_now, one64), total_now
        )
        builder.store(bumped, total_ptr)
        builder.store(builder.add(idx, one64), idx_ptr)
        builder.branch(count_cond)

        builder.position_at_end(count_done)
        builder.ret(builder.load(total_ptr))

        # i8* rawstr_new_copy(i8* data, i64 len)
        self.rawstr_new_copy = ir.func_(
            self.module,
            ir.FunctionType(i8p, [i8p, i64], False), 'rawstr_new_copy',

        )
        builder = ir.builder_(self.rawstr_new_copy.append_basic_block("entry"))
        data_arg, len_arg = self.rawstr_new_copy.args
        buffer = builder.call(self.malloc, [len_arg])
        builder.call(
            self.memcpy,
            [buffer, data_arg, len_arg, ir.const_(ir.IntType(1), 0)],
        )
        cp_count = builder.call(self.rawutf8_cp_count, [data_arg, len_arg])
        struct_ptr = self._build_rawstr(builder, len_arg, len_arg, buffer, cp_count)
        builder.ret(builder.bitcast(struct_ptr, i8p))

        # i8* rawstr_copy(i8* src) - eager copy keeps slots exclusive
        self.rawstr_copy = ir.func_(
            self.module, ir.FunctionType(i8p, [i8p], False), 'rawstr_copy'
        )
        builder = ir.builder_(self.rawstr_copy.append_basic_block("entry"))
        (src_arg,) = self.rawstr_copy.args
        src_struct = builder.bitcast(
            src_arg, ir.PointerType(self.rawstr_struct_type)
        )
        src_len = _rawstr_load_len(builder, src_struct)
        src_data = _rawstr_load_data(builder, src_struct)
        src_cp = _rawstr_load_cp(builder, src_struct)
        fresh_data = builder.call(self.malloc, [src_len])
        builder.call(
            self.memcpy,
            [fresh_data, src_data, src_len, ir.const_(ir.IntType(1), 0)],
        )
        struct_ptr = builder.bitcast(
            builder.call(self.malloc, [ir.const_(i64, 32)]),
            ir.PointerType(self.rawstr_struct_type),
        )
        builder.store(src_len, _struct_gep(builder, struct_ptr, 0))
        builder.store(src_len, _struct_gep(builder, struct_ptr, 1))
        builder.store(fresh_data, _struct_gep(builder, struct_ptr, 2))
        builder.store(src_cp, _struct_gep(builder, struct_ptr, 3))
        builder.ret(builder.bitcast(struct_ptr, i8p))

        # i8* rawstr_char1(i8* data, i64 seq) - materialize a
        # single-code-point char: one-byte code points come from the
        # shared pool (cap = -1 immortal sentinel, lazily filled -
        # zero malloc per read, zero free); longer code points copy.
        # The view->RAWSTR materialization calls this: one call, the
        # branching lives here instead of at the expression site.
        self.rawstr_char1 = ir.func_(
            self.module, ir.FunctionType(i8p, [i8p, i64], False), 'rawstr_char1'
        )
        entry = self.rawstr_char1.append_basic_block("entry")
        fill_block = self.rawstr_char1.append_basic_block("fill")
        hit_block = self.rawstr_char1.append_basic_block("hit")
        copy_block = self.rawstr_char1.append_basic_block("copy")
        builder = ir.builder_(entry)
        data_arg, seq_arg = self.rawstr_char1.args
        is_one = builder.icmp_signed("==", seq_arg, one64)
        builder.cbranch(is_one, fill_block, copy_block)

        builder.position_at_end(fill_block)
        lead = builder.load(data_arg)
        byte_idx = builder.zext(lead, i64)
        pool_slot = builder.gep(
            self._char1_pool_gv, [zero64, byte_idx]
        )
        cached = builder.load(pool_slot)
        probe_hit = self.rawstr_char1.append_basic_block("probe_hit")
        builder.cbranch(
            builder.icmp_signed(
                "!=", builder.ptrtoint(cached, i64), zero64
            ),
            probe_hit,
            hit_block,
        )

        builder.position_at_end(hit_block)
        fill_buf = builder.call(self.malloc, [ir.const_(i64, 2)])
        builder.store(lead, fill_buf)
        builder.store(
            ir.const_(ir.IntType(8), 0),
            builder.gep(fill_buf, [one64]),
        )
        fill_struct = builder.bitcast(
            builder.call(self.malloc, [ir.const_(i64, 32)]),
            ir.PointerType(self.rawstr_struct_type),
        )
        builder.store(one64, _struct_gep(builder, fill_struct, 0))
        builder.store(
            ir.const_(i64, -1), _struct_gep(builder, fill_struct, 1)
        )
        builder.store(fill_buf, _struct_gep(builder, fill_struct, 2))
        builder.store(one64, _struct_gep(builder, fill_struct, 3))
        fill_ptr = builder.bitcast(fill_struct, i8p)
        builder.store(fill_ptr, pool_slot)
        builder.branch(probe_hit)

        builder.position_at_end(probe_hit)
        pooled = builder.phi(i8p)
        pooled.add_incoming(cached, fill_block)
        pooled.add_incoming(fill_ptr, hit_block)
        builder.ret(pooled)

        builder.position_at_end(copy_block)
        builder.ret(
            builder.call(self.rawstr_new_copy, [data_arg, seq_arg])
        )

        # ---- cp-offset side cache ----------------------------------
        # A non-ASCII rawstr pays O(i) per rawutf8_cp_offset call (the
        # walk restarts at byte 0), which made per-char loops O(n^2).
        # The side table caches each string's full codepoint->byte
        # offset array, keyed by the rawstr STRUCT pointer and
        # validated by (len, cp):
        #   - append changes len/cp, so stale entries miss + rebuild
        #   - rawstr_free purges (malloc may reuse the struct address
        #     with matching len/cp but different byte layout)
        #   - eviction overwrites: this is a hint cache, a miss just
        #     rebuilds the array
        # ASCII strings never touch the table (rawstr_cp_off_at keeps
        # the len==cp fast path: the index IS the byte offset).
        zero32 = ir.const_(i32, 0)
        CPOFF_SLOTS = 1024
        one32i = ir.const_(i32, 1)
        two32i = ir.const_(i32, 2)
        three32i = ir.const_(i32, 3)
        i64p = ir.PointerType(i64)
        cpoff_entry_t = ir.LiteralStructType([i8p, i64, i64, i8p])
        self.cpoff_tab_gv = ir.gvar_(
            self.module, ir.ArrayType(cpoff_entry_t, CPOFF_SLOTS), 'cpoff_tab'
        )
        self.cpoff_tab_gv.initializer = ir.const_(
            ir.ArrayType(cpoff_entry_t, CPOFF_SLOTS), None
        )

        # i64 rawstr_cp_off_at(i8* s, i64 index) - byte offset of the
        # index-th code point, O(1) amortized through the side cache
        # (index is caller-clamped into [0, cp])
        self.rawstr_cp_off_at = ir.func_(
            self.module, ir.FunctionType(i64, [i8p, i64], False),
            'rawstr_cp_off_at',
        )
        f = self.rawstr_cp_off_at
        fb_entry = f.append_basic_block("cpo_entry")
        fb_fast = f.append_basic_block("cpo_fast")
        fb_hash = f.append_basic_block("cpo_hash")
        fb_cond = f.append_basic_block("cpo_cond")
        fb_body = f.append_basic_block("cpo_body")
        fb_chknull = f.append_basic_block("cpo_chknull")
        fb_valid = f.append_basic_block("cpo_valid")
        fb_load = f.append_basic_block("cpo_load")
        fb_adv = f.append_basic_block("cpo_adv")
        fb_build = f.append_basic_block("cpo_build")
        fb_wcond = f.append_basic_block("cpo_wcond")
        fb_wbody = f.append_basic_block("cpo_wbody")
        fb_wstore = f.append_basic_block("cpo_wstore")
        fb_wadv = f.append_basic_block("cpo_wadv")
        fb_wdone = f.append_basic_block("cpo_wdone")
        fb_ins = f.append_basic_block("cpo_insert")
        builder = ir.builder_(fb_entry)
        s_arg, idx_arg = f.args
        st = builder.bitcast(s_arg, ir.PointerType(self.rawstr_struct_type))
        s_len = _rawstr_load_len(builder, st)
        s_cp = _rawstr_load_cp(builder, st)
        is_ascii = builder.icmp_signed("==", s_len, s_cp)
        builder.cbranch(is_ascii, fb_fast, fb_hash)

        builder.position_at_end(fb_fast)
        builder.ret(idx_arg)

        builder.position_at_end(fb_hash)
        p64 = builder.ptrtoint(s_arg, i64)
        h64 = builder.and_(
            builder.xor(
                builder.lshr(p64, ir.const_(i64, 4)),
                builder.lshr(p64, ir.const_(i64, 18)),
            ),
            ir.const_(i64, CPOFF_SLOTS - 1),
        )
        base_ptr = builder.alloca(i64, None, 'cpo_base')
        try_ptr = builder.alloca(i64, None, 'cpo_try')
        builder.store(h64, base_ptr)
        builder.store(zero64, try_ptr)
        builder.branch(fb_cond)

        builder.position_at_end(fb_cond)
        tries = builder.load(try_ptr)
        builder.cbranch(
            builder.icmp_signed("<", tries, ir.const_(i64, 8)),
            fb_body, fb_build,
        )

        builder.position_at_end(fb_body)
        slot = builder.and_(
            builder.add(builder.load(base_ptr), tries),
            ir.const_(i64, CPOFF_SLOTS - 1),
        )
        ent = builder.gep(
            self.cpoff_tab_gv,
            [zero32, builder.trunc(slot, ir.IntType(32))],
        )
        ep = builder.load(builder.gep(ent, [zero32, zero32]))
        is_null = builder.icmp_signed("==", ep, ir.const_(i8p, None))
        is_self = builder.icmp_signed("==", ep, s_arg)
        # a self match goes to validation; a null slot ends the
        # probe cluster (build + insert); anything else advances
        builder.cbranch(is_self, fb_valid, fb_chknull)
        builder.position_at_end(fb_chknull)
        builder.cbranch(is_null, fb_build, fb_adv)
        builder.position_at_end(fb_valid)
        elen = builder.load(builder.gep(ent, [zero32, one32i]))
        ecp = builder.load(builder.gep(ent, [zero32, two32i]))
        valid = builder.and_(
            builder.icmp_signed("==", elen, s_len),
            builder.icmp_signed("==", ecp, s_cp),
        )
        builder.cbranch(valid, fb_load, fb_build)

        builder.position_at_end(fb_load)
        offs = builder.load(builder.gep(ent, [zero32, three32i]))
        offs64 = builder.bitcast(offs, i64p)
        builder.ret(builder.load(builder.gep(offs64, [idx_arg])))

        builder.position_at_end(fb_adv)
        builder.store(builder.add(tries, one64), try_ptr)
        builder.branch(fb_cond)

        builder.position_at_end(fb_build)
        offs_buf = builder.call(
            self.malloc, [builder.mul(builder.add(s_cp, one64), ir.const_(i64, 8))]
        )
        # One bounded byte walk with the count's own predicate (the
        # header's cp is the number of bytes that are not continuation
        # bytes): exactly cp entries for ANY content, the sentinel is
        # offs[cp], and no byte past data[len) is read. The previous
        # walk jumped by each lead byte's advertised length and came
        # round once more for the sentinel, loading data[len] - one
        # byte past the exact-size buffer rawstr_new_copy hands out.
        wi_ptr = builder.alloca(i64, None, 'cpo_wi')
        wo_ptr = builder.alloca(i64, None, 'cpo_wo')
        builder.store(zero64, wi_ptr)
        builder.store(zero64, wo_ptr)
        s_data_b = _rawstr_load_data(builder, st)
        builder.branch(fb_wcond)

        builder.position_at_end(fb_wcond)
        wo = builder.load(wo_ptr)
        builder.cbranch(
            builder.icmp_signed("<", wo, s_len), fb_wbody, fb_wdone
        )

        builder.position_at_end(fb_wbody)
        is_lead = builder.icmp_signed(
            "!=",
            builder.and_(
                builder.load(builder.gep(s_data_b, [wo])),
                ir.const_(ir.IntType(8), 0xC0),
            ),
            ir.const_(ir.IntType(8), 0x80),
        )
        builder.cbranch(is_lead, fb_wstore, fb_wadv)

        builder.position_at_end(fb_wstore)
        builder.store(
            wo, builder.gep(builder.bitcast(offs_buf, i64p), [builder.load(wi_ptr)])
        )
        builder.store(builder.add(builder.load(wi_ptr), one64), wi_ptr)
        builder.branch(fb_wadv)

        builder.position_at_end(fb_wadv)
        builder.store(builder.add(wo, one64), wo_ptr)
        builder.branch(fb_wcond)

        builder.position_at_end(fb_wdone)
        builder.store(
            wo, builder.gep(builder.bitcast(offs_buf, i64p), [builder.load(wi_ptr)])
        )
        builder.branch(fb_ins)

        builder.position_at_end(fb_ins)
        ins_ent = builder.gep(
            self.cpoff_tab_gv,
            [zero32, builder.trunc(builder.load(base_ptr), ir.IntType(32))],
        )
        builder.store(s_arg, builder.gep(ins_ent, [zero32, zero32]))
        builder.store(s_len, builder.gep(ins_ent, [zero32, one32i]))
        builder.store(s_cp, builder.gep(ins_ent, [zero32, two32i]))
        builder.store(offs_buf, builder.gep(ins_ent, [zero32, three32i]))
        builder.ret(
            builder.load(builder.gep(builder.bitcast(offs_buf, i64p), [idx_arg]))
        )

        # void cpoff_purge(i8* s) - drop s's entry (called by
        # rawstr_free before the struct goes back to the allocator)
        self.cpoff_purge = ir.func_(
            self.module, ir.FunctionType(ir.VoidType(), [i8p], False),
            'cpoff_purge',
        )
        pf = self.cpoff_purge
        pf_entry = pf.append_basic_block("cpp_entry")
        pf_cond = pf.append_basic_block("cpp_cond")
        pf_body = pf.append_basic_block("cpp_body")
        pf_hit = pf.append_basic_block("cpp_hit")
        pf_adv = pf.append_basic_block("cpp_adv")
        pf_done = pf.append_basic_block("cpp_done")
        builder = ir.builder_(pf_entry)
        (ps_arg,) = pf.args
        pp64 = builder.ptrtoint(ps_arg, i64)
        ph64 = builder.and_(
            builder.xor(
                builder.lshr(pp64, ir.const_(i64, 4)),
                builder.lshr(pp64, ir.const_(i64, 18)),
            ),
            ir.const_(i64, CPOFF_SLOTS - 1),
        )
        pbase_ptr = builder.alloca(i64, None, 'cpp_base')
        ptry_ptr = builder.alloca(i64, None, 'cpp_try')
        builder.store(ph64, pbase_ptr)
        builder.store(zero64, ptry_ptr)
        builder.branch(pf_cond)

        builder.position_at_end(pf_cond)
        pt = builder.load(ptry_ptr)
        builder.cbranch(
            builder.icmp_signed("<", pt, ir.const_(i64, 8)),
            pf_body, pf_done,
        )

        builder.position_at_end(pf_body)
        pslot = builder.and_(
            builder.add(builder.load(pbase_ptr), pt),
            ir.const_(i64, CPOFF_SLOTS - 1),
        )
        pent = builder.gep(
            self.cpoff_tab_gv, [zero32, builder.trunc(pslot, ir.IntType(32))]
        )
        pep = builder.load(builder.gep(pent, [zero32, zero32]))
        p_hit = builder.icmp_signed("==", pep, ps_arg)
        builder.cbranch(p_hit, pf_hit, pf_adv)

        builder.position_at_end(pf_hit)
        builder.store(
            ir.const_(i8p, None), builder.gep(pent, [zero32, zero32])
        )
        builder.branch(pf_done)

        builder.position_at_end(pf_adv)
        builder.store(builder.add(pt, one64), ptry_ptr)
        builder.branch(pf_cond)

        builder.position_at_end(pf_done)
        builder.ret_void()

        # void rawstr_free(i8* s) - drop a slot's buffer on overwrite
        # (Rust drop). Slots are null-initialized, so free skips null.
        self.rawstr_free = ir.func_(
            self.module, ir.FunctionType(ir.VoidType(), [i8p], False), 'rawstr_free',

        )
        entry = self.rawstr_free.append_basic_block("entry")
        free_block = self.rawstr_free.append_basic_block("do_free")
        builder = ir.builder_(entry)
        (free_arg,) = self.rawstr_free.args
        is_null = builder.icmp_signed(
            "==",
            builder.ptrtoint(free_arg, i64),
            zero64,
        )
        done_block = self.rawstr_free.append_basic_block("free_done")
        builder.cbranch(is_null, done_block, free_block)

        builder.position_at_end(free_block)
        free_struct = builder.bitcast(
            free_arg, ir.PointerType(self.rawstr_struct_type)
        )
        # cap < 0 marks an immortal cache block (the single-code-point
        # pool): nothing to free, the buffer is a constant global
        is_immortal = builder.icmp_signed(
            "<", builder.load(_struct_gep(builder, free_struct, 1)), zero64
        )
        do_free_block = self.rawstr_free.append_basic_block("real_free")
        builder.cbranch(is_immortal, done_block, do_free_block)

        builder.position_at_end(do_free_block)
        # the struct goes back to the allocator: drop its cp-offset
        # cache entry (a reused address could otherwise validate a
        # stale offsets array)
        builder.call(self.cpoff_purge, [free_arg])
        builder.call(self.free, [_rawstr_load_data(builder, free_struct)])
        builder.call(self.free, [free_arg])
        builder.branch(done_block)

        builder.position_at_end(done_block)
        builder.ret_void()

        # i8* rawstr_concat(i8* a, i8* b) - fresh result, inputs untouched
        self.rawstr_concat = ir.func_(
            self.module,
            ir.FunctionType(i8p, [i8p, i8p], False), 'rawstr_concat',

        )
        builder = ir.builder_(self.rawstr_concat.append_basic_block("entry"))
        a_arg, b_arg = self.rawstr_concat.args
        a_struct = builder.bitcast(a_arg, ir.PointerType(self.rawstr_struct_type))
        b_struct = builder.bitcast(b_arg, ir.PointerType(self.rawstr_struct_type))
        a_len = _rawstr_load_len(builder, a_struct)
        b_len = _rawstr_load_len(builder, b_struct)
        total = builder.add(a_len, b_len)
        total_cp = builder.add(
            _rawstr_load_cp(builder, a_struct), _rawstr_load_cp(builder, b_struct)
        )
        buffer = builder.call(self.malloc, [total])
        builder.call(
            self.memcpy,
            [buffer, _rawstr_load_data(builder, a_struct), a_len, ir.const_(ir.IntType(1), 0)],
        )
        b_dst = builder.gep(buffer, [a_len])
        builder.call(
            self.memcpy,
            [b_dst, _rawstr_load_data(builder, b_struct), b_len, ir.const_(ir.IntType(1), 0)],
        )
        struct_ptr = self._build_rawstr(builder, total, total, buffer, total_cp)
        builder.ret(builder.bitcast(struct_ptr, i8p))

        # i8* rawstr_repeat(i8* s, i64 n) - s * n on raw slots (n <= 0 -> "")
        self.rawstr_repeat = ir.func_(
            self.module,
            ir.FunctionType(i8p, [i8p, i64], False), 'rawstr_repeat',
        )
        rr_entry = self.rawstr_repeat.append_basic_block("entry")
        rr_cond = self.rawstr_repeat.append_basic_block("cond")
        rr_body = self.rawstr_repeat.append_basic_block("body")
        rr_done = self.rawstr_repeat.append_basic_block("done")
        rb = ir.builder_(rr_entry)
        rs_arg, rn_arg = self.rawstr_repeat.args
        rs_struct = rb.bitcast(rs_arg, ir.PointerType(self.rawstr_struct_type))
        rs_len = _rawstr_load_len(rb, rs_struct)
        rs_cp = _rawstr_load_cp(rb, rs_struct)
        rs_data = _rawstr_load_data(rb, rs_struct)
        rn_pos = rb.select(rb.icmp_signed("<", rn_arg, zero64), zero64, rn_arg)
        rn_eff = rb.select(rb.icmp_signed("==", rs_len, zero64), zero64, rn_pos)
        rr_total = rb.mul(rs_len, rn_eff)
        rr_cp = rb.mul(rs_cp, rn_eff)
        rr_buf = rb.call(self.malloc, [rr_total])
        rr_i = rb.alloca(i64, None, 'rrep_i')
        rb.store(zero64, rr_i)
        rb.branch(rr_cond)

        rb.position_at_end(rr_cond)
        rr_iv = rb.load(rr_i)
        rb.cbranch(rb.icmp_signed("<", rr_iv, rn_eff), rr_body, rr_done)

        rb.position_at_end(rr_body)
        rr_off = rb.mul(rr_iv, rs_len)
        rb.call(
            self.memcpy,
            [rb.gep(rr_buf, [rr_off]), rs_data, rs_len, ir.const_(ir.IntType(1), 0)],
        )
        rb.store(rb.add(rr_iv, one64), rr_i)
        rb.branch(rr_cond)

        rb.position_at_end(rr_done)
        rr_out = self._build_rawstr(rb, rr_total, rr_total, rr_buf, rr_cp)
        rb.ret(rb.bitcast(rr_out, i8p))

        # i8* rawstr_append(i8* s, i8* data, i64 len) - returns the
        # buffer that now holds the result: `s` itself, except for an
        # immortal block. Grow in place with doubling. `data` may point
        # into s's own buffer (`s = s + s` appends s to itself) and
        # realloc is then free to release the buffer the copy below reads
        # from, so that case grows by allocate + copy instead and releases
        # the old buffer only after the appended bytes are in. Correct for
        # any arguments, the way memmove is against memcpy.
        #
        # An immortal block (cap < 0) is the shared single-code-point
        # pool: `c = s[0]` stores a pool entry in an owned slot, and
        # `c += "x"` used to realloc its buffer and rewrite the shared
        # struct, turning every later "x" into "cx" (and the next
        # rebinding freed the pool entry). Such a target is never
        # written: the result is built fresh and returned, so the caller
        # must keep the returned pointer, not the one it passed.
        self.rawstr_append = ir.func_(
            self.module,
            ir.FunctionType(i8p, [i8p, i8p, i64], False), 'rawstr_append',

        )
        entry = self.rawstr_append.append_basic_block("entry")
        cow_block = self.rawstr_append.append_basic_block("copy_on_write")
        owned_block = self.rawstr_append.append_basic_block("owned")
        grow_block = self.rawstr_append.append_basic_block("grow")
        move_block = self.rawstr_append.append_basic_block("grow_move")
        realloc_block = self.rawstr_append.append_basic_block("grow_realloc")
        copy_block = self.rawstr_append.append_basic_block("do_append")
        free_block = self.rawstr_append.append_basic_block("free_moved")
        done_block = self.rawstr_append.append_basic_block("append_done")
        builder = ir.builder_(entry)
        s_arg, data_arg, add_len_arg = self.rawstr_append.args
        struct_ptr = builder.bitcast(s_arg, ir.PointerType(self.rawstr_struct_type))
        # the buffer left behind when a self-append grows by copy: it is
        # still the source of the copy below, so it is released only
        # after that copy (null on every other path)
        null_i8p = ir.const_(i8p, None)
        stale_ptr = builder.alloca(i8p, None, 'app_stale')
        builder.store(null_i8p, stale_ptr)
        old_len = _rawstr_load_len(builder, struct_ptr)
        old_cap = builder.load(_struct_gep(builder, struct_ptr, 1))
        builder.cbranch(
            builder.icmp_signed("<", old_cap, zero64), cow_block, owned_block
        )

        builder.position_at_end(cow_block)
        old_data = _rawstr_load_data(builder, struct_ptr)
        total = builder.add(old_len, add_len_arg)
        buffer = builder.call(self.malloc, [total])
        builder.call(
            self.memcpy,
            [buffer, old_data, old_len, ir.const_(ir.IntType(1), 0)],
        )
        builder.call(
            self.memcpy,
            [
                builder.gep(buffer, [old_len]),
                data_arg,
                add_len_arg,
                ir.const_(ir.IntType(1), 0),
            ],
        )
        total_cp = builder.add(
            _rawstr_load_cp(builder, struct_ptr),
            builder.call(self.rawutf8_cp_count, [data_arg, add_len_arg]),
        )
        fresh = self._build_rawstr(builder, total, total, buffer, total_cp)
        builder.ret(builder.bitcast(fresh, i8p))

        builder.position_at_end(owned_block)
        new_len = builder.add(old_len, add_len_arg)
        needs_room = builder.icmp_signed(">", new_len, old_cap)
        builder.cbranch(needs_room, grow_block, copy_block)

        builder.position_at_end(grow_block)
        doubled = builder.mul(old_cap, ir.const_(i64, 2))
        enough = builder.icmp_signed(">=", doubled, new_len)
        new_cap = builder.select(enough, doubled, new_len)
        old_data = _rawstr_load_data(builder, struct_ptr)
        # integer arithmetic, not gep: an immortal block's cap is -1
        old_base = builder.ptrtoint(old_data, i64)
        src_base = builder.ptrtoint(data_arg, i64)
        inside = builder.and_(
            builder.icmp_signed(">=", src_base, old_base),
            builder.icmp_signed(
                "<", src_base, builder.add(old_base, old_cap)
            ),
        )
        builder.cbranch(inside, move_block, realloc_block)

        builder.position_at_end(move_block)
        moved = builder.call(self.malloc, [new_cap])
        builder.call(
            self.memcpy,
            [moved, old_data, old_len, ir.const_(ir.IntType(1), 0)],
        )
        builder.store(new_cap, _struct_gep(builder, struct_ptr, 1))
        builder.store(moved, _struct_gep(builder, struct_ptr, 2))
        builder.store(old_data, stale_ptr)
        builder.branch(copy_block)

        builder.position_at_end(realloc_block)
        grown = builder.call(
            self.realloc,
            [old_data, new_cap],
        )
        builder.store(new_cap, _struct_gep(builder, struct_ptr, 1))
        builder.store(grown, _struct_gep(builder, struct_ptr, 2))
        builder.branch(copy_block)

        builder.position_at_end(copy_block)
        data_now = _rawstr_load_data(builder, struct_ptr)
        len_now = _rawstr_load_len(builder, struct_ptr)
        dst = builder.gep(data_now, [len_now])
        builder.call(
            self.memcpy,
            [dst, data_arg, add_len_arg, ir.const_(ir.IntType(1), 0)],
        )
        builder.store(new_len, _struct_gep(builder, struct_ptr, 0))
        add_cp = builder.call(
            self.rawutf8_cp_count, [data_arg, add_len_arg]
        )
        old_cp = builder.load(_struct_gep(builder, struct_ptr, 3))
        builder.store(
            builder.add(old_cp, add_cp), _struct_gep(builder, struct_ptr, 3)
        )
        stale = builder.load(stale_ptr)
        builder.cbranch(
            builder.icmp_signed("==", stale, null_i8p), done_block, free_block
        )

        builder.position_at_end(free_block)
        builder.call(self.free, [stale])
        builder.branch(done_block)

        builder.position_at_end(done_block)
        builder.ret(s_arg)

        # i1 rawstr_eq(i8* a, i8* b)
        self.rawstr_eq = ir.func_(
            self.module, ir.FunctionType(ir.IntType(1), [i8p, i8p], False), 'rawstr_eq'
        )
        entry = self.rawstr_eq.append_basic_block("entry")
        eq_ok = self.rawstr_eq.append_basic_block("len_ok")
        eq_out = self.rawstr_eq.append_basic_block("eq_out")
        builder = ir.builder_(entry)
        a_arg, b_arg = self.rawstr_eq.args
        a_struct = builder.bitcast(a_arg, ir.PointerType(self.rawstr_struct_type))
        b_struct = builder.bitcast(b_arg, ir.PointerType(self.rawstr_struct_type))
        a_len = _rawstr_load_len(builder, a_struct)
        b_len = _rawstr_load_len(builder, b_struct)
        same_len = builder.icmp_signed("==", a_len, b_len)
        builder.cbranch(same_len, eq_ok, eq_out)

        builder.position_at_end(eq_ok)
        same = builder.call(
            self.memcmp,
            [_rawstr_load_data(builder, a_struct), _rawstr_load_data(builder, b_struct), a_len],
        )
        is_zero = builder.icmp_signed("==", same, ir.const_(i32, 0))
        builder.branch(eq_out)

        builder.position_at_end(eq_out)
        result = builder.phi(ir.IntType(1))
        result.add_incoming(ir.const_(ir.IntType(1), 0), entry)
        result.add_incoming(is_zero, eq_ok)
        builder.ret(result)

        # i64 rawstr_cmp(i8* a, i8* b) - memcmp sign (UTF-8 byte order
        # equals code point order, same as Python's str ordering)
        self.rawstr_cmp = ir.func_(
            self.module, ir.FunctionType(i64, [i8p, i8p], False), 'rawstr_cmp'
        )
        builder = ir.builder_(self.rawstr_cmp.append_basic_block("entry"))
        a_arg, b_arg = self.rawstr_cmp.args
        a_struct = builder.bitcast(a_arg, ir.PointerType(self.rawstr_struct_type))
        b_struct = builder.bitcast(b_arg, ir.PointerType(self.rawstr_struct_type))
        a_len = _rawstr_load_len(builder, a_struct)
        b_len = _rawstr_load_len(builder, b_struct)
        prefix_len = builder.select(
            builder.icmp_signed("<", a_len, b_len), a_len, b_len
        )
        memcmp_result = builder.call(
            self.memcmp,
            [_rawstr_load_data(builder, a_struct), _rawstr_load_data(builder, b_struct), prefix_len],
        )
        memcmp_i64 = builder.sext(memcmp_result, i64)
        is_equal = builder.icmp_signed("==", memcmp_i64, zero64)
        # equal prefixes: the shorter string sorts first
        length_diff = builder.sub(a_len, b_len)
        builder.ret(builder.select(is_equal, length_diff, memcmp_i64))

        # i1 rawstr_eq_cstr(i8* s, i8* data, i64 len) - compare against
        # a constant buffer without materializing a rawstr for it.
        # memcmp only over the SHARED prefix: comparing s_len bytes when
        # the literal is shorter would read past the global (the length
        # mismatch already decides the result)
        self.rawstr_eq_cstr = ir.func_(
            self.module, ir.FunctionType(ir.IntType(1), [i8p, i8p, i64], False), 'rawstr_eq_cstr',

        )
        eq_entry = self.rawstr_eq_cstr.append_basic_block("entry")
        eq_bytes = self.rawstr_eq_cstr.append_basic_block("eq_bytes")
        eq_out = self.rawstr_eq_cstr.append_basic_block("eq_out")
        builder = ir.builder_(eq_entry)
        s_arg, cdata_arg, clen_arg = self.rawstr_eq_cstr.args
        s_struct = builder.bitcast(s_arg, ir.PointerType(self.rawstr_struct_type))
        s_len = _rawstr_load_len(builder, s_struct)
        len_eq = builder.icmp_signed("==", s_len, clen_arg)
        builder.cbranch(len_eq, eq_bytes, eq_out)

        builder = ir.builder_(eq_bytes)
        bytes_eq = builder.icmp_signed(
            "==",
            builder.call(
                self.memcmp,
                [_rawstr_load_data(builder, s_struct), cdata_arg, clen_arg],
            ),
            ir.const_(ir.IntType(32), 0),
        )
        builder.branch(eq_out)

        builder = ir.builder_(eq_out)
        result = builder.phi(ir.IntType(1))
        result.add_incoming(ir.const_(ir.IntType(1), 0), eq_entry)
        result.add_incoming(bytes_eq, eq_bytes)
        builder.ret(result)

        # i64 rawstr_cmp_cstr(i8* s, i8* data, i64 len) - ordering vs a
        # constant buffer (memcmp prefix, length breaks ties)
        self.rawstr_cmp_cstr = ir.func_(
            self.module, ir.FunctionType(i64, [i8p, i8p, i64], False), 'rawstr_cmp_cstr',

        )
        builder = ir.builder_(self.rawstr_cmp_cstr.append_basic_block("entry"))
        s_arg, cdata_arg, clen_arg = self.rawstr_cmp_cstr.args
        s_struct = builder.bitcast(s_arg, ir.PointerType(self.rawstr_struct_type))
        s_len = _rawstr_load_len(builder, s_struct)
        prefix = builder.select(
            builder.icmp_signed("<", s_len, clen_arg), s_len, clen_arg
        )
        mem = builder.call(
            self.memcmp, [_rawstr_load_data(builder, s_struct), cdata_arg, prefix]
        )
        mem64 = builder.sext(mem, i64)
        is_eq = builder.icmp_signed("==", mem64, zero64)
        builder.ret(
            builder.select(is_eq, builder.sub(s_len, clen_arg), mem64)
        )

    def _emit_rawstr_index(self):
        i32 = ir.IntType(32)
        i64 = ir.IntType(64)
        i8p = ir.PointerType(ir.IntType(8))
        zero32 = ir.const_(i32, 0)
        zero64 = ir.const_(i64, 0)
        one64 = ir.const_(i64, 1)


        # i64 rawutf8_cp_offset(i8* data, i64 cp_index) - byte offset of
        # the cp_index-th code point (callers clamp cp_index, so the
        # walk always stays inside the buffer)
        self.rawutf8_cp_offset = ir.func_(
            self.module, ir.FunctionType(i64, [i8p, i64], False), 'rawutf8_cp_offset',

        )
        entry = self.rawutf8_cp_offset.append_basic_block("entry")
        scan_cond = self.rawutf8_cp_offset.append_basic_block("off_cond")
        scan_body = self.rawutf8_cp_offset.append_basic_block("off_body")
        scan_done = self.rawutf8_cp_offset.append_basic_block("off_done")
        builder = ir.builder_(entry)
        data_arg, cp_index_arg = self.rawutf8_cp_offset.args
        off_ptr = builder.alloca(i64, None, 'cpo_off')
        seen_ptr = builder.alloca(i64, None, 'cpo_seen')
        builder.store(zero64, off_ptr)
        builder.store(zero64, seen_ptr)
        builder.branch(scan_cond)

        builder.position_at_end(scan_cond)
        seen = builder.load(seen_ptr)
        more = builder.icmp_signed("<", seen, cp_index_arg)
        builder.cbranch(more, scan_body, scan_done)

        builder.position_at_end(scan_body)
        off = builder.load(off_ptr)
        lead = builder.load(builder.gep(data_arg, [off]))
        seq = self._emit_seq_len(builder, lead)
        builder.store(builder.add(off, seq), off_ptr)
        builder.store(builder.add(seen, one64), seen_ptr)
        builder.branch(scan_cond)

        builder.position_at_end(scan_done)
        builder.ret(builder.load(off_ptr))

        # i1 rawstr_at_eq_cstr(i8* s, i64 index, i8* cdata, i64 clen) -
        # s[index] == "<const>" without materializing the character:
        # code point offset, sequence length, then one memcmp
        self.rawstr_at_eq_cstr = ir.func_(
            self.module,
            ir.FunctionType(ir.IntType(1), [i8p, i64, i8p, i64], False), 'rawstr_at_eq_cstr',

        )
        entry = self.rawstr_at_eq_cstr.append_basic_block("entry")
        ok_block = self.rawstr_at_eq_cstr.append_basic_block("ok")
        err_block = self.rawstr_at_eq_cstr.append_basic_block("index_error")
        ascii_block = self.rawstr_at_eq_cstr.append_basic_block("ascii")
        walk_block = self.rawstr_at_eq_cstr.append_basic_block("walk")
        join_block = self.rawstr_at_eq_cstr.append_basic_block("join")
        cmp_block = self.rawstr_at_eq_cstr.append_basic_block("cmp")
        neq_block = self.rawstr_at_eq_cstr.append_basic_block("neq")
        builder = ir.builder_(entry)
        s_arg, index_arg, cdata_arg, clen_arg = self.rawstr_at_eq_cstr.args
        s_struct = builder.bitcast(s_arg, ir.PointerType(self.rawstr_struct_type))
        s_cp = _rawstr_load_cp(builder, s_struct)
        is_neg = builder.icmp_signed("<", index_arg, zero64)
        index_eff = builder.select(is_neg, builder.add(index_arg, s_cp), index_arg)
        below = builder.icmp_signed(">=", index_eff, zero64)
        above = builder.icmp_signed("<", index_eff, s_cp)
        builder.cbranch(builder.and_(below, above), ok_block, err_block)

        builder.position_at_end(err_block)
        self._emit_panic(
            builder, builder.gep(self._str_index_error_msg, [zero32, zero32])
        )

        builder.position_at_end(ok_block)
        s_data = _rawstr_load_data(builder, s_struct)
        s_len = _rawstr_load_len(builder, s_struct)
        is_ascii = builder.icmp_signed("==", s_len, s_cp)
        builder.cbranch(is_ascii, ascii_block, walk_block)

        builder.position_at_end(ascii_block)
        builder.branch(join_block)

        builder.position_at_end(walk_block)
        walked_off = builder.call(
            self.rawstr_cp_off_at, [s_arg, index_eff]
        )
        builder.branch(join_block)

        builder.position_at_end(join_block)
        char_off = builder.phi(i64)
        char_off.add_incoming(index_eff, ascii_block)
        char_off.add_incoming(walked_off, walk_block)
        lead = builder.load(builder.gep(s_data, [char_off]))
        seq = builder.select(is_ascii, one64, self._emit_seq_len(builder, lead))
        same_len = builder.icmp_signed("==", seq, clen_arg)
        builder.cbranch(same_len, cmp_block, neq_block)

        builder.position_at_end(cmp_block)
        bytes_eq = builder.icmp_signed(
            "==",
            builder.call(
                self.memcmp,
                [builder.gep(s_data, [char_off]), cdata_arg, clen_arg],
            ),
            ir.const_(ir.IntType(32), 0),
        )
        builder.ret(bytes_eq)

        builder.position_at_end(neq_block)
        builder.ret(ir.const_(ir.IntType(1), 0))

        # i64 rawstr_at_cmp_cstr(i8* s, i64 index, i8* cdata, i64 clen)
        # - ordering for s[i] <op> "<const>": -1/0/1 style memcmp sign
        # clamped by the sequence-vs-constant length
        self.rawstr_at_cmp_cstr = ir.func_(
            self.module,
            ir.FunctionType(i64, [i8p, i64, i8p, i64], False), 'rawstr_at_cmp_cstr',

        )
        entry = self.rawstr_at_cmp_cstr.append_basic_block("entry")
        ok_block = self.rawstr_at_cmp_cstr.append_basic_block("ok")
        err_block = self.rawstr_at_cmp_cstr.append_basic_block("index_error")
        ascii_block = self.rawstr_at_cmp_cstr.append_basic_block("ascii")
        walk_block = self.rawstr_at_cmp_cstr.append_basic_block("walk")
        join_block = self.rawstr_at_cmp_cstr.append_basic_block("join")
        builder = ir.builder_(entry)
        s_arg, index_arg, cdata_arg, clen_arg = self.rawstr_at_cmp_cstr.args
        s_struct = builder.bitcast(s_arg, ir.PointerType(self.rawstr_struct_type))
        s_cp = _rawstr_load_cp(builder, s_struct)
        is_neg = builder.icmp_signed("<", index_arg, zero64)
        index_eff = builder.select(is_neg, builder.add(index_arg, s_cp), index_arg)
        below = builder.icmp_signed(">=", index_eff, zero64)
        above = builder.icmp_signed("<", index_eff, s_cp)
        builder.cbranch(builder.and_(below, above), ok_block, err_block)

        builder.position_at_end(err_block)
        self._emit_panic(
            builder, builder.gep(self._str_index_error_msg, [zero32, zero32])
        )

        builder.position_at_end(ok_block)
        s_data = _rawstr_load_data(builder, s_struct)
        s_len = _rawstr_load_len(builder, s_struct)
        is_ascii = builder.icmp_signed("==", s_len, s_cp)
        builder.cbranch(is_ascii, ascii_block, walk_block)

        builder.position_at_end(ascii_block)
        builder.branch(join_block)

        builder.position_at_end(walk_block)
        walked_off = builder.call(
            self.rawstr_cp_off_at, [s_arg, index_eff]
        )
        builder.branch(join_block)

        builder.position_at_end(join_block)
        char_off = builder.phi(i64)
        char_off.add_incoming(index_eff, ascii_block)
        char_off.add_incoming(walked_off, walk_block)
        lead = builder.load(builder.gep(s_data, [char_off]))
        seq = builder.select(is_ascii, one64, self._emit_seq_len(builder, lead))
        # memcmp over the shared prefix, longer sequence sorts after
        prefix = builder.select(
            builder.icmp_signed("<", seq, clen_arg), seq, clen_arg
        )
        mem = builder.call(
            self.memcmp,
            [builder.gep(s_data, [char_off]), cdata_arg, prefix],
        )
        mem64 = builder.sext(mem, i64)
        is_eq = builder.icmp_signed("==", mem64, zero64)
        builder.ret(
            builder.select(is_eq, builder.sub(seq, clen_arg), mem64)
        )


        # i8* rawstr_slice(i8* s, i64 lo, i64 hi) - s[lo:hi] in code
        # points with Python's clamping (negative bounds adjust,
        # out-of-range clamps, an inverted range yields the empty string)
        self.rawstr_slice = ir.func_(
            self.module, ir.FunctionType(i8p, [i8p, i64, i64], False), 'rawstr_slice',

        )
        builder = ir.builder_(self.rawstr_slice.append_basic_block("entry"))
        s_arg, lo_arg, hi_arg = self.rawstr_slice.args
        s_struct = builder.bitcast(s_arg, ir.PointerType(self.rawstr_struct_type))
        s_cp = _rawstr_load_cp(builder, s_struct)
        s_data = _rawstr_load_data(builder, s_struct)

        lo_eff = _clamp_str_bound(builder, lo_arg, s_cp)
        hi_eff = _clamp_str_bound(builder, hi_arg, s_cp)
        span_cp = builder.sub(hi_eff, lo_eff)
        out_cp = builder.select(
            builder.icmp_signed(">", span_cp, zero64), span_cp, zero64
        )
        # ASCII fast path: code point index == byte offset - skip the
        # code point walks entirely
        is_ascii = builder.icmp_signed(
            "==", _rawstr_load_len(builder, s_struct), s_cp
        )
        ascii_block = self.rawstr_slice.append_basic_block("ascii")
        walk_block = self.rawstr_slice.append_basic_block("walk")
        join_block = self.rawstr_slice.append_basic_block("join")
        builder.cbranch(is_ascii, ascii_block, walk_block)

        builder.position_at_end(ascii_block)
        builder.branch(join_block)

        builder.position_at_end(walk_block)
        walked_lo = builder.call(self.rawstr_cp_off_at, [s_arg, lo_eff])
        walked_hi = builder.call(self.rawstr_cp_off_at, [s_arg, hi_eff])
        builder.branch(join_block)

        builder.position_at_end(join_block)
        off_lo = builder.phi(i64)
        off_lo.add_incoming(lo_eff, ascii_block)
        off_lo.add_incoming(walked_lo, walk_block)
        off_hi = builder.phi(i64)
        off_hi.add_incoming(hi_eff, ascii_block)
        off_hi.add_incoming(walked_hi, walk_block)
        # an inverted range is the empty string: off_lo may sit past
        # off_hi, so clamp the byte span by the code point span
        raw_span = builder.sub(off_hi, off_lo)
        out_len = builder.select(
            builder.icmp_signed(">", out_cp, zero64), raw_span, zero64
        )
        # malloc(0) may return null; keep the buffer valid for memcpy
        alloc_len = builder.select(
            builder.icmp_signed(">", out_len, zero64), out_len, one64
        )
        out_buf = builder.call(self.malloc, [alloc_len])
        builder.call(
            self.memcpy,
            [
                out_buf,
                builder.gep(s_data, [off_lo]),
                out_len,
                ir.const_(ir.IntType(1), 0),
            ],
        )
        slice_struct = self._build_rawstr(builder, out_len, out_len, out_buf, out_cp)
        builder.ret(builder.bitcast(slice_struct, i8p))

        # {i8*, i64} rawstr_slice_parts(i8* s, i64 lo, i64 hi) - the
        # slice's (data, len) without allocating anything; for
        # immediately-consumed positions (dict keys)
        self.rawstr_slice_parts = ir.func_(
            self.module,
            ir.FunctionType(
                ir.LiteralStructType([i8p, i64]), [i8p, i64, i64], False
            ), 'rawstr_slice_parts',

        )
        entry = self.rawstr_slice_parts.append_basic_block("entry")
        ascii_block = self.rawstr_slice_parts.append_basic_block("ascii")
        walk_block = self.rawstr_slice_parts.append_basic_block("walk")
        join_block = self.rawstr_slice_parts.append_basic_block("join")
        builder = ir.builder_(entry)
        s_arg, lo_arg, hi_arg = self.rawstr_slice_parts.args
        s_struct = builder.bitcast(s_arg, ir.PointerType(self.rawstr_struct_type))
        s_cp = _rawstr_load_cp(builder, s_struct)
        s_data = _rawstr_load_data(builder, s_struct)

        lo_eff = _clamp_str_bound(builder, lo_arg, s_cp)
        hi_eff = _clamp_str_bound(builder, hi_arg, s_cp)
        is_ascii = builder.icmp_signed(
            "==", _rawstr_load_len(builder, s_struct), s_cp
        )
        builder.cbranch(is_ascii, ascii_block, walk_block)

        builder.position_at_end(ascii_block)
        builder.branch(join_block)

        builder.position_at_end(walk_block)
        walked_lo = builder.call(self.rawstr_cp_off_at, [s_arg, lo_eff])
        walked_hi = builder.call(self.rawstr_cp_off_at, [s_arg, hi_eff])
        builder.branch(join_block)

        builder.position_at_end(join_block)
        off_lo = builder.phi(i64)
        off_lo.add_incoming(lo_eff, ascii_block)
        off_lo.add_incoming(walked_lo, walk_block)
        off_hi = builder.phi(i64)
        off_hi.add_incoming(hi_eff, ascii_block)
        off_hi.add_incoming(walked_hi, walk_block)
        span_cp = builder.sub(hi_eff, lo_eff)
        has_span = builder.icmp_signed(">", span_cp, zero64)
        raw_span = builder.sub(off_hi, off_lo)
        out_len = builder.select(has_span, raw_span, zero64)
        out_data = builder.select(
            has_span, builder.gep(s_data, [off_lo]), s_data
        )
        result = ir.const_(ir.LiteralStructType([i8p, i64]), ir.Undefined)
        result = builder.insert_value(result, out_data, 0)
        result = builder.insert_value(result, out_len, 1)
        builder.ret(result)

        # i1 rawstr_contains(i8* haystack, i8* needle) - substring scan;
        # the empty needle is contained (Python: "" in s is True)
        self.rawstr_contains = ir.func_(
            self.module, ir.FunctionType(ir.IntType(1), [i8p, i8p], False), 'rawstr_contains',

        )
        entry = self.rawstr_contains.append_basic_block("entry")
        len_check = self.rawstr_contains.append_basic_block("len_check")
        scan_cond = self.rawstr_contains.append_basic_block("contains_cond")
        scan_body = self.rawstr_contains.append_basic_block("contains_body")
        scan_step = self.rawstr_contains.append_basic_block("contains_step")
        hit_block = self.rawstr_contains.append_basic_block("contains_hit")
        miss_block = self.rawstr_contains.append_basic_block("contains_miss")
        builder = ir.builder_(entry)
        hay_arg, needle_arg = self.rawstr_contains.args
        hay_struct = builder.bitcast(hay_arg, ir.PointerType(self.rawstr_struct_type))
        needle_struct = builder.bitcast(
            needle_arg, ir.PointerType(self.rawstr_struct_type)
        )
        hay_len = _rawstr_load_len(builder, hay_struct)
        needle_len = _rawstr_load_len(builder, needle_struct)
        hay_data = _rawstr_load_data(builder, hay_struct)
        needle_data = _rawstr_load_data(builder, needle_struct)
        scan_idx_ptr = builder.alloca(i64, None, 'rsc_i')
        builder.store(zero64, scan_idx_ptr)
        needle_empty = builder.icmp_signed("==", needle_len, zero64)
        builder.cbranch(needle_empty, hit_block, len_check)

        builder.position_at_end(len_check)
        too_long = builder.icmp_signed(">", needle_len, hay_len)
        builder.cbranch(too_long, miss_block, scan_cond)

        builder.position_at_end(scan_cond)
        # i scans 0..hay_len-needle_len inclusive, so the limit is a
        # strict-less-than against last_start+1
        idx = builder.load(scan_idx_ptr)
        last_start = builder.sub(hay_len, needle_len)
        keep_going = builder.icmp_signed("<=", idx, last_start)
        builder.cbranch(keep_going, scan_body, miss_block)

        builder.position_at_end(scan_body)
        same = builder.icmp_signed(
            "==",
            builder.call(
                self.memcmp,
                [builder.gep(hay_data, [idx]), needle_data, needle_len],
            ),
            ir.const_(ir.IntType(32), 0),
        )
        builder.cbranch(same, hit_block, scan_step)

        builder.position_at_end(scan_step)
        builder.store(builder.add(idx, one64), scan_idx_ptr)
        builder.branch(scan_cond)

        builder.position_at_end(hit_block)
        builder.ret(ir.const_(ir.IntType(1), 1))

        builder.position_at_end(miss_block)
        builder.ret(ir.const_(ir.IntType(1), 0))

    def _emit_rawdict_probes(self):
        i64 = ir.IntType(64)
        i8p = ir.PointerType(ir.IntType(8))
        zero64 = ir.const_(i64, 0)
        one64 = ir.const_(i64, 1)


        # i1 rawdict_has(i8* d, i64 key) - probe without the KeyError panic
        self.rawdict_has = ir.func_(
            self.module, ir.FunctionType(ir.IntType(1), [i8p, i64], False), 'rawdict_has',

        )
        entry = self.rawdict_has.append_basic_block("entry")
        probe_test = self.rawdict_has.append_basic_block("probe_test")
        tomb_or_match = self.rawdict_has.append_basic_block("probe_tomb")
        match_check = self.rawdict_has.append_basic_block("probe_match")
        has_found = self.rawdict_has.append_basic_block("found")
        probe_step = self.rawdict_has.append_basic_block("probe_step")
        has_missing = self.rawdict_has.append_basic_block("missing")
        builder = ir.builder_(entry)
        dict_arg, key_arg = self.rawdict_has.args
        struct_ptr = builder.bitcast(dict_arg, ir.PointerType(self.raw_dict_struct_type))
        mask = builder.load(_struct_gep(builder, struct_ptr, 3))
        slot_ptr = builder.alloca(i64, None, 'rdh_slot')
        builder.store(builder.and_(key_arg, mask), slot_ptr)
        builder.branch(probe_test)

        builder.position_at_end(probe_test)
        table_now = builder.load(_struct_gep(builder, struct_ptr, 4))
        slot_now = builder.load(slot_ptr)
        slot_entry = builder.load(builder.gep(table_now, [slot_now]))
        is_empty = builder.icmp_signed("==", slot_entry, zero64)
        builder.cbranch(is_empty, has_missing, tomb_or_match)

        builder.position_at_end(tomb_or_match)
        is_tomb = builder.icmp_signed("==", slot_entry, ir.const_(i64, -1))
        builder.cbranch(is_tomb, probe_step, match_check)

        builder.position_at_end(match_check)
        entry_index = builder.sub(slot_entry, one64)
        keys_now = builder.load(_struct_gep(builder, struct_ptr, 5))
        stored_key = builder.load(builder.gep(keys_now, [entry_index]))
        is_match = builder.icmp_signed("==", stored_key, key_arg)
        builder.cbranch(is_match, has_found, probe_step)

        builder.position_at_end(has_found)
        builder.ret(ir.const_(ir.IntType(1), 1))

        builder.position_at_end(probe_step)
        mask_step = builder.load(_struct_gep(builder, struct_ptr, 3))
        builder.store(
            builder.and_(builder.add(slot_now, one64), mask_step), slot_ptr
        )
        builder.branch(probe_test)

        builder.position_at_end(has_missing)
        builder.ret(ir.const_(ir.IntType(1), 0))


        # i64 rawdict_get_or(i8* d, i64 key, i64 default_bits)
        self.rawdict_get_or = self._emit_rawdict_probe(
            "rawdict_get_or",
            i64,
            [i8p, i64, i64],
            lambda b, func, entry_index, _slot, _table: b.ret(
                self._rawdict_load_value_at(b, func, entry_index)
            ),
            lambda b, func: b.ret(func.args[2]),
        )

        # i64 rawdict_pop_or(i8* d, i64 key, i64 default_bits)
        self.rawdict_pop_or = self._emit_rawdict_probe(
            "rawdict_pop_or",
            i64,
            [i8p, i64, i64],
            self._rawdict_pop_or_hit,
            lambda b, func: b.ret(func.args[2]),
        )

        # i64 rawdict_setdefault(i8* d, i64 key, i64 value_bits)
        self.rawdict_setdefault = self._emit_rawdict_probe(
            "rawdict_setdefault",
            i64,
            [i8p, i64, i64],
            lambda b, func, entry_index, _slot, _table: b.ret(
                self._rawdict_load_value_at(b, func, entry_index)
            ),
            self._rawdict_setdefault_miss,
        )

        # i8* rawdict_int_slotof(i8* d, i64 key) - pointer to the
        # value's storage slot (must exist; entry() guarantees it)
        self.rawdict_int_slotof = self._emit_rawdict_probe(
            "rawdict_int_slotof", i8p, [i8p, i64], self._rawdict_slotof_hit, self._rawdict_slotof_miss
        )

        # i8* rawdict_int_entry(i8* d, i64 key, i64 default_bits) -
        # Rust's entry().or_insert(): one probe on the hit path; the
        # miss path inserts the default and re-probes (misses are the
        # rare first sighting of each key)
        self.rawdict_int_entry = self._emit_rawdict_probe(
            "rawdict_int_entry", i8p, [i8p, i64, i64],
            self._rawdict_slotof_hit, self._rawdict_int_entry_miss,
        )

        # void rawdict_clear(i8* d) - keep the table, drop every entry
        self.rawdict_clear = ir.func_(
            self.module, ir.FunctionType(ir.VoidType(), [i8p], False), 'rawdict_clear',

        )
        builder = ir.builder_(self.rawdict_clear.append_basic_block("entry"))
        (clear_arg,) = self.rawdict_clear.args
        clear_ptr = builder.bitcast(
            clear_arg, ir.PointerType(self.raw_dict_struct_type)
        )
        builder.store(zero64, _struct_gep(builder, clear_ptr, 0))
        builder.store(zero64, _struct_gep(builder, clear_ptr, 1))
        clear_mask = builder.load(_struct_gep(builder, clear_ptr, 3))
        builder.call(
            self.memset,
            [
                builder.bitcast(
                    builder.load(_struct_gep(builder, clear_ptr, 4)), i8p
                ),
                ir.const_(ir.IntType(8), 0),
                builder.mul(builder.add(clear_mask, one64), ir.const_(i64, 8)),
                ir.const_(ir.IntType(1), 0),
            ],
        )
        builder.ret_void()

    def _emit_rawlist_str_core(self):
        i32 = ir.IntType(32)
        i64 = ir.IntType(64)
        i8p = ir.PointerType(ir.IntType(8))
        zero32 = ir.const_(i32, 0)
        zero64 = ir.const_(i64, 0)
        one64 = ir.const_(i64, 1)


        # void rawlist_clear(i8* list) - keep capacity, drop elements
        self.rawlist_clear = ir.func_(
            self.module, ir.FunctionType(ir.VoidType(), [i8p], False), 'rawlist_clear',

        )
        builder = ir.builder_(self.rawlist_clear.append_basic_block("entry"))
        (rl_arg,) = self.rawlist_clear.args
        rl_ptr = builder.bitcast(
            rl_arg, ir.PointerType(self.raw_list_struct_type)
        )
        builder.store(
            zero64, builder.gep(rl_ptr, [zero32, ir.const_(i32, 0)])
        )
        builder.ret_void()

        # ---- str lists: list[str] ----
        # Same element-array layout as list[int] (8-byte slots holding
        # rawstr pointers). The LIST owns a copy of every element
        # (rawstr_copy on push/set); readers receive their own copy
        # (an element read out is owned by the reading slot), so
        # overwrite and scope drops free exactly what the list owns.

        # void rawlist_str_push(i8* list, i8* s) - copies the string in
        self.rawlist_str_push = ir.func_(
            self.module,
            ir.FunctionType(i64, [i8p, i8p], False), 'rawlist_str_push',

        )
        entry = self.rawlist_str_push.append_basic_block("entry")
        grow_block = self.rawlist_str_push.append_basic_block("grow")
        copy_block = self.rawlist_str_push.append_basic_block("grow_copy")
        do_push = self.rawlist_str_push.append_basic_block("do_push")
        builder = ir.builder_(entry)
        list_arg, elem_arg = self.rawlist_str_push.args
        struct_ptr = builder.bitcast(
            list_arg, ir.PointerType(self.raw_list_struct_type)
        )
        length = builder.load(_struct_gep(builder, struct_ptr, 0))
        capacity = builder.load(_struct_gep(builder, struct_ptr, 1))
        builder.cbranch(
            builder.icmp_signed("==", length, capacity), grow_block, do_push
        )

        builder.position_at_end(grow_block)
        new_capacity = builder.mul(capacity, ir.const_(i64, 2))
        fresh = builder.call(
            self.malloc,
            [builder.mul(new_capacity, ir.const_(i64, 8))],
        )
        builder.cbranch(
            builder.icmp_signed(">", length, zero64), copy_block, do_push
        )

        builder.position_at_end(copy_block)
        old_items = builder.load(_struct_gep(builder, struct_ptr, 2))
        builder.call(
            self.memcpy,
            [
                fresh,
                old_items,
                builder.mul(length, ir.const_(i64, 8)),
                ir.const_(ir.IntType(1), 0),
            ],
        )
        builder.store(new_capacity, _struct_gep(builder, struct_ptr, 1))
        builder.store(fresh, _struct_gep(builder, struct_ptr, 2))
        builder.branch(do_push)

        builder.position_at_end(do_push)
        items = builder.load(_struct_gep(builder, struct_ptr, 2))
        length_now = builder.load(_struct_gep(builder, struct_ptr, 0))
        items_i64 = builder.bitcast(items, ir.PointerType(i64))
        owned = builder.call(self.rawstr_copy, [elem_arg])
        builder.store(
            builder.ptrtoint(owned, i64), builder.gep(items_i64, [length_now])
        )
        new_length = builder.add(length_now, one64)
        builder.store(new_length, _struct_gep(builder, struct_ptr, 0))
        builder.ret(new_length)

        # i8* rawlist_str_join(i8* list, i8* sep) - one allocation for
        # sep.join(parts); two passes: size, then copy
        self.rawlist_str_join = ir.func_(
            self.module,
            ir.FunctionType(i8p, [i8p, i8p], False), 'rawlist_str_join',

        )
        f_join = self.rawlist_str_join
        join_entry = f_join.append_basic_block("entry")
        join_size_cond = f_join.append_basic_block("join_size_cond")
        join_size = f_join.append_basic_block("join_size")
        join_alloc = f_join.append_basic_block("join_alloc")
        join_copy_cond = f_join.append_basic_block("join_copy_cond")
        join_body = f_join.append_basic_block("join_body")
        join_done = f_join.append_basic_block("join_done")
        jb = ir.builder_(join_entry)
        join_list, join_sep = f_join.args
        join_struct = jb.bitcast(
            join_list, ir.PointerType(self.raw_list_struct_type)
        )
        join_count = jb.load(_struct_gep(jb, join_struct, 0))
        sep_struct = jb.bitcast(join_sep, ir.PointerType(self.rawstr_struct_type))
        sep_len = jb.load(_struct_gep(jb, sep_struct, 0))
        sep_data = jb.load(_struct_gep(jb, sep_struct, 2))
        size_ptr = jb.alloca(i64, None, 'join_total')
        jb.store(zero64, size_ptr)
        size_i_ptr = jb.alloca(i64, None, 'join_si')
        jb.store(zero64, size_i_ptr)
        out_ptr = jb.alloca(i8p, None, 'join_out')
        jb.branch(join_size_cond)

        jb.position_at_end(join_size_cond)
        si = jb.load(size_i_ptr)
        jb.cbranch(jb.icmp_signed("<", si, join_count), join_size, join_alloc)

        jb.position_at_end(join_size)
        item_struct = jb.bitcast(
            self._join_item_at(jb, join_struct, si), ir.PointerType(self.rawstr_struct_type)
        )
        item_len = jb.load(_struct_gep(jb, item_struct, 0))
        total_now = jb.load(size_ptr)
        with_sep = jb.add(total_now, item_len)
        not_last = jb.icmp_signed("<", jb.add(si, one64), join_count)
        with_sep = jb.select(not_last, jb.add(with_sep, sep_len), with_sep)
        jb.store(with_sep, size_ptr)
        jb.store(jb.add(si, one64), size_i_ptr)
        jb.branch(join_size_cond)

        jb.position_at_end(join_alloc)
        join_total = jb.load(size_ptr)
        join_buf = jb.call(self.malloc, [join_total])
        jb.store(join_buf, out_ptr)
        jb.store(zero64, size_i_ptr)
        jb.branch(join_copy_cond)

        jb.position_at_end(join_copy_cond)
        ci = jb.load(size_i_ptr)
        jb.cbranch(jb.icmp_signed("<", ci, join_count), join_body, join_done)

        jb.position_at_end(join_body)
        c_not_first = jb.icmp_signed(">", ci, zero64)
        write_at = jb.load(out_ptr)
        write_at = jb.select(
            c_not_first, jb.gep(write_at, [sep_len]), write_at
        )
        sep_blk = f_join.append_basic_block("join_sepblk")
        item_blk = f_join.append_basic_block("join_itemblk")
        jb.cbranch(c_not_first, sep_blk, item_blk)
        jb.position_at_end(sep_blk)
        jb.call(
            self.memcpy,
            [jb.load(out_ptr), sep_data, sep_len, ir.const_(ir.IntType(1), 0)],
        )
        jb.branch(item_blk)
        jb.position_at_end(item_blk)
        c_item = jb.bitcast(
            self._join_item_at(jb, join_struct, ci), ir.PointerType(self.rawstr_struct_type)
        )
        c_item_data = jb.load(_struct_gep(jb, c_item, 2))
        c_item_len = jb.load(_struct_gep(jb, c_item, 0))
        jb.call(
            self.memcpy,
            [write_at, c_item_data, c_item_len, ir.const_(ir.IntType(1), 0)],
        )
        jb.store(jb.gep(write_at, [c_item_len]), out_ptr)
        jb.store(jb.add(ci, one64), size_i_ptr)
        jb.branch(join_copy_cond)

        jb.position_at_end(join_done)
        cp_total = jb.call(self.rawutf8_cp_count, [join_buf, join_total])
        join_mem = jb.call(self.malloc, [ir.const_(i64, 32)])
        join_result = jb.bitcast(
            join_mem, ir.PointerType(self.rawstr_struct_type)
        )
        jb.store(join_total, _struct_gep(jb, join_result, 0))
        jb.store(join_total, _struct_gep(jb, join_result, 1))
        jb.store(join_buf, _struct_gep(jb, join_result, 2))
        jb.store(cp_total, _struct_gep(jb, join_result, 3))
        jb.ret(jb.bitcast(join_result, i8p))

        # i8* rawlist_str_pop(i8* list) - drops the slot and returns a
        # fresh copy (the popped value outlives the list)
        self.rawlist_str_pop = ir.func_(
            self.module, ir.FunctionType(i8p, [i8p], False), 'rawlist_str_pop'
        )
        entry = self.rawlist_str_pop.append_basic_block("entry")
        empty_block = self.rawlist_str_pop.append_basic_block("pop_empty")
        ok_block = self.rawlist_str_pop.append_basic_block("pop_ok")
        builder = ir.builder_(entry)
        struct_ptr = builder.bitcast(
            self.rawlist_str_pop.args[0], ir.PointerType(self.raw_list_struct_type)
        )
        length = builder.load(_struct_gep(builder, struct_ptr, 0))
        builder.cbranch(
            builder.icmp_signed("==", length, zero64), empty_block, ok_block
        )

        builder.position_at_end(empty_block)
        msg = self._create_global_string_with_builder(
            "IndexError: pop from empty list", builder
        )
        self._emit_panic(builder, msg)

        builder.position_at_end(ok_block)
        items = builder.load(_struct_gep(builder, struct_ptr, 2))
        last_index = builder.sub(length, one64)
        items_i64 = builder.bitcast(items, ir.PointerType(i64))
        slot = builder.gep(items_i64, [last_index])
        bits = builder.load(slot)
        copy = builder.call(
            self.rawstr_copy, [builder.inttoptr(bits, i8p)]
        )
        builder.call(self.rawstr_free, [builder.inttoptr(bits, i8p)])
        builder.store(zero64, slot)
        builder.store(last_index, _struct_gep(builder, struct_ptr, 0))
        builder.ret(copy)

        # ---------- lexer-oriented string builtins (self-hosting) ----------


    def _emit_rawstr_text(self):
        i32 = ir.IntType(32)
        i64 = ir.IntType(64)
        i8p = ir.PointerType(ir.IntType(8))
        zero64 = ir.const_(i64, 0)
        one64 = ir.const_(i64, 1)
        b8 = ir.IntType(8)


        # i64 rawstr_ord(i8* s) - code point of a one-character string
        self.rawstr_ord = ir.func_(
            self.module, ir.FunctionType(i64, [i8p], False), 'rawstr_ord'
        )
        f = self.rawstr_ord
        entry = f.append_basic_block("entry")
        ord_panic = f.append_basic_block("ord_panic")
        ord_ok = f.append_basic_block("ord_ok")
        ord_ascii = f.append_basic_block("ord_ascii")
        ord_multi = f.append_basic_block("ord_multi")
        ord_two = f.append_basic_block("ord_two")
        ord_more = f.append_basic_block("ord_more")
        ord_three = f.append_basic_block("ord_three")
        ord_four = f.append_basic_block("ord_four")
        ord_join = f.append_basic_block("ord_join")
        builder = ir.builder_(entry)
        (ord_s,) = f.args
        ord_struct = builder.bitcast(ord_s, ir.PointerType(self.rawstr_struct_type))
        builder.cbranch(
            builder.icmp_signed("==", _rawstr_load_cp(builder, ord_struct), one64),
            ord_ok,
            ord_panic,
        )

        builder.position_at_end(ord_panic)
        ord_msg = self._create_global_string_with_builder(
            "TypeError: ord() expected a character", builder
        )
        self._emit_panic(builder, ord_msg)

        builder.position_at_end(ord_ok)
        ord_data = _rawstr_load_data(builder, ord_struct)
        b0_8 = builder.load(builder.gep(ord_data, [zero64]))
        b0 = builder.zext(b0_8, i64)
        builder.cbranch(
            builder.icmp_signed("<", b0, ir.const_(i64, 0x80)),
            ord_ascii,
            ord_multi,
        )

        builder.position_at_end(ord_ascii)
        builder.ret(b0)

        builder.position_at_end(ord_multi)
        seq = self._emit_seq_len(builder, b0_8)
        builder.cbranch(
            builder.icmp_signed("==", seq, ir.const_(i64, 2)),
            ord_two,
            ord_more,
        )

        builder.position_at_end(ord_two)
        cp2 = builder.or_(
            builder.shl(builder.and_(b0, ir.const_(i64, 0x1F)), ir.const_(i64, 6)),
            builder.and_(_load_byte(builder, ord_data, 1), ir.const_(i64, 0x3F)),
        )
        builder.branch(ord_join)

        builder.position_at_end(ord_more)
        builder.cbranch(
            builder.icmp_signed("==", seq, ir.const_(i64, 3)),
            ord_three,
            ord_four,
        )

        builder.position_at_end(ord_three)
        cp3 = builder.or_(
            builder.or_(
                builder.shl(
                    builder.and_(b0, ir.const_(i64, 0x0F)),
                    ir.const_(i64, 12),
                ),
                builder.shl(
                    builder.and_(_load_byte(builder, ord_data, 1), ir.const_(i64, 0x3F)),
                    ir.const_(i64, 6),
                ),
            ),
            builder.and_(_load_byte(builder, ord_data, 2), ir.const_(i64, 0x3F)),
        )
        builder.branch(ord_join)

        builder.position_at_end(ord_four)
        cp4 = builder.or_(
            builder.or_(
                builder.shl(
                    builder.and_(b0, ir.const_(i64, 0x07)),
                    ir.const_(i64, 18),
                ),
                builder.shl(
                    builder.and_(_load_byte(builder, ord_data, 1), ir.const_(i64, 0x3F)),
                    ir.const_(i64, 12),
                ),
            ),
            builder.or_(
                builder.shl(
                    builder.and_(_load_byte(builder, ord_data, 2), ir.const_(i64, 0x3F)),
                    ir.const_(i64, 6),
                ),
                builder.and_(_load_byte(builder, ord_data, 3), ir.const_(i64, 0x3F)),
            ),
        )
        builder.branch(ord_join)

        builder.position_at_end(ord_join)
        ord_result = builder.phi(i64)
        ord_result.add_incoming(cp2, ord_two)
        ord_result.add_incoming(cp3, ord_three)
        ord_result.add_incoming(cp4, ord_four)
        builder.ret(ord_result)

        # i64 view_ord(i8* data, i64 seq) - decode the UTF-8 sequence a
        # char view points at; seq is the sequence length, no allocation
        self.view_ord = ir.func_(
            self.module, ir.FunctionType(i64, [i8p, i64], False), 'view_ord'
        )
        f = self.view_ord
        v_entry = f.append_basic_block("entry")
        v_one = f.append_basic_block("v_one")
        v_two = f.append_basic_block("v_two")
        v_more = f.append_basic_block("v_more")
        v_three = f.append_basic_block("v_three")
        v_four = f.append_basic_block("v_four")
        v_join = f.append_basic_block("v_join")
        vb = ir.builder_(v_entry)
        (v_data, v_seq) = f.args

        vb.cbranch(
            vb.icmp_signed("==", v_seq, one64), v_one, v_two
        )
        vb.position_at_end(v_one)
        vb.ret(_load_byte(vb, v_data, 0))
        vb.position_at_end(v_two)
        v_b0 = _load_byte(vb, v_data, 0)
        v_c1 = vb.and_(_load_byte(vb, v_data, 1), ir.const_(i64, 0x3F))
        v_cp2 = vb.or_(
            vb.shl(vb.and_(v_b0, ir.const_(i64, 0x1F)), ir.const_(i64, 6)),
            v_c1,
        )
        vb.cbranch(
            vb.icmp_signed("==", v_seq, ir.const_(i64, 2)), v_join, v_more
        )
        vb.position_at_end(v_more)
        v_c2 = vb.and_(_load_byte(vb, v_data, 2), ir.const_(i64, 0x3F))
        v_cp3 = vb.or_(
            vb.or_(
                vb.shl(vb.and_(v_b0, ir.const_(i64, 0x0F)), ir.const_(i64, 12)),
                vb.shl(v_c1, ir.const_(i64, 6)),
            ),
            v_c2,
        )
        vb.cbranch(
            vb.icmp_signed("==", v_seq, ir.const_(i64, 3)), v_three, v_four
        )
        vb.position_at_end(v_three)
        vb.branch(v_join)
        vb.position_at_end(v_four)
        v_cp4 = vb.or_(
            vb.or_(
                vb.shl(vb.and_(v_b0, ir.const_(i64, 0x07)), ir.const_(i64, 18)),
                vb.shl(v_c1, ir.const_(i64, 12)),
            ),
            vb.or_(
                vb.shl(v_c2, ir.const_(i64, 6)),
                vb.and_(_load_byte(vb, v_data, 3), ir.const_(i64, 0x3F)),
            ),
        )
        vb.branch(v_join)
        vb.position_at_end(v_join)
        v_phi = vb.phi(i64)
        v_phi.add_incoming(v_cp2, v_two)
        v_phi.add_incoming(v_cp3, v_three)
        v_phi.add_incoming(v_cp4, v_four)
        vb.ret(v_phi)

        # i8* rawstr_chr(i64 cp) - one-character string from a code point
        self.rawstr_chr = ir.func_(
            self.module, ir.FunctionType(i8p, [i64], False), 'rawstr_chr'
        )
        f = self.rawstr_chr
        entry = f.append_basic_block("entry")
        chr_panic = f.append_basic_block("chr_panic")
        chr_ok = f.append_basic_block("chr_ok")
        chr_one = f.append_basic_block("chr_one")
        chr_more1 = f.append_basic_block("chr_more1")
        chr_two = f.append_basic_block("chr_two")
        chr_more2 = f.append_basic_block("chr_more2")
        chr_three = f.append_basic_block("chr_three")
        chr_four = f.append_basic_block("chr_four")
        chr_make = f.append_basic_block("chr_make")
        builder = ir.builder_(entry)
        (chr_cp,) = f.args
        in_range = builder.and_(
            builder.icmp_signed(">=", chr_cp, zero64),
            builder.icmp_signed("<=", chr_cp, ir.const_(i64, 0x10FFFF)),
        )
        builder.cbranch(in_range, chr_ok, chr_panic)

        builder.position_at_end(chr_panic)
        chr_msg = self._create_global_string_with_builder(
            "ValueError: chr() arg out of range", builder
        )
        self._emit_panic(builder, chr_msg)

        builder.position_at_end(chr_ok)
        chr_buf = builder.alloca(b8, ir.const_(i32, 4), 'chr_buf')
        builder.cbranch(
            builder.icmp_signed("<", chr_cp, ir.const_(i64, 0x80)),
            chr_one,
            chr_more1,
        )

        builder.position_at_end(chr_one)
        _chr_store(builder, chr_buf, 0, chr_cp)
        builder.branch(chr_make)

        builder.position_at_end(chr_more1)
        builder.cbranch(
            builder.icmp_signed("<", chr_cp, ir.const_(i64, 0x800)),
            chr_two,
            chr_more2,
        )

        builder.position_at_end(chr_two)
        _chr_store(builder, chr_buf, 0, builder.or_(ir.const_(i64, 0xC0), builder.lshr(chr_cp, ir.const_(i64, 6))))
        _chr_store(builder, chr_buf, 1, builder.or_(ir.const_(i64, 0x80), builder.and_(chr_cp, ir.const_(i64, 0x3F))))
        builder.branch(chr_make)

        builder.position_at_end(chr_more2)
        builder.cbranch(
            builder.icmp_signed("<", chr_cp, ir.const_(i64, 0x10000)),
            chr_three,
            chr_four,
        )

        builder.position_at_end(chr_three)
        _chr_store(builder, chr_buf, 0, builder.or_(ir.const_(i64, 0xE0), builder.lshr(chr_cp, ir.const_(i64, 12))))
        _chr_store(builder, chr_buf, 1, builder.or_(ir.const_(i64, 0x80), builder.and_(builder.lshr(chr_cp, ir.const_(i64, 6)), ir.const_(i64, 0x3F))))
        _chr_store(builder, chr_buf, 2, builder.or_(ir.const_(i64, 0x80), builder.and_(chr_cp, ir.const_(i64, 0x3F))))
        builder.branch(chr_make)

        builder.position_at_end(chr_four)
        _chr_store(builder, chr_buf, 0, builder.or_(ir.const_(i64, 0xF0), builder.lshr(chr_cp, ir.const_(i64, 18))))
        _chr_store(builder, chr_buf, 1, builder.or_(ir.const_(i64, 0x80), builder.and_(builder.lshr(chr_cp, ir.const_(i64, 12)), ir.const_(i64, 0x3F))))
        _chr_store(builder, chr_buf, 2, builder.or_(ir.const_(i64, 0x80), builder.and_(builder.lshr(chr_cp, ir.const_(i64, 6)), ir.const_(i64, 0x3F))))
        _chr_store(builder, chr_buf, 3, builder.or_(ir.const_(i64, 0x80), builder.and_(chr_cp, ir.const_(i64, 0x3F))))
        builder.branch(chr_make)

        builder.position_at_end(chr_make)
        chr_n = builder.phi(i64)
        chr_n.add_incoming(one64, chr_one)
        chr_n.add_incoming(ir.const_(i64, 2), chr_two)
        chr_n.add_incoming(ir.const_(i64, 3), chr_three)
        chr_n.add_incoming(ir.const_(i64, 4), chr_four)
        builder.ret(builder.call(self.rawstr_new_copy, [chr_buf, chr_n]))

        # i8* rawstr_strip(i8* s) - trim ASCII whitespace at both ends
        self.rawstr_strip = ir.func_(
            self.module, ir.FunctionType(i8p, [i8p], False), 'rawstr_strip'
        )
        f = self.rawstr_strip
        entry = f.append_basic_block("entry")
        lo_cond = f.append_basic_block("strip_lo_cond")
        lo_body = f.append_basic_block("strip_lo_body")
        hi_cond = f.append_basic_block("strip_hi_cond")
        hi_body = f.append_basic_block("strip_hi_body")
        strip_done = f.append_basic_block("strip_done")
        builder = ir.builder_(entry)
        (strip_s,) = f.args
        strip_struct = builder.bitcast(strip_s, ir.PointerType(self.rawstr_struct_type))
        strip_data = _rawstr_load_data(builder, strip_struct)
        strip_len = _rawstr_load_len(builder, strip_struct)
        lo_ptr = builder.alloca(i64, None, 'strip_lo')
        hi_ptr = builder.alloca(i64, None, 'strip_hi')
        builder.store(zero64, lo_ptr)
        builder.store(strip_len, hi_ptr)
        builder.branch(lo_cond)

        builder.position_at_end(lo_cond)
        lo = builder.load(lo_ptr)
        hi = builder.load(hi_ptr)
        lo_in = builder.icmp_signed("<", lo, hi)
        lo_byte = builder.load(builder.gep(strip_data, [lo]))
        lo_ws = _is_ws_byte(builder, lo_byte)
        builder.cbranch(builder.and_(lo_in, lo_ws), lo_body, hi_cond)

        builder.position_at_end(lo_body)
        builder.store(builder.add(lo, one64), lo_ptr)
        builder.branch(lo_cond)

        builder.position_at_end(hi_cond)
        hi = builder.load(hi_ptr)
        lo = builder.load(lo_ptr)
        hi_in = builder.icmp_signed(">", hi, lo)
        hi_byte = builder.load(
            builder.gep(strip_data, [builder.sub(hi, one64)])
        )
        hi_ws = _is_ws_byte(builder, hi_byte)
        builder.cbranch(builder.and_(hi_in, hi_ws), hi_body, strip_done)

        builder.position_at_end(hi_body)
        builder.store(builder.sub(hi, one64), hi_ptr)
        builder.branch(hi_cond)

        builder.position_at_end(strip_done)
        lo = builder.load(lo_ptr)
        hi = builder.load(hi_ptr)
        builder.ret(
            builder.call(
                self.rawstr_new_copy,
                [builder.gep(strip_data, [lo]), builder.sub(hi, lo)],
            )
        )

        # i1 rawstr_starts_with / rawstr_ends_with(i8* s, i8* p, i64 plen)
        self.rawstr_starts_with = self._emit_affix("rawstr_starts_with", True)
        self.rawstr_ends_with = self._emit_affix("rawstr_ends_with", False)
        self._emit_str_range_helpers()
        self._emit_numeric_parse()
        self._create_boxed_affix()

        # i1 rawstr_isdigit / rawstr_isalpha / rawstr_isspace(i8* s):
        # Python semantics = non-empty and every byte qualifies. ASCII is
        # precise; bytes >= 0x80 (non-ASCII code points) count as alpha.
        self.rawstr_isdigit = self._emit_classify("rawstr_isdigit", _pred_digit)
        self.rawstr_isalpha = self._emit_classify("rawstr_isalpha", _pred_alpha)
        self.rawstr_isspace = self._emit_classify("rawstr_isspace", _is_ws_byte)

        # i8* rawstr_split_ws(i8* s) -> rawlist - whitespace-run split
        # with empty-string suppression (Python s.split())
        self.rawstr_split_ws = ir.func_(
            self.module, ir.FunctionType(i8p, [i8p], False), 'rawstr_split_ws'
        )
        f = self.rawstr_split_ws
        entry = f.append_basic_block("entry")
        sw_cond = f.append_basic_block("sw_cond")
        sw_body = f.append_basic_block("sw_body")
        sw_ws = f.append_basic_block("sw_ws")
        sw_push = f.append_basic_block("sw_push")
        sw_skip = f.append_basic_block("sw_skip")
        sw_adv = f.append_basic_block("sw_adv")
        sw_tail = f.append_basic_block("sw_tail")
        sw_tail_push = f.append_basic_block("sw_tail_push")
        sw_done = f.append_basic_block("sw_done")
        builder = ir.builder_(entry)
        (sw_s,) = f.args
        sw_struct = builder.bitcast(sw_s, ir.PointerType(self.rawstr_struct_type))
        sw_data = _rawstr_load_data(builder, sw_struct)
        sw_len = _rawstr_load_len(builder, sw_struct)
        sw_result = builder.call(self.rawlist_new, [ir.const_(i64, 8)])
        i_ptr = builder.alloca(i64, None, 'sw_i')
        start_ptr = builder.alloca(i64, None, 'sw_start')
        builder.store(zero64, i_ptr)
        builder.store(zero64, start_ptr)
        builder.branch(sw_cond)

        builder.position_at_end(sw_cond)
        builder.cbranch(
            builder.icmp_signed("<", builder.load(i_ptr), sw_len),
            sw_body,
            sw_tail,
        )

        builder.position_at_end(sw_body)
        i_val = builder.load(i_ptr)
        byte = builder.load(builder.gep(sw_data, [i_val]))
        builder.cbranch(_is_ws_byte(builder, byte), sw_ws, sw_adv)

        builder.position_at_end(sw_ws)
        # token ends here iff it is non-empty
        builder.cbranch(
            builder.icmp_signed("<", builder.load(start_ptr), i_val),
            sw_push,
            sw_skip,
        )

        builder.position_at_end(sw_push)
        token = builder.call(
            self.rawstr_new_copy,
            [
                builder.gep(sw_data, [builder.load(start_ptr)]),
                builder.sub(i_val, builder.load(start_ptr)),
            ],
        )
        builder.call(self.rawlist_str_push, [sw_result, token])
        builder.call(self.rawstr_free, [token])
        builder.branch(sw_skip)

        builder.position_at_end(sw_skip)
        builder.store(builder.add(i_val, one64), i_ptr)
        builder.store(builder.add(i_val, one64), start_ptr)
        builder.branch(sw_cond)

        builder.position_at_end(sw_adv)
        builder.store(builder.add(i_val, one64), i_ptr)
        builder.branch(sw_cond)

        builder.position_at_end(sw_tail)
        tail_start = builder.load(start_ptr)
        builder.cbranch(
            builder.icmp_signed("<", tail_start, sw_len),
            sw_tail_push,
            sw_done,
        )

        builder.position_at_end(sw_tail_push)
        tail_token = builder.call(
            self.rawstr_new_copy,
            [
                builder.gep(sw_data, [tail_start]),
                builder.sub(sw_len, tail_start),
            ],
        )
        builder.call(self.rawlist_str_push, [sw_result, tail_token])
        builder.call(self.rawstr_free, [tail_token])
        builder.branch(sw_done)

        builder.position_at_end(sw_done)
        builder.ret(sw_result)

        # i8* rawstr_split_sep(i8* s, i8* sep, i64 slen) -> rawlist -
        # literal separator split (Python s.split(sep)); empty sep panics
        self.rawstr_split_sep = ir.func_(
            self.module,
            ir.FunctionType(i8p, [i8p, i8p, i64], False), 'rawstr_split_sep',

        )
        f = self.rawstr_split_sep
        entry = f.append_basic_block("entry")
        ss_panic = f.append_basic_block("ss_panic")
        ss_cond = f.append_basic_block("ss_cond")
        ss_try = f.append_basic_block("ss_try")
        ss_mcond = f.append_basic_block("ss_mcond")
        ss_mbody = f.append_basic_block("ss_mbody")
        ss_mcmp = f.append_basic_block("ss_mcmp")
        ss_mnext = f.append_basic_block("ss_mnext")
        ss_match = f.append_basic_block("ss_match")
        ss_adv = f.append_basic_block("ss_adv")
        ss_tail = f.append_basic_block("ss_tail")
        builder = ir.builder_(entry)
        ss_s, sep_data, sep_len = f.args
        ss_struct = builder.bitcast(ss_s, ir.PointerType(self.rawstr_struct_type))
        ss_data = _rawstr_load_data(builder, ss_struct)
        ss_len = _rawstr_load_len(builder, ss_struct)
        builder.cbranch(
            builder.icmp_signed("==", sep_len, zero64), ss_panic, ss_cond
        )

        builder.position_at_end(ss_panic)
        ss_msg = self._create_global_string_with_builder(
            "ValueError: empty separator", builder
        )
        self._emit_panic(builder, ss_msg)

        builder.position_at_end(ss_cond)
        ss_result = builder.call(self.rawlist_new, [ir.const_(i64, 8)])
        i_ptr = builder.alloca(i64, None, 'ss_i')
        start_ptr = builder.alloca(i64, None, 'ss_start')
        j_ptr = builder.alloca(i64, None, 'ss_j')
        builder.store(zero64, i_ptr)
        builder.store(zero64, start_ptr)
        builder.branch(ss_try)

        # while i + slen <= len: try a match at i; else finish
        builder.position_at_end(ss_try)
        i_val = builder.load(i_ptr)
        can_match = builder.icmp_signed(
            "<=", builder.add(i_val, sep_len), ss_len
        )
        builder.cbranch(can_match, ss_mcond, ss_tail)

        builder.position_at_end(ss_mcond)
        builder.store(zero64, j_ptr)
        builder.branch(ss_mbody)

        builder.position_at_end(ss_mbody)
        j_val = builder.load(j_ptr)
        builder.cbranch(
            builder.icmp_signed("<", j_val, sep_len), ss_mcmp, ss_match
        )

        builder.position_at_end(ss_mcmp)
        my_byte = builder.load(
            builder.gep(ss_data, [builder.add(builder.load(i_ptr), j_val)])
        )
        sep_byte = builder.load(builder.gep(sep_data, [j_val]))
        builder.cbranch(
            builder.icmp_signed("==", my_byte, sep_byte), ss_mnext, ss_adv
        )

        builder.position_at_end(ss_mnext)
        builder.store(builder.add(j_val, one64), j_ptr)
        builder.branch(ss_mbody)

        builder.position_at_end(ss_match)
        # token [start, i); resume after the separator
        i_now = builder.load(i_ptr)
        token = builder.call(
            self.rawstr_new_copy,
            [
                builder.gep(ss_data, [builder.load(start_ptr)]),
                builder.sub(i_now, builder.load(start_ptr)),
            ],
        )
        builder.call(self.rawlist_str_push, [ss_result, token])
        builder.call(self.rawstr_free, [token])
        past = builder.add(i_now, sep_len)
        builder.store(past, i_ptr)
        builder.store(past, start_ptr)
        builder.branch(ss_try)

        builder.position_at_end(ss_adv)
        builder.store(builder.add(builder.load(i_ptr), one64), i_ptr)
        builder.branch(ss_try)

        builder.position_at_end(ss_tail)
        tail_token = builder.call(
            self.rawstr_new_copy,
            [
                builder.gep(ss_data, [builder.load(start_ptr)]),
                builder.sub(ss_len, builder.load(start_ptr)),
            ],
        )
        builder.call(self.rawlist_str_push, [ss_result, tail_token])
        builder.call(self.rawstr_free, [tail_token])
        builder.ret(ss_result)

    def _emit_rawstr_replace(self):
        # i8* rawstr_replace(i8* s, i8* old, i8* new) - Python
        # str.replace for a non-empty pattern (an empty pattern returns
        # s unchanged - Python's interleave semantics not modeled)
        i64 = ir.IntType(64)
        i8p = ir.PointerType(ir.IntType(8))
        zero64 = ir.const_(i64, 0)
        one64 = ir.const_(i64, 1)
        self.rawstr_replace = ir.func_(
            self.module,
            ir.FunctionType(i8p, [i8p, i8p, i64, i8p, i64], False),
            'rawstr_replace',
        )
        f = self.rawstr_replace
        entry = f.append_basic_block("entry")
        rp_empty = f.append_basic_block("rp_empty")
        rp_init = f.append_basic_block("rp_init")
        rp_cond = f.append_basic_block("rp_cond")
        rp_mcond = f.append_basic_block("rp_mcond")
        rp_mbody = f.append_basic_block("rp_mbody")
        rp_mcmp = f.append_basic_block("rp_mcmp")
        rp_mnext = f.append_basic_block("rp_mnext")
        rp_match = f.append_basic_block("rp_match")
        rp_adv = f.append_basic_block("rp_adv")
        rp_tail = f.append_basic_block("rp_tail")
        builder = ir.builder_(entry)
        s_arg, old_data, o_len, new_data, new_len = f.args
        s_struct = builder.bitcast(s_arg, ir.PointerType(self.rawstr_struct_type))
        s_data = _rawstr_load_data(builder, s_struct)
        s_len = _rawstr_load_len(builder, s_struct)
        builder.cbranch(
            builder.icmp_signed("==", o_len, zero64), rp_empty, rp_init
        )

        builder.position_at_end(rp_empty)
        # an EMPTY pattern interleaves new at EVERY code point boundary,
        # both ends included: "abc".replace("", "-") is "-a-b-c-",
        # "".replace("", "-") is "-", replace("", "") is a fresh copy.
        # Returning the receiver here was doubly wrong: the caller frees
        # the receiver temp after the call, so the answer dangled (len 0)
        acc0 = builder.call(self.rawstr_new_copy, [new_data, new_len])
        rp_acc = builder.alloca(i8p, None, 'rp_eacc')
        builder.store(acc0, rp_acc)
        rp_i = builder.alloca(i64, None, 'rp_ei')
        rp_seg = builder.alloca(i64, None, 'rp_eseg')
        builder.store(zero64, rp_i)
        builder.store(zero64, rp_seg)
        rp_lcond = f.append_basic_block("rp_lcond")
        rp_lbody = f.append_basic_block("rp_lbody")
        rp_lsep = f.append_basic_block("rp_lsep")
        rp_ladv = f.append_basic_block("rp_ladv")
        rp_ltail = f.append_basic_block("rp_ltail")
        rp_lapp = f.append_basic_block("rp_lapp")
        rp_lfin = f.append_basic_block("rp_lfin")
        builder.branch(rp_lcond)

        builder.position_at_end(rp_lcond)
        i_now = builder.load(rp_i)
        builder.cbranch(
            builder.icmp_signed("<", i_now, s_len), rp_lbody, rp_ltail
        )

        builder.position_at_end(rp_lbody)
        i_b = builder.load(rp_i)
        byte_v = builder.load(builder.gep(s_data, [i_b]))
        is_lead = builder.icmp_signed(
            "!=",
            builder.and_(byte_v, ir.const_(ir.IntType(8), 0xC0)),
            ir.const_(ir.IntType(8), 0x80),
        )
        # i == 0 is the first boundary (handled by the initial separator)
        is_first = builder.icmp_signed("==", i_b, zero64)
        bnd = builder.and_(is_lead, builder.not_(is_first))
        builder.cbranch(bnd, rp_lsep, rp_ladv)

        builder.position_at_end(rp_lsep)
        a_now = builder.load(rp_acc)
        seg_now = builder.load(rp_seg)
        # the accumulator is a fresh rawstr_new_copy block, so the
        # append's answer is a_now itself (a pooled block would answer
        # a fresh one)
        builder.call(self.rawstr_append, [
            a_now,
            builder.gep(s_data, [seg_now]),
            builder.sub(i_b, seg_now),
        ])
        builder.call(self.rawstr_append, [a_now, new_data, new_len])
        builder.store(i_b, rp_seg)
        builder.branch(rp_ladv)

        builder.position_at_end(rp_ladv)
        builder.store(builder.add(builder.load(rp_i), one64), rp_i)
        builder.branch(rp_lcond)

        builder.position_at_end(rp_ltail)
        # an empty receiver has ONE boundary: the initial separator is
        # the whole answer ("".replace("", "-") is "-", not "--")
        builder.cbranch(
            builder.icmp_signed("==", s_len, zero64), rp_lfin, rp_lapp
        )

        builder.position_at_end(rp_lapp)
        a_tail = builder.load(rp_acc)
        seg_tail = builder.load(rp_seg)
        builder.call(self.rawstr_append, [
            a_tail,
            builder.gep(s_data, [seg_tail]),
            builder.sub(s_len, seg_tail),
        ])
        builder.call(self.rawstr_append, [a_tail, new_data, new_len])
        builder.ret(a_tail)

        builder.position_at_end(rp_lfin)
        builder.ret(builder.load(rp_acc))

        builder.position_at_end(rp_init)
        acc = builder.call(self.rawstr_new_copy, [s_data, zero64])
        acc_ptr = builder.alloca(i8p, None, 'rp_acc')
        builder.store(acc, acc_ptr)
        i_ptr = builder.alloca(i64, None, 'rp_i')
        start_ptr = builder.alloca(i64, None, 'rp_start')
        j_ptr = builder.alloca(i64, None, 'rp_j')
        builder.store(zero64, i_ptr)
        builder.store(zero64, start_ptr)
        builder.branch(rp_cond)

        builder.position_at_end(rp_cond)
        i_val = builder.load(i_ptr)
        can_match = builder.icmp_signed(
            "<=", builder.add(i_val, o_len), s_len
        )
        builder.cbranch(can_match, rp_mcond, rp_tail)

        builder.position_at_end(rp_mcond)
        builder.store(zero64, j_ptr)
        builder.branch(rp_mbody)

        builder.position_at_end(rp_mbody)
        j_val = builder.load(j_ptr)
        builder.cbranch(
            builder.icmp_signed("<", j_val, o_len), rp_mcmp, rp_match
        )

        builder.position_at_end(rp_mcmp)
        my_byte = builder.load(
            builder.gep(s_data, [builder.add(builder.load(i_ptr), j_val)])
        )
        old_byte = builder.load(builder.gep(old_data, [j_val]))
        builder.cbranch(
            builder.icmp_signed("==", my_byte, old_byte), rp_mnext, rp_adv
        )

        builder.position_at_end(rp_mnext)
        builder.store(builder.add(j_val, one64), j_ptr)
        builder.branch(rp_mbody)

        builder.position_at_end(rp_match)
        # acc += s[start:i]; acc += new; the intermediates die here
        i_now = builder.load(i_ptr)
        start_now = builder.load(start_ptr)
        res_now = builder.load(acc_ptr)
        piece = builder.call(
            self.rawstr_new_copy,
            [builder.gep(s_data, [start_now]), builder.sub(i_now, start_now)],
        )
        res2 = builder.call(self.rawstr_concat, [res_now, piece])
        builder.call(self.rawstr_free, [piece])
        builder.call(self.rawstr_free, [res_now])
        new_piece = builder.call(
            self.rawstr_new_copy, [new_data, new_len]
        )
        res3 = builder.call(self.rawstr_concat, [res2, new_piece])
        builder.call(self.rawstr_free, [new_piece])
        builder.call(self.rawstr_free, [res2])
        builder.store(res3, acc_ptr)
        past = builder.add(i_now, o_len)
        builder.store(past, i_ptr)
        builder.store(past, start_ptr)
        builder.branch(rp_cond)

        builder.position_at_end(rp_adv)
        builder.store(builder.add(builder.load(i_ptr), one64), i_ptr)
        builder.branch(rp_cond)

        builder.position_at_end(rp_tail)
        start_now = builder.load(start_ptr)
        res_now = builder.load(acc_ptr)
        piece = builder.call(
            self.rawstr_new_copy,
            [builder.gep(s_data, [start_now]), builder.sub(s_len, start_now)],
        )
        res2 = builder.call(self.rawstr_concat, [res_now, piece])
        builder.call(self.rawstr_free, [piece])
        builder.call(self.rawstr_free, [res_now])
        builder.ret(res2)

    def _emit_rawstr_count(self):
        # i64 rawstr_count(i8* s, i8* sub, i64 sub_len) - CPython
        # str.count: the non-overlapping occurrences of sub, scanning
        # forward from a moving start; an empty sub matches at every
        # codepoint boundary (codepoint length + 1). UTF-8 is
        # self-synchronizing, so a byte scan finds exactly the
        # whole-codepoint matches. (The generic method map's `count` is
        # list_count: on a str receiver it read the rawstr header as a
        # list and segfaulted.)
        i64 = ir.IntType(64)
        i8p = ir.PointerType(ir.IntType(8))
        zero64 = ir.const_(i64, 0)
        one64 = ir.const_(i64, 1)
        self.rawstr_count = ir.func_(
            self.module,
            ir.FunctionType(i64, [i8p, i8p, i64], False),
            'rawstr_count',
        )
        f = self.rawstr_count
        entry = f.append_basic_block("entry")
        rc_empty = f.append_basic_block("rc_empty")
        rc_init = f.append_basic_block("rc_init")
        rc_cond = f.append_basic_block("rc_cond")
        rc_body = f.append_basic_block("rc_body")
        rc_cmp = f.append_basic_block("rc_cmp")
        rc_byte = f.append_basic_block("rc_byte")
        rc_next = f.append_basic_block("rc_next")
        rc_miss = f.append_basic_block("rc_miss")
        rc_hit = f.append_basic_block("rc_hit")
        rc_end = f.append_basic_block("rc_end")
        builder = ir.builder_(entry)
        s_arg, sub_data, sub_len = f.args
        s_struct = builder.bitcast(s_arg, ir.PointerType(self.rawstr_struct_type))
        s_data = _rawstr_load_data(builder, s_struct)
        s_len = _rawstr_load_len(builder, s_struct)
        builder.cbranch(
            builder.icmp_signed("==", sub_len, zero64), rc_empty, rc_init
        )

        builder.position_at_end(rc_empty)
        builder.ret(builder.add(_rawstr_load_cp(builder, s_struct), one64))

        builder.position_at_end(rc_init)
        count_ptr = builder.alloca(i64, None, 'rc_count')
        pos_ptr = builder.alloca(i64, None, 'rc_pos')
        j_ptr = builder.alloca(i64, None, 'rc_j')
        builder.store(zero64, count_ptr)
        builder.store(zero64, pos_ptr)
        builder.branch(rc_cond)

        builder.position_at_end(rc_cond)
        pos_now = builder.load(pos_ptr)
        # positions 0 .. s_len - sub_len (inclusive); a sub longer
        # than s makes the bound non-positive and the loop never runs
        last = builder.add(builder.sub(s_len, sub_len), one64)
        builder.cbranch(
            builder.icmp_signed("<", pos_now, last), rc_body, rc_end
        )

        builder.position_at_end(rc_body)
        builder.store(zero64, j_ptr)
        builder.branch(rc_cmp)

        builder.position_at_end(rc_cmp)
        j_now = builder.load(j_ptr)
        # every byte compared: a match; otherwise the next byte
        builder.cbranch(
            builder.icmp_signed("<", j_now, sub_len), rc_byte, rc_hit
        )

        builder.position_at_end(rc_byte)
        s_byte = builder.load(
            builder.gep(s_data, [builder.add(builder.load(pos_ptr), j_now)])
        )
        sub_byte = builder.load(builder.gep(sub_data, [j_now]))
        same = builder.icmp_signed("==", s_byte, sub_byte)
        builder.cbranch(same, rc_next, rc_miss)

        builder.position_at_end(rc_next)
        builder.store(builder.add(j_now, one64), j_ptr)
        builder.branch(rc_cmp)

        builder.position_at_end(rc_miss)
        builder.store(builder.add(builder.load(pos_ptr), one64), pos_ptr)
        builder.branch(rc_cond)

        builder.position_at_end(rc_hit)
        builder.store(
            builder.add(builder.load(count_ptr), one64), count_ptr
        )
        # non-overlapping: continue past the whole match
        builder.store(
            builder.add(builder.load(pos_ptr), sub_len), pos_ptr
        )
        builder.branch(rc_cond)

        builder.position_at_end(rc_end)
        builder.ret(builder.load(count_ptr))

    def _emit_rawlist_str_access(self):
        i32 = ir.IntType(32)
        i64 = ir.IntType(64)
        i8p = ir.PointerType(ir.IntType(8))
        zero32 = ir.const_(i32, 0)
        zero64 = ir.const_(i64, 0)
        one64 = ir.const_(i64, 1)


        # void rawlist_str_set(i8* list, i64 index, i8* s) - bounds
        # checked under SILU_CHECKS; frees the old element, stores a copy
        self.rawlist_str_set = ir.func_(
            self.module,
            ir.FunctionType(ir.VoidType(), [i8p, i64, i8p], False), 'rawlist_str_set',

        )
        entry = self.rawlist_str_set.append_basic_block("entry")
        neg_block = self.rawlist_str_set.append_basic_block("negative")
        bounds_block = self.rawlist_str_set.append_basic_block("bounds")
        ok_block = self.rawlist_str_set.append_basic_block("ok")
        error_block = self.rawlist_str_set.append_basic_block("index_error")
        builder = ir.builder_(entry)
        list_arg, index_arg, elem_arg = self.rawlist_str_set.args
        struct_ptr = builder.bitcast(
            list_arg, ir.PointerType(self.raw_list_struct_type)
        )
        length = builder.load(_struct_gep(builder, struct_ptr, 0))
        builder.cbranch(
            builder.icmp_signed("<", index_arg, zero64), neg_block, bounds_block
        )

        builder.position_at_end(neg_block)
        adjusted = builder.add(index_arg, length)
        builder.branch(bounds_block)

        builder.position_at_end(bounds_block)
        adj_phi = builder.phi(i64)
        adj_phi.add_incoming(index_arg, entry)
        adj_phi.add_incoming(adjusted, neg_block)
        in_range = self._index_in_range(builder, adj_phi, length)
        if self.checks:
            builder.cbranch(in_range, ok_block, error_block)
        else:
            builder.branch(ok_block)

        builder.position_at_end(error_block)
        msg = self._create_global_string_with_builder(
            "IndexError: list assignment index out of range", builder
        )
        self._emit_panic(builder, msg)

        builder.position_at_end(ok_block)
        items = builder.load(_struct_gep(builder, struct_ptr, 2))
        items_i64 = builder.bitcast(items, ir.PointerType(i64))
        slot = builder.gep(items_i64, [adj_phi])
        old_bits = builder.load(slot)
        is_dead = builder.icmp_signed("==", old_bits, zero64)
        dead_block = self.rawlist_str_set.append_basic_block("set_dead")
        live_block = self.rawlist_str_set.append_basic_block("set_live")
        store_block = self.rawlist_str_set.append_basic_block("set_store")
        builder.cbranch(is_dead, dead_block, live_block)

        builder.position_at_end(dead_block)
        builder.branch(store_block)

        builder.position_at_end(live_block)
        builder.call(self.rawstr_free, [builder.inttoptr(old_bits, i8p)])
        builder.branch(store_block)

        builder.position_at_end(store_block)
        owned = builder.call(self.rawstr_copy, [elem_arg])
        builder.store(builder.ptrtoint(owned, i64), slot)
        builder.ret_void()

        # i8* rawlist_str_get(i8* list, i64 index) - returns a fresh copy
        # (the slot keeps its own); bounds like rawlist_str_set
        self.rawlist_str_get = ir.func_(
            self.module,
            ir.FunctionType(i8p, [i8p, i64], False), 'rawlist_str_get',

        )
        entry = self.rawlist_str_get.append_basic_block("entry")
        neg_block = self.rawlist_str_get.append_basic_block("negative")
        bounds_block = self.rawlist_str_get.append_basic_block("bounds")
        ok_block = self.rawlist_str_get.append_basic_block("ok")
        error_block = self.rawlist_str_get.append_basic_block("index_error")
        builder = ir.builder_(entry)
        list_arg, index_arg = self.rawlist_str_get.args
        struct_ptr = builder.bitcast(
            list_arg, ir.PointerType(self.raw_list_struct_type)
        )
        length = builder.load(_struct_gep(builder, struct_ptr, 0))
        builder.cbranch(
            builder.icmp_signed("<", index_arg, zero64), neg_block, bounds_block
        )

        builder.position_at_end(neg_block)
        adjusted = builder.add(index_arg, length)
        builder.branch(bounds_block)

        builder.position_at_end(bounds_block)
        adj_phi = builder.phi(i64)
        adj_phi.add_incoming(index_arg, entry)
        adj_phi.add_incoming(adjusted, neg_block)
        # BOTH bounds (_index_in_range): a negative index below -len
        # adjusts to a negative effective index - that must panic, not
        # wrap the signed compare
        in_range = self._index_in_range(builder, adj_phi, length)
        if self.checks:
            builder.cbranch(in_range, ok_block, error_block)
        else:
            builder.branch(ok_block)

        builder.position_at_end(error_block)
        msg = self._create_global_string_with_builder(
            "IndexError: list index out of range", builder
        )
        self._emit_panic(builder, msg)

        builder.position_at_end(ok_block)
        items = builder.load(_struct_gep(builder, struct_ptr, 2))
        items_i64 = builder.bitcast(items, ir.PointerType(i64))
        bits = builder.load(builder.gep(items_i64, [adj_phi]))
        copy = builder.call(
            self.rawstr_copy, [builder.inttoptr(bits, i8p)]
        )
        builder.ret(copy)

        # i8* rawlist_str_copy_into(i8* list, i64 index, i8* dst) - the
        # buffer-reuse element read (the copy-semantics endgame, Rust
        # String::clone_from's shape): bounds like rawlist_str_get,
        # then copy the borrowed element into DST's existing buffer
        # when capacity permits; realloc only on a genuine grow. A
        # null dst (fresh slot) allocates, and so does an immortal
        # dst (cap < 0: a pooled single code point, never written).
        # Steady state in a read loop: zero heap traffic.
        self.rawlist_str_copy_into = ir.func_(
            self.module,
            ir.FunctionType(i8p, [i8p, i64, i8p], False),
            'rawlist_str_copy_into',
        )
        entry = self.rawlist_str_copy_into.append_basic_block("entry")
        neg_block = self.rawlist_str_copy_into.append_basic_block("negative")
        bounds_block = self.rawlist_str_copy_into.append_basic_block("bounds")
        ok_block = self.rawlist_str_copy_into.append_basic_block("ok")
        error_block = self.rawlist_str_copy_into.append_basic_block("index_error")
        fresh_block = self.rawlist_str_copy_into.append_basic_block("fresh")
        owned_block = self.rawlist_str_copy_into.append_basic_block("owned")
        fit_block = self.rawlist_str_copy_into.append_basic_block("fit")
        grow_block = self.rawlist_str_copy_into.append_basic_block("grow")
        copy_block = self.rawlist_str_copy_into.append_basic_block("copy")
        builder = ir.builder_(entry)
        list_arg, index_arg, dst_arg = self.rawlist_str_copy_into.args
        struct_ptr = builder.bitcast(
            list_arg, ir.PointerType(self.raw_list_struct_type)
        )
        length = builder.load(_struct_gep(builder, struct_ptr, 0))
        builder.cbranch(
            builder.icmp_signed("<", index_arg, zero64), neg_block, bounds_block
        )

        builder.position_at_end(neg_block)
        adjusted = builder.add(index_arg, length)
        builder.branch(bounds_block)

        builder.position_at_end(bounds_block)
        adj_phi = builder.phi(i64)
        adj_phi.add_incoming(index_arg, entry)
        adj_phi.add_incoming(adjusted, neg_block)
        builder.cbranch(
            self._index_in_range(builder, adj_phi, length), ok_block, error_block
        )

        builder.position_at_end(error_block)
        msg = self._create_global_string_with_builder(
            "IndexError: list index out of range", builder
        )
        self._emit_panic(builder, msg)

        builder.position_at_end(ok_block)
        items = builder.load(_struct_gep(builder, struct_ptr, 2))
        items_i64 = builder.bitcast(items, ir.PointerType(i64))
        elem = builder.inttoptr(
            builder.load(builder.gep(items_i64, [adj_phi])), i8p
        )
        elem_s = builder.bitcast(
            elem, ir.PointerType(self.rawstr_struct_type)
        )
        elem_len = builder.load(_struct_gep(builder, elem_s, 0))
        elem_cp = builder.load(_struct_gep(builder, elem_s, 3))
        elem_data = builder.load(_struct_gep(builder, elem_s, 2))
        builder.cbranch(
            builder.icmp_signed(
                "==", builder.ptrtoint(dst_arg, ir.IntType(64)),
                ir.const_(ir.IntType(64), 0),
            ),
            fresh_block,
            owned_block,
        )

        builder.position_at_end(owned_block)
        dst_s = builder.bitcast(
            dst_arg, ir.PointerType(self.rawstr_struct_type)
        )
        # an immortal block is the shared single-code-point pool
        # (`c = s[0]` then `c = words[i]`): never written, so it is a
        # fresh allocation like a null destination
        builder.cbranch(
            builder.icmp_signed(
                "<", builder.load(_struct_gep(builder, dst_s, 1)), zero64
            ),
            fresh_block,
            fit_block,
        )

        builder.position_at_end(fresh_block)
        fresh_data = builder.call(self.malloc, [elem_len])
        builder.call(
            self.memcpy,
            [fresh_data, elem_data, elem_len, ir.const_(ir.IntType(1), 0)],
        )
        fresh_s = builder.bitcast(
            builder.call(self.malloc, [ir.const_(ir.IntType(64), 32)]),
            ir.PointerType(self.rawstr_struct_type),
        )
        builder.store(elem_len, _struct_gep(builder, fresh_s, 0))
        builder.store(elem_len, _struct_gep(builder, fresh_s, 1))
        builder.store(fresh_data, _struct_gep(builder, fresh_s, 2))
        builder.store(elem_cp, _struct_gep(builder, fresh_s, 3))
        builder.ret(builder.bitcast(fresh_s, i8p))

        builder.position_at_end(fit_block)
        # the block's content is replaced below: drop its code-point
        # offset cache entry first. The entry is keyed on (pointer, byte
        # length, cp count), so it would still validate for a
        # same-shaped replacement ("aé" -> "éa") and slice at the old
        # boundaries
        builder.call(self.cpoff_purge, [dst_arg])
        dst_s = builder.bitcast(
            dst_arg, ir.PointerType(self.rawstr_struct_type)
        )
        dst_cap = builder.load(_struct_gep(builder, dst_s, 1))
        # capacity verdict: dst.cap >= src.byte_len (bytes, not cps)
        builder.cbranch(
            builder.icmp_signed(">=", dst_cap, elem_len),
            copy_block,
            grow_block,
        )

        builder.position_at_end(grow_block)
        if self.realloc is None:
            self.realloc = ir.func_(
                self.module,
                ir.FunctionType(i8p, [i8p, i64], False), 'realloc',
            )
        doubled = builder.mul(dst_cap, ir.const_(ir.IntType(64), 2))
        new_cap = builder.select(
            builder.icmp_signed(">=", doubled, elem_len),
            doubled,
            elem_len,
        )
        grown_data = builder.call(
            self.realloc,
            [builder.load(_struct_gep(builder, dst_s, 2)), new_cap],
        )
        builder.store(grown_data, _struct_gep(builder, dst_s, 2))
        builder.store(new_cap, _struct_gep(builder, dst_s, 1))
        builder.branch(copy_block)

        builder.position_at_end(copy_block)
        builder.call(
            self.memcpy,
            [
                builder.load(_struct_gep(builder, dst_s, 2)),
                elem_data,
                elem_len,
                ir.const_(ir.IntType(1), 0),
            ],
        )
        builder.store(elem_len, _struct_gep(builder, dst_s, 0))
        builder.store(elem_cp, _struct_gep(builder, dst_s, 3))
        builder.ret(dst_arg)

        # i8* rawlist_str_ptr(i8* list, i64 index) - borrowed pointer for
        # view positions (dict keys); no copy, no bounds re-check beyond
        # the caller's
        self.rawlist_str_ptr = ir.func_(
            self.module,
            ir.FunctionType(i8p, [i8p, i64], False), 'rawlist_str_ptr',

        )
        builder = ir.builder_(self.rawlist_str_ptr.append_basic_block("entry"))
        list_arg, index_arg = self.rawlist_str_ptr.args
        struct_ptr = builder.bitcast(
            list_arg, ir.PointerType(self.raw_list_struct_type)
        )
        items = builder.load(_struct_gep(builder, struct_ptr, 2))
        items_i64 = builder.bitcast(items, ir.PointerType(i64))
        bits = builder.load(builder.gep(items_i64, [index_arg]))
        builder.ret(builder.inttoptr(bits, i8p))

        # i1 rawlist_str_contains(i8* list, i8* s) - rawstr_eq scan
        self.rawlist_str_contains = ir.func_(
            self.module,
            ir.FunctionType(ir.IntType(1), [i8p, i8p], False), 'rawlist_str_contains',

        )
        entry = self.rawlist_str_contains.append_basic_block("entry")
        scan_cond = self.rawlist_str_contains.append_basic_block("scan_cond")
        scan_body = self.rawlist_str_contains.append_basic_block("scan_body")
        scan_step = self.rawlist_str_contains.append_basic_block("scan_step")
        found_block = self.rawlist_str_contains.append_basic_block("found")
        miss_block = self.rawlist_str_contains.append_basic_block("miss")
        builder = ir.builder_(entry)
        list_arg, elem_arg = self.rawlist_str_contains.args
        list_struct = builder.bitcast(
            list_arg, ir.PointerType(self.raw_list_struct_type)
        )
        list_len = builder.load(
            builder.gep(list_struct, [zero32, ir.const_(i32, 0)])
        )
        items = builder.load(
            builder.gep(list_struct, [zero32, ir.const_(i32, 2)])
        )
        idx_ptr = builder.alloca(i64, None, 'rlsc_i')
        builder.store(zero64, idx_ptr)
        builder.branch(scan_cond)

        builder.position_at_end(scan_cond)
        idx = builder.load(idx_ptr)
        builder.cbranch(
            builder.icmp_signed("<", idx, list_len), scan_body, miss_block
        )

        builder.position_at_end(scan_body)
        items_i64 = builder.bitcast(items, ir.PointerType(i64))
        bits = builder.load(builder.gep(items_i64, [idx]))
        is_match = builder.call(
            self.rawstr_eq,
            [builder.inttoptr(bits, i8p), elem_arg],
        )
        builder.cbranch(is_match, found_block, scan_step)

        builder.position_at_end(scan_step)
        builder.store(builder.add(idx, one64), idx_ptr)
        builder.branch(scan_cond)

        builder.position_at_end(found_block)
        builder.ret(ir.const_(ir.IntType(1), 1))

        builder.position_at_end(miss_block)
        builder.ret(ir.const_(ir.IntType(1), 0))

        # void rawlist_str_clear(i8* list) - free every element, keep cap
        self.rawlist_str_clear = ir.func_(
            self.module, ir.FunctionType(ir.VoidType(), [i8p], False), 'rawlist_str_clear',

        )
        entry = self.rawlist_str_clear.append_basic_block("entry")
        clear_cond = self.rawlist_str_clear.append_basic_block("clear_cond")
        clear_body = self.rawlist_str_clear.append_basic_block("clear_body")
        clear_skip = self.rawlist_str_clear.append_basic_block("clear_skip")
        clear_done = self.rawlist_str_clear.append_basic_block("clear_done")
        builder = ir.builder_(entry)
        (clear_arg,) = self.rawlist_str_clear.args
        clear_ptr = builder.bitcast(
            clear_arg, ir.PointerType(self.raw_list_struct_type)
        )
        clear_len = builder.load(_struct_gep(builder, clear_ptr, 0))
        clear_items = builder.load(_struct_gep(builder, clear_ptr, 2))
        clear_i = builder.alloca(i64, None, 'rlcl_i')
        builder.store(zero64, clear_i)
        builder.branch(clear_cond)

        builder.position_at_end(clear_cond)
        idx = builder.load(clear_i)
        builder.cbranch(
            builder.icmp_signed("<", idx, clear_len), clear_body, clear_done
        )

        builder.position_at_end(clear_body)
        clear_items_i64 = builder.bitcast(clear_items, ir.PointerType(i64))
        bits = builder.load(builder.gep(clear_items_i64, [idx]))
        is_dead = builder.icmp_signed("==", bits, zero64)
        dead_block = self.rawlist_str_clear.append_basic_block("cl_dead")
        live_block = self.rawlist_str_clear.append_basic_block("cl_live")
        builder.cbranch(is_dead, dead_block, live_block)

        builder.position_at_end(dead_block)
        builder.branch(clear_skip)

        builder.position_at_end(live_block)
        builder.call(self.rawstr_free, [builder.inttoptr(bits, i8p)])
        builder.store(zero64, builder.gep(clear_items_i64, [idx]))
        builder.branch(clear_skip)

        builder.position_at_end(clear_skip)
        builder.store(builder.add(idx, one64), clear_i)
        builder.branch(clear_cond)

        builder.position_at_end(clear_done)
        builder.store(zero64, _struct_gep(builder, clear_ptr, 0))
        builder.ret_void()




        # i1 rawlist_contains_bits(i8* list, i64 elem_bits) - linear scan
        # over the machine-word elements (f64 elements compare as bits)
        self.rawlist_contains_bits = ir.func_(
            self.module, ir.FunctionType(ir.IntType(1), [i8p, i64], False), 'rawlist_contains_bits',

        )
        entry = self.rawlist_contains_bits.append_basic_block("entry")
        scan_cond = self.rawlist_contains_bits.append_basic_block("scan_cond")
        scan_body = self.rawlist_contains_bits.append_basic_block("scan_body")
        scan_step = self.rawlist_contains_bits.append_basic_block("scan_step")
        found_block = self.rawlist_contains_bits.append_basic_block("found")
        miss_block = self.rawlist_contains_bits.append_basic_block("miss")
        builder = ir.builder_(entry)
        list_arg, bits_arg = self.rawlist_contains_bits.args
        list_struct = builder.bitcast(
            list_arg, ir.PointerType(self.raw_list_struct_type)
        )
        list_len = builder.load(
            builder.gep(list_struct, [zero32, ir.const_(i32, 0)])
        )
        items = builder.bitcast(
            builder.load(builder.gep(list_struct, [zero32, ir.const_(i32, 2)])),
            ir.PointerType(i64),
        )
        idx_ptr = builder.alloca(i64, None, 'rlc_i')
        builder.store(zero64, idx_ptr)
        builder.branch(scan_cond)

        builder.position_at_end(scan_cond)
        idx = builder.load(idx_ptr)
        more = builder.icmp_signed("<", idx, list_len)
        builder.cbranch(more, scan_body, miss_block)

        builder.position_at_end(scan_body)
        elem = builder.load(builder.gep(items, [idx]))
        is_match = builder.icmp_signed("==", elem, bits_arg)
        builder.cbranch(is_match, found_block, scan_step)

        builder.position_at_end(scan_step)
        builder.store(builder.add(idx, one64), idx_ptr)
        builder.branch(scan_cond)

        builder.position_at_end(found_block)
        builder.ret(ir.const_(ir.IntType(1), 1))

        builder.position_at_end(miss_block)
        builder.ret(ir.const_(ir.IntType(1), 0))

        # Typed lists had neither count nor index: l.count(x) compiled
        # and only raised AttributeError at run time. Four scans over
        # the machine-word elements (str elements through rawstr_eq).
        self.rawlist_count_bits = self._emit_rawlist_count_fn(
            'rawlist_count_bits', i64, False)
        self.rawlist_index_bits = self._emit_rawlist_index_fn(
            'rawlist_index_bits', i64, False)
        self.rawlist_str_count = self._emit_rawlist_count_fn(
            'rawlist_str_count', i8p, True)
        self.rawlist_str_index = self._emit_rawlist_index_fn(
            'rawlist_str_index', i8p, True)

    def _emit_rawlist_count_fn(self, fn_name, elem_type, str_elems):
        # i64 <name>(i8* list, <elem_type> elem): occurrences of elem
        i32 = ir.IntType(32)
        i64 = ir.IntType(64)
        i8p = ir.PointerType(ir.IntType(8))
        zero32 = ir.const_(i32, 0)
        zero64 = ir.const_(i64, 0)
        one64 = ir.const_(i64, 1)
        fn = ir.func_(
            self.module, ir.FunctionType(i64, [i8p, elem_type], False),
            fn_name,
        )
        entry = fn.append_basic_block("entry")
        scan_cond = fn.append_basic_block("scan_cond")
        scan_body = fn.append_basic_block("scan_body")
        hit_step = fn.append_basic_block("hit_step")
        scan_step = fn.append_basic_block("scan_step")
        miss_block = fn.append_basic_block("miss")
        builder = ir.builder_(entry)
        list_arg, elem_arg = fn.args
        list_struct = builder.bitcast(
            list_arg, ir.PointerType(self.raw_list_struct_type)
        )
        list_len = builder.load(
            builder.gep(list_struct, [zero32, ir.const_(i32, 0)])
        )
        items = builder.load(
            builder.gep(list_struct, [zero32, ir.const_(i32, 2)])
        )
        idx_ptr = builder.alloca(i64, None, 'rlsc_i')
        acc_ptr = builder.alloca(i64, None, 'rlsc_n')
        builder.store(zero64, idx_ptr)
        builder.store(zero64, acc_ptr)
        builder.branch(scan_cond)

        builder.position_at_end(scan_cond)
        idx = builder.load(idx_ptr)
        builder.cbranch(
            builder.icmp_signed("<", idx, list_len), scan_body, miss_block
        )

        builder.position_at_end(scan_body)
        items_i64 = builder.bitcast(items, ir.PointerType(i64))
        bits = builder.load(builder.gep(items_i64, [idx]))
        if str_elems:
            is_match = builder.call(
                self.rawstr_eq, [builder.inttoptr(bits, i8p), elem_arg],
            )
        else:
            is_match = builder.icmp_signed("==", bits, elem_arg)
        builder.cbranch(is_match, hit_step, scan_step)

        builder.position_at_end(hit_step)
        builder.store(builder.add(builder.load(acc_ptr), one64), acc_ptr)
        builder.branch(scan_step)

        builder.position_at_end(scan_step)
        builder.store(builder.add(idx, one64), idx_ptr)
        builder.branch(scan_cond)

        builder.position_at_end(miss_block)
        builder.ret(builder.load(acc_ptr))
        return fn

    def _emit_rawlist_index_fn(self, fn_name, elem_type, str_elems):
        # i64 <name>(i8* list, <elem_type> elem): first index, -1 if absent
        i32 = ir.IntType(32)
        i64 = ir.IntType(64)
        i8p = ir.PointerType(ir.IntType(8))
        zero32 = ir.const_(i32, 0)
        zero64 = ir.const_(i64, 0)
        one64 = ir.const_(i64, 1)
        fn = ir.func_(
            self.module, ir.FunctionType(i64, [i8p, elem_type], False),
            fn_name,
        )
        entry = fn.append_basic_block("entry")
        scan_cond = fn.append_basic_block("scan_cond")
        scan_body = fn.append_basic_block("scan_body")
        found_block = fn.append_basic_block("found")
        scan_step = fn.append_basic_block("scan_step")
        miss_block = fn.append_basic_block("miss")
        builder = ir.builder_(entry)
        list_arg, elem_arg = fn.args
        list_struct = builder.bitcast(
            list_arg, ir.PointerType(self.raw_list_struct_type)
        )
        list_len = builder.load(
            builder.gep(list_struct, [zero32, ir.const_(i32, 0)])
        )
        items = builder.load(
            builder.gep(list_struct, [zero32, ir.const_(i32, 2)])
        )
        idx_ptr = builder.alloca(i64, None, 'rlsi_i')
        builder.store(zero64, idx_ptr)
        builder.branch(scan_cond)

        builder.position_at_end(scan_cond)
        idx = builder.load(idx_ptr)
        builder.cbranch(
            builder.icmp_signed("<", idx, list_len), scan_body, miss_block
        )

        builder.position_at_end(scan_body)
        items_i64 = builder.bitcast(items, ir.PointerType(i64))
        bits = builder.load(builder.gep(items_i64, [idx]))
        if str_elems:
            is_match = builder.call(
                self.rawstr_eq, [builder.inttoptr(bits, i8p), elem_arg],
            )
        else:
            is_match = builder.icmp_signed("==", bits, elem_arg)
        builder.cbranch(is_match, found_block, scan_step)

        builder.position_at_end(scan_step)
        builder.store(builder.add(idx, one64), idx_ptr)
        builder.branch(scan_cond)

        builder.position_at_end(found_block)
        builder.ret(idx)

        builder.position_at_end(miss_block)
        builder.ret(ir.const_(i64, -1))
        return fn

    def _emit_rawstr_convert(self):
        i32 = ir.IntType(32)
        i64 = ir.IntType(64)
        i8p = ir.PointerType(ir.IntType(8))
        zero32 = ir.const_(i32, 0)
        zero64 = ir.const_(i64, 0)
        one64 = ir.const_(i64, 1)
        pyobj_ptr = ir.PointerType(self.pyobj.pyobj_type)
        one32b = ir.const_(ir.IntType(32), 1)


        # PyObject* rawstr_to_pystr(i8* s) - boundary box (data copied).
        # A null rawstr crosses as the None box. No source feeds it any
        # more (`x: str = None` is refused at compile time, the
        # boundary unbox below panics on None) - it stays as a guard:
        # boxing a stray null must not read the length through it
        # (print(x) died with SIGTRAP when it did).
        self.rawstr_to_pystr = ir.func_(
            self.module,
            ir.FunctionType(pyobj_ptr, [i8p], False), 'rawstr_to_pystr',

        )
        builder = ir.builder_(self.rawstr_to_pystr.append_basic_block("entry"))
        (s_arg,) = self.rawstr_to_pystr.args
        null_block = self.rawstr_to_pystr.append_basic_block("is_none")
        ok_block = self.rawstr_to_pystr.append_basic_block("ok")
        builder.cbranch(
            builder.icmp_signed("==", s_arg, ir.const_(i8p, None)),
            null_block,
            ok_block,
        )
        builder.position_at_end(null_block)
        builder.ret(ir.const_(pyobj_ptr, None))
        builder.position_at_end(ok_block)
        s_struct = builder.bitcast(s_arg, ir.PointerType(self.rawstr_struct_type))
        s_len = _rawstr_load_len(builder, s_struct)
        s_data = _rawstr_load_data(builder, s_struct)
        box_buffer = builder.call(self.malloc, [s_len])
        builder.call(
            self.memcpy,
            [box_buffer, s_data, s_len, ir.const_(ir.IntType(1), 0)],
        )
        box_len = builder.trunc(s_len, ir.IntType(32))
        builder.ret(builder.call(self.create_str, [box_buffer, box_len]))

        # i8* pystr_to_rawstr(PyObject* obj) - boundary unbox (copies).
        # None only gets here at run time (`v = None; s: str = v`, a
        # `d.get(k)` miss, an object argument): the literal shapes are
        # refused at compile time with the same words. It used to coalesce
        # to the empty rawstr: `v = d.get("missing")` printed "" where
        # Python has None, silently, on every plane.
        self.pystr_to_rawstr = ir.func_(
            self.module, ir.FunctionType(i8p, [pyobj_ptr], False), 'pystr_to_rawstr'
        )
        entry = self.pystr_to_rawstr.append_basic_block("entry")
        ok_block = self.pystr_to_rawstr.append_basic_block("ok")
        none_block = self.pystr_to_rawstr.append_basic_block("none_error")
        error_block = self.pystr_to_rawstr.append_basic_block("type_error")
        builder = ir.builder_(entry)
        (obj_arg,) = self.pystr_to_rawstr.args
        # the None box is a null pointer
        is_null = builder.icmp_signed(
            "==", obj_arg, ir.const_(ir.PointerType(pyobj_ptr), None)
        )
        builder.cbranch(is_null, none_block, ok_block)

        builder.position_at_end(ok_block)
        tag = builder.load(builder.gep(obj_arg, [zero32, zero32]))
        is_str = builder.icmp_signed("==", tag, ir.const_(i32, 2))
        str_ok_block = self.pystr_to_rawstr.append_basic_block("str_ok")
        builder.cbranch(is_str, str_ok_block, error_block)

        builder.position_at_end(str_ok_block)
        inner = builder.load(builder.gep(obj_arg, [zero32, one32b]))
        str_struct = builder.bitcast(inner, ir.PointerType(self.pyobj.string_type))
        box_len = builder.load(builder.gep(str_struct, [zero32, zero32]))
        box_data = builder.load(builder.gep(str_struct, [zero32, one32b]))
        wide_len = builder.sext(box_len, i64)
        raw_buffer = builder.call(self.malloc, [wide_len])
        builder.call(
            self.memcpy,
            [raw_buffer, box_data, wide_len, ir.const_(ir.IntType(1), 0)],
        )
        wide_cp = builder.call(self.rawutf8_cp_count, [box_data, wide_len])
        struct_ptr = self._build_rawstr(builder, wide_len, wide_len, raw_buffer, wide_cp)
        builder.ret(builder.bitcast(struct_ptr, i8p))

        builder.position_at_end(none_block)
        none_msg = builder.gep(self._none_as_str_msg, [zero32, zero32])
        self._emit_panic(builder, none_msg)

        builder.position_at_end(error_block)
        msg_ptr = builder.gep(self._type_error_msg, [zero32, zero32])
        self._emit_panic(builder, msg_ptr)


        # ---- str-key raw dicts: dict[str, int] / dict[str, float] ----
        # Same open-addressing layout as the int-key family, but the
        # keys array holds rawstr pointers (as i64). The dict owns a
        # copy of every key (rawstr_copy on insert, rawstr_free on
        # del/clear), so caller-side drops never dangle a key.

        # i8* rawstr_to_cstr(i8* s) - NUL-terminated copy for libc
        # (strtod); the caller frees the result
        self.rawstr_to_cstr = ir.func_(
            self.module, ir.FunctionType(i8p, [i8p], False), 'rawstr_to_cstr'
        )
        builder = ir.builder_(self.rawstr_to_cstr.append_basic_block("entry"))
        (cstr_arg,) = self.rawstr_to_cstr.args
        cstr_struct = builder.bitcast(
            cstr_arg, ir.PointerType(self.rawstr_struct_type)
        )
        cstr_len = _rawstr_load_len(builder, cstr_struct)
        cstr_data = _rawstr_load_data(builder, cstr_struct)
        cstr_buf = builder.call(self.malloc, [builder.add(cstr_len, one64)])
        builder.call(
            self.memcpy,
            [cstr_buf, cstr_data, cstr_len, ir.const_(ir.IntType(1), 0)],
        )
        builder.store(
            ir.const_(ir.IntType(8), 0), builder.gep(cstr_buf, [cstr_len])
        )
        builder.ret(cstr_buf)

        # i64 rawstr_fnv(i8* s) - FNV-1a over the byte buffer
        self.rawstr_fnv = ir.func_(
            self.module, ir.FunctionType(i64, [i8p], False), 'rawstr_fnv'
        )
        entry = self.rawstr_fnv.append_basic_block("entry")
        fnv_cond = self.rawstr_fnv.append_basic_block("fnv_cond")
        fnv_body = self.rawstr_fnv.append_basic_block("fnv_body")
        fnv_done = self.rawstr_fnv.append_basic_block("fnv_done")
        builder = ir.builder_(entry)
        (fnv_arg,) = self.rawstr_fnv.args
        fnv_struct = builder.bitcast(
            fnv_arg, ir.PointerType(self.rawstr_struct_type)
        )
        fnv_len = builder.load(_struct_gep(builder, fnv_struct, 0))
        fnv_data = builder.load(_struct_gep(builder, fnv_struct, 2))
        fnv_i = builder.alloca(i64, None, 'fnv_i')
        fnv_h = builder.alloca(i64, None, 'fnv_h')
        builder.store(zero64, fnv_i)
        builder.store(ir.const_(i64, 1469598103934665603), fnv_h)
        builder.branch(fnv_cond)

        builder.position_at_end(fnv_cond)
        fnv_idx = builder.load(fnv_i)
        builder.cbranch(
            builder.icmp_signed("<", fnv_idx, fnv_len), fnv_body, fnv_done
        )

        builder.position_at_end(fnv_body)
        fnv_byte = builder.load(builder.gep(fnv_data, [fnv_idx]))
        fnv_byte64 = builder.zext(fnv_byte, i64)
        fnv_hash = builder.load(fnv_h)
        builder.store(
            builder.mul(
                builder.xor(fnv_hash, fnv_byte64),
                ir.const_(i64, 1099511628211),
            ),
            fnv_h,
        )
        builder.store(builder.add(fnv_idx, one64), fnv_i)
        builder.branch(fnv_cond)

        builder.position_at_end(fnv_done)
        builder.ret(builder.load(fnv_h))

    def _emit_rawdict_str(self):
        i64 = ir.IntType(64)
        i8p = ir.PointerType(ir.IntType(8))
        zero64 = ir.const_(i64, 0)
        one64 = ir.const_(i64, 1)


        # i64 rawdict_str_get(i8* d, i8* key) - KeyError when missing
        self.rawdict_str_get = self._emit_rawdict_str_probe(
            "rawdict_str_get",
            i64,
            [i8p, i8p],
            lambda b, func, entry_index, _slot, _table: b.ret(
                self._rawdict_load_value_at(b, func, entry_index)
            ),
            self._rawdict_str_key_error,
        )

        # i64 rawdict_str_del(i8* d, i8* key) - tombstones, frees the
        # dict's key copy, returns the value bits
        self.rawdict_str_del = self._emit_rawdict_str_probe(
            "rawdict_str_del", i64, [i8p, i8p], self._rawdict_str_del_hit, self._rawdict_str_key_error
        )

        # i1 rawdict_str_has(i8* d, i8* key)
        # constants ride on self: nested functions in the flattened
        # .si have Rust no-capture semantics (self is the only legal
        # channel, exactly like box_int_key above)
        self._has_true = ir.const_(ir.IntType(1), 1)
        self._has_false = ir.const_(ir.IntType(1), 0)
        self.rawdict_str_has = self._emit_rawdict_str_probe(
            "rawdict_str_has",
            ir.IntType(1),
            [i8p, i8p],
            lambda b, func, entry_index, _slot, _table: b.ret(self._has_true),
            lambda b, func: b.ret(self._has_false),
        )

        # i64 rawdict_str_get_or(i8* d, i8* key, i64 default_bits)
        self.rawdict_str_get_or = self._emit_rawdict_str_probe(
            "rawdict_str_get_or",
            i64,
            [i8p, i8p, i64],
            lambda b, func, entry_index, _slot, _table: b.ret(
                self._rawdict_load_value_at(b, func, entry_index)
            ),
            lambda b, func: b.ret(func.args[2]),
        )

        # i64 rawdict_str_pop_or(i8* d, i8* key, i64 default_bits)
        self.rawdict_str_pop_or = self._emit_rawdict_str_probe(
            "rawdict_str_pop_or", i64, [i8p, i8p, i64], self._rawdict_str_del_hit,
            lambda b, func: b.ret(func.args[2]),
        )

        # void rawdict_str_reindex(i8* d, i64 new_size) - compacting
        # rebuild in entry order (insertion order survives); key
        # pointers move to fresh arrays (ownership stays with the dict,
        # no copies). A deleted entry was nulled when its key copy was
        # freed; the old table stays installed until the walk is over.
        self.rawdict_str_reindex = ir.func_(
            self.module,
            ir.FunctionType(ir.VoidType(), [i8p, i64], False), 'rawdict_str_reindex',

        )
        entry = self.rawdict_str_reindex.append_basic_block("entry")
        scan_cond = self.rawdict_str_reindex.append_basic_block("scan_cond")
        scan_body = self.rawdict_str_reindex.append_basic_block("scan_body")
        place_start = self.rawdict_str_reindex.append_basic_block("place_start")
        place_probe = self.rawdict_str_reindex.append_basic_block("place_probe")
        place_store = self.rawdict_str_reindex.append_basic_block("place_store")
        place_step = self.rawdict_str_reindex.append_basic_block("place_step")
        scan_step = self.rawdict_str_reindex.append_basic_block("scan_step")
        scan_done = self.rawdict_str_reindex.append_basic_block("scan_done")
        builder = ir.builder_(entry)
        dict_arg, new_size_arg = self.rawdict_str_reindex.args
        struct_ptr = builder.bitcast(dict_arg, ir.PointerType(self.raw_dict_struct_type))
        old_table = builder.load(_struct_gep(builder, struct_ptr, 4))
        old_keys = builder.load(_struct_gep(builder, struct_ptr, 5))
        old_vals = builder.load(_struct_gep(builder, struct_ptr, 6))
        old_filled = builder.load(_struct_gep(builder, struct_ptr, 1))
        entries_cap = builder.load(_struct_gep(builder, struct_ptr, 2))
        new_mask = builder.sub(new_size_arg, one64)
        fresh_table = builder.bitcast(
            builder.call(self.calloc, [new_size_arg, ir.const_(i64, 8)]),
            ir.PointerType(i64),
        )
        cap_bytes = builder.mul(entries_cap, ir.const_(i64, 8))
        fresh_keys = builder.bitcast(
            builder.call(self.malloc, [cap_bytes]), ir.PointerType(i64)
        )
        fresh_vals = builder.bitcast(
            builder.call(self.malloc, [cap_bytes]), ir.PointerType(i64)
        )
        idx_ptr = builder.alloca(i64, None, 'sre_i')
        live_ptr = builder.alloca(i64, None, 'sre_live')
        slot_ptr = builder.alloca(i64, None, 'sre_slot')
        builder.store(zero64, idx_ptr)
        builder.store(zero64, live_ptr)
        builder.branch(scan_cond)

        builder.position_at_end(scan_cond)
        idx = builder.load(idx_ptr)
        builder.cbranch(
            builder.icmp_signed("<", idx, old_filled), scan_body, scan_done
        )

        builder.position_at_end(scan_body)
        key_bits = builder.load(builder.gep(old_keys, [idx]))
        is_live = builder.icmp_signed("!=", key_bits, zero64)
        builder.cbranch(is_live, place_start, scan_step)

        builder.position_at_end(place_start)
        val_val = builder.load(builder.gep(old_vals, [idx]))
        live = builder.load(live_ptr)
        builder.store(key_bits, builder.gep(fresh_keys, [live]))
        builder.store(val_val, builder.gep(fresh_vals, [live]))
        key_ptr = builder.inttoptr(key_bits, i8p)
        key_hash = builder.call(self.rawstr_fnv, [key_ptr])
        builder.store(builder.and_(key_hash, new_mask), slot_ptr)
        builder.branch(place_probe)

        builder.position_at_end(place_probe)
        slot_now = builder.load(slot_ptr)
        taken = builder.load(builder.gep(fresh_table, [slot_now]))
        builder.cbranch(
            builder.icmp_signed("!=", taken, zero64), place_step, place_store
        )

        builder.position_at_end(place_store)
        builder.store(
            builder.add(live, one64), builder.gep(fresh_table, [slot_now])
        )
        builder.store(builder.add(live, one64), live_ptr)
        builder.branch(scan_step)

        builder.position_at_end(place_step)
        stepped = builder.and_(builder.add(slot_now, one64), new_mask)
        builder.store(stepped, slot_ptr)
        builder.branch(place_probe)

        builder.position_at_end(scan_step)
        builder.store(builder.add(idx, one64), idx_ptr)
        builder.branch(scan_cond)

        builder.position_at_end(scan_done)
        builder.store(new_mask, _struct_gep(builder, struct_ptr, 3))
        builder.store(fresh_table, _struct_gep(builder, struct_ptr, 4))
        builder.store(fresh_keys, _struct_gep(builder, struct_ptr, 5))
        builder.store(fresh_vals, _struct_gep(builder, struct_ptr, 6))
        builder.store(builder.load(live_ptr), _struct_gep(builder, struct_ptr, 1))
        builder.call(self.free, [builder.bitcast(old_table, i8p)])
        builder.call(self.free, [builder.bitcast(old_keys, i8p)])
        builder.call(self.free, [builder.bitcast(old_vals, i8p)])
        builder.ret_void()

        # void rawdict_str_set(i8* d, i8* key, i64 value_bits)
        # On insert the dict stores its own rawstr_copy of the key.
        self.rawdict_str_set = ir.func_(
            self.module,
            ir.FunctionType(ir.VoidType(), [i8p, i8p, i64], False), 'rawdict_str_set',

        )
        entry = self.rawdict_str_set.append_basic_block("entry")
        rehash_block = self.rawdict_str_set.append_basic_block("rehash")
        size_check = self.rawdict_str_set.append_basic_block("size_check")
        size_grow = self.rawdict_str_set.append_basic_block("size_grow")
        size_done = self.rawdict_str_set.append_basic_block("size_done")
        start_block = self.rawdict_str_set.append_basic_block("probe_start")
        probe_test = self.rawdict_str_set.append_basic_block("probe_test")
        tomb_or_match = self.rawdict_str_set.append_basic_block("probe_tomb")
        tomb_note = self.rawdict_str_set.append_basic_block("tomb_note")
        tomb_store = self.rawdict_str_set.append_basic_block("tomb_store")
        match_check = self.rawdict_str_set.append_basic_block("probe_match")
        overwrite = self.rawdict_str_set.append_basic_block("overwrite")
        probe_step = self.rawdict_str_set.append_basic_block("probe_step")
        insert_check = self.rawdict_str_set.append_basic_block("insert_check")
        insert = self.rawdict_str_set.append_basic_block("insert")
        grow_block = self.rawdict_str_set.append_basic_block("grow")
        do_insert = self.rawdict_str_set.append_basic_block("do_insert")
        builder = ir.builder_(entry)
        dict_arg, key_arg, val_arg = self.rawdict_str_set.args
        struct_ptr = builder.bitcast(dict_arg, ir.PointerType(self.raw_dict_struct_type))
        slot_ptr = builder.alloca(i64, None, 'rds_slot')
        tomb_ptr = builder.alloca(i64, None, 'rds_tomb')
        size_ptr = builder.alloca(i64, None, 'rds_size')
        builder.branch(start_block)

        builder.position_at_end(rehash_block)
        live_count = builder.load(_struct_gep(builder, struct_ptr, 0))
        builder.store(ir.const_(i64, 8), size_ptr)
        builder.branch(size_check)

        builder.position_at_end(size_check)
        size_now = builder.load(size_ptr)
        need_more = builder.icmp_signed(
            ">",
            builder.mul(builder.add(live_count, one64), ir.const_(i64, 3)),
            builder.mul(size_now, ir.const_(i64, 2)),
        )
        builder.cbranch(need_more, size_grow, size_done)

        builder.position_at_end(size_grow)
        builder.store(builder.mul(size_now, ir.const_(i64, 2)), size_ptr)
        builder.branch(size_check)

        builder.position_at_end(size_done)
        builder.call(
            self.rawdict_str_reindex, [dict_arg, builder.load(size_ptr)]
        )
        builder.branch(start_block)

        builder.position_at_end(start_block)
        builder.store(ir.const_(i64, -1), tomb_ptr)
        mask_now = builder.load(_struct_gep(builder, struct_ptr, 3))
        key_hash = builder.call(self.rawstr_fnv, [key_arg])
        builder.store(builder.and_(key_hash, mask_now), slot_ptr)
        builder.branch(probe_test)

        builder.position_at_end(probe_test)
        table_now = builder.load(_struct_gep(builder, struct_ptr, 4))
        slot_now = builder.load(slot_ptr)
        slot_entry = builder.load(builder.gep(table_now, [slot_now]))
        is_empty = builder.icmp_signed("==", slot_entry, zero64)
        builder.cbranch(is_empty, insert_check, tomb_or_match)

        builder.position_at_end(tomb_or_match)
        is_tomb = builder.icmp_signed("==", slot_entry, ir.const_(i64, -1))
        builder.cbranch(is_tomb, tomb_note, match_check)

        builder.position_at_end(tomb_note)
        tomb_seen = builder.load(tomb_ptr)
        none_yet = builder.icmp_signed("==", tomb_seen, ir.const_(i64, -1))
        builder.cbranch(none_yet, tomb_store, probe_step)

        builder.position_at_end(tomb_store)
        builder.store(slot_now, tomb_ptr)
        builder.branch(probe_step)

        builder.position_at_end(match_check)
        entry_index = builder.sub(slot_entry, one64)
        keys_now = builder.load(_struct_gep(builder, struct_ptr, 5))
        stored_key = builder.inttoptr(
            builder.load(builder.gep(keys_now, [entry_index])), i8p
        )
        is_match = builder.call(self.rawstr_eq, [stored_key, key_arg])
        builder.cbranch(is_match, overwrite, probe_step)

        builder.position_at_end(overwrite)
        vals_now = builder.load(_struct_gep(builder, struct_ptr, 6))
        builder.store(val_arg, builder.gep(vals_now, [entry_index]))
        builder.ret_void()

        builder.position_at_end(probe_step)
        mask_step = builder.load(_struct_gep(builder, struct_ptr, 3))
        builder.store(
            builder.and_(builder.add(slot_now, one64), mask_step), slot_ptr
        )
        builder.branch(probe_test)

        # The load check sits on the insert path only: an overwrite never
        # reindexes, so the entry array keeps its identity and its
        # indices across value stores (a for-loop walking the entries
        # relies on exactly that).
        builder.position_at_end(insert_check)
        filled_chk = builder.load(_struct_gep(builder, struct_ptr, 1))
        mask_chk = builder.load(_struct_gep(builder, struct_ptr, 3))
        load_would_exceed = builder.icmp_signed(
            ">",
            builder.mul(builder.add(filled_chk, one64), ir.const_(i64, 3)),
            builder.mul(builder.add(mask_chk, one64), ir.const_(i64, 2)),
        )
        builder.cbranch(load_would_exceed, rehash_block, insert)

        builder.position_at_end(insert)
        tomb_seen = builder.load(tomb_ptr)
        has_tomb = builder.icmp_signed("!=", tomb_seen, ir.const_(i64, -1))
        target_slot = builder.select(has_tomb, tomb_seen, builder.load(slot_ptr))
        builder.store(target_slot, slot_ptr)
        filled_now = builder.load(_struct_gep(builder, struct_ptr, 1))
        entries_cap = builder.load(_struct_gep(builder, struct_ptr, 2))
        needs_room = builder.icmp_signed("==", filled_now, entries_cap)
        builder.cbranch(needs_room, grow_block, do_insert)

        builder.position_at_end(grow_block)
        new_cap = builder.mul(entries_cap, ir.const_(i64, 2))
        byte_room = builder.mul(new_cap, ir.const_(i64, 8))
        old_keys = builder.load(_struct_gep(builder, struct_ptr, 5))
        old_vals = builder.load(_struct_gep(builder, struct_ptr, 6))
        fresh_keys = builder.bitcast(
            builder.call(self.malloc, [byte_room]), ir.PointerType(i64)
        )
        fresh_vals = builder.bitcast(
            builder.call(self.malloc, [byte_room]), ir.PointerType(i64)
        )
        copy_bytes = builder.mul(filled_now, ir.const_(i64, 8))
        builder.call(
            self.memcpy,
            [
                builder.bitcast(fresh_keys, i8p),
                builder.bitcast(old_keys, i8p),
                copy_bytes,
                ir.const_(ir.IntType(1), 0),
            ],
        )
        builder.call(
            self.memcpy,
            [
                builder.bitcast(fresh_vals, i8p),
                builder.bitcast(old_vals, i8p),
                copy_bytes,
                ir.const_(ir.IntType(1), 0),
            ],
        )
        builder.store(new_cap, _struct_gep(builder, struct_ptr, 2))
        builder.store(fresh_keys, _struct_gep(builder, struct_ptr, 5))
        builder.store(fresh_vals, _struct_gep(builder, struct_ptr, 6))
        builder.call(self.free, [builder.bitcast(old_keys, i8p)])
        builder.call(self.free, [builder.bitcast(old_vals, i8p)])
        builder.branch(do_insert)

        builder.position_at_end(do_insert)
        slot_free = builder.load(slot_ptr)
        keys_final = builder.load(_struct_gep(builder, struct_ptr, 5))
        vals_final = builder.load(_struct_gep(builder, struct_ptr, 6))
        key_copy = builder.call(self.rawstr_copy, [key_arg])
        builder.store(
            builder.ptrtoint(key_copy, i64),
            builder.gep(keys_final, [filled_now]),
        )
        builder.store(val_arg, builder.gep(vals_final, [filled_now]))
        table_final = builder.load(_struct_gep(builder, struct_ptr, 4))
        builder.store(
            builder.add(filled_now, one64), builder.gep(table_final, [slot_free])
        )
        builder.store(builder.add(filled_now, one64), _struct_gep(builder, struct_ptr, 1))
        count = builder.load(_struct_gep(builder, struct_ptr, 0))
        builder.store(builder.add(count, one64), _struct_gep(builder, struct_ptr, 0))
        builder.ret_void()

        # i64 rawdict_str_setdefault(i8* d, i8* key, i64 value_bits)
        self.rawdict_str_setdefault = self._emit_rawdict_str_probe(
            "rawdict_str_setdefault",
            i64,
            [i8p, i8p, i64],
            lambda b, func, entry_index, _slot, _table: b.ret(
                self._rawdict_load_value_at(b, func, entry_index)
            ),
            self._rawdict_str_setdefault_miss,
        )

        # i8* rawdict_str_slotof(i8* d, i8* key) - value slot pointer
        self.rawdict_str_slotof = self._emit_rawdict_str_probe(
            "rawdict_str_slotof", i8p, [i8p, i8p], self._rawdict_slotof_hit,
            self._rawdict_str_key_error,
        )

        # i8* rawdict_str_entry(i8* d, i8* key, i64 default_bits)
        self.rawdict_str_entry = self._emit_rawdict_str_probe(
            "rawdict_str_entry", i8p, [i8p, i8p, i64],
            self._rawdict_slotof_hit, self._rawdict_str_entry_miss,
        )

        # void rawdict_str_clear(i8* d) - free every key copy, keep table
        self.rawdict_str_clear = ir.func_(
            self.module, ir.FunctionType(ir.VoidType(), [i8p], False), 'rawdict_str_clear',

        )
        entry = self.rawdict_str_clear.append_basic_block("entry")
        clear_cond = self.rawdict_str_clear.append_basic_block("clear_cond")
        clear_body = self.rawdict_str_clear.append_basic_block("clear_body")
        clear_done = self.rawdict_str_clear.append_basic_block("clear_done")
        builder = ir.builder_(entry)
        (clear_arg,) = self.rawdict_str_clear.args
        clear_ptr = builder.bitcast(
            clear_arg, ir.PointerType(self.raw_dict_struct_type)
        )
        clear_filled = builder.load(_struct_gep(builder, clear_ptr, 1))
        clear_keys = builder.load(_struct_gep(builder, clear_ptr, 5))
        clear_i = builder.alloca(i64, None, 'rdc_i')
        builder.store(zero64, clear_i)
        builder.branch(clear_cond)

        builder.position_at_end(clear_cond)
        idx = builder.load(clear_i)
        builder.cbranch(
            builder.icmp_signed("<", idx, clear_filled), clear_body, clear_done
        )

        builder.position_at_end(clear_body)
        key_bits = builder.load(builder.gep(clear_keys, [idx]))
        # deleted entries were freed by rawdict_str_del and nulled
        is_dead = builder.icmp_signed("==", key_bits, zero64)
        skip_block = self.rawdict_str_clear.append_basic_block("clear_skip")
        free_block = self.rawdict_str_clear.append_basic_block("clear_free")
        builder.cbranch(is_dead, skip_block, free_block)

        builder.position_at_end(free_block)
        builder.call(self.rawstr_free, [builder.inttoptr(key_bits, i8p)])
        builder.branch(skip_block)

        builder.position_at_end(skip_block)
        builder.store(builder.add(idx, one64), clear_i)
        builder.branch(clear_cond)

        builder.position_at_end(clear_done)
        builder.call(self.rawdict_clear, [clear_arg])
        builder.ret_void()

        # PyObject* rawdict_to_pydict_{si,sf,ss}(i8* d) - str keys box
        # through rawstr_to_pystr; built here because it needs the
        # rawstr runtime (forward reference from the dict section).
        # Value boxing goes through _pydict_value_box: nested functions
        # in the flattened .si have Rust no-capture semantics, so the
        # lambdas may not reference the ir module. The str-VALUE family
        # (dict[str, str], "ss") was missing: boxing one - print(d) is
        # the common way - died with a bare KeyError('rawdict_ss') in
        # both converters.
        for tag, value_kind in (("si", I64), ("sf", F64), ("ss", RAWSTR)):
            func = ir.func_(
                self.module,
                ir.FunctionType(
                    ir.PointerType(self.pyobj.pyobj_type), [i8p], False
                ), f'rawdict_to_pydict_{tag}',

            )
            entry = func.append_basic_block("entry")
            loop_check = func.append_basic_block("cvt_check")
            loop_body = func.append_basic_block("cvt_body")
            emit_block = func.append_basic_block("cvt_emit")
            loop_step = func.append_basic_block("cvt_step")
            loop_done = func.append_basic_block("cvt_done")
            builder = ir.builder_(entry)
            (dict_arg,) = func.args
            struct_ptr = builder.bitcast(
                dict_arg, ir.PointerType(self.raw_dict_struct_type)
            )
            # walk the entry array (insertion order): a deleted str entry
            # is nulled when its key copy is freed, so 0 marks it dead
            filled = builder.load(_struct_gep(builder, struct_ptr, 1))
            result = builder.call(self.create_dict, [])
            idx_ptr = builder.alloca(i64, None, 'cvt_i')
            builder.store(zero64, idx_ptr)
            builder.branch(loop_check)

            builder.position_at_end(loop_check)
            idx = builder.load(idx_ptr)
            more = builder.icmp_signed("<", idx, filled)
            builder.cbranch(more, loop_body, loop_done)

            builder.position_at_end(loop_body)
            keys_now = builder.load(_struct_gep(builder, struct_ptr, 5))
            key_bits = builder.load(builder.gep(keys_now, [idx]))
            is_live = builder.icmp_signed("!=", key_bits, zero64)
            builder.cbranch(is_live, emit_block, loop_step)

            builder.position_at_end(emit_block)
            vals_now = builder.load(_struct_gep(builder, struct_ptr, 6))
            key_box = builder.call(
                self.rawstr_to_pystr, [builder.inttoptr(key_bits, i8p)]
            )
            val_bits_now = builder.load(builder.gep(vals_now, [idx]))
            if value_kind == RAWSTR:
                # str values ride the slot as the rawstr pointer
                val_box = builder.call(
                    self.rawstr_to_pystr,
                    [builder.inttoptr(val_bits_now, i8p)],
                )
            else:
                val_box = self._pydict_value_box(
                    builder, val_bits_now, value_kind == F64,
                )
            builder.call(self.dict_set, [result, key_box, val_box])
            builder.branch(loop_step)

            builder.position_at_end(loop_step)
            builder.store(builder.add(idx, one64), idx_ptr)
            builder.branch(loop_check)

            builder.position_at_end(loop_done)
            builder.ret(result)
            self.rawdict_to_pydict[tag] = func

    def _emit_rawlist_str_convert(self):
        i64 = ir.IntType(64)
        i8p = ir.PointerType(ir.IntType(8))
        zero64 = ir.const_(i64, 0)
        one64 = ir.const_(i64, 1)
        pyobj_ptr = ir.PointerType(self.pyobj.pyobj_type)
        zero32b = ir.const_(ir.IntType(32), 0)
        one32b = ir.const_(ir.IntType(32), 1)


        # PyObject* rawlist_str_to_pylist(i8* list, i64 length)
        self.rawlist_str_to_pylist = ir.func_(
            self.module,
            ir.FunctionType(pyobj_ptr, [i8p, i64], False), 'rawlist_str_to_pylist',

        )
        entry = self.rawlist_str_to_pylist.append_basic_block("entry")
        loop_check = self.rawlist_str_to_pylist.append_basic_block("cvt_check")
        loop_body = self.rawlist_str_to_pylist.append_basic_block("cvt_body")
        loop_done = self.rawlist_str_to_pylist.append_basic_block("cvt_done")
        builder = ir.builder_(entry)
        list_arg, length_arg = self.rawlist_str_to_pylist.args
        src_struct = builder.bitcast(
            list_arg, ir.PointerType(self.raw_list_struct_type)
        )
        items = builder.load(_struct_gep(builder, src_struct, 2))
        result = builder.call(self.create_list, [])
        idx_ptr = builder.alloca(i64, None, 'cvt_i')
        builder.store(zero64, idx_ptr)
        builder.branch(loop_check)

        builder.position_at_end(loop_check)
        i_val = builder.load(idx_ptr)
        builder.cbranch(
            builder.icmp_signed("<", i_val, length_arg), loop_body, loop_done
        )

        builder.position_at_end(loop_body)
        items_i64 = builder.bitcast(items, ir.PointerType(i64))
        bits = builder.load(builder.gep(items_i64, [i_val]))
        boxed = builder.call(
            self.rawstr_to_pystr, [builder.inttoptr(bits, i8p)]
        )
        builder.call(self.list_append, [result, boxed])
        builder.store(builder.add(i_val, one64), idx_ptr)
        builder.branch(loop_check)

        builder.position_at_end(loop_done)
        builder.ret(result)

        # i8* pylist_to_rawlist_str(PyObject* list) - box -> raw, copying
        # each element (tag check: non-str elements panic). The box itself
        # must be a list too: validated like unbox_int (a null box and a
        # wrong tag take the same error block) before the payload is read
        self.pylist_to_rawlist_str = ir.func_(
            self.module,
            ir.FunctionType(i8p, [pyobj_ptr], False), 'pylist_to_rawlist_str',

        )
        entry = self.pylist_to_rawlist_str.append_basic_block("entry")
        is_list_block = self.pylist_to_rawlist_str.append_basic_block("p2s_is_list")
        list_ok_block = self.pylist_to_rawlist_str.append_basic_block("p2s_ok")
        loop_check = self.pylist_to_rawlist_str.append_basic_block("p2s_check")
        loop_body = self.pylist_to_rawlist_str.append_basic_block("p2s_body")
        loop_done = self.pylist_to_rawlist_str.append_basic_block("p2s_done")
        bad_tag_block = self.pylist_to_rawlist_str.append_basic_block("p2s_bad_tag")
        builder = ir.builder_(entry)
        (list_arg,) = self.pylist_to_rawlist_str.args
        builder.cbranch(
            builder.icmp_signed("==", list_arg, ir.const_(pyobj_ptr, None)),
            bad_tag_block, is_list_block,
        )
        builder.position_at_end(is_list_block)
        box_tag = builder.load(builder.gep(list_arg, [zero32b, zero32b]))
        builder.cbranch(
            builder.icmp_signed("==", box_tag, ir.const_(ir.IntType(32), 4)),
            list_ok_block, bad_tag_block,
        )

        builder.position_at_end(list_ok_block)
        struct_ptr = builder.bitcast(
            builder.load(builder.gep(list_arg, [zero32b, one32b])),
            ir.PointerType(self.list_struct_type),
        )
        length = builder.load(_struct_gep(builder, struct_ptr, 0))
        items = builder.load(_struct_gep(builder, struct_ptr, 2))
        raw = builder.call(self.rawlist_new, [ir.const_(i64, 8)])
        idx_ptr = builder.alloca(i64, None, 'p2s_i')
        builder.store(zero64, idx_ptr)
        builder.branch(loop_check)

        builder.position_at_end(loop_check)
        i_val = builder.load(idx_ptr)
        builder.cbranch(
            builder.icmp_signed("<", i_val, length), loop_body, loop_done
        )

        builder.position_at_end(loop_body)
        elem = builder.load(builder.gep(items, [i_val]))
        raw_elem = builder.call(self.pystr_to_rawstr, [elem])
        builder.call(self.rawlist_str_push, [raw, raw_elem])
        builder.store(builder.add(i_val, one64), idx_ptr)
        builder.branch(loop_check)

        builder.position_at_end(loop_done)
        builder.ret(raw)

        builder.position_at_end(bad_tag_block)
        msg = self._create_global_string_with_builder(
            "TypeError: expected a list", builder
        )
        self._emit_panic(builder, msg)

    def _emit_rawlist_access(self):
        i64 = ir.IntType(64)
        i8p = ir.PointerType(ir.IntType(8))
        zero64 = ir.const_(i64, 0)


        # void rawlist_get(i8* list, i64 index, i8* out_ptr, i64 elem_size)
        # Bounds are checked; OOB aborts like list_get.
        self.rawlist_get = ir.func_(
            self.module,
            ir.FunctionType(ir.VoidType(), [i8p, i64, i8p, i64], False), 'rawlist_get',

        )
        entry = self.rawlist_get.append_basic_block("entry")
        bounds_block = self.rawlist_get.append_basic_block("bounds")
        negative_block = self.rawlist_get.append_basic_block("negative")
        ok_block = self.rawlist_get.append_basic_block("ok")
        error_block = self.rawlist_get.append_basic_block("index_error")
        builder = ir.builder_(entry)
        list_arg, index_arg, out_arg, size_arg = self.rawlist_get.args
        struct_ptr = builder.bitcast(
            list_arg, ir.PointerType(self.raw_list_struct_type)
        )
        length = builder.load(_struct_gep(builder, struct_ptr, 0))
        is_negative = builder.icmp_signed("<", index_arg, zero64)
        builder.cbranch(is_negative, negative_block, bounds_block)

        builder.position_at_end(negative_block)
        adjusted = builder.add(index_arg, length)
        builder.branch(bounds_block)

        builder.position_at_end(bounds_block)
        adj_phi = builder.phi(i64)
        adj_phi.add_incoming(index_arg, entry)
        adj_phi.add_incoming(adjusted, negative_block)
        in_range = self._index_in_range(builder, adj_phi, length)
        if self.checks:
            builder.cbranch(in_range, ok_block, error_block)
        else:
            builder.branch(ok_block)

        builder.position_at_end(error_block)
        msg = self._create_global_string_with_builder(
            "IndexError: list index out of range", builder
        )
        self._emit_panic(builder, msg)

        builder.position_at_end(ok_block)
        items = builder.load(_struct_gep(builder, struct_ptr, 2))
        items_i64 = builder.bitcast(items, ir.PointerType(i64))
        slot = builder.gep(items_i64, [adj_phi])
        builder.store(builder.load(slot), builder.bitcast(out_arg, ir.PointerType(i64)))
        builder.ret_void()

        # void rawlist_set(i8* list, i64 index, i8* elem_ptr, i64 elem_size)
        self.rawlist_set = ir.func_(
            self.module,
            ir.FunctionType(ir.VoidType(), [i8p, i64, i8p, i64], False), 'rawlist_set',

        )
        entry = self.rawlist_set.append_basic_block("entry")
        neg_block = self.rawlist_set.append_basic_block("negative")
        bounds_block = self.rawlist_set.append_basic_block("bounds")
        ok_block = self.rawlist_set.append_basic_block("ok")
        error_block = self.rawlist_set.append_basic_block("index_error")
        builder = ir.builder_(entry)
        list_arg, index_arg, elem_arg, size_arg = self.rawlist_set.args
        struct_ptr = builder.bitcast(
            list_arg, ir.PointerType(self.raw_list_struct_type)
        )
        length = builder.load(_struct_gep(builder, struct_ptr, 0))
        builder.cbranch(
            builder.icmp_signed("<", index_arg, zero64), neg_block, bounds_block
        )

        builder.position_at_end(neg_block)
        adjusted = builder.add(index_arg, length)
        builder.branch(bounds_block)

        builder.position_at_end(bounds_block)
        adj_phi = builder.phi(i64)
        adj_phi.add_incoming(index_arg, entry)
        adj_phi.add_incoming(adjusted, neg_block)
        in_range = self._index_in_range(builder, adj_phi, length)
        if self.checks:
            builder.cbranch(in_range, ok_block, error_block)
        else:
            builder.branch(ok_block)

        builder.position_at_end(error_block)
        msg = self._create_global_string_with_builder(
            "IndexError: list assignment index out of range", builder
        )
        self._emit_panic(builder, msg)

        builder.position_at_end(ok_block)
        items = builder.load(_struct_gep(builder, struct_ptr, 2))
        items_i64 = builder.bitcast(items, ir.PointerType(i64))
        slot = builder.gep(items_i64, [adj_phi])
        elem_bits = builder.load(builder.bitcast(elem_arg, ir.PointerType(i64)))
        builder.store(elem_bits, slot)
        builder.ret_void()

        # void rawlist_delete_at(i8* list, i64 index) and
        # void rawlist_str_delete_at(i8* list, i64 index) - `del l[i]`
        # on a typed list: the same bounds check as the accesses, then
        # the tail shifts left and the length shrinks (the str variant
        # frees the removed element first). `del` on a typed list used
        # to box the list and run dict_pop on the copy: a SIGSEGV.
        for del_name, del_str in (
            ('rawlist_delete_at', False), ('rawlist_str_delete_at', True),
        ):
            del_fn = ir.func_(
                self.module, ir.FunctionType(ir.VoidType(), [i8p, i64], False),
                del_name,
            )
            d_entry = del_fn.append_basic_block("entry")
            d_neg = del_fn.append_basic_block("del_negative")
            d_bounds = del_fn.append_basic_block("del_bounds")
            d_ok = del_fn.append_basic_block("del_ok")
            d_error = del_fn.append_basic_block("del_index_error")
            d_cond = del_fn.append_basic_block("del_cond")
            d_body = del_fn.append_basic_block("del_body")
            d_done = del_fn.append_basic_block("del_done")
            b = ir.builder_(d_entry)
            d_list, d_index = del_fn.args
            d_struct = b.bitcast(
                d_list, ir.PointerType(self.raw_list_struct_type)
            )
            d_len = b.load(_struct_gep(b, d_struct, 0))
            b.cbranch(
                b.icmp_signed("<", d_index, ir.const_(i64, 0)),
                d_neg, d_bounds,
            )

            b.position_at_end(d_neg)
            # the wrap is computed on its own edge: a phi may only take
            # a value that dominates that incoming block
            d_wrapped = b.add(d_index, d_len)
            b.branch(d_bounds)

            b.position_at_end(d_bounds)
            d_adj = b.phi(i64)
            d_adj.add_incoming(d_index, d_entry)
            d_adj.add_incoming(d_wrapped, d_neg)
            b.cbranch(self._index_in_range(b, d_adj, d_len), d_ok, d_error)

            b.position_at_end(d_error)
            d_msg = self._create_global_string_with_builder(
                "IndexError: list assignment index out of range", b
            )
            self._emit_panic(b, d_msg)

            b.position_at_end(d_ok)
            d_items = b.load(_struct_gep(b, d_struct, 2))
            d_items_i64 = b.bitcast(d_items, ir.PointerType(i64))
            if del_str:
                # the list owns its element buffers: drop the one removed
                b.call(self.rawstr_free, [
                    b.inttoptr(
                        b.load(b.gep(d_items_i64, [d_adj])),
                        ir.PointerType(ir.IntType(8)),
                    )
                ])
            d_i = b.alloca(i64, None, "del_i")
            b.store(d_adj, d_i)
            b.branch(d_cond)

            b.position_at_end(d_cond)
            d_cur = b.load(d_i)
            b.cbranch(
                b.icmp_signed("<", b.add(d_cur, ir.const_(i64, 1)), d_len),
                d_body, d_done,
            )

            b.position_at_end(d_body)
            d_cur = b.load(d_i)
            b.store(
                b.load(b.gep(d_items_i64, [b.add(d_cur, ir.const_(i64, 1))])),
                b.gep(d_items_i64, [d_cur]),
            )
            b.store(b.add(d_cur, ir.const_(i64, 1)), d_i)
            b.branch(d_cond)

            b.position_at_end(d_done)
            d_new_len = b.sub(d_len, ir.const_(i64, 1))
            b.store(d_new_len, _struct_gep(b, d_struct, 0))
            # the vacated tail slot must not read as a live element
            b.store(
                ir.const_(i64, 0), b.gep(d_items_i64, [d_new_len])
            )
            b.ret_void()
            if del_str:
                self.rawlist_str_delete_at = del_fn
            else:
                self.rawlist_delete_at = del_fn
        self._create_boxed_str_join()

    def _emit_tagged_core(self):
        """Sum-type runtime (RFC docs/rfc_sum_types.md, S1): values
        are single 16-byte blocks {i32 tag, i64 payload}. Scalar
        members carry the value inline; str/list/dict members carry
        the pointer as bits. Container storage REUSES the existing
        rawlist_i64 / rawdict_si machinery element-wise (8-byte
        slots holding block pointers) - only the recursive frees are
        new here. Emitted lazily (_ensure_tagged_runtime): S1 has no
        front-end trigger, so the corpus .ll is unchanged."""
        i32 = ir.IntType(32)
        i64 = ir.IntType(64)
        i8p = ir.PointerType(ir.IntType(8))
        self.tagged_struct_type = ir.LiteralStructType([i32, i64])

        # i8* tagged_new_scalar(i32 tag, i64 bits)
        self.tagged_new_scalar = ir.func_(
            self.module, ir.FunctionType(i8p, [i32, i64], False),
            'tagged_new_scalar',
        )
        builder = ir.builder_(self.tagged_new_scalar.append_basic_block("entry"))
        tag_a, bits_a = self.tagged_new_scalar.args
        blk = builder.bitcast(
            builder.call(self.malloc, [ir.const_(i64, 16)]),
            ir.PointerType(self.tagged_struct_type),
        )
        builder.store(tag_a, _struct_gep(builder, blk, 0))
        builder.store(bits_a, _struct_gep(builder, blk, 1))
        builder.ret(builder.bitcast(blk, i8p))

        # i8* tagged_new_ptr(i32 tag, i8* p) - str/list/dict members
        self.tagged_new_ptr = ir.func_(
            self.module, ir.FunctionType(i8p, [i32, i8p], False),
            'tagged_new_ptr',
        )
        builder = ir.builder_(self.tagged_new_ptr.append_basic_block("entry"))
        tag_a, ptr_a = self.tagged_new_ptr.args
        blk = builder.bitcast(
            builder.call(self.malloc, [ir.const_(i64, 16)]),
            ir.PointerType(self.tagged_struct_type),
        )
        builder.store(tag_a, _struct_gep(builder, blk, 0))
        builder.store(
            builder.ptrtoint(ptr_a, i64), _struct_gep(builder, blk, 1)
        )
        builder.ret(builder.bitcast(blk, i8p))

        # i32 tagged_tag(i8* b)
        self.tagged_tag = ir.func_(
            self.module, ir.FunctionType(i32, [i8p], False), 'tagged_tag',
        )
        builder = ir.builder_(self.tagged_tag.append_basic_block("entry"))
        (b_arg,) = self.tagged_tag.args
        builder.ret(
            builder.load(
                _struct_gep(builder, builder.bitcast(b_arg, ir.PointerType(self.tagged_struct_type)), 0)
            )
        )

        # i64 tagged_bits(i8* b) - scalar unbox
        self.tagged_bits = ir.func_(
            self.module, ir.FunctionType(i64, [i8p], False), 'tagged_bits',
        )
        builder = ir.builder_(self.tagged_bits.append_basic_block("entry"))
        (b_arg,) = self.tagged_bits.args
        builder.ret(
            builder.load(
                _struct_gep(builder, builder.bitcast(b_arg, ir.PointerType(self.tagged_struct_type)), 1)
            )
        )

        # i8* tagged_ptr(i8* b) - borrowed str/list/dict read
        self.tagged_ptr = ir.func_(
            self.module, ir.FunctionType(i8p, [i8p], False), 'tagged_ptr',
        )
        builder = ir.builder_(self.tagged_ptr.append_basic_block("entry"))
        (b_arg,) = self.tagged_ptr.args
        builder.ret(
            builder.inttoptr(
                builder.load(
                    _struct_gep(builder, builder.bitcast(b_arg, ir.PointerType(self.tagged_struct_type)), 1)
                ),
                i8p,
            )
        )
    def _emit_tagged_frees(self):
        """Sum-type recursive frees (RFC S1). The three tag arguments
        say which members own str/list/dict payloads; every other tag
        is a scalar (or null) and only the block itself is freed.
        Union wrappers emitted in S2 can specialize these to
        constants. Trees only - unions are cycle-free by
        construction."""
        i32 = ir.IntType(32)
        i64 = ir.IntType(64)
        i8p = ir.PointerType(ir.IntType(8))
        zero64 = ir.const_(i64, 0)
        one64 = ir.const_(i64, 1)

        # forward declarations first: the three frees call each other
        # recursively (list -> free -> list), so every function
        # object exists before any body is emitted
        self.tagged_free = ir.func_(
            self.module,
            ir.FunctionType(ir.VoidType(), [i8p, i32, i32, i32], False),
            'tagged_free',
        )
        self.tagged_list_free = ir.func_(
            self.module,
            ir.FunctionType(ir.VoidType(), [i8p, i32, i32, i32], False),
            'tagged_list_free',
        )
        self.tagged_dict_free = ir.func_(
            self.module,
            ir.FunctionType(ir.VoidType(), [i8p, i32, i32, i32], False),
            'tagged_dict_free',
        )

        entry = self.tagged_list_free.append_basic_block("entry")
        cond = self.tagged_list_free.append_basic_block("cond")
        body = self.tagged_list_free.append_basic_block("body")
        skip = self.tagged_list_free.append_basic_block("skip")
        free_el = self.tagged_list_free.append_basic_block("free_el")
        done = self.tagged_list_free.append_basic_block("done")
        builder = ir.builder_(entry)
        rl_a, str_a, list_a, dict_a = self.tagged_list_free.args
        rl_ptr = builder.bitcast(
            rl_a, ir.PointerType(self.raw_list_struct_type)
        )
        items = builder.load(
            _struct_gep(builder, rl_ptr, 2)
        )
        n = builder.load(_struct_gep(builder, rl_ptr, 0))
        i_ptr = builder.alloca(i64, None, 'tl_i')
        builder.store(zero64, i_ptr)
        builder.branch(cond)

        builder.position_at_end(cond)
        idx = builder.load(i_ptr)
        builder.cbranch(
            builder.icmp_signed("<", idx, n), body, done
        )

        builder.position_at_end(body)
        elem = builder.load(
            builder.gep(builder.bitcast(items, ir.PointerType(i64)), [idx])
        )
        builder.cbranch(
            builder.icmp_signed("!=", elem, zero64), free_el, skip
        )

        builder.position_at_end(free_el)
        builder.call(
            self.tagged_free,
            [builder.inttoptr(elem, i8p), str_a, list_a, dict_a],
        )
        builder.branch(skip)

        builder.position_at_end(skip)
        builder.store(builder.add(idx, one64), i_ptr)
        builder.branch(cond)

        builder.position_at_end(done)
        builder.call(self.free, [items])
        builder.call(self.free, [rl_a])
        builder.ret_void()

        entry = self.tagged_dict_free.append_basic_block("entry")
        cond = self.tagged_dict_free.append_basic_block("cond")
        body = self.tagged_dict_free.append_basic_block("body")
        skip = self.tagged_dict_free.append_basic_block("skip")
        free_entry = self.tagged_dict_free.append_basic_block("free_entry")
        done = self.tagged_dict_free.append_basic_block("done")
        builder = ir.builder_(entry)
        d_a, str_a, list_a, dict_a = self.tagged_dict_free.args
        d_ptr = builder.bitcast(
            d_a, ir.PointerType(self.raw_dict_struct_type)
        )
        filled = builder.load(_struct_gep(builder, d_ptr, 1))
        keys = builder.load(
            _struct_gep(builder, d_ptr, 5)
        )
        vals = builder.load(
            _struct_gep(builder, d_ptr, 6)
        )
        i_ptr = builder.alloca(i64, None, 'td_i')
        builder.store(zero64, i_ptr)
        builder.branch(cond)

        builder.position_at_end(cond)
        idx = builder.load(i_ptr)
        builder.cbranch(
            builder.icmp_signed("<", idx, filled), body, done
        )

        builder.position_at_end(body)
        key_bits = builder.load(
            builder.gep(builder.bitcast(keys, ir.PointerType(i64)), [idx])
        )
        val_bits = builder.load(
            builder.gep(builder.bitcast(vals, ir.PointerType(i64)), [idx])
        )
        builder.cbranch(
            builder.icmp_signed("!=", key_bits, zero64), free_entry, skip
        )

        builder.position_at_end(free_entry)
        builder.call(self.rawstr_free, [builder.inttoptr(key_bits, i8p)])
        builder.call(
            self.tagged_free,
            [builder.inttoptr(val_bits, i8p), str_a, list_a, dict_a],
        )
        builder.branch(skip)

        builder.position_at_end(skip)
        builder.store(builder.add(idx, one64), i_ptr)
        builder.branch(cond)

        builder.position_at_end(done)
        builder.call(self.free, [builder.bitcast(keys, i8p)])
        builder.call(self.free, [builder.bitcast(vals, i8p)])
        builder.call(self.free, [d_a])
        builder.ret_void()

        entry = self.tagged_free.append_basic_block("entry")
        chk_str = self.tagged_free.append_basic_block("chk_str")
        chk_list = self.tagged_free.append_basic_block("chk_list")
        drop_str = self.tagged_free.append_basic_block("drop_str")
        drop_list = self.tagged_free.append_basic_block("drop_list")
        drop_dict = self.tagged_free.append_basic_block("drop_dict")
        drop_block = self.tagged_free.append_basic_block("drop_block")
        builder = ir.builder_(entry)
        b_a, str_a, list_a, dict_a = self.tagged_free.args
        builder.cbranch(
            builder.icmp_signed("==", builder.ptrtoint(b_a, i64), zero64),
            drop_block,
            chk_str,
        )

        builder.position_at_end(chk_str)
        blk_s = builder.bitcast(
            b_a, ir.PointerType(self.tagged_struct_type)
        )
        tag_v = builder.load(_struct_gep(builder, blk_s, 0))
        ptr_v = builder.inttoptr(
            builder.load(_struct_gep(builder, blk_s, 1)), i8p
        )
        builder.cbranch(
            builder.icmp_signed("==", tag_v, str_a), drop_str, chk_list
        )

        builder.position_at_end(chk_list)
        chk_dict = self.tagged_free.append_basic_block("chk_dict")
        builder.cbranch(
            builder.icmp_signed("==", tag_v, list_a), drop_list, chk_dict
        )

        builder.position_at_end(chk_dict)
        builder.cbranch(
            builder.icmp_signed("==", tag_v, dict_a), drop_dict, drop_block
        )

        builder.position_at_end(drop_str)
        builder.call(self.rawstr_free, [ptr_v])
        builder.branch(drop_block)

        builder.position_at_end(drop_list)
        builder.call(
            self.tagged_list_free, [ptr_v, str_a, list_a, dict_a]
        )
        builder.branch(drop_block)

        builder.position_at_end(drop_dict)
        builder.call(
            self.tagged_dict_free, [ptr_v, str_a, list_a, dict_a]
        )
        builder.branch(drop_block)

        builder.position_at_end(drop_block)
        builder.call(self.free, [b_a])
        builder.ret_void()

    def _ensure_tagged_runtime(self):
        """Emit the sum-type runtime once, on first use (S2 wires the
        trigger from union annotations; S1 callers are tests only)."""
        if self.tagged_emitted:
            return
        self.tagged_emitted = True
        self._emit_tagged_core()
        self._emit_tagged_frees()
        self._emit_json_builtins()

    def _emit_json_builtins(self):
        """Checked unwrappers for the built-in Json sum type: each
        verifies the tag and aborts loudly on a mismatch (the
        checked-error policy), then reads the payload. Flat open
        coding - no nested functions, no lambdas: the .si plane has
        Rust nested-item semantics (no captures)."""
        i32 = ir.IntType(32)
        i8p = ir.PointerType(ir.IntType(8))
        self._json_typeerr = self._panic_string(
            "TypeError: wrong Json member"
        )

        self.json_unwrap_int = ir.func_(
            self.module, ir.FunctionType(ir.IntType(64), [i8p], False),
            'json_unwrap_int',
        )
        b = ir.builder_(self.json_unwrap_int.append_basic_block("entry"))
        ok = self.json_unwrap_int.append_basic_block("ok")
        bad = self.json_unwrap_int.append_basic_block("bad")
        blk = b.bitcast(
            self.json_unwrap_int.args[0],
            ir.PointerType(self.tagged_struct_type),
        )
        tag_v = b.load(_struct_gep(b, blk, 0))
        b.cbranch(
            b.icmp_signed("==", tag_v, ir.const_(i32, JSON_TAG_INT)),
            ok,
            bad,
        )
        b.position_at_end(bad)
        msg = b.gep(
            self._json_typeerr, [ir.const_(i32, 0), ir.const_(i32, 0)]
        )
        self._emit_panic(b, msg)
        b.position_at_end(ok)
        b.ret(b.load(_struct_gep(b, blk, 1)))

        self.json_unwrap_float = ir.func_(
            self.module, ir.FunctionType(ir.DoubleType(), [i8p], False),
            'json_unwrap_float',
        )
        b = ir.builder_(self.json_unwrap_float.append_basic_block("entry"))
        ok = self.json_unwrap_float.append_basic_block("ok")
        bad = self.json_unwrap_float.append_basic_block("bad")
        blk = b.bitcast(
            self.json_unwrap_float.args[0],
            ir.PointerType(self.tagged_struct_type),
        )
        tag_v = b.load(_struct_gep(b, blk, 0))
        b.cbranch(
            b.icmp_signed("==", tag_v, ir.const_(i32, JSON_TAG_FLOAT)),
            ok,
            bad,
        )
        b.position_at_end(bad)
        msg = b.gep(
            self._json_typeerr, [ir.const_(i32, 0), ir.const_(i32, 0)]
        )
        self._emit_panic(b, msg)
        b.position_at_end(ok)
        b.ret(b.bitcast(b.load(_struct_gep(b, blk, 1)), ir.DoubleType()))

        self.json_unwrap_bool = ir.func_(
            self.module, ir.FunctionType(ir.IntType(1), [i8p], False),
            'json_unwrap_bool',
        )
        b = ir.builder_(self.json_unwrap_bool.append_basic_block("entry"))
        ok = self.json_unwrap_bool.append_basic_block("ok")
        bad = self.json_unwrap_bool.append_basic_block("bad")
        blk = b.bitcast(
            self.json_unwrap_bool.args[0],
            ir.PointerType(self.tagged_struct_type),
        )
        tag_v = b.load(_struct_gep(b, blk, 0))
        b.cbranch(
            b.icmp_signed("==", tag_v, ir.const_(i32, JSON_TAG_BOOL)),
            ok,
            bad,
        )
        b.position_at_end(bad)
        msg = b.gep(
            self._json_typeerr, [ir.const_(i32, 0), ir.const_(i32, 0)]
        )
        self._emit_panic(b, msg)
        b.position_at_end(ok)
        b.ret(b.trunc(b.load(_struct_gep(b, blk, 1)), ir.IntType(1)))

        self.json_unwrap_str = ir.func_(
            self.module, ir.FunctionType(i8p, [i8p], False),
            'json_unwrap_str',
        )
        b = ir.builder_(self.json_unwrap_str.append_basic_block("entry"))
        ok = self.json_unwrap_str.append_basic_block("ok")
        bad = self.json_unwrap_str.append_basic_block("bad")
        blk = b.bitcast(
            self.json_unwrap_str.args[0],
            ir.PointerType(self.tagged_struct_type),
        )
        tag_v = b.load(_struct_gep(b, blk, 0))
        b.cbranch(
            b.icmp_signed("==", tag_v, ir.const_(i32, JSON_TAG_STR)),
            ok,
            bad,
        )
        b.position_at_end(bad)
        msg = b.gep(
            self._json_typeerr, [ir.const_(i32, 0), ir.const_(i32, 0)]
        )
        self._emit_panic(b, msg)
        b.position_at_end(ok)
        b.ret(b.inttoptr(b.load(_struct_gep(b, blk, 1)), i8p))

        self.json_unwrap_list = ir.func_(
            self.module, ir.FunctionType(i8p, [i8p], False),
            'json_unwrap_list',
        )
        b = ir.builder_(self.json_unwrap_list.append_basic_block("entry"))
        ok = self.json_unwrap_list.append_basic_block("ok")
        bad = self.json_unwrap_list.append_basic_block("bad")
        blk = b.bitcast(
            self.json_unwrap_list.args[0],
            ir.PointerType(self.tagged_struct_type),
        )
        tag_v = b.load(_struct_gep(b, blk, 0))
        b.cbranch(
            b.icmp_signed("==", tag_v, ir.const_(i32, JSON_TAG_LIST)),
            ok,
            bad,
        )
        b.position_at_end(bad)
        msg = b.gep(
            self._json_typeerr, [ir.const_(i32, 0), ir.const_(i32, 0)]
        )
        self._emit_panic(b, msg)
        b.position_at_end(ok)
        b.ret(b.inttoptr(b.load(_struct_gep(b, blk, 1)), i8p))

        self.json_unwrap_dict = ir.func_(
            self.module, ir.FunctionType(i8p, [i8p], False),
            'json_unwrap_dict',
        )
        b = ir.builder_(self.json_unwrap_dict.append_basic_block("entry"))
        ok = self.json_unwrap_dict.append_basic_block("ok")
        bad = self.json_unwrap_dict.append_basic_block("bad")
        blk = b.bitcast(
            self.json_unwrap_dict.args[0],
            ir.PointerType(self.tagged_struct_type),
        )
        tag_v = b.load(_struct_gep(b, blk, 0))
        b.cbranch(
            b.icmp_signed("==", tag_v, ir.const_(i32, JSON_TAG_DICT)),
            ok,
            bad,
        )
        b.position_at_end(bad)
        msg = b.gep(
            self._json_typeerr, [ir.const_(i32, 0), ir.const_(i32, 0)]
        )
        self._emit_panic(b, msg)
        b.position_at_end(ok)
        b.ret(b.inttoptr(b.load(_struct_gep(b, blk, 1)), i8p))
    def _emit_rawdict_probe(self, name, ret_type, arg_types, on_hit, on_miss):
        """Shared tombstone-skipping probe for rawdict helpers.

        on_hit(builder, func, entry_index) and on_miss(builder, func)
        receive a positioned builder and must ret.
        """
        i64 = ir.IntType(64)
        one64 = ir.const_(i64, 1)
        zero64 = ir.const_(i64, 0)
        func = ir.func_(
            self.module,
            ir.FunctionType(ret_type, arg_types, False), name,

        )
        entry = func.append_basic_block("entry")
        probe_test = func.append_basic_block("probe_test")
        tomb_or_match = func.append_basic_block("probe_tomb")
        match_check = func.append_basic_block("probe_match")
        hit_block = func.append_basic_block("hit")
        probe_step = func.append_basic_block("probe_step")
        miss_block = func.append_basic_block("miss")
        b = ir.builder_(entry)
        dict_arg, key_arg = func.args[0], func.args[1]
        struct_ptr = b.bitcast(
            dict_arg, ir.PointerType(self.raw_dict_struct_type)
        )
        mask = b.load(_struct_gep(b, struct_ptr, 3))
        probe_slot = b.alloca(i64, None, 'probe_slot')
        b.store(b.and_(key_arg, mask), probe_slot)
        b.branch(probe_test)

        b.position_at_end(probe_test)
        table_now = b.load(_struct_gep(b, struct_ptr, 4))
        slot_now = b.load(probe_slot)
        slot_entry = b.load(b.gep(table_now, [slot_now]))
        is_empty = b.icmp_signed("==", slot_entry, zero64)
        b.cbranch(is_empty, miss_block, tomb_or_match)

        b.position_at_end(tomb_or_match)
        is_tomb = b.icmp_signed("==", slot_entry, ir.const_(i64, -1))
        b.cbranch(is_tomb, probe_step, match_check)

        b.position_at_end(match_check)
        entry_index = b.sub(slot_entry, one64)
        keys_now = b.load(_struct_gep(b, struct_ptr, 5))
        stored_key = b.load(b.gep(keys_now, [entry_index]))
        is_match = b.icmp_signed("==", stored_key, key_arg)
        b.cbranch(is_match, hit_block, probe_step)

        b.position_at_end(hit_block)
        hit_slot = table_now
        # on_hit may need the probe slot for tombstoning (pop)
        on_hit(b, func, entry_index, slot_now, hit_slot)

        b.position_at_end(probe_step)
        mask_step = b.load(_struct_gep(b, struct_ptr, 3))
        b.store(b.and_(b.add(slot_now, one64), mask_step), probe_slot)
        b.branch(probe_test)

        b.position_at_end(miss_block)
        on_miss(b, func)
        return func

    def _rawdict_probe_struct(self, b, func):
        return b.bitcast(
            func.args[0], ir.PointerType(self.raw_dict_struct_type)
        )

    def _rawdict_load_value_at(self, b, func, entry_index):
        vals_now = b.load(_struct_gep(b, self._rawdict_probe_struct(b, func), 6))
        return b.load(b.gep(vals_now, [entry_index]))

    def _rawdict_pop_or_hit(self, b, func, entry_index, slot_now, table_now):
        i64 = ir.IntType(64)
        b.store(ir.const_(i64, -1), b.gep(table_now, [slot_now]))
        struct_ptr = self._rawdict_probe_struct(b, func)
        count = b.load(_struct_gep(b, struct_ptr, 0))
        b.store(
            b.sub(count, ir.const_(i64, 1)), _struct_gep(b, struct_ptr, 0)
        )
        b.ret(self._rawdict_load_value_at(b, func, entry_index))

    def _rawdict_setdefault_miss(self, b, func):
        b.call(self.rawdict_set, [func.args[0], func.args[1], func.args[2]])
        b.ret(func.args[2])

    def _rawdict_slotof_hit(self, b, func, entry_index, _slot, _table):
        vals_now = b.load(_struct_gep(b, self._rawdict_probe_struct(b, func), 6))
        b.ret(
            b.bitcast(
                b.gep(vals_now, [entry_index]),
                ir.PointerType(ir.IntType(8)),
            )
        )

    def _rawdict_slotof_miss(self, b, func):
        zero32 = ir.const_(ir.IntType(32), 0)
        self._emit_panic(b, b.gep(self._key_error_msg, [zero32, zero32]))

    def _rawdict_int_entry_miss(self, b, func):
        b.call(
            self.rawdict_set,
            [func.args[0], func.args[1], func.args[2]],
        )
        b.ret(
            b.call(
                self.rawdict_int_slotof, [func.args[0], func.args[1]]
            )
        )

    def _emit_rawdict_str_probe(self, name, ret_type, arg_types, on_hit, on_miss):
        """Tombstone-skipping probe over str keys (FNV-1a hash,
        rawstr_eq match). on_hit(builder, func, entry_index,
        slot_now, table_now) / on_miss(builder, func) must ret."""
        i64 = ir.IntType(64)
        one64 = ir.const_(i64, 1)
        zero64 = ir.const_(i64, 0)
        i8p = ir.PointerType(ir.IntType(8))
        func = ir.func_(
            self.module,
            ir.FunctionType(ret_type, arg_types, False), name,

        )
        entry = func.append_basic_block("entry")
        probe_test = func.append_basic_block("probe_test")
        tomb_or_match = func.append_basic_block("probe_tomb")
        match_check = func.append_basic_block("probe_match")
        hit_block = func.append_basic_block("hit")
        probe_step = func.append_basic_block("probe_step")
        miss_block = func.append_basic_block("miss")
        b = ir.builder_(entry)
        dict_arg, key_arg = func.args[0], func.args[1]
        struct_ptr = b.bitcast(
            dict_arg, ir.PointerType(self.raw_dict_struct_type)
        )
        mask = b.load(_struct_gep(b, struct_ptr, 3))
        probe_slot = b.alloca(i64, None, 'sprobe_slot')
        b.store(
            b.and_(b.call(self.rawstr_fnv, [key_arg]), mask),
            probe_slot,
        )
        b.branch(probe_test)

        b.position_at_end(probe_test)
        table_now = b.load(_struct_gep(b, struct_ptr, 4))
        slot_now = b.load(probe_slot)
        slot_entry = b.load(b.gep(table_now, [slot_now]))
        is_empty = b.icmp_signed("==", slot_entry, zero64)
        b.cbranch(is_empty, miss_block, tomb_or_match)

        b.position_at_end(tomb_or_match)
        is_tomb = b.icmp_signed("==", slot_entry, ir.const_(i64, -1))
        b.cbranch(is_tomb, probe_step, match_check)

        b.position_at_end(match_check)
        entry_index = b.sub(slot_entry, one64)
        keys_now = b.load(_struct_gep(b, struct_ptr, 5))
        stored_bits = b.load(b.gep(keys_now, [entry_index]))
        stored_key = b.inttoptr(stored_bits, i8p)
        is_match = b.call(self.rawstr_eq, [stored_key, key_arg])
        b.cbranch(is_match, hit_block, probe_step)

        b.position_at_end(hit_block)
        on_hit(b, func, entry_index, slot_now, table_now)

        b.position_at_end(probe_step)
        mask_step = b.load(_struct_gep(b, struct_ptr, 3))
        b.store(b.and_(b.add(slot_now, one64), mask_step), probe_slot)
        b.branch(probe_test)

        b.position_at_end(miss_block)
        on_miss(b, func)
        return func

    def _rawdict_str_key_error(self, b, func):
        zero32 = ir.const_(ir.IntType(32), 0)
        self._emit_panic(b, b.gep(self._key_error_msg, [zero32, zero32]))

    def _rawdict_str_del_hit(self, b, func, entry_index, slot_now, table_now):
        i64 = ir.IntType(64)
        zero64 = ir.const_(i64, 0)
        i8p = ir.PointerType(ir.IntType(8))
        keys_now = b.load(_struct_gep(b, self._rawdict_probe_struct(b, func), 5))
        key_bits = b.load(b.gep(keys_now, [entry_index]))
        b.call(self.rawstr_free, [b.inttoptr(key_bits, i8p)])
        # null the entry so rawdict_str_clear skips it (the entries
        # array still holds the dangling pointer otherwise)
        b.store(zero64, b.gep(keys_now, [entry_index]))
        b.store(ir.const_(i64, -1), b.gep(table_now, [slot_now]))
        struct_ptr = self._rawdict_probe_struct(b, func)
        count = b.load(_struct_gep(b, struct_ptr, 0))
        b.store(
            b.sub(count, ir.const_(i64, 1)), _struct_gep(b, struct_ptr, 0)
        )
        b.ret(self._rawdict_load_value_at(b, func, entry_index))

    def _rawdict_str_setdefault_miss(self, b, func):
        b.call(
            self.rawdict_str_set,
            [func.args[0], func.args[1], func.args[2]],
        )
        b.ret(func.args[2])

    def _rawdict_str_entry_miss(self, b, func):
        b.call(
            self.rawdict_str_set,
            [func.args[0], func.args[1], func.args[2]],
        )
        b.ret(
            b.call(
                self.rawdict_str_slotof, [func.args[0], func.args[1]]
            )
        )

    def _emit_seq_len(self, b, byte_value):
        """UTF-8 sequence length from a lead byte (invalid -> 1)."""
        i64 = ir.IntType(64)
        one64 = ir.const_(i64, 1)
        b8 = ir.IntType(8)
        two = b.icmp_signed(
            "==",
            b.and_(byte_value, ir.const_(b8, 0xE0)),
            ir.const_(b8, 0xC0),
        )
        three = b.icmp_signed(
            "==",
            b.and_(byte_value, ir.const_(b8, 0xF0)),
            ir.const_(b8, 0xE0),
        )
        four = b.icmp_signed(
            "==",
            b.and_(byte_value, ir.const_(b8, 0xF8)),
            ir.const_(b8, 0xF0),
        )
        len2 = b.select(four, ir.const_(i64, 4), one64)
        len3 = b.select(three, ir.const_(i64, 3), len2)
        return b.select(two, ir.const_(i64, 2), len3)

    def _build_rawstr(self, builder, header_len, data_len, data_value, cp_len):
        """Shared prologue: fresh struct + data buffer, fields set."""
        i64 = ir.IntType(64)
        fresh = builder.bitcast(
            builder.call(self.malloc, [ir.const_(i64, 32)]),
            ir.PointerType(self.rawstr_struct_type),
        )
        builder.store(header_len, _struct_gep(builder, fresh, 0))
        builder.store(header_len, _struct_gep(builder, fresh, 1))
        builder.store(data_value, _struct_gep(builder, fresh, 2))
        builder.store(cp_len, _struct_gep(builder, fresh, 3))
        return fresh

    def _join_item_at(self, builder, join_struct, index):
        i64 = ir.IntType(64)
        i8p = ir.PointerType(ir.IntType(8))
        items = builder.load(_struct_gep(builder, join_struct, 2))
        items_i64 = builder.bitcast(items, ir.PointerType(i64))
        return builder.inttoptr(
            builder.load(builder.gep(items_i64, [index])), i8p
        )

    def _emit_affix(self, fn_name, is_prefix):
        i32 = ir.IntType(32)
        i64 = ir.IntType(64)
        i8p = ir.PointerType(ir.IntType(8))
        func = ir.func_(
            self.module,
            ir.FunctionType(ir.IntType(1), [i8p, i8p, i64], False), fn_name,

        )
        entry = func.append_basic_block("entry")
        cmp_blk = func.append_basic_block("affix_cmp")
        false_blk = func.append_basic_block("affix_false")
        join_blk = func.append_basic_block("affix_join")
        b = ir.builder_(entry)
        s_arg, p_arg, plen_arg = func.args
        s_struct = b.bitcast(s_arg, ir.PointerType(self.rawstr_struct_type))
        s_len = _rawstr_load_len(b, s_struct)
        fits = b.icmp_signed("<=", plen_arg, s_len)
        b.cbranch(fits, cmp_blk, false_blk)

        b.position_at_end(cmp_blk)
        s_data = _rawstr_load_data(b, s_struct)
        if not is_prefix:
            s_data = b.gep(s_data, [b.sub(s_len, plen_arg)])
        cmp_r = b.call(self.memcmp, [s_data, p_arg, plen_arg])
        eq = b.icmp_signed("==", cmp_r, ir.const_(i32, 0))
        b.branch(join_blk)

        b.position_at_end(false_blk)
        b.branch(join_blk)

        b.position_at_end(join_blk)
        res = b.phi(ir.IntType(1))
        res.add_incoming(eq, cmp_blk)
        res.add_incoming(ir.const_(ir.IntType(1), 0), false_blk)
        b.ret(res)
        return func

    def _emit_numeric_parse(self):
        """int()/float() of a string with Python's grammar, not libc's.

        strtol stops at the first '_' (int("1_000") answered 1), knows no
        0b/0o prefix (so the self-hosted front end read its own 0o17 as 0:
        its literal conversion is int(text, 8)) and accepts trailing
        garbage (int("12abc") answered 12); strtod accepts "0x1p3" and
        drops "1.5x". These scanners answer a status instead:

            i32 rawstr_parse_int(i8* s, i64 base, i64* out)
                0 ok | 1 invalid literal | 2 base out of range
                | 3 beyond i64 (Python would go on with bignums)
            i32 rawstr_parse_float(i8* s, double* out)
                0 ok | 1 invalid literal

        A validated float literal is still converted by strtod, which is
        correctly rounded where these programs run. ASCII only: Python
        also strips Unicode whitespace and reads Unicode digits; both are
        refused here (documented boundary). Every byte read is guarded by
        the length - the buffer may end at its allocation."""
        i8 = ir.IntType(8)
        i1 = ir.IntType(1)
        i32 = ir.IntType(32)
        i64 = ir.IntType(64)
        i8p = ir.PointerType(i8)
        i64p = ir.PointerType(i64)
        st_ty = ir.PointerType(self.rawstr_struct_type)
        false1 = ir.const_(i1, 0)
        true1 = ir.const_(i1, 1)

        one64 = ir.const_(i64, 1)
        # the nested helper takes everything it uses as a parameter,
        # the builder and the constant included: in the flattened .si a
        # nested function may reference neither an enclosing local nor
        # the module (Rust no-capture semantics)
        def skip_ws(b, one, i_p, n, p, sp_fn, head, chk, body, nxt):
            """while i < n and space(p[i]): i += 1; then nxt. The byte is
            only read once the length check has passed."""
            b.position_at_end(head)
            b.cbranch(b.icmp_signed("<", b.load(i_p), n), chk, nxt)
            b.position_at_end(chk)
            cur = b.load(b.gep(p, [b.load(i_p)]))
            b.cbranch(b.call(sp_fn, [cur]), body, nxt)
            b.position_at_end(body)
            b.store(b.add(b.load(i_p), one), i_p)
            b.branch(head)

        # i64 rawstr_digit_val(i8 c): 0..35 for [0-9a-zA-Z], else -1.
        # zext, not sext: a continuation byte is negative as i8
        dv = ir.func_(self.module, ir.FunctionType(i64, [i8], False),
                      'rawstr_digit_val')
        (dv_c,) = dv.args
        dv_entry = dv.append_basic_block("entry")
        dv_dec = dv.append_basic_block("dv_dec")
        dv_low = dv.append_basic_block("dv_low")
        dv_az = dv.append_basic_block("dv_az")
        dv_up = dv.append_basic_block("dv_up")
        b = ir.builder_(dv_entry)
        u = b.zext(dv_c, i64)
        b.cbranch(b.icmp_signed("<=", u, ir.const_(i64, 57)), dv_dec, dv_low)
        b.position_at_end(dv_dec)
        b.ret(b.select(b.icmp_signed(">=", u, ir.const_(i64, 48)), b.sub(u, ir.const_(i64, 48)),
                       ir.const_(i64, -1)))
        b.position_at_end(dv_low)
        b.cbranch(b.icmp_signed(">=", u, ir.const_(i64, 97)), dv_az, dv_up)
        b.position_at_end(dv_az)
        b.ret(b.select(b.icmp_signed("<=", u, ir.const_(i64, 122)), b.sub(u, ir.const_(i64, 87)),
                       ir.const_(i64, -1)))
        b.position_at_end(dv_up)
        b.ret(b.select(b.icmp_signed(">=", u, ir.const_(i64, 65)), b.sub(u, ir.const_(i64, 55)),
                       ir.const_(i64, -1)))

        # i1 rawstr_byte_is_space(i8 c): int()/float() strip the ASCII
        # whitespace Python's str.strip() removes
        sp_fn = ir.func_(self.module, ir.FunctionType(i1, [i8], False),
                         'rawstr_byte_is_space')
        (sp_c,) = sp_fn.args
        b = ir.builder_(sp_fn.append_basic_block("entry"))
        tab = b.and_(b.icmp_signed("<=", ir.const_(i8, 9), sp_c),
                     b.icmp_signed("<=", sp_c, ir.const_(i8, 13)))
        b.ret(b.or_(b.icmp_signed("==", sp_c, ir.const_(i8, 32)), tab))

        # ---- i32 rawstr_parse_int(i8* s, i64 base, i64* out)
        fn = ir.func_(self.module,
                      ir.FunctionType(i32, [i8p, i64, i64p], False),
                      'rawstr_parse_int')
        s_arg, base_arg, out_arg = fn.args
        entry = fn.append_basic_block("entry")
        bad = fn.append_basic_block("pi_bad")
        bad_base = fn.append_basic_block("pi_bad_base")
        too_big = fn.append_basic_block("pi_too_big")
        ws1 = fn.append_basic_block("pi_ws1")
        ws1_chk = fn.append_basic_block("pi_ws1_chk")
        ws1_body = fn.append_basic_block("pi_ws1_body")
        sign_chk = fn.append_basic_block("pi_sign_chk")
        sign_l = fn.append_basic_block("pi_sign_l")
        sign_l2 = fn.append_basic_block("pi_sign_l2")
        sign_neg = fn.append_basic_block("pi_sign_neg")
        sign_pos = fn.append_basic_block("pi_sign_pos")
        pre_chk = fn.append_basic_block("pi_pre_chk")
        pre_l1 = fn.append_basic_block("pi_pre_l1")
        pre_l2 = fn.append_basic_block("pi_pre_l2")
        pre_l3 = fn.append_basic_block("pi_pre_l3")
        pre_has = fn.append_basic_block("pi_pre_has")
        pre_set = fn.append_basic_block("pi_pre_set")
        pre_cmp = fn.append_basic_block("pi_pre_cmp")
        pre_skip = fn.append_basic_block("pi_pre_skip")
        pre_none = fn.append_basic_block("pi_pre_none")
        base_chk = fn.append_basic_block("pi_base_chk")
        zero_chk = fn.append_basic_block("pi_zero_chk")
        zero_l1 = fn.append_basic_block("pi_zero_l1")
        zero_l2 = fn.append_basic_block("pi_zero_l2")
        dig_head = fn.append_basic_block("pi_dig_head")
        dig_body = fn.append_basic_block("pi_dig_body")
        dig_und = fn.append_basic_block("pi_dig_und")
        dig_und_ok = fn.append_basic_block("pi_dig_und_ok")
        dig_val = fn.append_basic_block("pi_dig_val")
        dig_acc = fn.append_basic_block("pi_dig_acc")
        dig_ov = fn.append_basic_block("pi_dig_ov")
        dig_lim = fn.append_basic_block("pi_dig_lim")
        dig_setov = fn.append_basic_block("pi_dig_setov")
        dig_sto = fn.append_basic_block("pi_dig_sto")
        dig_adv = fn.append_basic_block("pi_dig_adv")
        end_chk = fn.append_basic_block("pi_end_chk")
        ws2 = fn.append_basic_block("pi_ws2")
        ws2_chk = fn.append_basic_block("pi_ws2_chk")
        ws2_body = fn.append_basic_block("pi_ws2_body")
        tail = fn.append_basic_block("pi_tail")
        fin_ov = fn.append_basic_block("pi_fin_ov")
        fin_sel = fn.append_basic_block("pi_fin_sel")
        fin_neg = fn.append_basic_block("pi_fin_neg")
        fin_ok = fn.append_basic_block("pi_fin_ok")

        b = ir.builder_(entry)
        sv = b.bitcast(s_arg, st_ty)
        n = _rawstr_load_len(b, sv)
        p = _rawstr_load_data(b, sv)
        # every mutable lives in ENTRY: an alloca in a loop block
        # re-executes on each iteration
        i_p = b.alloca(i64, None, 'pi_i')
        v_p = b.alloca(i64, None, 'pi_v')
        d_p = b.alloca(i64, None, 'pi_d')
        bs_p = b.alloca(i64, None, 'pi_b')
        ob_p = b.alloca(i64, None, 'pi_ob')
        pv_p = b.alloca(i1, None, 'pi_pv')
        ov_p = b.alloca(i1, None, 'pi_ov')
        ng_p = b.alloca(i1, None, 'pi_ng')
        z0_p = b.alloca(i1, None, 'pi_z0')
        px_p = b.alloca(i1, None, 'pi_px')
        for ptr in (i_p, v_p, d_p):
            b.store(ir.const_(i64, 0), ptr)
        b.store(base_arg, bs_p)
        b.store(base_arg, ob_p)
        for ptr in (pv_p, ov_p, ng_p, z0_p, px_p):
            b.store(false1, ptr)
        b.branch(ws1)
        skip_ws(b, one64, i_p, n, p, sp_fn, ws1, ws1_chk, ws1_body, sign_chk)

        # optional sign
        b.position_at_end(sign_chk)
        b.cbranch(b.icmp_signed("<", b.load(i_p), n), sign_l, pre_chk)
        b.position_at_end(sign_l)
        cur = b.load(b.gep(p, [b.load(i_p)]))
        is_neg = b.icmp_signed("==", cur, ir.const_(i8, 45))
        is_sign = b.or_(is_neg, b.icmp_signed("==", cur, ir.const_(i8, 43)))
        b.cbranch(is_sign, sign_l2, pre_chk)
        b.position_at_end(sign_l2)
        b.cbranch(is_neg, sign_neg, sign_pos)
        b.position_at_end(sign_neg)
        b.store(true1, ng_p)
        b.branch(sign_pos)
        b.position_at_end(sign_pos)
        b.store(b.add(b.load(i_p), ir.const_(i64, 1)), i_p)
        b.branch(pre_chk)

        # 0x / 0o / 0b: selected by base 0, allowed by a matching base,
        # a literal error under any other base ("0x1F" is not decimal)
        b.position_at_end(pre_chk)
        b.cbranch(b.icmp_signed("<", b.load(i_p), n), pre_l1, pre_none)
        b.position_at_end(pre_l1)
        is_zero = b.icmp_signed("==", b.load(b.gep(p, [b.load(i_p)])),
                                ir.const_(i8, 48))
        b.cbranch(is_zero, pre_l2, pre_none)
        b.position_at_end(pre_l2)
        after = b.add(b.load(i_p), ir.const_(i64, 1))
        b.cbranch(b.icmp_signed("<", after, n), pre_l3, pre_none)
        b.position_at_end(pre_l3)
        lc = b.or_(b.load(b.gep(p, [after])), ir.const_(i8, 32))
        pb = b.select(b.icmp_signed("==", lc, ir.const_(i8, 120)), ir.const_(i64, 16),
                      b.select(b.icmp_signed("==", lc, ir.const_(i8, 111)), ir.const_(i64, 8),
                               b.select(b.icmp_signed("==", lc, ir.const_(i8, 98)),
                                        ir.const_(i64, 2), ir.const_(i64, 0))))
        b.store(b.icmp_signed("!=", pb, ir.const_(i64, 0)), px_p)
        b.cbranch(b.load(px_p), pre_has, pre_none)
        b.position_at_end(pre_has)
        b0 = b.load(bs_p)
        b.cbranch(b.icmp_signed("==", b0, ir.const_(i64, 0)), pre_set, pre_cmp)
        b.position_at_end(pre_set)
        b.store(pb, bs_p)
        b.branch(pre_skip)
        b.position_at_end(pre_cmp)
        b.cbranch(b.icmp_signed("==", b0, pb), pre_skip, bad)
        b.position_at_end(pre_skip)
        b.store(b.add(b.load(i_p), ir.const_(i64, 2)), i_p)
        # int("0x_1f", 16): a '_' may follow the prefix as if a digit
        # had (and "0x_" then fails for having no digit at all)
        b.store(true1, pv_p)
        b.branch(base_chk)
        b.position_at_end(pre_none)
        b.branch(base_chk)

        b.position_at_end(base_chk)
        base = b.select(b.icmp_signed("==", b.load(bs_p), ir.const_(i64, 0)),
                        ir.const_(i64, 10), b.load(bs_p))
        b.store(base, bs_p)
        base_bad = b.or_(b.icmp_signed("<", base, ir.const_(i64, 2)),
                         b.icmp_signed(">", base, ir.const_(i64, 36)))
        b.cbranch(base_bad, bad_base, zero_chk)

        # under base 0 a bare leading zero only starts zeros:
        # int("0_0", 0) is 0, int("01", 0) is a ValueError
        b.position_at_end(zero_chk)
        bare0 = b.and_(b.icmp_signed("==", b.load(ob_p), ir.const_(i64, 0)),
                       b.not_(b.load(px_p)))
        b.cbranch(bare0, zero_l1, dig_head)
        b.position_at_end(zero_l1)
        b.cbranch(b.icmp_signed("<", b.load(i_p), n), zero_l2, dig_head)
        b.position_at_end(zero_l2)
        b.store(b.icmp_signed("==", b.load(b.gep(p, [b.load(i_p)])),
                              ir.const_(i8, 48)), z0_p)
        b.branch(dig_head)

        # the digit run: '_' only between two digits (the "previous char
        # was a digit" half; the next half fails as the run ends on it)
        b.position_at_end(dig_head)
        b.cbranch(b.icmp_signed("<", b.load(i_p), n), dig_body, end_chk)
        b.position_at_end(dig_body)
        cur = b.load(b.gep(p, [b.load(i_p)]))
        b.cbranch(b.icmp_signed("==", cur, ir.const_(i8, 95)), dig_und, dig_val)
        b.position_at_end(dig_und)
        b.cbranch(b.load(pv_p), dig_und_ok, bad)
        b.position_at_end(dig_und_ok)
        b.store(false1, pv_p)
        b.store(b.add(b.load(i_p), ir.const_(i64, 1)), i_p)
        b.branch(dig_head)
        b.position_at_end(dig_val)
        d = b.call(dv, [cur])
        in_base = b.and_(b.icmp_signed(">=", d, ir.const_(i64, 0)),
                         b.icmp_signed("<", d, b.load(bs_p)))
        b.cbranch(in_base, dig_acc, end_chk)
        b.position_at_end(dig_acc)
        b.store(true1, pv_p)
        b.store(b.add(b.load(d_p), ir.const_(i64, 1)), d_p)
        lead_bad = b.and_(b.load(z0_p), b.icmp_signed("!=", d, ir.const_(i64, 0)))
        b.cbranch(lead_bad, bad, dig_ov)
        # value * base + d > limit  <=>  value > (limit - d) / base,
        # unsigned: the negative limit is 2**63, past the signed range
        b.position_at_end(dig_ov)
        b.cbranch(b.load(ov_p), dig_adv, dig_lim)
        b.position_at_end(dig_lim)
        lim = b.select(b.load(ng_p), ir.const_(i64, -9223372036854775807 - 1),
                       ir.const_(i64, 9223372036854775807))
        bound = b.udiv(b.sub(lim, d), b.load(bs_p))
        b.cbranch(b.icmp_unsigned(">", b.load(v_p), bound),
                  dig_setov, dig_sto)
        b.position_at_end(dig_setov)
        b.store(true1, ov_p)
        b.branch(dig_adv)
        b.position_at_end(dig_sto)
        b.store(b.add(b.mul(b.load(v_p), b.load(bs_p)), d), v_p)
        b.branch(dig_adv)
        b.position_at_end(dig_adv)
        b.store(b.add(b.load(i_p), ir.const_(i64, 1)), i_p)
        b.branch(dig_head)

        b.position_at_end(end_chk)
        no_digits = b.or_(b.icmp_signed("==", b.load(d_p), ir.const_(i64, 0)),
                          b.not_(b.load(pv_p)))
        b.cbranch(no_digits, bad, ws2)
        skip_ws(b, one64, i_p, n, p, sp_fn, ws2, ws2_chk, ws2_body, tail)
        b.position_at_end(tail)
        b.cbranch(b.icmp_signed("==", b.load(i_p), n), fin_ov, bad)
        b.position_at_end(fin_ov)
        b.cbranch(b.load(ov_p), too_big, fin_sel)
        b.position_at_end(fin_sel)
        b.cbranch(b.load(ng_p), fin_neg, fin_ok)
        b.position_at_end(fin_neg)
        b.store(b.sub(ir.const_(i64, 0), b.load(v_p)), out_arg)
        b.ret(ir.const_(i32, 0))
        b.position_at_end(fin_ok)
        b.store(b.load(v_p), out_arg)
        b.ret(ir.const_(i32, 0))
        b.position_at_end(bad)
        b.ret(ir.const_(i32, 1))
        b.position_at_end(bad_base)
        b.ret(ir.const_(i32, 2))
        b.position_at_end(too_big)
        b.ret(ir.const_(i32, 3))
        self.rawstr_parse_int = fn

        # ---- i64 rawstr_copy_digits(i8* p, i64 n, i64* ip, i8* buf,
        #      i64* olp): copy the digit run at *ip into buf at *olp,
        #      skipping a '_' that sits between two digits; answer the
        #      digit count. The run ends on any other character.
        cd = ir.func_(self.module,
                      ir.FunctionType(i64, [i8p, i64, i64p, i8p, i64p],
                                      False),
                      'rawstr_copy_digits')
        cd_p, cd_n, cd_ip, cd_buf, cd_ol = cd.args
        # the entry block is whichever block is created FIRST - the
        # verifier rejects an alloca anywhere else
        cd_entry = cd.append_basic_block("entry")
        cd_head = cd.append_basic_block("cd_head")
        cd_body = cd.append_basic_block("cd_body")
        cd_digit = cd.append_basic_block("cd_digit")
        cd_und = cd.append_basic_block("cd_und")
        cd_und_p = cd.append_basic_block("cd_und_p")
        cd_und_n = cd.append_basic_block("cd_und_n")
        cd_skip = cd.append_basic_block("cd_skip")
        cd_done = cd.append_basic_block("cd_done")
        b = ir.builder_(cd_entry)
        cd_c = b.alloca(i64, None, 'cd_c')
        b.store(ir.const_(i64, 0), cd_c)
        b.branch(cd_head)
        b.position_at_end(cd_head)
        b.cbranch(b.icmp_signed("<", b.load(cd_ip), cd_n), cd_body, cd_done)
        b.position_at_end(cd_body)
        cur = b.load(b.gep(cd_p, [b.load(cd_ip)]))
        is_dig = b.and_(b.icmp_signed("<=", ir.const_(i8, 48), cur),
                        b.icmp_signed("<=", cur, ir.const_(i8, 57)))
        b.cbranch(is_dig, cd_digit, cd_und)
        b.position_at_end(cd_digit)
        at = b.load(cd_ol)
        b.store(cur, b.gep(cd_buf, [at]))
        b.store(b.add(at, ir.const_(i64, 1)), cd_ol)
        b.store(b.add(b.load(cd_ip), ir.const_(i64, 1)), cd_ip)
        b.store(b.add(b.load(cd_c), ir.const_(i64, 1)), cd_c)
        b.branch(cd_head)
        b.position_at_end(cd_und)
        has_prev = b.icmp_signed(">", b.load(cd_c), ir.const_(i64, 0))
        b.cbranch(b.and_(b.icmp_signed("==", cur, ir.const_(i8, 95)), has_prev),
                  cd_und_p, cd_done)
        b.position_at_end(cd_und_p)
        b.cbranch(b.icmp_signed("<", b.add(b.load(cd_ip), ir.const_(i64, 1)), cd_n),
                  cd_und_n, cd_done)
        b.position_at_end(cd_und_n)
        nxt = b.load(b.gep(cd_p, [b.add(b.load(cd_ip), ir.const_(i64, 1))]))
        next_dig = b.and_(b.icmp_signed("<=", ir.const_(i8, 48), nxt),
                          b.icmp_signed("<=", nxt, ir.const_(i8, 57)))
        b.cbranch(next_dig, cd_skip, cd_done)
        b.position_at_end(cd_skip)
        b.store(b.add(b.load(cd_ip), ir.const_(i64, 1)), cd_ip)
        b.branch(cd_head)
        b.position_at_end(cd_done)
        b.ret(b.load(cd_c))

        # ---- i32 rawstr_parse_float(i8* s, double* out): validate
        # Python's literal grammar while copying its characters minus
        # the whitespace and underscores into a scratch buffer; strtod
        # converts the validated text.
        fn = ir.func_(self.module,
                      ir.FunctionType(i32, [i8p, ir.PointerType(
                          ir.DoubleType())], False),
                      'rawstr_parse_float')
        s_arg, out_arg = fn.args
        entry = fn.append_basic_block("entry")
        bad = fn.append_basic_block("pf_bad")
        ws1 = fn.append_basic_block("pf_ws1")
        ws1_chk = fn.append_basic_block("pf_ws1_chk")
        ws1_body = fn.append_basic_block("pf_ws1_body")
        sg_chk = fn.append_basic_block("pf_sg_chk")
        sg_l = fn.append_basic_block("pf_sg_l")
        sg_st = fn.append_basic_block("pf_sg_st")
        sp_chk = fn.append_basic_block("pf_sp_chk")
        sp_l1 = fn.append_basic_block("pf_sp_l1")
        sp_l2 = fn.append_basic_block("pf_sp_l2")
        sp_l3 = fn.append_basic_block("pf_sp_l3")
        nan_chk = fn.append_basic_block("pf_nan_chk")
        do_inf = fn.append_basic_block("pf_do_inf")
        do_nan = fn.append_basic_block("pf_do_nan")
        in_chk = fn.append_basic_block("pf_in_chk")
        in_1 = fn.append_basic_block("pf_in_1")
        in_2 = fn.append_basic_block("pf_in_2")
        in_3 = fn.append_basic_block("pf_in_3")
        in_4 = fn.append_basic_block("pf_in_4")
        in_5 = fn.append_basic_block("pf_in_5")
        in_yes = fn.append_basic_block("pf_in_yes")
        int_blk = fn.append_basic_block("pf_int")
        dot_chk = fn.append_basic_block("pf_dot_chk")
        dot_l = fn.append_basic_block("pf_dot_l")
        dot_st = fn.append_basic_block("pf_dot_st")
        man_chk = fn.append_basic_block("pf_man_chk")
        exp_chk = fn.append_basic_block("pf_exp_chk")
        exp_l = fn.append_basic_block("pf_exp_l")
        exp_st = fn.append_basic_block("pf_exp_st")
        exp_sg = fn.append_basic_block("pf_exp_sg")
        exp_sg_l = fn.append_basic_block("pf_exp_sg_l")
        exp_sg_st = fn.append_basic_block("pf_exp_sg_st")
        exp_run = fn.append_basic_block("pf_exp_run")
        ws2 = fn.append_basic_block("pf_ws2")
        ws2_chk = fn.append_basic_block("pf_ws2_chk")
        ws2_body = fn.append_basic_block("pf_ws2_body")
        tail = fn.append_basic_block("pf_tail")
        fin = fn.append_basic_block("pf_fin")

        b = ir.builder_(entry)
        sv = b.bitcast(s_arg, st_ty)
        n = _rawstr_load_len(b, sv)
        p = _rawstr_load_data(b, sv)
        i_p = b.alloca(i64, None, 'pf_i')
        o_p = b.alloca(i64, None, 'pf_o')
        r1_p = b.alloca(i64, None, 'pf_r1')
        r2_p = b.alloca(i64, None, 'pf_r2')
        r3_p = b.alloca(i64, None, 'pf_r3')
        for ptr in (i_p, o_p, r1_p, r2_p, r3_p):
            b.store(ir.const_(i64, 0), ptr)
        buf = b.call(self.malloc, [b.add(n, ir.const_(i64, 1))])
        b.branch(ws1)
        skip_ws(b, one64, i_p, n, p, sp_fn, ws1, ws1_chk, ws1_body, sg_chk)

        b.position_at_end(sg_chk)
        b.cbranch(b.icmp_signed("<", b.load(i_p), n), sg_l, sp_chk)
        b.position_at_end(sg_l)
        cur = b.load(b.gep(p, [b.load(i_p)]))
        is_sign = b.or_(b.icmp_signed("==", cur, ir.const_(i8, 43)),
                        b.icmp_signed("==", cur, ir.const_(i8, 45)))
        b.cbranch(is_sign, sg_st, sp_chk)
        b.position_at_end(sg_st)
        at = b.load(o_p)
        b.store(cur, b.gep(buf, [at]))
        b.store(b.add(at, ir.const_(i64, 1)), o_p)
        b.store(b.add(b.load(i_p), ir.const_(i64, 1)), i_p)
        b.branch(sp_chk)

        # inf / infinity / nan, any case, after the optional sign
        b.position_at_end(sp_chk)
        b.cbranch(b.icmp_signed("<", b.load(i_p), n), sp_l1, int_blk)
        b.position_at_end(sp_l1)
        lc = b.or_(b.load(b.gep(p, [b.load(i_p)])), ir.const_(i8, 32))
        b.cbranch(b.or_(b.icmp_signed("==", lc, ir.const_(i8, 105)),
                        b.icmp_signed("==", lc, ir.const_(i8, 110))),
                  sp_l2, int_blk)
        b.position_at_end(sp_l2)
        b.cbranch(b.icmp_signed("<", b.add(b.load(i_p), ir.const_(i64, 2)), n),
                  sp_l3, int_blk)
        b.position_at_end(sp_l3)
        c1 = b.or_(b.load(b.gep(p, [b.add(b.load(i_p), ir.const_(i64, 1))])), ir.const_(i8, 32))
        c2 = b.or_(b.load(b.gep(p, [b.add(b.load(i_p), ir.const_(i64, 2))])), ir.const_(i8, 32))
        inf_ok = b.and_(b.and_(b.icmp_signed("==", lc, ir.const_(i8, 105)),
                               b.icmp_signed("==", c1, ir.const_(i8, 110))),
                        b.icmp_signed("==", c2, ir.const_(i8, 102)))
        nan_ok = b.and_(b.and_(b.icmp_signed("==", lc, ir.const_(i8, 110)),
                               b.icmp_signed("==", c1, ir.const_(i8, 97))),
                        b.icmp_signed("==", c2, ir.const_(i8, 110)))
        b.cbranch(inf_ok, do_inf, nan_chk)
        b.position_at_end(nan_chk)
        b.cbranch(nan_ok, do_nan, int_blk)
        b.position_at_end(do_inf)
        b.call(self.memcpy, [
            b.gep(buf, [b.load(o_p)]), b.gep(p, [b.load(i_p)]),
            ir.const_(i64, 3), false1])
        b.store(b.add(b.load(o_p), ir.const_(i64, 3)), o_p)
        b.store(b.add(b.load(i_p), ir.const_(i64, 3)), i_p)
        b.branch(in_chk)
        b.position_at_end(do_nan)
        b.call(self.memcpy, [
            b.gep(buf, [b.load(o_p)]), b.gep(p, [b.load(i_p)]),
            ir.const_(i64, 3), false1])
        b.store(b.add(b.load(o_p), ir.const_(i64, 3)), o_p)
        b.store(b.add(b.load(i_p), ir.const_(i64, 3)), i_p)
        b.branch(ws2)

        # "inity" may follow "inf"; any stop leaves a valid "inf"
        b.position_at_end(in_chk)
        b.cbranch(b.icmp_signed("<", b.add(b.load(i_p), ir.const_(i64, 4)), n),
                  in_1, ws2)
        # (block that checks, offset from i, expected letter | 32,
        #  block that goes on)
        for check_blk, offset, letter, next_blk in (
                (in_1, 0, 105, in_2), (in_2, 1, 110, in_3),
                (in_3, 2, 105, in_4), (in_4, 3, 116, in_5),
                (in_5, 4, 121, in_yes)):
            b.position_at_end(check_blk)
            letter_ok = b.icmp_signed(
                "==",
                b.or_(b.load(b.gep(p, [b.add(b.load(i_p), ir.const_(i64, offset))])),
                      ir.const_(i8, 32)),
                ir.const_(i8, letter))
            b.cbranch(letter_ok, next_blk, ws2)
        b.position_at_end(in_yes)
        b.call(self.memcpy, [
            b.gep(buf, [b.load(o_p)]), b.gep(p, [b.load(i_p)]),
            ir.const_(i64, 5), false1])
        b.store(b.add(b.load(o_p), ir.const_(i64, 5)), o_p)
        b.store(b.add(b.load(i_p), ir.const_(i64, 5)), i_p)
        b.branch(ws2)

        # mantissa: digits [. digits] | . digits
        b.position_at_end(int_blk)
        b.store(b.call(cd, [p, n, i_p, buf, o_p]), r1_p)
        b.branch(dot_chk)
        b.position_at_end(dot_chk)
        b.cbranch(b.icmp_signed("<", b.load(i_p), n), dot_l, man_chk)
        b.position_at_end(dot_l)
        b.cbranch(b.icmp_signed("==", b.load(b.gep(p, [b.load(i_p)])),
                                ir.const_(i8, 46)),
                  dot_st, man_chk)
        b.position_at_end(dot_st)
        at = b.load(o_p)
        b.store(ir.const_(i8, 46), b.gep(buf, [at]))
        b.store(b.add(at, ir.const_(i64, 1)), o_p)
        b.store(b.add(b.load(i_p), ir.const_(i64, 1)), i_p)
        b.store(b.call(cd, [p, n, i_p, buf, o_p]), r2_p)
        b.branch(man_chk)
        b.position_at_end(man_chk)
        b.cbranch(b.icmp_signed("==", b.add(b.load(r1_p), b.load(r2_p)),
                                ir.const_(i64, 0)),
                  bad, exp_chk)

        # optional exponent; its sign may not be followed by nothing
        b.position_at_end(exp_chk)
        b.cbranch(b.icmp_signed("<", b.load(i_p), n), exp_l, ws2)
        b.position_at_end(exp_l)
        cur = b.load(b.gep(p, [b.load(i_p)]))
        b.cbranch(b.icmp_signed("==", b.or_(cur, ir.const_(i8, 32)), ir.const_(i8, 101)),
                  exp_st, ws2)
        b.position_at_end(exp_st)
        at = b.load(o_p)
        b.store(cur, b.gep(buf, [at]))
        b.store(b.add(at, ir.const_(i64, 1)), o_p)
        b.store(b.add(b.load(i_p), ir.const_(i64, 1)), i_p)
        b.branch(exp_sg)
        b.position_at_end(exp_sg)
        b.cbranch(b.icmp_signed("<", b.load(i_p), n), exp_sg_l, exp_run)
        b.position_at_end(exp_sg_l)
        cur = b.load(b.gep(p, [b.load(i_p)]))
        is_sign = b.or_(b.icmp_signed("==", cur, ir.const_(i8, 43)),
                        b.icmp_signed("==", cur, ir.const_(i8, 45)))
        b.cbranch(is_sign, exp_sg_st, exp_run)
        b.position_at_end(exp_sg_st)
        at = b.load(o_p)
        b.store(cur, b.gep(buf, [at]))
        b.store(b.add(at, ir.const_(i64, 1)), o_p)
        b.store(b.add(b.load(i_p), ir.const_(i64, 1)), i_p)
        b.branch(exp_run)
        b.position_at_end(exp_run)
        b.store(b.call(cd, [p, n, i_p, buf, o_p]), r3_p)
        b.cbranch(b.icmp_signed("==", b.load(r3_p), ir.const_(i64, 0)), bad, ws2)

        skip_ws(b, one64, i_p, n, p, sp_fn, ws2, ws2_chk, ws2_body, tail)
        b.position_at_end(tail)
        b.cbranch(b.icmp_signed("==", b.load(i_p), n), fin, bad)
        b.position_at_end(fin)
        b.store(ir.const_(i8, 0), b.gep(buf, [b.load(o_p)]))
        parsed = b.call(self.strtod, [
            buf, ir.const_(ir.PointerType(i8p), None)])
        b.call(self.free, [buf])
        b.store(parsed, out_arg)
        b.ret(ir.const_(i32, 0))
        b.position_at_end(bad)
        b.call(self.free, [buf])
        b.ret(ir.const_(i32, 1))
        self.rawstr_parse_float = fn

    def _emit_str_range_helpers(self):
        """find/rfind/index/startswith/endswith with CPython's start/end
        arguments. All byte ranges arrive CLAMPED (the converter applies
        the negative-index and beyond-length rules against cp_len), so
        these walk [lo, hi) with no bounds drama: matches start only at
        code point boundaries ((byte & 0xC0) != 0x80 - a memcmp hit in
        the middle of a multi-byte char is not a Python match), and the
        answers are ABSOLUTE code point indexes, the same coordinate
        system as 1-arg find."""
        i32 = ir.IntType(32)
        i64 = ir.IntType(64)
        i8p = ir.PointerType(ir.IntType(8))
        zero64 = ir.const_(i64, 0)
        one64 = ir.const_(i64, 1)
        i32 = ir.IntType(32)
        i64 = ir.IntType(64)
        i8p = ir.PointerType(ir.IntType(8))
        zero64 = ir.const_(i64, 0)
        one64 = ir.const_(i64, 1)

        # (rawutf8_cp_count already exists - declared at init with the
        # same predicate walk; the find/rfind hit blocks reuse it to
        # answer ABSOLUTE code point indexes)

        # i64 rawstr_find_range(i8* s, i8* nd, i64 nl, i64 lo, i64 hi)
        # i64 rawstr_rfind_range(...) - the same walk, rightmost match
        made = {}
        for name, reverse in (("rawstr_find_range", False),
                              ("rawstr_rfind_range", True)):
            fn = ir.func_(
                self.module,
                ir.FunctionType(i64, [i8p, i8p, i64, i64, i64], False),
                name,
            )
            made[name] = fn
            entry = fn.append_basic_block("entry")
            empty_check = fn.append_basic_block("fr_empty")
            cond = fn.append_basic_block("fr_cond")
            body = fn.append_basic_block("fr_body")
            boundary = fn.append_basic_block("fr_boundary")
            hit = fn.append_basic_block("fr_hit")
            advance = fn.append_basic_block("fr_advance")
            not_found = fn.append_basic_block("fr_not_found")
            b = ir.builder_(entry)
            s_arg, nd_arg, nl_arg, lo_arg, hi_arg = fn.args
            s_struct = b.bitcast(s_arg, ir.PointerType(
                self.rawstr_struct_type))
            s_data = _rawstr_load_data(b, s_struct)
            # the cursor alloca lives in ENTRY: an alloca in the loop
            # block re-executes every iteration and the re-initialized
            # store made the walk infinite (the 60s ASan timeout)
            b_ptr = b.alloca(i64, None, 'fr_b')
            # an empty needle answers lo (find) / hi (rfind) - CPython:
            # "abc".find("", 1) == 1, "abc".rfind("", 1) == 3
            if not reverse:
                b.store(lo_arg, b_ptr)
                b.cbranch(b.icmp_signed("==", nl_arg, zero64),
                          empty_check, cond)
                b.position_at_end(empty_check)
                b.ret(lo_arg)
            else:
                b.store(b.sub(hi_arg, nl_arg), b_ptr)
                b.cbranch(b.icmp_signed("==", nl_arg, zero64),
                          empty_check, cond)
                b.position_at_end(empty_check)
                b.ret(hi_arg)

            b.position_at_end(cond)
            if not reverse:
                # b in [lo, hi - nl]
                limit = b.sub(hi_arg, nl_arg)
                more = b.icmp_signed("<=", b.load(b_ptr), limit)
                b.cbranch(more, body, not_found)
            else:
                # b walks down from hi - nl to lo
                more = b.icmp_signed(">=", b.load(b_ptr), lo_arg)
                b.cbranch(more, body, not_found)

            b.position_at_end(body)
            cur = b.load(b_ptr)
            is_lead = b.icmp_signed(
                "!=",
                b.and_(
                    b.load(b.gep(s_data, [cur])),
                    ir.const_(ir.IntType(8), 0xC0),
                ),
                ir.const_(ir.IntType(8), 0x80),
            )
            b.cbranch(is_lead, boundary, advance)

            b.position_at_end(boundary)
            cmp_r = b.call(self.memcmp, [
                b.gep(s_data, [cur]), nd_arg, nl_arg
            ])
            is_match = b.icmp_signed("==", cmp_r, ir.const_(i32, 0))
            b.cbranch(is_match, hit, advance)

            b.position_at_end(hit)
            b.ret(b.call(self.rawutf8_cp_count, [s_data, cur]))

            b.position_at_end(advance)
            if not reverse:
                b.store(b.add(cur, one64), b_ptr)
            else:
                # -1 for the miss scan below lo; the loop condition ends
                b.store(b.sub(cur, one64), b_ptr)
            b.branch(cond)

            b.position_at_end(not_found)
            neg1 = ir.const_(i64, -1)
            b.ret(neg1)
        self.rawstr_find_range = made["rawstr_find_range"]
        self.rawstr_rfind_range = made["rawstr_rfind_range"]

        # i1 rawstr_starts_range(i8* s, i8* pd, i64 pl, i64 lo, i64 hi)
        # i1 rawstr_ends_range(...) - CPython's s[start:end] affix test
        made2 = {}
        for name, at_end in (("rawstr_starts_range", False),
                             ("rawstr_ends_range", True)):
            fn = ir.func_(
                self.module,
                ir.FunctionType(ir.IntType(1), [i8p, i8p, i64, i64, i64],
                                False),
                name,
            )
            made2[name] = fn
            entry = fn.append_basic_block("entry")
            cmp_blk = fn.append_basic_block("sr_cmp")
            no_blk = fn.append_basic_block("sr_no")
            b = ir.builder_(entry)
            s_arg, pd_arg, pl_arg, lo_arg, hi_arg = fn.args
            s_struct = b.bitcast(s_arg, ir.PointerType(
                self.rawstr_struct_type))
            s_data = _rawstr_load_data(b, s_struct)
            # the compare offset is a pure entry-block value; the branch
            # terminates entry, so nothing may be emitted after it
            if not at_end:
                at_off = lo_arg
                fits = b.icmp_signed(
                    "<=", b.add(lo_arg, pl_arg), hi_arg
                )
            else:
                at_off = b.sub(hi_arg, pl_arg)
                # ... the affix ends exactly at hi, fits inside
                # [lo, hi), and never reads before the buffer start
                fits = b.and_(
                    b.icmp_signed(">=", hi_arg, pl_arg),
                    b.icmp_signed(">=", b.sub(hi_arg, pl_arg), lo_arg),
                )
            b.cbranch(fits, cmp_blk, no_blk)

            b.position_at_end(cmp_blk)
            cmp_r = b.call(self.memcmp, [
                b.gep(s_data, [at_off]), pd_arg, pl_arg
            ])
            eq = b.icmp_signed("==", cmp_r, ir.const_(i32, 0))
            b.ret(eq)

            b.position_at_end(no_blk)
            b.ret(ir.const_(ir.IntType(1), 0))
        self.rawstr_starts_range = made2["rawstr_starts_range"]
        self.rawstr_ends_range = made2["rawstr_ends_range"]

    def _emit_classify(self, fn_name, pred):
        i64 = ir.IntType(64)
        one64 = ir.const_(i64, 1)
        zero64 = ir.const_(i64, 0)
        i8p = ir.PointerType(ir.IntType(8))
        func = ir.func_(
            self.module,
            ir.FunctionType(ir.IntType(1), [i8p], False), fn_name,

        )
        entry = func.append_basic_block("entry")
        cond = func.append_basic_block("cls_cond")
        body = func.append_basic_block("cls_body")
        fail_blk = func.append_basic_block("cls_fail")
        done_blk = func.append_basic_block("cls_done")
        b = ir.builder_(entry)
        (s_arg,) = func.args
        s_struct = b.bitcast(s_arg, ir.PointerType(self.rawstr_struct_type))
        s_len = _rawstr_load_len(b, s_struct)
        s_data = _rawstr_load_data(b, s_struct)
        idx_ptr = b.alloca(i64, None, 'cls_i')
        b.store(zero64, idx_ptr)
        b.cbranch(b.icmp_signed("==", s_len, zero64), fail_blk, cond)

        b.position_at_end(cond)
        idx = b.load(idx_ptr)
        b.cbranch(b.icmp_signed("<", idx, s_len), body, done_blk)

        b.position_at_end(body)
        byte = b.load(b.gep(s_data, [idx]))
        ok_blk = func.append_basic_block("cls_ok")
        b.cbranch(pred(b, byte), ok_blk, fail_blk)

        b.position_at_end(ok_blk)
        b.store(b.add(idx, one64), idx_ptr)
        b.branch(cond)

        b.position_at_end(fail_blk)
        b.ret(ir.const_(ir.IntType(1), 0))

        b.position_at_end(done_blk)
        b.ret(ir.const_(ir.IntType(1), 1))
        return func


    def _emit_unbox_int(self):
        i32 = ir.IntType(32)
        i64 = ir.IntType(64)
        pyobj_ptr = ir.PointerType(self.pyobj.pyobj_type)
        zero32 = ir.const_(i32, 0)
        one32 = ir.const_(i32, 1)
        func = ir.func_(
            self.module, ir.FunctionType(i64, [pyobj_ptr], False), "unbox_int"
        )
        entry = func.append_basic_block("entry")
        ok_block = func.append_basic_block("unbox_ok")
        load_block = func.append_basic_block("unbox_load")
        bad_block = func.append_basic_block("unbox_bad")
        builder = ir.builder_(entry)
        (obj_arg,) = func.args
        is_null = builder.icmp_signed("==", obj_arg, ir.const_(pyobj_ptr, None))
        builder.cbranch(is_null, bad_block, ok_block)

        builder.position_at_end(ok_block)
        tag = builder.load(builder.gep(obj_arg, [zero32, zero32]))
        is_int = builder.icmp_signed("==", tag, zero32)
        is_bool = builder.icmp_signed("==", tag, ir.const_(i32, 3))
        builder.cbranch(builder.or_(is_int, is_bool), load_block, bad_block)

        builder.position_at_end(load_block)
        data = builder.load(builder.gep(obj_arg, [zero32, one32]))
        as_i64 = builder.load(builder.bitcast(data, ir.PointerType(i64)))
        builder.ret(as_i64)

        builder.position_at_end(bad_block)
        msg = self._create_global_string_with_builder(
            "TypeError: expected an int value", builder
        )
        self._emit_panic(builder, msg)
        return func

    def _emit_unbox_float(self):
        i32 = ir.IntType(32)
        i64 = ir.IntType(64)
        f64 = ir.DoubleType()
        pyobj_ptr = ir.PointerType(self.pyobj.pyobj_type)
        zero32 = ir.const_(i32, 0)
        one32 = ir.const_(i32, 1)
        func = ir.func_(
            self.module, ir.FunctionType(f64, [pyobj_ptr], False), "unbox_float"
        )
        entry = func.append_basic_block("entry")
        ok_block = func.append_basic_block("unbox_ok")
        f64_block = func.append_basic_block("unbox_f64")
        int_chk = func.append_basic_block("unbox_int_chk")
        from_int = func.append_basic_block("unbox_from_int")
        bad_block = func.append_basic_block("unbox_bad")
        builder = ir.builder_(entry)
        (obj_arg,) = func.args
        is_null = builder.icmp_signed("==", obj_arg, ir.const_(pyobj_ptr, None))
        builder.cbranch(is_null, bad_block, ok_block)

        builder.position_at_end(ok_block)
        tag = builder.load(builder.gep(obj_arg, [zero32, zero32]))
        builder.cbranch(
            builder.icmp_signed("==", tag, one32), f64_block, int_chk
        )

        builder.position_at_end(f64_block)
        f_data = builder.load(builder.gep(obj_arg, [zero32, one32]))
        builder.ret(builder.load(builder.bitcast(f_data, ir.PointerType(f64))))

        builder.position_at_end(int_chk)
        is_int = builder.icmp_signed("==", tag, zero32)
        is_bool = builder.icmp_signed("==", tag, ir.const_(i32, 3))
        builder.cbranch(builder.or_(is_int, is_bool), from_int, bad_block)

        builder.position_at_end(from_int)
        i_data = builder.load(builder.gep(obj_arg, [zero32, one32]))
        as_i64 = builder.load(builder.bitcast(i_data, ir.PointerType(i64)))
        builder.ret(builder.sitofp(as_i64, f64))

        builder.position_at_end(bad_block)
        msg = self._create_global_string_with_builder(
            "TypeError: expected a float value", builder
        )
        self._emit_panic(builder, msg)
        return func

    def _emit_unbox_bool(self):
        i32 = ir.IntType(32)
        i64 = ir.IntType(64)
        pyobj_ptr = ir.PointerType(self.pyobj.pyobj_type)
        zero32 = ir.const_(i32, 0)
        one32 = ir.const_(i32, 1)
        func = ir.func_(
            self.module,
            ir.FunctionType(ir.IntType(1), [pyobj_ptr], False),
            "unbox_bool",
        )
        entry = func.append_basic_block("entry")
        ok_block = func.append_basic_block("unbox_ok")
        load_block = func.append_basic_block("unbox_load")
        bad_block = func.append_basic_block("unbox_bad")
        builder = ir.builder_(entry)
        (obj_arg,) = func.args
        is_null = builder.icmp_signed("==", obj_arg, ir.const_(pyobj_ptr, None))
        builder.cbranch(is_null, bad_block, ok_block)

        builder.position_at_end(ok_block)
        tag = builder.load(builder.gep(obj_arg, [zero32, zero32]))
        builder.cbranch(
            builder.icmp_signed("==", tag, ir.const_(i32, 3)),
            load_block,
            bad_block,
        )

        builder.position_at_end(load_block)
        data = builder.load(builder.gep(obj_arg, [zero32, one32]))
        as_i64 = builder.load(builder.bitcast(data, ir.PointerType(i64)))
        builder.ret(builder.icmp_signed("!=", as_i64, ir.const_(i64, 0)))

        builder.position_at_end(bad_block)
        msg = self._create_global_string_with_builder(
            "TypeError: expected a bool value", builder
        )
        self._emit_panic(builder, msg)
        return func

    def _dict_value_bits(self, value_node, value_kind):
        value = self._coerce(self._convert_node(value_node), value_kind)
        bits = value[1]
        if value_kind == F64:
            bits = self.current_builder.bitcast(
                value[1], ir.IntType(64)
            )
        if value_kind == RAWSTR:
            # str values ride the i64 slot as the rawstr pointer
            bits = self.current_builder.ptrtoint(
                value[1], ir.IntType(64)
            )
        return bits

    def _dict_result(self, bits, value_kind, borrowed):
        """A typed dict method's result as a TypedValue. get and
        setdefault hand back the DICT'S entry for a str value (the dict
        keeps the buffer: borrowed), pop hands over ownership of the
        removed entry (the caller's to free)."""
        tv = self._dict_bits_to_value(bits, value_kind)
        if borrowed and value_kind == RAWSTR:
            return self._mark_borrowed_str(tv)
        return tv

    def _dict_bits_to_value(self, bits, value_kind):
        if value_kind == F64:
            return (
                F64,
                self.current_builder.bitcast(bits, ir.DoubleType()),
            )
        if value_kind == RAWSTR:
            return (
                RAWSTR,
                self.current_builder.inttoptr(
                    bits, ir.PointerType(ir.IntType(8))
                ),
            )
        return (I64, bits)


    def _count_scalar_uses(self, node, scalar_uses, other_uses):
        if not isinstance(node, (list, tuple)):
            return
        if (
            len(node) >= 3
            and node[0] == "subscript"
            and isinstance(node[1], (list, tuple))
            and len(node[1]) >= 2
            and node[1][0] == "name"
            and isinstance(node[2], (list, tuple))
            and len(node[2]) >= 2
            and node[2][0] == "const"
            and node[2][1] == 0
        ):
            name = node[1][1]
            scalar_uses[name] = scalar_uses.get(name, 0) + 1
            return  # the index expression belongs to other names
        if (
            isinstance(node, (list, tuple))
            and len(node) >= 2
            and node[0] == "name"
            and isinstance(node[1], str)
        ):
            name = node[1]
            other_uses[name] = other_uses.get(name, 0) + 1
            return
        for child in node:
            self._count_scalar_uses(child, scalar_uses, other_uses)

    def _scan_calls(self, node: Any, calls: Dict[str, list]):
        if not isinstance(node, (list, tuple)):
            return
        if (
            len(node) >= 3
            and node[0] == "call"
            and isinstance(node[1], (list, tuple))
            and len(node[1]) >= 2
            and node[1][0] == "name"
            and node[1][1] in calls
        ):
            keywords = node[3] if len(node) > 3 else ()
            calls[node[1][1]].append((node[2], keywords))
        for child in node:
            self._scan_calls(child, calls)

    def _rawstr_finish(self, temp, result):
        if temp is not None:
            self.current_builder.call(self.rawstr_free, [temp])
        return result

    def _create_boxed_affix(self):
        self.boxed_affix = {}
        pyobj_ptr = ir.PointerType(self.pyobj.pyobj_type)
        i64 = ir.IntType(64)
        for name, mname, raw_fn in (
            ("str_starts_with", "startswith", self.rawstr_starts_with),
            ("str_ends_with", "endswith", self.rawstr_ends_with),
        ):
            fn = ir.func_(
                self.module,
                ir.FunctionType(ir.IntType(1), [pyobj_ptr, pyobj_ptr], False),
                name,
            )
            entry = fn.append_basic_block("entry")
            b = ir.builder_(entry)
            s_arg, p_arg = fn.args
            self._require_tag(b, s_arg, 1 << 2, mname)
            self._str_arg(b, p_arg)
            s_parts = self._pyobj_string_parts(
                b, s_arg,
                ir.const_(ir.IntType(32), 0),
                ir.const_(ir.IntType(32), 1),
            )
            s_len_raw, s_chars = s_parts
            p_parts = self._pyobj_string_parts(
                b, p_arg,
                ir.const_(ir.IntType(32), 0),
                ir.const_(ir.IntType(32), 1),
            )
            p_len_raw, p_chars = p_parts
            s_len = b.sext(s_len_raw, i64)
            p_len = b.sext(p_len_raw, i64)
            # raw_fn expects a rawstr header, not the bare character
            # buffer.  Borrow the boxed string's data in a stack view.
            s_view = b.alloca(self.rawstr_struct_type, None, "boxed_affix_s")
            b.store(s_len, _struct_gep(b, s_view, 0))
            b.store(s_len, _struct_gep(b, s_view, 1))
            b.store(s_chars, _struct_gep(b, s_view, 2))
            b.store(s_len, _struct_gep(b, s_view, 3))
            result = b.call(
                raw_fn,
                [b.bitcast(s_view, ir.PointerType(ir.IntType(8))), p_chars, p_len],
            )
            b.ret(result)
            self.boxed_affix[name] = fn

    def _create_boxed_str_join(self):
        """PObj* str_join_boxed(PObj* sep, PObj* list) - two passes
        (size, then copy) over the pyobj list; elements are pystr
        boxes, never rawstr structs."""
        pyobj_ptr = ir.PointerType(self.pyobj.pyobj_type)
        i64 = ir.IntType(64)
        i8p = ir.PointerType(ir.IntType(8))
        fn = ir.func_(
            self.module,
            ir.FunctionType(pyobj_ptr, [pyobj_ptr, pyobj_ptr], False),
            "str_join_boxed",
        )
        entry = fn.append_basic_block("entry")
        b = ir.builder_(entry)
        sep_arg, list_arg = fn.args
        self._require_tag(b, sep_arg, 1 << 2, "join")
        # the parts must be a list or a tuple box: any other box (a str
        # for "-".join("abc"), an int) was read as a list - SIGSEGV
        sj_ok = fn.append_basic_block("sjoin_ok")
        sj_bad = fn.append_basic_block("sjoin_bad")
        sj_tag = b.load(b.gep(list_arg, [ir.const_(ir.IntType(32), 0),
                                         ir.const_(ir.IntType(32), 0)]))
        b.cbranch(
            b.or_(
                b.icmp_signed("==", sj_tag, ir.const_(ir.IntType(32), 4)),
                b.icmp_signed("==", sj_tag, ir.const_(ir.IntType(32), 9)),
            ),
            sj_ok, sj_bad,
        )
        b.position_at_end(sj_bad)
        b.call(self.pyobj_panic_fmt, [
            list_arg,
            self._create_global_string_with_builder(
                "TypeError: can only join an iterable of str, not '%s'", b),
            self._create_global_string_with_builder("", b),
        ])
        b.unreachable()
        b.position_at_end(sj_ok)
        zero32 = ir.const_(ir.IntType(32), 0)
        one32 = ir.const_(ir.IntType(32), 1)
        one64 = ir.const_(i64, 1)
        sep_len_raw, sep_chars = self._pyobj_string_parts(
            b, sep_arg, zero32, one32
        )
        sep_len = b.sext(sep_len_raw, i64)
        struct_ptr, count, items = self._list_parts(b, fn, list_arg, "sjoin")
        total_ptr = b.alloca(i64, None, "sjoin_total")
        b.store(ir.const_(i64, 0), total_ptr)
        i_ptr, cond, body, alloc_blk = self._for_i64_loop(
            i64, b, fn, "sjoin_sz", ir.const_(i64, 0), count
        )
        b.position_at_end(body)
        i = b.load(i_ptr)
        item = b.load(b.gep(items, [i]))
        # every element must be a str box (the size pass runs first and
        # so guards the copy pass): "-".join([1]) read the int box as a
        # string struct
        self._str_arg(b, item)
        ilen_raw, _chars = self._pyobj_string_parts(b, item, zero32, one32)
        ilen = b.sext(ilen_raw, i64)
        not_last = b.icmp_signed("<", b.add(i, one64), count)
        add_len = b.select(not_last, b.add(ilen, sep_len), ilen)
        b.store(b.add(b.load(total_ptr), add_len), total_ptr)
        self._close_i64_loop(b, i_ptr, cond, one64)
        b.position_at_end(alloc_blk)
        total = b.load(total_ptr)
        buf = b.call(self.malloc, [total])
        out_ptr = b.alloca(i8p, None, "sjoin_out")
        b.store(buf, out_ptr)
        i2_ptr, cond2, body2, done_blk = self._for_i64_loop(
            i64, b, fn, "sjoin_cp", ir.const_(i64, 0), count
        )
        b.position_at_end(body2)
        i2 = b.load(i2_ptr)
        not_first = b.icmp_signed(">", i2, ir.const_(i64, 0))
        out = b.load(out_ptr)
        write_at = b.select(not_first, b.gep(out, [sep_len]), out)
        sep_blk = fn.append_basic_block("sjoin_sep")
        item_blk = fn.append_basic_block("sjoin_item")
        b.cbranch(not_first, sep_blk, item_blk)
        b.position_at_end(sep_blk)
        b.call(
            self.memcpy,
            [out, sep_chars, sep_len, ir.const_(ir.IntType(1), 0)],
        )
        b.branch(item_blk)
        b.position_at_end(item_blk)
        item2 = b.load(b.gep(items, [i2]))
        ilen2_raw, chars2 = self._pyobj_string_parts(b, item2, zero32, one32)
        ilen2 = b.sext(ilen2_raw, i64)
        b.call(
            self.memcpy,
            [write_at, chars2, ilen2, ir.const_(ir.IntType(1), 0)],
        )
        b.store(b.gep(write_at, [ilen2]), out_ptr)
        self._close_i64_loop(b, i2_ptr, cond2, one64)
        b.position_at_end(done_blk)
        # out_ptr has advanced past the data; the buffer base is `buf`
        raw = b.call(self.rawstr_new_copy, [buf, total])
        b.ret(b.call(self.rawstr_to_pystr, [raw]))
        self.str_join_boxed = fn

    def _create_unbox_runtime(self):
        """unbox helpers for the typed -> dynamic -> typed boundary."""
        self.unbox_int = self._emit_unbox_int()
        self.unbox_float = self._emit_unbox_float()
        self.unbox_bool = self._emit_unbox_bool()

    # ================== value plumbing ==================

    def _const_kind(self, value: Any) -> Optional[str]:
        if isinstance(value, bool):
            return I1
        if isinstance(value, int):
            return I64
        if isinstance(value, float):
            return F64
        return None

    def _emit_c_extern_call(self, cname, args_node):
        """Call an external C function: the declare's signature is
        derived from the (static) argument kinds at this site. int
        args -> i64, float -> double, bool -> i1; the return kind is
        I64 unless every use context implies float (a const float in
        the same expression is not proof, so the caller annotates via
        a float-typed variable; default int covers most libm use)."""
        arg_tvs = [self._convert_node(a) for a in args_node]
        key_parts = []
        param_types = []
        for tv in arg_tvs:
            if tv[0] == F64:
                param_types.append(ir.DoubleType())
                key_parts.append("d")
            elif tv[0] == RAWSTR:
                # str crosses as const char* (borrowed: C must not
                # free or retain it past the call)
                param_types.append(ir.PointerType(ir.IntType(8)))
                key_parts.append("s")
            elif tv[0] == I1:
                param_types.append(ir.IntType(1))
                key_parts.append("b")
            else:
                # dynamic values do not cross: extern is the static
                # world's door
                if tv[0] not in (I64, I1, F64, RAWSTR):
                    raise NotImplementedError(
                        "extern C calls accept int/float/bool/str "
                        "arguments only, got kind " + str(tv[0])
                    )
                param_types.append(ir.IntType(64))
                key_parts.append("i")
        ret_kind = F64 if "d" in key_parts else I64
        ret_ty = (
            ir.DoubleType() if ret_kind == F64 else ir.IntType(64)
        )
        fn = self.functions.get(cname)
        if fn is None:
            # the runtime may already declare the same C symbol
            # (pow, sqrt via float_repr); reuse it, else declare
            if cname in self.module.globals:
                fn = self.module.globals[cname]
            else:
                fn_ty = ir.FunctionType(
                    ret_ty, param_types, False
                )
                fn = ir.func_(self.module, fn_ty, cname)
            self.functions[cname] = fn
        fn = self.functions[cname]
        vals = []
        for tv, pt in zip(arg_tvs, param_types):
            # _type_text, not str(): in the flat twin a Type's str() is
            # always "None", so a str argument was never recognised and
            # went to the C function as the rawstr HANDLE (strlen read
            # the 16-byte header)
            pt_text = _type_text(pt)
            if pt_text == "double":
                vals.append(self._coerce(tv, F64)[1])
            elif pt_text == "i8*":
                # rawstr header field 2 = data pointer
                data_ptr = self.current_builder.call(
                    self.rawstr_to_cstr, [tv[1]]
                )
                vals.append(data_ptr)
            else:
                vals.append(tv[1])
        call = self.current_builder.call(fn, vals)
        return (ret_kind, call)

    def _rawlist_writeback(self, arg_node, boxed, builder, before_len) -> bool:
        """After a call whose OBJ parameter received a rawlist copy:
        convert the (possibly mutated) pyobj list back and replace the
        source variable's slot - Python aliasing semantics. When the
        caller passes the pre-call length, an UNCHANGED length means
        the callee did not append: keep the ORIGINAL pointer (a
        read-only callee like hg_in_list would otherwise silently
        detach the slot from the shared list)."""
        if not (
            isinstance(arg_node, (list, tuple))
            and len(arg_node) >= 2
            and arg_node[0] == "name"
        ):
            return False
        name = arg_node[1]
        kind = self.var_kinds.get(name)
        if kind == RAWLIST_S:
            converter = self.pylist_to_rawlist_str
            len_fn = self.rawlist_len
        elif kind == RAWLIST_I:
            converter = self.pylist_to_rawlist
            len_fn = self.rawlist_len
        elif kind == RAWLIST_F:
            converter = self.pylist_to_rawlist_f64
            len_fn = self.rawlist_len
        else:
            return False
        if name not in self.variables:
            return False
        inst_cls = (
            self._list_elem_class.get(name) if kind == RAWLIST_I else None
        )
        if inst_cls is not None:
            # a list[Class]: its box holds the instances
            # (_box_instance_list) - pylist_to_rawlist takes each for an
            # int and panics. The list is rebuilt from the box, every
            # element checked, only when the callee changed its length
            if before_len is None:
                fresh = self._pylist_instance_words(builder, boxed, inst_cls)
                builder.store(fresh, self.variables[name])
                return True
            after_len = builder.call(self.pyobj_len_raw, [boxed])
            changed = builder.icmp_signed("!=", after_len, before_len)
            chg_blk = self.current_function.append_basic_block("wb_changed")
            keep_blk = self.current_function.append_basic_block("wb_keep")
            builder.cbranch(changed, chg_blk, keep_blk)
            builder.position_at_end(chg_blk)
            fresh = self._pylist_instance_words(builder, boxed, inst_cls)
            builder.store(fresh, self.variables[name])
            builder.branch(keep_blk)
            builder.position_at_end(keep_blk)
            return True
        if before_len is not None:
            # convert first, then compare lengths on the raw side (the
            # box is a pyobj; rawlist_len takes the raw pointer)
            fresh = builder.call(converter, [boxed])
            after_len = builder.call(len_fn, [fresh])
            changed = builder.icmp_signed(
                "!=", after_len, before_len
            )
            keep = builder.load(self.variables[name])
            select = builder.select(changed, fresh, keep)
            builder.store(select, self.variables[name])
            return True
        fresh = builder.call(converter, [boxed])
        builder.store(fresh, self.variables[name])
        return True

    # ------------------------------------------------------ alias calls
    # (what a callee does to a container parameter - see the comment
    # above the class)

    def _alias_rec(self, fname: str) -> Dict[str, Any]:
        """The effect summary of one function. Its own statements are
        walked here (no recursion into callees: each call is recorded
        with the provenance of its arguments); _alias_close adds what
        the callees do. Memoized: every function is walked once."""
        rec = self._alias_recs.get(fname)
        if rec is not None:
            return rec
        rec = {
            "mut": {}, "esc": {}, "fg": {}, "fu": False, "unk": False,
            "ev": [], "tg": {}, "hz": {},
        }
        self._alias_recs[fname] = rec
        self._alias_dirty = True
        func_def = self.function_defs.get(fname)
        if func_def is None or len(func_def) < 4:
            return rec
        params = _params_of(func_def[2])
        local: Dict[str, bool] = {}
        bound: List[str] = []
        _locals_of(func_def[3], bound)
        for name in bound:
            local[name] = True
        kinds: List[Any] = []
        static = self.static_funcs.get(fname)
        if static is not None:
            kinds = list(static[0])
        elif fname in self._dyn_func_kinds:
            kinds = list(self._dyn_func_kinds[fname])
        elif fname in self._inferred_sigs:
            kinds = list(self._inferred_sigs[fname][0])
        while len(kinds) < len(params):
            kinds.append(OBJ)
        info = {
            "fname": fname,
            "params": params,
            "local": local,
            "kinds": kinds,
            "anns": func_def[4] if len(func_def) > 4 else (),
            "cls": self._method_class.get(fname),
        }
        src: Dict[str, Any] = {}
        index = 0
        while index < len(params):
            src[params[index]] = [("p", index)]
            index += 1
        self._alias_scan(func_def[3], [src, rec, info])
        return rec

    def _alias_effects(self, fname: str) -> Dict[str, Any]:
        """The summary with everything the callees add (a fixed point
        over the functions walked so far)."""
        rec = self._alias_rec(fname)
        if self._alias_dirty:
            self._alias_close()
        return rec

    def _alias_close(self) -> None:
        """Propagate effects along the recorded call sites and replay
        every function's events in order until nothing changes. A callee
        met here for the first time is walked at once (_alias_rec does
        not recurse, so a call cycle cannot loop). Optimistic, like every
        dataflow closure: the sets only grow, and they stop at the least
        solution - a group of functions that only read what they hand
        around stays read-only."""
        changed = True
        while changed:
            changed = False
            self._alias_dirty = False
            for fname in list(self._alias_recs.keys()):
                if self._alias_replay(self._alias_recs[fname]):
                    changed = True
        self._alias_dirty = False

    def _alias_touch(self, rec: Dict[str, Any], tag: Any, live: dict) -> bool:
        """the function touches the object behind `tag`: it is one of the
        objects it touches at all, and one it touches after changing the
        copy of every parameter in `live`"""
        changed = False
        if tag not in rec["tg"]:
            rec["tg"][tag] = True
            changed = True
        for index in live:
            key = (index, tag)
            if key not in rec["hz"]:
                rec["hz"][key] = True
                changed = True
        return changed

    def _alias_entry_tags(self, entries: list, index: int) -> list:
        """everything the argument of parameter `index` refers to"""
        out: List[Any] = []
        for passed in entries:
            if passed[0] == index:
                for tag in passed[1]:
                    if tag not in out:
                        out.append(tag)
        return out

    def _alias_map_tags(self, tag: Any, entries: list) -> list:
        """a tag of the callee's, in the caller's terms: the object of its
        parameter j is what the caller passed for j"""
        if tag[0] != "p":
            return [tag]
        return self._alias_entry_tags(entries, tag[1])

    def _alias_replay(self, rec: Dict[str, Any]) -> bool:
        """One pass over the function's events, in order. `live` is the
        set of parameters whose copy has (possibly) been changed so far:
        whatever is touched after that is a hazard with them. Answers
        whether anything new was recorded."""
        changed = False
        live: Dict[int, bool] = {}
        for ev in rec["ev"]:
            kind = ev[0]
            if kind == "m":
                for tag in ev[1]:
                    if tag[0] == "p":
                        live[tag[1]] = True
            elif kind == "t":
                for tag in ev[1]:
                    if self._alias_touch(rec, tag, live):
                        changed = True
                continue
            else:
                callee = ev[1]
                if callee not in self._alias_recs:
                    # walked below: its callers see it in the next pass
                    changed = True
                crec = self._alias_rec(callee)
                entries = ev[2]
                # everything the callee touches, it touches here
                for tag in list(crec["tg"].keys()):
                    for mapped in self._alias_map_tags(tag, entries):
                        if self._alias_touch(rec, mapped, live):
                            changed = True
                # and what it touches after changing one of the copies it
                # was given is touched after the caller's own change of
                # that same object
                for key in list(crec["hz"].keys()):
                    for here in self._alias_entry_tags(entries, key[0]):
                        if here[0] != "p":
                            continue
                        for mapped in self._alias_map_tags(key[1], entries):
                            hz = (here[1], mapped)
                            if hz not in rec["hz"]:
                                rec["hz"][hz] = True
                                changed = True
                for passed in entries:
                    index = passed[0]
                    k_mut = index in crec["mut"]
                    k_esc = index in crec["esc"]
                    for tag in passed[1]:
                        if tag[0] == "p":
                            if k_mut:
                                live[tag[1]] = True
                                if tag[1] not in rec["mut"]:
                                    rec["mut"][tag[1]] = True
                                    changed = True
                            if k_esc and tag[1] not in rec["esc"]:
                                rec["esc"][tag[1]] = True
                                changed = True
                        elif k_mut:
                            # the callee changes an object this
                            # function reached some other way
                            if tag[0] == "u":
                                if not rec["fu"]:
                                    rec["fu"] = True
                                    changed = True
                            elif tag not in rec["fg"]:
                                rec["fg"][tag] = True
                                changed = True
                # what the callee changes anywhere it runs
                for tag in crec["fg"]:
                    if tag not in rec["fg"]:
                        rec["fg"][tag] = True
                        changed = True
                if crec["fu"] and not rec["fu"]:
                    rec["fu"] = True
                    changed = True
                if crec["unk"] and not rec["unk"]:
                    rec["unk"] = True
                    changed = True
        return changed

    def _alias_scan(self, stmts: Any, ctx: list) -> None:
        """One statement list, in order"""
        if not isinstance(stmts, (list, tuple)):
            return
        for st in stmts:
            self._alias_stmt(st, ctx)

    def _alias_block(self, stmts: Any, ctx: list) -> None:
        """A nested statement list. It starts from a copy of the
        provenances: a name it binds to a new object is that object
        inside the block only (the other path may still hold the old
        one), while a new alias it creates is one after the block too."""
        outer = ctx[0]
        inner: Dict[str, Any] = {}
        for name in outer:
            inner[name] = outer[name]
        ctx[0] = inner
        self._alias_scan(stmts, ctx)
        ctx[0] = outer
        for name in inner:
            self._alias_add_tags(name, inner[name], ctx)

    def _alias_add_tags(self, name: str, tags: list, ctx: list) -> None:
        """union into the current scope (a new list: tag lists are
        shared between scopes and never written in place)"""
        if len(tags) == 0:
            return
        have = ctx[0].get(name)
        if have is None:
            have = []
        out = list(have)
        for tag in tags:
            if tag not in out:
                out.append(tag)
        ctx[0][name] = out

    def _alias_set_tags(self, target: Any, tags: list, ctx: list) -> None:
        """a binding gives its target names exactly these provenances (an
        empty list is a provenance too: a parameter rebound to a new
        object is no longer the parameter)"""
        names: List[str] = []
        _bound_names(target, names)
        for name in names:
            if len(tags) == 0:
                if name in ctx[2]["params"]:
                    ctx[0][name] = []
                elif name in ctx[0]:
                    del ctx[0][name]
            else:
                ctx[0][name] = list(tags)

    def _alias_is_name(self, node: Any) -> bool:
        return (
            isinstance(node, (list, tuple))
            and len(node) >= 2
            and node[0] == "name"
            and isinstance(node[1], str)
        )

    def _alias_tags_of(self, name: str, ctx: list) -> list:
        """what a name refers to at this point of the body. Looking it up
        is a touch of that object: it goes into the function's events"""
        src = ctx[0]
        tags = src.get(name)
        if tags is None:
            info = ctx[2]
            params = info["params"]
            if name in params:
                tags = [("p", params.index(name))]
            elif name in info["local"]:
                tags = []
            else:
                # never bound here: a module-level name
                tags = [("g", name)]
        if len(tags) > 0:
            ctx[1]["ev"].append(["t", tags])
        return tags

    def _alias_mutate_tags(self, tags: list, ctx: list) -> None:
        """the objects behind these provenances are changed in place"""
        rec = ctx[1]
        if len(tags) > 0:
            rec["ev"].append(["m", list(tags)])
        for tag in tags:
            if tag[0] == "p":
                rec["mut"][tag[1]] = True
            elif tag[0] == "u":
                rec["fu"] = True
            else:
                rec["fg"][tag] = True

    def _alias_stored_tags(self, tags: list, ctx: list) -> None:
        """the objects behind these provenances are stored somewhere (a
        container, a field) or handed to a callee that may keep them: a
        parameter escapes; anything else may be changed through the new
        alias later, which this walk cannot see"""
        rec = ctx[1]
        for tag in tags:
            if tag[0] == "p":
                rec["esc"][tag[1]] = True
            else:
                self._alias_mutate_tags([tag], ctx)

    def _alias_stored_arg(self, node: Any, ctx: list) -> None:
        """an expression whose VALUE is kept by someone else"""
        if self._alias_is_name(node):
            self._alias_stored_tags(self._alias_tags_of(node[1], ctx), ctx)
            return
        self._alias_expr(node, ctx)

    def _alias_unknown_node(self, node: Any, ctx: list) -> None:
        """a construct this walk cannot read (a nested function, a
        lambda, try, with): anything may happen in it; every tracked
        name in it may be kept and changed"""
        ctx[1]["unk"] = True
        reads: List[Any] = []
        _read_nodes(node, reads, [])
        for read in reads:
            if isinstance(read, (list, tuple)) and len(read) >= 2:
                self._alias_stored_tags(self._alias_tags_of(read[1], ctx), ctx)

    def _alias_site(self, callee: str, entries: list, ctx: list) -> None:
        """a call of a function of this module, at its position of the
        walk: the closure replays it - what the callee changes, and what
        it touches after changing a copy it was given"""
        ctx[1]["ev"].append(["c", callee, entries])

    def _alias_param_class(self, index: int, ctx: list) -> Optional[str]:
        """the class of a parameter: the method's own class for self,
        else a class written in the annotation"""
        info = ctx[2]
        cls: Optional[str] = None
        if index == 0:
            cls = info["cls"]
        if cls is None:
            anns = info["anns"]
            if index < len(anns):
                ann = anns[index]
                if (
                    isinstance(ann, (list, tuple))
                    and len(ann) >= 2
                    and ann[0] == "name"
                    and ann[1] in self._class_layouts
                ):
                    cls = ann[1]
        return cls

    def _alias_field_tags(self, base_tags: list, field: str, ctx: list) -> list:
        """the provenance of `<base>.field` for each provenance of the
        base: a typed container field is an object of a known kind, a
        scalar or instance field cannot be a container, a dynamic field
        and a base of unknown class are unknown"""
        out = []
        for tag in base_tags:
            if tag[0] != "p":
                out.append(("u", None))
                continue
            kind: Any = None
            cls = self._alias_param_class(tag[1], ctx)
            if cls is not None and cls in self._class_layouts:
                for entry in self._class_layouts[cls]["fields"]:
                    if entry[0] == field:
                        kind = entry[1]
            if kind in (I64, F64, I1, RAWSTR, INSTANCE) or _is_inst(kind):
                continue
            if kind is None or kind == OBJ:
                out.append(("u", None))
            else:
                out.append(("k", kind))
        return out

    def _alias_element_tags(self, base: Any, ctx: list) -> list:
        """the provenance of an element of `base`: range answers
        numbers, enumerate / the copy builtins answer the elements of
        their argument, a builtin view answers its receiver's"""
        if (
            isinstance(base, (list, tuple))
            and len(base) >= 3
            and base[0] == "call"
        ):
            func = base[1]
            args = base[2]
            if self._alias_is_name(func):
                fname = func[1]
                if fname == "range" and fname not in self.function_defs:
                    return []
                if fname in _ALIAS_FRESH_CALLS or fname == "enumerate":
                    if fname not in self.function_defs and len(args) >= 1:
                        return self._alias_element_tags(args[0], ctx)
                return [("u", None)]
            if (
                len(func) >= 3
                and func[0] == "attribute"
                and func[2] in ("keys", "values", "items", "copy")
            ):
                return self._alias_element_tags(func[1], ctx)
            return [("u", None)]
        if self._alias_is_name(base):
            tags = self._alias_tags_of(base[1], ctx)
        elif (
            isinstance(base, (list, tuple))
            and len(base) >= 3
            and base[0] == "attribute"
        ):
            tags = self._alias_field_tags(
                self._alias_value_tags(base[1], ctx), base[2], ctx
            )
        else:
            return [("u", None)]
        if len(tags) == 0:
            # a fresh container holds a tracked object only after a
            # store, and that store was noted as an escape
            return []
        if len(tags) == 1 and tags[0][0] == "p":
            # an element of a parameter is never the object of another
            # parameter: a typed container's elements are scalars, and a
            # dynamic container that reaches a callee as a typed copy
            # had scalar elements too
            return []
        for tag in tags:
            if not self._alias_typed_container(tag, ctx):
                return [("u", None)]
        # an element of a typed container is a scalar: nobody's object
        return []

    def _alias_typed_container(self, tag: Any, ctx: list) -> bool:
        """is the object behind `tag` a typed container? Its elements are
        scalars (a number, a str, an instance), never an object of the
        program"""
        if tag[0] == "p":
            kinds = ctx[2]["kinds"]
            if tag[1] >= len(kinds):
                return False
            kind = kinds[tag[1]]
            return kind in RAWLIST_KINDS or kind in RAWDICT_KINDS
        if tag[0] == "k":
            return True
        if tag[0] == "g":
            kind = self._alias_module_kind(tag[1])
            return kind in RAWLIST_KINDS or kind in RAWDICT_KINDS
        return False

    def _alias_value_tags(self, node: Any, ctx: list) -> list:
        """the provenance of the VALUE of an expression (its reads were
        scanned by the caller): a literal, an operator or a builtin's
        answer is fresh or a scalar; a name, an element, a field, a
        user function's result or one of two branches is not"""
        if not isinstance(node, (list, tuple)) or len(node) == 0:
            return []
        if not isinstance(node[0], str):
            return []
        tag = node[0]
        if tag == "name":
            return self._alias_tags_of(node[1], ctx)
        if tag == "attribute":
            return self._alias_field_tags(
                self._alias_value_tags(node[1], ctx), node[2], ctx
            )
        if tag == "subscript":
            return self._alias_element_tags(node[1], ctx)
        if tag == "if_expr" and len(node) >= 4:
            out = self._alias_value_tags(node[2], ctx)
            for more in self._alias_value_tags(node[3], ctx):
                if more not in out:
                    out.append(more)
            return out
        if tag == "call":
            return self._alias_result_tags(node, ctx)
        return []

    def _alias_result_tags(self, node: Any, ctx: list) -> list:
        """the provenance of a call's answer. A builtin's answer is
        fresh; get / pop / setdefault answer an element of the receiver;
        a user function's answer, a constructor's instance's... and an
        unknown callee's are unknown"""
        func = node[1]
        if self._alias_is_name(func):
            fname = func[1]
            if (
                fname in _ALIAS_READ_CALLEES
                and fname not in self.function_defs
                and fname not in ctx[2]["local"]
            ) or fname in self._c_externs:
                return []
            return [("u", None)]
        if (
            isinstance(func, (list, tuple))
            and len(func) >= 3
            and func[0] == "attribute"
        ):
            if func[2] in _ALIAS_ELEM_METHODS:
                return self._alias_element_tags(func[1], ctx)
            if func[2] in _ALIAS_FRESH_METHODS:
                # a copy of the receiver, or a view of it: a new object
                return []
            if func[2] in _ALIAS_READ_METHODS and not self._alias_user_method(
                func[2]
            ):
                # a builtin method (no class of the module defines one of
                # that name) answers a new value or a scalar, never an
                # object anyone else holds
                return []
            recv_tags = self._alias_value_tags(func[1], ctx)
            if len(recv_tags) == 0:
                # an object this function made itself, or a scalar
                return []
            if self._alias_is_builtin_receiver(recv_tags, ctx):
                # a method of a str, a number or a typed container is a
                # builtin one: it answers a new value or a scalar (a
                # method of a dynamic value or of an instance may answer
                # an object someone else holds)
                return []
        return [("u", None)]

    def _alias_is_builtin_receiver(self, tags: list, ctx: list) -> bool:
        """is this exactly one parameter of a builtin kind (not a dynamic
        value, not an instance)?"""
        if len(tags) != 1 or tags[0][0] != "p":
            return False
        kinds = ctx[2]["kinds"]
        index = tags[0][1]
        if index >= len(kinds):
            return False
        kind = kinds[index]
        return not (kind is None or kind == OBJ or _is_inst(kind))

    def _alias_bind(self, target: Any, value: Any, ctx: list) -> None:
        """`target = value`: the value's reads first, then the target
        refers to what the value refers to"""
        if self._alias_is_name(value):
            self._alias_set_tags(target, self._alias_tags_of(value[1], ctx), ctx)
            return
        self._alias_expr(value, ctx)
        self._alias_set_tags(target, self._alias_value_tags(value, ctx), ctx)

    def _alias_mutate_target(self, node: Any, ctx: list) -> None:
        """the container written by `node[i] = v`, `del node[i]`,
        `node.mutating_method()`: the object behind a name, a field, or
        an object this walk cannot place"""
        if self._alias_is_name(node):
            self._alias_mutate_tags(self._alias_tags_of(node[1], ctx), ctx)
            return
        if (
            isinstance(node, (list, tuple))
            and len(node) >= 3
            and node[0] == "attribute"
        ):
            base_tags = self._alias_value_tags(node[1], ctx)
            self._alias_mutate_tags(
                self._alias_field_tags(base_tags, node[2], ctx), ctx
            )
            if not self._alias_is_name(node[1]):
                self._alias_expr(node[1], ctx)
            return
        if (
            isinstance(node, (list, tuple))
            and len(node) >= 3
            and node[0] == "subscript"
        ):
            # xs[i] = v / xs[i] += v changes the container behind the
            # base; the element it addresses is only read, so is the key
            self._alias_mutate_tags(
                self._alias_value_tags(node[1], ctx), ctx
            )
            if not self._alias_is_name(node[1]):
                self._alias_expr(node[1], ctx)
            self._alias_expr(node[2], ctx)
            return
        # a target this walk cannot place (a call's answer, an element):
        # whatever it changes, it cannot say
        ctx[1]["unk"] = True
        self._alias_expr(node, ctx)

    def _alias_aug_rebinds(self, target: Any, ctx: list) -> bool:
        """does `x += v` store a NEW object in x? So it is for a str, a
        number, an instance or a dynamic value on every plane (the
        value is concatenated / added and the result stored); only a
        typed container extends in place"""
        if not self._alias_is_name(target):
            return False
        tags = self._alias_tags_of(target[1], ctx)
        if len(tags) == 0:
            return True
        if len(tags) != 1:
            return False
        kind: Any = None
        tag = tags[0]
        if tag[0] == "p":
            kinds = ctx[2]["kinds"]
            if tag[1] < len(kinds):
                kind = kinds[tag[1]]
        elif tag[0] == "g":
            kind = self._alias_module_kind(tag[1])
        elif tag[0] == "k":
            kind = tag[1]
        else:
            return False
        if kind is None:
            return False
        return kind in (OBJ, RAWSTR, BUF, I64, F64, I1) or _is_inst(kind)

    def _alias_comp(self, node: Any, ctx: list) -> None:
        """a comprehension: its targets are its own (they shadow), its
        elements and its conditions live inside it"""
        outer = ctx[0]
        inner: Dict[str, Any] = {}
        for name in outer:
            inner[name] = outer[name]
        ctx[0] = inner
        for gen in node[2]:
            iterable = gen[1]
            if not self._alias_is_name(iterable):
                self._alias_expr(iterable, ctx)
            names: List[str] = []
            _bound_names(gen[0], names)
            elem_tags = self._alias_element_tags(iterable, ctx)
            for name in names:
                inner[name] = elem_tags
            for cond in gen[2]:
                self._alias_expr(cond, ctx)
        if node[0] == "dict_comp":
            self._alias_stored_arg(node[1][0], ctx)
            self._alias_stored_arg(node[1][1], ctx)
        else:
            self._alias_stored_arg(node[1], ctx)
        ctx[0] = outer
        for name in inner:
            self._alias_add_tags(name, inner[name], ctx)

    def _alias_pass(self, arg: Any, index: int, entries: list, ctx: list) -> None:
        """argument `index` of a call to a user function: its reads, and
        what its value refers to"""
        if self._alias_is_name(arg):
            tags = self._alias_tags_of(arg[1], ctx)
        else:
            self._alias_expr(arg, ctx)
            tags = self._alias_value_tags(arg, ctx)
        entries.append([index, tags])

    def _alias_user_call(
        self, callee: str, args: Any, kwargs: Any, skip: int, ctx: list
    ) -> None:
        """a call of a function defined in the module: one site for the
        closure. Keyword arguments land on their parameter. `skip` is 1
        for a method (its self is passed separately)"""
        params = _params_of(self.function_defs[callee][2])
        entries: List[Any] = []
        index = 0
        while index < len(args):
            self._alias_pass(args[index], index + skip, entries, ctx)
            index += 1
        for pair in kwargs:
            if not (isinstance(pair, (list, tuple)) and len(pair) >= 2):
                continue
            if pair[0] in params:
                self._alias_pass(pair[1], params.index(pair[0]), entries, ctx)
            else:
                self._alias_stored_arg(pair[1], ctx)
        self._alias_site(callee, entries, ctx)

    def _alias_unknown_call(self, args: Any, kwargs: Any, ctx: list) -> None:
        """a callee this walk cannot look into (a function value, a
        method of a receiver whose class is unknown): every tracked
        argument may be kept and changed, and so may anything else"""
        ctx[1]["unk"] = True
        for arg in args:
            self._alias_stored_arg(arg, ctx)
        for pair in kwargs:
            if isinstance(pair, (list, tuple)) and len(pair) >= 2:
                self._alias_stored_arg(pair[1], ctx)

    def _alias_ctor_call(self, args: Any, kwargs: Any, ctx: list) -> None:
        """a record constructor: the arguments land in the fields of a
        fresh instance. A parameter stored there is not an escape this
        walk refuses: a typed field cannot hold a dynamic object, so the
        copy is the conversion every such field makes, the function
        changed nothing, and what the program does later to either of the
        two is the field's own detachment. Anything else an argument
        refers to may be changed through the instance"""
        for arg in args:
            self._alias_ctor_arg(arg, ctx)
        for pair in kwargs:
            if isinstance(pair, (list, tuple)) and len(pair) >= 2:
                self._alias_ctor_arg(pair[1], ctx)

    def _alias_ctor_arg(self, node: Any, ctx: list) -> None:
        if self._alias_is_name(node):
            for tag in self._alias_tags_of(node[1], ctx):
                if tag[0] != "p":
                    self._alias_mutate_tags([tag], ctx)
            return
        self._alias_expr(node, ctx)

    def _alias_method(self, func: Any, args: Any, kwargs: Any, ctx: list) -> None:
        """`recv.m(args)`: a method of a class this walk can name is a
        user call; otherwise a builtin method (or one of a class it
        cannot name here), which may change its receiver and keeps an
        argument unless the method only reads it"""
        recv = func[1]
        name = func[2]
        recv_tags: Any = None
        if self._alias_is_name(recv):
            recv_tags = self._alias_tags_of(recv[1], ctx)
        target: Optional[str] = None
        if recv_tags is not None and len(recv_tags) == 1 and recv_tags[0][0] == "p":
            cls = self._alias_param_class(recv_tags[0][1], ctx)
            if cls is not None and cls in self._class_layouts:
                target = self._class_layouts[cls]["methods"].get(name)
        if target is not None and target in self.function_defs:
            entries: List[Any] = [[0, recv_tags]]
            index = 0
            while index < len(args):
                self._alias_pass(args[index], index + 1, entries, ctx)
                index += 1
            params = _params_of(self.function_defs[target][2])
            for pair in kwargs:
                if not (isinstance(pair, (list, tuple)) and len(pair) >= 2):
                    continue
                if pair[0] in params:
                    self._alias_pass(pair[1], params.index(pair[0]), entries, ctx)
                else:
                    self._alias_stored_arg(pair[1], ctx)
            self._alias_site(target, entries, ctx)
            return
        user_named = self._alias_user_method(name)
        reads_recv = name in _ALIAS_READ_METHODS and not user_named
        if recv_tags is not None:
            if not reads_recv:
                self._alias_mutate_tags(recv_tags, ctx)
        elif reads_recv:
            self._alias_expr(recv, ctx)
        else:
            self._alias_mutate_target(recv, ctx)
        reads_args = name in _ALIAS_READ_ARG_METHODS and not user_named
        for arg in args:
            if reads_args:
                self._alias_expr(arg, ctx)
            else:
                self._alias_stored_arg(arg, ctx)
        for pair in kwargs:
            if not (isinstance(pair, (list, tuple)) and len(pair) >= 2):
                continue
            if reads_args:
                self._alias_expr(pair[1], ctx)
            else:
                self._alias_stored_arg(pair[1], ctx)

    def _alias_user_method(self, name: str) -> bool:
        """does a class of this module define a method called `name`?
        Then a call of that name may reach it, whatever the receiver"""
        for cls in self._class_layouts:
            if name in self._class_layouts[cls]["methods"]:
                return True
        return False

    def _alias_call(self, node: Any, ctx: list) -> None:
        """a call expression"""
        func = node[1]
        args = node[2] if len(node) > 2 else []
        kwargs = node[3] if len(node) > 3 else []
        if self._alias_is_name(func):
            fname = func[1]
            if fname in self.function_defs and fname not in ctx[2]["local"]:
                self._alias_user_call(fname, args, kwargs, 0, ctx)
                return
            if (
                fname in _ALIAS_READ_CALLEES
                and fname not in ctx[2]["local"]
                and fname not in self._class_layouts
            ) or fname in self._c_externs:
                for arg in args:
                    self._alias_expr(arg, ctx)
                for pair in kwargs:
                    if isinstance(pair, (list, tuple)) and len(pair) >= 2:
                        self._alias_expr(pair[1], ctx)
                return
            if fname in self._class_layouts:
                self._alias_ctor_call(args, kwargs, ctx)
                return
            self._alias_unknown_call(args, kwargs, ctx)
            return
        if (
            isinstance(func, (list, tuple))
            and len(func) >= 3
            and func[0] == "attribute"
        ):
            self._alias_method(func, args, kwargs, ctx)
            return
        self._alias_expr(func, ctx)
        self._alias_unknown_call(args, kwargs, ctx)

    def _alias_log_touch(self, tags: list, ctx: list) -> None:
        """objects read through something that is not a name of their own
        (a field, an element): touched here, in the walk's order"""
        if len(tags) > 0:
            ctx[1]["ev"].append(["t", list(tags)])

    def _alias_expr(self, node: Any, ctx: list) -> None:
        """an expression evaluated for its value: every tracked name in
        it is read (touched), unless the node stores the value or passes
        it on"""
        if not isinstance(node, (list, tuple)) or len(node) == 0:
            return
        if not isinstance(node[0], str):
            for child in node:
                self._alias_expr(child, ctx)
            return
        tag = node[0]
        if tag == "name":
            self._alias_tags_of(node[1], ctx)
            return
        if tag in (
            "const", "const_b", "funcref", "line", "mark_bound",
            "pass", "break", "continue",
        ):
            return
        if tag == "call":
            self._alias_call(node, ctx)
            return
        if tag in ("list", "tuple", "set"):
            for elem in node[1]:
                self._alias_stored_arg(elem, ctx)
            return
        if tag == "dict":
            for pair in node[1]:
                self._alias_stored_arg(pair[0], ctx)
                self._alias_stored_arg(pair[1], ctx)
            return
        if tag in ("list_comp", "dict_comp", "set_comp"):
            self._alias_comp(node, ctx)
            return
        if tag in (
            "lambda", "func_def", "yield", "yield_from", "starred",
            "try", "with", "except",
        ):
            self._alias_unknown_node(node, ctx)
            return
        if tag == "attribute" and len(node) >= 3:
            # a field read for its value: an object of a typed field
            # kind, or one this walk cannot place
            held: List[Any] = []
            for vt in self._alias_value_tags(node, ctx):
                if vt[0] == "u" or vt[0] == "k":
                    held.append(vt)
            self._alias_log_touch(held, ctx)
        elif tag == "subscript" and len(node) >= 3:
            # an element read for its value. A name or a field as the base
            # tells what it holds in its own arm below (an element of a
            # typed container is a scalar, nobody's object); anything
            # else - a call's answer, an element - may hold anything
            base = node[1]
            is_field = (
                isinstance(base, (list, tuple))
                and len(base) >= 3
                and base[0] == "attribute"
            )
            held = []
            if not self._alias_is_name(base) and not is_field:
                for et in self._alias_element_tags(base, ctx):
                    if et[0] == "u":
                        held.append(et)
            self._alias_log_touch(held, ctx)
        for child in node[1:]:
            self._alias_expr(child, ctx)

    def _alias_pattern(self, pattern: Any, ctx: list) -> None:
        """the expressions inside a match pattern (case c.v:)"""
        if not isinstance(pattern, (list, tuple)) or len(pattern) == 0:
            return
        if not isinstance(pattern[0], str):
            return
        tag = pattern[0]
        if tag == "match_value" and len(pattern) > 1:
            self._alias_expr(pattern[1], ctx)
        elif tag == "match_as" and len(pattern) > 1 and pattern[1] is not None:
            self._alias_pattern(pattern[1], ctx)
        elif tag in ("match_or", "match_sequence") and len(pattern) > 1:
            for sub in pattern[1]:
                self._alias_pattern(sub, ctx)
        elif tag == "match_mapping" and len(pattern) > 2:
            for key in pattern[1]:
                self._alias_expr(key, ctx)
            for sub in pattern[2]:
                self._alias_pattern(sub, ctx)
        elif tag == "match_class" and len(pattern) > 2:
            self._alias_expr(pattern[1], ctx)
            for sub in pattern[2]:
                self._alias_pattern(sub, ctx)
            if len(pattern) > 4:
                for sub in pattern[4]:
                    self._alias_pattern(sub, ctx)

    def _alias_stmt(self, st: Any, ctx: list) -> None:
        """one statement, in its position of the body"""
        if not isinstance(st, (list, tuple)) or len(st) == 0:
            return
        if not isinstance(st[0], str):
            for child in st:
                self._alias_stmt(child, ctx)
            return
        op = st[0]
        if op == "assign":
            target = st[1]
            if isinstance(target, str):
                self._alias_bind(target, st[2], ctx)
                return
            if isinstance(target, (list, tuple)) and len(target) >= 3 and target[0] == "attribute":
                # obj.f = value rebinds the field (no container changes
                # in place); the value is kept by the instance
                self._alias_expr(target, ctx)
                self._alias_stored_arg(st[2], ctx)
                return
            self._alias_expr(st, ctx)
            return
        if op == "ann_assign":
            if isinstance(st[1], str) and len(st) >= 3:
                self._alias_bind(st[1], st[2], ctx)
            return
        if op == "aug_assign":
            if len(st) >= 4:
                self._alias_expr(st[3], ctx)
            if len(st) >= 2:
                if self._alias_aug_rebinds(st[1], ctx):
                    # x += v stores a NEW object in x: from here on x is
                    # no more what it was
                    self._alias_set_tags(st[1], [], ctx)
                else:
                    # xs += [x] extends a typed list in place
                    self._alias_mutate_target(st[1], ctx)
            return
        if op == "attribute_aug_assign":
            if len(st) >= 5:
                self._alias_expr(st[4], ctx)
            if len(st) >= 4:
                self._alias_mutate_target(
                    ["attribute", st[1], st[2]], ctx
                )
            return
        if op == "subscript_assign":
            # CPython's order: the value, the container, the key
            if len(st) >= 4:
                self._alias_stored_arg(st[3], ctx)
                self._alias_mutate_target(st[1], ctx)
                self._alias_expr(st[2], ctx)
            return
        if op == "subscript_aug_assign":
            if len(st) >= 5:
                self._alias_mutate_target(st[1], ctx)
                self._alias_expr(st[2], ctx)
                self._alias_expr(st[4], ctx)
            return
        if op == "delete":
            if len(st) >= 3:
                self._alias_mutate_target(st[1], ctx)
                self._alias_expr(st[2], ctx)
            return
        if op == "tuple_assign":
            self._alias_unpack(st[1], st[2], ctx)
            return
        if op == "multi_assign":
            if len(st) >= 2:
                for sub in st[1]:
                    self._alias_stmt(sub, ctx)
            return
        if op == "if":
            if len(st) >= 4:
                self._alias_expr(st[1], ctx)
                self._alias_block(st[2], ctx)
                self._alias_block(st[3], ctx)
            return
        if op == "while":
            if len(st) >= 3:
                # the body twice: a touch before a change in it comes
                # after that change in the next round
                self._alias_expr(st[1], ctx)
                self._alias_block(st[2], ctx)
                self._alias_expr(st[1], ctx)
                self._alias_block(st[2], ctx)
            return
        if op == "for":
            if len(st) >= 4:
                self._alias_for(st, ctx)
            return
        if op == "match":
            if len(st) >= 3:
                self._alias_match(st, ctx)
            return
        if op == "return":
            if len(st) > 1 and st[1] is not None:
                self._alias_stored_arg(st[1], ctx)
            return
        if op == "raise":
            # the exception's arguments are printed, nothing keeps them
            if len(st) > 1 and st[1] is not None:
                self._alias_raise(st[1], ctx)
            return
        if op in (
            "line", "mark_bound", "pass", "break", "continue",
            "class_def", "enum_def",
        ):
            return
        if op == "func_def":
            self._alias_unknown_node(st, ctx)
            return
        self._alias_expr(st, ctx)

    def _alias_unpack(self, targets: Any, value: Any, ctx: list) -> None:
        """a, b = value: a tuple literal hands each target what its
        element refers to; anything else unpacks into unknown elements"""
        tags_per: Any = None
        if (
            isinstance(value, (list, tuple))
            and len(value) >= 2
            and value[0] == "tuple"
            and len(value[1]) == len(targets)
        ):
            tags_per = []
            for elem in value[1]:
                if self._alias_is_name(elem):
                    tags_per.append(self._alias_tags_of(elem[1], ctx))
                else:
                    self._alias_expr(elem, ctx)
                    tags_per.append([("u", None)])
        else:
            self._alias_expr(value, ctx)
        index = 0
        while index < len(targets):
            if tags_per is None:
                self._alias_set_tags(targets[index], [("u", None)], ctx)
            else:
                self._alias_set_tags(targets[index], tags_per[index], ctx)
            index += 1

    def _alias_for(self, st: Any, ctx: list) -> None:
        """for target in iterable: the target names are the elements
        inside the body, and after it (the last one)"""
        iterable = st[2]
        if not self._alias_is_name(iterable):
            self._alias_expr(iterable, ctx)
        names: List[str] = []
        _bound_names(st[1], names)
        elem_tags = self._alias_element_tags(iterable, ctx)
        outer = ctx[0]
        inner: Dict[str, Any] = {}
        for name in outer:
            inner[name] = outer[name]
        for name in names:
            inner[name] = elem_tags
        ctx[0] = inner
        # the body twice: a touch before a change in it comes after
        # that change in the next round
        self._alias_scan(st[3], ctx)
        self._alias_scan(st[3], ctx)
        if len(st) > 4:
            self._alias_scan(st[4], ctx)
        ctx[0] = outer
        for name in inner:
            self._alias_add_tags(name, inner[name], ctx)

    def _alias_whole_capture(self, pattern: Any, name: str) -> bool:
        """does `case name:` capture the whole subject? (a capture
        inside a larger pattern binds a part of it)"""
        return (
            isinstance(pattern, (list, tuple))
            and len(pattern) >= 3
            and pattern[0] == "match_as"
            and pattern[1] is None
            and pattern[2] == name
        )

    def _alias_match(self, st: Any, ctx: list) -> None:
        """match subject: the patterns' expressions, then each case with
        its captures (`case y:` binds the subject, a capture inside a
        larger pattern binds a part of it)"""
        self._alias_expr(st[1], ctx)
        subject_tags: Any = None
        if self._alias_is_name(st[1]):
            subject_tags = self._alias_tags_of(st[1][1], ctx)
        for case in st[2]:
            if not (
                isinstance(case, (list, tuple))
                and len(case) >= 4
                and case[0] == "match_case"
            ):
                continue
            self._alias_pattern(case[1], ctx)
            captures: List[str] = []
            _pattern_captures(case[1], captures)
            outer = ctx[0]
            inner: Dict[str, Any] = {}
            for name in outer:
                inner[name] = outer[name]
            for name in captures:
                if subject_tags is None or len(subject_tags) == 0:
                    inner[name] = []
                elif self._alias_whole_capture(case[1], name):
                    inner[name] = list(subject_tags)
                else:
                    inner[name] = [("u", None)]
            ctx[0] = inner
            if case[2] is not None:
                self._alias_expr(case[2], ctx)
            self._alias_scan(case[3], ctx)
            ctx[0] = outer
            for name in inner:
                self._alias_add_tags(name, inner[name], ctx)

    def _alias_raise(self, value: Any, ctx: list) -> None:
        """raise X(...): X is not a function of the program, its
        arguments are evaluated (they may call) and printed"""
        if (
            isinstance(value, (list, tuple))
            and len(value) >= 3
            and value[0] == "call"
            and self._alias_is_name(value[1])
            and value[1][1] not in self.function_defs
        ):
            for arg in value[2]:
                if not self._alias_is_name(arg):
                    self._alias_expr(arg, ctx)
            return
        self._alias_expr(value, ctx)

    # ---- the call sites: does this argument need the copy-back? ----

    def _alias_module_kind(self, name: str) -> Any:
        """the kind of a module-level name (None when it is not one)"""
        if self._module_kinds is not None:
            return self._module_kinds.get(name)
        return self.var_kinds.get(name)

    def _alias_may_alias(self, kind: Any, arg_kind: Any) -> bool:
        """may an object of `kind` be the very object the argument
        named? Two names of one dynamic kind can; so can two of one
        typed family (`b: list[int] = a` shares the header). A boxed
        copy is never a typed container, nor one typed family another.
        An unknown kind may be anything."""
        if arg_kind is None:
            arg_kind = OBJ
        # None is not a kind: the name is no module variable at all (an
        # imported module used as a receiver), or one the module has not
        # bound when the call runs
        if kind is None:
            return False
        return kind == arg_kind

    def _alias_callee_reads(self, callee: str, index: int) -> bool:
        """does the function only READ the object of parameter `index`?
        Then the copy it received is as good as the original. A function
        that changes something this walk cannot place, or that has a
        construct it cannot read, may have reached the parameter that
        way, so it does not count as a reader."""
        rec = self._alias_effects(callee)
        return (
            index not in rec["mut"]
            and index not in rec["esc"]
            and not rec["fu"]
            and not rec["unk"]
        )

    def _alias_note(
        self, plans: list, callee: str, index: int, arg_node: Any,
        arg_tv: Tuple[str, Any], expected: Any, passed: Any,
    ) -> bool:
        """A call of the module function `callee` converted its argument
        `index` into the callee's representation. A container crossing
        between the typed and the dynamic world is COPIED there (_box,
        _unbox); the pair (the caller's object, the callee's copy) goes
        into `plans` for the copy-back after the call - unless the
        callee only reads the parameter. Answers whether it only reads
        it (then the emitted code is what it always was)."""
        kind = arg_tv[0]
        if expected == OBJ:
            if not (kind in RAWLIST_KINDS or kind in RAWDICT_KINDS):
                return True
        elif expected in RAWLIST_KINDS or expected in RAWDICT_KINDS:
            if kind == expected or not (kind == OBJ or kind is None):
                return True
        else:
            return True
        if (
            not self._alias_is_name(arg_node)
            and self._alias_arg_is_fresh(arg_node)
        ):
            # a container made by the argument expression itself has no
            # other name: a change made to a copy of it is seen by no one
            return True
        if self._alias_callee_reads(callee, index):
            return True
        plans.append(
            [callee, index, arg_node, kind, arg_tv[1], passed, expected]
        )
        return False

    def _alias_refuse_value_call(
        self, arg_tv: Tuple[str, Any], arg_node: Any, callee_name: str
    ) -> None:
        """A typed container handed to a FUNCTION VALUE (a callee the
        converter cannot name) is boxed into a copy, and nothing here
        can tell whether the callee changes that copy or keeps it: a
        container the caller still holds is refused. One the argument
        expression just built has no other name - nothing is lost."""
        kind = arg_tv[0]
        if not (kind in RAWLIST_KINDS or kind in RAWDICT_KINDS):
            return
        if self._alias_arg_is_fresh(arg_node):
            return
        noun = "dict" if kind in RAWDICT_KINDS else "list"
        if self._alias_is_name(arg_node):
            arg_desc = "'" + arg_node[1] + "'"
        else:
            arg_desc = "this " + noun
        raise NotImplementedError(
            "cannot pass " + arg_desc + " (a typed " + noun + ") to the "
            "function value '" + callee_name + "': the callee is not "
            "known here and would receive a copy of the " + noun
            + " - a change it makes would not reach the original. Call "
            "the function by its name"
        )

    def _alias_arg_is_fresh(self, node: Any) -> bool:
        """an argument expression that builds its own container: a
        literal, a comprehension, an operator's answer (a concatenation,
        a repetition), or the copy a constructor builtin answers. A name
        is not fresh, nor is anything loaded out of another object (an
        element, a field, a user function's answer) - those are the
        caller's own objects"""
        if not isinstance(node, (list, tuple)) or len(node) == 0:
            return False
        if not isinstance(node[0], str):
            return False
        tag = node[0]
        if tag in (
            "list", "tuple", "set", "dict", "list_comp", "dict_comp",
            "set_comp",
            "+", "-", "*", "/", "//", "%", "**", "|", "&", "^", "<<",
            ">>", "==", "!=", "<", "<=", ">", ">=", "in", "not in",
            "is", "is not", "not", "and", "or", "chained_compare", "fmt",
        ):
            return True
        # xs[1:3] is a new list, so is the copy a builtin method answers
        if tag == "subscript" and len(node) >= 3 and isinstance(node[2], (list, tuple)) \
                and len(node[2]) >= 1 and node[2][0] == "slice":
            return True
        if tag == "call" and len(node) >= 3 and isinstance(node[1], (list, tuple)) \
                and len(node[1]) >= 3 and node[1][0] == "attribute" \
                and node[1][2] in ("copy", "keys", "values", "items"):
            return True
        if tag == "call" and self._alias_is_name(node[1]):
            fname = node[1][1]
            return (
                fname in _ALIAS_FRESH_CALLS
                and fname not in self.function_defs
                and fname not in self._class_layouts
            )
        return False

    def _alias_elem_class_id(self, callee: str, index: int) -> Any:
        """the class id of the elements of a list[Class] parameter, 0
        for a plain list[int] one"""
        func_def = self.function_defs[callee]
        anns = func_def[4] if len(func_def) > 4 else ()
        if index < len(anns):
            ann = anns[index]
            if (
                isinstance(ann, (list, tuple))
                and len(ann) >= 3
                and ann[0] == "subscript"
                and isinstance(ann[2], (list, tuple))
                and len(ann[2]) >= 2
                and ann[2][0] == "name"
                and ann[2][1] in self._class_ids
            ):
                return ir.const_(ir.IntType(64), self._class_ids[ann[2][1]])
        return ir.const_(ir.IntType(64), 0)

    # ---- own names: an argument nobody else can reach ----
    # (see the comment above the class). The walk's context is
    # [state, shadow, foreign, fn_scope]: state keeps the names bound in
    # the scope classified, those bound to something that came from
    # elsewhere, and those that gave their object away; shadow the names
    # of another scope (the scope's parameters; inside a function of the
    # module, that function's own names); foreign is set inside those
    # functions; fn_scope says the scope classified is a function's (in
    # the module's scope a nested function is walked for the module's
    # names, in a function's it is a construct of its own).

    def _alias_scope_name(self) -> str:
        """the scope being converted: "main" is the module's own code"""
        func = self.current_function
        if func is None:
            return "main"
        return func.name

    def _alias_own_table(self, scope: str) -> Dict[str, bool]:
        """own[name]: in `scope`, `name` is bound only to objects an
        expression of its own built (a literal, a comprehension, a slice,
        a concatenation, a builtin's new container) and never gave one to
        anybody else: it is nobody's right-hand side, argument of a call
        that may keep it, element of a container, stored value or result.
        Such a name cannot be the object of any other name, parameter or
        field of the program. A parameter is never own. The module's
        table also follows its names through every function of the
        module, where they are read (and can be handed on) without being
        rebound. Memoized per scope."""
        have = self._alias_own.get(scope)
        if have is not None:
            return have
        state: Dict[str, Any] = {"own": {}, "bad": {}, "flow": {}}
        shadow: Dict[str, bool] = {}
        stmts: Any = None
        if scope == "main" or scope not in self.function_defs:
            stmts = self._alias_module_body
        else:
            func_def = self.function_defs[scope]
            stmts = func_def[3]
            for name in _params_of(func_def[2]):
                shadow[name] = True
        if isinstance(stmts, (list, tuple)):
            self._alias_own_stmts(
                stmts, [state, shadow, False, scope in self.function_defs
                       and scope != "main"],
            )
        table: Dict[str, bool] = {}
        for name in state["own"]:
            table[name] = (
                name not in state["bad"] and name not in state["flow"]
            )
        self._alias_own[scope] = table
        return table

    def _alias_arg_is_own(self, node: Any) -> bool:
        """is the argument an object nobody else can reach? An expression
        that built it is; a name is when its scope says so; a parameter,
        an element, a field and a call's answer are not"""
        if not self._alias_is_name(node):
            return self._alias_arg_is_fresh(node)
        name = node[1]
        scope = self._alias_scope_name()
        if scope != "main" and scope in self.function_defs:
            func_def = self.function_defs[scope]
            if name in _params_of(func_def[2]):
                return False
            local: List[str] = []
            _locals_of(func_def[3], local)
            if name in local:
                return self._alias_own_table(scope).get(name, False)
        return self._alias_own_table("main").get(name, False)

    def _alias_two_objects(self, one: Any, two: Any, one_own: bool) -> bool:
        """are two arguments of a call two objects? They are when they
        are not the same name and each of them is own"""
        if (
            self._alias_is_name(one)
            and self._alias_is_name(two)
            and one[1] == two[1]
        ):
            return False
        if not one_own:
            return False
        return self._alias_arg_is_own(two)

    def _alias_is_named(self, node: Any, name: str) -> bool:
        """is the argument the name `name` itself?"""
        return self._alias_is_name(node) and node[1] == name

    def _alias_own_stmts(self, stmts: Any, ctx: list) -> None:
        if not isinstance(stmts, (list, tuple)):
            return
        for st in stmts:
            self._alias_own_stmt(st, ctx)

    def _alias_own_flow(self, name: str, ctx: list) -> None:
        """the name gave its object away"""
        if name in ctx[1]:
            return
        ctx[0]["flow"][name] = True

    def _alias_own_bound(self, name: str, fresh: bool, ctx: list) -> None:
        """a binding of `name` in the scope classified: to an object an
        expression built (fresh), or to one that came from somewhere
        else. Inside a function of the module's scope a name it does not
        bind itself cannot be rebound (there is no `global`); should the
        walk see one, it counts as handed on"""
        if name in ctx[1]:
            return
        state = ctx[0]
        if ctx[2]:
            state["flow"][name] = True
            return
        state["own"][name] = True
        if not fresh:
            state["bad"][name] = True

    def _alias_own_bind(self, name: str, value: Any, ctx: list) -> None:
        """`name = value`: the value is kept by the name"""
        self._alias_own_expr(value, ctx, True)
        self._alias_own_bound(name, self._alias_arg_is_fresh(value), ctx)

    def _alias_own_unknown(self, node: Any, ctx: list) -> None:
        """a construct this walk does not follow (a nested function, a
        lambda, try, with): every name of the scope it reads, it may
        keep"""
        reads: List[Any] = []
        _read_nodes(node, reads, [])
        for read in reads:
            if (
                isinstance(read, (list, tuple))
                and len(read) >= 2
                and isinstance(read[1], str)
            ):
                self._alias_own_flow(read[1], ctx)

    def _alias_own_nested(self, st: Any, ctx: list) -> None:
        """a function defined in the scope classified. In a function's
        scope it is a construct of its own (its capture of a name of that
        scope is refused elsewhere; a read of one here counts as handed
        on). In the module's scope its own names are its: the walk goes
        on inside it for the module's names, in foreign mode"""
        if ctx[3] and not ctx[2]:
            self._alias_own_unknown(st, ctx)
            return
        params = _params_of(st[2]) if len(st) > 2 else []
        body = st[3] if len(st) > 3 else []
        shadow: Dict[str, bool] = {}
        for name in ctx[1]:
            shadow[name] = True
        for name in params:
            shadow[name] = True
        local: List[str] = []
        _locals_of(body, local)
        for name in local:
            shadow[name] = True
        self._alias_own_stmts(body, [ctx[0], shadow, True, True])

    def _alias_own_stmt(self, st: Any, ctx: list) -> None:
        """one statement of the scope classified"""
        if not isinstance(st, (list, tuple)) or len(st) == 0:
            return
        if not isinstance(st[0], str):
            for child in st:
                self._alias_own_stmt(child, ctx)
            return
        op = st[0]
        if op == "assign":
            target = st[1]
            value = st[2] if len(st) > 2 else None
            if isinstance(target, str):
                self._alias_own_bind(target, value, ctx)
                return
            if self._alias_is_name(target):
                self._alias_own_bind(target[1], value, ctx)
                return
            # a field or an element is bound: the value is kept by the
            # object that holds it
            self._alias_own_expr(target, ctx, False)
            self._alias_own_expr(value, ctx, True)
            return
        if op == "ann_assign":
            if (
                isinstance(st[1], str)
                and len(st) >= 3
                and st[2] is not None
            ):
                self._alias_own_bind(st[1], st[2], ctx)
            return
        if op == "aug_assign":
            # xs += v extends a typed container in place: nothing is
            # bound, and v is read
            if len(st) > 3:
                self._alias_own_expr(st[3], ctx, False)
            return
        if op == "subscript_assign":
            if len(st) >= 4:
                self._alias_own_expr(st[1], ctx, False)
                self._alias_own_expr(st[2], ctx, False)
                self._alias_own_expr(st[3], ctx, True)
            return
        if op == "tuple_assign":
            if len(st) >= 3:
                self._alias_own_unpack(st[1], st[2], ctx)
            return
        if op == "multi_assign":
            if len(st) >= 2:
                for sub in st[1]:
                    self._alias_own_stmt(sub, ctx)
            return
        if op == "if":
            if len(st) >= 4:
                self._alias_own_expr(st[1], ctx, False)
                self._alias_own_stmts(st[2], ctx)
                self._alias_own_stmts(st[3], ctx)
            return
        if op == "while":
            if len(st) >= 3:
                self._alias_own_expr(st[1], ctx, False)
                self._alias_own_stmts(st[2], ctx)
            return
        if op == "for":
            if len(st) >= 4:
                self._alias_own_expr(st[2], ctx, False)
                names: List[str] = []
                _bound_names(st[1], names)
                for name in names:
                    # the target names are bound to elements of the
                    # iterable: objects that came from somewhere else
                    self._alias_own_bound(name, False, ctx)
                self._alias_own_stmts(st[3], ctx)
                if len(st) > 4:
                    self._alias_own_stmts(st[4], ctx)
            return
        if op == "match":
            self._alias_own_match(st, ctx)
            return
        if op == "return":
            if len(st) > 1 and st[1] is not None:
                self._alias_own_expr(st[1], ctx, True)
            return
        if op == "raise":
            # the exception's arguments are evaluated and printed
            if len(st) > 1 and st[1] is not None:
                self._alias_own_raise(st[1], ctx)
            return
        if op in ("line", "mark_bound", "pass", "break", "continue", "enum_def"):
            return
        if op == "class_def":
            # the methods of a class of the module's scope are functions
            # of it (a class inside a function is a construct of its own)
            if ctx[3] and not ctx[2]:
                self._alias_own_unknown(st, ctx)
                return
            body = st[3] if len(st) > 3 else []
            if isinstance(body, (list, tuple)):
                for sub in body:
                    self._alias_own_stmt(sub, ctx)
            return
        if op == "func_def":
            self._alias_own_nested(st, ctx)
            return
        if op in ("delete", "subscript_aug_assign", "attribute_aug_assign"):
            # an element or a field is changed in place; its base and
            # the value are read
            for child in st[1:]:
                self._alias_own_expr(child, ctx, False)
            return
        self._alias_own_expr(st, ctx, False)

    def _alias_own_unpack(self, targets: Any, value: Any, ctx: list) -> None:
        """a, b = value: a tuple literal of as many elements hands each
        target what its element refers to; anything else hands it an
        element of an object that came from somewhere else"""
        per: Any = None
        if (
            isinstance(value, (list, tuple))
            and len(value) >= 2
            and value[0] == "tuple"
            and isinstance(value[1], (list, tuple))
            and len(value[1]) == len(targets)
        ):
            per = value[1]
            for elem in per:
                self._alias_own_expr(elem, ctx, True)
        else:
            self._alias_own_expr(value, ctx, True)
        index = 0
        while index < len(targets):
            fresh = False
            if per is not None and not self._alias_is_name(per[index]):
                fresh = self._alias_arg_is_fresh(per[index])
            names: List[str] = []
            _bound_names(targets[index], names)
            for name in names:
                self._alias_own_bound(name, fresh, ctx)
            index += 1

    def _alias_own_match(self, st: Any, ctx: list) -> None:
        """match subject: the patterns' expressions, then each case with
        its captures. A capture is bound to the subject or to a part of
        it; one of the whole subject hands it over"""
        self._alias_own_expr(st[1], ctx, False)
        for case in st[2]:
            if not (
                isinstance(case, (list, tuple))
                and len(case) >= 4
                and case[0] == "match_case"
            ):
                continue
            self._alias_own_pattern(case[1], ctx)
            captures: List[str] = []
            _pattern_captures(case[1], captures)
            for name in captures:
                self._alias_own_bound(name, False, ctx)
                if self._alias_is_name(st[1]) and self._alias_whole_capture(
                    case[1], name
                ):
                    self._alias_own_flow(st[1][1], ctx)
            if case[2] is not None:
                self._alias_own_expr(case[2], ctx, False)
            self._alias_own_stmts(case[3], ctx)

    def _alias_own_pattern(self, pattern: Any, ctx: list) -> None:
        """the expressions inside a match pattern (case c.v:)"""
        if not isinstance(pattern, (list, tuple)) or len(pattern) == 0:
            return
        if not isinstance(pattern[0], str):
            return
        tag = pattern[0]
        if tag == "match_value" and len(pattern) > 1:
            self._alias_own_expr(pattern[1], ctx, False)
        elif tag == "match_as" and len(pattern) > 1 and pattern[1] is not None:
            self._alias_own_pattern(pattern[1], ctx)
        elif tag in ("match_or", "match_sequence") and len(pattern) > 1:
            for sub in pattern[1]:
                self._alias_own_pattern(sub, ctx)
        elif tag == "match_mapping" and len(pattern) > 2:
            for key in pattern[1]:
                self._alias_own_expr(key, ctx, False)
            for sub in pattern[2]:
                self._alias_own_pattern(sub, ctx)
        elif tag == "match_class" and len(pattern) > 2:
            self._alias_own_expr(pattern[1], ctx, False)
            for sub in pattern[2]:
                self._alias_own_pattern(sub, ctx)
            if len(pattern) > 4:
                for sub in pattern[4]:
                    self._alias_own_pattern(sub, ctx)

    def _alias_own_raise(self, value: Any, ctx: list) -> None:
        """raise X(...): X is not a function of the program, its
        arguments are evaluated (they may call) and printed"""
        if (
            isinstance(value, (list, tuple))
            and len(value) >= 3
            and value[0] == "call"
            and self._alias_is_name(value[1])
            and value[1][1] not in self.function_defs
        ):
            for arg in value[2]:
                self._alias_own_expr(arg, ctx, False)
            return
        self._alias_own_expr(value, ctx, False)

    def _alias_own_expr(self, node: Any, ctx: list, kept: bool) -> None:
        """an expression, evaluated for a value that somebody keeps
        (`kept`: a name of the scope hands its object over) or for one
        that is only used"""
        if not isinstance(node, (list, tuple)) or len(node) == 0:
            return
        if not isinstance(node[0], str):
            for child in node:
                self._alias_own_expr(child, ctx, False)
            return
        tag = node[0]
        if tag == "name":
            if kept:
                self._alias_own_flow(node[1], ctx)
            return
        if tag in (
            "const", "const_b", "funcref", "line", "mark_bound",
            "pass", "break", "continue",
        ):
            return
        if tag == "call":
            self._alias_own_call(node, ctx)
            return
        if tag in ("list", "tuple", "set"):
            for elem in node[1]:
                self._alias_own_expr(elem, ctx, True)
            return
        if tag == "dict":
            for pair in node[1]:
                self._alias_own_expr(pair[0], ctx, True)
                self._alias_own_expr(pair[1], ctx, True)
            return
        if tag in ("list_comp", "dict_comp", "set_comp"):
            self._alias_own_comp(node, ctx)
            return
        if tag == "if_expr" and len(node) >= 4:
            self._alias_own_expr(node[1], ctx, False)
            self._alias_own_expr(node[2], ctx, kept)
            self._alias_own_expr(node[3], ctx, kept)
            return
        if tag in ("and", "or"):
            # the value is one of the operands
            for child in node[1:]:
                self._alias_own_expr(child, ctx, kept)
            return
        if tag in (
            "lambda", "func_def", "yield", "yield_from", "starred",
            "try", "with", "except",
        ):
            self._alias_own_unknown(node, ctx)
            return
        for child in node[1:]:
            self._alias_own_expr(child, ctx, False)

    def _alias_own_comp(self, node: Any, ctx: list) -> None:
        """a comprehension: its targets are its own, its element is kept
        by the container it builds, its iterables and conditions are
        read"""
        outer = ctx[1]
        shadow: Dict[str, bool] = {}
        for name in outer:
            shadow[name] = True
        for gen in node[2]:
            names: List[str] = []
            _bound_names(gen[0], names)
            for name in names:
                shadow[name] = True
        ctx[1] = shadow
        for gen in node[2]:
            self._alias_own_expr(gen[1], ctx, False)
            for cond in gen[2]:
                self._alias_own_expr(cond, ctx, False)
        if node[0] == "dict_comp":
            self._alias_own_expr(node[1][0], ctx, True)
            self._alias_own_expr(node[1][1], ctx, True)
        else:
            self._alias_own_expr(node[1], ctx, True)
        ctx[1] = outer

    def _alias_own_call(self, node: Any, ctx: list) -> None:
        """a call: an argument is handed to the callee. A function of
        the module that gives that parameter out of its call keeps it,
        one that only reads or changes it does not; a builtin the
        converter knows only reads; a constructor stores its arguments
        in the fields, and a callee this walk cannot name may keep them"""
        func = node[1]
        args = node[2] if len(node) > 2 else []
        kwargs = node[3] if len(node) > 3 else []
        shadow = ctx[1]
        if self._alias_is_name(func):
            fname = func[1]
            if fname in self.function_defs and fname not in shadow:
                rec = self._alias_effects(fname)
                params = _params_of(self.function_defs[fname][2])
                index = 0
                while index < len(args):
                    self._alias_own_expr(
                        args[index], ctx, index in rec["esc"]
                    )
                    index += 1
                for pair in kwargs:
                    if isinstance(pair, (list, tuple)) and len(pair) >= 2:
                        if pair[0] in params:
                            self._alias_own_expr(
                                pair[1], ctx,
                                params.index(pair[0]) in rec["esc"],
                            )
                        else:
                            self._alias_own_expr(pair[1], ctx, True)
                return
            reads = (
                fname in _ALIAS_READ_CALLEES
                and fname not in shadow
                and fname not in self._class_layouts
            ) or fname in self._c_externs
            for arg in args:
                self._alias_own_expr(arg, ctx, not reads)
            for pair in kwargs:
                if isinstance(pair, (list, tuple)) and len(pair) >= 2:
                    self._alias_own_expr(pair[1], ctx, not reads)
            return
        if (
            isinstance(func, (list, tuple))
            and len(func) >= 3
            and func[0] == "attribute"
        ):
            # recv.m(args): the receiver is where the method runs (it
            # stays with its name). A builtin method keeps an argument
            # unless it only reads its arguments, and one that stores its
            # argument keeps it even when a class of the module defines a
            # method of the same name (either may run). A method of a
            # name no storing builtin has keeps an argument when one of
            # the module's methods of that name gives that parameter out
            # of its call. An unknown name may keep everything
            self._alias_own_expr(func[1], ctx, False)
            targets: List[str] = []
            for cls in self._class_layouts:
                mangled = self._class_layouts[cls]["methods"].get(func[2])
                if mangled is not None and mangled not in targets:
                    targets.append(mangled)
            builtin_reads = func[2] in _ALIAS_READ_ARG_METHODS
            user_named = len(targets) > 0 and func[2] not in _ALIAS_STORE_ARG_METHODS
            index = 0
            while index < len(args):
                kept = not builtin_reads
                if builtin_reads or user_named:
                    kept = False
                    for target in targets:
                        if index + 1 in self._alias_effects(target)["esc"]:
                            kept = True
                self._alias_own_expr(args[index], ctx, kept)
                index += 1
            for pair in kwargs:
                if isinstance(pair, (list, tuple)) and len(pair) >= 2:
                    self._alias_own_expr(pair[1], ctx, True)
            return
        self._alias_own_expr(func, ctx, False)
        for arg in args:
            self._alias_own_expr(arg, ctx, True)
        for pair in kwargs:
            if isinstance(pair, (list, tuple)) and len(pair) >= 2:
                self._alias_own_expr(pair[1], ctx, True)

    def _alias_changed_params(self, rec: Dict[str, Any], index: int, arg_kinds: list) -> list:
        """the parameters the call passes, by position, whose object the
        function changes in place besides that of parameter `index`"""
        out: List[int] = []
        other = 0
        while other < len(arg_kinds):
            if other != index and other in rec["mut"]:
                out.append(other)
            other += 1
        return out

    def _alias_read_params(self, rec: Dict[str, Any], index: int, arg_kinds: list) -> list:
        """the parameters the call passes, by position, whose object the
        function touches after changing its copy of parameter `index`"""
        out: List[int] = []
        other = 0
        while other < len(arg_kinds):
            if other != index and (index, ("p", other)) in rec["hz"]:
                out.append(other)
            other += 1
        return out

    def _alias_pick_module(self, tags: dict, index: Any, arg_node: Any, own: bool, kind: Any) -> Any:
        """of the module-level names among `tags` - the other objects the
        function changes (rec["fg"]), or with a parameter `index` the
        hazards of that parameter - that may be the object the argument
        named, the first by name; None when there is none, and never the
        very name the argument is when it is own (such an argument is
        nobody else's object). The choice does not depend on the order
        the closure recorded the tags in, so every plane names the same"""
        best: Any = None
        for key in tags:
            if index is None:
                tag = key
            else:
                if key[0] != index:
                    continue
                tag = key[1]
            if tag[0] != "g":
                continue
            if not self._alias_may_alias(self._alias_module_kind(tag[1]), kind):
                continue
            # an own argument is nobody else's object - only the very
            # name the function changes may be the object it names
            if own and not self._alias_is_named(arg_node, tag[1]):
                continue
            if best is None or tag[1] < best[1]:
                best = tag
        return best

    def _alias_pick_field(self, tags: dict, index: Any, own: bool, kind: Any) -> Any:
        """the same for the instance fields of a typed container kind
        among `tags`: the first by kind; None when there is none, and
        always for an own argument (no field holds an own object)"""
        if own:
            return None
        best: Any = None
        for key in tags:
            if index is None:
                tag = key
            else:
                if key[0] != index:
                    continue
                tag = key[1]
            if tag[0] != "k":
                continue
            if not self._alias_may_alias(tag[1], kind):
                continue
            if best is None or tag[1] < best[1]:
                best = tag
        return best

    def _alias_sync(self, plan: list, arg_kinds: list, arg_nodes: list) -> None:
        """After the call: the callee's copy goes back into the caller's
        object, in place. Refused first, in the converter's own words: a
        callee that gives the copy out of the call, or that may reach the
        caller's object a second time - to change it again, or to read it
        once it has changed its copy - through another parameter, a
        module-level name, an instance field of the same kind, an object
        this analysis cannot place. Its two views of one object could not
        be merged, and one of them would answer stale values. An OWN
        argument (nobody else can reach it) is not that object: the
        second-time rules pass for it, except when it is the very
        module-level name the function changes. Of several applicable
        refusals the first in a fixed order is taken (a parameter by
        position, a module-level name by name, a field kind by kind):
        the planes close the call graph in different orders, and must
        still name the same one."""
        callee = plan[0]
        index = plan[1]
        kind = plan[3]
        arg_node = plan[2]
        own = self._alias_arg_is_own(arg_node)
        rec = self._alias_effects(callee)
        params = self.function_defs[callee][2]
        pname = params[index] if index < len(params) else str(index + 1)
        if self._alias_is_name(arg_node):
            arg_desc = "the argument '" + arg_node[1] + "'"
        else:
            arg_desc = "argument " + str(index + 1)
        noun = "dict" if kind in RAWDICT_KINDS else "list"
        head = (
            "cannot compile the call of '" + callee + "' with " + arg_desc
            + " (a " + noun + " of another representation inside '"
            + callee + "', where its parameter '" + pname + "' is a copy): "
        )
        if index in rec["esc"]:
            raise NotImplementedError(
                head + "the function gives that copy out of the call - it "
                "is returned or stored - and a copy that outlives the "
                "call would detach from the original"
            )
        if rec["unk"]:
            raise NotImplementedError(
                head + "the function has a construct this analysis cannot "
                "read (a nested function, a call through a function "
                "value), and that may reach the same " + noun
            )
        for other in self._alias_changed_params(rec, index, arg_kinds):
            if not self._alias_may_alias(arg_kinds[other], kind):
                continue
            other_node = (
                arg_nodes[other] if other < len(arg_nodes) else None
            )
            if self._alias_two_objects(arg_node, other_node, own):
                continue
            other_name = (
                params[other] if other < len(params)
                else "number " + str(other + 1)
            )
            raise NotImplementedError(
                head + "the function changes its parameter '"
                + other_name + "' in place as well, and that may "
                "be the same " + noun
            )
        tag = self._alias_pick_module(rec["fg"], None, arg_node, own, kind)
        if tag is not None:
            raise NotImplementedError(
                head + "the function changes the module-level name '"
                + tag[1] + "' in place, and that may be the same " + noun
            )
        tag = self._alias_pick_field(rec["fg"], None, own, kind)
        if tag is not None:
            raise NotImplementedError(
                head + "the function changes an instance field of "
                "kind '" + tag[1] + "' in place, and that may be the "
                "same " + noun
            )
        if rec["fu"] and not own:
            raise NotImplementedError(
                head + "the function changes in place a container this "
                "analysis cannot place (a call result, an element, a "
                "field of unknown type), and that may be the same " + noun
            )
        # the ordered hazards: what the function touches after changing
        # its copy of this parameter
        for other in self._alias_read_params(rec, index, arg_kinds):
            if not self._alias_may_alias(arg_kinds[other], kind):
                continue
            other_node = (
                arg_nodes[other] if other < len(arg_nodes) else None
            )
            if self._alias_two_objects(arg_node, other_node, own):
                continue
            other_name = (
                params[other] if other < len(params)
                else "number " + str(other + 1)
            )
            raise NotImplementedError(
                head + "the function reads its parameter '"
                + other_name + "' after changing its copy, and "
                + "that may be the same " + noun
            )
        tag = self._alias_pick_module(rec["hz"], index, arg_node, own, kind)
        if tag is not None:
            raise NotImplementedError(
                head + "the function reads the module-level name '"
                + tag[1] + "' after changing its copy, and that "
                + "may be the same " + noun
            )
        tag = self._alias_pick_field(rec["hz"], index, own, kind)
        if tag is not None:
            raise NotImplementedError(
                head + "the function reads an instance field of "
                "kind '" + tag[1] + "' after changing its copy, "
                + "and that may be the same " + noun
            )
        if not own and (index, ("u", None)) in rec["hz"]:
            raise NotImplementedError(
                head + "the function reads a container this analysis "
                "cannot place (a call result, an element, a field of "
                "unknown type) after changing its copy, and that may "
                + "be the same " + noun
            )
        b = self.current_builder
        source = plan[4]
        copy = plan[5]
        expected = plan[6]
        if kind == OBJ or kind is None:
            # dynamic -> typed: the typed copy back into the box
            if expected == RAWLIST_I:
                b.call(self.pylist_replace_from_rawlist, [
                    source, copy, self._alias_elem_class_id(callee, index),
                ])
            elif expected == RAWLIST_S:
                b.call(self.pylist_replace_from_rawlist_str, [source, copy])
            else:
                raise NotImplementedError(
                    head + "a " + str(expected)
                    + " parameter has no copy-back yet"
                )
        elif kind == RAWLIST_I:
            # a list of instances takes instances only: the elements'
            # class id and the text of the refusal go with the call
            elem_class = self._list_value_class(source)
            if elem_class is None:
                b.call(self.rawlist_replace_from_pylist, [
                    source, copy, ir.const_(ir.IntType(64), 0),
                    self._create_global_string("TypeError: expected an int value"),
                ])
            else:
                b.call(self.rawlist_replace_from_pylist, [
                    source, copy,
                    ir.const_(ir.IntType(64), self._class_ids[elem_class]),
                    self._create_global_string(
                        "TypeError: expected an instance of " + elem_class),
                ])
        elif kind == RAWLIST_F:
            b.call(self.rawlist_replace_from_pylist_f64, [source, copy])
        elif kind == RAWLIST_S:
            b.call(self.rawlist_replace_from_pylist_str, [source, copy])
        elif kind == RAWDICT_II or kind == RAWDICT_IF:
            b.call(self.rawdict_replace_from_pydict_int, [
                source, copy,
                ir.const_(ir.IntType(64), 1 if kind == RAWDICT_IF else 0),
            ])
        elif kind in (RAWDICT_SI, RAWDICT_SF, RAWDICT_SS):
            b.call(self.rawdict_replace_from_pydict_str, [
                source, copy,
                ir.const_(ir.IntType(64), {
                    RAWDICT_SI: 0, RAWDICT_SF: 1, RAWDICT_SS: 2,
                }[kind]),
            ])
        else:
            raise NotImplementedError(
                head + "a " + kind + " argument has no copy-back yet"
            )

    def _box(self, tv: Tuple[str, Any]) -> Any:
        """TypedValue -> PyObject* (dynamic world boundary)."""
        kind, value = tv
        if kind == RAWCHAR_VIEW:
            return self._box(self._coerce(tv, RAWSTR))
        if kind == OBJ:
            return value
        if kind in RAWLIST_KINDS:
            list_cls = (
                self._list_value_class(value) if kind == RAWLIST_I else None
            )
            if list_cls is not None:
                # a list[Class]: its elements are instances, not ints
                return self._box_instance_list(value, list_cls)
            if kind == RAWLIST_S:
                converter = self.rawlist_str_to_pylist
            elif kind == RAWLIST_F:
                converter = self.rawlist_to_pylist_f64
            else:
                converter = self.rawlist_to_pylist
            return self.current_builder.call(
                converter,
                [value, self.current_builder.call(self.rawlist_len, [value])],
            )
        if kind in RAWDICT_KINDS:
            tag = {
                RAWDICT_II: "ii", RAWDICT_IF: "if",
                RAWDICT_SI: "si", RAWDICT_SF: "sf",
                RAWDICT_SS: "ss",
            }.get(kind)
            if tag is None:
                # a family with no boundary converter (dict[str, Json]):
                # this used to be a bare KeyError('rawdict_sj')
                raise NotImplementedError(
                    f"cannot box a {kind} into a dynamic value")
            converter = self.rawdict_to_pydict[tag]
            return self.current_builder.call(converter, [value])
        if kind == RAWSTR:
            return self.current_builder.call(self.rawstr_to_pystr, [value])
        if kind == BUF:
            # a buffer crossing into the dynamic world carries its
            # CONTENT as an immutable str value (snapshot copy)
            return self.current_builder.call(self.rawstr_to_pystr, [value])
        if kind == I64:
            word_cls = self._word_value_class(tv)
            if word_cls is not None:
                # an instance word (an element of a list[Class], a name
                # bound from one) crosses as the instance it is. The int
                # box made here held its ADDRESS (`print(t)`, `[t]`,
                # `dy[0] == t` comparing an int)
                cid = ir.const_(
                    ir.IntType(64), self._class_ids.get(word_cls, -1)
                )
                return self.current_builder.call(
                    self.pyobj_make_instance,
                    [cid, self.current_builder.inttoptr(
                        value, ir.PointerType(ir.IntType(8))
                    )],
                )
            return self.current_builder.call(self.create_int, [value])
        if kind == F64:
            return self.current_builder.call(self.create_float, [value])
        if kind == I1:
            return self.current_builder.call(self.create_bool, [value])
        if _is_inst(kind):
            cls = _kind_cls(kind)
            if cls is not None and cls in self._class_ids:
                cid = ir.const_(ir.IntType(64), self._class_ids[cls])
            else:
                cid = ir.const_(ir.IntType(64), -1)
            return self.current_builder.call(
                self.pyobj_make_instance,
                [cid, self.current_builder.bitcast(
                    value, ir.PointerType(ir.IntType(8))
                )],
            )
        if kind is None:
            # untyped dynamic value already in pyobj form
            return value
        if kind.startswith("func:"):
            # funcref value: tag-7 box indexing the module's function
            # table when eligible; otherwise its address (identity only)
            fn = value
            if self._fn_table and fn in self._fn_table:
                self._fn_table_used = True
                idx = ir.const_(ir.IntType(64), self._fn_table.index(fn))
                # bind self when the target expects an instance first
                self_box = ir.const_(
                    ir.PointerType(self.pyobj.pyobj_type), None
                )
                if "self" in self.variables:
                    self_kind = self.var_kinds.get("self", OBJ)
                    if self_kind is None:
                        self_kind = OBJ
                    self_tv = (
                        self_kind,
                        self.current_builder.load(self.variables["self"]),
                    )
                    self_box = self._box(self_tv)
                return self.current_builder.call(
                    self.pyobj_fnref, [idx, self_box]
                )
            addr = self.current_builder.ptrtoint(fn, ir.IntType(64))
            return self.current_builder.call(self.create_int, [addr])
        raise ValueError(f"unknown kind {kind}")

    def _unbox_instance_of_class(self) -> Any:
        """i8* pyobj_unwrap_instance_of(PObj* o, i64 cid, i8* msg),
        emitted once, on its first use (a module that never unboxes
        into a class's slot does not carry it): the instance pointer of
        an instance box OF THE CLASS `cid`; the null instance for the
        null box (None in an instance slot, as pyobj_unwrap_instance);
        `msg` for anything else. pyobj_instance_cid answers -1 for a box
        that is no instance (class ids start at 1), and reads the tag -
        so the null box is answered first."""
        if self._unbox_inst_cls_cache is not None:
            return self._unbox_inst_cls_cache
        pyobj_ptr = ir.PointerType(self.pyobj.pyobj_type)
        i64 = ir.IntType(64)
        i8p = ir.PointerType(ir.IntType(8))
        unwrap = ir.func_(
            self.module,
            ir.FunctionType(i8p, [pyobj_ptr, i64, i8p], False),
            "pyobj_unwrap_instance_of",
        )
        entry = unwrap.append_basic_block("entry")
        cell_blk = unwrap.append_basic_block("uo_cell")
        inst_blk = unwrap.append_basic_block("uo_inst")
        none_blk = unwrap.append_basic_block("uo_none")
        bad_blk = unwrap.append_basic_block("uo_bad")
        ub = ir.builder_(entry)
        arg = unwrap.args[0]
        want = unwrap.args[1]
        msg = unwrap.args[2]
        is_null = ub.icmp_signed(
            "==", arg, ir.const_(pyobj_ptr, None)
        )
        ub.cbranch(is_null, none_blk, cell_blk)
        ub.position_at_end(cell_blk)
        cid = ub.call(self.pyobj_instance_cid, [arg])
        ub.cbranch(ub.icmp_signed("!=", cid, want), bad_blk, inst_blk)
        ub.position_at_end(inst_blk)
        ub.ret(ub.call(self.pyobj_instance_ptr, [arg]))
        ub.position_at_end(none_blk)
        ub.ret(ub.bitcast(arg, i8p))
        ub.position_at_end(bad_blk)
        self._emit_panic(ub, msg)
        self._unbox_inst_cls_cache = unwrap
        return unwrap

    def _unbox(self, obj: Any, kind: str) -> Any:
        """PyObject* -> raw value of `kind` (panics on type mismatch)."""
        if _is_inst(kind):
            # a tag-6 instance box unwraps to its instance pointer; a
            # null (the None literal coercing to an instance, or a
            # dynamic None) is the null instance and passes through
            # unchanged. Any other box is a TypeError: the tag is read
            # before the payload (unbox_int's shape) - the box address
            # itself used to be returned as the instance, so an int
            # bound to an instance slot made every field read land in
            # the PyObject (`t.x` answered 0)
            b = self.current_builder
            cls = _kind_cls(kind)
            if cls is not None and cls in self._class_ids:
                # the slot is of a class the converter knows: the box must
                # be an instance OF THAT CLASS. The tag-only unwrap below
                # took any instance: one of ANOTHER class bound to a `C`
                # slot (a dynamic value, a loop target, a tuple element, a
                # field) kept the class record, and the next field read
                # went through the wrong record - past the end of a
                # record with fewer fields
                return b.call(self._unbox_instance_of_class(), [
                    obj,
                    ir.const_(ir.IntType(64), self._class_ids[cls]),
                    self._create_global_string(
                        "TypeError: expected an instance of " + cls
                    ),
                ])
            if self._unbox_inst_cache is None:
                pyobj_ptr = ir.PointerType(self.pyobj.pyobj_type)
                i8p = ir.PointerType(ir.IntType(8))
                unwrap = ir.func_(
                    self.module,
                    ir.FunctionType(i8p, [pyobj_ptr], False),
                    "pyobj_unwrap_instance",
                )
                self._unbox_inst_cache = unwrap
                entry = unwrap.append_basic_block("entry")
                cell_blk = unwrap.append_basic_block("ui_cell")
                inst_blk = unwrap.append_basic_block("ui_inst")
                none_blk = unwrap.append_basic_block("ui_none")
                bad_blk = unwrap.append_basic_block("ui_bad")
                ub = ir.builder_(entry)
                arg = unwrap.args[0]
                is_null = ub.icmp_signed(
                    "==", arg, ir.const_(pyobj_ptr, None)
                )
                ub.cbranch(is_null, none_blk, cell_blk)
                ub.position_at_end(cell_blk)
                tag = ub.load(
                    ub.gep(
                        arg,
                        [ir.const_(ir.IntType(32), 0),
                         ir.const_(ir.IntType(32), 0)],
                    )
                )
                is6 = ub.icmp_signed("==", tag, ir.const_(ir.IntType(32), 6))
                ub.cbranch(is6, inst_blk, bad_blk)
                ub.position_at_end(inst_blk)
                ub.ret(ub.call(self.pyobj_instance_ptr, [arg]))
                ub.position_at_end(none_blk)
                ub.ret(ub.bitcast(arg, i8p))
                ub.position_at_end(bad_blk)
                msg = self._create_global_string_with_builder(
                    "TypeError: expected an instance", ub
                )
                self._emit_panic(ub, msg)
            return b.call(self._unbox_inst_cache, [obj])
        if kind == RAWLIST_S:
            return self.current_builder.call(
                self.pylist_to_rawlist_str, [obj]
            )
        if kind == RAWLIST_I:
            return self.current_builder.call(self.pylist_to_rawlist, [obj])
        if kind == I64:
            return self.current_builder.call(self.unbox_int, [obj])
        if kind == F64:
            return self.current_builder.call(self.unbox_float, [obj])
        if kind == I1:
            return self.current_builder.call(self.unbox_bool, [obj])
        if kind == RAWSTR:
            res = self.current_builder.call(self.pystr_to_rawstr, [obj])
            if self._owned_user_phase == 1:
                # P9: the obj->rawstr coercion produces an owned fresh
                # buffer; the consuming statement releases it (the
                # concat arm frees it after copying the bytes;
                # _rawstr_operand consumes the registration when the
                # caller takes over via its temp-return path)
                self._owned_fresh_add(self._owned_str_fresh, res.name)
            return res
        # no checked unboxer exists for this kind: refused at compile
        # time, never an unchecked read of the payload
        raise TypeError(f"cannot unbox into {kind}")

    def _coerce(self, tv: Tuple[str, Any], target: str) -> Tuple[str, Any]:
        """Convert a TypedValue to the target kind."""
        if target is None:
            target = OBJ  # `object`-annotated dynamic slot
        kind, value = tv
        if kind == target:
            if kind == RAWSTR:
                # rawstr slots own their buffers exclusively: storing the
                # same buffer into a second slot would let an in-place
                # append alias, so assignment eagerly copies (Rust String
                # move semantics expressed as value copy)
                return (
                    RAWSTR,
                    self.current_builder.call(self.rawstr_copy, [value]),
                )
            return tv
        if target == OBJ and kind in RAW_STORAGE_KINDS:
            boxed = self._box(tv)
            return (OBJ, boxed)
        if target == OBJ:
            return (OBJ, self._box(tv))
        word_cls = self._word_value_class(tv)
        if word_cls is not None and not _is_inst(target):
            # an instance word is the instance, not the int its
            # representation is: into another raw kind it would be read
            # as the pointer's bits (`x: float = t`, a Json scalar)
            raise TypeError(
                f"cannot coerce instance:{word_cls} to {target}"
            )
        if target == JSON:
            # construction: wrap the value in a tagged block. The str
            # path takes its own copy (payload owns; the source slot
            # keeps its buffer) - same discipline as pyobj boxing.
            # The tagged runtime is emitted on first use: annotations
            # trigger it too, but a `json_*` builtin with no Json
            # annotation in the module used to reach tagged_new_scalar
            # with nothing emitted - an internal AttributeError where
            # the interpreter answers
            self._ensure_tagged_runtime()
            if kind == I64:
                return (
                    JSON,
                    self.current_builder.call(
                        self.tagged_new_scalar,
                        [ir.const_(ir.IntType(32), JSON_TAG_INT), value],
                    ),
                )
            if kind == F64:
                bits = self.current_builder.bitcast(value, ir.IntType(64))
                return (
                    JSON,
                    self.current_builder.call(
                        self.tagged_new_scalar,
                        [ir.const_(ir.IntType(32), JSON_TAG_FLOAT), bits],
                    ),
                )
            if kind == I1:
                wide = self.current_builder.zext(value, ir.IntType(64))
                return (
                    JSON,
                    self.current_builder.call(
                        self.tagged_new_scalar,
                        [ir.const_(ir.IntType(32), JSON_TAG_BOOL), wide],
                    ),
                )
            if kind == RAWSTR:
                owned = self.current_builder.call(
                    self.rawstr_copy, [value]
                )
                return (
                    JSON,
                    self.current_builder.call(
                        self.tagged_new_ptr,
                        [ir.const_(ir.IntType(32), JSON_TAG_STR), owned],
                    ),
                )
            if kind == RAWLIST_JSON:
                return (
                    JSON,
                    self.current_builder.call(
                        self.tagged_new_ptr,
                        [ir.const_(ir.IntType(32), JSON_TAG_LIST), value],
                    ),
                )
            if kind == RAWDICT_SJ:
                return (
                    JSON,
                    self.current_builder.call(
                        self.tagged_new_ptr,
                        [ir.const_(ir.IntType(32), JSON_TAG_DICT), value],
                    ),
                )
            if kind == JSON:
                return tv
        if _is_inst(kind) and _is_inst(target):
            # same representation; the classed side keeps its class
            return tv
        if kind == RAWCHAR_VIEW:
            # a borrowed window coerces to an owned string (copy) or to
            # its i64 sequence length; anything else is a type error.
            # An OWNED parent (one-expression subscript SRC[0][n]) dies
            # at the RAWSTR coercion: char1 copies the bytes out, so no
            # later use of the view can need the parent buffer (an I64
            # coercion only reads the view's own SSA fields - it must
            # NOT free, the same view may still coerce to RAWSTR after)
            # pop ONLY on the RAWSTR path: an I64 coercion reads the
            # view's own SSA fields and may be followed by a RAWSTR
            # coercion of the same view - popping here would strand the
            # parent (leaked, no longer freeable)
            if target == RAWSTR:
                _owned_parent = self._owned_view_pop(
                    self._owned_view_parent, value.name
                )
                data = self.current_builder.extract_value(value, 0)
                seq = self.current_builder.extract_value(value, 1)
                # one-byte code points come from the shared pool
                # (see rawstr_char1); longer ones copy
                _fresh = self.current_builder.call(
                    self.rawstr_char1, [data, seq]
                )
                if _owned_parent is not None:
                    self.current_builder.call(
                        self.rawstr_free, [_owned_parent]
                    )
                return (RAWSTR, _fresh)
            if target == I64:
                return (I64, self.current_builder.extract_value(value, 1))
            raise ValueError(f"cannot coerce {kind} to {target}")
        if kind == OBJ:
            if target == RAWSTR and isinstance(value, ir.Constant) \
                    and value.constant is None:
                # A str slot is never None (its consumers read the
                # buffer), so the literal is refused here, at compile
                # time. A None that only appears at run time (a
                # `d.get(k)` miss, an object argument) takes the unbox
                # below and panics there instead of answering "".
                raise TypeError("None cannot be used as str")
            return (target, self._unbox(value, target))
        if kind == I1 and target == I64:
            return (I64, self.current_builder.zext(value, ir.IntType(64)))
        if kind == I64 and _is_inst(target):
            # list[Token] element read: the stored word is the pointer.
            # A constant never is one: `t = 5` on an instance slot made
            # an address of the literal (a fault on the first field read)
            if isinstance(value, ir.Constant):
                raise TypeError(f"cannot coerce {kind} to {target}")
            return (
                INSTANCE,
                self.current_builder.inttoptr(
                    value, LLVM_KIND_TYPES[INSTANCE]
                ),
            )
        if _is_inst(kind) and target == I64:
            # An instance is never an int. This coercion handed its heap
            # ADDRESS to every int consumer - `n = c` printed it,
            # `range(c)` looped on it, `xs[c]` indexed by it - and the
            # list[Class] paths that DO store the pointer as a word are
            # explicit about it (_instance_elem_word, the for-target and
            # method receivers). TypeError, like every other kind
            # mismatch.
            raise TypeError(f"cannot coerce {kind} to {target}")
        if kind == I64 and target == F64:
            return (F64, self.current_builder.sitofp(value, ir.DoubleType()))
        if kind == I1 and target == F64:
            wide = self.current_builder.zext(value, ir.IntType(64))
            return (F64, self.current_builder.sitofp(wide, ir.DoubleType()))
        if kind == F64 and target == I64:
            # fptosi only inside the i64 range: LLVM makes it poison
            # for NaN / infinity / out-of-range values (see
            # _float_to_int_checked)
            checked = self._float_to_int_checked(value)
            if self.checks:
                # lossy truncation panics (Python int(2.5) would silently
                # truncate; Silu's int() on a non-integral float is an
                # error, matching the annotation contract for x: int = f)
                roundtrip = self.current_builder.sitofp(checked, ir.DoubleType())
                exact = self.current_builder.fcmp_ordered("==", value, roundtrip)
                self._panic_if(
                    self.current_builder.not_(exact),
                    "TypeError: float cannot be used as int",
                )
            return (I64, checked)
        if kind == I64 and target == I1:
            return (
                I1,
                self.current_builder.icmp_signed(
                    "!=", value, ir.const_(ir.IntType(64), 0)
                ),
            )
        # A slot of a raw kind keeps its representation, so a value of
        # another statically known kind is refused here, at compile time
        # (a dynamic one takes the checked unbox above). TypeError, like
        # every other kind mismatch the converter reports
        raise TypeError(f"cannot coerce {kind} to {target}")

    def _panic_if(self, condition: Any, message: str):
        """Abort with message when condition holds - in the function
        being converted (_panic_if_in is the same for any function)."""
        self._panic_if_in(
            self.current_function, self.current_builder, condition, message)

    def _panic_if_in(self, func: Any, builder: Any, condition: Any,
                     message: str) -> None:
        """Abort with message when condition holds, emitted into `func`
        with `builder`: the block layout of _panic_if for a loop that is
        emitted into a user function and into a runtime function alike
        (_emit_int_pow_loop)."""
        bad_block = func.append_basic_block("panic_bad")
        ok_block = func.append_basic_block("panic_ok")
        builder.cbranch(condition, bad_block, ok_block)

        builder.position_at_end(bad_block)
        msg = self._create_global_string_with_builder(message, builder)
        self._emit_panic(builder, msg)
        builder.position_at_end(ok_block)

    def _declare_unbound_flag(self, name: str) -> None:
        """An entry-block flag of the local `name`: 1 until a statement
        that binds it has run (the mark_bound statement lowers it). The
        name carries a space: no local of the program can be called that"""
        builder = self.current_builder
        block = builder.block
        builder.position_at_start(self.current_function.entry_basic_block)
        flag = builder.alloca(ir.IntType(1), None, "unbound " + name)
        builder.store(ir.const_(ir.IntType(1), 1), flag)
        builder.position_at_end(block)
        self._unbound_flags[name] = flag

    def _unbound_check(self, name: str) -> None:
        """A read marked by _bind_checks - a local that may not be
        assigned yet: CPython's UnboundLocalError instead of whatever
        the slot holds; at module level a variable the module has not
        bound yet: NameError"""
        flag = self._unbound_flags.get(name)
        if flag is None:
            return
        if self.current_function is not None and self.current_function.name == "main":
            self._module_name_check(flag, name)
            return
        self._panic_if(
            self.current_builder.load(flag),
            "UnboundLocalError: cannot access local variable '"
            + name
            + "' where it is not associated with a value",
        )

    def _module_name_check(self, flag: Any, name: str) -> None:
        self._panic_if(
            self.current_builder.load(flag),
            "NameError: name '" + name + "' is not defined",
        )

    def _check_name_read(self, name_node: Any) -> None:
        """Emit the unbound-local or late-module check for a name node
        (used by `_convert_node`'s `name` arm and every fast path that
        loads a variable slot directly)."""
        name = name_node[1]
        if len(name_node) > 2 and name_node[2] == _UNBOUND_MARK:
            self._unbound_check(name)
        elif (
            name in self._module_unbound_flags
            and name not in self._scope_local_vars
            and name not in self._unbound_flags
            and self.current_function is not None
            and self.current_function.name != "main"
        ):
            self._module_name_check(
                self._module_unbound_flags[name], name
            )

    def _declare_module_flags(self, body: Any) -> None:
        """The module-level flags: one per variable the module reads
        where no assignment is guaranteed to have run, and per variable
        its functions read that the module binds only after its first
        call (_late_module_names). Module code is converted before the
        function bodies, which find them in _module_unbound_flags"""
        self._unbound_flags = {}
        self._module_unbound_flags = {}
        if not isinstance(body, list):
            return
        fns = list(self.function_defs.keys()) + list(self.static_funcs.keys())
        for name in _bind_checks(body, [], _late_module_names(body, fns)):
            flag = ir.gvar_(self.module, ir.IntType(1), "unbound " + name)
            flag.initializer = ir.const_(ir.IntType(1), 1)
            self._unbound_flags[name] = flag
            self._module_unbound_flags[name] = flag

    def _refuse_bad_str_operand(self, tv: Tuple[str, Any]) -> None:
        """A static non-str value where a str argument is due is a
        TypeError in CPython. The rawstr boundary used to answer with
        the converter's own "cannot coerce i64 to rawstr" and turned
        the None literal into "" silently ("a".startswith(None) was
        True). Dynamic values are checked at run time (pystr_to_rawstr,
        pyobj_str_arg): a dynamic None still crosses as ""."""
        if tv[0] in _SCALAR_NAMES:
            raise TypeError("must be str, not " + _SCALAR_NAMES[tv[0]])
        if tv[0] in RAWLIST_KINDS or tv[0] in RAWDICT_KINDS:
            raise TypeError(
                "must be str, not "
                + ("dict" if tv[0] in RAWDICT_KINDS else "list"))
        if tv[0] == OBJ and isinstance(tv[1], ir.Constant) \
                and tv[1].constant is None:
            raise TypeError("must be str, not NoneType")

    def _rawstr_append_operand(self, rhs_node: Any) -> Tuple[Any, Any, Any]:
        """(data_ptr, byte_len, temp) for rawstr_append.

        String literals stream straight from their global constant;
        rawstr values pass their own buffer (append's realloc never
        moves a foreign buffer); anything dynamic is boxed and copied
        out through the unbox boundary first - that copy is a temporary
        the caller frees after the append (Rust end-of-statement drop).
        """
        if (
            isinstance(rhs_node, list)
            and len(rhs_node) >= 2
            and rhs_node[0] == "const"
            and isinstance(rhs_node[1], str)
        ):
            text = rhs_node[1]
            return (
                self._create_global_string(text),
                ir.const_(ir.IntType(64), len(text.encode("utf-8"))),
                None,
            )
        rhs_tv = self._convert_node(rhs_node)
        self._refuse_bad_str_operand(rhs_tv)
        temp = None
        if rhs_tv[0] == RAWSTR:
            raw_ptr = rhs_tv[1]
        else:
            raw_ptr = self._coerce(rhs_tv, RAWSTR)[1]
            temp = raw_ptr
        struct_ptr = self.current_builder.bitcast(
            raw_ptr, ir.PointerType(self.rawstr_struct_type)
        )
        length = self.current_builder.load(
            self.current_builder.gep(
                struct_ptr,
                [ir.const_(ir.IntType(32), 0), ir.const_(ir.IntType(32), 0)],
            )
        )
        data = self.current_builder.load(
            self.current_builder.gep(
                struct_ptr,
                [ir.const_(ir.IntType(32), 0), ir.const_(ir.IntType(32), 2)],
            )
        )
        return data, length, temp

    def _rawstr_append_operand_tv(self, rhs_tv: Tuple[str, Any]) -> Tuple[Any, Any, Any]:
        """(data_ptr, byte_len, temp) for rawstr_append from an ALREADY
        converted value - the single-evaluation form of
        _rawstr_append_operand, which re-converts its node (side effects
        in the operand ran twice: s += l.pop() popped two elements)."""
        self._refuse_bad_str_operand(rhs_tv)
        if rhs_tv[0] == RAWSTR:
            raw_ptr = rhs_tv[1]
            temp = None
        else:
            raw_ptr = self._coerce(rhs_tv, RAWSTR)[1]
            temp = raw_ptr
        struct_ptr = self.current_builder.bitcast(
            raw_ptr, ir.PointerType(self.rawstr_struct_type)
        )
        length = self.current_builder.load(
            self.current_builder.gep(
                struct_ptr,
                [ir.const_(ir.IntType(32), 0), ir.const_(ir.IntType(32), 0)],
            )
        )
        data = self.current_builder.load(
            self.current_builder.gep(
                struct_ptr,
                [ir.const_(ir.IntType(32), 0), ir.const_(ir.IntType(32), 2)],
            )
        )
        return data, length, temp

    def _owned_fresh_add(self, d: Any, k: str) -> int:
        d[k] = True
        return 0

    def _owned_fresh_del(self, d: Any, k: str) -> int:
        del d[k]
        return 0

    def _owned_view_set(self, d: Any, k: str, v: Any) -> int:
        d[k] = v
        return 0

    def _owned_view_pop(self, d: Any, k: str) -> Any:
        return d.pop(k, None)

    def _rawstr_operand(self, tv: Tuple[str, Any]) -> Tuple[Any, Any]:
        """(ptr, temp) for one-shot rawstr consumers (binop, compare,
        contains): a slot's buffer is borrowed, a coerced value is a
        temporary the caller frees after the consuming call."""
        if tv[0] == RAWSTR:
            return tv[1], None
        raw_ptr = self._coerce(tv, RAWSTR)[1]
        # the caller's temp-return path owns the coercion now: drop the
        # P9 registration so the concat arm's owned-pass does not free
        # what this temp-return already frees
        if raw_ptr.name in self._owned_str_fresh:
            self._owned_fresh_del(self._owned_str_fresh, raw_ptr.name)
        return raw_ptr, raw_ptr

    def _rawstr_int_value(self, raw_ptr, temp, base_value):
        """int() of a raw string with Python's grammar (rawstr_parse_int):
        the three refusals are int()'s ValueErrors, and the i64 limit is
        the language's loud OverflowError. temp is the caller's coerced
        temporary, released here once the bytes have been read."""
        b = self.current_builder
        i32 = ir.IntType(32)
        out = self._entry_alloca(ir.IntType(64), 'ival')
        # a refused literal never stores: zero it so the unchecked build
        # answers 0 instead of reading the slot uninitialized
        b.store(ir.const_(ir.IntType(64), 0), out)
        status = b.call(self.rawstr_parse_int, [raw_ptr, base_value, out])
        if self.checks:
            self._panic_if(
                b.icmp_signed("==", status, ir.const_(i32, 2)),
                "ValueError: int() base must be >= 2 and <= 36, or 0",
            )
            self._panic_if(
                b.icmp_signed("==", status, ir.const_(i32, 3)),
                "OverflowError: int() out of i64 range",
            )
            self._panic_if(
                b.icmp_signed("!=", status, ir.const_(i32, 0)),
                "ValueError: invalid literal for int()",
            )
        if temp is not None:
            b.call(self.rawstr_free, [temp])
        return b.load(out)

    def _rawstr_float_value(self, raw_ptr, temp):
        """float() of a raw string with Python's grammar
        (rawstr_parse_float); temp as in _rawstr_int_value."""
        b = self.current_builder
        out = self._entry_alloca(ir.DoubleType(), 'fval')
        b.store(ir.const_(ir.DoubleType(), 0.0), out)
        status = b.call(self.rawstr_parse_float, [raw_ptr, out])
        if self.checks:
            self._panic_if(
                b.icmp_signed("!=", status, ir.const_(ir.IntType(32), 0)),
                "ValueError: invalid literal for float()",
            )
        if temp is not None:
            b.call(self.rawstr_free, [temp])
        return b.load(out)

    def _convert_obj_number(self, arg_tv, to_float):
        """float()/int() on a boxed value: numeric tags convert in place,
        everything else falls back to the string parser."""
        b = self.current_builder
        func = self.current_function
        i32 = ir.IntType(32)
        i64 = ir.IntType(64)
        boxed = arg_tv[1]
        null_obj = ir.const_(ir.PointerType(self.pyobj.pyobj_type), None)
        tag_blk = func.append_basic_block("num_tag")
        num_blk = func.append_basic_block("num_value")
        str_blk = func.append_basic_block("num_string")
        merge = func.append_basic_block("num_merge")
        is_null = b.icmp_signed("==", boxed, null_obj)
        b.cbranch(is_null, str_blk, tag_blk)

        b.position_at_end(tag_blk)
        tag = b.load(b.gep(boxed, [ir.const_(i32, 0), ir.const_(i32, 0)]))
        is_numeric = b.or_(
            b.icmp_signed("==", tag, ir.const_(i32, 0)),
            b.or_(
                b.icmp_signed("==", tag, ir.const_(i32, 1)),
                b.icmp_signed("==", tag, ir.const_(i32, 3)),
            ),
        )
        b.cbranch(is_numeric, num_blk, str_blk)

        number = None
        num_pred = None
        flt_val = None
        flt_pred = None
        int_val = None
        int_pred = None
        if to_float:
            b.position_at_end(num_blk)
            number = self._load_number_as_f64(b, boxed)
            num_pred = b.block
            b.branch(merge)
        else:
            num_flt = func.append_basic_block("num_float")
            num_int = func.append_basic_block("num_int")
            b.position_at_end(num_blk)
            is_float = b.icmp_signed("==", tag, ir.const_(i32, 1))
            b.cbranch(is_float, num_flt, num_int)

            b.position_at_end(num_flt)
            flt_val = self._float_to_int_checked(
                self._load_number_as_f64(b, boxed)
            )
            flt_pred = b.block
            b.branch(merge)

            b.position_at_end(num_int)
            int_val = self._load_number_as_i64(b, boxed)
            int_pred = b.block
            b.branch(merge)

        b.position_at_end(str_blk)
        raw_ptr, temp = self._rawstr_operand(arg_tv)
        if to_float:
            parsed = self._rawstr_float_value(raw_ptr, temp)
        else:
            parsed = self._rawstr_int_value(
                raw_ptr, temp, ir.const_(ir.IntType(64), 10))
        str_pred = b.block
        b.branch(merge)

        b.position_at_end(merge)
        phi = b.phi(ir.DoubleType() if to_float else i64)
        if to_float:
            phi.add_incoming(number, num_pred)
        else:
            phi.add_incoming(flt_val, flt_pred)
            phi.add_incoming(int_val, int_pred)
        phi.add_incoming(parsed, str_pred)
        return (F64 if to_float else I64, phi)

    def _to_i1_cond(self, tv: Tuple[str, Any]) -> Any:
        """Condition value -> i1 (direct, or Python truthiness for obj)."""
        kind, value = tv
        if kind == I1:
            return value
        if kind == I64:
            return self.current_builder.icmp_signed(
                "!=", value, ir.const_(ir.IntType(64), 0)
            )
        if kind == F64:
            # unordered != so NaN is truthy, matching CPython
            return self.current_builder.fcmp_unordered(
                "!=", value, ir.const_(ir.DoubleType(), 0.0)
            )
        if kind == RAWSTR or kind == BUF:
            # Python truthiness: the empty string / buffer is false
            struct_ptr = self.current_builder.bitcast(
                value, ir.PointerType(self.rawstr_struct_type)
            )
            length = self.current_builder.load(
                self.current_builder.gep(
                    struct_ptr,
                    [ir.const_(ir.IntType(32), 0), ir.const_(ir.IntType(32), 0)],
                )
            )
            return self.current_builder.icmp_signed(
                "!=", length, ir.const_(ir.IntType(64), 0)
            )
        if kind == RAWCHAR_VIEW:
            return ir.const_(ir.IntType(1), 1)
        if kind in RAWLIST_KINDS:
            builder = self.current_builder
            null_i8p = ir.const_(ir.PointerType(ir.IntType(8)), None)
            is_null = builder.icmp_signed("==", value, null_i8p)
            check_block = builder.block
            len_block = self.current_function.append_basic_block("truthy_len")
            merge_block = self.current_function.append_basic_block("truthy_merge")
            builder.cbranch(is_null, merge_block, len_block)
            builder.position_at_end(len_block)
            n = builder.call(self.rawlist_len, [value])
            non_empty = builder.icmp_signed(
                "!=", n, ir.const_(ir.IntType(64), 0)
            )
            builder.branch(merge_block)
            builder.position_at_end(merge_block)
            phi = builder.phi(ir.IntType(1))
            phi.add_incoming(ir.const_(ir.IntType(1), 0), check_block)
            phi.add_incoming(non_empty, len_block)
            return phi
        if kind in RAWDICT_KINDS:
            builder = self.current_builder
            null_i8p = ir.const_(ir.PointerType(ir.IntType(8)), None)
            is_null = builder.icmp_signed("==", value, null_i8p)
            check_block = builder.block
            len_block = self.current_function.append_basic_block("truthy_len")
            merge_block = self.current_function.append_basic_block("truthy_merge")
            builder.cbranch(is_null, merge_block, len_block)
            builder.position_at_end(len_block)
            struct_ptr = builder.bitcast(
                value, ir.PointerType(self.raw_dict_struct_type)
            )
            count = builder.load(
                builder.gep(
                    struct_ptr,
                    [ir.const_(ir.IntType(32), 0), ir.const_(ir.IntType(32), 0)],
                )
            )
            non_empty = builder.icmp_signed(
                "!=", count, ir.const_(ir.IntType(64), 0)
            )
            builder.branch(merge_block)
            builder.position_at_end(merge_block)
            phi = builder.phi(ir.IntType(1))
            phi.add_incoming(ir.const_(ir.IntType(1), 0), check_block)
            phi.add_incoming(non_empty, len_block)
            return phi
        if _is_inst(kind):
            return self.current_builder.icmp_signed(
                "!=", value, ir.const_(ir.PointerType(ir.IntType(8)), None)
            )
        if isinstance(kind, str) and kind.startswith("func:"):
            return ir.const_(ir.IntType(1), 1)
        return self._emit_truthiness(value)

    def _is_bool_singleton(self, tv: Tuple[str, Any], want: bool) -> Any:
        """`x is True` / `x is False`: identity with the bool singleton.

        Truthiness is wrong here - `"s" is True` is False in Python.
        Since P5 every boolean IS @silu_true/@silu_false (create_bool
        hands out the two immortal boxes and nothing else ever builds a
        tag-3 box - audited), so identity is a single pointer compare,
        which also covers the null case for free. An unboxed I1 compares
        directly; any other representation is never the singleton."""
        builder = self.current_builder
        if tv[0] == I1:
            return builder.icmp_signed(
                "==", tv[1], ir.const_(ir.IntType(1), int(want))
            )
        if tv[0] == OBJ:
            singleton = self.silu_true if want else self.silu_false
            return builder.icmp_signed("==", tv[1], singleton)
        return ir.const_(ir.IntType(1), 0)

    # pyobj type tags: 0=int 1=float 2=str 3=bool 4=list 5=dict;
    # bool is an int subclass. Tuples carry their OWN tag 9: they used
    # to ride tag 4 (Silu tuples ARE lists), and the self-hosted twin's
    # own internal pairs are tuple literals compiled by THIS converter -
    # when the tuple arm moved to tag 9 while this table still said 4,
    # every isinstance(result, tuple) inside the twin went false and the
    # statement-level rawstr free silently stopped firing (the ll gate
    # caught it as conv-vs-pyll diffs on pop_clear/dict_str).
    _ISINSTANCE_TAGS = {
        "int": (0, 3),
        "float": (1,),
        "str": (2,),
        "bool": (3,),
        "list": (4,),
        "tuple": (9,),
        "dict": (5,),
        # sets ride their own tag-8 box
        "set": (8,),
        # byte literals ride the str tag in the boxed world
        "bytes": (2,),
        "bytearray": (2,),
    }

    def _emit_isinstance(self, value_node, type_node) -> Any:
        """isinstance(x, T) / isinstance(x, (T1, T2)) -> i1.

        Statically-known kinds answer at compile time; boxed values
        compare the runtime tag against every accepted tag."""
        names = []
        if (
            isinstance(type_node, (list, tuple))
            and len(type_node) >= 2
            and type_node[0] == "name"
        ):
            names.append(type_node[1])
        elif (
            isinstance(type_node, (list, tuple))
            and len(type_node) >= 2
            and type_node[0] == "tuple"
        ):
            for element in type_node[1]:
                if (
                    isinstance(element, (list, tuple))
                    and len(element) >= 2
                    and element[0] == "name"
                    and isinstance(element[1], str)
                ):
                    names.append(element[1])
                else:
                    raise NotImplementedError(
                        "isinstance type tuple elements must be type names"
                    )
        tags: set = set()
        class_names = []
        for name in names:
            if (
                name not in self._ISINSTANCE_TAGS
                and name not in self._class_layouts
            ):
                raise NotImplementedError(
                    "isinstance type must be builtin or class names, got "
                    + str(name)
                )
            tags.update(self._ISINSTANCE_TAGS.get(name, ()))
            if name in self._class_layouts:
                class_names.append(name)
        if not tags and not class_names:
            raise NotImplementedError(
                "isinstance type must be builtin names, got " + str(names)
            )

        kind = self._convert_node(value_node)
        word_cls = self._word_value_class(kind)
        if word_cls is not None:
            # an instance word (an element of a list[Class]): one class,
            # known here - as for the instance kind below. The i64 entry
            # of the table answered `int`
            return ir.const_(ir.IntType(1), int(word_cls in class_names))
        static_yes = {
            I64: 0 in tags,
            I1: 3 in tags or 0 in tags,
            F64: 1 in tags,
            RAWSTR: 2 in tags,
            RAWCHAR_VIEW: 2 in tags,
        }.get(kind[0])
        if static_yes is not None:
            return ir.const_(ir.IntType(1), int(static_yes))
        if kind[0] in RAWLIST_KINDS:
            return ir.const_(ir.IntType(1), int(4 in tags))
        if kind[0] in RAWDICT_KINDS:
            return ir.const_(ir.IntType(1), int(5 in tags))
        if _is_inst(kind[0]):
            # a typed instance has exactly one class, known here. This
            # used to fall through to the tag loop, which compared the
            # builtin tags against the instance's first field and
            # answered False for every user class.
            return ir.const_(
                ir.IntType(1), int(_kind_cls(kind[0]) in class_names)
            )

        boxed = self._box(kind)
        builder = self.current_builder
        # a null PyObject is the None literal - an instance of none of
        # the builtin type names; the tag load must not dereference it
        result = ir.const_(ir.IntType(1), 0)
        if kind[0] == OBJ:
            non_null = builder.icmp_signed(
                "!=", boxed, ir.const_(
                    ir.PointerType(self.pyobj.pyobj_type), None
                )
            )
            func = self.current_function
            entry_block = builder.block
            tags_block = func.append_basic_block("isa_tags")
            merge_block = func.append_basic_block("isa_merge")
            builder.cbranch(non_null, tags_block, merge_block)
            builder.position_at_end(tags_block)
            for tag in sorted(tags):
                tag_ptr = builder.gep(
                    boxed,
                    [ir.const_(ir.IntType(32), 0), ir.const_(ir.IntType(32), 0)],
                )
                tag_val = builder.load(tag_ptr)
                matches = builder.icmp_signed(
                    "==", tag_val, ir.const_(ir.IntType(32), tag)
                )
                result = builder.or_(result, matches)
            for cls_name in class_names:
                # user class: compare the instance box's class id
                cid = builder.call(self.pyobj_instance_cid, [boxed])
                is_inst = builder.icmp_signed(
                    "==",
                    cid,
                    ir.const_(ir.IntType(64), self._class_ids[cls_name]),
                )
                result = builder.or_(result, is_inst)
            builder.branch(merge_block)
            builder.position_at_end(merge_block)
            phi = builder.phi(ir.IntType(1))
            phi.add_incoming(result, tags_block)
            phi.add_incoming(ir.const_(ir.IntType(1), 0), entry_block)
            return phi
        for tag in sorted(tags):
            tag_ptr = builder.gep(
                boxed, [ir.const_(ir.IntType(32), 0), ir.const_(ir.IntType(32), 0)]
            )
            tag_val = builder.load(tag_ptr)
            matches = builder.icmp_signed(
                "==", tag_val, ir.const_(ir.IntType(32), tag)
            )
            result = builder.or_(result, matches)
        return result

    # ================== variables ==================

    def _declare_var(self, name: str, kind: str):
        if kind == INSTANCE:
            # a known class (bound before the declare by the caller)
            # rides in the kind: every load then carries it to _box
            cls = self._var_class.get(name)
            if cls:
                kind = _inst_kind(cls)
        current_kind = self.var_kinds.get(name)
        was_retired = name in self._comp_retired
        if was_retired:
            # a comprehension created this name's slot for a target of
            # its own and retired the name again. To declare it is a real
            # binding: the name takes the slot back and goes on as any
            # existing variable - same representation or another, module
            # scope or a function - so every later binding of the name
            # emits what it always did (no second @"q" / %"q")
            self._reuse_retired_slot(name)
        if name in self.variables:
            # inside a function, declaring a name that is a module-level
            # global must always shadow it with a fresh alloca - Python
            # makes any assignment a local regardless of type, and reusing
            # the same-kind global slot lets the function clobber a
            # caller's loop counter (same kind does not mean same scope)
            if (
                current_kind == kind
                and (
                    self.current_function is None
                    or self.current_function.name == "main"
                    or name not in self._module_vars
                    or name in self._scope_local_vars
                )
            ):
                return
            # same name, different representation (e.g. a function-local
            # `i: int` shadowing a module-level dynamic `i`): inside a
            # function the local shadows the global with a fresh alloca
            if self.current_function is not None and self.current_function.name != "main":
                del self.variables[name]
            elif _is_inst(current_kind) and _is_inst(kind):
                # the same representation, a pointer: only the class
                # hint is refined, in the slot the name already has
                return
            elif was_retired and current_kind == OBJ and kind in (I64, F64, I1):
                # a comprehension-only target retired at module scope was
                # never a user module variable; its first real scalar
                # annotation (`ys = [q for q in xs]; q: int = 3`) reuses
                # the existing OBJ global and _conv_assign boxes into it
                return
            else:
                # module scope has exactly one slot per name. This used
                # to return silently, and the store that followed wrote
                # its value into the old slot: `a = 1; a: str = "x"`
                # stored an i8* into the i64 global (invalid IR on the
                # Python plane, a crash on the self-hosted one) and
                # `a: int = 1; a: list = [2]` printed a pointer. The
                # annotation is the name's contract for the whole scope -
                # `a: str = "x"; a = 1` was already refused
                raise TypeError(
                    f"name '{name}' already holds a value of kind "
                    f"{current_kind} and cannot be redeclared as {kind}"
                )
        if self.current_function is not None and self.current_function.name == "main":
            # module scope: names are true globals so functions can see
            # them (Silu has no declarations; top-level assignments are
            # the global definitions)
            if kind == OBJ:
                gv = ir.gvar_(
                    self.module, ir.PointerType(self.pyobj.pyobj_type), name
                )
                gv.initializer = ir.const_(
                    ir.PointerType(self.pyobj.pyobj_type), None
                )
            elif kind in RAW_STORAGE_KINDS or _is_inst(kind):
                gv = ir.gvar_(
                    self.module, ir.PointerType(ir.IntType(8)), name
                )
                gv.initializer = ir.const_(ir.PointerType(ir.IntType(8)), None)
            else:
                gv = ir.gvar_(
                    self.module, LLVM_KIND_TYPES[_kind_llvm_key(kind)], name
                )
                gv.initializer = ir.const_(
                    LLVM_KIND_TYPES[_kind_llvm_key(kind)], 0
                )
            self.variables[name] = gv
        else:
            # locals are always allocated in the entry block: an alloca
            # inside a loop body would run once per iteration (stack
            # growth) and fail dominance on the loop back-edge
            alloca_type = (
                ir.PointerType(self.pyobj.pyobj_type)
                if kind == OBJ
                else ir.PointerType(ir.IntType(8))
                if kind in RAW_STORAGE_KINDS or _is_inst(kind)
                else LLVM_KIND_TYPES[_kind_llvm_key(kind)]
            )
            # one builder, save/restore: two builders over one block
            # track insertion indices independently and corrupt order
            saved_block = self.current_builder.block
            self.current_builder.position_at_start(
                self.current_function.entry_basic_block
            )
            self.variables[name] = self.current_builder.alloca(
                alloca_type, None, name
            )
            self._scope_local_vars.add(name)
            if kind == RAWSTR:
                # null-init IN THE ENTRY BLOCK, right after the alloca:
                # a branch-local declaration never executes on other
                # paths, but function-exit drops free every RAWSTR slot -
                # an uninitialized alloca there would free garbage
                self.current_builder.store(
                    ir.const_(ir.PointerType(ir.IntType(8)), None),
                    self.variables[name],
                )
            self.current_builder.position_at_end(saved_block)
        self.var_kinds[name] = kind

    def _reuse_retired_slot(self, name: str) -> None:
        """A real binding of a name a comprehension retired: the slot
        the comprehension created is the name's again. The callers make
        sure the name IS retired (_declare_var, _reuse_retired_targets)"""
        self.variables[name] = self._comp_retired.pop(name)
        if self.current_function is not None and self.current_function.name == "main":
            self._module_comp_retired.pop(name, None)

    def _reuse_retired_targets(self, target: Any) -> None:
        """A `for` statement binds its target names for real: a name a
        comprehension retired gets its slot back before the loop
        converters run. They bind an existing dynamic variable by
        storing into its slot directly (no _declare_var on the way),
        and the name kept that dynamic kind"""
        names: List[str] = []
        _bound_names(target, names)
        for name in names:
            if name in self._comp_retired:
                self._reuse_retired_slot(name)

    def _check_receiver_methods(self, node: Any) -> None:
        """Existence check for method calls nested inside an attribute
        chain (x.m(...).f): the outer attribute intercepts the call
        before the method-call emitter can reject a missing method.
        Purely static - emits nothing."""
        if not (
            isinstance(node, (list, tuple))
            and len(node) >= 3
            and node[0] == "call"
            and isinstance(node[1], (list, tuple))
            and len(node[1]) >= 3
            and node[1][0] == "attribute"
        ):
            return
        recv_node, method_name = node[1][1], node[1][2]
        cls = self._class_of_node(recv_node)
        if cls is None:
            return
        methods = self._class_layouts[cls]["methods"]
        if method_name not in methods:
            raise AttributeError(
                f"'{cls}' object has no attribute '{method_name}'"
            )

    def _unbound_local_message(self, name: str) -> str:
        # a function-local slot is created at its FIRST assignment; a
        # read before it has no storage. This is Python's
        # UnboundLocalError (the name is assigned later in this function,
        # so it is local throughout) - it used to surface as a bare
        # KeyError('x') from the converter
        where = ""
        if self.current_function is not None:
            where = " in function '" + self.current_function.name + "'"
        return (
            "name '" + name + "' is read before it is assigned"
            + where + ": it is assigned later in this scope, which"
            " makes it local (Python raises UnboundLocalError"
            " here) - pass it in, or use another name"
        )

    def _is_comp_retired(self, name: str) -> bool:
        """A comprehension retired this name in the scope being
        converted, or at module level and this function does not rebind
        it. (A function that rebinds the name gives it a local of its
        own: _forget_module_bindings popped the inherited kind, so
        _scope_rebound - not this - answers for the name there.)"""
        if name in self._comp_retired:
            return True
        return (
            name in self._module_comp_retired
            and name not in self._scope_rebound
        )

    def _load_var(self, name: str) -> Tuple[str, Any]:
        # a comprehension-only target after its comprehension is as
        # unknown as a name that was never defined: the path below is
        # the one such a name takes (its kind only stays for the
        # writers, see _declare_var)
        if name in self.var_kinds and not self._is_comp_retired(name):
            if name not in self.variables:
                raise NameError(self._unbound_local_message(name))
            return (
                self.var_kinds[name],
                self.current_builder.load(self.variables[name]),
            )
        if name in self.variables:
            return (OBJ, self.current_builder.load(self.variables[name]))
        if name in self._scope_rebound:
            raise NameError(self._unbound_local_message(name))
        if (
            name in self.functions
            or name in self.function_defs
            or name in self._enums
            or name in self._class_layouts
        ):
            if name in self.functions or name in self.static_funcs:
                # a module function referenced as a value: funcref
                # (boxed into the dispatch table); static functions ride
                # as their PObj-ABI thunk
                fn = self.functions.get(name)
                if fn is not None:
                    return ("func:" + name, fn)
                thunk = self._static_thunks.get(name)
                if thunk is not None:
                    return ("func:" + name, thunk)
            raise NotImplementedError(
                f"'{name}' used as a value (call it or access a member)"
            )
        # a silent null here becomes a far-away runtime crash; fail now
        raise NameError(f"name '{name}' is not defined")

    def _cursor_slot(self, name: str):
        """The i64 slot backing a promoted scalar cursor (created once
        per scope in the entry block; seeded from the boxed list)."""
        slot_key = ("cursor", name)
        if slot_key in self._cursor_slots:
            return self._cursor_slots[slot_key]
        saved_block = self.current_builder.block
        builder = self.current_builder
        entry = self.current_function.entry_basic_block
        # the slot alloca sits with the other entry allocas; the one-time
        # seed sits at the END of the entry block (before its terminator)
        # - a seed emitted at the first *use* would re-run every loop
        # iteration and clobber the cursor with the boxed list's stale [0]
        builder.position_at_start(entry)
        slot = builder.alloca(ir.IntType(64), None, f'{name}_cur')
        builder.position_at_end(saved_block)
        if entry.is_terminated:
            builder.position_before(entry.terminator)
        else:
            builder.position_at_end(entry)
        boxed = builder.load(self.variables[name])
        out = builder.alloca(
            ir.IntType(64), None, "out"
        )
        builder.call(
            self.rawlist_get,
            [boxed, ir.const_(ir.IntType(64), 0),
             builder.bitcast(out, ir.PointerType(ir.IntType(8))),
             ir.const_(ir.IntType(64), 8)],
        )
        builder.store(builder.load(out), slot)
        builder.position_at_end(saved_block)
        self._cursor_slots[slot_key] = slot
        return slot

    def _char_alias_invalidate_before(self, stmt: Any):
        """Kill aliases an upcoming statement would invalidate: any
        call (conservative - the callee may write the parent), any
        write whose target names a parent string, any new char view
        creation (ch2 = s2[j]). Materializes affected aliases into
        their slots first, so later reads still see the old value.

        A compound statement (if/while/for/...) containing a call
        anywhere in its body also kills: a kill inside one branch would
        materialize the slot only on that path, leaving the other arms
        reading an unwritten slot. Killing before the branch dominates
        every arm."""
        if not self._char_aliases:
            return
        op = stmt[0] if isinstance(stmt, (list, tuple)) and stmt else None

        parent_names = set()
        for entry in self._char_aliases.values():
            parent_names.add(entry[0])

        def contains_call(cc_node):
            if isinstance(cc_node, (list, tuple)):
                if len(cc_node) >= 2 and cc_node[0] == "call":
                    return True
                cc_found = False
                for cc_child in cc_node[1:]:
                    if contains_call(cc_child):
                        cc_found = True
                return cc_found
            return False

        if op == "call" or (
            op in (
                "assign", "ann_assign", "aug_assign", "subscript_assign",
                "subscript_aug_assign", "delete",
            )
            and _targets_parent(stmt[1], parent_names)
        ) or (
            op in ("if", "while", "for", "c_for", "try", "with", "match")
            and contains_call(stmt)
        ):
            self._char_alias_kill_all()

    def _char_alias_kill_all(self):
        """Materialize every live alias into its named slot (copy) and
        clear the table - called on any statement that could invalidate
        the borrowed windows (writes to the parent string, any call,
        another char view creation shares nothing but stays simple)."""
        for name, __ftup in list( self._char_aliases.items() ): # re-load the parent slot HERE (dominates: this block runs # on every path; the cached creation-time load would sit in # a loop body block and violate dominance when the loop # runs zero times)
            str_name, _str_tv, index_node = __ftup
            str_tv = self._load_var(str_name)
            index = self.current_builder.load(index_node)
            view = self._emit_char_view(str_tv[1], index)
            coerced = self._coerce(view, RAWSTR)
            self._declare_var(name, RAWSTR)
            self._store_rawstr(name, coerced[1])
        self._char_aliases.clear()

    def _entry_alloca(self, ty: Any, name: str):
        """Allocate in the entry block. Every user-code slot goes through
        here: an alloca inside a loop is a dynamic one that grows the
        stack on each iteration (int(s) in a two-million-iteration loop
        overflowed it). tests/test_ir_invariants.py holds the rule."""
        saved_block = self.current_builder.block
        self.current_builder.position_at_start(
            self.current_function.entry_basic_block
        )
        slot = self.current_builder.alloca(ty, None, name)
        self.current_builder.position_at_end(saved_block)
        return slot

    def _inline_list_slot(self, obj, index, tag, message):
        """One inline element access to a typed list: normalise `index` (a
        negative index counts from the end), check BOTH bounds, and return
        (items as i64*, effective index). The builder continues in the
        `<tag>_ok` block. Inline rather than a runtime call so a loop
        around the access stays vectorizable. Every inline element read,
        write and read-modify-write goes through here: `l[i] += v` once
        gep'd the raw index, so `l[-1] += v` wrote in front of the array.
        tests/test_ir_invariants.py holds both rules."""
        builder = self.current_builder
        struct_ptr = builder.bitcast(
            obj, ir.PointerType(self.raw_list_struct_type)
        )
        length = builder.load(
            builder.gep(
                struct_ptr,
                [ir.const_(ir.IntType(32), 0), ir.const_(ir.IntType(32), 0)],
            )
        )
        items = builder.load(
            builder.gep(
                struct_ptr,
                [ir.const_(ir.IntType(32), 0), ir.const_(ir.IntType(32), 2)],
            )
        )
        is_negative = builder.icmp_signed("<", index, ir.const_(ir.IntType(64), 0))
        adjusted = builder.add(index, length)
        index_eff = builder.select(is_negative, adjusted, index)
        if self.checks:
            ok_block = self.current_function.append_basic_block(tag + "_ok")
            err_block = self.current_function.append_basic_block(tag + "_err")
            builder.cbranch(
                self._index_in_range(builder, index_eff, length),
                ok_block,
                err_block,
            )

            builder.position_at_end(err_block)
            msg = self._create_global_string_with_builder(message, builder)
            self._emit_panic(builder, msg)

            builder.position_at_end(ok_block)
        return builder.bitcast(items, ir.PointerType(ir.IntType(64))), index_eff

    def _store_rawstr(self, name: str, new_ptr: Any):
        """Drop the slot's previous buffer (Rust drop on overwrite), then
        store the new one. Ownership is exclusive, so freeing the old
        buffer is always safe; slots are null-initialized."""
        if name in self._borrowed_strs and name not in self._owned_strs:
            # the slot held a BORROWED buffer (a str parameter): the
            # caller owns it - no drop. new_ptr is always a fresh
            # buffer (concat output or an assignment-side copy), so
            # the slot is owned from here on.
            self._owned_strs.add(name)
            self.current_builder.store(new_ptr, self.variables[name])
            return
        old_ptr = self.current_builder.load(self.variables[name])
        self.current_builder.call(self.rawstr_free, [old_ptr])
        self.current_builder.store(new_ptr, self.variables[name])

    def _emit_local_rawstr_drops(self):
        """Rust scope-exit drop for a function's owned rawstr slots.

        Rawstr slots are always exclusively owned (name assignment,
        parameter passing and returns all copy), so freeing every
        slot this scope allocated itself is safe at each exit. Module
        globals are not among them - and a local that shadows a
        module-level str global is still a local (its buffer used to
        leak: the name was excluded because the module scope knew
        it)."""
        if self.current_function is None or self.current_function.name == "main":
            return
        for name, kind in list(self.var_kinds.items()):
            if (
                kind == RAWSTR
                and name in self._scope_local_vars
                and name in self.variables
                and (
                    name not in self._borrowed_strs
                    or name in self._owned_strs
                )
            ):
                self.current_builder.call(
                    self.rawstr_free,
                    [self.current_builder.load(self.variables[name])],
                )

    # statement ops whose returned TypedValue aliases slot storage -
    # their results must never be freed as temporaries
    _STORAGE_ALIASING_STMT_OPS = {
        "assign", "multi_assign", "ann_assign", "aug_assign",
        "tuple_assign",
        "subscript_assign", "subscript_aug_assign", "delete", "return",
        "for", "while", "if", "if_expr", "func_def", "class_def",
        "line", "break", "continue", "pass", "assert", "raise", "try",
        "with", "import", "from_import", "match",
    }

    def _convert_statement(self, stmt: Any):
        return self._convert_statement_scoped(stmt, False)

    def _convert_statement_scoped(self, stmt: Any, skip_func_defs: bool):
        """Convert one statement; a discarded rawstr expression result
        (e.g. shout("x") as a statement) is a temporary and is dropped
        like Rust's end-of-statement temporary drop. Assignment-family
        statements return values that alias slot storage - never freed,
        and neither is a result marked borrowed by _mark_borrowed_str
        (it points into a container: `d.setdefault(k, v)` as a bare
        statement once freed the dict's own buffer)."""
        # borrowed marks live for the statement that produced them: the
        # consuming assignment or the drop below happens in the same one
        self._borrowed_str_results.clear()
        self._char_alias_invalidate_before(stmt)
        result = self._convert_node_scoped(stmt, skip_func_defs)
        if (
            isinstance(result, tuple)
            and len(result) == 2
            and result[0] == RAWSTR
            and isinstance(stmt, (list, tuple))
            and stmt
            and stmt[0] not in self._STORAGE_ALIASING_STMT_OPS
            and result[1].name not in self._borrowed_str_results
        ):
            self.current_builder.call(self.rawstr_free, [result[1]])
        return result

    def _mark_borrowed_str(self, tv: Tuple[str, Any]) -> Tuple[str, Any]:
        """Tag a RAWSTR result that aliases a container's storage - the
        entry of a str-valued dict (d[k], d.get(k), d.setdefault(k, v)):
        the dict keeps owning the buffer. Every other RAWSTR expression
        result is a fresh temporary, which is what the rest of the
        converter assumes: a discarded one is freed, an assigned one is
        owned as is. A borrowed one must be neither - the assignment
        copies it instead of letting `x = d[k]; x += "!"` write into
        the dict, and the drop leaves it alone."""
        self._borrowed_str_results[tv[1].name] = True
        return tv

    # ================== arithmetic ==================

    def _unsupported_raw_method(self, raw_kind: str, method_name: str):
        """A method a typed container does not implement is a COMPILE
        error. History: the first fallback boxed the whole container and
        mutated the copy, silently discarding the mutation; the second
        emitted a run-time AttributeError - the program compiled, then
        died on the first execution of the statement. The receiver's
        static kind is known here, so the answer is known too."""
        raise NotImplementedError(
            f"method '{method_name}' is not supported on {raw_kind}")

    def _rawstr_method_call(
        self, obj_tv: Tuple[str, Any], method_name: str, args_node: list
    ) -> Optional[Tuple[str, Any]]:
        """Native rawstr methods (lexer-oriented, see docs/selfhosting.md).
        Returns None for methods that still go through the boxed fallback.
        The receiver may be a slot borrow (RAWSTR), a char view, or a
        boxed string - the latter two arrive as owned copies that this
        call frees (Rust end-of-statement temporary drop)."""
        if obj_tv[0] == BUF:
            # before _rawstr_operand: a buffer pointer IS the operand
            # (never a temp to free, never a view to materialize)
            s_ptr = obj_tv[1]
            # strbuf methods: the whole reason the type exists.
            # push appends in place (O(1) amortized) in ANY context -
            # local, field, or across functions; to_str snapshots the
            # content as an immutable str (value copy, buf keeps
            # growing). Everything else is a spelling of "go through
            # to_str()" and fails loudly.
            if method_name == "push" and len(args_node) == 1:
                data, length, arg_temp = self._rawstr_append_operand(
                    args_node[0]
                )
                # a strbuf always owns a private buffer, so the append's
                # answer is s_ptr itself (only a pooled single character
                # answers another block, and no strbuf slot holds one)
                self.current_builder.call(
                    self.rawstr_append, [s_ptr, data, length]
                )
                if arg_temp is not None:
                    self.current_builder.call(
                        self.rawstr_free, [arg_temp]
                    )
                return (OBJ, ir.const_(
                    ir.PointerType(self.pyobj.pyobj_type), None
                ))
            if method_name == "to_str" and not args_node:
                return (
                    RAWSTR,
                    self.current_builder.call(self.rawstr_copy, [s_ptr]),
                )
            raise NotImplementedError(
                f"strbuf has no method '{method_name}' "
                "(push/to_str only; convert with to_str() for str "
                "operations)"
            )
        s_ptr, temp = self._rawstr_operand(obj_tv)

        if method_name == "strip" and not args_node:
            return self._rawstr_finish(temp, 
                (RAWSTR, self.current_builder.call(self.rawstr_strip, [s_ptr]))
            )
        if method_name == "split":
            if not args_node:
                # whitespace runs, empty strings suppressed (Python)
                return self._rawstr_finish(temp, 
                    (
                        RAWLIST_S,
                        self.current_builder.call(self.rawstr_split_ws, [s_ptr]),
                    )
                )
            if len(args_node) == 1:
                data, length, sep_temp = self._rawstr_append_operand(args_node[0])
                result = self.current_builder.call(
                    self.rawstr_split_sep, [s_ptr, data, length]
                )
                if sep_temp is not None:
                    self.current_builder.call(self.rawstr_free, [sep_temp])
                return self._rawstr_finish(temp, (RAWLIST_S, result))
            return self._rawstr_finish(temp, None)
        if method_name in ("startswith", "endswith") and len(args_node) == 1:
            data, length, arg_temp = self._rawstr_append_operand(args_node[0])
            fn = (
                self.rawstr_starts_with
                if method_name == "startswith"
                else self.rawstr_ends_with
            )
            result = self.current_builder.call(fn, [s_ptr, data, length])
            if arg_temp is not None:
                self.current_builder.call(self.rawstr_free, [arg_temp])
            return self._rawstr_finish(temp, (I1, result))
        if method_name in ("find", "rfind", "index",
                           "startswith", "endswith") and 2 <= len(args_node) <= 3:
            # CPython's start/end arguments - s.find(sub, start[, end])
            # answers the ABSOLUTE code point index (the coordinate
            # system len(s)/s[i] share), so the byte window is computed
            # through rawutf8_cp_offset after CPython's clamping rules:
            # negatives count from the end, then clamp at 0; beyond-
            # length clamps at cp_len (the walk itself caps at byte_len)
            data, length, arg_temp = self._rawstr_append_operand(args_node[0])
            lo_byte, hi_byte, range_temps = self._emit_byte_range(
                args_node[1:], s_ptr
            )
            if method_name == "find":
                fn = self.rawstr_find_range
            elif method_name == "rfind":
                fn = self.rawstr_rfind_range
            elif method_name == "startswith":
                fn = self.rawstr_starts_range
            elif method_name == "endswith":
                fn = self.rawstr_ends_range
            else:
                fn = self.rawstr_find_range
            result = self.current_builder.call(
                fn, [s_ptr, data, length, lo_byte, hi_byte]
            )
            for rt in range_temps:
                if rt is not None:
                    self.current_builder.call(self.rawstr_free, [rt])
            if arg_temp is not None:
                self.current_builder.call(self.rawstr_free, [arg_temp])
            if method_name == "index":
                # a miss answers -1, which index rejects loudly
                self._panic_if(
                    self.current_builder.icmp_signed(
                        "<", result, ir.const_(ir.IntType(64), 0)
                    ),
                    "ValueError: substring not found",
                )
            if method_name in ("startswith", "endswith"):
                return self._rawstr_finish(temp, (I1, result))
            return self._rawstr_finish(temp, (I64, result))
        if method_name in ("isdigit", "isalpha", "isspace") and not args_node:
            fn = {
                "isdigit": self.rawstr_isdigit,
                "isalpha": self.rawstr_isalpha,
                "isspace": self.rawstr_isspace,
            }[method_name]
            return self._rawstr_finish(temp, (I1, self.current_builder.call(fn, [s_ptr])))
        if method_name == "replace" and len(args_node) == 2:
            old_data, old_length, old_temp = self._rawstr_append_operand(
                args_node[0]
            )
            new_data, new_length, new_temp = self._rawstr_append_operand(
                args_node[1]
            )
            result = self.current_builder.call(
                self.rawstr_replace,
                [s_ptr, old_data, old_length, new_data, new_length],
            )
            if old_temp is not None:
                self.current_builder.call(self.rawstr_free, [old_temp])
            if new_temp is not None:
                self.current_builder.call(self.rawstr_free, [new_temp])
            return self._rawstr_finish(temp, (RAWSTR, result))
        if method_name == "index" and len(args_node) == 1:
            # str.index(sub): the boxed str_find (the cp position); the
            # miss panics ValueError - the generic list_index dispatch's
            # element loop never matches a str receiver (the silent -1)
            arg_tv = self._convert_node(args_node[0])
            arg_py = self._box(arg_tv)
            recv_py = self._box((RAWSTR, s_ptr))
            found = self.current_builder.call(self.str_find, [recv_py, arg_py])
            idx = self._load_number_as_i64(self.current_builder, found)
            self._panic_if(
                self.current_builder.icmp_signed(
                    "<", idx, ir.const_(ir.IntType(64), 0)
                ),
                "ValueError: substring not found",
            )
            return self._rawstr_finish(temp, (I64, idx))
        if method_name == "count":
            # str.count(sub). Falls to the generic method map otherwise,
            # whose `count` is list_count - on a str receiver it read the
            # rawstr header as a list and segfaulted.
            if len(args_node) != 1:
                raise NotImplementedError(
                    "str.count() takes exactly one argument "
                    f"({len(args_node)} given)")
            data, length, arg_temp = self._rawstr_append_operand(args_node[0])
            result = self.current_builder.call(
                self.rawstr_count, [s_ptr, data, length]
            )
            if arg_temp is not None:
                self.current_builder.call(self.rawstr_free, [arg_temp])
            return self._rawstr_finish(temp, (I64, result))
        if method_name == "join" and len(args_node) == 1:
            # sep.join(parts): one allocation instead of n appends
            parts_tv = self._convert_node(args_node[0])
            if parts_tv[0] == RAWSTR:
                # CPython joins the characters of a str; the compiled
                # planes read it as a list (SIGSEGV) - refuse instead
                raise NotImplementedError(
                    "str.join() of a str is not supported (join a list "
                    "of str)")
            if parts_tv[0] == RAWLIST_S:
                joined = self.current_builder.call(
                    self.rawlist_str_join, [parts_tv[1], s_ptr]
                )
                # P9: a receiver that arrived as an obj->rawstr coercion
                # temp is owned by this statement - free it once the
                # join has copied the bytes (the separator dies with
                # the joined allocation)
                if s_ptr.name in self._owned_str_fresh:
                    self._owned_fresh_del(self._owned_str_fresh, s_ptr.name)
                    self.current_builder.call(self.rawstr_free, [s_ptr])
                return self._rawstr_finish(temp, (RAWSTR, joined))
        return self._rawstr_finish(temp, None)

    def _index_argument(self, node: Any, none_value: Any,
                        raw_ptr: Any) -> Tuple[Any, Any]:
        """An argument CPython reads by its slice-index rule - the start
        or end of a str search, a bound of a slice: None is `none_value`
        (0 for a start, the length for an end), an int or a bool is its
        value, anything else is CPython's `TypeError: slice indices must
        be integers or None or have an __index__ method`. A statically
        known non-index kind is refused here (the int coercion used to
        truncate a whole float silently: xs[1.0:2] answered xs[1:2]);
        a dynamic one is read by pyobj_index_arg at run time, the None
        literal included. Returns (i64 value, box): the box is the
        PObj* of a dynamic argument and None for everything else.
        `none_value is None` with a raw_ptr: the None value is that
        string's code point length (_open_bound), loaded only when the
        argument is dynamic."""
        b = self.current_builder
        tv = self._convert_node(node)
        self._refuse_non_index_kind(node, tv)
        if tv[0] == OBJ or tv[0] is None:
            box = self._box(tv)
            if none_value is None:
                none_value = self._open_bound(none_value, raw_ptr)
            # checked at run time (pyobj_index_arg): the plain unbox
            # read the payload of any box
            return b.call(self.pyobj_index_arg, [box, none_value]), box
        return self._coerce(tv, I64)[1], None

    def _refuse_non_index_kind(self, node: Any, tv: Any) -> None:
        """A statically known argument that is no slice index - a str
        constant or slot, a float, a typed list or dict - is refused with
        CPython's text. The int coercion used to truncate a whole float
        silently (`xs[1.0:2]` answered `xs[1:2]`, `xs[::1.0]` `xs[::1]`)
        and `s.find("a", "b")` answered -1."""
        const_str = self._is_str_const_node(node)
        if const_str or tv[0] in (RAWSTR, RAWCHAR_VIEW, BUF, F64) \
                or tv[0] in RAWLIST_KINDS or tv[0] in RAWDICT_KINDS:
            raise TypeError(
                "slice indices must be integers or None or have an "
                "__index__ method")

    def _step_is_one(self, step_node: Any) -> bool:
        """True iff a slice's step is the step 1 by its node alone:
        omitted, the None literal (CPython reads None as the step 1 -
        `xs[::None]` is `xs[::1]`) or the int literal 1 (the bool True
        is that int). Only an int: `1.0 == 1` in Python, and a float
        step is CPython's TypeError."""
        return (
            step_node is None
            or self._is_none_node(step_node)
            or (
                isinstance(step_node, (list, tuple))
                and len(step_node) >= 2
                and step_node[0] == "const"
                and (
                    step_node[1] is True
                    or (
                        isinstance(step_node[1], int)
                        and not isinstance(step_node[1], bool)
                        and step_node[1] == 1
                    )
                )
            )
        )

    def _slice_step(self, step_node: Any) -> Any:
        """The i64 step of a slice. None is the step 1, as in CPython -
        the literal (`xs[::None]` is `xs[::1]`) and a None box read at
        run time alike: a dynamic step is an index argument whose None
        value is 1 (_index_argument -> pyobj_index_arg). A statically
        known non-index kind is refused there (`xs[::1.0]` used to
        answer `xs[::1]`)."""
        if self._step_is_one(step_node):
            return ir.const_(ir.IntType(64), 1)
        return self._index_argument(
            step_node, ir.const_(ir.IntType(64), 1), None
        )[0]

    def _slice_bound(self, bound_node: Any, open_value: Any,
                     open_flag: Any, raw_ptr: Any) -> Tuple[Any, Any]:
        """(i64 value, i1 given) for the lower or the upper bound of a
        slice. CPython reads None as "this end is open" - the literal
        (`xs[None:2]` is `xs[:2]`) and a None box read at run time
        (`xs[n::-1]` starts at the last element) alike. The value an
        open end takes depends on the step's sign, so the boxed slice
        helpers take the flags and resolve it themselves: open_value and
        open_flag are what an omitted bound passes (a const 0 and a
        false flag). rawstr_slice takes no flag: the open lower bound is
        the const 0 passed in and the open upper one the string's code
        point length - `open_value is None` with a raw_ptr asks for it,
        loaded only when used (a slice with two int bounds emits no
        length load). An int bound is the plain value, as before; a
        typed float bound is refused (_index_argument). The int coercion
        that used to read the bounds refused None itself: `TypeError:
        expected an int value`."""
        b = self.current_builder
        if bound_node is None or self._is_none_node(bound_node):
            return self._open_bound(open_value, raw_ptr), open_flag
        value, box = self._index_argument(bound_node, open_value, raw_ptr)
        if box is None:
            return value, ir.const_(ir.IntType(1), True)
        return value, b.icmp_signed(
            "!=", box, ir.const_(ir.PointerType(self.pyobj.pyobj_type), None)
        )

    def _open_bound(self, open_value: Any, raw_ptr: Any) -> Any:
        """The value of an open slice bound: the one given, or - asked
        for by a None with a rawstr pointer - that string's length in
        code points (the upper bound `s[1:None]` of rawstr_slice)."""
        if open_value is not None:
            return open_value
        s_struct = self.current_builder.bitcast(
            raw_ptr, ir.PointerType(self.rawstr_struct_type)
        )
        return _rawstr_load_cp(self.current_builder, s_struct)

    def _clamp_cp_byte(self, node: Any, s_struct: Any, data: Any,
                       cplen: Any, none_cp: Any) -> Any:
        """One start/end argument -> a byte offset. Negatives count
        from the end then clamp at 0; beyond-length clamps at cp_len
        (rawutf8_cp_offset's walk caps at byte_len); None is `none_cp`
        (0 for a start, cp_len for an end). A method, not a nested
        def: the flat twin rejects closure captures."""
        b = self.current_builder
        v, _ = self._index_argument(node, none_cp, None)
        neg = b.icmp_signed("<", v, ir.const_(ir.IntType(64), 0))
        v = b.select(neg, b.add(v, cplen), v)
        v = b.select(
            b.icmp_signed("<", v, ir.const_(ir.IntType(64), 0)),
            ir.const_(ir.IntType(64), 0),
            v,
        )
        # cap at cp_len BEFORE the walk: rawutf8_cp_offset's contract is
        # "callers clamp cp_index" and a beyond-length start (find with
        # start=9 on an 8-cp string) walked past the buffer - the ASan
        # gate caught it on the multibyte pin the day it landed
        v = b.select(
            b.icmp_signed(">", v, cplen),
            cplen,
            v,
        )
        return b.call(self.rawutf8_cp_offset, [data, v])

    def _emit_byte_range(self, args: list, s_ptr: Any):
        """(lo_byte, hi_byte, temps) for CPython's start/end arguments.
        With no end argument hi is the string's byte length."""
        b = self.current_builder
        s_struct = b.bitcast(s_ptr, ir.PointerType(self.rawstr_struct_type))
        blen = _rawstr_load_len(b, s_struct)
        cplen = b.load(
            b.gep(
                s_struct,
                [ir.const_(ir.IntType(32), 0), ir.const_(ir.IntType(32), 3)],
            )
        )
        data = _rawstr_load_data(b, s_struct)
        lo = self._clamp_cp_byte(
            args[0], s_struct, data, cplen, ir.const_(ir.IntType(64), 0))
        hi = (
            self._clamp_cp_byte(args[1], s_struct, data, cplen, cplen)
            if len(args) > 1
            else blen
        )
        return lo, hi, []

    def _rawstr_stack_view(self, data_ptr: Any, byte_len: Any):
        """A stack rawstr struct pointing at borrowed bytes - heap-free
        for dict key operations (the dict only reads, or copies on
        insert). Allocated in the entry block so loops reuse the slot."""
        view = self._entry_alloca(self.rawstr_struct_type, "str_view")
        for field_index, field_value in (
            (0, byte_len),
            (1, byte_len),
            (3, byte_len),  # cp_len unused by dict ops; keep it sane
        ):
            self.current_builder.store(
                field_value,
                self.current_builder.gep(
                    view,
                    [
                        ir.const_(ir.IntType(32), 0),
                        ir.const_(ir.IntType(32), field_index),
                    ],
                ),
            )
        self.current_builder.store(
            data_ptr,
            self.current_builder.gep(
                view,
                [ir.const_(ir.IntType(32), 0), ir.const_(ir.IntType(32), 2)],
            ),
        )
        return self.current_builder.bitcast(view, ir.PointerType(ir.IntType(8)))

    def _rawstr_key_view_node(self, key_node: Any):
        """(ptr, temp) for a str-dict key position. A slice with
        explicit bounds becomes a view of the parent's bytes (no
        allocation); a boxed str is viewed through its PyObject buffer
        (no conversion); a rawstr is borrowed; anything else coerces
        (pystr_to_rawstr) and is freed by the caller."""
        # d[s[lo:hi]]: view into a rawstr variable s, never materializing
        # the slice (gated on a RAWSTR name so compound bases like
        # d[mk(True)[0:2]] evaluate once and never leak call temps)
        if (
            isinstance(key_node, list)
            and len(key_node) >= 3
            and key_node[0] == "subscript"
            and isinstance(key_node[1], list)
            and len(key_node[1]) >= 2
            and key_node[1][0] == "name"
            and self.var_kinds.get(key_node[1][1]) == RAWSTR
            and isinstance(key_node[2], list)
            and len(key_node[2]) >= 4
            and key_node[2][0] == "slice"
            and key_node[2][1] is not None
            and key_node[2][2] is not None
            and self._step_is_one(key_node[2][3])
        ):
            base_tv = self._convert_node(key_node[1])
            if base_tv[0] == RAWSTR:
                # None is an open end here too (_slice_bound); the open
                # upper one is the string's own code point length
                lo, _ = self._slice_bound(
                    key_node[2][1], ir.const_(ir.IntType(64), 0), None, None)
                hi, _ = self._slice_bound(
                    key_node[2][2], None, None, base_tv[1])
                parts = self.current_builder.call(
                    self.rawstr_slice_parts, [base_tv[1], lo, hi]
                )
                data = self.current_builder.extract_value(parts, 0)
                length = self.current_builder.extract_value(parts, 1)
                return self._rawstr_stack_view(data, length), None

        return self._rawstr_key_view_tv(self._convert_node(key_node))

    def _rawstr_key_view_tv(self, key_tv):
        """(ptr, temp) view/borrow for an already-evaluated key value."""
        if key_tv[0] == RAWSTR:
            return key_tv[1], None
        if key_tv[0] == OBJ:
            # view the boxed string's buffer in place; tag-checked so a
            # non-str key fails with the same TypeError as a conversion
            obj = key_tv[1]
            tag = self.current_builder.load(
                self.current_builder.gep(
                    obj, [ir.const_(ir.IntType(32), 0),
                          ir.const_(ir.IntType(32), 0)]
                )
            )
            is_str = self.current_builder.icmp_signed(
                "==", tag, ir.const_(ir.IntType(32), 2)
            )
            func = self.current_builder.function
            ok_block = func.append_basic_block("key_str_ok")
            err_block = func.append_basic_block("key_str_err")
            self.current_builder.cbranch(is_str, ok_block, err_block)

            self.current_builder.position_at_end(err_block)
            msg = self._create_global_string_with_builder(
                "TypeError: expected str key", self.current_builder
            )
            self._emit_panic(self.current_builder, msg)

            self.current_builder.position_at_end(ok_block)
            str_struct = self.current_builder.bitcast(
                self.current_builder.load(
                    self.current_builder.gep(
                        obj, [ir.const_(ir.IntType(32), 0),
                              ir.const_(ir.IntType(32), 1)]
                    )
                ),
                ir.PointerType(self.pyobj.string_type),
            )
            chars = self.current_builder.load(
                self.current_builder.gep(
                    str_struct, [ir.const_(ir.IntType(32), 0),
                                 ir.const_(ir.IntType(32), 1)]
                )
            )
            box_len = self.current_builder.load(
                self.current_builder.gep(
                    str_struct, [ir.const_(ir.IntType(32), 0),
                                 ir.const_(ir.IntType(32), 0)]
                )
            )
            wide_len = self.current_builder.sext(box_len, ir.IntType(64))
            return self._rawstr_stack_view(chars, wide_len), None
        coerced = self._coerce(key_tv, RAWSTR)
        return coerced[1], coerced[1]

    def _is_str_const_node(self, node: Any) -> bool:
        """True iff the IR node is a string constant: a str box by
        construction wherever it is boxed."""
        return (
            isinstance(node, (list, tuple))
            and len(node) >= 2
            and node[0] == "const"
            and isinstance(node[1], str)
        )

    def _none_key_branch(self, key_node: Any, key_tv: Tuple[str, Any],
                         on_none: Any):
        """A None key reaches a typed dict's operation only as a dynamic
        box (a null pointer): emit `key == null ? dk_none : dk_have`,
        position at dk_have and answer (dk_none, dk_have). None when the
        key cannot be the None box - on_none is None (the operation has
        no None answer of its own), the key has a typed kind, or the
        node is a string constant (a str box by construction). The null
        test comes BEFORE the key's tag word is read:
        _rawstr_key_view_tv trapped on a null box (d.pop(n) with n = None
        died on a signal)."""
        if on_none is None:
            return None
        if not (key_tv[0] == OBJ or key_tv[0] is None):
            return None
        if self._is_str_const_node(key_node):
            return None
        b = self.current_builder
        func = self.current_function
        have_blk = func.append_basic_block("dk_have")
        none_blk = func.append_basic_block("dk_none")
        b.cbranch(
            b.icmp_signed("==", key_tv[1], self._pyobj_null),
            none_blk, have_blk,
        )
        b.position_at_end(have_blk)
        return (none_blk, have_blk)

    def _none_key_answer(self, branch: Any, on_none: Any, result: Any,
                         tail_args: tuple, insert_msg: str) -> Any:
        """Close a typed-dict key operation over the None-key branch of
        _none_key_branch (the builder sits after the call). on_none says
        what a None key means for the operation, as CPython decides it:
        "raise" - the key must be present: KeyError: None; "insert" -
        the operation would store the key, which a typed dict cannot:
        the refusal is insert_msg, the one a key of the wrong kind gets;
        ("answer", value) - an absent key answers `value` (the
        operation's own default)."""
        if branch is None:
            return result
        none_blk, _have_blk = branch
        b = self.current_builder
        merge = self.current_function.append_basic_block("dk_merge")
        have_end = b.block
        b.branch(merge)
        b.position_at_end(none_blk)
        answers = isinstance(on_none, tuple)
        if answers:
            # ("answer", value): the None key is an absent key
            b.branch(merge)
        elif on_none == "raise":
            msg = self._create_global_string_with_builder("KeyError: None", b)
            self._emit_panic(b, msg)
        else:
            msg = self._create_global_string_with_builder(insert_msg, b)
            self._emit_panic(b, msg)
        b.position_at_end(merge)
        if answers:
            phi = b.phi(result.type)
            phi.add_incoming(result, have_end)
            phi.add_incoming(on_none[1], none_blk)
            return phi
        return result

    def _rawdict_key_call(
        self,
        kind: str,
        dict_ptr: Any,
        key_node: Any,
        int_fn: Any,
        str_fn: Any,
        tail_args: tuple,
        on_none: Any,
    ):
        """Call a rawdict key operation; a coerced key temporary is
        freed right after the call. on_none: what a None key means for
        the operation (_none_key_answer)."""
        if kind in RAWDICT_STR_KINDS and self._is_bounded_str_slice(key_node):
            # d[s[lo:hi]]: a view of the base's bytes - a str, never None
            key, temp = self._rawstr_key_view_node(key_node)
            result = self.current_builder.call(
                _rawdict_call_fn(kind, int_fn, str_fn),
                [dict_ptr, key] + list(tail_args),
            )
            if temp is not None:
                self.current_builder.call(self.rawstr_free, [temp])
            return result
        return self._rawdict_key_call_tv(
            kind, dict_ptr, key_node, self._convert_node(key_node),
            int_fn, str_fn, tail_args, on_none,
        )

    def _rawdict_key_call_tv(
        self,
        kind: str,
        dict_ptr: Any,
        key_node: Any,
        key_tv: Tuple[str, Any],
        int_fn: Any,
        str_fn: Any,
        tail_args: tuple,
        on_none: Any,
    ):
        """Like _rawdict_key_call but for an already-evaluated key
        (the caller converted it to share with sibling branches)."""
        # a statically known list, dict or set is no key of a typed
        # dict: CPython's TypeError, refused before the operation's own
        # tag check can say "expected str key"
        self._refuse_unhashable_item(kind, key_node, key_tv)
        branch = self._none_key_branch(key_node, key_tv, on_none)
        if kind in RAWDICT_STR_KINDS:
            key, temp = self._rawstr_key_view_tv(key_tv)
            insert_msg = "TypeError: expected str key"
        else:
            key = self._coerce(key_tv, I64)[1]
            temp = None
            insert_msg = "TypeError: expected an int value"
        result = self.current_builder.call(
            _rawdict_call_fn(kind, int_fn, str_fn),
            [dict_ptr, key] + list(tail_args),
        )
        if temp is not None:
            self.current_builder.call(self.rawstr_free, [temp])
        return self._none_key_answer(
            branch, on_none, result, tail_args, insert_msg
        )

    def _is_bounded_str_slice(self, item_node: Any) -> bool:
        """`s[lo:hi]` (a step that is the step 1, _step_is_one) on a
        str-typed name: a key that can be a view of the base's bytes
        instead of a slice."""
        if not (
            isinstance(item_node, list)
            and len(item_node) >= 3
            and item_node[0] == "subscript"
            and isinstance(item_node[1], list)
            and len(item_node[1]) >= 2
            and item_node[1][0] == "name"
            and self.var_kinds.get(item_node[1][1]) == RAWSTR
            and isinstance(item_node[2], list)
            and len(item_node[2]) >= 4
            and item_node[2][0] == "slice"
            and item_node[2][1] is not None
            and item_node[2][2] is not None
            and self._step_is_one(item_node[2][3])
        ):
            return False
        return True

    def _is_none_node(self, node: Any) -> bool:
        """True iff the IR node is the None literal (`const None`).
        Checking the IR node (rather than an LLVM null constant) keeps
        dead null placeholders such as `_emit_dyn_attr_read` from
        masquerading as a literal None operand."""
        return (
            node is not None
            and isinstance(node, (list, tuple))
            and len(node) >= 2
            and node[0] == "const"
            and node[1] is None
        )

    def _refuse_none_node(self, node: Any, message: str) -> None:
        if self._is_none_node(node):
            raise TypeError(message)

    def _refuse_float_key(self, obj_tv: Tuple[str, Any], key_tv: Tuple[str, Any]) -> None:
        """A float is never an index: CPython raises for xs[1.0] even
        where the value is whole. The int coercion of a typed str / list
        subscript took a whole float silently (s[1.0] answered 'b', the
        typed list its second element). A typed dict keeps float keys; a
        dynamic receiver is checked by pyobj_subscript_key at run time."""
        if key_tv[0] != F64:
            return
        if obj_tv[0] == RAWSTR:
            raise TypeError("string indices must be integers, not 'float'")
        if obj_tv[0] in RAWLIST_KINDS:
            raise TypeError(
                "list indices must be integers or slices, not float"
            )

    def _refuse_none_str_key(self, kind: Any, key_node: Any) -> None:
        """The None literal for a str-keyed typed dict: a str key is a
        str slot, so the None-cannot-be-used-as-str rule applies at
        compile time (the rawdict str-key path trapped on the null)."""
        if kind not in RAWDICT_STR_KINDS:
            return
        if self._is_none_node(key_node):
            raise TypeError("None cannot be used as str")

    def _unhashable_literal(self, node: Any) -> Optional[str]:
        """'list' / 'dict' / 'set' when the IR node is a literal or a
        comprehension of an unhashable container (a tuple literal is
        hashable: its elements are checked at run time)."""
        if (
            not isinstance(node, list)
            or len(node) < 1
            or not isinstance(node[0], str)
        ):
            return None
        for tag, name in (
            ("list", "list"), ("dict", "dict"), ("set", "set"),
            ("list_comp", "list"), ("dict_comp", "dict"),
            ("set_comp", "set"),
        ):
            if node[0] == tag:
                return name
        return None

    def _refuse_unhashable_item(
        self, container_kind: str, item_node: Any, item_tv: Any,
    ) -> None:
        """A statically known list, dict or set as a key of a typed dict
        - the needle of a membership test, the key of any typed-dict
        operation (_rawdict_key_call_tv): a literal, a comprehension, or
        a value of a raw list / dict kind. CPython raises TypeError
        before it looks anything up. The rawdict probes answered a
        constant False here (and `not in` a constant True); the
        operations' tag check said "expected str key". The run-time
        half of this rule is pyobj_hash_key, the first instruction of
        dict_find_probe: a dynamic needle against a dynamic dict. A list
        or a str container compares by equality and takes any needle."""
        if container_kind not in RAWDICT_KINDS or item_tv is None:
            return
        name = self._unhashable_literal(item_node)
        if name is None and item_tv[0] in RAWLIST_KINDS:
            name = "list"
        if name is None and item_tv[0] in RAWDICT_KINDS:
            name = "dict"
        if name is not None:
            raise TypeError("unhashable type: '" + name + "'")

    def _typed_contains(self, op: str, item_node: Any, container_node: Any):
        """item in container: native scans for raw containers, boxed
        pyobj_contains for everything else. Result is always i1.

        CPython's order: the item first, then the container - a side
        effect in either runs in that order. Both are evaluated before
        the answer is decided, so a cross-type item answers False the
        way CPython does (`1.5 in xs` on a list[int], `1 in names` on a
        list[str], `None in d`) where the element kind's unboxing died
        on a TypeError, or the key view on a null dereference."""
        item_tv = None
        view = None
        view_temp = None
        if (
            isinstance(container_node, list)
            and len(container_node) >= 2
            and container_node[0] == "name"
            and self.var_kinds.get(container_node[1]) in RAWDICT_STR_KINDS
            and self._is_bounded_str_slice(item_node)
        ):
            # d[s[lo:hi]]: the key is a view of the base's bytes (no
            # allocation, see _rawstr_key_view_node) - the item, so it
            # is evaluated first
            view, view_temp = self._rawstr_key_view_node(item_node)
        else:
            item_tv = self._convert_node(item_node)
        container_tv = self._convert_node(container_node)
        # the item is evaluated first, as in CPython - then `in` on the
        # None literal is a TypeError (pyobj_contains read the null box)
        self._refuse_none_node(
            container_node, "argument of type 'NoneType' is not iterable"
        )
        # a list or a dict is no key of a typed dict (the dynamic dict
        # checks the same rule inside dict_find_probe)
        self._refuse_unhashable_item(container_tv[0], item_node, item_tv)
        # the run-time half of that rule for a typed dict: a dynamic
        # needle is validated by pyobj_hash_key, unless its node is a
        # string constant (a str box by construction)
        hashable = not self._is_str_const_node(item_node)
        if view is not None and container_tv[0] not in RAWDICT_STR_KINDS:
            raise NotImplementedError(
                "slice key on kind '" + str(container_tv[0]) + "'"
            )
        if view is not None:
            result = self.current_builder.call(
                self.rawdict_str_has, [container_tv[1], view]
            )
            if view_temp is not None:
                self.current_builder.call(self.rawstr_free, [view_temp])
        elif container_tv[0] == RAWSTR:
            # a str container keeps its TypeError for a non-str needle
            needle_ptr, needle_temp = self._rawstr_operand(item_tv)
            result = self.current_builder.call(
                self.rawstr_contains, [container_tv[1], needle_ptr]
            )
            if needle_temp is not None:
                self.current_builder.call(self.rawstr_free, [needle_temp])
        elif container_tv[0] in RAWDICT_STR_KINDS:
            result = self._contains_str_slot(
                container_tv[1], item_tv, self.rawdict_str_has, True,
                hashable,
            )
        elif container_tv[0] in RAWDICT_KINDS:
            result = self._contains_int_slot(
                container_tv[1], item_tv, self.rawdict_has, hashable
            )
        elif container_tv[0] == RAWLIST_S:
            result = self._contains_str_slot(
                container_tv[1], item_tv, self.rawlist_str_contains, False,
                False,
            )
        elif (
            container_tv[0] in RAWLIST_KINDS
            and RAWLIST_KINDS[container_tv[0]] in (I64, F64)
        ):
            if RAWLIST_KINDS[container_tv[0]] == F64:
                result = self._contains_float_slot(
                    container_tv[1], item_tv, self.rawlist_contains_bits
                )
            else:
                result = self._contains_int_slot(
                    container_tv[1], item_tv, self.rawlist_contains_bits,
                    False,
                )
        elif container_tv[0] in RAWLIST_KINDS:
            elem_kind = RAWLIST_KINDS[container_tv[0]]
            elem = self._coerce(item_tv, elem_kind)
            elem_bits = elem[1]
            if elem_kind == F64:
                # bit-compare: a same-payload NaN matches (CPython's
                # identity shortcut agrees); distinct NaNs compare equal
                # here where CPython would say False
                elem_bits = self.current_builder.bitcast(
                    elem[1], ir.IntType(64)
                )
            result = self.current_builder.call(
                self.rawlist_contains_bits, [container_tv[1], elem_bits]
            )
        else:
            container = self._box(container_tv)
            item = self._box(item_tv)
            result = self.current_builder.call(
                self.pyobj_contains, [container, item]
            )
        if op == "not in":
            result = self.current_builder.not_(result)
        return (I1, result)

    def _contains_str_slot(
        self, ptr: Any, item_tv: Tuple[str, Any], probe_fn: Any, as_view: bool,
        hashable: bool,
    ) -> Any:
        """i1: a str item against a str-keyed raw dict (as_view: a view
        of the box's bytes) or a list[str] (an unboxed copy, freed
        after the probe). A str slot or char view is borrowed (a
        materialized one is a temporary, freed after the probe); a
        dynamic item answers False unless it is a str box; any other
        static kind is False, as CPython's `1 in ["a"]`. hashable: the
        container is a dict, so a dynamic item is looked up by hash
        (see _contains_obj_str)."""
        kind = item_tv[0]
        if kind == OBJ or kind is None:
            return self._contains_obj_str(
                ptr, item_tv[1], probe_fn, as_view, hashable
            )
        if kind == BUF:
            # a strbuf crosses the way it always did (or is refused)
            needle = self._coerce(item_tv, RAWSTR)[1]
            needle_temp = None
        elif kind == RAWSTR or kind == RAWCHAR_VIEW:
            needle, needle_temp = self._rawstr_operand(item_tv)
        else:
            return ir.const_(ir.IntType(1), 0)
        result = self.current_builder.call(probe_fn, [ptr, needle])
        if needle_temp is not None:
            self.current_builder.call(self.rawstr_free, [needle_temp])
        return result

    def _pystr_stack_view(self, obj: Any) -> Any:
        """A stack view of a str box's bytes - the pyobj key view of
        _rawstr_key_view_tv without its tag check (the caller made
        it, and answers False instead of a TypeError)."""
        b = self.current_builder
        i32 = ir.IntType(32)
        str_struct = b.bitcast(
            b.load(b.gep(obj, [ir.const_(i32, 0), ir.const_(i32, 1)])),
            ir.PointerType(self.pyobj.string_type),
        )
        chars = b.load(
            b.gep(str_struct, [ir.const_(i32, 0), ir.const_(i32, 1)])
        )
        box_len = b.load(
            b.gep(str_struct, [ir.const_(i32, 0), ir.const_(i32, 0)])
        )
        wide_len = b.sext(box_len, ir.IntType(64))
        return self._rawstr_stack_view(chars, wide_len)

    def _contains_obj_str(
        self, ptr: Any, obj: Any, probe_fn: Any, as_view: bool, hashable: bool
    ) -> Any:
        """i1: a dynamic item against a str-keyed raw dict or a
        list[str]. Null (None) and any non-str tag answer False - the
        key view dereferenced the null, the unboxing died on a
        TypeError. hashable: the container is a dict, whose needle must
        be hashable - pyobj_hash_key is CPython's `TypeError:
        unhashable type: 'list'` where a list, dict or set box answered
        False (and `not in` True)."""
        b = self.current_builder
        func = self.current_function
        pred = b.block
        nn_block = func.append_basic_block("mbr_nn")
        str_block = func.append_basic_block("mbr_str")
        merge_block = func.append_basic_block("mbr_merge")
        i32 = ir.IntType(32)
        zero32 = ir.const_(i32, 0)
        null_obj = ir.const_(ir.PointerType(self.pyobj.pyobj_type), None)
        b.cbranch(b.icmp_signed("!=", obj, null_obj), nn_block, merge_block)

        b.position_at_end(nn_block)
        if hashable:
            b.call(self.pyobj_hash_key, [obj])
        tag = b.load(b.gep(obj, [zero32, zero32]))
        is_str = b.icmp_signed("==", tag, ir.const_(i32, 2))
        b.cbranch(is_str, str_block, merge_block)

        b.position_at_end(str_block)
        if as_view:
            hit = b.call(probe_fn, [ptr, self._pystr_stack_view(obj)])
        else:
            needle = b.call(self.pystr_to_rawstr, [obj])
            hit = b.call(probe_fn, [ptr, needle])
            b.call(self.rawstr_free, [needle])
        b.branch(merge_block)

        b.position_at_end(merge_block)
        false = ir.const_(ir.IntType(1), 0)
        result = b.phi(ir.IntType(1))
        result.add_incoming(false, pred)
        result.add_incoming(false, nn_block)
        result.add_incoming(hit, str_block)
        return result

    def _contains_float_exact(
        self, ptr: Any, value: Any, probe_fn: Any, trunc_block: Any,
        probe_block: Any, merge_block: Any, extra: list,
    ) -> Any:
        """The float half of an int-domain membership probe, emitted
        into the CURRENT block: a double that is a finite exact i64
        probes (`1.0 in [1, 2]`), anything else is False (`1.5`, NaN,
        1e30) - fptosi is poison for those, so it only runs behind the
        range check. The three blocks are the caller's (created with
        the rest of that probe's blocks); `extra` adds (value, block)
        entries to the merge phi for the paths reaching it from
        elsewhere. Leaves the builder in the merge block."""
        b = self.current_builder
        f64 = ir.DoubleType()
        pred = b.block
        not_nan = b.fcmp_ordered("==", value, value)
        in_range = b.and_(
            b.fcmp_ordered(
                ">=", value, ir.const_(f64, -9223372036854775808.0)
            ),
            b.fcmp_ordered(
                "<", value, ir.const_(f64, 9223372036854775808.0)
            ),
        )
        fits = b.and_(not_nan, in_range)
        b.cbranch(fits, trunc_block, merge_block)

        b.position_at_end(trunc_block)
        as_int = b.fptosi(value, ir.IntType(64))
        exact = b.fcmp_ordered("==", b.sitofp(as_int, f64), value)
        b.cbranch(exact, probe_block, merge_block)

        b.position_at_end(probe_block)
        hit = b.call(probe_fn, [ptr, as_int])
        b.branch(merge_block)

        b.position_at_end(merge_block)
        false = ir.const_(ir.IntType(1), 0)
        result = b.phi(ir.IntType(1))
        result.add_incoming(false, pred)
        result.add_incoming(false, trunc_block)
        result.add_incoming(hit, probe_block)
        for entry in extra:
            result.add_incoming(entry[0], entry[1])
        return result

    def _contains_obj_int(
        self, ptr: Any, obj: Any, probe_fn: Any, hashable: bool
    ) -> Any:
        """i1: a dynamic item against an int-element raw list or an
        int-keyed raw dict, by its tag: int and bool (0, 3) probe as
        i64, float (1) probes when it is an exact int, anything else -
        a null (None) included - is False. The unboxings only run
        behind their own tag check (they answer a TypeError). hashable:
        the container is a dict, whose needle must be hashable
        (pyobj_hash_key, as _contains_obj_str)."""
        b = self.current_builder
        func = self.current_function
        pred = b.block
        nn_block = func.append_basic_block("mbr_nn")
        int_block = func.append_basic_block("mbr_int")
        fchk_block = func.append_basic_block("mbr_fchk")
        flt_block = func.append_basic_block("mbr_flt")
        trunc_block = func.append_basic_block("mbr_trunc")
        probe_block = func.append_basic_block("mbr_probe")
        merge_block = func.append_basic_block("mbr_merge")
        i32 = ir.IntType(32)
        zero32 = ir.const_(i32, 0)
        null_obj = ir.const_(ir.PointerType(self.pyobj.pyobj_type), None)
        b.cbranch(b.icmp_signed("!=", obj, null_obj), nn_block, merge_block)

        b.position_at_end(nn_block)
        if hashable:
            b.call(self.pyobj_hash_key, [obj])
        tag = b.load(b.gep(obj, [zero32, zero32]))
        intish = b.or_(
            b.icmp_signed("==", tag, ir.const_(i32, 0)),
            b.icmp_signed("==", tag, ir.const_(i32, 3)),
        )
        b.cbranch(intish, int_block, fchk_block)

        b.position_at_end(int_block)
        item_int = b.call(self.unbox_int, [obj])
        int_hit = b.call(probe_fn, [ptr, item_int])
        b.branch(merge_block)

        b.position_at_end(fchk_block)
        is_float = b.icmp_signed("==", tag, ir.const_(i32, 1))
        b.cbranch(is_float, flt_block, merge_block)

        b.position_at_end(flt_block)
        false = ir.const_(ir.IntType(1), 0)
        value = b.call(self.unbox_float, [obj])
        return self._contains_float_exact(
            ptr, value, probe_fn, trunc_block, probe_block, merge_block,
            [(false, pred), (int_hit, int_block), (false, fchk_block)],
        )

    def _contains_int_slot(
        self, ptr: Any, item_tv: Tuple[str, Any], probe_fn: Any, hashable: bool
    ) -> Any:
        """i1: the item against an int-element raw list or an int-keyed
        raw dict. An int or bool probes as i64, a float probes when it
        is an exact int, a dynamic item by its tag, any other static
        kind (a str, a container, an instance) is False - CPython's
        `"a" in [1, 2]`; it used to be a coercion error, and a float
        a TypeError or an OverflowError. hashable: the container is a
        dict (see _contains_obj_int)."""
        kind = item_tv[0]
        if kind == I64 or kind == I1:
            return self.current_builder.call(
                probe_fn, [ptr, self._coerce(item_tv, I64)[1]]
            )
        if kind == F64:
            func = self.current_function
            trunc_block = func.append_basic_block("mbr_trunc")
            probe_block = func.append_basic_block("mbr_probe")
            merge_block = func.append_basic_block("mbr_merge")
            return self._contains_float_exact(
                ptr, item_tv[1], probe_fn, trunc_block, probe_block,
                merge_block, [],
            )
        if kind == OBJ or kind is None:
            return self._contains_obj_int(ptr, item_tv[1], probe_fn, hashable)
        return ir.const_(ir.IntType(1), 0)

    def _contains_float_slot(
        self, ptr: Any, item_tv: Tuple[str, Any], probe_fn: Any
    ) -> Any:
        """i1: the item against a list[float] (bit-compare: a
        same-payload NaN matches, CPython's identity shortcut agrees).
        An int, a bool or a float probes as a double, a dynamic item
        by its tag (int and bool convert, the unboxing does it), any
        other static kind is False."""
        kind = item_tv[0]
        if kind == I64 or kind == I1 or kind == F64:
            elem = self._coerce(item_tv, F64)
            return self.current_builder.call(
                probe_fn,
                [ptr, self.current_builder.bitcast(elem[1], ir.IntType(64))],
            )
        if kind != OBJ and kind is not None:
            return ir.const_(ir.IntType(1), 0)
        b = self.current_builder
        func = self.current_function
        pred = b.block
        nn_block = func.append_basic_block("mbr_nn")
        num_block = func.append_basic_block("mbr_num")
        merge_block = func.append_basic_block("mbr_merge")
        i32 = ir.IntType(32)
        obj = item_tv[1]
        null_obj = ir.const_(ir.PointerType(self.pyobj.pyobj_type), None)
        b.cbranch(b.icmp_signed("!=", obj, null_obj), nn_block, merge_block)

        b.position_at_end(nn_block)
        tag = b.load(b.gep(obj, [ir.const_(i32, 0), ir.const_(i32, 0)]))
        is_num = b.or_(
            b.icmp_signed("==", tag, ir.const_(i32, 1)),
            b.or_(
                b.icmp_signed("==", tag, ir.const_(i32, 0)),
                b.icmp_signed("==", tag, ir.const_(i32, 3)),
            ),
        )
        b.cbranch(is_num, num_block, merge_block)

        b.position_at_end(num_block)
        value = b.call(self.unbox_float, [obj])
        bits = b.bitcast(value, ir.IntType(64))
        hit = b.call(probe_fn, [ptr, bits])
        b.branch(merge_block)

        b.position_at_end(merge_block)
        false = ir.const_(ir.IntType(1), 0)
        result = b.phi(ir.IntType(1))
        result.add_incoming(false, pred)
        result.add_incoming(false, nn_block)
        result.add_incoming(hit, num_block)
        return result

    # ================== declarations ==================

    def _annotation_kind(self, node: Any) -> Optional[str]:
        """('name', 'int') -> 'i64'; list[int]/list[float] -> raw lists.

        Returns None for unknown annotations (dynamic PyObject storage).
        """
        if (
            isinstance(node, list)
            and len(node) >= 2
            and node[0] == "name"
            and isinstance(node[1], str)
        ):
            if node[1] in ("object", "dict", "list", "tuple", "set"):
                # generic dynamic slot (the flatten script's `object`,
                # or a bare container name in the llvmlite twin)
                return None
            if ANNOTATION_KINDS.get(node[1]) is not None:
                return ANNOTATION_KINDS[node[1]]
            if node[1] == "str":
                # annotated str: raw {len, cap, data} slot (Rust String's
                # ownership model - assignment copies, append grows in
                # place, so Python's immutable-value semantics hold)
                return RAWSTR
            if node[1] == "strbuf":
                # reference-semantics mutable buffer: same rawstr header,
                # pointer shared on assignment/passing (no copies, no
                # scope drops - program-lifetime like list/dict)
                return BUF
            if node[1] in self._class_layouts:
                # `st: JointState` - instance pointer, layout from the table
                return INSTANCE
            if node[1] in self._enums:
                # `kind: Color` - enum-typed slots are i64 discriminants
                return I64
            if node[1] == "Json":
                # built-in sum type: one tagged block per value
                self._ensure_tagged_runtime()
                return JSON
            return None
        if (
            isinstance(node, list)
            and len(node) >= 3
            and node[0] == "subscript"
            and isinstance(node[1], list)
            and len(node[1]) >= 2
            and node[1][0] == "name"
            and node[1][1] == "list"
            and isinstance(node[2], list)
            and len(node[2]) >= 2
            and node[2][0] == "name"
        ):
            element = ANNOTATION_KINDS.get(node[2][1])
            if element == I64:
                return RAWLIST_I
            if element == F64:
                return RAWLIST_F
            if node[2][1] == "str":
                return RAWLIST_S
            if node[2][1] in self._class_layouts:
                # list[Token]: raw pointer array; elements are instance
                # pointers stored as 8-byte words (read back via a
                # class-annotated name or an attribute chain)
                return RAWLIST_I
            if node[2][1] == "Json":
                # list[Json]: slots own tagged blocks (word-sized)
                self._ensure_tagged_runtime()
                return RAWLIST_JSON
        if (
            isinstance(node, list)
            and len(node) >= 3
            and node[0] == "subscript"
            and isinstance(node[1], list)
            and len(node[1]) >= 2
            and node[1][0] == "name"
            and node[1][1] == "dict"
            and isinstance(node[2], list)
            and node[2][0] == "tuple"
            and len(node[2][1]) == 2
            and _all_name_parts(node[2][1])
        ):
            dict_pair = node[2][1]
            key_annotation = dict_pair[0][1]
            value_annotation = dict_pair[1][1]
            if key_annotation == "int" and value_annotation == "int":
                return RAWDICT_II
            if key_annotation == "int" and value_annotation == "float":
                return RAWDICT_IF
            if key_annotation == "str" and value_annotation == "int":
                return RAWDICT_SI
            if key_annotation == "str" and value_annotation == "float":
                return RAWDICT_SF
            if key_annotation == "str" and value_annotation == "Json":
                # str keys, tagged block values riding the i64 slots
                self._ensure_tagged_runtime()
                return RAWDICT_SJ
            if key_annotation == "str" and value_annotation == "str":
                # str keys, rawstr-pointer values riding the i64 slots
                return RAWDICT_SS
        return None

    # ================== conservative kind inference ==================
    def _resolve_kind(
        self,
        node: Any,
        annotations: Dict[str, str],
        candidates: Dict[str, Optional[str]],
        func_ret: Dict[str, str],
    ) -> Optional[str]:
        """Resolve one expression's kind under the given environments.

        Uses only literals, annotated names, names already inferred
        earlier, and outer-scope kinds - never method calls or other
        dynamic values.
        """

        def merge_arith(left: Optional[str], right: Optional[str]) -> Optional[str]:
            if left is None or right is None or left == OBJ or right == OBJ:
                return None
            if left == RAWSTR or right == RAWSTR:
                # concatenation: str + str stays str, anything mixed with
                # a number keeps the name dynamic
                return RAWSTR if left == right else None
            if F64 in (left, right):
                return F64
            return I64  # i1 operands promote like bool arithmetic

        if not isinstance(node, list) or not node:
            return None
        op = node[0]
        if op == "const":
            value = node[1]
            if isinstance(value, bool):
                return I1
            if isinstance(value, int):
                return I64
            if isinstance(value, float):
                return F64
            if isinstance(value, str):
                return RAWSTR
            return None
        if op == "name":
            name = node[1]
            if name in annotations:
                return annotations[name]
            if name in candidates:
                return candidates[name]
            return self.var_kinds.get(name)
        if op == "call" and len(node) >= 2:
            callee = node[1]
            if (
                isinstance(callee, list)
                and len(callee) >= 2
                and callee[0] == "name"
                and callee[1] in func_ret
            ):
                # a user function with a declared return annotation is
                # authoritative (Json-sum constructors especially)
                return func_ret[callee[1]]
            if (
                isinstance(callee, list)
                and len(callee) >= 2
                and callee[0] == "name"
                and (
                    callee[1] == "chr"
                    or callee[1] == "str"
                    or callee[1] == "unescape"
                    or callee[1] == "json_quote"
                    or callee[1] == "read_file"
                    or callee[1] == "read_stdin"
                    or callee[1] == "read_line"
                    or callee[1] == "input"
                )
            ):
                # str-returning builtins: the rs twin's auto-decl fires
                # on the converted type (rawstr), so the inference must
                # see them too (g-#10: x = chr(65) boxed while the rs
                # plane used a str slot)
                return RAWSTR
            if (
                isinstance(callee, list)
                and len(callee) >= 3
                and callee[0] == "attribute"
                and callee[2] in ("to_str", "join")
            ):
                # str-returning methods on any receiver (b.to_str(),
                # sep.join(xs)) - same rs-parity reasoning
                return RAWSTR
            return None
        if op == "subscript" and len(node) >= 3:
            # element/value kind of an annotated container is
            # authoritative: list[str][i] is a str, dict[str,int][k]
            # is an int. The base kind must itself resolve through
            # the conservative rules (annotated names, earlier
            # candidates); an OBJ base stays dynamic. A slice index
            # (s[1:], xs[i:j]) yields the container's own kind.
            base = self._resolve_kind(node[1], annotations, candidates, func_ret)
            index = node[2]
            is_slice = (
                isinstance(index, list) and len(index) >= 1 and index[0] == "slice"
            )
            if is_slice:
                if base in RAWLIST_KINDS or base == RAWSTR:
                    return base
                return None
            if base in RAWLIST_KINDS:
                return RAWLIST_KINDS[base]
            if base == RAWSTR:
                return RAWSTR  # s[i]: 1-byte str, same as for-target
            if base in RAWDICT_KINDS:
                return RAWDICT_KINDS[base]
            return None
        if op == "-" and len(node) == 2:
            return self._resolve_kind(node[1], annotations, candidates, func_ret)
        if op in ("+", "-", "*", "**") and len(node) >= 3:
            lk = self._resolve_kind(node[1], annotations, candidates, func_ret)
            rk = self._resolve_kind(node[2], annotations, candidates, func_ret)
            if op == "*" and (
                (lk == RAWSTR and rk in (I64, I1))
                or (rk == RAWSTR and lk in (I64, I1))
            ):
                return RAWSTR
            return merge_arith(lk, rk)
        if op in ("/", "//", "%") and len(node) >= 3:
            left, right = self._resolve_kind(node[1], annotations, candidates, func_ret), self._resolve_kind(node[2], annotations, candidates, func_ret)
            if left is None or right is None or OBJ in (left, right):
                return None
            if op == "/":
                return F64  # truediv always rebinds to float
            return F64 if F64 in (left, right) else I64
        if op in ("==", "!=", "<", "<=", ">", ">=", "not", "in", "not in", "is", "is not"):
            return I1  # comparisons produce a bool whatever the operands
        if op in ("and", "or") and len(node) >= 3:
            left, right = self._resolve_kind(node[1], annotations, candidates, func_ret), self._resolve_kind(node[2], annotations, candidates, func_ret)
            return left if left == right else None
        if op == "if_expr" and len(node) >= 4:
            then_kind, else_kind = self._resolve_kind(node[2], annotations, candidates, func_ret), self._resolve_kind(node[3], annotations, candidates, func_ret)
            return then_kind if then_kind == else_kind else None
        if op == "list":
            # [str, str, ...] literal: raw str list when every
            # element resolves to rawstr (a non-constant element
            # resolves dynamically and keeps the list boxed)
            elements = node[1] if len(node) >= 2 else []
            if not elements:
                return None
            kinds = []
            for e in elements:
                kinds.append(self._resolve_kind(e, annotations, candidates, func_ret))
            if kinds and _all_of_kind(kinds, RAWSTR):
                return RAWLIST_S
            return None
        if op == "call" and isinstance(node[1], list) and node[1][0] == "name":
            callee = node[1][1]
            if callee == "len":
                return I64
            return func_ret.get(callee)
        if (
            op == "subscript"
            and isinstance(node[1], list)
            and node[1][0] == "name"
        ):
            # a slice yields a new container, not an element: keep the
            # target dynamic (unboxing a sliced list read its length
            # field as an int - the ys = xs[1:] == 3 bug)
            if (
                isinstance(node[2], (list, tuple))
                and len(node) >= 3
                and isinstance(node[2], (list, tuple))
                and len(node[2]) >= 1
                and node[2]
                and node[2][0] == "slice"
            ):
                return None
            base_kind = self._resolve_kind(node[1], annotations, candidates, func_ret)
            if base_kind == RAWLIST_I:
                return I64
            if base_kind == RAWLIST_F:
                return F64
            if base_kind == RAWSTR:
                return RAWSTR  # s[i] yields str; slices stay None
        return None


    def _param_shared_names(self) -> set:
        """Names that appear as a parameter of more than one function:
        their boxed list is shared across frames, so per-function slot
        promotion would fork the cursor. Memoized: function_defs is
        collected once before conversion starts, but this ran per
        function AND per nested scope - rebuilding the dict (a pyobj
        dict whose str-key probes allocate one bool box per pyobj_eq)
        millions of times dominated the converter's memory churn."""
        if self._shared_names_cache is not None:
            return self._shared_names_cache
        seen: Dict[str, int] = {}
        for func_def in self.function_defs.values():
            for param in func_def[2] if len(func_def) > 2 else ():
                seen[param] = seen.get(param, 0) + 1
        repeated = set()
        for name, count in seen.items():
            if count > 1:
                repeated.add(name)
        self._shared_names_cache = repeated
        return repeated

    def _infer_cursors(
        self, stmts: list, shared: set,
        annotations: Dict[str, str],
    ) -> Dict[str, str]:
        annotations = annotations or {}
        """Scalar cursor promotion for one scope (SILU_SCALARS=0 off).

        pos: list[int] whose EVERY occurrence in this scope is the
        one-element subscript pos[0] (read or write) behaves as a
        plain scalar slot; the codegen keeps it in a local i64. Any
        other use of the name - passing pos itself, len(pos), a
        different index, pos = ... (rebind), a for-target - kills the
        candidate. Failure mode is the ordinary boxed path, never
        wrong code. One flat walk, no statement-type dispatch. The
        result is scoped to the caller (no instance state)."""
        if not self.scalar_cursors:
            return {}
        scalar_uses: Dict[str, int] = {}
        other_uses: Dict[str, int] = {}

        self._count_scalar_uses(stmts, scalar_uses, other_uses)
        # only int-element lists promote in this first cut: the slot is
        # an i64 and f64 slots need bit-pattern care end to end
        promoted: Dict[str, str] = {}
        for name, sc in scalar_uses.items():
            if (
                sc > 0
                and other_uses.get(name, 0) == 0
                and name not in shared
                and annotations.get(name) == RAWLIST_I
            ):
                promoted[name] = RAWLIST_I
        return promoted

    def _infer_assign_kinds(
        self, stmts: list, param_kinds: Optional[Dict[str, str]]
    ) -> Dict[str, str]:
        """Kinds for unannotated names whose every assignment in this
        scope provably yields one and the same raw scalar kind.

        Resolution uses only literals, annotated names, names already
        inferred earlier in the walk, and outer-scope kinds - never
        method calls or other dynamic values. Any unknown operand or
        kind conflict marks the name as PyObject storage, so Python's
        rebind-a-name-to-any-type behaviour stays untouched (e.g.
        ``x = 7`` then ``x = x / 2`` must keep x dynamic because the
        truediv rebinding produces a float).
        """
        annotations: Dict[str, str] = dict(param_kinds or {})
        candidates: Dict[str, Optional[str]] = {}
        func_ret: Dict[str, str] = {}
        for func_name, func_def in self.function_defs.items():
            ret_kind = (
                self._annotation_kind(func_def[5]) if len(func_def) > 5 else None
            )
            if ret_kind:
                func_ret[func_name] = ret_kind
        # functions promoted to a raw ABI by cross-function inference
        # return raw values too
        for func_name, __ftup in self.static_funcs.items():
            _params, ret_kind, _func = __ftup
            if ret_kind:
                func_ret[func_name] = ret_kind

        self._walk_assign_kinds(stmts, annotations, candidates, func_ret)

        resolved: Dict[str, str] = {}
        for name, kind in candidates.items():
            if kind is not None:
                resolved[name] = kind
        return resolved


    def _add_kind_candidate(self, name: str, kind: Optional[str], annotations: Dict[str, str], candidates: Dict[str, Optional[str]]):
        if name in annotations:
            return  # declared kind always wins
        if kind not in (I64, F64, I1, RAWSTR, RAWLIST_S, JSON):
            kind = None
        if name not in candidates:
            candidates[name] = kind
        elif candidates[name] != kind:
            candidates[name] = None  # conflict: keep it dynamic


    def _walk_assign_kinds(self, stmt_list: list, annotations: Dict[str, str], candidates: Dict[str, Optional[str]], func_ret: Dict[str, str]) -> bool:
        def is_range_call(iter_node: Any) -> bool:
            return (
                isinstance(iter_node, list)
                and len(iter_node) >= 3
                and iter_node[0] == "call"
                and isinstance(iter_node[1], list)
                and len(iter_node[1]) >= 2
                and iter_node[1][0] == "name"
                and iter_node[1][1] == "range"
            )

        for stmt in stmt_list if isinstance(stmt_list, list) else []:
            if not isinstance(stmt, list) or not stmt:
                continue
            op = stmt[0]
            if op == "assign" and isinstance(stmt[1], str):
                self._add_kind_candidate(
                    stmt[1],
                    self._resolve_kind(stmt[2], annotations, candidates, func_ret),
                    annotations, candidates,
                )
            elif op == "ann_assign" and isinstance(stmt[1], str):
                kind = self._annotation_kind(stmt[3])
                if kind:
                    annotations[stmt[1]] = kind
            elif op == "aug_assign":
                target_name = _target_name(stmt[1])
                if target_name is not None:
                    # `x op= v` rebinds x like `x = x op v`, so x keeps its
                    # kind only when the operation yields it back - the
                    # same resolution the plain form gets. The old rule
                    # compared the kinds of x and v: `x = 10; x /= 4` kept
                    # the int slot, stored the float into it and panicked
                    # where `x = x / 4` answered 2.5 (`b += True` printed
                    # True for 2). Function bodies spell the target as a
                    # name node, which the old rule skipped altogether.
                    current = annotations.get(target_name)
                    if current is None:
                        current = candidates.get(
                            target_name, self.var_kinds.get(target_name)
                        )
                    if stmt[2] == "/=":
                        result = F64  # true division never yields an int
                    elif current == RAWSTR and stmt[2] != "+=":
                        # the in-place str aug is `+=` only (`s *= n`
                        # takes the dynamic slot)
                        result = None
                    else:
                        result = self._resolve_kind(
                            [stmt[2][:-1], ["name", target_name], stmt[3]],
                            annotations, candidates, func_ret,
                        )
                    if current == result:
                        self._add_kind_candidate(
                            target_name, current, annotations, candidates
                        )
                    else:
                        self._add_kind_candidate(
                            target_name, None, annotations, candidates
                        )
            elif op == "for":
                iter_kind = I64 if is_range_call(stmt[2]) else None
                if iter_kind is None:
                    resolved = self._resolve_kind(stmt[2], annotations, candidates, func_ret)
                    if resolved == RAWLIST_I:
                        iter_kind = I64
                    elif resolved == RAWLIST_F:
                        iter_kind = F64
                    elif resolved == RAWLIST_S:
                        iter_kind = RAWSTR  # a copy per iteration
                    elif resolved == RAWSTR:
                        iter_kind = RAWSTR  # for ch in s: 1-byte str
                # the IR spells assign targets as bare names but for
                # targets as name nodes; accept both
                if isinstance(stmt[1], str):
                    target_name = stmt[1]
                elif (
                    isinstance(stmt[1], list)
                    and len(stmt[1]) >= 2
                    and stmt[1][0] == "name"
                ):
                    target_name = stmt[1][1]
                else:
                    target_name = None
                if target_name is not None:
                    # None (dynamic iteration) must also register:
                    # the loop rebinds the target and blocks inference
                    self._add_kind_candidate(target_name, iter_kind, annotations, candidates)
                elif (
                    isinstance(stmt[1], (list, tuple))
                    and len(stmt[1]) >= 2
                    and stmt[1][0] == "tuple_unpack"
                    and isinstance(stmt[1][1], (list, tuple))
                ):
                    for tname in stmt[1][1]:
                        if isinstance(tname, str):
                            self._add_kind_candidate(
                                tname, None, annotations, candidates
                            )
                self._walk_assign_kinds(stmt[3], annotations, candidates, func_ret)
            elif op == "if" and len(stmt) >= 4:
                self._walk_assign_kinds(stmt[2], annotations, candidates, func_ret)
                self._walk_assign_kinds(stmt[3], annotations, candidates, func_ret)
            elif op == "while" and len(stmt) >= 3:
                self._walk_assign_kinds(stmt[2], annotations, candidates, func_ret)
            # func_def bodies are separate scopes; other statements
            # introduce no assignments in this scope



    def _collect_function_defs(self, node):
        """Also stash the module statement list for signature inference,
        and register class layouts + methods (dataclass semantics)."""
        if isinstance(node, list) and len(node) >= 2 and node[0] == "module":
            self._module_stmt_list = node[1]
            # enums first: member values fold to constants everywhere
            for stmt in node[1]:
                if (
                    isinstance(stmt, list)
                    and len(stmt) >= 3
                    and stmt[0] == "enum_def"
                ):
                    self._register_enum(stmt)
            # pass 1: skeletons, so field annotations resolve class names
            # regardless of definition order (forward/self references)
            for stmt in node[1]:
                if (
                    isinstance(stmt, list)
                    and len(stmt) >= 4
                    and stmt[0] == "class_def"
                ):
                    self._class_layouts.setdefault(
                        stmt[1], {"fields": [], "methods": {}}
                    )
            # pass 2: fill layouts and register methods
            for stmt in node[1]:
                if (
                    isinstance(stmt, list)
                    and len(stmt) >= 4
                    and stmt[0] == "class_def"
                ):
                    self._register_class(stmt)
        if isinstance(node, list) and node and node[0] == "class_def":
            # methods were registered under mangled names by
            # _register_class; the generic walk must not also collect
            # them as top-level functions
            return
        super()._collect_function_defs(node)

    def _register_enum(self, node: list):
        """class Color(Enum): RED = 1 / GREEN - members are i64 constants
        (Rust bare discriminants), folded at compile time."""
        name, members = node[1], node[2]
        table: Dict[str, int] = {}
        next_value = 0
        for member_name, value_node in members:
            if value_node is None:
                value = next_value
            else:
                value = _const_int_of(value_node)
                if value is None:
                    raise NotImplementedError(
                        f"enum '{name}': member '{member_name}' must be an "
                        "integer constant"
                    )
            table[member_name] = value
            next_value = value + 1
        self._enums[name] = table

    def _register_class(self, node: list):
        """Build the compile-time layout table for one class and register
        its methods as ordinary functions under mangled names
        (``JointState.is_moving`` -> ``JointState__is_moving``) with a
        synthesized ``self`` annotation, so the existing signature
        machinery types them like any other function."""
        name, bases, body = node[1], node[2], node[3]
        if bases:
            raise NotImplementedError(
                f"class '{name}': inheritance is not supported"
            )
        fields = []  # [(field_name, kind, default_node_or_None)]
        methods = {}
        seen_default = False
        for stmt in body:
            if not isinstance(stmt, list) or not stmt:
                continue
            op = stmt[0]
            if op == "line":
                continue
            if op == "ann_assign" and len(stmt) >= 4:
                field_name, default_node, annotation = stmt[1], stmt[2], stmt[3]
                kind = self._annotation_kind(annotation)
                is_generic = (
                    isinstance(annotation, list)
                    and len(annotation) >= 2
                    and annotation[0] == "name"
                    and annotation[1]
                    in ("object", "dict", "list", "tuple", "set")
                )
                if kind is None and not is_generic:
                    raise NotImplementedError(
                        f"class '{name}': unsupported field type for "
                        f"'{field_name}'"
                    )
                # instance fields (a class as the annotation) are pointer
                # slots with reference semantics, like containers
                field_class = None
                if kind == INSTANCE:
                    field_class = (
                        annotation[1]
                        if isinstance(annotation, list)
                        and len(annotation) >= 2
                        and annotation[0] == "name"
                        else None
                    )
                    if default_node is not None:
                        raise NotImplementedError(
                            f"class '{name}': instance field '{field_name}' "
                            "cannot have a default (pass it explicitly)"
                        )
                # container fields keep their element class so
                # `holder.arr[0].s` (field -> subscript -> attribute)
                # resolves through _class_of_node
                if kind in RAWLIST_KINDS and (
                    isinstance(annotation, list)
                    and len(annotation) >= 3
                    and annotation[0] == "subscript"
                    and isinstance(annotation[2], list)
                    and len(annotation[2]) >= 2
                    and annotation[2][0] == "name"
                ):
                    elem_name = annotation[2][1]
                    if elem_name in self._class_layouts:
                        self._field_elem_class[(name, field_name)] = elem_name
                has_default = default_node is not None
                if seen_default and not has_default:
                    raise TypeError(
                        f"class '{name}': field '{field_name}' without default "
                        "follows a field with a default"
                    )
                seen_default = seen_default or has_default
                if field_class is not None:
                    self._field_class[(name, field_name)] = field_class
                fields.append((field_name, kind, default_node, field_class))
            elif op == "func_def" and len(stmt) >= 6:
                method_name = stmt[1]
                params, mbody = stmt[2], stmt[3]
                if method_name == "__init__":
                    raise TypeError(
                        f"class '{name}': __init__ is not supported; "
                        "construction assigns fields in declaration order"
                    )
                if not params:
                    raise TypeError(
                        f"class '{name}': method '{method_name}' must take 'self'"
                    )
                mangled = f"{name}__{method_name}"
                param_annotations = stmt[4] if len(stmt) > 4 else ()
                # self carries the class name as its annotation, which
                # _annotation_kind maps to the INSTANCE kind (replace
                # self's own slot - params already include self)
                new_annotations = tuple(
                    [["name", name]] + list(param_annotations)[1:]
                )
                self.function_defs[mangled] = [
                    "func_def", mangled, params, mbody,
                    new_annotations, stmt[5] if len(stmt) > 5 else None,
                ]
                self._method_class[mangled] = name
                methods[method_name] = mangled
            elif op == "assign":
                raise TypeError(
                    f"class '{name}': fields must be annotated "
                    "(class variables are not supported)"
                )
            elif op == "pass":
                pass
            else:
                raise TypeError(
                    f"class '{name}': unsupported statement '{op}' in class body"
                )
        self._class_layouts[name] = {"fields": fields, "methods": methods}
        if name not in self._class_ids:
            self._class_ids[name] = len(self._class_ids) + 1

    def _forget_module_bindings(self, func_def: list):
        """A name this body rebinds is function-local: the module scope
        must not answer for it - not the class hints, not the KIND and
        not the storage slot. The local takes its kind from this body's
        own assignments, like every other local. (`n = 1` at module
        level and `n = "x"` in a function kept the int kind and answered
        len(n) == 0; an inherited module slot split the name across two
        slots, and the initializer's store vanished - a module-level
        match capture n plus a function-local n miscompiled to 0.)"""
        rebound: set = set()
        for param_name in func_def[2] if len(func_def) > 2 else ():
            rebound.add(param_name)
        self._collect_rebound_names(
            func_def[3] if len(func_def) > 3 else [], rebound
        )
        for name in rebound:
            self._var_class.pop(name, None)
            self._list_elem_class.pop(name, None)
            self.var_kinds.pop(name, None)
            self.variables.pop(name, None)
        self._scope_rebound = rebound

    def _collect_rebound_names(self, stmts: list, sink: set):
        """Names assigned/declared/iterated/captured anywhere in this body:
        a function-local binding shadows any same-named module global, so
        the name-keyed module scope must not answer for it."""
        for stmt in stmts if isinstance(stmts, (list, tuple)) else []:
            if not isinstance(stmt, (list, tuple)) or not stmt:
                continue
            op = stmt[0]
            if op in ("assign", "ann_assign", "aug_assign"):
                target = stmt[1]
                if isinstance(target, str):
                    sink.add(target)
                elif (
                    isinstance(target, (list, tuple))
                    and len(target) >= 2
                    and target[0] == "name"
                ):
                    sink.add(target[1])
            elif op in ("tuple_assign", "tuple_unpack") and len(stmt) >= 2:
                tnames: List[str] = []
                _bound_names(stmt, tnames)
                for n in tnames:
                    sink.add(n)
            elif op == "multi_assign" and len(stmt) >= 2:
                self._collect_rebound_names(stmt[1], sink)
            elif op == "for" and len(stmt) >= 4:
                fnames: List[str] = []
                _bound_names(stmt[1], fnames)
                for n in fnames:
                    sink.add(n)
                self._collect_rebound_names(stmt[3], sink)
                if len(stmt) >= 5:
                    self._collect_rebound_names(stmt[4], sink)
            elif op == "if" and len(stmt) >= 4:
                self._collect_rebound_names(stmt[2], sink)
                self._collect_rebound_names(stmt[3], sink)
            elif op == "while" and len(stmt) >= 3:
                self._collect_rebound_names(stmt[2], sink)
            elif op == "match" and len(stmt) >= 3:
                for case in stmt[2] if isinstance(stmt[2], (list, tuple)) else []:
                    if (
                        isinstance(case, (list, tuple))
                        and len(case) >= 4
                        and case[0] == "match_case"
                    ):
                        caps: List[str] = []
                        _pattern_captures(case[1], caps)
                        for c in caps:
                            sink.add(c)
                        self._collect_rebound_names(case[3], sink)
            elif op == "func_def":
                if len(stmt) >= 2 and isinstance(stmt[1], str):
                    sink.add(stmt[1])

    def _class_of_node(self, node: Any) -> Optional[str]:
        """Class name of an instance-typed expression: a name bound to an
        instance, or a chain through instance fields (a.inner.x) and
        instance-list elements (toks[i] on a list[Token])."""
        if (
            isinstance(node, (list, tuple))
            and len(node) >= 2
            and node[0] == "name"
        ):
            cls = self._var_class.get(node[1])
            if cls is not None:
                return cls
            # factory calls (x = const_(...)) declare the instance KIND;
            # the kind carries the class even without a _var_class entry
            kind = self.var_kinds.get(node[1])
            if _is_inst(kind):
                return _kind_cls(kind)
            return None
        if (
            isinstance(node, (list, tuple))
            and len(node) >= 3
            and node[0] == "attribute"
        ):
            parent_class = self._class_of_node(node[1])
            if parent_class is None:
                return None
            for field_name, kind, _default, field_class in (
                self._class_layouts[parent_class]["fields"]
            ):
                if field_name == node[2]:
                    return field_class if kind == INSTANCE else None
            return None
        if (
            isinstance(node, (list, tuple))
            and len(node) >= 3
            and node[0] == "subscript"
        ):
            # an instance-list element: toks[i] where the base is a
            # list[Token] variable, or holder.arr[i] where arr is a
            # container FIELD with an element class on record
            elem_cls = self._elem_class_of_node(node[1])
            if elem_cls is not None:
                return elem_cls
            return self._class_of_node(node[1])
        if (
            isinstance(node, (list, tuple))
            and len(node) >= 2
            and node[0] == "call"
        ):
            # a constructor call yields its class; a plain function's
            # INSTANCE return class is recorded at signature-inference
            # time (return expressions that are constructors / bound
            # names carry the class there)
            callee = node[1]
            if (
                isinstance(callee, (list, tuple))
                and len(callee) >= 2
                and callee[0] == "name"
            ):
                if callee[1] in self._class_layouts:
                    return callee[1]
                return self._call_ret_class.get(callee[1])
            if (
                isinstance(callee, (list, tuple))
                and len(callee) >= 3
                and callee[0] == "attribute"
            ):
                # xs.pop() answers the last element: that of an
                # instance-element list is an instance of its class (a
                # list has no method of its own: `pop` is the builtin's)
                if callee[2] == "pop" and (len(node) <= 2 or not node[2]):
                    elem_cls = self._elem_class_of_node(callee[1])
                    if elem_cls is not None:
                        return elem_cls
                # method call: the mangled method's return class, same
                # bookkeeping as plain functions (self.cur() -> Token)
                recv_class = self._class_of_node(callee[1])
                if recv_class is None:
                    return None
                mangled = self._class_layouts[recv_class]["methods"].get(
                    callee[2]
                )
                if mangled is None:
                    return None
                return self._call_ret_class.get(mangled)
            return None
        return None

    def _elem_class_of_node(self, base_node: Any) -> Optional[str]:
        """The element class of an instance-element list: a name on
        record (`toks: list[Token]` - and of the raw int-list kind, so a
        record that outlived its list is nobody's class), or a container
        FIELD with its element class on record (`self.children:
        list[Node]`). None for every other list: its elements are not
        instances."""
        if (
            isinstance(base_node, (list, tuple))
            and len(base_node) >= 2
            and base_node[0] == "name"
        ):
            if self.var_kinds.get(base_node[1]) != RAWLIST_I:
                return None
            return self._list_elem_class.get(base_node[1])
        if (
            isinstance(base_node, (list, tuple))
            and len(base_node) >= 3
            and base_node[0] == "attribute"
        ):
            parent_class = self._class_of_node(base_node[1])
            if parent_class is None:
                return None
            return self._field_elem_class.get((parent_class, base_node[2]))
        if (
            isinstance(base_node, (list, tuple))
            and len(base_node) >= 2
            and base_node[0] == "call"
            and isinstance(base_node[1], (list, tuple))
            and len(base_node[1]) >= 2
            and base_node[1][0] == "name"
        ):
            # a call of a function annotated `-> list[Class]`: every
            # return in it is checked against the class
            return self._call_ret_elem_class.get(base_node[1][1])
        if base_node[0] == "if_expr" and len(base_node) >= 4:
            # `xl if c else yl`: a list of the class on both sides
            then_cls = self._elem_class_of_node(base_node[2])
            else_cls = self._elem_class_of_node(base_node[3])
            if then_cls is not None and then_cls == else_cls:
                return then_cls
        return None

    def _list_is_class(self, node: Any, elem_class: str) -> bool:
        """True when the expression is provably a list whose elements
        are `elem_class`: a typed list of it on record, a `-> list[It]`
        call, or a list literal whose every element is statically an
        instance of it."""
        if self._elem_class_of_node(node) == elem_class:
            return True
        if (
            isinstance(node, (list, tuple))
            and len(node) >= 1
            and node[0] == "list"
        ):
            for element_node in node[1]:
                if self._class_of_node(element_node) != elem_class:
                    return False
            return True
        return False

    def _record_param_list_classes(
        self, param_names: Any, param_annotations: Any, param_kinds: list
    ) -> None:
        """A parameter annotated `list[Class]` (`items: list[Token]`)
        records its element class exactly like the annotated assignment
        does - it is the same declaration. It kept no record (only an
        ann_assign did), so inside the function the elements were plain
        i64 words: `items[0].x` and `for it in items: it.x` were refused
        ("attribute '.x' is not supported on i64"), and `items[0] + 1`
        printed the heap address. The parameter's kind must be the raw
        int-list: one that stayed dynamic boxes its list whole."""
        for index, pname in enumerate(param_names):
            if index >= len(param_kinds) or param_kinds[index] != RAWLIST_I:
                continue
            ann = (
                param_annotations[index]
                if index < len(param_annotations)
                else None
            )
            if (
                isinstance(ann, (list, tuple))
                and len(ann) >= 3
                and ann[0] == "subscript"
                and isinstance(ann[2], (list, tuple))
                and len(ann[2]) >= 2
                and ann[2][0] == "name"
                and ann[2][1] in self._class_layouts
            ):
                self._list_elem_class[pname] = ann[2][1]

    def _is_element_read_node(self, node: Any) -> bool:
        """An expression whose value is one element of a list: `xs[i]`,
        or `xs.pop()`."""
        if not isinstance(node, (list, tuple)) or len(node) < 2:
            return False
        if node[0] == "subscript":
            return True
        return (
            node[0] == "call"
            and isinstance(node[1], (list, tuple))
            and len(node[1]) >= 3
            and node[1][0] == "attribute"
            and node[1][2] == "pop"
            and (len(node) <= 2 or not node[2])
        )

    def _note_instance_word(
        self, node: Any, tv: Tuple[str, Any]
    ) -> Tuple[str, Any]:
        """Note the class beside an i64 value that is an instance WORD
        (see _word_class): an element of a list[Class] (`xs[i]`,
        `xs.pop()`), a name bound from one (`t = xs[0]; ... t.x`). The
        value is returned as it is - the word the list stores, the bytes
        every reader was emitted with - so the consumers of a bare value
        know what it is: the box makes an instance of it (`print(t)`
        printed the address), a coercion into another raw kind is
        refused instead of reading the pointer as that kind. No
        instruction is emitted here."""
        if (
            tv[0] == I64
            and tv[1] is not None
            and not isinstance(tv[1], ir.Constant)
        ):
            cls = self._class_of_node(node)
            if cls is not None:
                self._word_class[tv[1].name] = cls
        return tv

    def _word_value_class(self, tv: Tuple[str, Any]) -> Optional[str]:
        """The class of an i64 value that is an instance word, else
        None."""
        if (
            tv[0] != I64
            or tv[1] is None
            or isinstance(tv[1], ir.Constant)
        ):
            return None
        return self._word_class.get(tv[1].name)

    def _instance_word_read(
        self, name: str, tv: Tuple[str, Any]
    ) -> Tuple[str, Any]:
        """A name bound from an element of a list[Class] (`t = xs[0]`)
        keeps the instance as the i64 WORD it rode as (the slot is the
        one the Rust converter reuses); the class on record is noted
        beside the loaded word (_note_instance_word)."""
        return self._note_instance_word(["name", name], tv)

    def _note_classed_list(
        self, node: Any, tv: Tuple[str, Any]
    ) -> Tuple[str, Any]:
        """Note the element class beside a list[Class] value (see
        _list_class): the list of a name or of a holder's field, the
        result of a `-> list[Class]` call. No instruction is emitted;
        the consumers of a bare value find the class in the table."""
        if (
            tv[0] == RAWLIST_I
            and tv[1] is not None
            and not isinstance(tv[1], ir.Constant)
        ):
            cls = self._elem_class_of_node(node)
            if cls is not None:
                self._list_class[tv[1].name] = cls
        return tv

    def _list_value_class(self, value: Any) -> Optional[str]:
        """The element class of a list value that is a list[Class] on
        record (see _note_classed_list), else None."""
        if value is None or isinstance(value, ir.Constant):
            return None
        return self._list_class.get(value.name)

    def _box_instance_list(self, list_ptr: Any, elem_class: str) -> Any:
        """A list[Class] crosses into the dynamic world as a list of its
        INSTANCES. rawlist_to_pylist makes an int box of every element
        word, i.e. of the address (`print(xl)` printed
        `[5737824448, 5737824464]`, `ys = xl` made ys a list of ints,
        `ys[0] == xl[0]` answered False): the list is built by it, then
        every element box is replaced by the instance its word is."""
        b = self.current_builder
        n = b.call(self.rawlist_len, [list_ptr])
        py = b.call(self.rawlist_to_pylist, [list_ptr, n])
        cid = ir.const_(ir.IntType(64), self._class_ids.get(elem_class, -1))
        idx = self._entry_alloca(ir.IntType(64), "inst_list_i")
        b.store(ir.const_(ir.IntType(64), 0), idx)
        cond_blk = self.current_function.append_basic_block("inst_list_cond")
        body_blk = self.current_function.append_basic_block("inst_list_body")
        end_blk = self.current_function.append_basic_block("inst_list_end")
        b.branch(cond_blk)
        b.position_at_end(cond_blk)
        i = b.load(idx)
        b.cbranch(b.icmp_signed("<", i, n), body_blk, end_blk)
        b.position_at_end(body_blk)
        key = b.call(self.create_int, [i])
        item = b.call(self.pyobj_subscript, [py, key])
        word = b.call(self.unbox_int, [item])
        inst = b.call(self.pyobj_make_instance, [
            cid, b.inttoptr(word, ir.PointerType(ir.IntType(8)))
        ])
        b.call(self.pyobj_subscript_set, [py, key, inst])
        b.store(b.add(i, ir.const_(ir.IntType(64), 1)), idx)
        b.branch(cond_blk)
        b.position_at_end(end_blk)
        return py

    def _pylist_instance_words(self, builder: Any, boxed: Any,
                               elem_class: str) -> Any:
        """A dynamic list as a raw int list of the instances it must
        hold: every element is taken as an instance of the class
        (_dynamic_instance_word - pylist_to_rawlist reads every box as
        an int)."""
        n = builder.call(self.pyobj_len_raw, [boxed])
        # rawlist_new takes the ELEMENT size (a list starts at capacity 4
        # and grows), not a length: the length allocated n*4 bytes for n
        # words - three elements wrote past the block
        out = builder.call(self.rawlist_new, [ir.const_(ir.IntType(64), 8)])
        idx = self._entry_alloca(ir.IntType(64), "inst_list_i")
        builder.store(ir.const_(ir.IntType(64), 0), idx)
        cond_blk = self.current_function.append_basic_block("inst_list_cond")
        body_blk = self.current_function.append_basic_block("inst_list_body")
        end_blk = self.current_function.append_basic_block("inst_list_end")
        builder.branch(cond_blk)
        builder.position_at_end(cond_blk)
        i = builder.load(idx)
        builder.cbranch(builder.icmp_signed("<", i, n), body_blk, end_blk)
        builder.position_at_end(body_blk)
        item = builder.call(self.pyobj_subscript, [
            boxed, builder.call(self.create_int, [i])
        ])
        word = self._dynamic_instance_word(item, elem_class)
        builder.call(self.rawlist_push, [out, word])
        builder.store(builder.add(i, ir.const_(ir.IntType(64), 1)), idx)
        builder.branch(cond_blk)
        builder.position_at_end(end_blk)
        return out

    def _dynamic_instance_word(self, boxed: Any, elem_class: str) -> Any:
        """A dynamic value as the instance word of an element of
        `elem_class` (i64). Its box must be an instance OF THAT CLASS:
        None, a value of another kind, an instance of another class
        (its fields are not the class's - the next field read would
        leave its record) is `TypeError: expected an instance of
        <class>` at run time (_unbox for a class's slot; None passes
        that as the null instance, so it is refused here)."""
        b = self.current_builder
        ptr = self._unbox(boxed, _inst_kind(elem_class))
        self._panic_if(
            b.icmp_signed("==", ptr, self._inst_null),
            "TypeError: expected an instance of " + elem_class,
        )
        return b.ptrtoint(ptr, ir.IntType(64))

    def _constructor_call_class(self, value_node: Any) -> Optional[str]:
        """Class name when value_node is a `P(...)` construction call."""
        if (
            isinstance(value_node, list)
            and len(value_node) >= 2
            and value_node[0] == "call"
            and isinstance(value_node[1], list)
            and len(value_node[1]) >= 2
            and value_node[1][0] == "name"
            and value_node[1][1] in self._class_layouts
        ):
            return value_node[1][1]
        return None

    def _field_slot(self, inst_ptr: Any, index: int, kind: str):
        """Address of field `index` in an instance block (8-byte slots)."""
        if kind is None:
            kind = OBJ
        if kind not in LLVM_KIND_TYPES:
            kind = OBJ
        # instance-list elements ride as i64 words: the word is the
        # pointer. The cached-type compare of _extract_i64_const, not
        # str(type): the twin's type records have no __str__, so
        # `str(inst_ptr.type) == "i64"` was always False on the native
        # plane, which gep'd the bare i64 - a segfault on every
        # `it: Rec = items[i]` followed by `it.ret = v` (selfhost/ir2c.si
        # among them), never seen because no corpus file had the shape.
        if inst_ptr.type == ir.IntType(64):
            inst_ptr = self.current_builder.inttoptr(
                inst_ptr, LLVM_KIND_TYPES[INSTANCE]
            )
        raw = self.current_builder.gep(
            inst_ptr, [ir.const_(ir.IntType(64), index * 8)]
        )
        return self.current_builder.bitcast(
            raw, ir.PointerType(LLVM_KIND_TYPES[kind])
        )

    def _walk_value_refs(self, node, in_callee, refs):
        """Recurse an IR tree collecting static-function names referenced
        as values (anywhere but the callee slot of a call)."""
        if not isinstance(node, (list, tuple)) or not node:
            return
        if (
            node[0] == "name"
            and len(node) >= 2
            and isinstance(node[1], str)
        ):
            if not in_callee and node[1] in self.static_funcs:
                refs.add(node[1])
            return
        if node[0] == "funcref" and len(node) >= 2 and isinstance(node[1], str):
            # a nested function lifted to module level, named as a value
            if node[1] in self.static_funcs:
                refs.add(node[1])
            return
        for i in range(len(node)):
            child = node[i]
            if isinstance(child, (list, tuple)):
                self._walk_value_refs(
                    child, node[0] == "call" and i == 1, refs
                )

    def _static_value_references(self):
        """Static functions referenced as values need a PObj-ABI thunk
        to ride the funcref table."""
        refs = set()
        self._walk_value_refs(self._module_stmt_list, False, refs)
        for _fd in self.function_defs.values():
            self._walk_value_refs(
                _fd[3] if len(_fd) > 3 else [], False, refs
            )
        return refs

    def _emit_fnref_thunk(self, name, param_kinds, ret_kind, target):
        """PObj-ABI wrapper around a raw-ABI static function: unbox each
        argument per its kind, call, box the result."""
        pyobj_ptr = ir.PointerType(self.pyobj.pyobj_type)
        thunk = ir.func_(
            self.module,
            ir.FunctionType(
                pyobj_ptr, [pyobj_ptr] * len(param_kinds), False
            ),
            "silu_fnref_thunk_" + name,
        )
        b = ir.builder_(thunk.append_basic_block("entry"))
        saved_builder = self.current_builder
        self.current_builder = b
        call_args = []
        for _i, _pk in enumerate(param_kinds):
            if _pk == OBJ:
                call_args.append(thunk.args[_i])
            else:
                call_args.append(self._unbox(thunk.args[_i], _pk))
        raw = b.call(target, call_args, "")
        b.ret(self._box((ret_kind, raw)))
        self.current_builder = saved_builder
        return thunk

    def _fn_call_dispatch(self, arity):
        """pyobj_fn_callN(box, a1..aN): switch on the table index and
        call the indexed function with uniform PObj* ABI. Emitted
        lazily per arity."""
        if arity in self._fn_dispatch_cache:
            return self._fn_dispatch_cache[arity]
        self._fn_table_used = True
        pyobj_ptr = ir.PointerType(self.pyobj.pyobj_type)
        i64 = ir.IntType(64)
        fn = ir.func_(
            self.module,
            ir.FunctionType(
                pyobj_ptr,
                [pyobj_ptr] + [pyobj_ptr] * arity,
                False,
            ),
            # str concat, not %-formatting: the dynamic plane has no
            # printf-style % operator
            "pyobj_fn_call" + str(arity),
        )
        entry = fn.append_basic_block("entry")
        b = ir.builder_(entry)
        box = fn.args[0]
        idx = b.call(self.pyobj_fn_index, [box])
        self._fn_dispatch_cache[arity] = fn
        prev = entry
        for t_idx, target in enumerate(list(self._fn_table)):
            want = _fnref_arity(list(target.args))
            if want != arity or want < 0:
                continue  # another argument count: not a candidate here
            check = fn.append_basic_block("fc_chk")
            body = fn.append_basic_block("fc_body")
            b.position_at_end(prev)
            b.branch(check)
            b.position_at_end(check)
            hit = b.icmp_signed(
                "==", idx, ir.const_(i64, t_idx)
            )
            nxt = fn.append_basic_block("fc_nxt")
            b.cbranch(hit, body, nxt)
            b.position_at_end(body)
            # explicit loop, not a comprehension: comprehensions are
            # outside the dual-valid subset (the native plane degrades
            # them to a null assignment)
            target_tys = []
            for a in target.args:
                # _type_text for the same dual-plane reason as above
                target_tys.append(_type_text(a.type))
            self_first = len(target_tys) > 0 and target_tys[0] == "i8*"
            # per-param conversion from the uniform boxes follows the
            # target's KIND table (rawstr/rawlist share the i8* ABI, so
            # the LLVM type alone cannot pick the unbox); params with no
            # kind entry stay boxed
            p_kinds = self._dyn_func_kinds.get(target.name)
            if p_kinds is None:
                p_kinds = []
            call_args = []
            for a_i, a_arg in enumerate(fn.args[1:]):
                k_idx = a_i + 1 if self_first else a_i
                p_kind = (
                    p_kinds[k_idx] if 0 <= k_idx < len(p_kinds) else OBJ
                )
                if p_kind == I64:
                    call_args.append(b.call(self.unbox_int, [a_arg]))
                elif p_kind == F64:
                    call_args.append(b.call(self.unbox_float, [a_arg]))
                elif p_kind == I1:
                    call_args.append(b.call(self.unbox_bool, [a_arg]))
                elif p_kind == RAWSTR:
                    call_args.append(
                        b.call(self.pystr_to_rawstr, [a_arg])
                    )
                else:
                    call_args.append(a_arg)
            if self_first:
                bound = b.call(self.pyobj_fn_self, [box])
                inst = b.call(self.pyobj_instance_ptr, [bound])
                b.ret(b.call(target, [inst] + call_args, ""))
            else:
                b.ret(b.call(target, call_args, ""))
            prev = nxt
        # a function value called with another number of arguments is
        # CPython's TypeError: every entry the loop skipped gets an arm
        # of its own. The fallthrough used to answer None (`g = inc;
        # g(1, 2)` printed None, `apply(inc, 1)` through `f(v, 9)` too)
        for t_idx, target in enumerate(list(self._fn_table)):
            want = _fnref_arity(list(target.args))
            if want == arity and want >= 0:
                continue  # a candidate: served above
            check = fn.append_basic_block("fc_wchk")
            body = fn.append_basic_block("fc_wbad")
            b.position_at_end(prev)
            b.branch(check)
            b.position_at_end(check)
            hit = b.icmp_signed("==", idx, ir.const_(i64, t_idx))
            nxt = fn.append_basic_block("fc_wnxt")
            b.cbranch(hit, body, nxt)
            b.position_at_end(body)
            # name the function as written, not its all-PObj thunk
            callee = target.name
            if callee.startswith("silu_fnref_thunk_"):
                callee = callee[len("silu_fnref_thunk_"):]
            msg = self._create_global_string_with_builder(
                "TypeError: " + _arity_error(callee, want, want, arity), b)
            self._emit_panic(b, msg)
            prev = nxt
        b.position_at_end(prev)
        # nothing matched: the value is not a function of this module
        # (a function the table cannot serve is boxed as its address)
        msg = self._create_global_string_with_builder(
            "TypeError: object is not callable", b)
        self._emit_panic(b, msg)
        return fn

    def _emit_fn_table_init(self):
        """Global table of function pointers + an init function the
        entry point calls before main. Only emitted when a funcref box
        or dispatch was actually generated, so funcref-free modules
        keep their .ll byte-identical."""
        if not self._fn_table:
            return
        if not self._fn_table_used:
            return
        i8p = ir.PointerType(ir.IntType(8))
        table_ty = ir.ArrayType(i8p, len(self._fn_table))
        gv = ir.gvar_(self.module, table_ty, "silu_fn_table")
        gv.linkage = "internal"
        elems = []
        for t_fn in self._fn_table:
            # i8* table elements must be constant-expression bitcasts:
            # newer clang accepts a raw signatured function reference,
            # Apple Clang 16 rejects it as a type mismatch
            elems.append(ir.fn_const_bitcast(t_fn, i8p))
        gv.initializer = ir.const_(table_ty, elems)
        self.silu_fn_table = gv

    def _dyn_member_classes(self, attr, methods):
        """Classes having attr as a field (or method name), sorted for
        deterministic emission. The sorted class list is memoized on
        len(_class_layouts): classes are only ever added, so an
        unchanged length means an unchanged set - re-sorting per call
        (the bubble-sort twin did one pyobj_lt box per comparison,
        ~57M of them) dominated the converter's allocation churn."""
        if self._sorted_cls_len != len(self._class_layouts):
            self._sorted_cls_cache = sorted(self._class_layouts)
            self._sorted_cls_len = len(self._class_layouts)
        out = []
        for cls_name in self._sorted_cls_cache:
            layout = self._class_layouts[cls_name]
            if methods:
                if attr in layout["methods"]:
                    out.append(cls_name)
            else:
                for fname, _k, _d, _fc in layout["fields"]:
                    if fname == attr:
                        out.append(cls_name)
                        break
        return out

    def _dyn_dispatch_head(self, recv_tv, what, non_inst_blk, name):
        """Prologue: None check, tag-6 check, then cid + instance from
        the side cell. Returns (b, cid, inst); the current block is the
        dispatch-entry (unterminated). A None box panics with
        CPython's AttributeError (its tag must not be loaded). A
        non-instance receiver jumps to non_inst_blk when given (the
        builtin fallback), else the receiver gate names its type
        (AttributeError: '<type>' object has no attribute '<name>')."""
        b = self.current_builder
        func = self.current_function
        obj = recv_tv[1]
        # None is a null box: its tag must not be loaded. Reading it was
        # a null dereference (SIGSEGV on `x.foo` with x = None), and a
        # null test AFTER a load through the pointer is one LLVM may
        # fold away - the test has to come first.
        null_blk = func.append_basic_block("dyn_null")
        tag_blk = func.append_basic_block("dyn_tag")
        b.cbranch(
            b.icmp_signed(
                "==",
                obj,
                ir.const_(ir.PointerType(self.pyobj.pyobj_type), None),
            ),
            null_blk,
            tag_blk,
        )
        b.position_at_end(null_blk)
        msg = self._create_global_string_with_builder(
            "AttributeError: 'NoneType' object has no attribute '"
            + name
            + "'",
            b,
        )
        self._emit_panic(b, msg)
        b.position_at_end(tag_blk)
        tag = b.load(b.gep(obj, [ir.const_(ir.IntType(32), 0),
                                 ir.const_(ir.IntType(32), 0)]))
        is_inst = b.icmp_signed("==", tag, ir.const_(ir.IntType(32), 6))
        bad = func.append_basic_block("dyn_bad")
        cell = func.append_basic_block("dyn_cell")
        b.cbranch(is_inst, cell, bad)
        b.position_at_end(bad)
        if non_inst_blk is not None:
            b.branch(non_inst_blk)
        else:
            # mask 0: the receiver gate's AttributeError, naming the
            # type the box carries
            self._require_tag(b, obj, 0, name)
            b.unreachable()
        b.position_at_end(cell)
        cid = b.call(self.pyobj_instance_cid, [obj])
        inst = b.call(self.pyobj_instance_ptr, [obj])
        return b, cid, inst
        tag = b.load(b.gep(obj, [ir.const_(ir.IntType(32), 0),
                                 ir.const_(ir.IntType(32), 0)]))
        is_inst = b.icmp_signed("==", tag, ir.const_(ir.IntType(32), 6))
        b.cbranch(is_inst, cell, bad)
        b.position_at_end(bad)
        if non_inst_blk is not None:
            b.branch(non_inst_blk)
        else:
            # mask 0: the gate's own AttributeError, with the type name
            self._require_tag(b, obj, 0, member)
            b.unreachable()
        b.position_at_end(cell)
        cid = b.call(self.pyobj_instance_cid, [obj])
        inst = b.call(self.pyobj_instance_ptr, [obj])
        return b, cid, inst

    def _emit_dyn_attr_read(self, recv_tv, attr):
        b, cid, inst = self._dyn_dispatch_head(
            recv_tv, "getattr (attr " + attr + ")", None, attr
        )
        func = self.current_function
        classes = self._dyn_member_classes(attr, False)
        merge = func.append_basic_block("ga_merge")
        phis = []
        entry = b.block
        for cls_name in classes:
            check = func.append_basic_block("ga_chk")
            body = func.append_basic_block("ga_body")
            nxt = func.append_basic_block("ga_nxt")
            b.position_at_end(entry)
            b.branch(check)
            b.position_at_end(check)
            hit = b.icmp_signed(
                "==", cid,
                ir.const_(ir.IntType(64), self._class_ids[cls_name]),
            )
            b.cbranch(hit, body, nxt)
            b.position_at_end(body)
            layout = self._class_layouts[cls_name]
            for idx, field_tuple in enumerate(layout["fields"]):
                fname, fkind, _d, _fc = field_tuple
                if fname != attr:
                    continue
                slot = self._field_slot(inst, idx, fkind)
                value = b.load(slot)
                if fkind is None:
                    fkind = OBJ
                if _is_inst(fkind) and _fc:
                    # instance fields hold raw pointers; the declared
                    # field class stamps the box's cid
                    boxed = self._box((_inst_kind(_fc), value))
                else:
                    boxed = self._box((fkind, value))
                b.branch(merge)
                phis.append((boxed, b.block))
                break
            entry = nxt
        # no class matched: the receiver box lost its class (a cid=-1
        # stamp) - fail loudly with the attr so the boxing site is
        # findable from the .si line in the panic
        b.position_at_end(entry)
        none_blk = func.append_basic_block("ga_none")
        b.branch(none_blk)
        b.position_at_end(none_blk)
        msg = self._create_global_string_with_builder(
            "AttributeError: no field '" + attr + "'", b
        )
        self._emit_panic(b, msg)
        b.position_at_end(merge)
        if not phis:
            # no class carries the attr: the merge block is dead
            return (
                OBJ,
                ir.const_(ir.PointerType(self.pyobj.pyobj_type), None),
            )
        phi = b.phi(ir.PointerType(self.pyobj.pyobj_type))
        for val, blk in phis:
            phi.add_incoming(val, blk)
        return (OBJ, phi)

    def _emit_dyn_attr_write(self, recv_tv, attr, value_tv):
        b, cid, inst = self._dyn_dispatch_head(
            recv_tv, "setattr (attr " + attr + ")", None, attr
        )
        func = self.current_function
        classes = self._dyn_member_classes(attr, False)
        done = func.append_basic_block("sa_done")
        none_blk = func.append_basic_block("sa_none")
        entry = b.block
        for cls_name in classes:
            check = func.append_basic_block("sa_chk")
            body = func.append_basic_block("sa_body")
            nxt = func.append_basic_block("sa_nxt")
            b.position_at_end(entry)
            b.branch(check)
            b.position_at_end(check)
            hit = b.icmp_signed(
                "==", cid,
                ir.const_(ir.IntType(64), self._class_ids[cls_name]),
            )
            b.cbranch(hit, body, nxt)
            b.position_at_end(body)
            layout = self._class_layouts[cls_name]
            for idx, field_tuple in enumerate(layout["fields"]):
                fname, fkind, _d, _fc = field_tuple
                if fname != attr:
                    continue
                coerced = self._coerce(value_tv, fkind)
                slot = self._field_slot(inst, idx, fkind)
                b.store(coerced[1], slot)
                b.branch(done)
                break
            entry = nxt
        b.position_at_end(entry)
        b.branch(none_blk)
        b.position_at_end(none_blk)
        msg = self._create_global_string_with_builder(
            "AttributeError: no field '" + attr + "'", b
        )
        self._emit_panic(b, msg)
        b.position_at_end(done)
        return (OBJ, ir.const_(ir.PointerType(self.pyobj.pyobj_type), None))

    def _emit_dyn_method_call(self, recv_tv, method_name, args_node,
                              fallback):
        """Class-id dispatch into compiled methods. `fallback` is an
        optional callable emitting the builtin shim when the receiver
        is not an instance or no class matches (set.add vs
        IRBuilder.add share the method name)."""
        func = self.current_function
        merge = func.append_basic_block("mc_merge")
        none_blk = func.append_basic_block("mc_none")
        b, cid, inst = self._dyn_dispatch_head(
            recv_tv,
            "method",
            none_blk if fallback is not None else None,
            method_name,
        )
        classes = self._dyn_member_classes(method_name, True)
        phis = []
        entry = b.block
        inst_i8 = b.bitcast(inst, ir.PointerType(ir.IntType(8)))
        for cls_name in classes:
            check = func.append_basic_block("mc_chk")
            body = func.append_basic_block("mc_body")
            nxt = func.append_basic_block("mc_nxt")
            b.position_at_end(entry)
            b.branch(check)
            b.position_at_end(check)
            hit = b.icmp_signed(
                "==", cid,
                ir.const_(ir.IntType(64), self._class_ids[cls_name]),
            )
            b.cbranch(hit, body, nxt)
            b.position_at_end(body)
            mangled = self._class_layouts[cls_name]["methods"][method_name]
            want = self._class_method_arity(mangled)
            if want is None or want != len(args_node):
                # no compiled body, or an arity that differs from this
                # call site (set.add(x) vs IRBuilder.add(l, r, n)): the
                # class cannot be the receiver's method here
                b.branch(nxt)
                entry = nxt
                continue
            # the callee's own ABI, exactly as a static receiver's call.
            # Arguments used to be boxed whatever the callee took - a
            # compile error for a raw-ABI method ("Type of #2 arg
            # mismatch") - and its raw result rode on unboxed (printed
            # None / <unknown object>)
            res_tv = self._emit_class_method(
                cls_name, mangled, method_name, (INSTANCE, inst_i8),
                args_node)
            # box BEFORE the merge branch: _box emits into the open
            # body block, and the phi must cite that block
            boxed_res = None if res_tv[0] is None else self._box(res_tv)
            b.branch(merge)
            if boxed_res is not None:
                phis.append((boxed_res, b.block))
            entry = nxt
        b.position_at_end(entry)
        b.branch(none_blk)
        b.position_at_end(none_blk)
        result = None
        if fallback is not None:
            # (method_map entry, receiver box): the builtin shim arm.
            # A user class defines a method of this name, so the
            # compile-time gate skipped the call: the receiver is one
            # of those classes (served above) or anything else - and
            # then this is the builtin's method, which refuses a count
            # outside its span with CPython's TypeError. It used to be
            # called regardless, with the argument list truncated or
            # padded with None (set.add() on a set while some class
            # defines a 2-parameter add: pyobj_set_add(s, None)).
            shim_func, arg_count = fallback[0]
            if len(args_node) > arg_count:
                # a longer form of the name (find/startswith with
                # start/end) is the typed rawstr arms' on a str receiver;
                # this arm only holds the map's own shim
                msg = self._create_global_string_with_builder(
                    f"TypeError: {method_name}() with {len(args_node)} "
                    "arguments is not supported on this value", b)
                self._emit_panic(b, msg)
            elif self._method_in_arity(method_name, args_node):
                arg_vals = self._method_shim_args(
                    shim_func, args_node, arg_count)
                result = self._call_method_shim(
                    shim_func, fallback[1], arg_vals, method_name)
            else:
                least, most, label = _arity_span(_METHOD_ARITY, method_name)
                msg = self._create_global_string_with_builder(
                    "TypeError: " + _arity_error(
                        label, least, most, len(args_node)), b)
                self._emit_panic(b, msg)
        if result is not None:
            b.branch(merge)
            phis.append((result, b.block))
        elif fallback is None:
            msg = self._create_global_string_with_builder(
                "AttributeError: no method '" + method_name + "'", b
            )
            self._emit_panic(b, msg)
        b.position_at_end(merge)
        null_obj = ir.const_(ir.PointerType(self.pyobj.pyobj_type), None)
        if not phis:
            return (OBJ, null_obj)
        first_ty = phis[0][0].type
        same_ty = True
        for p in phis:
            if p[0].type != first_ty:
                same_ty = False
        if same_ty:
            phi = b.phi(first_ty)
            for val, blk in phis:
                phi.add_incoming(val, blk)
            return (OBJ, phi)
        # mixed result types: merge as a null (identity-lossy; the .si
        # converter never mixes return kinds on one method name)
        return (OBJ, null_obj)

    def _emit_field_read(self, obj_node: Any, attr: str) -> Tuple[str, Any]:
        """obj.attr where obj is a class instance: offset load. str fields
        copy on read (the instance keeps owning its slot's buffer);
        list/dict fields return the shared pointer - containers are
        reference semantics everywhere in Silu (semantics.md §3), fields
        included."""
        cls = self._class_of_node(obj_node)
        fields = self._class_layouts[cls]["fields"]
        for index, __ftup in enumerate(fields):
            field_name, kind, _default, _fclass = __ftup
            if field_name == attr:
                inst_tv = self._convert_node(obj_node)
                if inst_tv[0] == OBJ:
                    # the callee answers a box (it was compiled with its
                    # dynamic signature: some other call site passes a
                    # dynamic value). The instance hangs off the box's
                    # payload - the dynamic attribute path reads it
                    # there and refuses None. Reading the box itself as
                    # the instance block answered the tag word (6) for
                    # an int field, and crashed on a str field
                    return self._emit_dyn_attr_read(inst_tv, attr)
                inst_ptr = inst_tv[1]
                if inst_tv[0] == I64:
                    # element read off an instance list (toks[i]): the
                    # word is the pointer
                    inst_ptr = self.current_builder.inttoptr(
                        inst_ptr, LLVM_KIND_TYPES[INSTANCE]
                    )
                slot = self._field_slot(inst_ptr, index, kind)
                value = self.current_builder.load(slot)
                if kind == RAWSTR:
                    # copy-on-read: the field slot stays the sole owner
                    value = self.current_builder.call(self.rawstr_copy, [value])
                if kind is None:
                    return (OBJ, value)
                if kind == INSTANCE and _fclass:
                    return (_inst_kind(_fclass), value)
                return (kind, value)
        mangled = self._class_layouts[cls]["methods"].get(attr)
        if mangled is not None:
            # a method referenced as a value: funcref to the compiled
            # function (bound dispatch is static at the call site)
            fn = self.functions.get(mangled) or self.static_funcs.get(
                mangled, (None, None, None)
            )[2]
            if fn is not None:
                return ("func:" + mangled, fn)
        raise AttributeError(f"'{cls}' object has no attribute '{attr}'")

    def _emit_field_write(self, obj_node: Any, attr: str, value_tv: Tuple[str, Any]):
        """obj.attr = value: coerce to the field kind and store. str
        fields drop the old buffer and copy the new one in (the
        RAWSTR->RAWSTR coerce already copies). Container fields store
        the pointer (reference semantics) and never free: rawlist/rawdict
        buffers are process-lifetime everywhere in Silu. A dynamic
        (OBJ) value coerces through the boundary, which copies."""
        cls = self._class_of_node(obj_node)
        fields = self._class_layouts[cls]["fields"]
        for index, __ftup in enumerate(fields):
            field_name, kind, _default, _fclass = __ftup
            if field_name == attr:
                inst_tv = self._convert_node(obj_node)
                if inst_tv[0] == OBJ:
                    # a boxed callee answer: see _emit_field_read
                    self._emit_dyn_attr_write(inst_tv, attr, value_tv)
                    return
                value_tv = self._coerce(value_tv, kind)
                slot = self._field_slot(inst_tv[1], index, kind)
                if kind == RAWSTR:
                    old = self.current_builder.load(slot)
                    self.current_builder.call(self.rawstr_free, [old])
                self.current_builder.store(value_tv[1], slot)
                return
        raise AttributeError(f"'{cls}' object has no field '{attr}'")

    def _emit_field_read_tv(
        self, cls: str, inst_tv: Tuple[str, Any], attr: str
    ) -> Tuple[str, Any]:
        """Field read from an already-evaluated instance value (so
        compound receivers like `get_box().x += 5` evaluate once)."""
        fields = self._class_layouts[cls]["fields"]
        for index, __ftup in enumerate(fields):
            field_name, kind, _default, _fclass = __ftup
            if field_name == attr:
                if inst_tv[0] == OBJ:
                    return self._emit_dyn_attr_read(inst_tv, attr)
                inst_ptr = inst_tv[1]
                if inst_tv[0] == I64:
                    inst_ptr = self.current_builder.inttoptr(
                        inst_ptr, LLVM_KIND_TYPES[INSTANCE]
                    )
                slot = self._field_slot(inst_ptr, index, kind)
                value = self.current_builder.load(slot)
                if kind == RAWSTR:
                    value = self.current_builder.call(self.rawstr_copy, [value])
                if kind is None:
                    return (OBJ, value)
                if kind == INSTANCE and _fclass:
                    return (_inst_kind(_fclass), value)
                return (kind, value)
        raise AttributeError(f"'{cls}' object has no attribute '{attr}'")

    def _emit_field_write_tv(
        self, cls: str, inst_tv: Tuple[str, Any], attr: str,
        value_tv: Tuple[str, Any],
    ):
        """Field write to an already-evaluated instance value."""
        fields = self._class_layouts[cls]["fields"]
        for index, __ftup in enumerate(fields):
            field_name, kind, _default, _fclass = __ftup
            if field_name == attr:
                if inst_tv[0] == OBJ:
                    self._emit_dyn_attr_write(inst_tv, attr, value_tv)
                    return
                inst_ptr = inst_tv[1]
                if inst_tv[0] == I64:
                    inst_ptr = self.current_builder.inttoptr(
                        inst_ptr, LLVM_KIND_TYPES[INSTANCE]
                    )
                value_tv = self._coerce(value_tv, kind)
                slot = self._field_slot(inst_ptr, index, kind)
                if kind == RAWSTR:
                    old = self.current_builder.load(slot)
                    self.current_builder.call(self.rawstr_free, [old])
                self.current_builder.store(value_tv[1], slot)
                return
        raise AttributeError(f"'{cls}' object has no field '{attr}'")

    def _node_contains_call(self, node: Any) -> bool:
        if not isinstance(node, (list, tuple)):
            return False
        if node and node[0] == "call":
            return True
        for child in node[1:]:
            if isinstance(child, (list, tuple)):
                if self._node_contains_call(child):
                    return True
        return False

    def _borrowed_field_str(
        self, base_node: Any, key_node: Any
    ) -> Optional[Tuple[str, Any]]:
        """(RAWSTR, ptr) borrowed from an instance str field for a
        read-only subscript/len within one expression - skips the
        copy-on-read. Only when the key expression is call-free: a call
        could reassign the field (freeing the buffer) mid-expression.
        The borrow never escapes as an owned RAWSTR: the subscript
        paths consume it as a view base or slice source, both of which
        only read it."""
        if not (
            isinstance(base_node, (list, tuple))
            and len(base_node) >= 3
            and base_node[0] == "attribute"
        ):
            return None
        cls = self._class_of_node(base_node[1])
        if cls is None:
            return None
        attr = base_node[2]
        fields = self._class_layouts[cls]["fields"]
        for index, __ftup in enumerate(fields):
            fname, kind, _default, _fclass = __ftup
            if fname == attr and kind == RAWSTR:
                if key_node is not None and self._node_contains_call(key_node):
                    return None
                inst_tv = self._convert_node(base_node[1])
                slot = self._field_slot(inst_tv[1], index, kind)
                return (RAWSTR, self.current_builder.load(slot))
        return None

    def _emit_construct(
        self, class_name: str, args_node: list, kwargs_node: list
    ) -> Tuple[str, Any]:
        """P(a, b) / P(x=a): malloc the field block and store each
        argument coerced to its field kind (dataclass construction:
        positional in declaration order, keywords by name, defaults)."""
        fields = self._class_layouts[class_name]["fields"]
        if len(args_node) > len(fields):
            raise TypeError(
                f"{class_name}() takes at most {len(fields)} arguments "
                f"but {len(args_node)} given"
            )
        bound: Dict[str, Any] = {}
        for __ftup, arg_node in zip(fields, args_node):
            field_name, _kind, _d, _fc = __ftup
            bound[field_name] = arg_node
        for kw_name, kw_value_node in kwargs_node or ():
            field_names = set()
            for f in fields:
                field_names.add(f[0])
            if kw_name not in field_names:
                raise TypeError(
                    f"{class_name}() got an unexpected keyword argument "
                    f"'{kw_name}'"
                )
            if kw_name in bound:
                raise TypeError(
                    f"{class_name}() got multiple values for argument "
                    f"'{kw_name}'"
                )
            bound[kw_name] = kw_value_node

        if kwargs_node:
            field_idx_map: Dict[str, int] = {}
            for index, __ftup in enumerate(fields):
                field_name, _kind, default_node, _fc = __ftup
                field_idx_map[field_name] = index
                if field_name not in bound and default_node is None:
                    raise TypeError(
                        f"{class_name}() missing required argument: "
                        f"'{field_name}'"
                    )
            eval_order = []
            for index, arg_node in enumerate(args_node):
                eval_order.append((index, arg_node))
            for kw_name, kw_value_node in kwargs_node:
                eval_order.append((field_idx_map[kw_name], kw_value_node))
            for index, __ftup in enumerate(fields):
                field_name, _kind, default_node, _fc = __ftup
                if field_name not in bound:
                    eval_order.append((index, default_node))
            eval_vals = []
            for _ in fields:
                eval_vals.append(None)
            for f_idx, v_node in eval_order:
                _fn, f_kind, _fd, _ffc = fields[f_idx]
                eval_vals[f_idx] = self._convert_field_value(
                    f_kind, v_node, False,
                    self._field_elem_class.get((class_name, _fn)),
                    self._field_class.get((class_name, _fn)),
                )
            inst_ptr = self.current_builder.call(
                self.malloc, [ir.const_(ir.IntType(64), 8 * len(fields))]
            )
            for index, __ftup in enumerate(fields):
                _fn, kind, _fd, _fc = __ftup
                self.current_builder.store(
                    eval_vals[index][1],
                    self._field_slot(inst_ptr, index, kind),
                )
            return (_inst_kind(class_name), inst_ptr)

        inst_ptr = self.current_builder.call(
            self.malloc, [ir.const_(ir.IntType(64), 8 * len(fields))]
        )
        for index, __ftup in enumerate(fields):
            field_name, kind, default_node, _fc = __ftup
            value_node = bound.get(field_name, default_node)
            if value_node is None:
                raise TypeError(
                    f"{class_name}() missing required argument: '{field_name}'"
                )
            value_tv = self._convert_field_value(
                kind, value_node, False,
                self._field_elem_class.get((class_name, field_name)),
                self._field_class.get((class_name, field_name)),
            )
            self.current_builder.store(
                value_tv[1], self._field_slot(inst_ptr, index, kind)
            )
        return (_inst_kind(class_name), inst_ptr)

    def _field_kind_of(self, obj_node: Any, attr: str) -> str:
        """The declared kind of a field (raises AttributeError if absent)."""
        cls = self._class_of_node(obj_node)
        for field_name, kind, _default, _fc in self._class_layouts[cls]["fields"]:
            if field_name == attr:
                return kind
        raise AttributeError(f"'{cls}' object has no field '{attr}'")

    def _is_container_literal(self, node: Any) -> bool:
        """A list or dict literal node ([...] / {...}): the one node
        kind whose parts are built, not just read."""
        return (
            isinstance(node, list)
            and len(node) >= 1
            and (node[0] == "list" or node[0] == "dict")
        )

    def _eval_to_kind(self, node: Any, kind: str) -> Tuple[str, Any]:
        """`node` evaluated EXACTLY ONCE, as a value of `kind` - the
        form every "evaluate, then re-coerce to `kind`" site must use.

        A list / dict literal with a Json target is built raw from its
        parts straight away. Evaluating it as a dynamic value first and
        re-coercing afterwards (what `_convert_node_to_kind(node,
        self._convert_node(node), JSON)` used to do) ran every part
        expression a second time: `xs: list[Json] = [[f()]]` printed
        `called` twice, `[[[h()]]]` three times, where CPython and the
        interpreter print it once. Any other node is evaluated once and
        re-coerced, as before."""
        if kind == JSON and self._is_container_literal(node):
            return self._build_json_container(node)
        return self._convert_node_to_kind(node, self._convert_node(node), kind)

    def _build_json_container(self, node: Any) -> Tuple[str, Any]:
        """A list / dict literal as a tagged Json block, built from its
        parts directly (each part once, keys before values): the raw
        container first, then the block that owns it."""
        self._ensure_tagged_runtime()
        if node[0] == "list":
            inner = self._build_raw_list(node[1], RAWLIST_JSON, None)
            return (
                JSON,
                self.current_builder.call(
                    self.tagged_new_ptr,
                    [
                        ir.const_(ir.IntType(32), JSON_TAG_LIST),
                        inner[1],
                    ],
                ),
            )
        raw_ptr = self.current_builder.call(self.rawdict_new, [])
        for pair_node in node[1]:
            key_tv = self._convert_node(pair_node[0])
            val_tv = self._eval_to_kind(pair_node[1], JSON)
            self._rawdict_key_call_tv(
                RAWDICT_SJ, raw_ptr, pair_node[0], key_tv,
                self.rawdict_set, self.rawdict_str_set,
                (self.current_builder.ptrtoint(
                    val_tv[1], ir.IntType(64)
                ),),
                "insert",
            )
        return (
            JSON,
            self.current_builder.call(
                self.tagged_new_ptr,
                [
                    ir.const_(ir.IntType(32), JSON_TAG_DICT),
                    raw_ptr,
                ],
            ),
        )

    def _convert_node_to_kind(
        self, node: Any, value: Tuple[str, Any], kind: str
    ) -> Tuple[str, Any]:
        """Re-coerce an ALREADY-EVALUATED value to a target kind; a
        str constant targetting Json builds the tagged block over a
        copy of the constant (constants re-evaluate harmlessly, calls
        do not - value must be the single evaluation).

        A container literal must come through _eval_to_kind, which
        builds it from its parts once: re-walking it here would
        evaluate every part a second time."""
        if kind == JSON and self._is_container_literal(node):
            # the one way here: a store into a container whose element
            # kind only its evaluation told (`c.xs[0] = [...]`, a field)
            raise NotImplementedError(
                "storing a list or dict literal here would evaluate its"
                " parts twice: the container's element kind is known only"
                " after the container itself is evaluated - bind the"
                " literal to a variable first")
        if (
            kind == JSON
            and isinstance(node, list)
            and len(node) >= 2
            and node[0] == "const"
            and isinstance(node[1], str)
        ):
            self._ensure_tagged_runtime()
            data_ptr = self._create_global_string_with_builder(
                node[1], self.current_builder
            )
            owned = self.current_builder.call(
                self.rawstr_new_copy,
                [data_ptr, ir.const_(ir.IntType(64), _twin_utf8_len(node[1]))],
            )
            block = self.current_builder.call(
                self.tagged_new_ptr,
                [ir.const_(ir.IntType(32), JSON_TAG_STR), owned],
            )
            return (JSON, block)
        return self._coerce(value, kind)

    def _convert_field_value(
        self, kind: str, value_node: Any, defer_str_copy: bool,
        elem_class: Optional[str], field_class: Optional[str],
    ) -> Tuple[str, Any]:
        """Convert a field value node to the field kind. Container
        literals ([1, 2] / {"a": 1}) build raw storage directly - the
        dynamic unbox boundary only covers scalars and str.
        defer_str_copy: the assign path passes True - the RAWSTR->RAWSTR
        eager copy must land AFTER the base-object load (in
        _emit_field_write) to match the Rust plane's byte order. The
        constructor path stores the value directly and keeps the eager
        copy HERE: without it the field would alias the source buffer."""
        if (
            kind in RAWLIST_KINDS
            and isinstance(value_node, list)
            and len(value_node) >= 1
            and value_node[0] == "list"
        ):
            # a list[Class] field: the elements answer to the field's
            # element class (elem_class, the caller's to look up)
            return self._build_raw_list(value_node[1], kind, elem_class)
        if (
            kind in RAWDICT_KINDS
            and isinstance(value_node, list)
            and len(value_node) >= 1
            and value_node[0] == "dict"
        ):
            raw_ptr = self.current_builder.call(self.rawdict_new, [])
            value_kind = RAWDICT_KINDS[kind]
            for pair_node in value_node[1]:
                key_tv = self._convert_node(pair_node[0])
                val_tv = self._coerce(
                    self._convert_node(pair_node[1]), value_kind
                )
                val_bits = val_tv[1]
                if value_kind == F64:
                    val_bits = self.current_builder.bitcast(
                        val_tv[1], ir.IntType(64)
                    )
                if value_kind == JSON or value_kind == RAWSTR:
                    # the set takes i64 slot bits - ptrtoint the buffer
                    # (llvmlite's verifier rejects the raw pointer arg)
                    val_bits = self.current_builder.ptrtoint(
                        val_tv[1], ir.IntType(64)
                    )
                self._rawdict_key_call_tv(
                    kind, raw_ptr,
                    pair_node[0], key_tv,
                    self.rawdict_set, self.rawdict_str_set,
                    (val_bits,),
                    "insert",
                )
            return (kind, raw_ptr)
        # None into a pointer-kind slot (instance/container): the null
        # pointer (`is None` checks it at use sites). A str field is not
        # None-able: every str consumer reads the buffer, so the None
        # literal falls through to _coerce's compile-time refusal.
        is_none_node = value_node is None or (
            isinstance(value_node, list)
            and len(value_node) >= 2
            and value_node[:2] == ["const", None]
        )
        if is_none_node and (
            kind == INSTANCE
            or kind in RAWLIST_KINDS
            or kind in RAWDICT_KINDS
        ):
            return (kind, ir.const_(LLVM_KIND_TYPES[kind], None))
        raw = self._convert_node(value_node)
        if kind == RAWSTR and raw[0] == RAWSTR and defer_str_copy:
            return raw
        if (
            kind == INSTANCE
            and raw[0] == OBJ
            and field_class is not None
            and field_class in self._class_ids
        ):
            # a dynamic value into a field declared with a class: the
            # box must be an instance OF THAT CLASS (_unbox). The tag-only
            # unbox took any instance: one of another class in an
            # `inner: C` field made every `h.inner.x` go through the
            # wrong record
            return (INSTANCE, self._unbox(raw[1], _inst_kind(field_class)))
        return self._coerce(raw, kind)

    def _emit_method_call(
        self, obj_node: Any, method_name: str, args_node: list
    ) -> Tuple[str, Any]:
        """st.m(a) -> P__m(st, a): the instance pointer is the raw first
        argument; the rest follows the callee's ABI (static or dynamic)."""
        cls = self._class_of_node(obj_node)
        if cls is None:
            recv_tv_probe = self._convert_node(obj_node)
            if recv_tv_probe[0] == OBJ:
                return self._emit_dyn_method_call(
                    recv_tv_probe, method_name, args_node, None
                )
            raise AttributeError(
                f"method '{method_name}' on non-instance receiver"
            )
        mangled = self._class_layouts[cls]["methods"].get(method_name)
        if mangled is None:
            raise AttributeError(
                f"'{cls}' object has no attribute '{method_name}'"
            )
        return self._emit_class_method(
            cls, mangled, method_name, self._convert_node(obj_node),
            args_node)

    def _class_method_arity(self, mangled):
        """How many arguments (besides self) a compiled method takes;
        None when the method has no compiled body."""
        if mangled in self.static_funcs:
            return len(self.static_funcs[mangled][0]) - 1
        if mangled not in self.functions:
            return None
        callee_kinds = self._dyn_func_kinds.get(mangled) or \
            self._dynamic_param_kinds(self.function_defs[mangled])
        return len(callee_kinds) - 1

    def _emit_class_method(self, cls, mangled, method_name, inst_tv,
                           args_node):
        """The call of one class's compiled method on a known instance
        value: the instance pointer is the raw first argument, the rest
        follows the callee's ABI (static or dynamic). Shared by a
        static receiver (_emit_method_call) and every class arm of the
        dynamic dispatch (_emit_dyn_method_call)."""
        if mangled in self.static_funcs:
            param_kinds, ret_kind, func = self.static_funcs[mangled]
            # instance-list receivers ride as i64 words; directly-held
            # instances as pointers - coerce to the callee's self ABI
            self_kind = param_kinds[0] if param_kinds else INSTANCE
            if self_kind == I64 and inst_tv[0] not in (I64, OBJ):
                inst_tv = (I64, self.current_builder.ptrtoint(
                    inst_tv[1], ir.IntType(64)
                ))
            elif (
                self_kind not in (I64, OBJ)
                and inst_tv[0] == I64
            ):
                inst_tv = (INSTANCE, self.current_builder.inttoptr(
                    inst_tv[1], LLVM_KIND_TYPES[INSTANCE]
                ))
            if len(args_node) != len(param_kinds) - 1:
                raise TypeError(
                    f"{cls}.{method_name}() takes "
                    f"{len(param_kinds) - 1} arguments but "
                    f"{len(args_node)} given"
                )
            raw_args = [inst_tv[1]]
            syncs = []
            # position 0 is the receiver, for the alias check of the rest
            arg_kinds = [inst_tv[0]]
            for index, arg_node in enumerate(args_node):
                arg_tv = self._convert_node(arg_node)
                arg_kinds.append(arg_tv[0])
                self._refuse_word_arg(arg_node, arg_tv, param_kinds[index + 1])
                list_arg = self._instance_list_arg(
                    arg_node, arg_tv, self.function_defs.get(mangled), index + 1
                )
                raw_args.append(
                    list_arg if list_arg is not None
                    else self._coerce_call_arg(
                        arg_tv, param_kinds[index + 1],
                        self.function_defs.get(mangled), index + 1,
                    )[1]
                )
                self._alias_note(
                    syncs, mangled, index + 1, arg_node, arg_tv,
                    param_kinds[index + 1], raw_args[-1],
                )
            call = self.current_builder.call(func, raw_args)
            for plan in syncs:
                self._alias_sync(plan, arg_kinds, args_node)
            if ret_kind == INSTANCE:
                cls = self._call_ret_class.get(mangled)
                return (_inst_kind(cls) if cls else INSTANCE, call)
            return (ret_kind, call)
        func = self.functions[mangled]
        callee_def = self.function_defs[mangled]
        callee_kinds = (
            self._dyn_func_kinds.get(mangled)
            or self._dynamic_param_kinds(callee_def)
        )
        dyn_self = callee_kinds[0] if callee_kinds else INSTANCE
        if dyn_self == I64 and inst_tv[0] not in (I64, OBJ):
            inst_tv = (I64, self.current_builder.ptrtoint(
                inst_tv[1], ir.IntType(64)
            ))
        elif dyn_self not in (I64, OBJ) and inst_tv[0] == I64:
            inst_tv = (INSTANCE, self.current_builder.inttoptr(
                inst_tv[1], LLVM_KIND_TYPES[INSTANCE]
            ))
        if len(args_node) != len(callee_kinds) - 1:
            raise TypeError(
                f"{cls}.{method_name}() takes {len(callee_kinds) - 1} "
                f"arguments but {len(args_node)} given"
            )
        call_args = [inst_tv[1]]
        writebacks = []
        syncs = []
        # position 0 is the receiver, for the alias check of the rest
        arg_kinds = [inst_tv[0]]
        for index, arg_node in enumerate(args_node):
            expected = callee_kinds[index + 1]
            arg_tv = self._convert_node(arg_node)
            arg_kinds.append(arg_tv[0])
            if expected == OBJ:
                boxed = self._box(arg_tv)
                call_args.append(boxed)
            elif (
                expected == RAWSTR
                and arg_tv[0] == RAWSTR
            ):
                # borrow, don't copy: the callee only reads (a `+=`
                # rebinds via concat); eager-copying here made every
                # recursive call deep-copy the whole string
                call_args.append(arg_tv[1])
            else:
                self._refuse_word_arg(arg_node, arg_tv, expected)
                list_arg = self._instance_list_arg(
                    arg_node, arg_tv, callee_def, index + 1
                )
                call_args.append(
                    list_arg if list_arg is not None
                    else self._coerce_call_arg(
                        arg_tv, expected, callee_def, index + 1
                    )[1]
                )
            # (a copy that the callee may change: see _call_named)
            reads_only = self._alias_note(
                syncs, mangled, index + 1, arg_node, arg_tv, expected,
                call_args[-1],
            )
            if reads_only and expected == OBJ and arg_tv[0] in RAWLIST_KINDS:
                before_len = self.current_builder.call(
                    self.rawlist_len, [arg_tv[1]]
                )
                writebacks.append((arg_node, call_args[-1], before_len))
        result = self.current_builder.call(func, call_args)
        for wb_node, wb_boxed, wb_len in writebacks:
            self._rawlist_writeback(
                wb_node, wb_boxed, self.current_builder, wb_len
            )
        for plan in syncs:
            self._alias_sync(plan, arg_kinds, args_node)
        # a raw-ABI callee returns a raw scalar (dyn-ABI functions
        # return boxes) - labeling a raw i64 as OBJ let _box pass it
        # through unboxed and blow up the consumer
        ret_ann = callee_def[5] if len(callee_def) > 5 else None
        ret_kind = self._annotation_kind(ret_ann)
        # ...but only when the callee's ABI really returns one: a
        # method with an annotated scalar return and a dynamic parameter
        # returns a BOX (`def get(self, k) -> int`), and labelling that
        # box i64 printed the pointer bits (5618294176 instead of 2)
        is_box = _type_text(_type_ret(func.ftype)) == \
            _type_text(LLVM_KIND_TYPES[OBJ])
        if ret_kind in (I64, F64, I1) and not is_box:
            return (ret_kind, result)
        return (OBJ, result)

    def _infer_function_signatures(self):
        """Two-pass cross-function kind propagation.

        Pass 1: an unannotated parameter that is never rebound in the
        body takes the raw kind when every call site in the module
        passes one and the same raw scalar kind for it.
        Pass 2: an unannotated return takes the raw kind when every
        return expression resolves to one and the same kind (params +
        locals inferred). Resolution never uses other functions'
        inferred returns, so recursion and call order stay harmless.
        """
        annotated_ret: Dict[str, str] = {}
        for name, func_def in self.function_defs.items():
            ret_annotation = func_def[5] if len(func_def) > 5 else None
            kind = self._annotation_kind(ret_annotation)
            if kind:
                annotated_ret[name] = kind

        def collect_annotations(stmts: list, sink: Dict[str, str]):
            """ann_assign kinds in a scope (the inference return value
            only carries inferred candidates, so annotated names would
            otherwise be invisible to the resolver)."""
            for stmt in stmts if isinstance(stmts, list) else []:
                if not isinstance(stmt, (list, tuple)) or not stmt:
                    continue
                if (
                    stmt[0] == "ann_assign"
                    and isinstance(stmt[1], str)
                    and len(stmt) >= 4
                ):
                    kind = self._annotation_kind(stmt[3])
                    if kind:
                        sink[stmt[1]] = kind
                elif stmt[0] == "if" and len(stmt) >= 4:
                    collect_annotations(stmt[2], sink)
                    collect_annotations(stmt[3], sink)
                elif stmt[0] == "while" and len(stmt) >= 3:
                    collect_annotations(stmt[2], sink)
                elif stmt[0] == "for" and len(stmt) >= 4:
                    collect_annotations(stmt[3], sink)

        module_annotations: Dict[str, str] = {}
        collect_annotations(self._module_stmt_list, module_annotations)
        module_kinds = self._infer_assign_kinds(self._module_stmt_list, None)
        module_candidates = dict(module_kinds)

        # every call to a known function, scanning into nested
        # expressions (x = f(1) + 2) and all function bodies
        calls: Dict[str, list] = {}
        for name in self.function_defs:
            calls[name] = []

        self._scan_calls(self._module_stmt_list, calls)
        for func_def in self.function_defs.values():
            self._scan_calls(func_def[3] if len(func_def) > 3 else [], calls)

        def rebound_names(stmts: list, sink: set):
            for stmt in stmts if isinstance(stmts, (list, tuple)) else []:
                if not isinstance(stmt, (list, tuple)) or not stmt:
                    continue
                op = stmt[0]
                target_name = _target_name(stmt[1]) if op in (
                    "assign", "ann_assign", "aug_assign"
                ) else None
                if target_name is not None:
                    # an aug-assignment rebinds its target like a plain
                    # one (`x /= 4` is `x = x / 4`): the parameter must
                    # not be pinned to the callers' kind
                    sink.add(target_name)
                elif op in ("tuple_assign", "tuple_unpack") and len(stmt) >= 2:
                    tnames: List[str] = []
                    _bound_names(stmt, tnames)
                    for n in tnames:
                        sink.add(n)
                elif op == "multi_assign" and len(stmt) >= 2:
                    rebound_names(stmt[1], sink)
                elif op == "for" and len(stmt) >= 4:
                    fnames: List[str] = []
                    _bound_names(stmt[1], fnames)
                    for n in fnames:
                        sink.add(n)
                    rebound_names(stmt[3], sink)
                    if len(stmt) >= 5:
                        rebound_names(stmt[4], sink)
                elif op == "if" and len(stmt) >= 4:
                    rebound_names(stmt[2], sink)
                    rebound_names(stmt[3], sink)
                elif op == "while" and len(stmt) >= 3:
                    rebound_names(stmt[2], sink)
                elif op == "match" and len(stmt) >= 3:
                    for case in stmt[2] if isinstance(stmt[2], (list, tuple)) else []:
                        if (
                            isinstance(case, (list, tuple))
                            and len(case) >= 4
                            and case[0] == "match_case"
                        ):
                            caps: List[str] = []
                            _pattern_captures(case[1], caps)
                            for c in caps:
                                sink.add(c)
                            rebound_names(case[3], sink)
                elif op == "func_def":
                    # a nested def rebinds its own name here; its body
                    # is a separate scope
                    if len(stmt) >= 2 and isinstance(stmt[1], str):
                        sink.add(stmt[1])

        def find_returns(stmts: list, sink: list):
            for stmt in stmts if isinstance(stmts, (list, tuple)) else []:
                if not isinstance(stmt, (list, tuple)) or not stmt:
                    continue
                if stmt[0] == "return":
                    sink.append(stmt[1] if len(stmt) > 1 else None)
                elif stmt[0] == "if" and len(stmt) >= 4:
                    find_returns(stmt[2], sink)
                    find_returns(stmt[3], sink)
                elif stmt[0] == "while" and len(stmt) >= 3:
                    find_returns(stmt[2], sink)
                elif stmt[0] == "for" and len(stmt) >= 4:
                    find_returns(stmt[3], sink)
                elif stmt[0] == "match" and len(stmt) >= 3:
                    for case in stmt[2] if isinstance(stmt[2], (list, tuple)) else []:
                        if (
                            isinstance(case, (list, tuple))
                            and len(case) >= 4
                            and case[0] == "match_case"
                        ):
                            find_returns(case[3], sink)

        sigs: Dict[str, Tuple[List[str], Optional[str]]] = {}
        for name, func_def in self.function_defs.items():
            params = func_def[2] if len(func_def) > 2 else []
            param_annotations = func_def[4] if len(func_def) > 4 else ()
            body = func_def[3] if len(func_def) > 3 else []

            rebound: set = set()
            rebound_names(body, rebound)

            param_kinds: List[str] = []
            for index, pname in enumerate(params):
                annotation = (
                    param_annotations[index]
                    if index < len(param_annotations)
                    else None
                )
                kind = self._annotation_kind(annotation)
                if kind is None and pname not in rebound and calls[name]:
                    inferred: Optional[str] = None
                    ok = True
                    for args, keywords in calls[name]:
                        if keywords or len(args) != len(params):
                            ok = False
                            break
                        arg_kind = self._resolve_kind(args[index], module_annotations, module_candidates, annotated_ret)
                        if arg_kind not in (I64, F64, I1, RAWSTR):
                            ok = False
                            break
                        if inferred is None:
                            inferred = arg_kind
                        elif inferred != arg_kind:
                            ok = False
                            break
                    if ok and inferred is not None:
                        kind = inferred
                param_kinds.append(kind if kind is not None else OBJ)

            ret_kind = annotated_ret.get(name)
            if ret_kind is not None:
                # The annotation is the contract: the raw result has no
                # None form, so a path that falls off the end (None in
                # Python) cannot be compiled. It used to return the
                # kind's zero: "" for str, 0 for int, a null pointer
                # for instances and containers (a crash at the first use).
                if not _definitely_returns(body):
                    raise TypeError(
                        f"function '{_source_name(func_def[1] if len(func_def) > 1 else name)}'"
                        f" can fall off the end without returning, but its"
                        f" '-> {_annotation_text(func_def[5] if len(func_def) > 5 else None)}'"
                        " result cannot be None - return on every path or "
                        "annotate '-> object'"
                    )
            if ret_kind is None:
                param_env = _non_obj_param_env(params, param_kinds, False)
                body_annotations: Dict[str, str] = {}
                collect_annotations(body, body_annotations)
                local_kinds = self._infer_assign_kinds(body, param_env)
                body_env = {}
                for _k in param_env:
                    body_env[_k] = param_env[_k]
                for _k in body_annotations:
                    body_env[_k] = body_annotations[_k]
                body_candidates = dict(local_kinds)
                returns: list = []
                find_returns(body, returns)
                inferred_ret: Optional[str] = None
                ok = len(returns) > 0 and _definitely_returns(body)
                for rexpr in returns:
                    if rexpr is None:
                        ok = False  # bare return yields None
                        break
                    rk = self._resolve_kind(rexpr, body_env, body_candidates, annotated_ret)
                    if rk is None:
                        ok = False
                        break
                    if inferred_ret is None:
                        inferred_ret = rk
                    elif inferred_ret != rk:
                        ok = False
                        break
                if ok and inferred_ret is not None:
                    ret_kind = inferred_ret

            sigs[name] = (param_kinds, ret_kind)
        return sigs

    def _dynamic_param_kinds(self, func_def: list) -> List[str]:
        """Parameter kinds for an unannotated function: annotations on
        individual parameters (list[int] etc.) still apply."""
        param_annotations = func_def[4] if len(func_def) > 4 else ()
        kinds = []
        for index, _param in enumerate(func_def[2]):
            annotation = (
                param_annotations[index] if index < len(param_annotations) else None
            )
            kind = self._annotation_kind(annotation)
            if kind is None:
                kind = OBJ
            kinds.append(kind)
        return kinds

    def _collect_ctor_returns(self):
        """Record functions whose every return expression is a
        constructor of one same class - their call results then resolve
        class chains like elem(node, 1).s."""

        def ctor_class_of(expr, depth, param_class, local_class):
            param_class = param_class or {}
            local_class = local_class or {}
            if not isinstance(expr, (list, tuple)) or depth > 8:
                return None
            if (
                isinstance(expr, (list, tuple))
                and len(expr) >= 2
                and expr[0] == "name"
                and isinstance(expr[1], str)
                and expr[1] in local_class
            ):
                return local_class[expr[1]]
            if (
                isinstance(expr, (list, tuple))
                and len(expr) >= 2
                and expr[0] == "name"
                and isinstance(expr[1], str)
                and expr[1] in param_class
            ):
                return param_class[expr[1]]
            if (
                len(expr) >= 2
                and expr[0] == "call"
                and isinstance(expr[1], (list, tuple))
                and len(expr[1]) >= 2
                and expr[1][0] == "name"
                and expr[1][1] in self._class_layouts
            ):
                return expr[1][1]
            if len(expr) >= 3 and expr[0] == "subscript":
                base_cls = ctor_class_of(expr[1], depth + 1, None, local_class)
                if base_cls is None:
                    # a list[Token] variable base
                    if (
                        isinstance(expr[1], (list, tuple))
                        and len(expr[1]) >= 2
                        and expr[1][0] == "name"
                    ):
                        return self._list_elem_class.get(expr[1][1])
                    return None
                # any container field holding instances records its
                # element class; try each container field name
                for __ftup, elem in self._field_elem_class.items():
                    ctor_cls, ctor_fname = __ftup
                    if ctor_cls == base_cls:
                        return elem
                return None
            if len(expr) >= 3 and expr[0] == "attribute":
                base_cls = ctor_class_of(expr[1], depth + 1, None, local_class)
                if base_cls is None:
                    return None
                for fname, fkind, _d, fclass in self._class_layouts[base_cls][
                    "fields"
                ]:
                    if fname == expr[2]:
                        return fclass if fkind == INSTANCE else None
                return None
            return None

        def find_returns(stmts, sink):
            for stmt in stmts if isinstance(stmts, (list, tuple)) else []:
                if not isinstance(stmt, (list, tuple)) or not stmt:
                    continue
                if stmt[0] == "return":
                    sink.append(stmt[1] if len(stmt) > 1 else None)
                elif stmt[0] == "if" and len(stmt) >= 4:
                    find_returns(stmt[2], sink)
                    find_returns(stmt[3], sink)
                elif stmt[0] == "while" and len(stmt) >= 3:
                    find_returns(stmt[2], sink)
                elif stmt[0] == "for" and len(stmt) >= 4:
                    find_returns(stmt[3], sink)
                elif stmt[0] == "match" and len(stmt) >= 3:
                    for case in stmt[2] if isinstance(stmt[2], (list, tuple)) else []:
                        if (
                            isinstance(case, (list, tuple))
                            and len(case) >= 4
                            and case[0] == "match_case"
                        ):
                            find_returns(case[3], sink)

        for func_name, func_def in self.function_defs.items():
            # a written return annotation naming a class wins outright
            # (def elem(node: JValue, i: int) -> JValue)
            ret_ann = func_def[5] if len(func_def) > 5 else None
            if (
                isinstance(ret_ann, (list, tuple))
                and len(ret_ann) >= 3
                and ret_ann[0] == "subscript"
                and isinstance(ret_ann[2], (list, tuple))
                and len(ret_ann[2]) >= 2
                and ret_ann[2][0] == "name"
                and ret_ann[2][1] in self._class_layouts
            ):
                self._call_ret_elem_class[func_name] = ret_ann[2][1]
            if (
                isinstance(ret_ann, (list, tuple))
                and len(ret_ann) >= 2
                and ret_ann[0] == "name"
                and ret_ann[1] in self._class_layouts
            ):
                self._call_ret_class[func_name] = ret_ann[1]
                self._call_ret_class_ann[func_name] = ret_ann[1]
                continue
            returns: list = []
            find_returns(func_def[3] if len(func_def) > 3 else [], returns)
            if not returns:
                continue
            # parameter classes from written annotations (node: JValue)
            param_class = {}
            params = func_def[2] if len(func_def) > 2 else []
            param_annotations = func_def[4] if len(func_def) > 4 else ()
            for index, pname in enumerate(params):
                ann = (
                    param_annotations[index]
                    if index < len(param_annotations)
                    else None
                )
                if (
                    isinstance(ann, list)
                    and len(ann) >= 2
                    and ann[0] == "name"
                    and ann[1] in self._class_layouts
                ):
                    param_class[pname] = ann[1]
            # locals bound to a constructor (`sc = Scope(...)`) give
            # `return sc` the same class treatment as a direct return
            # of the constructor call
            local_binds: Dict[str, str] = {}

            def collect_binds(stmts, sink):
                for stmt in stmts if isinstance(stmts, (list, tuple)) else []:
                    if not isinstance(stmt, (list, tuple)) or not stmt:
                        continue
                    if (
                        stmt[0] == "assign"
                        and isinstance(stmt[1], str)
                        and isinstance(stmt[2], (list, tuple))
                        and len(stmt[2]) >= 2
                        and stmt[2][0] == "call"
                        and isinstance(stmt[2][1], (list, tuple))
                        and len(stmt[2][1]) >= 2
                        and stmt[2][1][0] == "name"
                        and stmt[2][1][1] in self._class_layouts
                    ):
                        sink[stmt[1]] = stmt[2][1][1]
                    elif stmt[0] == "if" and len(stmt) >= 4:
                        collect_binds(stmt[2], sink)
                        collect_binds(stmt[3], sink)
                    elif stmt[0] == "while" and len(stmt) >= 3:
                        collect_binds(stmt[2], sink)
                    elif stmt[0] == "for" and len(stmt) >= 4:
                        collect_binds(stmt[3], sink)

            collect_binds(func_def[3] if len(func_def) > 3 else [], local_binds)
            ctor: Optional[str] = None
            ok = True
            for expr in returns:
                cls = ctor_class_of(expr, 0, param_class, local_binds)
                if cls is None:
                    ok = False
                    break
                if ctor is None:
                    ctor = cls
                elif ctor != cls:
                    ok = False
                    break
            if ok and ctor is not None:
                self._call_ret_class[func_name] = ctor

    def _create_function_declarations(self):
        """Create raw-ABI functions for annotated ones, PyObject otherwise.

        Cross-function inference (call sites + return expressions) can
        promote an unannotated function to the raw ABI the same way
        written annotations do; a function that stays dynamic-return
        still gets raw-typed parameters when inference proves them.
        """
        self._inferred_sigs = self._infer_function_signatures()
        self._collect_ctor_returns()
        for func_name, func_def in self.function_defs.items():
            # sigs merge written annotations with inference results
            param_kinds, ret_kind = self._inferred_sigs[func_name]
            if ret_kind is not None and _all_non_obj(param_kinds):
                param_types = []
                for k in param_kinds:
                    param_types.append(LLVM_KIND_TYPES[_kind_llvm_key(k)])
                func_ty = ir.FunctionType(
                    LLVM_KIND_TYPES[_kind_llvm_key(ret_kind)], param_types, False
                )
                func = ir.func_(self.module, func_ty, func_name)
                # module-private + inline hint: the recursive-descent
                # clusters (parsers etc.) only pay off inlined.
                # @export lifts to external linkage (C ABI: the
                # signature already IS the C signature)
                if (
                    len(func_def) > 6
                    and func_def[6] == "export"
                ):
                    self._exported_funcs.add(func_name)
                else:
                    func.linkage = "internal"
                    # ...up to the size where always-inline turns a
                    # cluster of helpers into copies of copies (ir_size)
                    if ir_size(func_def[3]) <= ALWAYSINLINE_MAX_IR_NODES:
                        func.attributes.add("alwaysinline")
                self.static_funcs[func_name] = (param_kinds, ret_kind, func)
            else:
                dyn_kinds = param_kinds
                self._dyn_func_kinds[func_name] = dyn_kinds
                param_types = []
                for kind in dyn_kinds:
                    if kind != OBJ:
                        param_types.append(LLVM_KIND_TYPES[kind])
                    else:
                        param_types.append(
                            ir.PointerType(self.pyobj.pyobj_type)
                        )
                func_ty = ir.FunctionType(
                    ir.PointerType(self.pyobj.pyobj_type), param_types, False
                )
                func = ir.func_(self.module, func_ty, func_name)
                # module-private: enables IPO on the boxed cluster too
                # (small enough that alwaysinline would bloat; LLVM's
                # regular inliner decides)
                func.linkage = "internal"
                self.functions[func_name] = func
        # PObj-ABI thunks for static functions referenced as values:
        # the funcref table only dispatches box-compatible functions,
        # so a raw-ABI target rides as a thunk that unboxes/re-boxes.
        # Created before the table so thunk indices are stable.
        for _vname in sorted(self._static_value_references()):
            if _vname in self.static_funcs:
                _pk, _rk, _fn = self.static_funcs[_vname]
                _ok = True
                for _k in _pk:
                    if _k not in (OBJ, I64, F64, I1, RAWSTR):
                        _ok = False
                if _rk not in (OBJ, I64, F64, I1, RAWSTR):
                    _ok = False
                if _ok:
                    self._static_thunks[_vname] = self._emit_fnref_thunk(
                        _vname, _pk, _rk, _fn
                    )
        # funcref dispatch table: every dynamic-ABI function with an
        # all-PObj* signature.  Built here, at declaration time, so the
        # indices in funcref boxes (module-level statements convert
        # first) and the dispatch arms (emitted during body generation)
        # always agree.
        self._fn_table = []
        pyobj_ptr_ty = ir.PointerType(self.pyobj.pyobj_type)
        # eligibility by KIND (rawstr/rawlist/instance share the i8* ABI,
        # so the LLVM type alone cannot pick the dispatch-arm unbox):
        # boxed and scalar params are dispatchable, container/instance
        # params are not
        _FNREF_OK_KINDS = (OBJ, I64, F64, I1, RAWSTR)
        for _name, fn in self.functions.items():
            ret_ty = _type_ret(fn.ftype)
            if ret_ty is None:
                ret_ty = fn.ftype.ret
            if not (ret_ty is pyobj_ptr_ty or ret_ty == pyobj_ptr_ty):
                continue
            p_kinds = self._dyn_func_kinds.get(_name, None)
            if p_kinds is None:
                p_kinds = [OBJ] * len(fn.args)
            # a method's raw self pointer (i8* first arg, INSTANCE kind)
            # rides the funcref box, never a call argument - it must not
            # disqualify the entry
            _skip0 = len(fn.args) > 0 and _type_text(fn.args[0].type) == "i8*"
            all_ok = True
            for _ki, k in enumerate(p_kinds):
                if _ki == 0 and _skip0:
                    continue
                if k not in _FNREF_OK_KINDS:
                    all_ok = False
            if all_ok:
                self._fn_table.append(fn)
        # thunks are all-PObj by construction (no comprehension in the
        # flat subset, so no list concat here)
        for _tn, _tf in self._static_thunks.items():
            self._fn_table.append(_tf)

    def _generate_function_bodies(self):
        # eligibility must be structural (not str()-based): under the
        # Silu interpreter the twin's TypeInfo instances str() to their
        # repr, and the text comparison would never match
        self._twin_is_pyobj = self.pyobj.pyobj_type
        # the module body is converted: its names have their kinds. A
        # function's scope copy replaces the kinds of the names it
        # rebinds, so the alias-call analysis reads a module-level
        # name's kind from this snapshot (see _alias_module_kind)
        self._module_kinds = dict(self.var_kinds)
        for func_name, func_def in self.function_defs.items():
            if func_name in self.static_funcs:
                param_kinds, ret_kind, func = self.static_funcs[func_name]
                self._generate_typed_function_body(
                    func, func_def, param_kinds, ret_kind
                )
            else:
                func = self.functions[func_name]
                self._generate_dynamic_function_body(func, func_def)

    def _generate_typed_function_body(
        self,
        func: ir.Function,
        func_def: list,
        param_kinds: List[str],
        ret_kind: str,
    ):
        entry_block = func.append_basic_block("entry")
        old_function = self.current_function
        old_builder = self.current_builder
        old_scope_locals = self._scope_local_vars
        old_scope_rebound = self._scope_rebound
        old_borrowed = self._borrowed_strs
        old_owned = self._owned_strs
        old_variables = self.variables.copy()
        old_kinds = dict(self.var_kinds)
        old_ret = self.current_ret_kind
        old_ret_elem = self.current_ret_elem_class
        old_ret_class = self.current_ret_class_ann
        old_inferred = self._inferred_kinds
        old_var_class = self._var_class
        old_list_elem_class = self._list_elem_class
        old_funcref_var = self._funcref_var
        old_comp_retired = self._comp_retired

        self.current_function = func
        self.current_builder = ir.builder_(entry_block)
        self.current_ret_kind = ret_kind
        self.current_ret_elem_class = self._call_ret_elem_class.get(func_def[1])
        self.current_ret_class_ann = self._call_ret_class_ann.get(func_def[1])
        self._funcref_var = {}
        # the fresh targets this body's comprehensions retire are its own
        # (the module's are in _module_comp_retired, by name)
        self._comp_retired = {}
        # llvmlite names restart per function: stale tracking entries
        # from a previous function would alias same-named SSA values in
        # this one and free live buffers (wat2wasm's float files hit
        # exactly that as shim double-free)
        self._owned_str_fresh.clear()
        self._owned_view_parent.clear()
        self._word_class.clear()
        self._list_class.clear()
        old_cursor_kinds = self.cursor_kinds
        old_cursor_slots = self._cursor_slots
        param_annotations = func_def[4] if len(func_def) > 4 else ()
        param_kind_env: Dict[str, str] = {}
        for index, pname in enumerate(func_def[2]):
            ann_node = (
                param_annotations[index]
                if index < len(param_annotations) else None
            )
            param_kind_env[pname] = self._annotation_kind(ann_node) or OBJ
        self.cursor_kinds = self._infer_cursors(
            func_def[3], self._param_shared_names(), param_kind_env
        )
        self._cursor_slots = {}
        self._inferred_kinds = self._infer_assign_kinds(
            func_def[3],
            _non_obj_param_env(func_def[2], param_kinds, False),
        )
        # keep module-level variables visible (they act as globals);
        # remember which names are function-local so we can pop them on
        # exit - a local kind must never leak into other functions
        self._scope_depth = self._scope_depth + 1
        if self._scope_depth == 1:
            self._module_vars = set(self.variables.keys())
        self.variables = dict(self.variables)
        self.var_kinds = dict(self.var_kinds)
        self._var_class = dict(self._var_class)
        # the list[Class] records are this scope's own from here: a
        # local `items: list[C]` must not answer for a module-level
        # `items` converted later (the class record made its elements
        # instances - a field read off an int)
        self._list_elem_class = dict(self._list_elem_class)
        self._scope_local_vars = set()
        self._borrowed_strs = set()
        self._owned_strs = set()
        self._forget_module_bindings(func_def)

        for index, param_name in enumerate(func_def[2]):
            kind = param_kinds[index]
            # parameters always shadow: delete any inherited entry so
            # _declare_var allocates a fresh function-local slot
            self.variables.pop(param_name, None)
            self.var_kinds.pop(param_name, None)
            if kind == INSTANCE:
                # instance params carry their class (self via the
                # method table, others via written annotations) so a
                # later box stamps the right class id
                ann = (
                    param_annotations[index]
                    if index < len(param_annotations) else None
                )
                pcls = None
                if index == 0:
                    pcls = self._method_class.get(func.name)
                if pcls is None and (
                    isinstance(ann, list)
                    and len(ann) >= 2
                    and ann[0] == "name"
                    and ann[1] in self._class_layouts
                ):
                    pcls = ann[1]
                if pcls:
                    self._var_class[param_name] = pcls
            self._declare_var(param_name, kind)
            self.current_builder.store(func.args[index], self.variables[param_name])
            if kind == RAWSTR:
                # the caller passed its buffer by reference (borrow)
                self._borrowed_strs.add(param_name)

        # methods: bind the self parameter's class for attribute access
        method_class = self._method_class.get(func.name)
        if method_class is not None and func_def[2]:
            self._var_class[func_def[2][0]] = method_class
        # class-annotated parameters (st: JointState) bind their class too
        for index, pname in enumerate(func_def[2]):
            ann = (
                param_annotations[index] if index < len(param_annotations) else None
            )
            if (
                isinstance(ann, list)
                and len(ann) >= 2
                and ann[0] == "name"
                and ann[1] in self._class_layouts
            ):
                self._var_class[pname] = ann[1]
        self._record_param_list_classes(
            func_def[2], param_annotations, param_kinds
        )

        self._unbound_flags = {}
        for name in _bind_checks(func_def[3], func_def[2], None):
            self._declare_unbound_flag(name)

        for stmt in func_def[3]:
            self._convert_statement(stmt)
            if self.current_builder.block.is_terminated:
                break

        # An unterminated block here is unreachable code - the exit of a
        # `while True:` loop with no break: _infer_function_signatures
        # refuses a raw-ABI function that can fall off the end. It still
        # needs a terminator of the return type.
        if not self.current_builder.block.is_terminated:
            self._emit_local_rawstr_drops()
            if ret_kind == RAWSTR:
                # missing return: an empty owned string, never a null
                # pointer (slots must stay dereferenceable)
                empty_ptr = self._create_global_string("")
                self.current_builder.ret(
                    self.current_builder.call(
                        self.rawstr_new_copy,
                        [empty_ptr, ir.const_(ir.IntType(64), 0)],
                    )
                )
            else:
                if ret_kind == INSTANCE:
                    # missing return: a null instance pointer
                    self.current_builder.ret(
                        ir.const_(LLVM_KIND_TYPES[INSTANCE], None)
                    )
                elif ret_kind in RAWLIST_KINDS or ret_kind in RAWDICT_KINDS:
                    # missing return: an empty raw container
                    self.current_builder.ret(
                        ir.const_(LLVM_KIND_TYPES[ret_kind], None)
                    )
                else:
                    zero = {
                        I64: ir.const_(ir.IntType(64), 0),
                        F64: ir.const_(ir.DoubleType(), 0.0),
                        I1: ir.const_(ir.IntType(1), 0),
                    }[ret_kind]
                    self.current_builder.ret(zero)

        self.current_function = old_function
        self.current_builder = old_builder
        self.variables = old_variables
        self._scope_local_vars = old_scope_locals
        self._scope_rebound = old_scope_rebound
        self._borrowed_strs = old_borrowed
        self._owned_strs = old_owned
        self.var_kinds = old_kinds
        self.current_ret_kind = old_ret
        self.current_ret_elem_class = old_ret_elem
        self.current_ret_class_ann = old_ret_class
        self._inferred_kinds = old_inferred
        self._var_class = old_var_class
        self._list_elem_class = old_list_elem_class
        self._funcref_var = old_funcref_var
        self._comp_retired = old_comp_retired
        self.cursor_kinds = old_cursor_kinds
        self._cursor_slots = old_cursor_slots
        self._scope_depth = self._scope_depth - 1

    def _generate_dynamic_function_body(self, func: ir.Function, func_def: list):
        """PyObject-ABI function body (unannotated functions)."""
        entry_block = func.append_basic_block("entry")
        old_function = self.current_function
        old_builder = self.current_builder
        old_scope_locals = self._scope_local_vars
        old_scope_rebound = self._scope_rebound
        old_borrowed = self._borrowed_strs
        old_owned = self._owned_strs
        old_variables = self.variables.copy()
        old_kinds = dict(self.var_kinds)
        old_ret = self.current_ret_kind
        old_ret_elem = self.current_ret_elem_class
        old_ret_class = self.current_ret_class_ann
        old_inferred = self._inferred_kinds
        old_var_class = self._var_class
        old_list_elem_class = self._list_elem_class
        old_funcref_var = self._funcref_var
        old_comp_retired = self._comp_retired

        self.current_function = func
        self.current_builder = ir.builder_(entry_block)
        self.current_ret_kind = None
        self.current_ret_elem_class = None
        self.current_ret_class_ann = None
        self._funcref_var = {}
        self._comp_retired = {}
        self._owned_str_fresh.clear()
        self._owned_view_parent.clear()
        self._word_class.clear()
        self._list_class.clear()
        old_cursor_kinds = self.cursor_kinds
        old_cursor_slots = self._cursor_slots
        self.cursor_kinds = self._infer_cursors(
            func_def[3],
            self._param_shared_names(),
            {},
        )
        self._cursor_slots = {}
        self._scope_depth = self._scope_depth + 1
        if self._scope_depth == 1:
            self._module_vars = set(self.variables.keys())
        self.variables = dict(self.variables)
        self.var_kinds = dict(self.var_kinds)
        self._var_class = dict(self._var_class)
        # the list[Class] records are this scope's own (see the typed
        # body generator)
        self._list_elem_class = dict(self._list_elem_class)
        self._scope_local_vars = set()
        self._borrowed_strs = set()
        self._owned_strs = set()
        self._forget_module_bindings(func_def)

        # methods: bind the self parameter's class for attribute access
        method_class = self._method_class.get(func_def[1])
        if method_class is not None and func_def[2]:
            self._var_class[func_def[2][0]] = method_class
        # class-annotated parameters (st: JointState) bind their class too
        dyn_param_annotations = func_def[4] if len(func_def) > 4 else ()
        for index, pname in enumerate(func_def[2]):
            ann = (
                dyn_param_annotations[index]
                if index < len(dyn_param_annotations)
                else None
            )
            if (
                isinstance(ann, list)
                and len(ann) >= 2
                and ann[0] == "name"
                and ann[1] in self._class_layouts
            ):
                self._var_class[pname] = ann[1]

        param_kinds_dyn = self._dyn_func_kinds.get(
            func_def[1], self._dynamic_param_kinds(func_def)
        )
        self._inferred_kinds = self._infer_assign_kinds(
            func_def[3],
            _non_obj_param_env(func_def[2], param_kinds_dyn, True),
        )
        for index, param_name in enumerate(func_def[2]):
            if index < len(func.args):
                kind = param_kinds_dyn[index]
                if kind != OBJ:
                    # raw-ABI parameter: store the value in a typed alloca
                    param_alloca = self.current_builder.alloca(
                        LLVM_KIND_TYPES[kind], None, param_name
                    )
                    self.current_builder.store(func.args[index], param_alloca)
                    self.variables[param_name] = param_alloca
                    if kind == RAWSTR:
                        # the caller passed its buffer by reference
                        self._borrowed_strs.add(param_name)
                    if kind == INSTANCE:
                        # _var_class (bound above) classes the slot so
                        # every load re-stamps the box's cid
                        pcls = self._var_class.get(param_name)
                        kind = _inst_kind(pcls) if pcls else INSTANCE
                    self.var_kinds[param_name] = kind
                    continue
                param_alloca = self.current_builder.alloca(
                    ir.PointerType(self.pyobj.pyobj_type), None, param_name
                )
                self.current_builder.store(func.args[index], param_alloca)
                self.variables[param_name] = param_alloca
                self.var_kinds[param_name] = OBJ

        self._record_param_list_classes(
            func_def[2], dyn_param_annotations, param_kinds_dyn
        )

        self._unbound_flags = {}
        for name in _bind_checks(func_def[3], func_def[2], None):
            self._declare_unbound_flag(name)

        try:
            for stmt in func_def[3]:
                self._convert_statement(stmt)
                if self.current_builder.block.is_terminated:
                    break
        except NotImplementedError as _e:
            raise NotImplementedError(
                f"in function '{func_def[1]}': {_e}"
            ) from None

        if not self.current_builder.block.is_terminated:
            self._emit_local_rawstr_drops()
            null_val = ir.const_(ir.PointerType(self.pyobj.pyobj_type), None)
            self.current_builder.ret(null_val)

        self.current_function = old_function
        self.current_builder = old_builder
        self.variables = old_variables
        self._scope_local_vars = old_scope_locals
        self._scope_rebound = old_scope_rebound
        self._borrowed_strs = old_borrowed
        self._owned_strs = old_owned
        self.var_kinds = old_kinds
        self.current_ret_kind = old_ret
        self.current_ret_elem_class = old_ret_elem
        self.current_ret_class_ann = old_ret_class
        self._inferred_kinds = old_inferred
        self._var_class = old_var_class
        self._list_elem_class = old_list_elem_class
        self._funcref_var = old_funcref_var
        self._comp_retired = old_comp_retired
        self.cursor_kinds = old_cursor_kinds
        self._cursor_slots = old_cursor_slots
        self._scope_depth = self._scope_depth - 1

    # ================== statement / expression dispatch ==================

    def _convert_toplevel(self, node: Any) -> Tuple[str, Any]:
        return self._convert_node_scoped(node, True)

    def _convert_node(self, node: Any) -> Tuple[str, Any]:
        return self._convert_node_scoped(node, False)

    def _convert_node_scoped(self, node: Any, skip_func_defs: bool) -> Tuple[str, Any]:
        """Convert an IR node, returning a TypedValue (kind, llvm value)."""
        if not isinstance(node, list) or len(node) == 0:
            return (OBJ, ir.const_(ir.PointerType(self.pyobj.pyobj_type), None))

        op = node[0]
        null_obj = ir.const_(ir.PointerType(self.pyobj.pyobj_type), None)

        if op == "line":
            # statement-position marker: remember the source line so a
            # runtime panic further down can name it
            self.current_builder.store(
                ir.const_(ir.IntType(64), node[1]), self.line_global
            )
            return (OBJ, null_obj)

        if op == "mark_bound":
            # _bind_checks put it after a statement that made each of
            # these locals definite on every path: from here their flag
            # says "bound"
            for name in node[1]:
                flag = self._unbound_flags.get(name)
                if flag is not None:
                    self.current_builder.store(
                        ir.const_(ir.IntType(1), 0), flag
                    )
            return (OBJ, null_obj)

        if op == "module":
            body = node[1] if len(node) > 1 else []
            self._alias_module_body = body
            self._inferred_kinds = self._infer_assign_kinds(
                body,
                None,
            )
            self._declare_module_flags(body)
            for stmt in body:
                if self.current_builder.block.is_terminated:
                    # a raise ended the module's code at the statement
                    # before. The statements below are still converted
                    # - a class defined after it is registered by them -
                    # in a block no edge reaches. (They used to be
                    # appended after the terminator: a module-level
                    # `raise` followed by one more statement was IR
                    # clang refuses.)
                    self.current_builder.position_at_end(
                        self.current_function.append_basic_block("mod_dead")
                    )
                self._convert_statement_scoped(stmt, skip_func_defs)
            return (OBJ, null_obj)

        if op == "funcref":
            # a nested function referenced as a VALUE (the front end
            # lifted it to module level): resolved like a module function
            # named as a value - dynamic-ABI targets ride as themselves,
            # static ones as their PObj-ABI thunk. Looking in the
            # dynamic table alone refused every annotated nested def
            # (an unannotated lambda happened to pass)
            mangled = node[1]
            fn = self.functions.get(mangled)
            if fn is None:
                fn = self._static_thunks.get(mangled)
            if fn is None:
                if mangled in self.static_funcs:
                    raise NotImplementedError(
                        f"'{mangled}' used as a value (call it or access "
                        "a member)"
                    )
                raise NameError(f"funcref to unknown function '{mangled}'")
            return ("func:" + mangled, fn)

        if op == "const" or op == "const_b":
            value = node[1]
            if value is None:
                return (OBJ, null_obj)
            kind = self._const_kind(value)
            if kind is None and isinstance(value, (tuple, list, dict)):
                # (), [] and {} literals-as-constants degrade to the
                # dynamic runtime constructors
                if isinstance(value, dict):
                    obj = self.current_builder.call(self.create_dict, [])
                    for k, v in value.items():
                        key_tv = self._convert_node(["const", k])
                        val_tv = self._convert_node(["const", v])
                        self.current_builder.call(
                            self.dict_set,
                            [obj, self._box(key_tv), self._box(val_tv)],
                        )
                    return (OBJ, obj)
                obj = self.current_builder.call(self.create_list, [])
                for element in value:
                    elem_tv = self._convert_node(["const", element])
                    self.current_builder.call(
                        self.list_append, [obj, self._box(elem_tv)]
                    )
                return (OBJ, obj)
            if kind == I1:
                return (I1, ir.const_(ir.IntType(1), value))
            if kind == I64:
                # i64 is the shared integer domain: a literal outside
                # it would silently wrap bitwise (Python's bigint masks
                # this on the interpreter side). Bounds as literals -
                # 2**63 would itself overflow i64 on the native plane
                if value < -9223372036854775808 or value > 9223372036854775807:
                    raise ValueError(
                        f"integer literal out of i64 range: {value}"
                    )
                return (I64, ir.const_(ir.IntType(64), value))
            if kind == F64:
                return (F64, ir.const_(ir.DoubleType(), value))
            str_len = len(value.encode('utf-8'))  # bytes, matches the utf-8 global
            str_ptr = self._create_global_string(value)
            return (
                OBJ,
                self.current_builder.call(
                    self.create_str, [str_ptr, ir.const_(ir.IntType(32), str_len)]
                ),
            )

        if op == "name":
            self._check_name_read(node)
            if node[1] in self._char_aliases:
                # live char-view alias: replay the window (register
                # arithmetic, no allocation)
                _str_name, str_tv, index_slot = self._char_aliases[node[1]]
                index = self.current_builder.load(index_slot)
                return self._emit_char_view(str_tv[1], index)
            return self._note_classed_list(
                node, self._instance_word_read(node[1], self._load_var(node[1]))
            )

        if op == "class_def" or op == "enum_def":
            # layouts/enums and methods were registered in the
            # collection pass; nothing to emit at statement position
            return (OBJ, null_obj)

        if op == "attribute" and len(node) >= 3:
            # enum member: Color.RED folds to its i64 constant
            if (
                isinstance(node[1], list)
                and len(node[1]) >= 2
                and node[1][0] == "name"
                and node[1][1] in self._enums
            ):
                table = self._enums[node[1][1]]
                if node[2] in table:
                    return (I64, ir.const_(ir.IntType(64), table[node[2]]))
                raise AttributeError(
                    f"'{node[1][1]}' has no member '{node[2]}'"
                )
            # a chained receiver (x.m().f) never reaches the method-call
            # emitter, which is where missing methods are caught - check
            # the receiver's methods here too
            self._check_receiver_methods(node[1])
            if self._class_of_node(node[1]) is not None:
                return self._note_classed_list(
                    node, self._emit_field_read(node[1], node[2])
                )
            recv_tv = self._convert_node(node[1])
            if recv_tv[0] == OBJ:
                return self._emit_dyn_attr_read(recv_tv, node[2])
            if recv_tv[0] in _SCALAR_NAMES or recv_tv[0] == RAWSTR:
                # a value of a known scalar or str kind carries no
                # attribute: CPython's text (`t = xs[0]; t = 7; t.x` used
                # to be "attribute '.x' is not supported on i64" - and
                # with the stale class record, a read of the address)
                raise AttributeError(
                    f"'{_SCALAR_NAMES.get(recv_tv[0], 'str')}' object has "
                    f"no attribute '{node[2]}'"
                )
            raise NotImplementedError(
                "attribute '." + str(node[2]) + "' is not supported on "
                + str(recv_tv[0])
            )

        if op == "attribute_aug_assign" and len(node) >= 5:
            op_str = node[3]
            if isinstance(op_str, str) and op_str.endswith("="):
                op_str = op_str[:-1]
            cls = self._class_of_node(node[1])
            if cls is not None and op_str == "+":
                # `obj.items += rhs` on a list[Class] field
                self._refuse_aug_into_instance_list(
                    self._field_elem_class.get((cls, node[2])), node[4]
                )
            if cls is not None:
                is_bare_name = (
                    isinstance(node[1], (list, tuple))
                    and len(node[1]) >= 2
                    and node[1][0] == "name"
                )
                if is_bare_name and not self._node_contains_call(node[4]):
                    current = self._emit_field_read(node[1], node[2])
                    rhs = self._convert_node(node[4])
                    self._refuse_none_binop(
                        op_str + "=", current, rhs, None, node[4]
                    )
                    # the current value is a FIELD (no instance word)
                    result = self._typed_binop(
                        op_str, current, rhs, None, node[4]
                    )
                    self._emit_field_write(node[1], node[2], result)
                else:
                    inst_tv = self._convert_node(node[1])
                    current = self._emit_field_read_tv(cls, inst_tv, node[2])
                    rhs = self._convert_node(node[4])
                    self._refuse_none_binop(
                        op_str + "=", current, rhs, None, node[4]
                    )
                    # the current value is a FIELD (no instance word)
                    result = self._typed_binop(
                        op_str, current, rhs, None, node[4]
                    )
                    self._emit_field_write_tv(cls, inst_tv, node[2], result)
            else:
                recv_tv = self._convert_node(node[1])
                if recv_tv[0] != OBJ:
                    raise NotImplementedError(
                        "augmented attribute assignment is only supported "
                        "on class instances"
                    )
                current = self._emit_dyn_attr_read(recv_tv, node[2])
                rhs = self._convert_node(node[4])
                result = self._typed_binop(op_str, current, rhs, None, node[4])
                self._emit_dyn_attr_write(recv_tv, node[2], result)
            return (OBJ, null_obj)

        if op in ("assign", "ann_assign"):
            return self._conv_assign(node, op, null_obj)

        if op == "aug_assign":
            return self._conv_aug_assign(node, op, null_obj)

        if op == "-" and len(node) == 2:
            # unary minus (checked before the binary dispatch); a
            # constant operand folds at compile time (Python's
            # arbitrary precision, then the i64/f64 store wraps) - the
            # runtime 0-x path both panics on INT64_MIN and turns -0.0
            # into +0.0
            if (
                isinstance(node[1], list)
                and len(node[1]) == 2
                and node[1][0] == "const"
                and isinstance(node[1][1], (int, float))
                and not isinstance(node[1][1], bool)
            ):
                folded = -node[1][1]
                if isinstance(folded, int):
                    return (
                        I64,
                        ir.const_(ir.IntType(64), folded),
                    )
                return (F64, ir.const_(ir.DoubleType(), folded))
            operand = self._convert_node(node[1])
            # -None: CPython's TypeError (the boxed unary minus read the
            # null operand's tag word, SIGTRAP)
            self._refuse_none_node(
                node[1], "bad operand type for unary -: 'NoneType'"
            )
            if self._operand_is_instance(operand, node[1]):
                # an instance has no unary minus (no operator
                # overloading): the i64 coercion below negated its heap
                # ADDRESS. A field read (`-c.x`) is an int and never
                # gets here; a dynamic operand takes the boxed path.
                raise TypeError(
                    "bad operand type for unary -: '"
                    + self._operand_type_name(operand, node[1]) + "'"
                )
            if operand[0] == OBJ:
                boxed = self._box(operand)
                return (OBJ, self._create_unary_minus(boxed))
            if operand[0] == F64:
                # fmul by -1.0, not fsub(0, x): 0.0 - 0.0 is +0.0 and
                # would lose -0.0's sign bit (Python's -0.0)
                return (
                    F64,
                    self.current_builder.fmul(
                        operand[1], ir.const_(ir.DoubleType(), -1.0)
                    ),
                )
            _, value = self._coerce(operand, I64)
            if not self.checks:
                return (
                    I64,
                    self.current_builder.sub(ir.const_(ir.IntType(64), 0), value),
                )
            pair = self.current_builder.call(
                self.ssub_overflow,
                [
                    ir.const_(ir.IntType(64), 0),
                    value,
                ],
            )
            return (I64, self._overflow_checked(pair, "sub"))

        if op == "**" and len(node) >= 3:
            left = self._convert_node(node[1])
            right = self._convert_node(node[2])
            self._refuse_none_binop("**", left, right, node[1], node[2])
            return self._typed_pow(left, right, node[1], node[2])

        if (
            op in ("+", "-", "*", "/", "//", "%", "|", "&", "^", "<<", ">>")
            and len(node) >= 3
        ):
            left = self._convert_node(node[1])
            right = self._convert_node(node[2])
            if op == "+" and left[0] != RAWSTR and right[0] != RAWSTR:
                # const str operands make this a string concatenation
                # even when both sides boxed: route it through the raw
                # concat so t = "ab" + "cd" never round-trips pyobj_add
                def is_str_const(operand_node) -> bool:
                    return (
                        isinstance(operand_node, list)
                        and len(operand_node) >= 2
                        and operand_node[0] == "const"
                        and isinstance(operand_node[1], str)
                    )

                if is_str_const(node[1]) or is_str_const(node[2]):
                    # before the pre-coercion: an instance operand is
                    # CPython's TypeError, not the coercion's
                    self._refuse_instance_binop(
                        op, left, right, node[1], node[2]
                    )
                    l_view = left[0] == RAWCHAR_VIEW
                    r_view = right[0] == RAWCHAR_VIEW
                    left = self._coerce(left, RAWSTR)
                    right = self._coerce(right, RAWSTR)
                    # P9: a view operand's char1 was coerced here, ahead
                    # of the concat arm's temp-return - register it so
                    # the arm's owned-pass frees it once the concat has
                    # copied the bytes (user phase only, mirroring the
                    # _unbox registration gate)
                    if self._owned_user_phase == 1:
                        if l_view:
                            self._owned_fresh_add(
                                self._owned_str_fresh, left[1].name
                            )
                        if r_view:
                            self._owned_fresh_add(
                                self._owned_str_fresh, right[1].name
                            )
            self._refuse_none_binop(op, left, right, node[1], node[2])
            return self._typed_binop(op, left, right, node[1], node[2])

        if op in ("==", "!=", "<", "<=", ">", ">="):
            # s[i] <op> "<const>" must fuse BEFORE evaluating the
            # subscript, otherwise the char is materialized anyway
            fused = self._rawstr_at_eq_fusion(op, None, None, node[1], node[2])
            if fused is not None:
                return fused

        if op in ("==", "!=", "<", "<=", ">", ">="):
            left = self._convert_node(node[1])
            right = self._convert_node(node[2])
            return self._typed_compare(op, left, right, node[1], node[2])

        if op in ("is", "is not") and len(node) >= 3:
            # identity: x is None / x is not None is the sanctioned use
            # (instances are pointers; null = None)
            left = self._convert_node(node[1])
            right = self._convert_node(node[2])
            # an instance word (an element of a list[Class], a name bound
            # from one) is the instance here: identity is the pointers'
            if self._word_value_class(left) is not None:
                left = (INSTANCE, self.current_builder.inttoptr(
                    left[1], LLVM_KIND_TYPES[INSTANCE]
                ))
            if self._word_value_class(right) is not None:
                right = (INSTANCE, self.current_builder.inttoptr(
                    right[1], LLVM_KIND_TYPES[INSTANCE]
                ))

            def is_null(tv):
                # a typed pointer slot holds None as a null pointer
                # (`x: str = None` stores null): test the pointer itself.
                # Boxing first handed the null to rawstr_to_pystr and
                # crashed on `x is None`.
                if _is_inst(tv[0]):
                    return self.current_builder.icmp_signed(
                        "==", tv[1], self._inst_null
                    )
                if (
                    tv[0] == RAWSTR
                    or tv[0] in RAWLIST_KINDS
                    or tv[0] in RAWDICT_KINDS
                ):
                    return self.current_builder.icmp_signed(
                        "==", tv[1], self._raw_null
                    )
                boxed = self._box(tv)
                return self.current_builder.icmp_signed(
                    "==", boxed, self._pyobj_null
                )

            left_is_none = (
                node[1] is None
                or (isinstance(node[1], list) and node[1][:2] == ["const", None])
            )
            right_is_none = (
                node[2] is None
                or (isinstance(node[2], list) and node[2][:2] == ["const", None])
            )
            # x is None / x is not None: the NON-None side carries the
            # nullness test (comparing the None literal against itself
            # would be a constant true)
            if right_is_none or left_is_none:
                result = is_null(left) if right_is_none else is_null(right)
            elif (
                isinstance(node[2], list)
                and len(node[2]) >= 2
                and node[2][0] == "const"
                and isinstance(node[2][1], bool)
            ):
                result = self._is_bool_singleton(left, node[2][1])
            elif (
                isinstance(node[1], list)
                and len(node[1]) >= 2
                and node[1][0] == "const"
                and isinstance(node[1][1], bool)
            ):
                result = self._is_bool_singleton(right, node[1][1])
            elif _is_inst(left[0]) and _is_inst(right[0]):
                result = self.current_builder.icmp_signed("==", left[1], right[1])
            elif ((left[0] in (OBJ, None) or _is_inst(left[0]))
                    and (right[0] in (OBJ, None) or _is_inst(right[0]))):
                # identity on boxed/instance values: fresh tag-6 cells
                # wrap every crossing, so compare through the identity
                # runtime (instance pointers for tag-6 pairs, raw box
                # pointers otherwise)
                lhs = left[1]
                rhs = right[1]
                if _is_inst(left[0]):
                    lhs = self._box(left)
                if _is_inst(right[0]):
                    rhs = self._box(right)
                result = self.current_builder.call(
                    self.pyobj_identity_eq, [lhs, rhs]
                )
            elif left[0] == I64 and right[0] == I64:
                # Python `is` on ints is identity-implementational; Silu
                # treats it as value equality for machine ints (the only
                # stable meaning on an unboxed representation)
                result = self.current_builder.icmp_signed("==", left[1], right[1])
            else:
                raise NotImplementedError(
                    "'is' is supported for None checks and instance identity"
                )
            if op == "is not":
                result = self.current_builder.not_(result)
            return (I1, result)

        if op in ("in", "not in") and len(node) >= 3:
            return self._typed_contains(op, node[1], node[2])

        if op == "not":
            operand = self._convert_node(node[1])
            cond = self._to_i1_cond(operand)
            return (I1, self.current_builder.not_(cond))

        if op in ("and", "or"):
            return self._convert_bool_chain(op, node[1:])

        if op == "if_expr":
            cond = self._to_i1_cond(self._convert_node(node[1]))
            then_block = self.current_function.append_basic_block("iexpr_then")
            else_block = self.current_function.append_basic_block("iexpr_else")
            merge_block = self.current_function.append_basic_block("iexpr_merge")
            self.current_builder.cbranch(cond, then_block, else_block)

            self.current_builder.position_at_end(then_block)
            then_val = self._convert_node(node[2])
            then_terminated = self.current_builder.block.is_terminated
            then_pred = self.current_builder.block

            self.current_builder.position_at_end(else_block)
            else_val = self._convert_node(node[3])
            else_terminated = self.current_builder.block.is_terminated
            else_pred = self.current_builder.block

            self.current_builder.position_at_end(merge_block)
            if then_terminated and else_terminated:
                # both arms diverge - the merge is dead code
                return (OBJ, null_obj)
            common = then_val[0] if then_val[0] == else_val[0] else OBJ
            phi_type = (
                LLVM_KIND_TYPES[_kind_llvm_key(common)]
                if common != OBJ
                else ir.PointerType(self.pyobj.pyobj_type)
            )
            slot = self._entry_alloca(phi_type, "iexpr_val")
            # store each live arm's coerced value in a continuation block
            # chained off the arm's real predecessor, then load in merge
            if not then_terminated:
                then_store = self.current_function.append_basic_block(
                    "iexpr_then_s"
                )
                self.current_builder.position_at_end(then_pred)
                self.current_builder.branch(then_store)
                self.current_builder.position_at_end(then_store)
                self.current_builder.store(
                    self._coerce(then_val, common)[1], slot
                )
                self.current_builder.branch(merge_block)
            if not else_terminated:
                else_store = self.current_function.append_basic_block(
                    "iexpr_else_s"
                )
                self.current_builder.position_at_end(else_pred)
                self.current_builder.branch(else_store)
                self.current_builder.position_at_end(else_store)
                self.current_builder.store(
                    self._coerce(else_val, common)[1], slot
                )
                self.current_builder.branch(merge_block)

            self.current_builder.position_at_end(merge_block)
            return self._note_classed_list(
                node, (common, self.current_builder.load(slot))
            )

        if op == "call":
            return self._convert_call(node)

        if op == "if":
            if len(node) >= 4:
                cond = self._to_i1_cond(self._convert_node(node[1]))
                then_block = self.current_function.append_basic_block("if_then")
                else_block = self.current_function.append_basic_block("if_else")
                merge_block = self.current_function.append_basic_block("if_merge")
                self.current_builder.cbranch(cond, then_block, else_block)

                self.current_builder.position_at_end(then_block)
                for stmt in node[2]:
                    self._convert_statement(stmt)
                    if self.current_builder.block.is_terminated:
                        break
                if not self.current_builder.block.is_terminated:
                    self.current_builder.branch(merge_block)

                self.current_builder.position_at_end(else_block)
                for stmt in node[3]:
                    self._convert_statement(stmt)
                    if self.current_builder.block.is_terminated:
                        break
                if not self.current_builder.block.is_terminated:
                    self.current_builder.branch(merge_block)

                self.current_builder.position_at_end(merge_block)
            return (OBJ, null_obj)

        if op == "while":
            if len(node) >= 3:
                cond_block = self.current_function.append_basic_block("while_cond")
                body_block = self.current_function.append_basic_block("while_body")
                end_block = self.current_function.append_basic_block("while_end")
                self.current_builder.branch(cond_block)

                self.current_builder.position_at_end(cond_block)
                cond = self._to_i1_cond(self._convert_node(node[1]))
                self.current_builder.cbranch(cond, body_block, end_block)

                self.loop_break_blocks.append(end_block)
                self.loop_continue_blocks.append(cond_block)
                self.current_builder.position_at_end(body_block)
                for stmt in node[2]:
                    self._convert_statement(stmt)
                    if self.current_builder.block.is_terminated:
                        break
                self.loop_break_blocks.pop()
                self.loop_continue_blocks.pop()
                if not self.current_builder.block.is_terminated:
                    self.current_builder.branch(cond_block)

                self.current_builder.position_at_end(end_block)
            return (OBJ, null_obj)

        if op == "break":
            if self.loop_break_blocks:
                self.current_builder.branch(self.loop_break_blocks[-1])
            return (OBJ, null_obj)

        if op == "continue":
            if self.loop_continue_blocks:
                self.current_builder.branch(self.loop_continue_blocks[-1])
            return (OBJ, null_obj)

        if op == "raise":
            # the only sanctioned raise: SystemExit(code) terminates the
            # process with that status
            value_node = node[1] if len(node) > 1 else None
            if (
                isinstance(value_node, (list, tuple))
                and len(value_node) >= 3
                and value_node[0] == "call"
                and isinstance(value_node[1], (list, tuple))
                and len(value_node[1]) >= 2
                and value_node[1][0] == "name"
                and value_node[1][1] == "SystemExit"
            ):
                code = self._coerce(
                    self._convert_node(value_node[2][0])
                    if value_node[2]
                    else (I64, ir.const_(ir.IntType(64), 1)),
                    I64,
                )[1]
                self._emit_local_rawstr_drops()
                code_i32 = self.current_builder.trunc(code, ir.IntType(32))
                self.current_builder.call(self.exit_func, [code_i32])
                self.current_builder.unreachable()
                return (OBJ, null_obj)
            # raise X(msg): Rust panic! shape - print "X: msg" and
            # exit(1); the exception object never propagates
            if (
                isinstance(value_node, (list, tuple))
                and len(value_node) >= 3
                and value_node[0] == "call"
                and isinstance(value_node[1], (list, tuple))
                and len(value_node[1]) >= 2
                and value_node[1][0] == "name"
            ):
                exc_name = value_node[1][1]
                exc_args = value_node[2]
                if exc_args:
                    prefix = self._create_global_string(exc_name + ": ")
                else:
                    prefix = self._create_global_string(exc_name)
                self.current_builder.call(self.printf, [prefix])
                for index, arg_node in enumerate(exc_args):
                    if index > 0:
                        sep = self._create_global_string(" ")
                        self.current_builder.call(self.printf, [sep])
                    boxed = self._box(self._convert_node(arg_node))
                    if boxed is not None:
                        self.current_builder.call(self.pyobj_print, [boxed])
                nl = self._create_global_string("\n")
                self.current_builder.call(self.printf, [nl])
                self._emit_local_rawstr_drops()
                self.current_builder.call(
                    self.exit_func, [ir.const_(ir.IntType(32), 1)]
                )
                self.current_builder.unreachable()
                return (OBJ, null_obj)
            raise NotImplementedError(
                "only 'raise SystemExit(code)' and 'raise X(msg)' "
                "are supported"
            )

        if op == "for":
            if len(node) >= 4:
                return self._convert_for(node)
            return (OBJ, null_obj)

        if op == "func_def":
            return (OBJ, null_obj)

        if op == "return":
            self._emit_loop_str_cleanups()
            if self.current_ret_kind is not None:
                value = self._convert_node(node[1]) if len(node) > 1 else None
                if value is None:
                    if self.current_ret_kind == RAWSTR:
                        self._emit_local_rawstr_drops()
                        empty_ptr = self._create_global_string("")
                        self.current_builder.ret(
                            self.current_builder.call(
                                self.rawstr_new_copy,
                                [empty_ptr, ir.const_(ir.IntType(64), 0)],
                            )
                        )
                        return (RAWSTR, null_obj)
                    zero = {
                        I64: ir.const_(ir.IntType(64), 0),
                        F64: ir.const_(ir.DoubleType(), 0.0),
                        I1: ir.const_(ir.IntType(1), 0),
                    }[self.current_ret_kind]
                    self._emit_local_rawstr_drops()
                    self.current_builder.ret(zero)
                    return (OBJ, null_obj)
                if self.current_ret_elem_class is not None:
                    ret_cls = self.current_ret_elem_class
                    if not self._list_is_class(node[1], ret_cls):
                        if value[0] != OBJ or self._is_none_node(node[1]):
                            # the callers go by the annotation (the element
                            # class of the result is on record): a list of
                            # ints returned here made their first field
                            # read fault
                            raise TypeError(
                                f"cannot return a list whose elements are not "
                                f"known to be {ret_cls} from a function "
                                f"annotated -> list[{ret_cls}]"
                            )
                        # a dynamic list: every element is an instance of
                        # the class or a run-time TypeError
                        value = (RAWLIST_I, self._pylist_instance_words(
                            self.current_builder, value[1], ret_cls
                        ))
                if (
                    self.current_ret_kind == INSTANCE
                    and value[0] == OBJ
                    and self.current_ret_class_ann in self._class_ids
                ):
                    # a dynamic value returned to a `-> C`: it must be an
                    # instance OF THAT CLASS (_unbox) - the callers go by
                    # the annotation; the tag-only unbox took any instance
                    value = (INSTANCE, self._unbox(
                        value[1], _inst_kind(self.current_ret_class_ann)
                    ))
                coerced = self._coerce(value, self.current_ret_kind)
                self._emit_local_rawstr_drops()
                self.current_builder.ret(coerced[1])
                return coerced
            # dynamic function: box and return the PyObject (drops run
            # after the value is boxed - boxing copies out)
            if len(node) > 1 and node[1] is not None:
                value = self._convert_node(node[1])
                boxed = self._box(value)
                self._emit_local_rawstr_drops()
                self.current_builder.ret(boxed)
            else:
                self._emit_local_rawstr_drops()
                self.current_builder.ret(null_obj)
            return (OBJ, null_obj)

        if op == "list":
            element_nodes = node[1] if len(node) > 1 else []
            # An unannotated list is a dynamic container even when every
            # element is an instance.  The raw pointer-array representation
            # is reserved for list[Class] annotations; boxing it through the
            # int-list path would turn each tag-6 instance into the int 6.
            list_obj = self.current_builder.call(self.create_list, [])
            for elem_node in element_nodes:
                elem = self._convert_node(elem_node)
                self.current_builder.call(self.list_append, [list_obj, self._box(elem)])
            return (OBJ, list_obj)

        if op == "dict":
            dict_obj = self.current_builder.call(self.create_dict, [])
            for pair_node in node[1] if len(node) > 1 else []:
                key = self._convert_node(pair_node[0])
                value = self._convert_node(pair_node[1])
                self.current_builder.call(
                    self.dict_set, [dict_obj, self._box(key), self._box(value)]
                )
            return (OBJ, dict_obj)

        if op == "tuple":
            # tag-9 box (list struct, tuple semantics): the tag is what
            # print/repr/== read at runtime - print((1, 2)) must be
            # (1, 2), not [1, 2]
            tuple_obj = self.current_builder.call(self.create_tuple, [])
            for elem_node in node[1] if len(node) > 1 else []:
                elem = self._convert_node(elem_node)
                self.current_builder.call(
                    self.list_append, [tuple_obj, self._box(elem)]
                )
            return (OBJ, tuple_obj)

        if op == "set":
            # a tag-8 set box (list struct, set semantics): literal
            # construction dedups (Python semantics)
            set_obj = self.current_builder.call(self.create_set, [])
            for elem_node in node[1] if len(node) > 1 else []:
                elem = self._box(self._convert_node(elem_node))
                self.current_builder.call(self.pyobj_set_add, [set_obj, elem])
            return (OBJ, set_obj)

        if op == "subscript":
            return self._conv_subscript(node, op, null_obj)

        if op == "subscript_assign":
            return self._conv_subscript_assign(node, op, null_obj)

        if op == "delete":
            # del obj[key]: raw dicts tombstone natively; everything else
            # goes through the dynamic dict_pop (KeyError when missing,
            # matching Python's del). del name is rejected loudly.
            if len(node) < 3:
                raise NotImplementedError("Delete of Name not supported")
            obj_tv = self._convert_node(node[1])
            if obj_tv[0] in RAWDICT_KINDS:
                self._refuse_none_str_key(obj_tv[0], node[2])
                self._rawdict_key_call(
                    obj_tv[0], obj_tv[1],
                    node[2],
                    self.rawdict_del, self.rawdict_str_del,
                    (),
                    "raise",
                )
                return (OBJ, null_obj)
            if obj_tv[0] in RAWLIST_KINDS:
                # del l[i] on a typed list: bounds-checked, the tail
                # shifts, a str element is freed. This used to box
                # the list and run dict_pop on the copy - a SIGSEGV.
                index = self._int_operand(node[2])[1]
                self.current_builder.call(
                    self.rawlist_str_delete_at
                    if obj_tv[0] == RAWLIST_S
                    else self.rawlist_delete_at,
                    [obj_tv[1], index],
                )
                return (OBJ, null_obj)
            obj = self._box(obj_tv)
            key = self._box(self._convert_node(node[2]))
            # one ABI for every dynamic container: dict -> pop with a
            # null default (KeyError on a miss), list -> index delete
            self.current_builder.call(
                self.pyobj_delete_dispatch,
                [obj, key],
            )
            return (OBJ, null_obj)

        if op == "match":
            self._convert_match(node)
            return (OBJ, null_obj)

        if op == "tuple_assign":
            if len(node) >= 3:
                targets = node[1]
                value_node = node[2]
                if (
                    isinstance(value_node, list)
                    and len(value_node) >= 2
                    and value_node[0] == "tuple"
                ):
                    elements = value_node[1] if len(value_node) > 1 else []
                    # CPython raises on a literal arity mismatch; this
                    # arm used to skip the surplus side silently
                    if len(elements) != len(targets):
                        raise ValueError(
                            f"unpacking mismatch: {len(elements)} values "
                            f"into {len(targets)} targets")
                    evaluated = []
                    owned_copies = set()
                    for index, e in enumerate(elements):
                        tv = self._convert_node(e)
                        if tv[0] == RAWSTR:
                            # A str element converts to the BORROWED
                            # pointer of its source slot. The per-target
                            # stores below free each target's previous
                            # buffer - which may be the very buffer a
                            # later element still points at (a, b = b, a
                            # read freed memory and lost b's content).
                            # Every string value becomes its own buffer
                            # BEFORE any store; a RAWSTR target then takes
                            # that copy directly.
                            tv = (
                                RAWSTR,
                                self.current_builder.call(
                                    self.rawstr_copy, [tv[1]]
                                ),
                            )
                            owned_copies.add(index)
                        evaluated.append(tv)
                    for index, target in enumerate(targets):
                        tv = evaluated[index]
                        kind = self.var_kinds.get(target, OBJ)
                        if kind == RAWSTR and tv[0] == RAWSTR:
                            self._declare_var(target, kind)
                            self._store_rawstr(target, tv[1])
                            continue
                        if kind == I64 and _is_inst(tv[0]) and (
                            self._var_class.get(target) is not None
                        ):
                            # a name holding instance words takes its
                            # new instance as the word
                            self._word_slot_store(target, tv)
                            continue
                        if kind is not None:
                            self._refuse_known_kind(elements[index], kind)
                            self._refuse_int_word(elements[index], tv, kind)
                            # an unpack is a binding: the target's class
                            # record follows the element (`t = xs[0];
                            # t, n = 7, 1` kept it, and `t.x` then read
                            # the address 7)
                            self._rebind_class_record(
                                target, elements[index], tv, kind
                            )
                        coerced = self._coerce(tv, kind)
                        if index in owned_copies:
                            # boxed (an independent copy of the bytes) or
                            # otherwise converted from our private buffer
                            self.current_builder.call(
                                self.rawstr_free, [tv[1]]
                            )
                        self._declare_var(target, kind)
                        if kind == RAWSTR:
                            self._store_rawstr(target, coerced[1])
                        else:
                            self.current_builder.store(
                                coerced[1], self.variables[target]
                            )
                else:
                    # general iterable: box and subscript per target
                    boxed = self._box(self._convert_node(value_node))
                    # CPython raises ValueError when the lengths differ;
                    # surplus values used to be dropped silently
                    actual = self.current_builder.call(
                        self.pyobj_len, [boxed]
                    )
                    actual_n = self._load_number_as_i64(
                        self.current_builder, actual
                    )
                    self._panic_if(
                        self.current_builder.icmp_signed(
                            "!=", actual_n,
                            ir.const_(ir.IntType(64), len(targets)),
                        ),
                        "ValueError: unpacking mismatch",
                    )
                    for index, target in enumerate(targets):
                        idx_obj = self.current_builder.call(
                            self.create_int,
                            [ir.const_(ir.IntType(64), index)],
                        )
                        elem = self.current_builder.call(
                            self.pyobj_subscript, [boxed, idx_obj]
                        )
                        kind = self.var_kinds.get(target, OBJ)
                        if kind is None:
                            kind = OBJ
                        self._rebind_class_record(target, None, (OBJ, elem), kind)
                        coerced = self._coerce((OBJ, elem), kind)
                        self._declare_var(target, kind)
                        if kind == RAWSTR:
                            # the slot takes the coercion's fresh buffer
                            # and drops its previous one
                            self._store_rawstr(target, coerced[1])
                        else:
                            self.current_builder.store(
                                coerced[1], self.variables[target]
                            )
            return (OBJ, null_obj)

        if op in ("list_comp", "dict_comp", "set_comp") and len(node) >= 3:
            return self._conv_comprehension(node, op)

        if op == "chained_compare" and len(node) >= 2:
            # a <= b < c: pairwise compares over shared operands, ANDed.
            # Evaluated the way CPython does it: left to right, every
            # operand once, and the chain stops at the first false link
            # - `5 < f(2) < f(3)` calls f(2) only. The eager form
            # (every operand up front, one block) called f(3) too, and
            # panicked on a `1 / 0` CPython never reaches.
            pairs = node[1]
            result_ptr = self._entry_alloca(ir.IntType(1), 'cc_result')
            end_block = self.current_function.append_basic_block("cc_end")
            left_tv = self._convert_node(pairs[0][1])
            for index in range(len(pairs)):
                pair = pairs[index]
                right_tv = self._convert_node(pair[2])
                link_tv = self._typed_compare(
                    pair[0], left_tv, right_tv, pair[1], pair[2],
                )
                link_i1 = self._coerce(link_tv, I1)[1]
                left_tv = right_tv
                if index == len(pairs) - 1:
                    self.current_builder.store(link_i1, result_ptr)
                    self.current_builder.branch(end_block)
                    break
                # false link: the answer is False, the rest is not
                # evaluated (the compare and its operands stay in the
                # block that dominates the continuation)
                finish_block = self.current_function.append_basic_block(
                    "cc_finish"
                )
                next_block = self.current_function.append_basic_block(
                    "cc_next"
                )
                self.current_builder.cbranch(link_i1, next_block, finish_block)
                self.current_builder.position_at_end(finish_block)
                self.current_builder.store(
                    ir.const_(ir.IntType(1), 0), result_ptr
                )
                self.current_builder.branch(end_block)
                self.current_builder.position_at_end(next_block)
            self.current_builder.position_at_end(end_block)
            result = self.current_builder.load(result_ptr)
            return (I1, result)

        if op == "multi_assign" and len(node) >= 2:
            # Chained assignment (a = b = expr): CPython evaluates the
            # shared RHS ONCE before any target expression (subscript
            # index, attribute base), then assigns left-to-right.
            sub_stmts = node[1]
            rhs_node = None
            for sub_stmt in sub_stmts:
                if isinstance(sub_stmt, (list, tuple)) and len(sub_stmt) >= 3:
                    sub_op = sub_stmt[0]
                    if sub_op == "assign" or sub_op == "tuple_assign":
                        rhs_node = sub_stmt[2]
                        break
                    if sub_op == "subscript_assign" and len(sub_stmt) >= 4:
                        rhs_node = sub_stmt[3]
                        break
            # Pure compile-time funcref or None literal: no side effects
            # or aliasing, and _conv_assign needs the literal shape
            # directly (funcref registration, typed None null-slot check
            # and "None cannot be used as str" compile-time refusal).
            is_direct_rhs = (
                rhs_node is None
                or (
                    isinstance(rhs_node, (list, tuple))
                    and len(rhs_node) == 2
                    and rhs_node[0] == "funcref"
                )
                or (
                    isinstance(rhs_node, (list, tuple))
                    and len(rhs_node) >= 2
                    and rhs_node[0] == "const"
                    and rhs_node[1] is None
                )
            )
            if is_direct_rhs:
                for sub_stmt in sub_stmts:
                    self._convert_statement(sub_stmt)
                return (OBJ, null_obj)

            # Inspect target container kinds so typed list/dict chains
            # share one raw container (and untyped chains box a raw
            # return value once so all targets alias the same PyObject).
            target_raw_kinds: List[str] = []
            all_same_raw = True
            has_assign_target = False
            for sub_stmt in sub_stmts:
                if not (
                    isinstance(sub_stmt, (list, tuple)) and len(sub_stmt) >= 3
                ):
                    continue
                sub_op = sub_stmt[0]
                if sub_op == "assign" and isinstance(sub_stmt[1], str):
                    has_assign_target = True
                    tk = self.var_kinds.get(sub_stmt[1])
                    if tk is None:
                        tk = self._inferred_kinds.get(sub_stmt[1])
                    if tk in RAWLIST_KINDS or tk in RAWDICT_KINDS:
                        if tk not in target_raw_kinds:
                            target_raw_kinds.append(tk)
                    else:
                        all_same_raw = False
                elif sub_op in ("assign", "subscript_assign", "tuple_assign"):
                    has_assign_target = True
                    all_same_raw = False
            common_raw_kind = (
                target_raw_kinds[0]
                if has_assign_target
                and all_same_raw
                and len(target_raw_kinds) == 1
                else None
            )
            # Also handle mixed targets when one target is a raw
            # container kind that _unbox cannot construct from OBJ
            # (list[float], dict[...]): building that raw kind once lets
            # the raw target store it directly and OBJ targets box it.
            only_raw_kind = (
                target_raw_kinds[0]
                if len(target_raw_kinds) == 1
                and target_raw_kinds[0] not in (RAWLIST_I, RAWLIST_S)
                else None
            )
            build_raw_kind = common_raw_kind or only_raw_kind

            self._multi_rhs_seq = self._multi_rhs_seq + 1
            tmp_name = "multi_rhs " + str(self._multi_rhs_seq)
            rhs_is_raw_lit = (
                build_raw_kind is not None
                and isinstance(rhs_node, (list, tuple))
                and len(rhs_node) >= 1
                and (
                    (
                        build_raw_kind in RAWLIST_KINDS
                        and (
                            rhs_node[0] == "list"
                            or (
                                rhs_node[0] == "*"
                                and len(rhs_node) >= 3
                                and isinstance(rhs_node[1], (list, tuple))
                                and len(rhs_node[1]) >= 1
                                and rhs_node[1][0] == "list"
                            )
                        )
                    )
                    or (
                        build_raw_kind in RAWDICT_KINDS
                        and rhs_node[0] == "dict"
                    )
                )
            )
            if rhs_is_raw_lit:
                self._declare_var(tmp_name, build_raw_kind)
                self._conv_assign(
                    ["assign", tmp_name, rhs_node, None], "assign", null_obj
                )
            else:
                rhs_inst_cls = self._class_of_node(rhs_node)
                rhs_ctor_cls = self._constructor_call_class(rhs_node)
                rhs_tv = self._convert_node(rhs_node)
                rhs_kind = rhs_tv[0]
                if rhs_kind is None:
                    rhs_kind = OBJ
                if rhs_tv[1] is None:
                    self._declare_var(tmp_name, OBJ)
                    self.current_builder.store(
                        null_obj, self.variables[tmp_name]
                    )
                else:
                    if rhs_kind == RAWCHAR_VIEW:
                        rhs_tv = self._coerce(rhs_tv, RAWSTR)
                        rhs_kind = RAWSTR
                    if rhs_kind == RAWSTR:
                        is_borrowed = (
                            isinstance(rhs_node, (list, tuple))
                            and len(rhs_node) >= 2
                            and rhs_node[0] == "name"
                        ) or rhs_tv[1].name in self._borrowed_str_results
                        if is_borrowed:
                            rhs_tv = self._coerce(rhs_tv, RAWSTR)
                        elif rhs_tv[1].name in self._owned_str_fresh:
                            self._owned_fresh_del(
                                self._owned_str_fresh, rhs_tv[1].name
                            )
                        self._declare_var(tmp_name, RAWSTR)
                        self._store_rawstr(tmp_name, rhs_tv[1])
                    elif rhs_inst_cls is not None and rhs_kind == I64:
                        # instance-list element (toks[0]) rides as i64
                        # word; promote to INSTANCE so every target
                        # aliases it with its class metadata intact
                        inst_ptr = self.current_builder.inttoptr(
                            rhs_tv[1], LLVM_KIND_TYPES[INSTANCE]
                        )
                        self._var_class[tmp_name] = rhs_inst_cls
                        self._declare_var(tmp_name, INSTANCE)
                        self.current_builder.store(
                            inst_ptr, self.variables[tmp_name]
                        )
                    elif _is_inst(rhs_kind):
                        cls = (
                            rhs_ctor_cls
                            or _kind_cls(rhs_kind)
                            or rhs_inst_cls
                        )
                        if cls:
                            self._var_class[tmp_name] = cls
                        self._declare_var(tmp_name, INSTANCE)
                        self.current_builder.store(
                            rhs_tv[1], self.variables[tmp_name]
                        )
                    elif isinstance(rhs_kind, str) and rhs_kind.startswith(
                        "func:"
                    ):
                        boxed_fn = self._box(rhs_tv)
                        self._declare_var(tmp_name, OBJ)
                        self.current_builder.store(
                            boxed_fn, self.variables[tmp_name]
                        )
                    elif (
                        (
                            rhs_kind in RAWLIST_KINDS
                            or rhs_kind in RAWDICT_KINDS
                        )
                        and rhs_kind != RAWDICT_SJ
                        and rhs_kind not in target_raw_kinds
                    ):
                        # No target expects this raw container kind
                        # (e.g. untyped `a = b = mk_list()`): box once
                        # so all targets alias the same PyObject.
                        boxed_c = self._box(rhs_tv)
                        self._declare_var(tmp_name, OBJ)
                        self.current_builder.store(
                            boxed_c, self.variables[tmp_name]
                        )
                    else:
                        self._declare_var(tmp_name, rhs_kind)
                        self.current_builder.store(
                            rhs_tv[1], self.variables[tmp_name]
                        )

            tmp_ref = ["name", tmp_name]
            for sub_stmt in sub_stmts:
                if isinstance(sub_stmt, (list, tuple)) and len(sub_stmt) >= 3:
                    sub_op = sub_stmt[0]
                    if sub_op == "assign":
                        ann_slot = sub_stmt[3] if len(sub_stmt) > 3 else None
                        self._convert_statement(
                            ["assign", sub_stmt[1], tmp_ref, ann_slot]
                        )
                        continue
                    if sub_op == "subscript_assign" and len(sub_stmt) >= 4:
                        self._convert_statement(
                            [
                                "subscript_assign",
                                sub_stmt[1],
                                sub_stmt[2],
                                tmp_ref,
                            ]
                        )
                        continue
                    if sub_op == "tuple_assign":
                        self._convert_statement(
                            ["tuple_assign", sub_stmt[1], tmp_ref]
                        )
                        continue
                # preserve mark_bound (from _bind_checks) and any other
                # auxiliary statements in place
                self._convert_statement(sub_stmt)

            if self.var_kinds.get(tmp_name) == RAWSTR:
                # Release temporary string buffer after all targets have
                # taken their own copies (prevents leaks inside loops)
                # and null the slot so function-exit cleanup will not
                # double-free.
                tmp_ptr = self.current_builder.load(self.variables[tmp_name])
                self.current_builder.call(self.rawstr_free, [tmp_ptr])
                self.current_builder.store(
                    self._raw_null, self.variables[tmp_name]
                )
            return (OBJ, null_obj)

        if op == "c_extern" and len(node) >= 2:
            # from c import name [as alias]: register the extern; the
            # declare is emitted per call site (signature from the
            # argument kinds at that site, C varargs-free convention)
            for pair in node[1]:
                cname, alias = pair[0], pair[1]
                self._c_externs[alias] = cname
            return (OBJ, null_obj)
        if op in ("import", "from_import", "pass", "line"):
            # import markers: expansion happened upstream; pass/line
            # carry no code. Explicit no-ops, NOT silent degradation
            return (OBJ, null_obj)

        # unknown op: fail loudly. Silent null degradation was the
        # root of the multi_assign/chained_compare/comprehension bug
        # family - unhandled IR nodes compiled to wrong semantics
        # instead of stopping the build
        raise NotImplementedError(
            "unsupported IR node: '" + str(op) + "' "
            "(the IR generator emits nodes every backend must handle)"
        )

    def _conv_assign(self, node, op, null_obj):
        target = node[1]
        value_node = node[2]
        if op == "ann_assign" and value_node is None:
            return (OBJ, null_obj)
        if (
            isinstance(target, (list, tuple))
            and len(target) >= 3
            and target[0] == "attribute"
        ):
            # obj.attr = value on a class instance
            if self._class_of_node(target[1]) is None:
                value_tv = self._convert_node(value_node)
                recv_tv = self._convert_node(target[1])
                if recv_tv[0] == OBJ:
                    self._emit_dyn_attr_write(
                        recv_tv, target[2], value_tv
                    )
                    return (OBJ, null_obj)
                raise NotImplementedError(
                    "attribute assignment is only supported on class "
                    "instances"
                )
            field_kind = self._field_kind_of(target[1], target[2])
            self._emit_field_write(
                target[1],
                target[2],
                self._convert_field_value(
                    field_kind, value_node, True,
                    self._field_elem_class.get(
                        (self._class_of_node(target[1]), target[2])
                    ),
                    self._field_class.get(
                        (self._class_of_node(target[1]), target[2])
                    ),
                ),
            )
            return (OBJ, null_obj)
        if isinstance(target, str):
            if (
                isinstance(value_node, list)
                and len(value_node) == 2
                and value_node[0] == "funcref"
            ):
                mangled = value_node[1]
                if (
                    mangled not in self.functions
                    and mangled not in self.static_funcs
                ):
                    raise NameError(
                        f"funcref to unknown function '{mangled}'"
                    )
                self._declare_var(target, OBJ)
                self._funcref_var[target] = mangled
                return (OBJ, null_obj)
            # t2 = self.toks[i] (a list[Token] element arrives as an
            # i64 word): keep the CLASS so t2.kind reads the
            # field directly instead of a dynamic getattr on a
            # misboxed int (the historical "local roundtrip"
            # crash - the inline form always worked). `t = toks.pop()`
            # answers the same word with the same class
            inst_cls = self._class_of_node(value_node)
            if (
                inst_cls is not None
                and isinstance(value_node, list)
                and self._is_element_read_node(value_node)
            ):
                elem_tv = self._convert_node(value_node)
                if elem_tv[0] == I64:
                    cur_kind = self.var_kinds.get(target)
                    if (
                        cur_kind is not None
                        and _kind_cls(cur_kind) == inst_cls
                        and target in self.variables
                    ):
                        # the name already holds an instance of this
                        # class: the element word IS such a pointer, so
                        # it goes back into the SAME slot. Re-declaring
                        # it as a raw i64 opened a second slot (st.1)
                        # where the Rust converter reuses one - and a
                        # read between the two bindings then saw the
                        # uninitialized word instead of the instance
                        ptr = self.current_builder.inttoptr(
                            elem_tv[1], LLVM_KIND_TYPES[INSTANCE]
                        )
                        self.current_builder.store(ptr, self.variables[target])
                        return (cur_kind, ptr)
                    # instance-list elements ride as i64 words;
                    # keep the word, record the CLASS so every use
                    # (field read, method call) converts exactly
                    # like the inline form does
                    self._var_class[target] = inst_cls
                    self._declare_var(target, I64)
                    self.current_builder.store(
                        elem_tv[1], self.variables[target]
                    )
                    return (I64, elem_tv[1])
            ctor_class = self._constructor_call_class(value_node)
            if ctor_class is not None:
                # st = JointState(1.0, 2.0) - optionally annotated
                if op == "ann_assign":
                    ann = node[3] if len(node) > 3 else None
                    if (
                        isinstance(ann, list)
                        and len(ann) >= 2
                        and ann[0] == "name"
                        and ann[1] in self._class_layouts
                        and ann[1] != ctor_class
                    ):
                        raise TypeError(
                            f"cannot assign {ctor_class}() to "
                            f"'{ann[1]}' variable '{target}'"
                        )
                inst = self._emit_construct(
                    ctor_class,
                    value_node[2] if len(value_node) > 2 else [],
                    value_node[3] if len(value_node) > 3 else [],
                )
                self._store_instance(target, inst, ctor_class)
                return inst
            if (
                isinstance(value_node, list)
                and len(value_node) >= 2
                and value_node[0] == "name"
                and _is_inst(self.var_kinds.get(value_node[1]))
            ):
                # a = b: instances alias (Python reference semantics)
                value = self._convert_node(value_node)
                src_cls = _kind_cls(self.var_kinds.get(value_node[1]))
                self._store_instance(target, value, src_cls)
                return value
            if (
                isinstance(value_node, list)
                and len(value_node) >= 3
                and value_node[0] == "attribute"
                and self._class_of_node(value_node) is not None
            ):
                # a = b.inner: aliasing an instance field
                value = self._convert_node(value_node)
                self._store_instance(
                    target, value, self._class_of_node(value_node)
                )
                return value
        if op == "ann_assign":
            annotation_kind = self._annotation_kind(node[3]) or OBJ
            # a class-annotated declaration binds the name to its
            # class even before the value is looked at
            ann = node[3] if len(node) > 3 else None
            if (
                annotation_kind == INSTANCE
                and isinstance(target, str)
                and isinstance(ann, list)
                and len(ann) >= 2
                and ann[0] == "name"
            ):
                self._var_class[target] = ann[1]
            if (
                annotation_kind == RAWLIST_I
                and isinstance(target, str)
                and isinstance(ann, list)
                and len(ann) >= 3
                and ann[0] == "subscript"
                and isinstance(ann[2], list)
                and len(ann[2]) >= 2
                and ann[2][0] == "name"
                and ann[2][1] in self._class_layouts
            ):
                self._list_elem_class[target] = ann[2][1]
        else:
            annotation_kind = self.var_kinds.get(target)
        if annotation_kind is None and target not in self.var_kinds:
            # unannotated rebinding: raw storage only when the
            # pre-pass proved every assignment yields one same kind
            annotation_kind = self._inferred_kinds.get(target) or OBJ
        if (
            isinstance(target, str)
            and isinstance(value_node, list)
            and len(value_node) >= 3
            and value_node[0] == "subscript"
            and isinstance(value_node[1], list)
            and len(value_node[1]) >= 2
            and value_node[1][0] == "name"
            and self.var_kinds.get(value_node[1][1]) == RAWSTR
            and not (
                isinstance(value_node[2], list)
                and len(value_node[2]) >= 4
                and value_node[2][0] == "slice"
            )
            and (
                self.var_kinds.get(target) in (None, RAWSTR)
                # inside a function the name gets a second slot
                # (_declare_var); at module scope it keeps its only one
                or (
                    self.current_function is not None
                    and self.current_function.name != "main"
                )
            )
        ):
            # ch = s[i]: a materialized copy. (A borrowed char-view
            # alias optimization lived here and is disabled: its
            # kill-site placement interacted badly with loop
            # back-edges and expression coercions. Revisit with a
            # proper lifetime model - a copy per char is correct.)
            # At module scope only for a name that is new or already a
            # str slot: one that holds another kind (`ch = 1; ch = s[0]`,
            # dynamic by the inference pre-pass) takes the general path
            # below like every other rebinding - declaring it rawstr over
            # its existing slot stored the buffer into the old storage
            str_name = value_node[1][1]
            self._check_name_read(value_node[1])
            str_tv = self._load_var(str_name)
            index_frozen = self._coerce(
                self._convert_node(value_node[2]), I64
            )[1]
            coerced = self._coerce(
                self._emit_char_view(str_tv[1], index_frozen), RAWSTR
            )
            self._declare_var(target, RAWSTR)
            self._store_rawstr(target, coerced[1])
            return (RAWSTR, None)
        if (
            annotation_kind == RAWSTR
            and isinstance(target, str)
            and self.var_kinds.get(target) == RAWSTR
            and isinstance(value_node, list)
            and len(value_node) >= 3
            and value_node[0] == "+"
            and isinstance(value_node[1], list)
            and value_node[1][0] == "name"
            and value_node[1][1] == target
        ):
            # s = s + rhs: the slot owns its buffer and the old value
            # dies here, so append in place (amortized O(1)) instead
            # of a fresh quadratic copy. A rhs naming s itself
            # (`s = s + s`) appends from s's own buffer: rawstr_append
            # grows that case by copy, never realloc.
            self._check_name_read(value_node[1])
            data_ptr, byte_len, temp = self._rawstr_append_operand(value_node[2])
            slot_value = self._load_var(target)[1]
            # the append returns the buffer that holds the result: the
            # slot's own, unless the slot held a pooled single character
            # (`c = s[0]; c = c + "x"`) - then a fresh one
            grown = self.current_builder.call(
                self.rawstr_append, [slot_value, data_ptr, byte_len]
            )
            self.current_builder.store(grown, self.variables[target])
            if temp is not None:
                self.current_builder.call(self.rawstr_free, [temp])
            self._declare_var(target, RAWSTR)
            return (RAWSTR, grown)
        if (
            annotation_kind in RAWLIST_KINDS
            and isinstance(value_node, list)
            and len(value_node) >= 3
            and value_node[0] == "*"
            and isinstance(value_node[1], list)
            and value_node[1][0] == "list"
        ):
            # [init] * count into a rawlist variable: evaluate each
            # element once BEFORE count (Python LHS-before-RHS order),
            # then push into the new rawlist. Keep float bitcast inside
            # fill_body so constant-element runtime loops stay
            # byte-identical with the Rust oracle.
            elem_nodes = value_node[1][1] if len(value_node[1]) > 1 else []
            elem_kind = RAWLIST_KINDS[annotation_kind]
            elem_vals = []
            str_temps = []
            for en in elem_nodes:
                if (
                    elem_kind == JSON
                    and self._is_container_literal(en)
                ):
                    raw_ev = (OBJ, null_obj)
                    elem = self._eval_to_kind(en, elem_kind)
                elif (
                    elem_kind == JSON
                    and isinstance(en, list)
                    and len(en) >= 2
                    and en[0] == "const"
                    and isinstance(en[1], str)
                ):
                    raw_ev = (OBJ, null_obj)
                    elem = self._convert_node_to_kind(en, raw_ev, elem_kind)
                else:
                    raw_ev = self._convert_node(en)
                    if elem_kind == JSON:
                        elem = self._convert_node_to_kind(en, raw_ev, elem_kind)
                    elif (
                        annotation_kind == RAWLIST_I
                        and self._list_elem_class.get(target) is not None
                    ):
                        # [C(1)] * n into a list[C]: the element is an
                        # instance of the class or a refusal
                        elem = (
                            I64,
                            self._instance_elem_word(
                                self._list_elem_class.get(target), en, raw_ev
                            ),
                        )
                    else:
                        elem = self._coerce(raw_ev, elem_kind)
                elem_vals.append(elem)
                if annotation_kind == RAWLIST_S:
                    if raw_ev[0] == RAWSTR:
                        rnm = raw_ev[1].name
                        if rnm in self._owned_str_fresh:
                            self._owned_fresh_del(self._owned_str_fresh, rnm)
                            self.current_builder.call(
                                self.rawstr_free, [raw_ev[1]]
                            )
                    enm = elem[1].name
                    if enm in self._owned_str_fresh:
                        self._owned_fresh_del(self._owned_str_fresh, enm)
                    str_temps.append(elem[1])
            count_tv = self._convert_node(value_node[2])
            count_const = _extract_i64_const(count_tv[1])
            if count_const is not None:
                elem_size = _rawlist_elem_size(annotation_kind)
                list_ptr = self.current_builder.call(
                    self.rawlist_new,
                    [ir.const_(ir.IntType(64), elem_size)],
                )
                reps = count_const if count_const > 0 else 0
                for _ in range(reps):
                    for elem in elem_vals:
                        if annotation_kind == RAWLIST_S:
                            self.current_builder.call(
                                self.rawlist_str_push, [list_ptr, elem[1]]
                            )
                        else:
                            elem_bits = elem[1]
                            if elem_kind == F64:
                                elem_bits = self.current_builder.bitcast(
                                    elem[1], ir.IntType(64)
                                )
                            elif elem_kind == JSON or _is_inst(elem[0]):
                                elem_bits = self.current_builder.ptrtoint(
                                    elem[1], ir.IntType(64)
                                )
                            self.current_builder.call(
                                self.rawlist_push, [list_ptr, elem_bits]
                            )
                for st in str_temps:
                    self.current_builder.call(self.rawstr_free, [st])
                self._declare_var(target, annotation_kind)
                self.current_builder.store(list_ptr, self.variables[target])
                return (annotation_kind, list_ptr)
            # runtime count: create the list then push in a loop
            raw = self.current_builder.call(
                self.rawlist_new,
                [ir.const_(ir.IntType(64), _rawlist_elem_size(annotation_kind))],
            )
            count_i64 = self._coerce(count_tv, I64)[1]
            raw_ptr = self._entry_alloca(
                ir.PointerType(ir.IntType(8)), 'fill_list'
            )
            self.current_builder.store(raw, raw_ptr)
            fill_idx = self._entry_alloca(ir.IntType(64), 'fill_i')
            self.current_builder.store(ir.const_(ir.IntType(64), 0), fill_idx)
            fill_cond = self.current_function.append_basic_block("fill_cond")
            fill_body = self.current_function.append_basic_block("fill_body")
            fill_end = self.current_function.append_basic_block("fill_end")
            self.current_builder.branch(fill_cond)

            self.current_builder.position_at_end(fill_cond)
            fill_i = self.current_builder.load(fill_idx)
            fill_more = self.current_builder.icmp_signed("<", fill_i, count_i64)
            self.current_builder.cbranch(fill_more, fill_body, fill_end)

            self.current_builder.position_at_end(fill_body)
            for elem in elem_vals:
                if annotation_kind == RAWLIST_S:
                    self.current_builder.call(
                        self.rawlist_str_push,
                        [self.current_builder.load(raw_ptr), elem[1]],
                    )
                else:
                    elem_bits = elem[1]
                    if elem_kind == F64:
                        elem_bits = self.current_builder.bitcast(
                            elem[1], ir.IntType(64)
                        )
                    elif elem_kind == JSON or _is_inst(elem[0]):
                        elem_bits = self.current_builder.ptrtoint(
                            elem[1], ir.IntType(64)
                        )
                    self.current_builder.call(
                        self.rawlist_push,
                        [
                            self.current_builder.load(raw_ptr),
                            elem_bits,
                        ],
                    )
            self.current_builder.store(
                self.current_builder.add(fill_i, ir.const_(ir.IntType(64), 1)),
                fill_idx,
            )
            self.current_builder.branch(fill_cond)

            self.current_builder.position_at_end(fill_end)
            for st in str_temps:
                self.current_builder.call(self.rawstr_free, [st])
            self._declare_var(target, annotation_kind)
            self.current_builder.store(raw, self.variables[target])
            return (annotation_kind, raw)
        if (
            annotation_kind in RAWLIST_KINDS
            and isinstance(value_node, list)
            and len(value_node) >= 1
            and value_node[0] == "list"
        ):
            # a list[Class] literal: its elements answer to the class
            # on record for the name (written in this annotation)
            elem_class = (
                self._list_elem_class.get(target)
                if isinstance(target, str) and annotation_kind == RAWLIST_I
                else None
            )
            raw = self._build_raw_list(value_node[1], annotation_kind, elem_class)
            self._declare_var(target, annotation_kind)
            self.current_builder.store(raw[1], self.variables[target])
            return raw
        if (
            annotation_kind in RAWDICT_KINDS
            and isinstance(value_node, list)
            and len(value_node) >= 1
            and value_node[0] == "dict"
        ):
            raw_ptr = self.current_builder.call(self.rawdict_new, [])
            value_kind = RAWDICT_KINDS[annotation_kind]
            for pair_node in value_node[1]:
                key_tv = self._convert_node(pair_node[0])
                val_tv = self._eval_to_kind(pair_node[1], value_kind)
                val_bits = val_tv[1]
                if value_kind == F64:
                    val_bits = self.current_builder.bitcast(
                        val_tv[1], ir.IntType(64)
                    )
                if value_kind == JSON or value_kind == RAWSTR:
                    # the set takes i64 slot bits - ptrtoint the buffer
                    # (llvmlite's verifier rejects the raw pointer arg)
                    val_bits = self.current_builder.ptrtoint(
                        val_tv[1], ir.IntType(64)
                    )
                self._rawdict_key_call_tv(
                    annotation_kind, raw_ptr,
                    pair_node[0], key_tv,
                    self.rawdict_set, self.rawdict_str_set,
                    (val_bits,),
                    "insert",
                )
            self._declare_var(target, annotation_kind)
            self.current_builder.store(raw_ptr, self.variables[target])
            return (annotation_kind, raw_ptr)
        if (
            isinstance(target, str)
            and (
                self.var_kinds.get(target) == RAWSTR
                or (
                    self.var_kinds.get(target) is None
                    and self._inferred_kinds.get(target) == RAWSTR
                )
            )
            and isinstance(value_node, list)
            and len(value_node) >= 3
            and value_node[0] == "subscript"
            and isinstance(value_node[1], (list, tuple))
            and len(value_node[1]) >= 2
            and value_node[1][0] == "name"
            and self.var_kinds.get(value_node[1][1]) == RAWLIST_S
        ):
            # The base must be a statically-known list[str] NAME before
            # any IR is emitted: converting the base eagerly for other
            # subscript shapes (self.src[a:b] field slices, dict keys)
            # materializes a full copy-on-read of the base that this
            # branch then discards - a leaked whole-source copy per
            # iteration that made the self-hosted front end quadratic
            # on large files.
            base_tv = self._convert_node(value_node[1])
            if base_tv[0] == RAWLIST_S:
                # w = words[i]: bounds + borrowed read + copy into w's
                # OWN buffer (zero steady-state heap traffic). Placed
                # BEFORE the value conversion so no dead materialized
                # read is emitted. A first assignment declares the
                # slot here; the null-initialized buffer makes
                # copy_into allocate.
                self._declare_var(target, RAWSTR)
                index = self._coerce(
                    self._convert_node(value_node[2]), I64
                )[1]
                dst_val = self.current_builder.load(self.variables[target])
                res = self.current_builder.call(
                    self.rawlist_str_copy_into,
                    [base_tv[1], index, dst_val],
                )
                self.current_builder.store(res, self.variables[target])
                return (RAWSTR, res)
        if isinstance(target, str):
            # a value of a kind known here that cannot go into the
            # target's raw container slot is refused before it is
            # converted (a dict literal, a tuple, a str into list[int])
            self._refuse_known_kind(value_node, annotation_kind)
        if (
            isinstance(target, str)
            and annotation_kind == JSON
            and self._is_container_literal(value_node)
        ):
            # `v: Json = [1, 2]`: built raw from its parts, once - the
            # dynamic value the general path below evaluates first would
            # have every part run a second time in the re-coercion
            coerced = self._build_json_container(value_node)
            self._declare_var(target, JSON)
            self.current_builder.store(coerced[1], self.variables[target])
            return coerced
        value = self._convert_node(value_node)
        if isinstance(target, str) and value[1] is not None:
            self._refuse_int_word(value_node, value, annotation_kind)
            if (
                annotation_kind == I64
                and _is_inst(value[0])
                and self._var_class.get(target) is not None
            ):
                # the name holds instance words (bound from an element
                # of a list[Class]): its new instance goes in as one
                return (I64, self._word_slot_store(target, value))
            self._rebind_class_record(target, value_node, value, annotation_kind)
            if (
                annotation_kind == RAWLIST_I
                and value[0] == OBJ
                and self._list_elem_class.get(target) is not None
                and not self._is_none_node(value_node)
            ):
                # a dynamic list into a name on record as a list[Class]
                # (its declaration, a rebinding): every element is an
                # instance of the class or a run-time TypeError
                # (_dynamic_instance_word), and the record stays. The
                # list unboxer took whatever the list held, and the
                # record went with the binding - the name was a
                # list[int] from here on, its field reads refused
                fresh = self._pylist_instance_words(
                    self.current_builder, value[1],
                    self._list_elem_class[target],
                )
                self._declare_var(target, annotation_kind)
                self.current_builder.store(fresh, self.variables[target])
                return (annotation_kind, fresh)
            self._rebind_list_record(target, value_node, value, annotation_kind)
            if _is_inst(value[0]) and annotation_kind in (None, OBJ):
                # an unannotated name bound to an instance: declare it
                # INSTANCE and record the class (t = self.cur())
                ctor = self._constructor_call_class(value_node)
                cls = (
                    ctor
                    or _kind_cls(value[0])
                    or self._call_ret_class.get(
                        value_node[1][1]
                        if (
                            isinstance(value_node, list)
                            and len(value_node) >= 2
                            and value_node[0] == "call"
                            and isinstance(value_node[1], list)
                            and len(value_node[1]) >= 2
                            and value_node[1][0] == "name"
                        )
                        else ""
                    )
                    or self._class_of_node(value_node)
                )
                if cls:
                    self._var_class[target] = cls
                self._declare_var(target, INSTANCE)
                self.current_builder.store(value[1], self.variables[target])
                return value
            if annotation_kind == RAWSTR and value[0] == RAWSTR:
                # a name aliases another slot's buffer, so assigning
                # it must copy (exclusive ownership); an expression
                # result is a fresh temporary the slot can simply own -
                # unless it was marked borrowed (a str-valued dict's
                # entry): `x = d[k]` aliased the dict's buffer, and
                # `x += "!"` then wrote into the dict
                aliases_slot = (
                    isinstance(value_node, list)
                    and len(value_node) >= 2
                    and value_node[0] == "name"
                ) or value[1].name in self._borrowed_str_results
                coerced = (
                    self._coerce(value, RAWSTR) if aliases_slot else value
                )
                self._declare_var(target, RAWSTR)
                # the slot owns its buffer exclusively: drop the old
                # value on overwrite (Rust drop), no leak per reassign
                self._store_rawstr(target, coerced[1])
                return coerced
            is_none_value = value_node is None or (
                isinstance(value_node, list)
                and len(value_node) >= 2
                and value_node[:2] == ["const", None]
            )
            # None is a null pointer in an instance/container slot only.
            # A str slot is never None (its consumers read the buffer):
            # the literal goes on to _coerce, which refuses it.
            if is_none_value and (
                annotation_kind == INSTANCE
                or annotation_kind in RAWLIST_KINDS
                or annotation_kind in RAWDICT_KINDS
            ):
                value = (
                    annotation_kind,
                    ir.const_(LLVM_KIND_TYPES[annotation_kind], None),
                )
                self._declare_var(target, annotation_kind)
                self.current_builder.store(
                    value[1], self.variables[target]
                )
                return value
            if (
                annotation_kind == INSTANCE
                and value[0] == OBJ
                and self._var_class.get(target) in self._class_ids
            ):
                # a dynamic value into a name declared with a class: the
                # box must be an instance OF THAT CLASS (_unbox). The
                # tag-only unbox took any instance: one of another class
                # bound to `c: C` kept the class record, and `c.y` went
                # through the wrong record
                coerced = (INSTANCE, self._unbox(
                    value[1], _inst_kind(self._var_class[target])
                ))
                self._declare_var(target, INSTANCE)
                self.current_builder.store(coerced[1], self.variables[target])
                return coerced
            coerced = self._convert_node_to_kind(value_node, value, annotation_kind)
            self._declare_var(target, annotation_kind)
            if annotation_kind == RAWSTR:
                # the coerced value is a fresh owned temporary; drop
                # the slot's previous buffer as we overwrite it
                self._store_rawstr(target, coerced[1])
            else:
                if (
                    annotation_kind != OBJ
                    and annotation_kind in (I64, F64, I1)
                    and self.var_kinds.get(target) == OBJ
                ):
                    # `q: int = 3` on a DYNAMIC module variable (the
                    # global `@"q"` exists as a box slot: a module
                    # global cannot open a second slot under its name,
                    # _declare_var kept this one). The annotation still
                    # checks the value (coerced above) and the result is
                    # stored boxed, as every other value of the slot.
                    # The raw scalar store it replaced was invalid IR on
                    # the Python plane and a far-away crash on the
                    # self-hosted one
                    coerced = (OBJ, self._box(coerced))
                self.current_builder.store(coerced[1], self.variables[target])
            return coerced
        return (OBJ, null_obj)

    def _conv_aug_assign(self, node, op, null_obj):
        bin_op = node[2][:-1]  # "+=" -> "+"
        target_node = node[1]
        rhs_node = node[3]
        # The RHS is converted AT MOST ONCE. It used to be converted here
        # unconditionally and then AGAIN by the in-place append arm for
        # an owned str variable: s += l.pop() popped two elements and any
        # side effect in the operand ran twice. A string LITERAL appended
        # to an owned str variable is the one shape that never needs a
        # value here (the append arm streams it from its global), so
        # `s += "lit"` keeps its historical byte shape.
        #
        # CPython evaluates the target first - the object, the index and
        # the current value, so an out-of-range index or a missing key
        # raises BEFORE the right-hand side runs - then the right-hand
        # side, and stores last. A subscript target therefore converts
        # its right-hand side in its own arm, after the current value is
        # read. It used to be converted first: in `xs[idx[0]] += f()` an
        # f that reassigned idx wrote through the new index, and
        # `xs[5] += f()` ran f before the IndexError.
        plain_target = (
            isinstance(target_node, list)
            and len(target_node) >= 2
            and target_node[0] == "name"
        )
        if plain_target:
            # the current value is the first thing read (may-be-unbound:
            # _bind_checks), and the arms below read the slot themselves
            self._check_name_read(target_node)
        stream_literal = (
            plain_target
            and bin_op == "+"
            and self.var_kinds.get(target_node[1]) == RAWSTR
            and not (
                target_node[1] in self._borrowed_strs
                and target_node[1] not in self._owned_strs
            )
            and isinstance(rhs_node, list)
            and len(rhs_node) >= 2
            and rhs_node[0] == "const"
            and isinstance(rhs_node[1], str)
        )
        subscript_target = (
            isinstance(target_node, list)
            and len(target_node) >= 3
            and target_node[0] == "subscript"
        )
        if stream_literal or subscript_target:
            right_tv = None
        else:
            right_tv = self._convert_node(rhs_node)

        # subscript target: obj[i] <op>= value
        if subscript_target:
            if (
                isinstance(target_node[1], (list, tuple))
                and len(target_node[1]) >= 2
                and target_node[1][0] == "name"
                and target_node[1][1] in self.cursor_kinds
                and isinstance(target_node[2], (list, tuple))
                and target_node[2][:2] == ["const", 0]
            ):
                slot = self._cursor_slot(target_node[1][1])
                current = (I64, self.current_builder.load(slot))
                right_tv = self._convert_node(rhs_node)
                self._refuse_none_binop(
                    bin_op + "=", current, right_tv, None, rhs_node
                )
                result = self._typed_binop(
                    bin_op, current, right_tv, target_node, rhs_node
                )
                coerced = self._coerce(result, I64)
                self.current_builder.store(coerced[1], slot)
                return coerced
            obj_tv = self._convert_node(target_node[1])
            key_tv = self._convert_node(target_node[2])
            self._refuse_float_key(obj_tv, key_tv)
            if obj_tv[0] == RAWLIST_S:
                # l[i] <op>= v on str elements: copy-out, combine,
                # set (which drops the old slot and copies in)
                index = self._coerce(key_tv, I64)[1]
                current = (
                    RAWSTR,
                    self.current_builder.call(
                        self.rawlist_str_get, [obj_tv[1], index]
                    ),
                )
                right_tv = self._convert_node(rhs_node)
                self._refuse_none_binop(
                    bin_op + "=", current, right_tv, None, rhs_node
                )
                result = self._typed_binop(
                    "+", current, right_tv, None, rhs_node
                ) if bin_op == "+" else None
                if result is None:
                    # unsupported op on strings: fallback via boxed
                    current_boxed = self._box(current)
                    result = self._typed_binop(
                        bin_op, (OBJ, current_boxed), right_tv, None, rhs_node
                    )
                    coerced = self._coerce(result, RAWSTR)
                else:
                    coerced = self._coerce(result, RAWSTR)
                self.current_builder.call(
                    self.rawlist_str_set,
                    [obj_tv[1], index, coerced[1]],
                )
                return coerced
            if obj_tv[0] in RAWLIST_KINDS:
                elem_kind = RAWLIST_KINDS[obj_tv[0]]
                index = self._coerce(key_tv, I64)[1]
                # read-modify-write on the raw element; the read is what
                # Python does first, so an out-of-range index reports one
                items_i64, index = self._inline_list_slot(
                    obj_tv[1], index, "aug",
                    "IndexError: list index out of range",
                )
                slot = self.current_builder.gep(items_i64, [index])
                current = (elem_kind, self.current_builder.load(slot))
                if elem_kind == F64:
                    current = (
                        F64,
                        self.current_builder.bitcast(current[1], ir.DoubleType()),
                    )
                right_tv = self._convert_node(rhs_node)
                self._refuse_none_binop(
                    bin_op + "=", current, right_tv, None, rhs_node
                )
                # `xs[i] op= v`: the current value is the element the
                # target reads - an instance if xs is a list[Class]
                result = self._typed_binop(
                    bin_op, current, right_tv, target_node, rhs_node
                )
                coerced = self._coerce(result, elem_kind)
                stored = coerced[1]
                if elem_kind == F64:
                    stored = self.current_builder.bitcast(
                        stored, ir.IntType(64)
                    )
                self.current_builder.store(stored, slot)
                return coerced
            if obj_tv[0] in RAWDICT_KINDS:
                # d[k] <op>= v: lookup, combine, store back
                self._refuse_none_str_key(obj_tv[0], target_node[2])
                value_kind = RAWDICT_KINDS[obj_tv[0]]
                current_bits = self._rawdict_key_call_tv(
                    obj_tv[0], obj_tv[1], target_node[2], key_tv,
                    self.rawdict_get, self.rawdict_str_get,
                (),
                "raise",
                )
                if value_kind == F64:
                    current_tv = (
                        F64,
                        self.current_builder.bitcast(
                            current_bits, ir.DoubleType()
                        ),
                    )
                elif value_kind == RAWSTR:
                    # the get returns i64 slot bits - inttoptr before the
                    # binop: rawstr_concat takes pointers, and llvmlite's
                    # verifier rejects the bits-as-pointer call (the text
                    # layer renders it silently and clang's leniency made
                    # it look fine until the corpus pinned the shape)
                    i8p = ir.PointerType(ir.IntType(8))
                    current_tv = (
                        RAWSTR,
                        self.current_builder.inttoptr(current_bits, i8p),
                    )
                else:
                    current_tv = (value_kind, current_bits)
                right_tv = self._convert_node(rhs_node)
                self._refuse_none_binop(
                    bin_op + "=", current_tv, right_tv, None, rhs_node
                )
                # the current value is a dict value (no instance word)
                result = self._typed_binop(
                    bin_op, current_tv, right_tv, None, rhs_node
                )
                coerced = self._coerce(result, value_kind)
                stored_bits = coerced[1]
                if value_kind == F64:
                    stored_bits = self.current_builder.bitcast(
                        coerced[1], ir.IntType(64)
                    )
                elif value_kind == RAWSTR:
                    # the set takes i64 slot bits - ptrtoint the buffer
                    # (the plain-store convention, _dict_value_bits)
                    stored_bits = self.current_builder.ptrtoint(
                        coerced[1], ir.IntType(64)
                    )
                self._rawdict_key_call_tv(
                    obj_tv[0], obj_tv[1], target_node[2], key_tv,
                    self.rawdict_set, self.rawdict_str_set,
                    (stored_bits,),
                    "insert",
                )
                return coerced
            self._refuse_none_node(
                target_node[1], "'NoneType' object is not subscriptable"
            )
            obj = self._box(obj_tv)
            key = self._box(key_tv)
            current_obj = self.current_builder.call(
                self.pyobj_subscript, [obj, key]
            )
            right_tv = self._convert_node(rhs_node)
            self._refuse_none_binop(
                bin_op + "=", (OBJ, current_obj), right_tv, None, rhs_node
            )
            result = self._typed_binop(
                bin_op, (OBJ, current_obj), right_tv, target_node, rhs_node
            )
            value = self._box(result)
            self.current_builder.call(
                self.pyobj_subscript_set, [obj, key, value]
            )
            return (OBJ, value)

        # plain variable target
        target_name = target_node[1]
        if target_name not in self.var_kinds and target_name not in self.variables:
            raise NameError("name '" + target_name + "' is not defined")
        if bin_op == "+":
            self._refuse_aug_into_instance_list(
                self._elem_class_of_node(target_node), rhs_node
            )
        if self.var_kinds.get(target_name) == RAWSTR:
            if bin_op == "+":
                # a BORROWED slot (parameter) must not grow in place -
                # that would append into the CALLER's buffer; rebind
                # via fresh concat (Python semantics), which also
                # makes the slot owned from here on
                if (
                    target_name in self._borrowed_strs
                    and target_name not in self._owned_strs
                ):
                    current = self._load_var(target_name)
                    result = self._typed_binop(
                        "+", current, right_tv, target_node, rhs_node
                    )
                    self._store_rawstr(target_name, result[1])
                    return result
                # s += rhs grows the owned buffer in place; a rhs naming
                # s itself must take the fresh-concat path (append's
                # realloc would move the buffer under its own source)
                if isinstance(node[3], list) and node[3][:2] == ["name", target_name]:
                    current = self._load_var(target_name)
                    result = self._typed_binop(
                        "+", current, right_tv, target_node, rhs_node
                    )
                    # concat output is a fresh temporary: own it directly
                    # (a coerce here would copy it and leak the original)
                    self._store_rawstr(target_name, result[1])
                    return result
                if right_tv is None:
                    # the literal streams straight from its global
                    data_ptr, byte_len, temp = self._rawstr_append_operand(rhs_node)
                else:
                    data_ptr, byte_len, temp = self._rawstr_append_operand_tv(right_tv)
                slot_value = self._load_var(target_name)[1]
                # as above: keep the buffer the append returns, not the one
                # passed in (a pooled single character is never written)
                grown = self.current_builder.call(
                    self.rawstr_append, [slot_value, data_ptr, byte_len]
                )
                self.current_builder.store(grown, self.variables[target_name])
                if temp is not None:
                    self.current_builder.call(self.rawstr_free, [temp])
                return (RAWSTR, grown)
            if bin_op == "*":
                current = self._load_var(target_name)
                self._refuse_none_binop(
                    "*=", current, right_tv, None, rhs_node
                )
                result = self._typed_binop("*", current, right_tv, target_node, rhs_node)
                coerced = (
                    result
                    if result[0] == RAWSTR
                    else self._coerce(result, RAWSTR)
                )
                if coerced[1].name in self._owned_str_fresh:
                    self._owned_fresh_del(
                        self._owned_str_fresh, coerced[1].name
                    )
                self._store_rawstr(target_name, coerced[1])
                return coerced
            raise TypeError(
                "unsupported operand type(s) for " + bin_op + "=: 'str'"
            )
        current = self._load_var(target_name)
        self._refuse_none_binop(
            bin_op + "=", current, right_tv, None, rhs_node
        )
        result = self._typed_binop(bin_op, current, right_tv, target_node, rhs_node)
        coerced = self._coerce(result, self.var_kinds[target_name])
        self.current_builder.store(coerced[1], self.variables[target_name])
        return coerced

    def _conv_subscript(self, node, op, null_obj):
        if len(node) >= 3:
            # scalar cursor read: pos[0] on a promoted name is a
            # plain i64 load (the slot exists in this scope only)
            if (
                isinstance(node[1], (list, tuple))
                and len(node[1]) >= 2
                and node[1][0] == "name"
                and node[1][1] in self.cursor_kinds
                and isinstance(node[2], (list, tuple))
                and node[2][:2] == ["const", 0]
            ):
                return (
                    I64,
                    self.current_builder.load(
                        self._cursor_slot(node[1][1])
                    ),
                )
            obj_tv = self._borrowed_field_str(node[1], node[2])
            if obj_tv is None:
                obj_tv = self._convert_node(node[1])
            if obj_tv[0] in RAWDICT_KINDS:
                self._refuse_none_str_key(obj_tv[0], node[2])
                # machine-word lookup; rawdict_get panics KeyError
                # on a missing key (Python raises, Rust panics).
                # The key node goes in unevaluated so slice keys
                # become views without materializing
                val_bits = self._rawdict_key_call(
                    obj_tv[0], obj_tv[1], node[2],
                    self.rawdict_get, self.rawdict_str_get,
                (),
                "raise",
                )
                value_kind = RAWDICT_KINDS[obj_tv[0]]
                if value_kind == F64:
                    val_bits = self.current_builder.bitcast(
                        val_bits, ir.DoubleType()
                    )
                if value_kind == JSON:
                    val_bits = self.current_builder.inttoptr(
                        val_bits, LLVM_KIND_TYPES[JSON]
                    )
                if value_kind == RAWSTR:
                    # str values ride the i64 slot as the rawstr pointer
                    val_bits = self.current_builder.inttoptr(
                        val_bits, ir.PointerType(ir.IntType(8))
                    )
                    # the dict owns that buffer: the reader only borrows
                    self._mark_borrowed_str((value_kind, val_bits))
                return (value_kind, val_bits)
            if (
                isinstance(node[2], (list, tuple))
                and len(node[2]) >= 4
                and node[2][0] == "slice"
                and (obj_tv[0] == OBJ or obj_tv[0] is None)
            ):
                # xs[lo:hi:step] on a dynamic container: the tag
                # dispatch helper (str twin keeps its fast path
                # above; rawstr/rawlist have their own)
                lower_node, upper_node, step_node = (
                    node[2][1], node[2][2], node[2][3],
                )
                i64t = ir.IntType(64)
                # None is an open end (a literal or a None box): the
                # helper's flags tell it, as for an omitted bound
                lo, has_lo = self._slice_bound(
                    lower_node, ir.const_(i64t, 0), ir.const_(ir.IntType(1), False), None)
                hi, has_hi = self._slice_bound(
                    upper_node, ir.const_(i64t, 0), ir.const_(ir.IntType(1), False), None)
                step = self._slice_step(step_node)
                # bounds first, as in CPython; then the None literal
                # is not sliceable (pyobj_slice_any read a null box)
                self._refuse_none_node(
                    node[1], "'NoneType' object is not subscriptable"
                )
                return (
                    OBJ,
                    self.current_builder.call(
                        self.pyobj_slice_any,
                        [self._box(obj_tv), lo, hi, step, has_lo, has_hi],
                    ),
                )
            if (
                isinstance(node[2], (list, tuple))
                and len(node[2]) >= 4
                and node[2][0] == "slice"
            ):
                # a slice reached the typed paths (rawstr keeps its
                # dedicated emitter below; rawlist boxes through the
                # generic helper). Converting the slice node itself
                # is meaningless - it is structure, not a value
                if obj_tv[0] in RAWLIST_KINDS:
                    self._refuse_instance_list_slice(node[1])
                    _sl = node[2]
                    _i64t = ir.IntType(64)
                    _lo_n, _hi_n, _st_n = _sl[1], _sl[2], _sl[3]
                    # None is an open end here too (_slice_bound)
                    _lo, _has_lo = self._slice_bound(
                        _lo_n, ir.const_(_i64t, 0), ir.const_(ir.IntType(1), False), None)
                    _hi, _has_hi = self._slice_bound(
                        _hi_n, ir.const_(_i64t, 0), ir.const_(ir.IntType(1), False), None)
                    _st = self._slice_step(_st_n)
                    return (
                        OBJ,
                        self.current_builder.call(
                            self.pyobj_slice_any,
                            [
                                self._box(obj_tv), _lo, _hi, _st,
                                _has_lo, _has_hi,
                            ],
                        ),
                    )
                if obj_tv[0] != RAWSTR:
                    raise NotImplementedError(
                        "slice on kind '" + str(obj_tv[0])
                        + "' is not supported"
                    )
                # RAWSTR: fall through, the dedicated slice path
                # below reads node[2] itself
                key_tv = (I64, ir.const_(ir.IntType(64), 0))
            else:
                key_tv = self._convert_node(node[2])
                # the key is evaluated first, as in CPython - then a
                # float is no index of a typed str / list, nor is an
                # instance word (an element of a list[Class])
                self._refuse_float_key(obj_tv, key_tv)
                if obj_tv[0] in RAWLIST_KINDS or obj_tv[0] == RAWSTR:
                    self._refuse_word_int(node[2], key_tv)
            if obj_tv[0] == RAWLIST_S:
                # element read hands the caller its own copy (slots
                # are shared; the reading slot owns the copy)
                index = self._coerce(key_tv, I64)[1]
                fresh = self.current_builder.call(
                    self.rawlist_str_get, [obj_tv[1], index]
                )
                self._owned_fresh_add(self._owned_str_fresh, fresh.name)
                return (RAWSTR, fresh)
            if obj_tv[0] in RAWLIST_KINDS:
                elem_kind = RAWLIST_KINDS[obj_tv[0]]
                index = self._coerce(key_tv, I64)[1]
                items_i64, index_eff = self._inline_list_slot(
                    obj_tv[1], index, "get",
                    "IndexError: list index out of range",
                )
                element = self.current_builder.load(
                    self.current_builder.gep(items_i64, [index_eff])
                )
                if elem_kind == F64:
                    element = self.current_builder.bitcast(
                        element, ir.DoubleType()
                    )
                if elem_kind == JSON:
                    element = self.current_builder.inttoptr(
                        element, LLVM_KIND_TYPES[JSON]
                    )
                if elem_kind == I64:
                    # an element of a list[Class] is read as the
                    # instance word it is: its class noted beside it
                    return self._note_instance_word(node, (I64, element))
                return (elem_kind, element)
            if obj_tv[0] == RAWSTR:
                key_node = node[2]
                if (
                    isinstance(key_node, list)
                    and len(key_node) >= 4
                    and key_node[0] == "slice"
                ):
                    lower_node, upper_node, step_node = (
                        key_node[1],
                        key_node[2],
                        key_node[3],
                    )
                    if not self._step_is_one(step_node):
                        # stepped str slices: box the string and use
                        # the PyObject slice helper (it owns both step
                        # directions and the bounds defaults; a None
                        # bound is an open end). A None step is the step
                        # 1 (_step_is_one): the unstepped path below
                        i64t = ir.IntType(64)
                        lo, has_lo = self._slice_bound(
                            lower_node, ir.const_(i64t, 0),
                            ir.const_(ir.IntType(1), False), None)
                        hi, has_hi = self._slice_bound(
                            upper_node, ir.const_(i64t, 0),
                            ir.const_(ir.IntType(1), False), None)
                        step = self._slice_step(step_node)
                        boxed = self._box(obj_tv)
                        return (
                            OBJ,
                            self.current_builder.call(
                                self.pyobj_str_slice,
                                [boxed, lo, hi, step, has_lo, has_hi],
                            ),
                        )
                    struct_ptr = self.current_builder.bitcast(
                        obj_tv[1],
                        ir.PointerType(self.rawstr_struct_type),
                    )
                    str_len = self.current_builder.load(
                        self.current_builder.gep(
                            struct_ptr,
                            [
                                ir.const_(ir.IntType(32), 0),
                                ir.const_(ir.IntType(32), 3),
                            ],
                        )
                    )
                    # an open bound is the string's own length here
                    # (the const 0 below for the lower one)
                    lo, _ = self._slice_bound(
                        lower_node, ir.const_(ir.IntType(64), 0), None, None)
                    hi, _ = self._slice_bound(upper_node, str_len, None, None)
                    _sl = self.current_builder.call(
                        self.rawstr_slice, [obj_tv[1], lo, hi]
                    )
                    if obj_tv[1].name in self._owned_str_fresh:
                        # the owned parent (an inner SRC[0] copy) dies
                        # here: the slice result is its own fresh buffer
                        self._owned_fresh_del(
                            self._owned_str_fresh, obj_tv[1].name
                        )
                        self.current_builder.call(
                            self.rawstr_free, [obj_tv[1]]
                        )
                    self._owned_fresh_add(self._owned_str_fresh, _sl.name)
                    return (RAWSTR, _sl)
                index = self._coerce(key_tv, I64)[1]
                view = self._emit_char_view(obj_tv[1], index)
                if obj_tv[1].name in self._owned_str_fresh:
                    # the parent is an owned fresh copy consumed only by
                    # this view: ownership moves to the view's consumers,
                    # which free it after their last use
                    self._owned_fresh_del(
                        self._owned_str_fresh, obj_tv[1].name
                    )
                    self._owned_view_set(
                        self._owned_view_parent, view[1].name, obj_tv[1]
                    )
                return view
            # receiver, then key, as in CPython - then the None literal
            # is not subscriptable (pyobj_subscript read the null box)
            self._refuse_none_node(
                node[1], "'NoneType' object is not subscriptable"
            )
            obj = self._box(obj_tv)
            key = self._box(key_tv)
            return (
                OBJ,
                self.current_builder.call(self.pyobj_subscript, [obj, key]),
            )
        return (OBJ, null_obj)

    def _pure_assign_operand(self, node: Any) -> bool:
        """A side-effect-free subscript-assign operand: a scalar
        constant, a name, a unary minus, an arithmetic combination of
        those, or a slice of a name with such bounds (knucleotide's
        dna[i:i+k]). Anything else - a call above all, a method, a
        plain subscript with its bounds check - may run code of its
        own between the operands."""
        if not isinstance(node, (list, tuple)) or len(node) < 2:
            return False
        tag = node[0]
        if tag == "const":
            return not isinstance(node[1], (list, tuple, dict))
        if tag == "name":
            return isinstance(node[1], str)
        if tag == "-" and len(node) == 2:
            return self._pure_assign_operand(node[1])
        if tag in ("+", "-", "*", "/", "//", "%", "|", "&", "^", "<<", ">>"):
            if len(node) != 3:
                return False
            if not self._pure_assign_operand(node[1]):
                return False
            return self._pure_assign_operand(node[2])
        if tag == "subscript" and len(node) >= 3:
            base = node[1]
            sl = node[2]
            if not (
                isinstance(base, (list, tuple))
                and len(base) >= 2
                and base[0] == "name"
                and isinstance(base[1], str)
                and isinstance(sl, (list, tuple))
                and len(sl) >= 4
                and sl[0] == "slice"
                and sl[1] is not None
                and sl[2] is not None
                and self._step_is_one(sl[3])
            ):
                return False
            if not self._pure_assign_operand(sl[1]):
                return False
            return self._pure_assign_operand(sl[2])
        return False

    def _is_counting_idiom(
        self, node: Any, value_node: Any, value_kind: str
    ) -> bool:
        """d[k] = d.get(k, default) <op> rhs - the counting idiom, which
        stores through the one probe of entry() instead of get + set's
        two. Only when every operand is side-effect-free: the fused
        order (container, key, default, current value, rhs) is not
        CPython's (rhs first), which is harmless for names and
        constants only. And only for an arithmetic op on an int or
        float dict: the entry slot holds that kind's bits - a str value
        was summed as an integer and a comparison stored its i1."""
        if value_kind != I64 and value_kind != F64:
            return False
        if not (
            isinstance(value_node, list)
            and len(value_node) >= 3
            and isinstance(value_node[1], list)
            and len(value_node[1]) >= 3
            and value_node[1][0] == "call"
            and isinstance(value_node[1][1], list)
            and len(value_node[1][1]) >= 3
            and value_node[1][1][0] == "attribute"
            and value_node[1][1][1] == node[1]
            and value_node[1][1][2] == "get"
            and isinstance(value_node[1][2], (list, tuple))
            and len(value_node[1][2]) == 2
            and value_node[1][2][0] == node[2]
        ):
            return False
        binop = value_node[0]
        if value_kind == I64:
            ops = ("+", "-", "*", "//", "%", "|", "&", "^", "<<", ">>")
        else:
            ops = ("+", "-", "*", "/", "//", "%")
        if binop not in ops:
            return False
        if len(value_node[1]) >= 4 and value_node[1][3]:
            # keyword arguments: not this call's positional shape
            return False
        if not (
            isinstance(node[1], (list, tuple))
            and len(node[1]) >= 2
            and node[1][0] == "name"
        ):
            return False
        parts = (node[2], value_node[1][2][1], value_node[2])
        for part in parts:
            if self._node_contains_call(part):
                return False
            if not self._pure_assign_operand(part):
                return False
        return True

    def _conv_subscript_assign(self, node, op, null_obj):
        if len(node) >= 4:
            if (
                isinstance(node[1], (list, tuple))
                and len(node[1]) >= 2
                and node[1][0] == "name"
                and node[1][1] in self.cursor_kinds
                and isinstance(node[2], (list, tuple))
                and node[2][:2] == ["const", 0]
            ):
                value = self._coerce(
                    self._convert_node(node[3]), I64
                )
                self.current_builder.store(
                    value[1], self._cursor_slot(node[1][1])
                )
                return (OBJ, null_obj)
            value_node = node[3]
            target_kind = None
            if (
                isinstance(node[1], (list, tuple))
                and len(node[1]) >= 2
                and node[1][0] == "name"
            ):
                target_kind = self.var_kinds.get(node[1][1])
            self._refuse_none_str_key(target_kind, node[2])
            if (
                target_kind in RAWDICT_KINDS
                and self._is_counting_idiom(
                    node, value_node, RAWDICT_KINDS[target_kind]
                )
            ):
                # decided before anything is evaluated: the fused order
                # is its own (see _is_counting_idiom)
                value_kind = RAWDICT_KINDS[target_kind]
                obj_tv = self._convert_node(node[1])
                binop = value_node[0]
                default_bits_tv = self._coerce(
                    self._convert_node(value_node[1][2][1]),
                    value_kind,
                )
                default_bits = default_bits_tv[1]
                if value_kind == F64:
                    default_bits = self.current_builder.bitcast(
                        default_bits, ir.IntType(64)
                    )
                right_tv = self._convert_node(value_node[2])
                slot = self._rawdict_key_call(
                    obj_tv[0], obj_tv[1], node[2],
                    self.rawdict_int_entry, self.rawdict_str_entry,
                    (default_bits,),
                    "insert",
                )
                slot_i64 = self.current_builder.bitcast(
                    slot, ir.PointerType(ir.IntType(64))
                )
                current_bits = self.current_builder.load(slot_i64)
                if value_kind == F64:
                    current_tv = (
                        F64,
                        self.current_builder.bitcast(
                            current_bits, ir.DoubleType()
                        ),
                    )
                else:
                    current_tv = (I64, current_bits)
                self._refuse_none_binop(
                    binop, current_tv, right_tv, None, value_node[2]
                )
                result = self._typed_binop(
                    binop, current_tv, right_tv, None, value_node[2]
                )
                coerced = self._coerce(result, value_kind)
                store_bits = coerced[1]
                if value_kind == F64:
                    store_bits = self.current_builder.bitcast(
                        store_bits, ir.IntType(64)
                    )
                self.current_builder.store(store_bits, slot_i64)
                return (OBJ, null_obj)

            # CPython's order: the value first, then the container,
            # then the key (an assignment evaluates right to left). A
            # str value is copied into its slot kind right here, while
            # the buffer it was read from is surely still valid: the
            # container or the key may run code that reassigns it.
            #
            # A list / dict literal stored into a container KNOWN
            # statically to hold Json values is built raw right here -
            # once, and still first (evaluated as a dynamic value and
            # re-coerced below, every part of it ran twice). A container
            # whose kind only its evaluation tells stays on the general
            # path, where the re-coercion refuses the literal instead of
            # evaluating it a second time.
            val_built = (
                self._is_container_literal(node[3])
                and self._static_kind_of(node[1]) in (RAWLIST_JSON, RAWDICT_SJ)
            )
            if val_built:
                val_tv = self._build_json_container(node[3])
            else:
                val_tv = self._convert_node(node[3])
            obj_tv = self._convert_node(node[1])
            if obj_tv[0] == RAWLIST_S:
                # copy-on-write into the slot (old element freed)
                value = self._coerce(val_tv, RAWSTR)
                key_tv = self._convert_node(node[2])
                self._refuse_float_key(obj_tv, key_tv)
                self._refuse_word_int(node[2], key_tv)
                index = self._coerce(key_tv, I64)[1]
                self.current_builder.call(
                    self.rawlist_str_set,
                    [obj_tv[1], index, value[1]],
                )
                return (OBJ, null_obj)
            if obj_tv[0] in RAWLIST_KINDS:
                elem_kind = RAWLIST_KINDS[obj_tv[0]]
                # xs[i] = v on a list[Class]: v is an instance of the
                # class, or the store is refused
                elem_bits = self._instance_elem_word(
                    self._elem_class_of_node(node[1]), node[3], val_tv
                )
                if elem_bits is None:
                    if val_built and obj_tv[0] == RAWLIST_JSON:
                        value = val_tv
                    else:
                        value = self._convert_node_to_kind(
                            node[3], val_tv, elem_kind
                        )
                    elem_bits = value[1]
                key_tv = self._convert_node(node[2])
                self._refuse_float_key(obj_tv, key_tv)
                self._refuse_word_int(node[2], key_tv)
                index = self._coerce(key_tv, I64)[1]
                items_i64, index_eff = self._inline_list_slot(
                    obj_tv[1], index, "set",
                    "IndexError: list assignment index out of range",
                )
                if elem_kind == F64:
                    elem_bits = self.current_builder.bitcast(
                        value[1], ir.IntType(64)
                    )
                if elem_kind == JSON:
                    elem_bits = self.current_builder.ptrtoint(
                        value[1], ir.IntType(64)
                    )
                self.current_builder.store(
                    elem_bits,
                    self.current_builder.gep(items_i64, [index_eff]),
                )
                return (OBJ, null_obj)
            if obj_tv[0] in RAWDICT_KINDS:
                value_kind = RAWDICT_KINDS[obj_tv[0]]
                self._refuse_none_str_key(obj_tv[0], node[2])
                if val_built and obj_tv[0] == RAWDICT_SJ:
                    value = val_tv
                else:
                    value = self._convert_node_to_kind(
                        node[3], val_tv, value_kind
                    )
                val_bits = value[1]
                if value_kind == F64:
                    val_bits = self.current_builder.bitcast(
                        value[1], ir.IntType(64)
                    )
                if value_kind == JSON or value_kind == RAWSTR:
                    val_bits = self.current_builder.ptrtoint(
                        value[1], ir.IntType(64)
                    )
                self._rawdict_key_call(
                    obj_tv[0], obj_tv[1], node[2],
                    self.rawdict_set, self.rawdict_str_set,
                    (val_bits,),
                    "insert",
                )
                return (OBJ, null_obj)
            obj = self._box(obj_tv)
            key = self._box(self._convert_node(node[2]))
            # value, receiver, key - CPython's right-to-left order - then
            # the None literal takes no item assignment
            # (pyobj_subscript_set read the null box)
            self._refuse_none_node(
                node[1], "'NoneType' object does not support item assignment"
            )
            value = self._box(val_tv)
            self.current_builder.call(self.pyobj_subscript_set, [obj, key, value])
        return (OBJ, null_obj)

    def _conv_comprehension(self, node, op):
        # [elt for t in iter (if c)*] / {k: v ...} / {elt ...}:
        # desugar to build-collect loops (same shape as the
        # enumerate desugar). node[2] is a list of generators,
        # each [target, iter_node, conds]
        b = self.current_builder
        func = self.current_function
        if op == "list_comp":
            out = b.call(self.create_list, [], "")
        elif op == "set_comp":
            out = b.call(self.create_set, [], "")
        else:
            out = b.call(self.create_dict, [], "")
        scope = self._push_comprehension_scope(node[2])
        for gen in node[2]:
            target, iter_node, conds = gen[0], gen[1], gen[2] or ()
            is_range = (
                isinstance(iter_node, (list, tuple))
                and len(iter_node) >= 3
                and iter_node[0] == "call"
                and isinstance(iter_node[1], (list, tuple))
                and len(iter_node[1]) >= 2
                and iter_node[1][0] == "name"
                and iter_node[1][1] == "range"
            )
            idx_ptr = self._entry_alloca(ir.IntType(64), "lc_i")
            step_ptr = None
            if is_range:
                # the element IS the index (an int, known statically), so
                # the counter walks the range itself under the same rules
                # as the `for` statement. This copy used to read only the
                # last argument: [q for q in range(2, 10)] started at 0
                # and range(0, 10, 2) stopped after 0 and 1. The range is
                # evaluated first and the counter seeded from its start
                # (the seed used to precede the bound for every range).
                rargs = iter_node[2] if len(iter_node) > 2 else []
                _start, total, step = self._range_args(rargs)
                b.store(_start, idx_ptr)
                step_ptr = self._range_runtime_step(step)
                keys = None
                dict_shape = None
                elem_kind = I64
                elem_class = None
            else:
                b.store(ir.const_(ir.IntType(64), 0), idx_ptr)
                step = None
                src_tv = self._convert_node(iter_node)
                src_obj = self._box(src_tv)
                keys = b.call(self.pyobj_iter_keys, [src_obj])
                dict_shape = self._capture_dict_shape(src_obj)
                # what the elements ARE, when the iterable says so: a
                # typed list yields its element kind, anything else is
                # dynamic. This is the only ground on which a shadowed
                # typed slot may take an element unboxed (below)
                elem_kind = OBJ
                elem_class = None
                if src_tv[0] in RAWLIST_KINDS and src_tv[0] != RAWLIST_JSON:
                    if src_tv[0] == RAWLIST_I:
                        # a list[Class]: its elements are instances of
                        # that class (the box of the list holds them as
                        # such, _box_instance_list) - so the target is
                        # no plain int here
                        elem_class = self._elem_class_of_node(iter_node)
                    if elem_class is None:
                        elem_kind = RAWLIST_KINDS[src_tv[0]]
                    else:
                        elem_kind = _inst_kind(elem_class)
            cond_blk = func.append_basic_block("lc_cond")
            body_blk = func.append_basic_block("lc_body")
            done_blk = func.append_basic_block("lc_done")
            b.branch(cond_blk)
            b.position_at_end(cond_blk)
            if dict_shape is not None:
                self._watch_dict_shape(src_obj, dict_shape)
                total = b.call(self.list_length, [keys])
            # else: a range - its bound is fixed, computed above
            cur = b.load(idx_ptr)
            if is_range:
                more = self._range_has_more(b, cur, total, step, step_ptr)
            else:
                more = b.icmp_signed("<", cur, total)
            b.cbranch(more, body_blk, done_blk)
            b.position_at_end(body_blk)
            if keys is not None:
                # the list was boxed by _box: an instance-element list
                # is a list of its INSTANCES there (_box_instance_list),
                # so the element already is the instance - a field
                # read, a method call and == see it as one
                elem = b.call(
                    self.list_get,
                    [keys, b.call(self.create_int, [cur])],
                )
            else:
                elem = b.call(self.create_int, [cur])
            self._bind_comprehension_target(target, elem, scope, elem_kind, elem_class)
            # evaluate the conditions in order, each in the block the
            # previous one fell through to; any False skips the append.
            # A second `if` used to be emitted after the first one's
            # terminator (the builder refused, so it never compiled)
            keep_blk = b.block
            skip_blk = func.append_basic_block("lc_skip")
            ok_blk = func.append_basic_block("lc_emit")
            for n, cond_node in enumerate(conds):
                cblk = self._convert_node(cond_node)
                last = n == len(conds) - 1
                nxt = ok_blk if last else func.append_basic_block("lc_test")
                self.current_builder.cbranch(
                    self._to_i1_cond(cblk), nxt, skip_blk
                )
                if not last:
                    self.current_builder.position_at_end(nxt)
            if not keep_blk.is_terminated and self.current_builder.block is keep_blk:
                self.current_builder.branch(ok_blk)
            b.position_at_end(ok_blk)
            if op == "dict_comp":
                key_node, value_node = node[1]
                key_tv = self._convert_node(key_node)
                val_tv = self._convert_node(value_node)
                b.call(
                    self.pyobj_subscript_set,
                    [out, self._box(key_tv), self._box(val_tv)],
                )
            elif op == "set_comp":
                elem_tv = self._convert_node(node[1])
                b.call(
                    self.pyobj_set_add, [out, self._box(elem_tv)]
                )
            else:
                elem_val = self._convert_node(node[1])
                b.call(self.list_append, [out, self._box(elem_val)])
            b.branch(skip_blk)
            b.position_at_end(skip_blk)
            if is_range:
                self._range_advance(b, idx_ptr, step, step_ptr)
            else:
                b.store(
                    b.add(b.load(idx_ptr), ir.const_(ir.IntType(64), 1)),
                    idx_ptr,
                )
            b.branch(cond_blk)
            b.position_at_end(done_blk)
        self._pop_comprehension_scope(scope)
        return (OBJ, out)

    def _push_comprehension_scope(self, generators: Any) -> list:
        """Python 3 scopes the targets of a comprehension to the
        comprehension itself. The loops bind through the ordinary slot
        of each target name, so a name that already holds a value gets
        that value saved here and put back by _pop_comprehension_scope
        (the old converter clobbered it: after `x = 5; y = [x for x in
        xs]` x was the last element).

        Returns [saved, fresh]. `saved` is (name, kind, saved value) per
        shadowed slot: a dynamic slot takes the boxed element as is, a
        typed one (str, int, float) takes it unboxed into its own kind.

        `fresh` names the targets that had NO slot before: the
        comprehension creates it (it declares them dynamic), and
        _pop_comprehension_scope retires each of them again - in Python
        the binding ends with the comprehension. (A name an earlier
        comprehension retired is in this list too, so it is retired
        again afterwards.)

        A str slot's value is saved as a COPY: binding an element drops
        the slot's previous buffer, which would be the saved one.

        Returns [saved, fresh, classed]: `classed` collects the target
        names whose CLASS record a comprehension over an instance-element
        list sets while it runs (_bind_comprehension_target), to be
        dropped again by _pop_comprehension_scope."""
        b = self.current_builder
        saved = []
        fresh = []
        for name in _comp_target_names(generators):
            if name not in self.variables:
                fresh.append(name)
                continue
            kind = self.var_kinds[name]
            held = b.load(self.variables[name])
            if kind == RAWSTR:
                held = self._copy_rawstr_or_null(held)
                # the copy is the slot's to free from here on, even
                # when the slot only borrowed its buffer before
                self._owned_strs.add(name)
            saved.append((name, kind, held))
        return [saved, fresh, []]

    def _pop_comprehension_scope(self, scope: list) -> None:
        """Close the scope _push_comprehension_scope opened: every
        shadowed name gets its earlier value back. A str slot owns its
        buffer, so the element bound last dies here - unless nothing was
        bound and the slot still holds the saved copy itself. Every
        fresh target is retired: the comprehension's binding of it is
        over. The class records the comprehension gave its targets go
        too: the name is not an instance of that class any more."""
        b = self.current_builder
        for name, kind, old in scope[0]:
            if kind == RAWSTR:
                func = self.current_function
                held = b.load(self.variables[name])
                do_free = func.append_basic_block("sh_free")
                keep = func.append_basic_block("sh_keep")
                b.cbranch(b.icmp_signed("==", held, old), keep, do_free)
                b.position_at_end(do_free)
                b.call(self.rawstr_free, [held])
                b.branch(keep)
                b.position_at_end(keep)
            b.store(old, self.variables[name])
        for name in scope[1]:
            self._retire_comprehension_target(name)
        for name in scope[2]:
            self._var_class.pop(name, None)

    def _retire_comprehension_target(self, name: str) -> None:
        """The comprehension created this name's slot and the name had
        none before: the slot leaves the name's reach - a read of the
        name afterwards takes the path of a name that was never defined
        (_load_var). It used to stay in self.variables and answered the
        last element (`ys = [q for q in xs]; print(q)` printed 3 where
        CPython raises NameError).

        The KIND stays: a later real binding of the same name resolves
        to the same dynamic representation and takes the slot back
        (_declare_var / _reuse_retired_slot), so no second @"q" opens
        and the program's bytes are those of a name that was never
        retired. The slot holds a boxed element, never an owned buffer,
        so nothing is left to free."""
        slot = self.variables.pop(name, None)
        if slot is None:
            return
        self._comp_retired[name] = slot
        if self.current_function is not None and self.current_function.name == "main":
            self._module_comp_retired[name] = True

    def _copy_rawstr_or_null(self, ptr: Any) -> Any:
        """rawstr_copy of a str slot's content, or null when the slot is
        still empty (a declared but unassigned `x: str`)."""
        b = self.current_builder
        func = self.current_function
        null_ptr = ir.const_(ir.PointerType(ir.IntType(8)), None)
        from_blk = b.block
        do_copy = func.append_basic_block("sh_copy")
        done = func.append_basic_block("sh_copied")
        b.cbranch(b.icmp_signed("==", ptr, null_ptr), done, do_copy)
        b.position_at_end(do_copy)
        fresh = b.call(self.rawstr_copy, [ptr])
        b.branch(done)
        b.position_at_end(done)
        merged = b.phi(ir.PointerType(ir.IntType(8)))
        merged.add_incoming(null_ptr, from_blk)
        merged.add_incoming(fresh, do_copy)
        return merged

    def _typed_shadow(self, saved: list, name: str, elem_kind: str):
        """The (name, kind, ...) entry of a comprehension target that
        shadows an existing TYPED slot of exactly the elements' kind -
        the only case where the unboxed element is known to fit it. None
        for a fresh or dynamic name (or a kind mismatch, which
        _reject_typed_shadow then reports)."""
        for entry in saved:
            if entry[0] == name and entry[1] != OBJ and entry[1] == elem_kind:
                return entry
        return None

    def _reject_typed_shadow(self, saved: list, name: str) -> None:
        """A typed slot shadowed by elements of another (or dynamic)
        kind: unboxing them into the slot would read the box with the
        wrong tag - `[x for x in strs]` after `x = 5` answered [1, 1]."""
        for entry in saved:
            if entry[0] == name and entry[1] != OBJ:
                raise ValueError(
                    "comprehension target '" + name + "' shadows a "
                    + entry[1] + " variable and the elements are not of "
                    "that kind - rename the target"
                )

    def _bind_typed_comprehension_element(self, name: str, kind: str, elem: Any):
        """Bind one boxed comprehension element into a shadowed TYPED
        slot, unboxed to the slot's kind. A str arrives as a fresh owned
        copy through the slot's own drop-on-overwrite discipline (the
        unbox registered it as a statement temporary - the slot owns it
        now, so that registration ends here)."""
        b = self.current_builder
        coerced = self._coerce((OBJ, elem), kind)
        if kind == RAWSTR:
            if coerced[1].name in self._owned_str_fresh:
                self._owned_fresh_del(self._owned_str_fresh, coerced[1].name)
            self._store_rawstr(name, coerced[1])
            return
        b.store(coerced[1], self.variables[name])

    def _convert_bool_chain(self, op: str, operand_nodes: list) -> Tuple[str, Any]:
        """N-ary short-circuit and/or over TypedValues."""
        is_and = op == "and"
        operand_kinds = []
        for n in operand_nodes:
            operand_kinds.append(self._static_kind_of(n))
        all_i1 = _all_of_kind(operand_kinds, I1)

        result_ptr = self._entry_alloca(
            ir.IntType(1) if all_i1 else ir.PointerType(self.pyobj.pyobj_type),
            'sc_result',
        )
        end_block = self.current_function.append_basic_block("sc_end")

        for index, operand_node in enumerate(operand_nodes):
            value = self._convert_node(operand_node)
            last = index == len(operand_nodes) - 1
            if last:
                stored = self._coerce(value, I1 if all_i1 else OBJ)
                self.current_builder.store(stored[1], result_ptr)
                self.current_builder.branch(end_block)
                break
            truthy = self._to_i1_cond(value)
            finish_block = self.current_function.append_basic_block("sc_finish")
            next_block = self.current_function.append_basic_block("sc_next")
            if is_and:
                self.current_builder.cbranch(truthy, next_block, finish_block)
            else:
                self.current_builder.cbranch(truthy, finish_block, next_block)

            self.current_builder.position_at_end(finish_block)
            stored = self._coerce(value, I1 if all_i1 else OBJ)
            self.current_builder.store(stored[1], result_ptr)
            self.current_builder.branch(end_block)
            self.current_builder.position_at_end(next_block)

        self.current_builder.position_at_end(end_block)
        result = self.current_builder.load(result_ptr)
        return (I1 if all_i1 else OBJ, result)

    def _bind_comprehension_target(
        self, target: Any, item: Any, scope: list, elem_kind: str,
        elem_class: Optional[str],
    ) -> None:
        """Bind one comprehension element to the generator's target, as
        dynamic slots (or unboxed into a typed slot it shadows, when the
        iterable states the element kind). A tuple target (`[n for n, s
        in rows]`) binds each name from the boxed element's fields, like
        a for statement's.

        `elem_class` is the class of the elements of an instance-element
        list, None for every other iterable. A target bound dynamically
        is then an instance of that class for the rest of the
        comprehension: its class record says so (_class_of_node), so a
        field read is a class dispatch on the box and an operator on the
        target is refused as an instance - the target used to be a
        plain int box holding the address.

        A tuple target used to be skipped silently: the names kept
        whatever they held before, so `[n for n, s in rows]` after a
        `for n, s in rows` loop answered [2, 2] instead of [1, 2].

        `scope` is what _push_comprehension_scope returned: the slots
        this comprehension shadows ([0], the ones a typed element may be
        unboxed into) and its fresh targets ([1])."""
        b = self.current_builder
        saved = scope[0]
        is_name = (
            isinstance(target, (list, tuple))
            and len(target) >= 2
            and target[0] == "name"
        )
        if is_name:
            shadow = self._typed_shadow(saved, target[1], elem_kind)
            if shadow is not None:
                self._bind_typed_comprehension_element(target[1], shadow[1], item)
                return
            self._reject_typed_shadow(saved, target[1])
            self._declare_var(target[1], OBJ)
            b.store(item, self.variables[target[1]])
            if elem_class is not None:
                scope[2].append(target[1])
                self._var_class[target[1]] = elem_class
            return
        if (
            isinstance(target, (list, tuple))
            and len(target) >= 2
            and target[0] == "tuple"
        ):
            targets = target[1]
            actual_n = b.call(self.pyobj_len_raw, [item])
            self._panic_if(
                b.icmp_signed(
                    "!=", actual_n, ir.const_(ir.IntType(64), len(targets))
                ),
                "ValueError: unpacking mismatch",
            )
            for t_idx, part in enumerate(targets):
                if (
                    isinstance(part, (list, tuple))
                    and len(part) >= 2
                    and part[0] == "name"
                ):
                    idx_obj = b.call(
                        self.create_int,
                        [ir.const_(ir.IntType(64), t_idx)],
                    )
                    field = b.call(self.pyobj_subscript, [item, idx_obj])
                    shadow = self._typed_shadow(saved, part[1], OBJ)
                    if shadow is not None:
                        self._bind_typed_comprehension_element(
                            part[1], shadow[1], field
                        )
                        continue
                    self._reject_typed_shadow(saved, part[1])
                    self._declare_var(part[1], OBJ)
                    b.store(field, self.variables[part[1]])
                else:
                    raise ValueError("unsupported comprehension target")
            return
        raise ValueError("unsupported comprehension target")

    def _static_kind_of(self, node: Any) -> str:
        """Best-effort static kind of an expression node (no inference:
        only annotations, names already declared, and literal types)."""
        if not isinstance(node, list) or len(node) == 0:
            return OBJ
        if node[0] == "const":
            return self._const_kind(node[1]) or OBJ
        if node[0] == "name" and node[1] in self.var_kinds:
            return self.var_kinds[node[1]]
        return OBJ

    def _literal_shape(self, node: Any) -> str:
        """What a value node is, known without inference and without
        converting it: the kind of a constant or of a declared name, or
        the Python type of a container literal ('list', 'dict', 'tuple',
        'set'). '' for anything else - a value that is dynamic here."""
        if not isinstance(node, (list, tuple)) or len(node) < 2:
            return ""
        tag = node[0]
        if tag == "const":
            value = node[1]
            if isinstance(value, bool):
                return I1
            if isinstance(value, int):
                return I64
            if isinstance(value, float):
                return F64
            if isinstance(value, str):
                return RAWSTR
            if isinstance(value, list):
                return "list"
            if isinstance(value, tuple):
                return "tuple"
            if isinstance(value, dict):
                return "dict"
            return ""
        if tag == "name" and isinstance(node[1], str):
            kind = self.var_kinds.get(node[1])
            if kind is None or kind == OBJ:
                return ""
            return kind
        if tag in ("list", "dict", "tuple", "set"):
            return tag
        return ""

    def _refuse_known_kind(self, node: Any, target: str) -> None:
        """Binding into a slot of a raw container kind: a value whose
        kind is known up front (a constant, a declared name, a container
        literal) and is not a container of the slot's own family is
        refused here, at compile time. It used to reach the unbox
        boundary, where a dict literal, a tuple or a str bound to a
        list[int] / list[str] slot was read as a list struct (a fault).
        A dynamic value is not this function's business: the runtime
        unboxer checks its tag."""
        if target not in RAWLIST_KINDS and target not in RAWDICT_KINDS:
            return
        shape = self._literal_shape(node)
        if shape == "" or shape == target:
            return
        if shape == "list" and target in RAWLIST_KINDS:
            return
        raise TypeError(f"cannot coerce {shape} to {target}")

    def _is_instance_word(self, node: Any) -> bool:
        """True when the int this node evaluates to is an instance WORD:
        the pointer a list[Class] element rides as - the element read
        itself, a name holding one, the element pop() answers, or a call
        whose return class is on record. False for everything that is an
        int."""
        if self._class_of_node(node) is not None:
            return True
        if not self._is_element_read_node(node):
            return False
        base = node[1] if node[0] == "subscript" else node[1][1]
        if not (isinstance(base, (list, tuple)) and len(base) >= 2):
            return False
        if base[0] == "name" and self.var_kinds.get(base[1]) == RAWLIST_I:
            # The element of a raw int-width list NAME: a `list[Class]`
            # parameter keeps no element class on record (only an
            # ann_assign records one), and its words reach instance
            # slots through exactly this read (`st: Tok = toks[i]`)
            return True
        # any other base (a field: holder.items[i], holder.items.pop()):
        # the element class on record for it
        return self._class_of_node(
            ["subscript", base, ["const", 0]]
        ) is not None

    def _refuse_int_word(self, node: Any, tv: Tuple[str, Any],
                         target: str) -> None:
        """An int is bound to an instance slot only as a word
        (_is_instance_word). Any other int - a call the inference proved
        to return int, arithmetic, an int variable - is a TypeError here,
        at compile time: the coercion made an address of it, and the
        first field read faulted (`t: T = T(1); t = mk()`, mk answering
        5, SIGSEGV'd on both planes)."""
        if not _is_inst(target) or tv[0] != I64:
            return
        if self._is_instance_word(node):
            return
        raise TypeError(f"cannot coerce {I64} to {target}")

    def _refuse_non_instance_elem(
        self, elem_class: str, value_node: Any, value_tv: Tuple[str, Any]
    ) -> None:
        """A value that is statically NOT an instance of `elem_class` is
        never stored into a `list[elem_class]` - TypeError here, at
        compile time, in the style of _refuse_int_word. The element
        class is what every reader of that list goes by (`xs[i].x` is a
        field read, an operator on `xs[i]` is refused as an instance): an
        int, a str or an instance of another class stored unchecked made
        the next field read fault (`xs.append(5); print(xs[2].x)`,
        SIGSEGV on both planes). A dynamic value is not this function's
        business: _instance_elem_word checks its box at run time."""
        if value_tv[0] == OBJ:
            shape = self._literal_shape(value_node)
            if shape in (RAWSTR, "list", "tuple", "dict"):
                # dynamic in the converter's eyes, but known here: a
                # string literal, a container literal (`xs.append("s")`
                # waited for the run-time check)
                raise TypeError(
                    f"cannot coerce {shape} to instance:{elem_class}"
                )
            return
        if _is_inst(value_tv[0]):
            cls = _kind_cls(value_tv[0])
            if cls is None or cls == elem_class:
                # a class the converter has no layout for is not
                # known to be another one
                return
        elif (
            value_tv[0] == I64
            and self._class_of_node(value_node) == elem_class
        ):
            # an instance WORD: an element of another list of this
            # class, a name bound from one
            return
        raise TypeError(
            f"cannot coerce {value_tv[0]} to instance:{elem_class}"
        )

    def _refuse_instance_list_slice(self, base_node: Any) -> None:
        """xs[a:b] on a list[Class] is refused here, by name. The slice
        goes through the boxed world: _box turns every element word into
        an INT box, and nothing on the way back knows they are
        instances - `ys = xs[0:1]` then compared, added to and PRINTED
        the addresses, and a field read off `ys[0]` was a run-time
        AttributeError on an int. (The elements of the list itself are
        classed on record, the slice's are not: it is a new list.)"""
        elem_class = self._elem_class_of_node(base_node)
        if elem_class is None:
            return
        raise TypeError(
            f"slicing a list[{elem_class}] is not supported (a slice "
            f"would hold its instances as ints) - copy the elements in "
            f"a loop"
        )

    def _bind_class_record(
        self, target: str, value_node: Any, value_tv: Tuple[str, Any]
    ) -> None:
        """The class record a binding gives its name: the value's class
        when the value is statically an instance - of an instance kind,
        an instance word (an element of a list of that class), a call
        whose return class is on record - and NO record for every other
        value: the name is not an instance then (`t = xs[0]; t = 7` kept
        the record, and `t.x` then read the address 7: SIGSEGV on both
        planes; now `t.x` is the ordinary "'int' object has no
        attribute")."""
        if _is_inst(value_tv[0]):
            cls = _kind_cls(value_tv[0])
        elif value_tv[0] in (I64, OBJ):
            cls = self._class_of_node(value_node)
        else:
            cls = None
        if cls is not None:
            self._var_class[target] = cls
        else:
            self._var_class.pop(target, None)

    def _param_annotation(self, callee_def: Any, param_index: int) -> Any:
        """A callee's written parameter annotation at `param_index`;
        None when the callee has none there."""
        if not isinstance(callee_def, (list, tuple)) or len(callee_def) <= 4:
            return None
        if not isinstance(callee_def[2], (list, tuple)) or param_index >= len(callee_def[2]):
            return None
        anns = callee_def[4] if isinstance(callee_def[4], (list, tuple)) else ()
        if param_index >= len(anns):
            return None
        return anns[param_index]

    def _param_class(self, callee_def: Any, param_index: int) -> Optional[str]:
        """The class a callee's parameter is declared with
        (`def f(p: Token)`); None for any other parameter."""
        ann = self._param_annotation(callee_def, param_index)
        if (
            isinstance(ann, (list, tuple))
            and len(ann) >= 2
            and ann[0] == "name"
            and ann[1] in self._class_layouts
        ):
            return ann[1]
        return None

    def _coerce_call_arg(
        self, arg_tv: Tuple[str, Any], target: Optional[str],
        callee_def: Any, param_index: int,
    ) -> Tuple[str, Any]:
        """`self._coerce(arg_tv, target)` at a call site. A dynamic value
        for a parameter declared with a class must be an instance OF
        THAT class (_unbox): the tag-only unbox took any instance - one
        of another class handed to `def f(p: C)` made every `p.x` in the
        callee go through the wrong record."""
        if target == INSTANCE and arg_tv[0] == OBJ:
            cls = self._param_class(callee_def, param_index)
            if cls is not None and cls in self._class_ids:
                return (INSTANCE, self._unbox(arg_tv[1], _inst_kind(cls)))
        return self._coerce(arg_tv, target)

    def _param_list_class(self, callee_def: Any, param_index: int) -> Optional[str]:
        """The element class of a callee's `list[Class]` parameter
        (`def f(items: list[Token])`), read off its written annotation;
        None for any other parameter."""
        ann = self._param_annotation(callee_def, param_index)
        if (
            isinstance(ann, (list, tuple))
            and len(ann) >= 3
            and ann[0] == "subscript"
            and isinstance(ann[1], (list, tuple))
            and len(ann[1]) >= 2
            and ann[1][0] == "name"
            and ann[1][1] == "list"
            and isinstance(ann[2], (list, tuple))
            and len(ann[2]) >= 2
            and ann[2][0] == "name"
            and ann[2][1] in self._class_layouts
        ):
            return ann[2][1]
        return None

    def _instance_list_arg(
        self, arg_node: Any, arg_tv: Tuple[str, Any], callee_def: Any,
        param_index: int,
    ) -> Optional[Any]:
        """The raw list an argument is passed as to a `list[Class]`
        parameter - None when the parameter is of another kind, or when
        the argument already is a list of the class (the caller's own
        conversion). Inside the callee the elements ARE instances of the
        class on record (`items[0].x` is a field read), so the class
        becomes a checked fact here, at the call site:

          * a typed list[int] is refused: an int handed in made the
            first field read fault (`f([1, 2])`, `f(xs)` with
            xs: list[int]: SIGSEGV on both planes);
          * a list literal with an element that is statically not an
            instance of the class is refused too;
          * every other dynamic list (a literal of computed elements, a
            list held by an unannotated name, a call result) is
            converted here, and each of its elements is checked at run
            time (_dynamic_instance_word). The list unboxer it goes
            through otherwise takes any instance box's pointer, of
            whatever class - and a list of ints unchecked."""
        elem_class = self._param_list_class(callee_def, param_index)
        if elem_class is None:
            return None
        arg_class = self._elem_class_of_node(arg_node)
        if arg_class == elem_class:
            return None
        if arg_class is not None or arg_tv[0] == RAWLIST_I:
            # a typed raw int-list with no element class on record is
            # a list[int]; (a typed list of another kind is the
            # caller's own "expected ..., got ..." error)
            raise TypeError(
                f"cannot pass a list[{arg_class or 'int'}] to a "
                f"list[{elem_class}] parameter"
            )
        if arg_tv[0] != OBJ:
            # a typed list of another element kind: not this function's
            return None
        if (
            isinstance(arg_node, (list, tuple))
            and len(arg_node) >= 1
            and arg_node[0] == "list"
        ):
            unknown = False
            for element_node in arg_node[1]:
                cls = self._class_of_node(element_node)
                if cls == elem_class:
                    continue
                if (
                    cls is not None
                    or self._is_none_node(element_node)
                    or self._literal_shape(element_node) != ""
                ):
                    # an instance of another class, None, or a value of
                    # another kind - known without evaluating it
                    raise TypeError(
                        f"cannot pass a list holding a value that is not "
                        f"a {elem_class} to a list[{elem_class}] parameter"
                    )
                unknown = True
            if not unknown:
                # every element is statically an instance of the class
                return None
        return self._pylist_instance_words(
            self.current_builder, arg_tv[1], elem_class
        )

    def _instance_word_class(
        self, node: Any, tv: Tuple[str, Any]
    ) -> Optional[str]:
        """The class of an i64 value that is an instance WORD (an
        element of a list[Class], a name bound from one); None when the
        int is an int."""
        cls = self._word_value_class(tv)
        if cls is not None:
            return cls
        if tv[0] == I64 and self._is_instance_word(node):
            return self._class_of_node(node)
        return None

    def _rebind_class_record(
        self, target: str, value_node: Any, value_tv: Tuple[str, Any],
        target_kind: Optional[str],
    ) -> None:
        """A name is bound to a new value: its class record follows what
        the slot will hold. An int slot that receives an instance word
        (`t2 = t`, both bound from elements of a list[Class]) holds that
        word, so the name gets the word's class - and an int slot that
        receives any other int has no record (`t = xs[0]; t = 7` kept
        it, and `t.x` then read the address 7). Any other slot with a
        record follows the value (_bind_class_record), except an
        instance slot taking a dynamic value: the checked unbox accepts
        an instance of any class - which one is not this function's to
        know - so the slot keeps its own."""
        if target_kind == I64 and value_tv[0] == I64:
            cls = self._instance_word_class(value_node, value_tv)
            if cls is not None:
                self._var_class[target] = cls
            else:
                self._var_class.pop(target, None)
            return
        if self._var_class.get(target) is None:
            return
        if value_tv[0] == OBJ and _is_inst(target_kind):
            return
        self._bind_class_record(target, value_node, value_tv)

    def _word_slot_store(self, target: str, value_tv: Tuple[str, Any]) -> Any:
        """An instance goes into a name that holds instance WORDS (one
        bound from an element of a list[Class]) as the word, its class
        on record - the store the i64 coercion did for every int slot
        until it was refused (an int slot is no instance slot)."""
        cls = _kind_cls(value_tv[0])
        if cls is not None:
            self._var_class[target] = cls
        word = self.current_builder.ptrtoint(value_tv[1], ir.IntType(64))
        self._declare_var(target, I64)
        self.current_builder.store(word, self.variables[target])
        return word

    def _store_instance(
        self, target: str, value_tv: Tuple[str, Any], record_cls: Optional[str]
    ) -> None:
        """Bind a name to a statically known instance: an instance slot
        with the class on record (`record_cls`) - unless the name
        ALREADY holds instances as words (it was bound from an element
        of a list[Class]): then that is its slot, and the instance goes
        in as the word (_word_slot_store). Rebinding such a name used
        to be refused ("already holds a value of kind i64 and cannot be
        redeclared as instance"). The record is written only here, after
        the question: it is what tells the two slots apart."""
        if (
            self.var_kinds.get(target) == I64
            and self._var_class.get(target) is not None
        ):
            self._word_slot_store(target, value_tv)
            return
        if record_cls:
            self._var_class[target] = record_cls
        self._declare_var(target, INSTANCE)
        self.current_builder.store(value_tv[1], self.variables[target])

    def _refuse_word_int(self, node: Any, tv: Tuple[str, Any]) -> None:
        """An instance word where an int is required (an index, a range
        bound): TypeError here, at compile time. The i64 coercion is
        the identity for the word, and the pointer's bits served as the
        number (`range(xs[0])` looped on the address, `xs[t]` indexed
        by it)."""
        cls = self._instance_word_class(node, tv)
        if cls is not None:
            raise TypeError(f"cannot coerce instance:{cls} to {I64}")

    def _int_operand(self, node: Any) -> Any:
        """`self._coerce(self._convert_node(node), I64)` for a value that
        must be an int (see _refuse_word_int)."""
        tv = self._convert_node(node)
        self._refuse_word_int(node, tv)
        return self._coerce(tv, I64)

    def _refuse_word_arg(self, node: Any, tv: Tuple[str, Any],
                         target: str) -> None:
        """The mirror of _refuse_int_word at a call site: an instance
        word is never passed to a parameter of another raw kind - for
        an int parameter it IS an i64, and the identity coercion let
        the address through. An instance parameter takes the word (it
        is the pointer), an object one the box."""
        if _is_inst(target):
            return
        self._refuse_word_int(node, tv)

    def _rebind_list_record(
        self, target: str, value_node: Any, value_tv: Tuple[str, Any],
        target_kind: Optional[str],
    ) -> None:
        """The element class on record for a list name (`xs: list[C]`)
        follows what the name is bound to, exactly like a class record.
        A list of that class on record (a list[C] name, field or call
        result) keeps / gives the record; a typed list[int] is refused;
        every other value DROPS it - a dynamic one that is not converted
        into the class's list on the way (a dynamic list for a name ON
        record is, element by element, in _conv_assign; its unboxer
        makes an int of every element, and a record kept over it made
        the next field read trust an int: `ys: list[C] = dl; ys[0].x`
        SIGSEGV'd on both planes) and a value the converter has no
        element class for. A slot of another kind is no list of the
        class either."""
        if target_kind != RAWLIST_I or value_tv[0] == OBJ:
            self._list_elem_class.pop(target, None)
            return
        if value_tv[0] != RAWLIST_I:
            return
        cls = self._elem_class_of_node(value_node)
        if cls is not None:
            self._list_elem_class[target] = cls
            return
        held = self._list_elem_class.get(target)
        if (
            held is not None
            and isinstance(value_node, (list, tuple))
            and len(value_node) >= 2
            and value_node[0] == "name"
        ):
            # a typed list name with no element class on record IS a
            # list[int]
            raise TypeError(f"cannot coerce list[int] to list[{held}]")
        self._list_elem_class.pop(target, None)

    def _drop_word_class_records(self, target_node: Any) -> None:
        """A for-loop target is a binding like any other: a name that
        holds an instance WORD (bound from an element of a list[Class])
        loses its class record here. The loops over an instance-element
        list refuse an existing word target as before; one over ints
        used to leave the record behind, and a later field read trusted
        it (the address of an int)."""
        names: List[str] = []
        _bound_names(target_node, names)
        for name in names:
            if self.var_kinds.get(name) == I64:
                self._var_class.pop(name, None)

    def _instance_elem_word(
        self, elem_class: Optional[str], value_node: Any, value_tv: Tuple[str, Any]
    ) -> Optional[Any]:
        """The i64 word a value rides as in an instance-element list
        (the pointer), or None when `elem_class` is - the list is not an
        instance-element list and the store is an ordinary one, the
        caller's as before. This is the one place a value ENTERS such a
        list, so it is where the element class becomes a checked fact:
        statically not an instance of the class is a compile-time
        TypeError; a dynamic value is taken as an instance of the class
        at run time (_dynamic_instance_word: any other box is a
        TypeError - None included: an element is never the null
        instance)."""
        if elem_class is None:
            return None
        self._refuse_non_instance_elem(elem_class, value_node, value_tv)
        if _is_inst(value_tv[0]):
            return self.current_builder.ptrtoint(
                value_tv[1], ir.IntType(64)
            )
        if value_tv[0] != OBJ:
            return value_tv[1]
        self._refuse_none_node(
            value_node,
            "'NoneType' object cannot be stored in a list[" + elem_class + "]",
        )
        return self._dynamic_instance_word(value_tv[1], elem_class)

    def _refuse_aug_into_instance_list(self, elem_class: Optional[str], rhs_node: Any) -> None:
        """`xs += rhs` on an instance-element list. The concatenation
        goes through the boxed world: the list and the right-hand side
        are boxed, pyobj_add joins them and pylist_to_rawlist reads the
        elements back - an int box passes that reader unchecked, and the
        list's element class is no longer a fact. So the right-hand side
        must be provably made of the class: a list literal whose every
        element is statically an instance of it, or another list of that
        class on record. Anything else is refused here, by name."""
        if elem_class is None:
            return
        ok = False
        if (
            isinstance(rhs_node, (list, tuple))
            and len(rhs_node) >= 1
            and rhs_node[0] == "list"
        ):
            ok = True
            for element_node in rhs_node[1]:
                if self._class_of_node(element_node) != elem_class:
                    ok = False
        elif self._elem_class_of_node(rhs_node) == elem_class:
            ok = True
        if not ok:
            raise TypeError(
                f"'+=' on a list[{elem_class}] takes a list literal of "
                f"{elem_class} instances or another list[{elem_class}] "
                f"- append each element"
            )

    def _convert_for(self, node: list) -> Tuple[str, Any]:
        target_node, iter_node, body_stmts = node[1], node[2], node[3]
        self._reuse_retired_targets(target_node)
        self._drop_word_class_records(target_node)

        # `for i, x in enumerate(seq)` desugars to a plain `for x in seq`
        # with a hidden counter: counter=0; loop { i = counter; body;
        # counter += 1 }. Static scalars stay scalars; dynamic seqs keep
        # the generic boxed iterator.
        if (
            isinstance(iter_node, (list, tuple))
            and len(iter_node) >= 3
            and iter_node[0] == "call"
            and isinstance(iter_node[1], (list, tuple))
            and len(iter_node[1]) >= 2
            and iter_node[1][0] == "name"
            and iter_node[1][1] == "enumerate"
            and len(iter_node[2]) == 1
            and isinstance(target_node, (list, tuple))
            and len(target_node) >= 2
            and target_node[0] == "tuple_unpack"
            and len(target_node[1]) == 2
            and _all_str(target_node[1])
        ):
            idx_name, val_name = target_node[1]
            existing_idx = self.var_kinds.get(idx_name)
            if existing_idx is not None and existing_idx not in (OBJ, I64):
                raise TypeError(
                    f"for-loop target '{idx_name}' has type {existing_idx}; "
                    f"cannot assign {I64}"
                )
            counter_name = "__enum_ctr_" + str(self._enum_ctr_seq)
            self._enum_ctr_seq += 1
            seq_node = iter_node[2][0]
            self._convert_statement(
                ["assign", counter_name, ["const", 0], None]
            )
            # the counter must advance BEFORE the body: a `continue` in
            # the body would skip a trailing increment and pin every
            # iteration at index 0 (Python's enumerate advances on
            # continue too)
            desugared_body = [
                ["assign", idx_name, ["name", counter_name], None],
                ["aug_assign", ["name", counter_name], "+=", ["const", 1]],
            ] + list(body_stmts)
            return self._convert_for(
                ["for", ["name", val_name], seq_node, desugared_body,
                 node[4] if len(node) > 4 else []]
            )

        is_range_iter = (
            isinstance(iter_node, list)
            and len(iter_node) >= 3
            and iter_node[0] == "call"
            and isinstance(iter_node[1], list)
            and len(iter_node[1]) >= 2
            and iter_node[1][0] == "name"
            and iter_node[1][1] == "range"
        )

        if not is_range_iter:
            return self._convert_list_for_loop(target_node, iter_node, body_stmts)

        start, stop, step = self._range_args(
            iter_node[2] if len(iter_node) > 2 else [])
        step_ptr = self._range_runtime_step(step)
        i64 = ir.IntType(64)

        loop_init = self.current_function.append_basic_block("loop_init")
        loop_cond = self.current_function.append_basic_block("loop_cond")
        loop_body = self.current_function.append_basic_block("loop_body")
        loop_end = self.current_function.append_basic_block("loop_end")
        incr_block = self.current_function.append_basic_block("loop_incr")

        counter_ptr = self._entry_alloca(i64, 'range_counter')
        self.current_builder.store(start, counter_ptr)
        self.current_builder.branch(loop_init)
        # loop_init kept for block ordering parity with the dynamic backend
        self.current_builder.position_at_end(loop_init)
        self.current_builder.branch(loop_cond)

        self.current_builder.position_at_end(loop_cond)
        counter = self.current_builder.load(counter_ptr)
        cond = self._range_has_more(self.current_builder, counter, stop, step,
                                    step_ptr)
        self.current_builder.cbranch(cond, loop_body, loop_end)

        self.loop_break_blocks.append(loop_end)
        self.loop_continue_blocks.append(incr_block)
        self.current_builder.position_at_end(loop_body)

        if (
            isinstance(target_node, (list, tuple))
            and len(target_node) >= 2
            and target_node[0] == "name"
        ):
            var_name = target_node[1]
            existing = self.var_kinds.get(var_name)
            if existing == OBJ:
                # existing dynamic variable (e.g. i = "init" earlier):
                # box the counter into its PyObject slot per iteration
                boxed = self.current_builder.call(self.create_int, [counter])
                self.current_builder.store(boxed, self.variables[var_name])
            elif existing is not None and existing != I64:
                raise TypeError(
                    f"for-loop target '{var_name}' has type {existing}; "
                    f"cannot assign {I64}"
                )
            else:
                self._declare_var(var_name, I64)
                self.current_builder.store(counter, self.variables[var_name])
        elif (
            isinstance(target_node, (list, tuple))
            and len(target_node) >= 2
            and target_node[0] == "tuple_unpack"
        ):
            msg = self._create_global_string_with_builder(
                "TypeError: cannot unpack non-iterable",
                self.current_builder,
            )
            self._emit_panic(self.current_builder, msg)
        else:
            raise ValueError("unsupported for-loop target")

        if not self.current_builder.block.is_terminated:
            for stmt in body_stmts:
                self._convert_statement(stmt)
                if self.current_builder.block.is_terminated:
                    break

        if not self.current_builder.block.is_terminated:
            self.current_builder.branch(incr_block)
        self.loop_break_blocks.pop()
        self.loop_continue_blocks.pop()

        self.current_builder.position_at_end(incr_block)
        self._range_advance(self.current_builder, counter_ptr, step, step_ptr)
        self.current_builder.branch(loop_cond)

        self.current_builder.position_at_end(loop_end)
        return (OBJ, ir.const_(ir.PointerType(self.pyobj.pyobj_type), None))

    def _range_args(self, args_node):
        """(start, stop, step) as i64 values for range(args), each argument
        evaluated once, in order. `step` is None for the implicit +1 so
        ordinary loops keep their historical instruction sequence. Both
        range walkers (the `for` statement and a comprehension) start
        here: the comprehension copy used to read only the last argument,
        so `range(2, 10)` started at 0 and `range(0, 10, 2)` stopped at 2.
        """
        step = None
        if len(args_node) == 1:
            start = ir.const_(ir.IntType(64), 0)
            stop = self._int_operand(args_node[0])[1]
        elif len(args_node) == 2:
            start = self._int_operand(args_node[0])[1]
            stop = self._int_operand(args_node[1])[1]
        elif len(args_node) == 3:
            start = self._int_operand(args_node[0])[1]
            stop = self._int_operand(args_node[1])[1]
            step = self._int_operand(args_node[2])[1]
            step_const = _extract_i64_const(step)
            if step_const == 0:
                raise ValueError("range() arg 3 must not be zero")
            if step_const == 1:
                step = None
        else:
            raise NotImplementedError(
                f"range() takes 1 to 3 arguments, got {len(args_node)}")
        return start, stop, step

    def _range_runtime_step(self, step):
        """Slot holding a step whose sign is only known at run time, after
        refusing a zero one; None for an implicit or constant step."""
        step_const = _extract_i64_const(step)
        if step is None or step_const is not None:
            return None
        self._panic_if(
            self.current_builder.icmp_signed(
                "==", step, ir.const_(ir.IntType(64), 0)),
            "ValueError: range() arg 3 must not be zero",
        )
        step_ptr = self._entry_alloca(ir.IntType(64), 'range_step')
        self.current_builder.store(step, step_ptr)
        return step_ptr

    def _range_has_more(self, builder, counter, stop, step, step_ptr):
        """i1: the counter has not passed `stop` yet. Up while counter <
        stop, down while counter > stop; a run-time step picks its own
        sign."""
        step_const = _extract_i64_const(step)
        if step is None or step_const is not None and step_const > 0:
            return builder.icmp_signed("<", counter, stop)
        if step_const is not None:
            return builder.icmp_signed(">", counter, stop)
        up = builder.icmp_signed(
            ">", builder.load(step_ptr), ir.const_(ir.IntType(64), 0))
        below = builder.icmp_signed("<", counter, stop)
        above = builder.icmp_signed(">", counter, stop)
        return builder.select(up, below, above)

    def _range_advance(self, builder, counter_ptr, step, step_ptr):
        """counter += step (the implicit step is +1)."""
        if step is None:
            incr = ir.const_(ir.IntType(64), 1)
        else:
            step_const = _extract_i64_const(step)
            incr = (ir.const_(ir.IntType(64), step_const)
                    if step_const is not None else builder.load(step_ptr))
        builder.store(builder.add(builder.load(counter_ptr), incr), counter_ptr)

    def _loop_target_class(
        self, target_node: Any, list_tv: Tuple[str, Any]
    ) -> Optional[str]:
        """Class of a for-loop target iterating an instance-element list
        (`for t in toks` with toks: list[Token]). The list's own name
        carries the element class (recorded at its annotation)."""
        if (
            isinstance(target_node, (list, tuple))
            and len(target_node) >= 2
            and target_node[0] == "name"
            and isinstance(self._current_for_iter_name, str)
        ):
            return self._list_elem_class.get(self._current_for_iter_name)
        return None

    def _convert_rawlist_for_loop(
        self, target_node: Any, list_tv: Tuple[str, Any], body_stmts: list
    ) -> Tuple[str, Any]:
        """for x in raw_list: x loads as an unboxed element. For str
        lists the target receives a fresh copy each iteration (the
        drop-on-overwrite slot discipline frees the previous one)."""
        i64 = ir.IntType(64)
        elem_kind = RAWLIST_KINDS[list_tv[0]]
        list_ptr = list_tv[1]
        # list[Token]: elements are instance pointers riding as i64 words
        # (annotation lowered to RAWLIST_I); the target binds as INSTANCE
        if elem_kind == I64 and list_tv[0] == RAWLIST_I:
            target_class = self._loop_target_class(target_node, list_tv)
            if target_class is not None:
                elem_kind = INSTANCE

        cond_block = self.current_function.append_basic_block("riter_cond")
        body_block = self.current_function.append_basic_block("riter_body")
        incr_block = self.current_function.append_basic_block("riter_incr")
        end_block = self.current_function.append_basic_block("riter_end")

        counter_ptr = self._entry_alloca(i64, 'riter_idx')
        self.current_builder.store(ir.const_(i64, 0), counter_ptr)
        self.current_builder.branch(cond_block)

        # An index walk over the LIVE length, like CPython's list
        # iterator: appends in the body are visited, a pop shortens the
        # walk. (The length and the items pointer used to be hoisted
        # once: `for x in xs: xs.append(x)` silently skipped the new
        # elements, and a growth that moved the items array left the
        # hoisted pointer dangling.)
        self.current_builder.position_at_end(cond_block)
        index = self.current_builder.load(counter_ptr)
        list_len = self.current_builder.call(self.rawlist_len, [list_ptr])
        more = self.current_builder.icmp_signed("<", index, list_len)
        self.current_builder.cbranch(more, body_block, end_block)

        self.loop_break_blocks.append(end_block)
        self.loop_continue_blocks.append(incr_block)

        self.current_builder.position_at_end(body_block)
        if (
            isinstance(target_node, (list, tuple))
            and len(target_node) >= 2
            and target_node[0] == "name"
        ):
            var_name = target_node[1]
            # the items pointer is re-read every iteration (growth may
            # have moved the array); a hoistable pair of loads still
            # lets clang vectorize a loop whose body stores nothing
            struct_ptr = self.current_builder.bitcast(
                list_ptr, ir.PointerType(self.raw_list_struct_type)
            )
            items = self.current_builder.load(
                self.current_builder.gep(
                    struct_ptr,
                    [ir.const_(ir.IntType(32), 0), ir.const_(ir.IntType(32), 2)],
                )
            )
            items_i64 = self.current_builder.bitcast(
                items, ir.PointerType(ir.IntType(64))
            )
            element = self.current_builder.load(
                self.current_builder.gep(items_i64, [index])
            )
            existing = self.var_kinds.get(var_name)
            if list_tv[0] == RAWLIST_S:
                if existing == OBJ:
                    raw_elem = self.current_builder.inttoptr(
                        element, ir.PointerType(ir.IntType(8))
                    )
                    boxed = self._box((RAWSTR, raw_elem))
                    self.current_builder.store(boxed, self.variables[var_name])
                elif existing is not None and existing != RAWSTR:
                    raise TypeError(
                        f"for-loop target '{var_name}' has type {existing}; "
                        f"cannot assign {RAWSTR}"
                    )
                else:
                    copy = self.current_builder.call(
                        self.rawstr_copy,
                        [
                            self.current_builder.inttoptr(
                                element, ir.PointerType(ir.IntType(8))
                            )
                        ],
                    )
                    self._declare_var(var_name, RAWSTR)
                    self._store_rawstr(var_name, copy)
            elif elem_kind == INSTANCE:
                # list[Instance]: the word is the pointer - inttoptr
                elem_cls = self._list_elem_class.get(
                    self._current_for_iter_name or "", ""
                ) or self._var_class.get(var_name)
                inst_ptr = self.current_builder.inttoptr(
                    element, LLVM_KIND_TYPES[INSTANCE]
                )
                if existing == OBJ:
                    inst_k = _inst_kind(elem_cls) if elem_cls else INSTANCE
                    boxed = self._box((inst_k, inst_ptr))
                    self.current_builder.store(boxed, self.variables[var_name])
                elif existing is not None and not _is_inst(existing):
                    raise TypeError(
                        f"for-loop target '{var_name}' has type {existing}; "
                        f"cannot assign {INSTANCE}"
                    )
                else:
                    if elem_cls:
                        self._var_class[var_name] = elem_cls
                    self._declare_var(var_name, INSTANCE)
                    self.current_builder.store(
                        inst_ptr, self.variables[var_name]
                    )
            else:
                if existing is not None and existing not in (OBJ, elem_kind):
                    raise TypeError(
                        f"for-loop target '{var_name}' has type {existing}; "
                        f"cannot assign {elem_kind}"
                    )
                if elem_kind == F64:
                    element = self.current_builder.bitcast(
                        element, ir.DoubleType()
                    )
                if elem_kind == JSON:
                    element = self.current_builder.inttoptr(
                        element, LLVM_KIND_TYPES[JSON]
                    )
                if existing == OBJ:
                    boxed = self._box((elem_kind, element))
                    self.current_builder.store(boxed, self.variables[var_name])
                else:
                    self._declare_var(var_name, elem_kind)
                    self.current_builder.store(
                        element, self.variables[var_name]
                    )
        elif (
            isinstance(target_node, (list, tuple))
            and len(target_node) >= 2
            and target_node[0] == "tuple_unpack"
        ):
            if list_tv[0] == RAWLIST_S:
                struct_ptr = self.current_builder.bitcast(
                    list_ptr, ir.PointerType(self.raw_list_struct_type)
                )
                items = self.current_builder.load(
                    self.current_builder.gep(
                        struct_ptr,
                        [
                            ir.const_(ir.IntType(32), 0),
                            ir.const_(ir.IntType(32), 2),
                        ],
                    )
                )
                items_i64 = self.current_builder.bitcast(
                    items, ir.PointerType(ir.IntType(64))
                )
                element = self.current_builder.load(
                    self.current_builder.gep(items_i64, [index])
                )
                raw_ptr = self.current_builder.inttoptr(
                    element, ir.PointerType(ir.IntType(8))
                )
                self._unpack_rawstr_into_targets(raw_ptr, target_node[1])
            else:
                msg = self._create_global_string_with_builder(
                    "TypeError: cannot unpack non-iterable",
                    self.current_builder,
                )
                self._emit_panic(self.current_builder, msg)
        else:
            raise ValueError("unsupported for-loop target")

        if not self.current_builder.block.is_terminated:
            for stmt in body_stmts:
                self._convert_statement(stmt)
                if self.current_builder.block.is_terminated:
                    break

        if not self.current_builder.block.is_terminated:
            self.current_builder.branch(incr_block)
        self.loop_break_blocks.pop()
        self.loop_continue_blocks.pop()

        self.current_builder.position_at_end(incr_block)
        self.current_builder.store(
            self.current_builder.add(
                self.current_builder.load(counter_ptr), ir.const_(i64, 1)
            ),
            counter_ptr,
        )
        self.current_builder.branch(cond_block)

        self.current_builder.position_at_end(end_block)
        return (OBJ, ir.const_(ir.PointerType(self.pyobj.pyobj_type), None))

    def _convert_rawstr_for_loop(
        self, target_node: Any, str_tv: Tuple[str, Any], body_stmts: list,
        iter_node: Any,
    ) -> Tuple[str, Any]:
        """for ch in raw_str: ch is a fresh one-code-point rawstr per
        iteration. Iteration walks byte offsets (decode the lead byte,
        advance by the sequence length), so the whole loop is O(bytes)
        even though each char is code-point semantics.

        The walk reads the byte length and the data pointer once, which
        is sound only while nothing can free or grow that buffer. A
        body that rebinds the iterated name (s = s + x, s += x, a for
        target...) drops or moves it under those pointers, so such a
        loop walks a snapshot copy instead - the string as it was at
        loop entry, exactly what CPython's iterator sees. (It used to
        read freed memory: `for c in s: ...; s = s + "x"` stopped after
        the first character.) The copy dies at the loop's exit block,
        or at a return from inside the loop."""
        i64 = ir.IntType(64)
        str_ptr = str_tv[1]
        snapshot = (
            isinstance(iter_node, (list, tuple))
            and len(iter_node) >= 2
            and iter_node[0] == "name"
            and isinstance(iter_node[1], str)
            and _body_rebinds(body_stmts, iter_node[1])
        )
        if snapshot:
            str_ptr = self.current_builder.call(self.rawstr_copy, [str_ptr])

        cond_block = self.current_function.append_basic_block("siter_cond")
        body_block = self.current_function.append_basic_block("siter_body")
        incr_block = self.current_function.append_basic_block("siter_incr")
        end_block = self.current_function.append_basic_block("siter_end")

        offset_ptr = self._entry_alloca(i64, 'siter_off')
        seq_ptr = self._entry_alloca(i64, 'siter_seq')
        self.current_builder.store(ir.const_(i64, 0), offset_ptr)
        struct_ptr = self.current_builder.bitcast(
            str_ptr, ir.PointerType(self.rawstr_struct_type)
        )
        byte_len = self.current_builder.load(
            self.current_builder.gep(
                struct_ptr,
                [ir.const_(ir.IntType(32), 0), ir.const_(ir.IntType(32), 0)],
            )
        )
        data = self.current_builder.load(
            self.current_builder.gep(
                struct_ptr,
                [ir.const_(ir.IntType(32), 0), ir.const_(ir.IntType(32), 2)],
            )
        )
        self.current_builder.branch(cond_block)

        self.current_builder.position_at_end(cond_block)
        offset = self.current_builder.load(offset_ptr)
        more = self.current_builder.icmp_signed("<", offset, byte_len)
        self.current_builder.cbranch(more, body_block, end_block)

        self.loop_break_blocks.append(end_block)
        # `continue` goes to the increment like in every other loop. It
        # used to jump to the condition directly, and `for c in s: ...
        # continue` read the same character forever.
        self.loop_continue_blocks.append(incr_block)
        if snapshot:
            self.loop_str_cleanups.append((self.current_function, str_ptr))

        self.current_builder.position_at_end(body_block)
        lead = self.current_builder.load(
            self.current_builder.gep(data, [offset])
        )
        seq = self._emit_utf8_seq_len(lead)
        self.current_builder.store(seq, seq_ptr)

        if (
            isinstance(target_node, (list, tuple))
            and len(target_node) >= 2
            and target_node[0] == "name"
        ):
            var_name = target_node[1]
            existing = self.var_kinds.get(var_name)
            if existing is not None and existing not in (OBJ, RAWSTR):
                raise TypeError(
                    f"for-loop target '{var_name}' has type {existing}; "
                    f"cannot assign {RAWSTR}"
                )
            char_struct = self._alloc_one_cp_rawstr(data, offset, seq)
            if existing == OBJ:
                char_ptr = self.current_builder.bitcast(
                    char_struct, ir.PointerType(ir.IntType(8))
                )
                boxed = self._box((RAWSTR, char_ptr))
                self.current_builder.call(self.rawstr_free, [char_ptr])
                self.current_builder.store(boxed, self.variables[var_name])
            else:
                self._declare_var(var_name, RAWSTR)
                self._store_rawstr(
                    var_name,
                    self.current_builder.bitcast(
                        char_struct, ir.PointerType(ir.IntType(8))
                    ),
                )
        elif (
            isinstance(target_node, (list, tuple))
            and len(target_node) >= 2
            and target_node[0] == "tuple_unpack"
        ):
            names = target_node[1]
            if len(names) == 1 and isinstance(names[0], str):
                var_name = names[0]
                existing = self.var_kinds.get(var_name)
                if existing is not None and existing not in (OBJ, RAWSTR):
                    raise TypeError(
                        f"for-loop target '{var_name}' has type {existing}; "
                        f"cannot assign {RAWSTR}"
                    )
                char_struct = self._alloc_one_cp_rawstr(data, offset, seq)
                char_ptr = self.current_builder.bitcast(
                    char_struct, ir.PointerType(ir.IntType(8))
                )
                if existing == RAWSTR:
                    self._declare_var(var_name, RAWSTR)
                    self._store_rawstr(var_name, char_ptr)
                else:
                    boxed = self._box((RAWSTR, char_ptr))
                    self.current_builder.call(self.rawstr_free, [char_ptr])
                    self._bind_loop_var(var_name, (OBJ, boxed))
            else:
                msg = self._create_global_string_with_builder(
                    "ValueError: unpacking mismatch",
                    self.current_builder,
                )
                self._emit_panic(self.current_builder, msg)
        else:
            raise ValueError("unsupported for-loop target")

        if not self.current_builder.block.is_terminated:
            for stmt in body_stmts:
                self._convert_statement(stmt)
                if self.current_builder.block.is_terminated:
                    break

        if not self.current_builder.block.is_terminated:
            self.current_builder.branch(incr_block)
        self.loop_break_blocks.pop()
        self.loop_continue_blocks.pop()
        if snapshot:
            self.loop_str_cleanups.pop()

        self.current_builder.position_at_end(incr_block)
        self.current_builder.store(
            self.current_builder.add(
                self.current_builder.load(offset_ptr),
                self.current_builder.load(seq_ptr),
            ),
            offset_ptr,
        )
        self.current_builder.branch(cond_block)

        self.current_builder.position_at_end(end_block)
        if snapshot:
            self.current_builder.call(self.rawstr_free, [str_ptr])
        return (OBJ, ir.const_(ir.PointerType(self.pyobj.pyobj_type), None))

    def _alloc_one_cp_rawstr(self, data: Any, offset: Any, seq: Any) -> Any:
        """Allocate a fresh one-code-point rawstr `{seq, seq, data+off, 1}`."""
        i64 = ir.IntType(64)
        char_struct = self.current_builder.bitcast(
            self.current_builder.call(
                self.malloc, [ir.const_(i64, 32)]
            ),
            ir.PointerType(self.rawstr_struct_type),
        )
        char_buf = self.current_builder.call(self.malloc, [seq])
        self.current_builder.call(
            self.memcpy,
            [
                char_buf,
                self.current_builder.gep(data, [offset]),
                seq,
                ir.const_(ir.IntType(1), 0),
            ],
        )
        for field_index, field_value in (
            (0, seq),
            (1, seq),
            (3, ir.const_(i64, 1)),
        ):
            self.current_builder.store(
                field_value,
                self.current_builder.gep(
                    char_struct,
                    [
                        ir.const_(ir.IntType(32), 0),
                        ir.const_(ir.IntType(32), field_index),
                    ],
                ),
            )
        self.current_builder.store(
            char_buf,
            self.current_builder.gep(
                char_struct,
                [
                    ir.const_(ir.IntType(32), 0),
                    ir.const_(ir.IntType(32), 2),
                ],
            ),
        )
        return char_struct

    def _emit_loop_str_cleanups(self) -> None:
        """Free the snapshot copies of the active str loops, innermost
        first: a return from inside such a loop never reaches its exit
        block. Entries owned by another function (a nested def converted
        inside the loop) are not ours to free."""
        func = self.current_function
        i = len(self.loop_str_cleanups)
        while i > 0:
            i -= 1
            owner, value = self.loop_str_cleanups[i]
            if owner is func:
                self.current_builder.call(self.rawstr_free, [value])

    def _create_char_idxerr_global(self):
        """The panic message global for char-view bounds errors (created
        once; the per-site gep lives in each emitter's error block)."""
        string_bytes = bytearray(
            b"IndexError: string index out of range\0"
        )
        string_type = ir.ArrayType(ir.IntType(8), len(string_bytes))
        # P6: same content-addressed naming as every other string
        # global (this site historically inlined the old counter form).
        # P2: intern against an existing identical constant (e.g. the
        # pystr-domain subscript error) instead of adding a second one.
        base = self._str_global_name(
            "IndexError: string index out of range"
        )
        if base in self.module.globals:
            return self.module.globals[base]
        gv = ir.gvar_(self.module, string_type, base)
        gv.global_constant = True
        gv.initializer = ir.const_(string_type, string_bytes)
        return gv

    def _emit_char_view(self, str_ptr: Any, index: Any):
        """s[index] as a borrowed {i8* data, i64 seq} SSA window into
        the parent buffer - zero allocation. Code point semantics via
        the ASCII fast path / code point walk; bounds still panic."""
        zero32 = ir.const_(ir.IntType(32), 0)
        zero64 = ir.const_(ir.IntType(64), 0)
        one64 = ir.const_(ir.IntType(64), 1)
        i32 = ir.IntType(32)
        i64 = ir.IntType(64)
        i8p = ir.PointerType(ir.IntType(8))
        b = self.current_builder
        s_struct = b.bitcast(str_ptr, ir.PointerType(self.rawstr_struct_type))
        s_cp = b.load(b.gep(s_struct, [zero32, ir.const_(i32, 3)]))
        s_len = b.load(b.gep(s_struct, [zero32, ir.const_(i32, 0)]))
        s_data = b.load(b.gep(s_struct, [zero32, ir.const_(i32, 2)]))
        is_neg = b.icmp_signed("<", index, zero64)
        index_eff = b.select(is_neg, b.add(index, s_cp), index)
        below = b.icmp_signed(">=", index_eff, zero64)
        above = b.icmp_signed("<", index_eff, s_cp)
        func = self.current_function
        ok_block = func.append_basic_block("cv_ok")
        err_block = func.append_basic_block("cv_err")
        b.cbranch(b.and_(below, above), ok_block, err_block)

        b.position_at_end(err_block)
        if self._char_idxerr is None:
            self._char_idxerr = self._create_char_idxerr_global()
        self._emit_panic(
            b,
            b.gep(self._char_idxerr, [zero32, zero32]),
        )

        b.position_at_end(ok_block)
        is_ascii = b.icmp_signed("==", s_len, s_cp)
        ascii_block = func.append_basic_block("cv_ascii")
        walk_block = func.append_basic_block("cv_walk")
        join_block = func.append_basic_block("cv_join")
        b.cbranch(is_ascii, ascii_block, walk_block)

        b.position_at_end(ascii_block)
        b.branch(join_block)

        b.position_at_end(walk_block)
        walked = b.call(self.rawstr_cp_off_at, [str_ptr, index_eff])
        b.branch(join_block)

        b.position_at_end(join_block)
        off = b.phi(i64)
        off.add_incoming(index_eff, ascii_block)
        off.add_incoming(walked, walk_block)
        lead = b.load(b.gep(s_data, [off]))
        seq = b.select(is_ascii, one64, self._emit_utf8_seq_len_with(b, lead))
        view = ir.const_(ir.LiteralStructType([i8p, i64]), ir.Undefined)
        view = b.insert_value(view, b.gep(s_data, [off]), 0)
        view = b.insert_value(view, seq, 1)
        return (RAWCHAR_VIEW, view)

    def _emit_utf8_seq_len_with(self, b, byte_value):
        """UTF-8 sequence length through an explicit builder (shared by
        the runtime builder and the char-view emitter)."""
        b8 = ir.IntType(8)
        two = b.icmp_signed(
            "==", b.and_(byte_value, ir.const_(b8, 0xE0)),
            ir.const_(b8, 0xC0),
        )
        three = b.icmp_signed(
            "==", b.and_(byte_value, ir.const_(b8, 0xF0)),
            ir.const_(b8, 0xE0),
        )
        four = b.icmp_signed(
            "==", b.and_(byte_value, ir.const_(b8, 0xF8)),
            ir.const_(b8, 0xF0),
        )
        len2 = b.select(four, ir.const_(ir.IntType(64), 4),
                        ir.const_(ir.IntType(64), 1))
        len3 = b.select(three, ir.const_(ir.IntType(64), 3), len2)
        return b.select(two, ir.const_(ir.IntType(64), 2), len3)

    def _emit_utf8_seq_len(self, byte_value):
        """UTF-8 sequence length from a lead byte (invalid -> 1)."""
        b8 = ir.IntType(8)
        i64 = ir.IntType(64)
        b = self.current_builder
        two = b.icmp_signed(
            "==", b.and_(byte_value, ir.const_(b8, 0xE0)),
            ir.const_(b8, 0xC0),
        )
        three = b.icmp_signed(
            "==", b.and_(byte_value, ir.const_(b8, 0xF0)),
            ir.const_(b8, 0xE0),
        )
        four = b.icmp_signed(
            "==", b.and_(byte_value, ir.const_(b8, 0xF8)),
            ir.const_(b8, 0xF0),
        )
        len2 = b.select(four, ir.const_(i64, 4), ir.const_(i64, 1))
        len3 = b.select(three, ir.const_(i64, 3), len2)
        return b.select(two, ir.const_(i64, 2), len3)

    def _build_raw_list(
        self, element_nodes: list, kind: str, elem_class: Optional[str]
    ) -> Tuple[str, Any]:
        """[a, b, c] literal stored into a rawlist-typed variable. Str
        lists take copies of every element (the list owns them). The
        elements of a list[Class] (`elem_class`) enter through
        _instance_elem_word: an instance of the class, or a refusal."""
        elem_kind = RAWLIST_KINDS[kind]
        if kind == RAWLIST_S:
            list_ptr = self.current_builder.call(
                self.rawlist_new, [ir.const_(ir.IntType(64), 8)]
            )
            for element_node in element_nodes:
                elem = self._coerce(self._convert_node(element_node), RAWSTR)
                self.current_builder.call(
                    self.rawlist_str_push, [list_ptr, elem[1]]
                )
            return (kind, list_ptr)
        elem_size = _rawlist_elem_size(kind)
        list_ptr = self.current_builder.call(
            self.rawlist_new,
            [ir.const_(ir.IntType(64), elem_size)],
        )
        for element_node in element_nodes:
            elem_bits = None
            if elem_kind == I64:
                # a list[Class]: each element is an instance of the
                # class or the build stops here (an int used to ride
                # along unchecked, and the next field read faulted)
                elem_bits = self._instance_elem_word(
                    elem_class, element_node, self._convert_node(element_node)
                )
            if elem_bits is None:
                # once: a nested literal (a list of Json lists) is built
                # raw here directly - evaluated as a dynamic value
                # first, every one of its parts ran again at each
                # nesting level
                elem = self._eval_to_kind(element_node, elem_kind)
                elem_bits = elem[1]
                if elem_kind == F64:
                    elem_bits = self.current_builder.bitcast(
                        elem[1], ir.IntType(64)
                    )
                if elem_kind == JSON:
                    # blocks ride the 8-byte slots as their pointer bits
                    elem_bits = self.current_builder.ptrtoint(
                        elem[1], ir.IntType(64)
                    )
            self.current_builder.call(self.rawlist_push, [list_ptr, elem_bits])
        return (kind, list_ptr)

    def _convert_list_for_loop(
        self, target_node: Any, iter_node: Any, body_stmts: list
    ) -> Tuple[str, Any]:
        i64 = ir.IntType(64)
        # dict iteration: for k, v in d.items() / for k in d.keys() /
        # for v in d.values() — a direct index walk over the entry
        # storage, no intermediate list (Rust HashMap::iter() shape;
        # iteration order is implementation-defined)
        iter_attr = None
        if (
            isinstance(iter_node, (list, tuple))
            and len(iter_node) >= 3
            and iter_node[0] == "call"
            and isinstance(iter_node[1], (list, tuple))
            and len(iter_node[1]) >= 3
            and iter_node[1][0] == "attribute"
            and iter_node[1][2] in ("items", "keys", "values")
        ):
            recv_node = iter_node[1][1]
            mode = iter_node[1][2]
            recv_cls = self._class_of_node(recv_node)
            if not (
                recv_cls is not None
                and recv_cls in self._class_layouts
                and mode in self._class_layouts[recv_cls]["methods"]
            ):
                iter_attr = iter_node[1]
        if iter_attr is not None:
            mode = iter_attr[2]
            if len(iter_node) > 3 and iter_node[3]:
                raise TypeError(f"dict.{mode}() takes no keyword arguments")
            _check_arity(_METHOD_ARITY, mode, len(iter_node[2]))
            return self._convert_dict_for_loop(
                target_node, iter_attr[1], mode, body_stmts
            )
        iter_tv = self._convert_node(iter_node)
        # `for x in None`: CPython's TypeError. The generic path boxed
        # the null and pyobj_iter_keys read its tag word (SIGSEGV)
        self._refuse_none_node(
            iter_node, "'NoneType' object is not iterable"
        )
        if iter_tv[0] in RAWDICT_KINDS:
            # `for k in d` on a raw dict iterates the keys
            return self._convert_rawdict_for_loop(
                target_node, iter_tv, "keys", body_stmts
            )
        if iter_tv[0] in RAWLIST_KINDS:
            # remember the iterated name so instance-element lists can
            # bind the loop target as INSTANCE
            self._current_for_iter_name = (
                iter_node[1]
                if (
                    isinstance(iter_node, (list, tuple))
                    and len(iter_node) >= 2
                    and iter_node[0] == "name"
                    and isinstance(iter_node[1], str)
                )
                else None
            )
            result = self._convert_rawlist_for_loop(
                target_node, iter_tv, body_stmts
            )
            self._current_for_iter_name = None
            return result
        if iter_tv[0] == RAWSTR:
            return self._convert_rawstr_for_loop(
                target_node, iter_tv, body_stmts, iter_node
            )
        if (
            iter_tv[0] == OBJ
            and isinstance(iter_node, (list, tuple))
            and len(iter_node) >= 2
            and iter_node[0] == "const"
            and isinstance(iter_node[1], str)
        ):
            # a string literal boxes lazily; iterating one is the rawstr
            # code-point walk (the generic path below assumes a list)
            raw = self.current_builder.call(
                self.pystr_to_rawstr, [iter_tv[1]]
            )
            return self._convert_rawstr_for_loop(
                target_node, (RAWSTR, raw), body_stmts, None
            )
        src_obj = self._box(iter_tv)
        if src_obj is None:
            return (OBJ, ir.const_(ir.PointerType(self.pyobj.pyobj_type), None))
        # generic `for x in obj`: lists walk directly, dicts/strings
        # materialize their elements (keys / chars) first
        list_obj = self.current_builder.call(self.pyobj_iter_keys, [src_obj])
        dict_shape = self._capture_dict_shape(src_obj)

        cond_block = self.current_function.append_basic_block("iter_cond")
        body_block = self.current_function.append_basic_block("iter_body")
        incr_block = self.current_function.append_basic_block("iter_incr")
        end_block = self.current_function.append_basic_block("iter_end")

        counter_ptr = self._entry_alloca(i64, 'iter_idx')
        self.current_builder.store(ir.const_(i64, 0), counter_ptr)
        self.current_builder.branch(cond_block)

        # the length is read every iteration, like CPython's list
        # iterator: a list grows into its own loop (pyobj_iter_keys
        # returns a list unchanged), while a dict's or a str's key list
        # is a snapshot with a fixed length anyway
        self.current_builder.position_at_end(cond_block)
        self._watch_dict_shape(src_obj, dict_shape)
        list_len = self.current_builder.call(self.list_length, [list_obj])
        index = self.current_builder.load(counter_ptr)
        more = self.current_builder.icmp_signed("<", index, list_len)
        self.current_builder.cbranch(more, body_block, end_block)

        self.loop_break_blocks.append(end_block)
        self.loop_continue_blocks.append(incr_block)

        self.current_builder.position_at_end(body_block)
        if (
            isinstance(target_node, (list, tuple))
            and len(target_node) >= 2
            and target_node[0] == "name"
        ):
            var_name = target_node[1]
            item = self.current_builder.call(
                self.list_get,
                [list_obj, self.current_builder.call(self.create_int, [index])],
            )
            self._bind_loop_var(var_name, (OBJ, item))
        elif (
            isinstance(target_node, (list, tuple))
            and len(target_node) >= 2
            and target_node[0] == "tuple_unpack"
        ):
            # iterating pairs/tuples: check exact length, then bind each name
            item = self.current_builder.call(
                self.list_get,
                [list_obj, self.current_builder.call(self.create_int, [index])],
            )
            self._unpack_boxed_into_targets(item, target_node[1])
        else:
            raise ValueError("unsupported for-loop target")

        if not self.current_builder.block.is_terminated:
            for stmt in body_stmts:
                self._convert_statement(stmt)
                if self.current_builder.block.is_terminated:
                    break

        if not self.current_builder.block.is_terminated:
            self.current_builder.branch(incr_block)
        self.loop_break_blocks.pop()
        self.loop_continue_blocks.pop()

        self.current_builder.position_at_end(incr_block)
        self.current_builder.store(
            self.current_builder.add(
                self.current_builder.load(counter_ptr), ir.const_(i64, 1)
            ),
            counter_ptr,
        )
        self.current_builder.branch(cond_block)

        self.current_builder.position_at_end(end_block)
        return (OBJ, ir.const_(ir.PointerType(self.pyobj.pyobj_type), None))

    def _bind_loop_var(self, name: str, tv: Tuple[str, Any]) -> None:
        """Store an iterated value into its loop variable, coercing into
        an existing slot or declaring a fresh one."""
        if name in self.var_kinds and self.var_kinds[name] != tv[0]:
            target_kind = self.var_kinds[name]
            # A typed slot keeps its representation, so the element's
            # kind must be the slot's. A DYNAMIC element into a raw
            # container slot (list[int], dict[str, int], ...) is refused
            # here too: no unbox could make it right (`q: list[int]`;
            # `for q in [1, 2]` used to unbox each int as a list struct -
            # a fault, or a tuple printed as [1, 1]). Scalars and str
            # keep their run-time check (the checked unboxers); an
            # unannotated name that collides is dynamic by the inference
            # pre-pass and takes the OBJ branch below
            if target_kind != OBJ and (
                tv[0] != OBJ
                or target_kind in RAWLIST_KINDS
                or target_kind in RAWDICT_KINDS
            ):
                raise TypeError(
                    f"for-loop target '{name}' has type {target_kind}; "
                    f"cannot assign {tv[0]}"
                )
            coerced = self._coerce(tv, target_kind)
            if target_kind == RAWSTR:
                if coerced[1].name in self._owned_str_fresh:
                    self._owned_fresh_del(
                        self._owned_str_fresh, coerced[1].name
                    )
                self._store_rawstr(name, coerced[1])
                return
            self.current_builder.store(coerced[1], self.variables[name])
            return
        if name not in self.variables:
            self._declare_var(name, tv[0])
        if tv[0] == RAWSTR:
            if tv[1].name in self._owned_str_fresh:
                self._owned_fresh_del(self._owned_str_fresh, tv[1].name)
            self._store_rawstr(name, tv[1])
            return
        self.current_builder.store(tv[1], self.variables[name])

    def _unpack_boxed_into_targets(self, item: Any, names: list) -> None:
        """Check `len(item) == len(names)` and bind each indexed element
        into its target variable (raising ValueError on mismatch and
        TypeError on non-sized values via pyobj_len_raw)."""
        b = self.current_builder
        actual_n = b.call(self.pyobj_len_raw, [item])
        self._panic_if(
            b.icmp_signed(
                "!=", actual_n, ir.const_(ir.IntType(64), len(names))
            ),
            "ValueError: unpacking mismatch",
        )
        for t_idx, t_name in enumerate(names):
            if not isinstance(t_name, str):
                continue
            idx_obj = b.call(
                self.create_int,
                [ir.const_(ir.IntType(64), t_idx)],
            )
            part = b.call(self.pyobj_subscript, [item, idx_obj])
            self._bind_loop_var(t_name, (OBJ, part))

    def _unpack_rawstr_into_targets(self, raw_ptr: Any, names: list) -> None:
        """Check code-point length of a rawstr against `len(names)` and
        bind each 1-code-point slice into its target variable."""
        b = self.current_builder
        i64 = ir.IntType(64)
        s_struct = b.bitcast(raw_ptr, ir.PointerType(self.rawstr_struct_type))
        cp_len = _rawstr_load_cp(b, s_struct)
        self._panic_if(
            b.icmp_signed("!=", cp_len, ir.const_(i64, len(names))),
            "ValueError: unpacking mismatch",
        )
        for t_idx, t_name in enumerate(names):
            if not isinstance(t_name, str):
                continue
            existing = self.var_kinds.get(t_name)
            if existing is not None and existing not in (OBJ, RAWSTR):
                raise TypeError(
                    f"for-loop target '{t_name}' has type {existing}; "
                    f"cannot assign {RAWSTR}"
                )
            ch_ptr = b.call(
                self.rawstr_slice,
                [raw_ptr, ir.const_(i64, t_idx), ir.const_(i64, t_idx + 1)],
            )
            if existing == RAWSTR:
                self._declare_var(t_name, RAWSTR)
                self._store_rawstr(t_name, ch_ptr)
            else:
                boxed = self._box((RAWSTR, ch_ptr))
                b.call(self.rawstr_free, [ch_ptr])
                self._bind_loop_var(t_name, (OBJ, boxed))

    def _capture_dict_shape(self, src_obj: Any) -> Tuple[Any, Any, Any]:
        """Shape of a dynamic iterable for _watch_dict_shape. The key
        list pyobj_iter_keys materializes is only a snapshot, so a dict
        is watched through its own (count, slots in use, entries array);
        a non-dict reads as (-1, -1, 0) and never changes."""
        b = self.current_builder
        return (
            b.call(self.pyobj_dict_count, [src_obj]),
            b.call(self.pyobj_dict_used, [src_obj]),
            b.call(self.pyobj_dict_entries_bits, [src_obj]),
        )

    def _watch_dict_shape(self, src_obj: Any, shape: Tuple[Any, Any, Any]) -> None:
        """Panic like CPython when a dict changed under a loop that
        iterates a snapshot of it. Called at the loop head BEFORE the
        bound test, so a mutation in the LAST body still raises."""
        b = self.current_builder
        watch = b.call(
            self.pyobj_dict_watch,
            [src_obj, shape[0], shape[1], shape[2]],
        )
        self._panic_if(
            b.icmp_signed("==", watch, ir.const_(ir.IntType(64), 1)),
            "RuntimeError: dictionary changed size during iteration",
        )
        self._panic_if(
            b.icmp_signed("==", watch, ir.const_(ir.IntType(64), 2)),
            "RuntimeError: dictionary modified during iteration",
        )

    def _convert_dict_for_loop(
        self, target_node: Any, recv_node: Any, mode: str, body_stmts: list
    ) -> Tuple[str, Any]:
        recv_tv = self._convert_node(recv_node)
        kind = recv_tv[0]
        if kind in RAWDICT_KINDS:
            return self._convert_rawdict_for_loop(
                target_node, recv_tv, mode, body_stmts
            )
        if kind in (I64, F64, I1):
            cls = self._class_of_node(recv_node)
            if kind == I64 and cls is not None:
                raise AttributeError(f"'{cls}' object has no attribute '{mode}'")
            raise AttributeError(
                f"'{_SCALAR_NAMES[kind]}' object has no attribute '{mode}'"
            )
        if kind == RAWSTR or kind == RAWCHAR_VIEW:
            raise AttributeError(f"'str' object has no attribute '{mode}'")
        if kind == BUF:
            raise AttributeError(f"'strbuf' object has no attribute '{mode}'")
        if kind in RAWLIST_KINDS:
            raise AttributeError(f"'list' object has no attribute '{mode}'")
        if kind == JSON:
            raise AttributeError(f"'Json' object has no attribute '{mode}'")
        if _is_inst(kind):
            cls = _kind_cls(kind) or self._class_of_node(recv_node) or "object"
            raise AttributeError(f"'{cls}' object has no attribute '{mode}'")
        if kind == OBJ and isinstance(recv_tv[1], ir.Constant):
            raise AttributeError(f"'NoneType' object has no attribute '{mode}'")
        if kind is not None and kind.startswith("func:"):
            raise AttributeError(f"'function' object has no attribute '{mode}'")
        return self._convert_boxed_dict_for_loop(
            target_node, recv_tv, mode, body_stmts
        )

    def _dict_loop_blocks(self):
        func = self.current_function
        cond_block = func.append_basic_block("dict_iter_cond")
        check_block = func.append_basic_block("dict_iter_check")
        body_block = func.append_basic_block("dict_iter_body")
        incr_block = func.append_basic_block("dict_iter_incr")
        end_block = func.append_basic_block("dict_iter_end")
        return cond_block, check_block, body_block, incr_block, end_block

    def _run_dict_loop_body(self, body_stmts, incr_block, end_block):
        self.loop_break_blocks.append(end_block)
        self.loop_continue_blocks.append(incr_block)
        if not self.current_builder.block.is_terminated:
            for stmt in body_stmts:
                self._convert_statement(stmt)
                if self.current_builder.block.is_terminated:
                    break
        if not self.current_builder.block.is_terminated:
            self.current_builder.branch(incr_block)
        self.loop_break_blocks.pop()
        self.loop_continue_blocks.pop()

    def _convert_rawdict_for_loop(
        self, target_node: Any, recv_tv: Tuple[str, Any], mode: str,
        body_stmts: list,
    ) -> Tuple[str, Any]:
        """Walk the entry array in insertion order (entries are
        appended; reindex compacts without reordering).

        The shape of the dict (live count, slots in use, keys array) is
        re-read on every step, so no pointer captured before the loop
        can outlive a mutation: an insert, delete or reindex in the body
        - even one that keeps the size - is a loud RuntimeError, and a
        plain value store never reindexes (rawdict_*_set check the load
        on the insert path only), which is what keeps the captured
        entry arrays valid. Values overwritten in the body are seen
        fresh by later iterations.

        The old slot-table walk hoisted table/keys/vals once, so a
        store in the body that reindexed the table left it walking
        freed arrays (values silently skipped, then a segfault)."""
        i64 = ir.IntType(64)
        zero64 = ir.const_(i64, 0)
        b = self.current_builder
        func = self.current_function
        kind = recv_tv[0]
        str_keys = kind in RAWDICT_STR_KINDS
        struct_ptr = b.bitcast(
            recv_tv[1], ir.PointerType(self.raw_dict_struct_type)
        )
        count0 = b.load(_struct_gep(b, struct_ptr, 0))
        filled0 = b.load(_struct_gep(b, struct_ptr, 1))
        keys0 = b.load(_struct_gep(b, struct_ptr, 5))
        vals0 = b.load(_struct_gep(b, struct_ptr, 6))
        # a str entry is nulled when its key copy is freed, an int one
        # keeps a stale key (0 is a valid key): only the latter asks the
        # table, and only while the dict holds deleted entries at all
        probe_needed = (
            ir.const_(ir.IntType(1), 0)
            if str_keys
            else b.icmp_signed("!=", filled0, count0)
        )
        t_shape, t_first, t_second = _dict_loop_names(target_node, mode)

        cond_block, check_block, body_block, incr_block, end_block = (
            self._dict_loop_blocks()
        )
        probe_block = None
        if not str_keys:
            probe_block = func.append_basic_block("dict_iter_probe")
        idx_ptr = self._entry_alloca(i64, 'dict_iter_idx')
        b.store(zero64, idx_ptr)
        b.branch(cond_block)

        # the step check comes first, like CPython's next(): a mutation
        # in the LAST body still raises. filled and the keys array
        # identity catch a delete paired with an insert (same size, but
        # appended to or rebuilt underneath the cursor)
        b.position_at_end(cond_block)
        self._panic_if(
            b.icmp_signed("!=", b.load(_struct_gep(b, struct_ptr, 0)), count0),
            "RuntimeError: dictionary changed size during iteration",
        )
        self._panic_if(
            b.or_(
                b.icmp_signed("!=", b.load(_struct_gep(b, struct_ptr, 1)), filled0),
                b.icmp_signed("!=", b.load(_struct_gep(b, struct_ptr, 5)), keys0),
            ),
            "RuntimeError: dictionary modified during iteration",
        )
        index = b.load(idx_ptr)
        b.cbranch(b.icmp_signed("<", index, filled0), check_block, end_block)

        b.position_at_end(check_block)
        key_bits = b.load(b.gep(keys0, [index]))
        if str_keys:
            b.cbranch(b.icmp_signed("!=", key_bits, zero64), body_block, incr_block)
        else:
            b.cbranch(probe_needed, probe_block, body_block)
            b.position_at_end(probe_block)
            found_at = b.call(self.rawdict_int_entry_of, [recv_tv[1], key_bits])
            b.cbranch(b.icmp_signed("==", found_at, index), body_block, incr_block)

        b.position_at_end(body_block)
        if t_shape == "kv":
            if t_first is not None:
                if str_keys:
                    # stored key is the rawstr pointer itself (i8*)
                    self._bind_strdict_loop_slot(
                        t_first,
                        b.inttoptr(key_bits, ir.PointerType(ir.IntType(8))),
                        "key",
                    )
                else:
                    self._bind_loop_var(t_first, (I64, key_bits))
            if t_second is not None:
                val_bits = b.load(b.gep(vals0, [index]))
                self._bind_rawdict_loop_value(
                    t_second, RAWDICT_KINDS[kind], val_bits
                )
        elif t_shape == "pair":
            value_kind = RAWDICT_KINDS[kind]
            if value_kind == JSON:
                raise NotImplementedError(
                    "cannot box a json value into an items() pair"
                )
            if str_keys:
                key_box = self._box((
                    RAWSTR,
                    b.inttoptr(key_bits, ir.PointerType(ir.IntType(8))),
                ))
            else:
                key_box = self._box((I64, key_bits))
            val_bits = b.load(b.gep(vals0, [index]))
            if value_kind == F64:
                val_box = self._box(
                    (F64, b.bitcast(val_bits, ir.DoubleType()))
                )
            elif value_kind == RAWSTR:
                val_box = self._box((
                    RAWSTR,
                    b.inttoptr(val_bits, ir.PointerType(ir.IntType(8))),
                ))
            else:
                val_box = self._box((I64, val_bits))
            pair_obj = b.call(self.create_tuple, [])
            b.call(self.list_append, [pair_obj, key_box])
            b.call(self.list_append, [pair_obj, val_box])
            self._bind_loop_var(t_first, (OBJ, pair_obj))
        elif t_shape == "unpack_mismatch":
            msg = self._create_global_string_with_builder(
                "ValueError: unpacking mismatch", b
            )
            self._emit_panic(b, msg)
        else:
            # t_shape == "unpack" (keys/values with a tuple target)
            if mode == "keys":
                if str_keys:
                    self._unpack_rawstr_into_targets(
                        b.inttoptr(key_bits, ir.PointerType(ir.IntType(8))),
                        t_first,
                    )
                else:
                    msg = self._create_global_string_with_builder(
                        "TypeError: cannot unpack non-iterable", b
                    )
                    self._emit_panic(b, msg)
            else:
                value_kind = RAWDICT_KINDS[kind]
                if value_kind == RAWSTR:
                    val_bits = b.load(b.gep(vals0, [index]))
                    self._unpack_rawstr_into_targets(
                        b.inttoptr(val_bits, ir.PointerType(ir.IntType(8))),
                        t_first,
                    )
                else:
                    msg = self._create_global_string_with_builder(
                        "TypeError: cannot unpack non-iterable", b
                    )
                    self._emit_panic(b, msg)
        self._run_dict_loop_body(body_stmts, incr_block, end_block)

        b.position_at_end(incr_block)
        b.store(b.add(b.load(idx_ptr), ir.const_(i64, 1)), idx_ptr)
        b.branch(cond_block)

        b.position_at_end(end_block)
        return (OBJ, ir.const_(ir.PointerType(self.pyobj.pyobj_type), None))

    def _bind_strdict_loop_slot(self, name: str, raw_ptr: Any, what: str):
        """Bind a str key or str value of a typed dict into its loop
        variable. The entry pointer belongs to the dict, so the variable
        never aliases it: a dynamic slot gets a boxed copy, a str slot a
        rawstr copy (the list[str] loop discipline).

        The kind is static here, so any other slot is a compile-time
        type error. This used to go through _coerce's unchecked unbox:
        after `for k in di` (int keys) a `for k in ds` (str keys) read
        the string as an integer, without a word."""
        b = self.current_builder
        target = self.var_kinds.get(name)
        if target is None or target == OBJ:
            self._bind_loop_var(name, (OBJ, self._box((RAWSTR, raw_ptr))))
            return
        if target == RAWSTR:
            copy = b.call(self.rawstr_copy, [raw_ptr])
            self._declare_var(name, RAWSTR)
            self._store_rawstr(name, copy)
            return
        raise TypeError(
            f"loop variable '{name}' holds {target}; "
            f"the {what} of this dict is str"
        )

    def _bind_rawdict_loop_value(self, name: str, value_kind: str, val_bits: Any):
        """Bind the value side of a typed dict loop."""
        b = self.current_builder
        if value_kind == F64:
            self._bind_loop_var(name, (F64, b.bitcast(val_bits, ir.DoubleType())))
        elif value_kind == JSON:
            self._bind_loop_var(
                name, (JSON, b.inttoptr(val_bits, LLVM_KIND_TYPES[JSON]))
            )
        elif value_kind == RAWSTR:
            # a str value rides the entry as the DICT'S rawstr pointer
            self._bind_strdict_loop_slot(
                name,
                b.inttoptr(val_bits, ir.PointerType(ir.IntType(8))),
                "value",
            )
        else:
            self._bind_loop_var(name, (I64, val_bits))

    def _convert_boxed_dict_for_loop(
        self, target_node: Any, recv_tv: Tuple[str, Any], mode: str,
        body_stmts: list,
    ) -> Tuple[str, Any]:
        """Walk a boxed dict's entry array in insertion order; deleted
        entries carry a null key and are skipped. Keys and values bind
        as PyObject.

        The entry array and the slot count are re-read on every step
        (an insert reallocates them), and a structural change in the
        body is a loud RuntimeError - CPython's own check, extended to
        size-preserving churn."""
        i64 = ir.IntType(64)
        zero32 = ir.const_(ir.IntType(32), 0)
        one32 = ir.const_(ir.IntType(32), 1)
        b = self.current_builder
        pyobj_null = ir.const_(
            ir.PointerType(self.pyobj.pyobj_type), None
        )
        obj = self._box(recv_tv)
        self._require_tag(b, obj, 1 << 5, mode)
        data = b.load(b.gep(obj, [zero32, one32]))
        struct_ptr = b.bitcast(
            data, ir.PointerType(self.dict_struct_type)
        )
        count0 = b.load(b.gep(struct_ptr, [zero32, zero32]))
        used0 = b.load(
            b.gep(struct_ptr, [zero32, ir.const_(ir.IntType(32), 1)])
        )
        entries0 = b.load(
            b.gep(struct_ptr, [zero32, ir.const_(ir.IntType(32), 4)])
        )
        t_shape, t_first, t_second = _dict_loop_names(target_node, mode)

        cond_block, check_block, body_block, incr_block, end_block = (
            self._dict_loop_blocks()
        )
        idx_ptr = self._entry_alloca(i64, 'dict_iter_idx')
        b.store(ir.const_(i64, 0), idx_ptr)
        b.branch(cond_block)

        b.position_at_end(cond_block)
        self._panic_if(
            b.icmp_signed(
                "!=", b.load(b.gep(struct_ptr, [zero32, zero32])), count0
            ),
            "RuntimeError: dictionary changed size during iteration",
        )
        self._panic_if(
            b.or_(
                b.icmp_signed(
                    "!=",
                    b.load(b.gep(struct_ptr, [zero32, ir.const_(ir.IntType(32), 1)])),
                    used0,
                ),
                b.icmp_signed(
                    "!=",
                    b.load(b.gep(struct_ptr, [zero32, ir.const_(ir.IntType(32), 4)])),
                    entries0,
                ),
            ),
            "RuntimeError: dictionary modified during iteration",
        )
        index = b.load(idx_ptr)
        b.cbranch(b.icmp_signed("<", index, used0), check_block, end_block)

        b.position_at_end(check_block)
        entries = b.load(b.gep(struct_ptr, [zero32, ir.const_(ir.IntType(32), 4)]))
        entry_ptr = b.gep(entries, [zero32, index])
        key_obj = b.load(b.gep(entry_ptr, [zero32, zero32]))
        b.cbranch(
            b.icmp_signed("!=", key_obj, pyobj_null), body_block, incr_block
        )

        b.position_at_end(body_block)
        if t_shape == "kv":
            if t_first is not None:
                self._bind_loop_var(t_first, (OBJ, key_obj))
            if t_second is not None:
                val_obj = b.load(b.gep(entry_ptr, [zero32, one32]))
                self._bind_loop_var(t_second, (OBJ, val_obj))
        elif t_shape == "pair":
            val_obj = b.load(b.gep(entry_ptr, [zero32, one32]))
            pair_obj = b.call(self.create_tuple, [])
            b.call(self.list_append, [pair_obj, key_obj])
            b.call(self.list_append, [pair_obj, val_obj])
            self._bind_loop_var(t_first, (OBJ, pair_obj))
        elif t_shape == "unpack_mismatch":
            msg = self._create_global_string_with_builder(
                "ValueError: unpacking mismatch", b
            )
            self._emit_panic(b, msg)
        else:
            # t_shape == "unpack" (keys/values with a tuple target)
            if mode == "keys":
                self._unpack_boxed_into_targets(key_obj, t_first)
            else:
                val_obj = b.load(b.gep(entry_ptr, [zero32, one32]))
                self._unpack_boxed_into_targets(val_obj, t_first)
        self._run_dict_loop_body(body_stmts, incr_block, end_block)

        b.position_at_end(incr_block)
        b.store(b.add(b.load(idx_ptr), ir.const_(i64, 1)), idx_ptr)
        b.branch(cond_block)

        b.position_at_end(end_block)
        return (OBJ, pyobj_null)
