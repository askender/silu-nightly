"""silu verify: panic-free proofs for user programs (roadmap Phase 2).

The language's failure policy is abort-with-message on checked
operations - division/modulo by zero and (later) subscript bounds.
That makes "can this function ever abort?" a precise, decidable
property. This module drives the SymbolicExecutor over each function
with symbolic parameters, records a divide-by-zero obligation at
every '/'/'//'/'%' site together with the path condition reaching
it, and discharges each obligation with Z3. A reachable abort comes
back with a counterexample path (witness parameter values) - what
sampling fuzzers cannot give.

Scope of v1: division/modulo by zero, intra-procedural, integer
parameters. SOUND IN THE SAFETY DIRECTION ONLY: verify never says
"ok" when an abort is reachable, but it MAY warn about a divide
that a guard protects (the executor evaluates expressions on the
linear path; branch-forked rebindings are v2) - a "POSSIBLE ABORT"
is a review prompt with a witness, not a verdict. Loops are bounded
by the executor's unrolling config.
"""

import ast
from typing import Any, Dict, List, Optional, Tuple

import z3

from silu.ir_generator import SiluIRGenerator
from silu.symbolic_executor import SymbolicExecutor
from silu.symbolic.builtin_utils import (
    SymbolicValue,
    SymbolicValueType,
    create_concrete_value,
)

_ABORT_OPS = ("/", "//", "%")

# i64's least value: `INT64_MIN // -1` has no room and aborts on every
# plane (OverflowError), though the divisor is not zero
_INT64_MIN = -9223372036854775808


def _z3_of(value: SymbolicValue) -> Optional[z3.ExprRef]:
    """Best-effort Z3 form of a SymbolicValue."""
    if value is None:
        return None
    if value.type == SymbolicValueType.SYMBOLIC:
        nm = getattr(value, "name", None) or value.value
        return z3.Int(str(nm)) if nm is not None else None
    if value.type == SymbolicValueType.EXPRESSION:
        return _z3_of_expr(value.value, 0)
    if value.type == SymbolicValueType.CONCRETE:
        v = value.value
        if isinstance(v, bool):
            return z3.BoolVal(v)
        if isinstance(v, int):
            return z3.IntVal(v)
    return None



def _z3_of_expr(expr, depth: int):
    """Convert the executor's (op, left, right) expression tree of
    SymbolicValues into a Z3 integer expression."""
    if depth > 32:
        return None
    if isinstance(expr, SymbolicValue):
        return _z3_of(expr)
    if not isinstance(expr, (list, tuple)) or not expr:
        return None
    if len(expr) == 2:
        op, operand = expr
        sub = _z3_of_expr(operand, depth + 1)
        if sub is None:
            return None
        if op == "-":
            return -sub
        return None
    if len(expr) >= 3:
        op = expr[0]
        left = _z3_of_expr(expr[1], depth + 1)
        if left is None:
            return None
        for rhs_node in expr[2:]:
            right = _z3_of_expr(rhs_node, depth + 1)
            if right is None:
                return None
            if op == "+":
                left = left + right
            elif op == "-":
                left = left - right
            elif op == "*":
                left = left * right
            elif op in ("/", "//"):
                left = left / right
            elif op == "%":
                left = left % right
            elif op == "==":
                left = left == right
            elif op == "!=":
                left = left != right
            elif op == "<":
                left = left < right
            elif op == "<=":
                left = left <= right
            elif op == ">":
                left = left > right
            elif op == ">=":
                left = left >= right
            elif op == "and":
                left = z3.And(left, right)
            elif op == "or":
                left = z3.Or(left, right)
            else:
                return None
        return left
    return None

class VerifyExecutor(SymbolicExecutor):
    """SymbolicExecutor that records abort obligations."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # (op, line, divisor SymbolicValue, path-condition snapshot)
        self.abort_obligations: List[Tuple[str, Optional[int], SymbolicValue, list]] = []
        self.current_line: Optional[int] = None
        # require(cond) contracts seen in THIS function: function-
        # scoped assumes - the function's proof stands alone under
        # its declared domain, independent of any caller
        self.preconditions: List[SymbolicValue] = []
        # call sites to contract-bearing functions: (callee, arg
        # SymbolicValues, line, path snapshot, env bindings)
        self.contract_checks: List[Tuple] = []
        # the function's parameter order, for instantiation
        self.param_order: List[str] = []
        # callee-name -> [precondition z3 formulas]: set by
        # verify_source between the two passes (None while
        # collecting contracts)
        self._contracts: Optional[Dict[str, List]] = None
        # literal-container tracking: name -> ("list", len) or
        # ("dict", {keys}); invalidated conservatively on any
        # subscript-assign into the name
        self.literal_containers: Dict[str, Tuple[str, Any]] = {}
        # >0 while an operand is evaluated a second time only for its
        # value (see _probe): nothing is recorded meanwhile
        self._probe_depth = 0

    def _execute_ir(self, ir_node: Any) -> SymbolicValue:
        if (
            isinstance(ir_node, (list, tuple))
            and ir_node
            and ir_node[0] in ("assign", "ann_assign")
            and len(ir_node) >= 3
            and isinstance(ir_node[1], str)
        ):
            # the stock AssignmentHandler only knows the C-style
            # 4-tuple assign; Silu assign/ann_assign falls through
            # the dispatch table and the RHS is never evaluated
            # (checked operations inside assignments were invisible).
            # Evaluate here so obligations record, then bind.
            self._track_literal_container(ir_node[1], ir_node[2])
            value = self._execute_ir(ir_node[2])
            try:
                self.current_env.set_variable(ir_node[1], value)
            except Exception:
                pass
            if self.current_path is not None:
                try:
                    self.current_path.variables[ir_node[1]] = value
                except Exception:
                    pass
            return value
        if (
            isinstance(ir_node, (list, tuple))
            and len(ir_node) >= 2
            and ir_node[0] == "line"
        ):
            self.current_line = ir_node[1]
        elif (
            isinstance(ir_node, (list, tuple))
            and len(ir_node) >= 3
            and ir_node[0] == "subscript"
        ):
            if not self._probe_depth:
                self._record_bounds_obligation(ir_node)
        elif (
            isinstance(ir_node, (list, tuple))
            and ir_node
            and ir_node[0] == "call"
            and len(ir_node) >= 3
            and isinstance(ir_node[1], (list, tuple))
            and len(ir_node[1]) >= 2
            and ir_node[1][0] == "name"
            and ir_node[1][1] == "require"
            and ir_node[2]
        ):
            # contract assume: proof-time only, no-op in every other
            # plane. Function-scoped - place at function entry.
            cond = self._execute_ir(ir_node[2][0])
            if not self._probe_depth:
                if cond is not None and cond.type != SymbolicValueType.CONCRETE:
                    self.preconditions.append(cond)
                elif cond is not None and cond.type == SymbolicValueType.CONCRETE and not cond.value:
                    self.abort_obligations.append(
                        ("definite-assume-false", self.current_line, cond, [])
                    )
            return create_concrete_value(True)
        elif (
            isinstance(ir_node, (list, tuple))
            and ir_node
            and ir_node[0] in ("subscript_assign", "subscript_aug_assign")
            and len(ir_node) >= 2
            and isinstance(ir_node[1], (list, tuple))
            and len(ir_node[1]) >= 2
            and ir_node[1][0] == "name"
        ):
            self.literal_containers.pop(ir_node[1][1], None)
        elif (
            isinstance(ir_node, (list, tuple))
            and ir_node
            and ir_node[0] == "call"
            and len(ir_node) >= 3
            and isinstance(ir_node[1], (list, tuple))
            and len(ir_node[1]) >= 2
            and ir_node[1][0] == "name"
            and self._contracts is not None
            and ir_node[1][1] in self._contracts
            and not self._probe_depth
        ):
            # call to a contract-bearing function: remember the site;
            # discharge happens after this function's analysis, when
            # the callee's precondition formulas are final
            callee = ir_node[1][1]
            argvals = []
            for arg_ir in ir_node[2]:
                argvals.append(self._execute_ir(arg_ir))
            snapshot = list(getattr(self.current_path, "conditions", []))
            env = getattr(self, "current_env", None)
            binds: Dict[str, Any] = {}
            if env is not None:
                try:
                    for nm in env.variables:
                        binds[nm] = env.variables[nm]
                except Exception:
                    binds = {}
            self.contract_checks.append(
                (callee, argvals, self.current_line, snapshot, binds)
            )
        return super()._execute_ir(ir_node)

    def _track_literal_container(self, name: str, value_ir) -> None:
        if not isinstance(value_ir, (list, tuple)) or not value_ir:
            return
        if value_ir[0] == "list":
            self.literal_containers[name] = (
                "list", len(value_ir[1]) if len(value_ir) > 1 else 0
            )
        elif value_ir[0] == "dict":
            keys = set()
            for pair in value_ir[1] if len(value_ir) > 1 else []:
                if (
                    isinstance(pair, (list, tuple))
                    and len(pair) >= 2
                    and isinstance(pair[0], (list, tuple))
                    and len(pair[0]) >= 2
                    and pair[0][0] == "const"
                    and isinstance(pair[0][1], str)
                ):
                    keys.add(pair[0][1])
            self.literal_containers[name] = ("dict", keys)

    def _record_bounds_obligation(self, ir_node) -> None:
        """subscript abort obligation, v1.1: recorded when the
        container length is STATICALLY KNOWN (literal lists/str
        constants). Symbolic-length containers stay silent - flagging
        every xs[i] would drown the signal; the docstring pins this
        scope."""
        base_ir, index_ir = ir_node[1], ir_node[2]
        if not isinstance(base_ir, (list, tuple)) or not base_ir:
            return
        # a slice index is not a bounds-abort site in the same sense
        if (
            isinstance(index_ir, (list, tuple))
            and len(index_ir) >= 4
            and index_ir[0] == "slice"
        ):
            return
        length = None
        known_keys = None
        if base_ir[0] == "list":
            length = len(base_ir[1]) if len(base_ir) > 1 else 0
        elif base_ir[0] == "const" and isinstance(base_ir[1], str):
            length = len(base_ir[1])
        elif base_ir[0] == "name":
            info = self.literal_containers.get(base_ir[1])
            if info is not None:
                if info[0] == "list":
                    length = info[1]
                else:
                    known_keys = info[1]
        if length is None and known_keys is None:
            return
        if known_keys is not None:
            key_ir = index_ir
            if (
                isinstance(key_ir, (list, tuple))
                and len(key_ir) >= 2
                and key_ir[0] == "const"
                and isinstance(key_ir[1], str)
                and key_ir[1] not in known_keys
            ):
                self.abort_obligations.append(
                    ("KeyError", self.current_line, None, [], None)
                )
            return
        index = self._execute_ir(index_ir)
        snapshot = list(getattr(self.current_path, "conditions", []))
        self.abort_obligations.append(
            ("index", self.current_line, index, snapshot, length)
        )

    def _probe(self, ir_node):
        """An operand evaluated a second time, only for its value. The
        checked sites inside it were recorded by the evaluation that
        already happened - `a // (b // c)` reported the inner division
        twice, `xs[n] // a` the subscript twice (2026-12-24)."""
        self._probe_depth += 1
        try:
            return self._execute_ir(ir_node)
        finally:
            self._probe_depth -= 1

    def _execute_binary_op(self, ir_node: Tuple) -> SymbolicValue:  # type: ignore[override]
        if self._probe_depth:
            return super()._execute_binary_op(ir_node)
        op = ir_node[0]
        if op in _ABORT_OPS and len(ir_node) >= 3:
            line = self.current_line
            # the divisor: last operand (n-ary chains end with it)
            right_ir = ir_node[-1]
            right = self._probe(right_ir)
            if right.type == SymbolicValueType.CONCRETE:
                if right.value == 0:
                    self.abort_obligations.append(
                        ("definite", line, right, [])
                    )
                elif op == "//" and right.value == -1:
                    # a non-zero divisor that can still abort: i64 has no
                    # room for INT64_MIN // -1 (OverflowError on every
                    # plane). "A concrete non-zero divisor can never
                    # abort" called this proved safe (2026-12-24)
                    left = self._probe(ir_node[1])
                    snapshot = list(getattr(self.current_path, "conditions", []))
                    self.abort_obligations.append(
                        ("overflow", line, left, snapshot)
                    )
                # any other concrete divisor can never abort: no
                # obligation at all
            else:
                snapshot = list(getattr(self.current_path, "conditions", []))
                # v2: also snapshot the live environment bindings so
                # guarded rebindings (x = 1 on the x==0 branch) apply
                env = getattr(self, "current_env", None)
                binds: Dict[str, Any] = {}
                if env is not None:
                    try:
                        for nm in env.variables:
                            binds[nm] = env.variables[nm]
                    except Exception:
                        binds = {}
                # `//` also aborts on INT64_MIN // -1: the dividend
                # rides along (None when the node is a longer chain,
                # which is then reported as not expressible)
                left = (
                    self._probe(ir_node[1])
                    if op == "//" and len(ir_node) == 3 else None
                )
                self.abort_obligations.append(
                    (op, line, right, snapshot, None, binds, left)
                )
        return super()._execute_binary_op(ir_node)


def _path_z3(conditions: list) -> List[z3.ExprRef]:
    out = []
    for cond in conditions:
        expr = getattr(cond, "z3_condition", None) or getattr(cond, "condition", None)
        if isinstance(expr, z3.ExprRef):
            out.append(expr)
        elif isinstance(expr, SymbolicValue):
            z = _z3_of(expr)
            if z is not None:
                out.append(z)
    return out


def _path_z3_raw(conditions: list) -> List[z3.ExprRef]:
    """v2 path conditions: prefer raw_expression (the live symbolic
    tree) with the path's truth DIRECTION applied - a false branch
    contributes the negation."""
    out: List[z3.ExprRef] = []
    for cond in conditions:
        raw = getattr(cond, "raw_expression", None)
        z = None
        if isinstance(raw, SymbolicValue):
            z = _z3_of(raw)
        elif isinstance(raw, z3.ExprRef):
            z = raw
        if z is None:
            legacy = _path_z3([cond])
            if legacy:
                out.append(legacy[0])
            continue
        if getattr(cond, "is_true", True) is False:
            z = z3.Not(z)
        out.append(z)
    return out


def _func_defs(ir_program) -> List[Tuple[str, list, list, dict]]:
    body = ir_program[1] if isinstance(ir_program, (list, tuple)) and len(ir_program) > 1 else []
    annos_of = {}
    out = []
    for stmt in body:
        if isinstance(stmt, (list, tuple)) and stmt and stmt[0] == "func_def":
            name, params, fbody = stmt[1], stmt[2], stmt[3]
            annos = stmt[4] if len(stmt) > 4 else []
            annos_of[name] = annos
            out.append((name, params, fbody, annos))
    return out


def _param_kinds(func_def: Tuple) -> Dict[str, str]:
    """func_def slot 5 (annos) is the parameter annotation map when
    present; fall back to scanning the AST is overkill - use it if
    shaped like [[name, kind], ...]."""
    annos = func_def[3] if len(func_def) > 3 else []
    kinds: Dict[str, str] = {}
    if isinstance(annos, (list, tuple)):
        for pair in annos:
            if (
                isinstance(pair, (list, tuple))
                and len(pair) == 2
                and isinstance(pair[0], str)
                and isinstance(pair[1], str)
            ):
                kinds[pair[0]] = pair[1]
    return kinds


def verify_source(source: str) -> Tuple[bool, List[str]]:
    """Verify every function in a Silu source. Returns (ok, report).

    Two passes: pass 1 analyzes every function standalone and
    collects its require() contracts; pass 2 re-analyzes to check
    that every call site into a contract-bearing function satisfies
    the callee's declared domain under the caller's path conditions.
    A function's own proof uses ONLY its declared contracts - never
    its callers - so removing a caller never invalidates anything.
    """
    tree = ast.parse(source)
    ir_program = SiluIRGenerator().visit(tree)
    report: List[str] = []
    ok = True

    # ---- pass 1: standalone proofs + contract collection ----
    contracts: Dict[str, Tuple[List[str], List]] = {}
    execs: Dict[str, VerifyExecutor] = {}
    for func_def in _func_defs(ir_program):
        name, params, fbody = func_def[0], func_def[1], func_def[2]
        ex = VerifyExecutor()
        ex._current_fn = name
        ex.param_order = [str(p) for p in params]
        try:
            # the executor's own per-function analysis: fresh path
            # manager, symbolic parameters, branch-forked path
            # exploration - obligations record against the live path
            ex._analyze_function_definition(name, list(params), fbody, None, None)
        except Exception as exc:  # executor limits: report, not crash
            report.append(f"{name}: analysis incomplete ({exc})")
            ok = False
            continue
        execs[name] = ex
        if ex.preconditions:
            pre_z3 = []
            for p in ex.preconditions:
                z = _z3_of(p)
                if z is not None:
                    pre_z3.append(z)
            contracts[name] = ([str(p) for p in params], pre_z3)

        ok, _ = _report_one(name, ex, report, ok)

    # ---- pass 2: call-site contract checking ----
    for func_def in _func_defs(ir_program):
        name, params, fbody = func_def[0], func_def[1], func_def[2]
        if name not in execs:
            continue
        ex2 = VerifyExecutor()
        ex2._current_fn = name
        ex2.param_order = [str(p) for p in params]
        ex2._contracts = contracts
        try:
            ex2._analyze_function_definition(name, list(params), fbody, None, None)
        except Exception:
            continue  # already reported in pass 1
        ok, _report_tail = _check_call_sites(name, ex2, contracts, report, ok)
    return ok, report


def _report_one(name: str, ex, report: List[str], ok: bool) -> Tuple[bool, List[str]]:
    if not ex.abort_obligations:
        report.append(f"{name}: ok (no checked operations)")
        return ok, report

    def seen(value, binds):
        """A value as it is on its path: the snapshot's rebinding of its
        variable wins (the guard x = 1 on the x == 0 branch makes the
        divisor concrete there)."""
        z = _z3_of(value)
        nm = getattr(value, "name", None)
        if z is not None and binds and nm in binds:
            rz = _z3_of(binds[nm])
            if rz is not None:
                z = rz
        return z

    def unknown(what, line):
        report.append(f"{name}: unknown ({what} at line {line})")
        return False

    fn_ok = True
    checked = 0
    for entry in ex.abort_obligations:
        op, line, operand = entry[0], entry[1], entry[2]
        snapshot = entry[3]
        length = entry[4] if len(entry) > 4 else None
        binds = entry[5] if len(entry) > 5 else None
        if op == "definite-assume-false":
            report.append(
                f"{name}: POSSIBLE ABORT - require(false) at line {line} (unsatisfiable domain)"
            )
            fn_ok = False
            continue
        if op == "KeyError":
            report.append(
                f"{name}: POSSIBLE ABORT - KeyError: literal key missing at line {line} []"
            )
            fn_ok = False
            continue
        # The ways this site can abort, each as (label, condition). Every
        # way is put to the solver on its own: `//` aborts on a zero
        # divisor and on INT64_MIN // -1, and one query for the
        # disjunction reported whichever half the solver happened to
        # satisfy first - an unguarded `a // b` came out as "integer
        # overflow" alone. A site whose values cannot be put in front
        # of the solver is `unknown`, never counted among the proved
        # ones (an index that did not translate was, 2026-12-24)
        if op == "index":
            iz = seen(operand, binds)
            if iz is None:
                fn_ok = unknown("index not expressible", line)
                continue
            ways = [
                (f"index out of range [0, {length})", z3.Or(iz < 0, iz >= length))
            ]
        elif op == "overflow":
            lz = seen(operand, binds)
            if lz is None:
                fn_ok = unknown("dividend not expressible", line)
                continue
            ways = [("integer overflow (INT64_MIN // -1)", lz == _INT64_MIN)]
        else:
            dz = seen(operand, binds)
            if dz is None:
                fn_ok = unknown("operand not expressible", line)
                continue
            if not isinstance(dz, z3.ArithRef):
                dz = z3.If(dz, z3.IntVal(1), z3.IntVal(0))
            ways = [
                (("division" if op in ("/", "//") else "modulo") + " by zero",
                 dz == 0)
            ]
            if op == "//":
                # INT64_MIN // -1 overflows i64: an abort a non-zero
                # divisor does not rule out (the dividend rides along
                # in the entry; None for a longer chain)
                lz = seen(entry[6] if len(entry) > 6 else None, binds)
                if lz is None:
                    fn_ok = unknown("dividend not expressible", line)
                    continue
                ways.append(
                    ("integer overflow (INT64_MIN // -1)",
                     z3.And(dz == -1, lz == _INT64_MIN))
                )
        path = _path_z3_raw(snapshot)
        # function-scoped require() assumes: the declared domain
        domain = [z for z in (_z3_of(p) for p in ex.preconditions) if z is not None]
        reachable = False
        proved = True
        for label, abort_cond in ways:
            solver = z3.Solver()
            for cond in path:
                solver.add(cond)
            for cond in domain:
                solver.add(cond)
            solver.add(abort_cond)
            res = solver.check()
            if res == z3.sat:
                model = solver.model()
                witness = ", ".join(f"{str(d)}={model[d]}" for d in model)
                report.append(
                    f"{name}: POSSIBLE ABORT - {label} at line {line} [{witness}]"
                )
                reachable = True
            elif res == z3.unsat:
                continue
            else:
                unknown("solver timeout", line)
                proved = False
        if reachable or not proved:
            fn_ok = False
        else:
            checked += 1
    if fn_ok:
        report.append(
            f"{name}: ok ({checked} checked abort site(s) proved safe)"
        )
    else:
        ok = False
    return ok, report


def _check_call_sites(
    name: str,
    ex,
    contracts: Dict[str, Tuple[List[str], List]],
    report: List[str],
    ok: bool,
) -> Tuple[bool, List[str]]:
    """Pass 2: every call into a contract-bearing function must
    satisfy the callee's declared domain under the caller's path
    conditions at the call point."""
    for callee, argvals, line, snapshot, binds in ex.contract_checks:
        if callee not in contracts:
            continue
        param_names, pre_z3 = contracts[callee]
        if not pre_z3:
            continue
        solver = z3.Solver()
        for cond in _path_z3_raw(snapshot):
            solver.add(cond)
        # caller env bindings apply to the ARG expressions' variables
        arg_z3 = []
        unknown = False
        for av in argvals:
            z = _z3_of(av)
            if (
                z is None
                and binds
                and getattr(av, "name", None) in binds
            ):
                z = _z3_of(binds[getattr(av, "name", None)])
            if z is None:
                unknown = True
                break
            arg_z3.append(z)
        if unknown:
            report.append(
                f"{name}: unknown (argument not expressible at the "
                f"{callee}() call, line {line})"
            )
            ok = False
            continue
        # instantiate each precondition: rename callee params to
        # fresh names, then substitute with the call-site args -
        # caller vars and callee params never collide
        subs = []
        for idx, pn in enumerate(param_names):
            if idx < len(arg_z3):
                fresh = z3.Int(f"_c_{callee}_{line}_{idx}")
                subs.append((pn, fresh, arg_z3[idx]))
        for pre in pre_z3:
            renamed = pre
            for pn, fresh, _arg in subs:
                renamed = z3.substitute(renamed, (z3.Int(pn), fresh))
            instantiated = renamed
            for _pn, fresh, arg in subs:
                instantiated = z3.substitute(instantiated, (fresh, arg))
            if not isinstance(instantiated, z3.BoolRef):
                instantiated = instantiated != 0
            solver.add(z3.Not(instantiated))
        res = solver.check()
        if res == z3.sat:
            model = solver.model()
            witness = ", ".join(f"{str(d)}={model[d]}" for d in model)
            report.append(
                f"{name}: CONTRACT VIOLATION - call to {callee}() at "
                f"line {line} violates its require [{witness}]"
            )
            ok = False
        elif res != z3.unsat:
            report.append(
                f"{name}: unknown (solver could not decide contract for "
                f"{callee}() at line {line})"
            )
            ok = False
    return ok, report


def verify_file(path: str) -> int:
    with open(path, encoding="utf-8") as handle:
        source = handle.read()
    ok, report = verify_source(source)
    for line in report:
        print(line)
    # The last line says what was established, no more. An ok proves
    # the sites that were checked - division and modulo by zero, the
    # overflow of `// -1`, a subscript whose container's length is a
    # literal - and nothing else: it used to read "ok - no abort
    # reachable" over a program whose only operation was `xs[i]` or
    # `a ** b`. A failure that is only "the solver could not decide"
    # is not an abort either.
    possible = any(
        "POSSIBLE ABORT" in line or "CONTRACT VIOLATION" in line
        for line in report
    )
    unchecked = sum("ok (no checked operations)" in line for line in report)
    if not ok:
        if possible:
            print("verify: ABORT REACHABLE")
        else:
            print("verify: NOT PROVED - the solver could not decide every "
                  "checked site (see above)")
        return 1
    print("verify: ok - no abort reachable at the checked sites (division "
          "and modulo by zero, the overflow of `// -1`, subscripts of a "
          "literal-length container)")
    if unchecked:
        print(f"note: {unchecked} function(s) hold no checked site - "
              "subscripts of a symbolic length, `**`, recursion and what "
              "a call does are outside this proof")
    return 0
