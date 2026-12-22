"""The arithmetic/comparison emission methods of TypedCodegen.

Split out of silu/typed_codegen.py (module step B of the
modularization plan): the typed binary-operator and comparison
compilers, their overflow/floordiv/mod inline helpers, and the
fused rawstr subscript-comparison path. tools/flatten_codegen.py
splices these method blocks back into the flattened single class in
this file's definition order, so the flattened output stays
byte-identical - the acceptance gate is the fixed-point test.

Every method here reads only the converter state introduced by
TypedCodegen.__init__ and the shared constants from typed_helpers.
"""

from typing import Any, Tuple

from silu.ir_iface import ir
from silu.typed_helpers import (
    F64, I1, I64, OBJ, RAWSTR, RAWCHAR_VIEW,
    RAWDICT_KINDS, RAWLIST_KINDS,
    _SCALAR_NAMES,
    _extract_i64_const,
    _is_inst, _kind_cls, _at,
)


class TypedExprMixin:

    def _promote_pair(self, left: Tuple[str, Any], right: Tuple[str, Any], target: str) -> Tuple:
        return self._coerce(left, target), self._coerce(right, target)

    def _operand_is_instance(self, tv: Tuple[str, Any], node: Any) -> bool:
        """A statically known instance operand: of the instance kind, or
        an expression whose class is on record although its value is
        not of that kind - the element of a list[Class] (an i64 word),
        a call with a recorded return class (a dynamic box)."""
        if _is_inst(tv[0]):
            return True
        if self._word_value_class(tv) is not None:
            # a value that is an instance word (noted beside the SSA
            # value when it was produced: an element read, a name bound
            # from one) - the node may be any wrapper around it
            return True
        return self._class_of_node(node) is not None

    def _operand_type_name(self, tv: Tuple[str, Any], node: Any) -> str:
        """CPython's name for the type of an operand in a compile-time
        TypeError: 'NoneType' for a const-None node, the class of an
        instance, the scalar and container names for static kinds,
        'object' for a dynamic value."""
        if self._is_none_node(node):
            return "NoneType"
        if (
            isinstance(node, (list, tuple))
            and len(node) >= 2
            and node[0] == "const"
            and isinstance(node[1], str)
        ):
            # a string literal is boxed like any dynamic value
            return "str"
        if self._operand_is_instance(tv, node):
            # the class from the kind, else from the node (the element
            # of a list[Class] is an i64 word: its kind says int);
            # 'object' when neither says - a plain instance kind, a
            # parameter annotated with a class the converter has no
            # layout for
            return _kind_cls(tv[0]) or self._class_of_node(node) or "object"
        if tv[0] in _SCALAR_NAMES:
            return _SCALAR_NAMES[tv[0]]
        if tv[0] == RAWSTR or tv[0] == RAWCHAR_VIEW:
            return "str"
        if tv[0] in RAWLIST_KINDS:
            return "list"
        if tv[0] in RAWDICT_KINDS:
            return "dict"
        return "object"

    def _instance_vs_other_kind(
        self,
        left: Tuple[str, Any],
        right: Tuple[str, Any],
        left_node: Any,
        right_node: Any,
    ) -> bool:
        """`==` / `!=` between a statically known instance and a value
        that is statically of ANOTHER kind (an int, a float, a str, a
        typed container) - decided at compile time: unequal. Not decided
        here: two instances (identity, or the boxed deep comparison),
        an instance and a dynamic value or the None literal (the boxed
        run-time comparison)."""
        left_inst = self._operand_is_instance(left, left_node)
        right_inst = self._operand_is_instance(right, right_node)
        if left_inst == right_inst:
            return False
        other = right if left_inst else left
        return other[0] is not None and other[0] != OBJ

    def _refuse_none_binop(
        self,
        op: str,
        left: Tuple[str, Any],
        right: Tuple[str, Any],
        left_node: Any,
        right_node: Any,
    ) -> None:
        """A const-None literal operand to a binary/pow/augmented op is
        always a TypeError; the boxed runtime read the null box's tag
        word (SIGSEGV/SIGTRAP). Tested on the IR node so a dead null
        placeholder from _emit_dyn_attr_read never masquerades as None."""
        l_none = self._is_none_node(left_node)
        r_none = self._is_none_node(right_node)
        if not l_none and not r_none:
            return
        if op == "**":
            what = "** or pow()"
        else:
            what = op
        raise TypeError(_at(
            "unsupported operand type(s) for " + what + ": '"
            + self._operand_type_name(left, left_node) + "' and '"
            + self._operand_type_name(right, right_node) + "'"
        ))

    def _refuse_instance_binop(
        self,
        op: str,
        left: Tuple[str, Any],
        right: Tuple[str, Any],
        left_node: Any,
        right_node: Any,
    ) -> None:
        """Silu has no operator overloading: an instance operand of an
        arithmetic, bitwise, shift or power operator is a TypeError in
        CPython whatever the other operand is. The instance pointer
        coerces to i64 (a list[Class] stores its elements as words), so
        the integer promote of _typed_binop computed with the heap
        ADDRESS (`c + 1` printed it, `xl[0] ** 2` overflowed). The
        operand nodes come along so an instance that is not of the
        instance kind is seen too: the element of a list[Class], a
        pop() result, a name bound from either - all i64 words whose
        class is on record. An operand that is only dynamic stays on
        the run-time path."""
        if self._operand_is_instance(left, left_node) or self._operand_is_instance(
            right, right_node
        ):
            raise TypeError(_at(
                "unsupported operand type(s) for " + op + ": '"
                + self._operand_type_name(left, left_node) + "' and '"
                + self._operand_type_name(right, right_node) + "'"
            ))

    def _typed_binop(
        self,
        op: str,
        left: Tuple[str, Any],
        right: Tuple[str, Any],
        left_node: Any,
        right_node: Any,
    ) -> Tuple:
        # an instance operand never reaches the promotes below (see
        # _refuse_instance_binop); the nodes are None where the caller
        # has none - a loaded field, a dict value
        self._refuse_instance_binop(op, left, right, left_node, right_node)
        # RAWCHAR_VIEW operands join the concat dispatch: a char view
        # coerces to its one-char RAWSTR via _rawstr_operand - falling
        # through to the arithmetic promote instead yielded the views'
        # sequence LENGTHS added as ints (the assign then died on
        # "cannot coerce i64 to rawstr")
        if op == "+" and (left[0] == RAWSTR or right[0] == RAWSTR
                          or left[0] == RAWCHAR_VIEW
                          or right[0] == RAWCHAR_VIEW):
            # string concatenation on raw slots: fresh buffer, inputs
            # untouched (t = s + "x" must not disturb s). Raw operands
            # are only read, so they skip the eager-copy coercion;
            # coerced temporaries are dropped after the call.
            a_ptr, a_temp = self._rawstr_operand(left)
            b_ptr, b_temp = self._rawstr_operand(right)
            result = self.current_builder.call(
                self.rawstr_concat, [a_ptr, b_ptr]
            )
            for temp in (a_temp, b_temp):
                if temp is not None:
                    self.current_builder.call(self.rawstr_free, [temp])
            # P9: an operand produced by an earlier expression (concat
            # result / obj->rawstr coercion / slice / str-get) is owned
            # by this statement - free it once the concat has copied
            # its bytes; the result joins the owned set so chains
            # release transitively (user phase only)
            for ov in (a_ptr, b_ptr):
                nm = ov.name
                if nm in self._owned_str_fresh:
                    self._owned_fresh_del(self._owned_str_fresh, nm)
                    self.current_builder.call(self.rawstr_free, [ov])
            if self._owned_user_phase == 1:
                self._owned_fresh_add(self._owned_str_fresh, result.name)
            return (RAWSTR, result)
        if op == "*" and (
            left[0] in (RAWSTR, RAWCHAR_VIEW)
            or right[0] in (RAWSTR, RAWCHAR_VIEW)
        ):
            if left[0] != OBJ and right[0] != OBJ:
                if left[0] in (RAWSTR, RAWCHAR_VIEW) and right[0] in (I64, I1):
                    str_op, cnt_op = left, right
                elif right[0] in (RAWSTR, RAWCHAR_VIEW) and left[0] in (I64, I1):
                    str_op, cnt_op = right, left
                else:
                    raise NotImplementedError(_at(
                        "can't multiply str by non-int"
                    ))
                s_ptr, s_temp = self._rawstr_operand(str_op)
                cnt_val = self._coerce(cnt_op, I64)[1]
                result = self.current_builder.call(
                    self.rawstr_repeat, [s_ptr, cnt_val]
                )
                if s_temp is not None:
                    self.current_builder.call(self.rawstr_free, [s_temp])
                nm = s_ptr.name
                if nm in self._owned_str_fresh:
                    self._owned_fresh_del(self._owned_str_fresh, nm)
                    self.current_builder.call(self.rawstr_free, [s_ptr])
                if self._owned_user_phase == 1:
                    self._owned_fresh_add(self._owned_str_fresh, result.name)
                return (RAWSTR, result)
        if left[0] == OBJ or right[0] == OBJ:
            l_obj = self._box(left)
            r_obj = self._box(right)
            runtime = {
                "+": self.pyobj_add,
                "-": self.pyobj_sub,
                "*": self.pyobj_mul,
                "/": self.pyobj_truediv,
                "//": self.pyobj_floordiv,
                "%": self.pyobj_mod,
                "|": self.pyobj_bitor,
                "&": self.pyobj_bitand,
                "^": self.pyobj_bitxor,
                "<<": self.pyobj_shl,
                ">>": self.pyobj_shr,
            }[op]
            result = self.current_builder.call(runtime, [l_obj, r_obj])
            return (OBJ, result)

        if left[0] == F64 or right[0] == F64:
            if op in ("|", "&", "^", "<<", ">>"):
                l_name = _SCALAR_NAMES.get(left[0], left[0])
                r_name = _SCALAR_NAMES.get(right[0], right[0])
                raise TypeError(_at(
                    f"unsupported operand type(s) for {op}: "
                    f"'{l_name}' and '{r_name}'"
                ))
            __ptup = self._promote_pair(left, right, F64)
            l_kind, l_val = __ptup[0]
            r_kind, r_val = __ptup[1]
            if op == "+":
                return (F64, self.current_builder.fadd(l_val, r_val))
            if op == "-":
                return (F64, self.current_builder.fsub(l_val, r_val))
            if op == "*":
                return (F64, self.current_builder.fmul(l_val, r_val))
            if op == "/":
                self._panic_if(
                    self.current_builder.fcmp_ordered(
                        "==", r_val, ir.const_(ir.DoubleType(), 0.0)
                    ),
                    "ZeroDivisionError: division by zero",
                )
                return (F64, self.current_builder.fdiv(l_val, r_val))
            if op == "//":
                self._panic_if(
                    self.current_builder.fcmp_ordered(
                        "==", r_val, ir.const_(ir.DoubleType(), 0.0)
                    ),
                    "ZeroDivisionError: division by zero",
                )
                quotient = self.current_builder.fdiv(l_val, r_val)
                return (
                    F64,
                    self.current_builder.call(self.floor_f64, [quotient]),
                )
            if op == "%":
                self._panic_if(
                    self.current_builder.fcmp_ordered(
                        "==", r_val, ir.const_(ir.DoubleType(), 0.0)
                    ),
                    "ZeroDivisionError: division by zero",
                )
                remainder = self.current_builder.frem(l_val, r_val)
                zero = ir.const_(ir.DoubleType(), 0.0)
                r_ne_zero = self.current_builder.fcmp_ordered("!=", remainder, zero)
                r_negative = self.current_builder.fcmp_ordered("<", remainder, zero)
                right_negative = self.current_builder.fcmp_ordered("<", r_val, zero)
                signs_differ = self.current_builder.xor(r_negative, right_negative)
                adjust = self.current_builder.and_(r_ne_zero, signs_differ)
                return (
                    F64,
                    self.current_builder.select(
                        adjust,
                        self.current_builder.fadd(remainder, r_val),
                        remainder,
                    ),
                )

        # & | ^ of two bools is a bool in CPython (True & True prints
        # True); with an int on either side the result is an int, like
        # every shift. Promoting the pair first made every one an i64.
        if op in ("|", "&", "^") and left[0] == I1 and right[0] == I1:
            if op == "|":
                return (I1, self.current_builder.or_(left[1], right[1], ""))
            if op == "&":
                return (I1, self.current_builder.and_(left[1], right[1], ""))
            return (I1, self.current_builder.xor(left[1], right[1], ""))
        # integer path (bools promote to i64)
        __ptup = self._promote_pair(left, right, I64)
        l_kind, l_val = __ptup[0]
        r_kind, r_val = __ptup[1]
        i64 = ir.IntType(64)
        if op == "|":
            return (I64, self.current_builder.or_(l_val, r_val, ""))
        if op == "&":
            return (I64, self.current_builder.and_(l_val, r_val, ""))
        if op == "^":
            return (I64, self.current_builder.xor(l_val, r_val, ""))
        if op == "<<":
            return self._typed_shift(op, l_val, r_val)
        if op == ">>":
            return self._typed_shift(op, l_val, r_val)
        if op == "+":
            if not self.checks:
                return (I64, self.current_builder.add(l_val, r_val))
            pair = self.current_builder.call(self.sadd_overflow, [l_val, r_val])
            return (I64, self._overflow_checked(pair, "add"))
        if op == "-":
            if not self.checks:
                return (I64, self.current_builder.sub(l_val, r_val))
            pair = self.current_builder.call(self.ssub_overflow, [l_val, r_val])
            return (I64, self._overflow_checked(pair, "sub"))
        if op == "*":
            if not self.checks:
                return (I64, self.current_builder.mul(l_val, r_val))
            pair = self.current_builder.call(self.smul_overflow, [l_val, r_val])
            return (I64, self._overflow_checked(pair, "mul"))
        if op == "/":
            self._panic_if(
                self.current_builder.icmp_signed("==", r_val, ir.const_(i64, 0)),
                "ZeroDivisionError: division by zero",
            )
            l_f = self.current_builder.sitofp(l_val, ir.DoubleType())
            r_f = self.current_builder.sitofp(r_val, ir.DoubleType())
            return (F64, self.current_builder.fdiv(l_f, r_f))
        if op == "//":
            self._panic_if(
                self.current_builder.icmp_signed("==", r_val, ir.const_(i64, 0)),
                "ZeroDivisionError: division by zero",
            )
            # INT64_MIN // -1 is 2**63: outside i64, so a loud overflow
            # like every other. The bare sdiv was POISON - clang folded
            # the literal form into a trap instruction and the runtime
            # form into whatever was in the register.
            self._panic_if(
                self.current_builder.and_(
                    self.current_builder.icmp_signed(
                        "==", r_val, ir.const_(i64, -1)
                    ),
                    self.current_builder.icmp_signed(
                        "==", l_val, ir.const_(i64, -9223372036854775808)
                    ),
                ),
                "OverflowError: integer overflow in floordiv",
            )
            return (I64, self._floor_div_inline(l_val, r_val))
        if op == "%":
            self._panic_if(
                self.current_builder.icmp_signed("==", r_val, ir.const_(i64, 0)),
                "ZeroDivisionError: division by zero",
            )
            return (I64, self._py_mod_inline(l_val, r_val))
        raise NotImplementedError(_at(f"typed binop {op}"))

    def _typed_pow(
        self,
        left: Tuple[str, Any],
        right: Tuple[str, Any],
        left_node: Any,
        right_node: Any,
    ) -> Tuple:
        """x ** y: int ** int stays int (repeated multiply), float ** 0.5
        takes the sqrt fast path, everything else goes through libc pow."""
        # an instance operand is a TypeError, never the int pow loop /
        # the f64 coercion of its address (`xl[0] ** 2` overflowed)
        self._refuse_instance_binop("** or pow()", left, right, left_node, right_node)
        if left[0] == OBJ or right[0] == OBJ:
            boxed_l = self._box(left)
            boxed_r = self._box(right)
            return (OBJ, self.current_builder.call(self.pyobj_pow, [boxed_l, boxed_r]))
        # A bool IS an int in Python: True ** 2 is the int 1 and 2 **
        # True the int 2 - bools fell through to the float pow below and
        # printed 1.0. A constant negative exponent is left alone: an
        # int base keeps the int path's loud refusal (the documented
        # `2 ** -1` rule), a bool base stays on the float pow, where
        # CPython's answer is a float (True ** -1 is 1.0).
        exp_const = _extract_i64_const(right[1])
        if (
            (left[0] == I64 or left[0] == I1)
            and (right[0] == I64 or right[0] == I1)
            and not (exp_const is not None and exp_const < 0)
        ):
            left = self._coerce(left, I64)
            right = self._coerce(right, I64)
        if left[0] == I64 and right[0] == I64:
            # exponentiation by squaring on i64 with overflow check
            i64 = ir.IntType(64)
            builder = self.current_builder
            exp = _extract_i64_const(right[1])
            if exp is not None and 0 <= exp <= 64:
                result = ir.const_(i64, 1)
                base = left[1]
                while exp > 0:
                    if exp % 2 == 1:
                        pair = builder.call(self.smul_overflow, [result, base])
                        result = self._overflow_checked(pair, "mul")
                    exp = exp // 2
                    if exp:
                        pair = builder.call(self.smul_overflow, [base, base])
                        base = self._overflow_checked(pair, "mul")
                if not self.checks:
                    pass
                return (I64, result)
            # runtime exponent (or a constant outside 0..64)
            return self._int_pow_loop(left[1], right[1])
        lf = self._coerce(left, F64)
        rf = self._coerce(right, F64)
        is_half = isinstance(right[1], ir.Constant) and float(
            right[1].constant
        ) == 0.5
        if is_half:
            if not self.checks:
                return (F64, self.current_builder.call(self.sqrt_f64, [lf[1]]))
            f64 = ir.DoubleType()
            builder = self.current_builder
            func = builder.function
            is_neg = builder.fcmp_ordered("<", lf[1], ir.const_(f64, 0.0))
            pos_blk = func.append_basic_block("sqrt_pos")
            neg_blk = func.append_basic_block("sqrt_neg")
            end_blk = func.append_basic_block("sqrt_end")
            builder.cbranch(is_neg, neg_blk, pos_blk)
            builder.position_at_end(pos_blk)
            pos_res = builder.call(self.sqrt_f64, [lf[1]])
            builder.branch(end_blk)
            builder.position_at_end(neg_blk)
            neg_res = builder.call(self.float_pow_checked, [lf[1], rf[1]])
            builder.branch(end_blk)
            builder.position_at_end(end_blk)
            res = builder.phi(f64)
            res.add_incoming(pos_res, pos_blk)
            res.add_incoming(neg_res, neg_blk)
            return (F64, res)
        # general pow: Python overflow / zero-negative / fractional-neg checks
        pow_fn = self.float_pow_checked if self.checks else self.pow_f64
        return (F64, self.current_builder.call(pow_fn, [lf[1], rf[1]]))

    def _int_pow_loop(self, base: Any, exponent: Any) -> Tuple:
        """int ** int with a runtime exponent: exponentiation by
        squaring on i64 in a generated loop, overflow-checked and exact
        over the whole range - the loop is _emit_int_pow_loop, the one
        the boxed `**` runs as the runtime function int_pow_checked.
        This replaces a detour through libc pow:
        the double rounded every |result| above 2**53 (3 ** 40 came
        back as ...59056928000) and its exactness guard was inverted,
        so exact results raised "int pow result not exact" while
        truncated ones slipped through. A negative exponent is a
        fraction in CPython (2 ** -1 is 0.5) - the static result type
        cannot change at run time, so it is a loud error."""
        i64 = ir.IntType(64)
        zero = ir.const_(i64, 0)
        self._panic_if(
            self.current_builder.icmp_signed("<", exponent, zero),
            "TypeError: int pow with negative exponent",
        )
        base_ptr = self._entry_alloca(i64, "pow_base")
        exp_ptr = self._entry_alloca(i64, "pow_exp")
        res_ptr = self._entry_alloca(i64, "pow_res")
        result = self._emit_int_pow_loop(
            self.current_function, self.current_builder, base, exponent,
            base_ptr, exp_ptr, res_ptr,
        )
        return (I64, result)

    def _emit_int_pow_loop(self, func: Any, builder: Any, base: Any,
                           exponent: Any, base_ptr: Any, exp_ptr: Any,
                           res_ptr: Any) -> Any:
        """base ** exponent for an exponent >= 0, emitted into `func`
        with `builder`: exponentiation by squaring on i64, exact, every
        product through llvm.smul.with.overflow - a result outside i64
        is a loud `OverflowError: integer overflow in mul`, never a
        rounded number. base_ptr / exp_ptr / res_ptr are the three i64
        slots of the loop (an alloca in a loop would grow the stack per
        iteration, so the caller allocates them in the entry block).
        The last squaring is skipped: after the final shift the squared
        base would never be used, and (-2) ** 63 must still give
        exactly INT64_MIN. Returns the result; the builder continues in
        pow_end. Two callers, one loop: the typed path inlines it in
        the user function (_int_pow_loop), the boxed `**` calls it as
        the runtime function int_pow_checked (typed_codegen)."""
        i64 = ir.IntType(64)
        zero = ir.const_(i64, 0)
        one = ir.const_(i64, 1)
        builder.store(base, base_ptr)
        builder.store(exponent, exp_ptr)
        builder.store(one, res_ptr)
        loop_block = func.append_basic_block("pow_loop")
        body_block = func.append_basic_block("pow_body")
        odd_block = func.append_basic_block("pow_odd")
        shift_block = func.append_basic_block("pow_shift")
        square_block = func.append_basic_block("pow_square")
        end_block = func.append_basic_block("pow_end")
        builder.branch(loop_block)

        builder.position_at_end(loop_block)
        e = builder.load(exp_ptr)
        builder.cbranch(
            builder.icmp_signed(">", e, zero), body_block, end_block)

        builder.position_at_end(body_block)
        e = builder.load(exp_ptr)
        is_odd = builder.icmp_signed("==", builder.and_(e, one, ""), one)
        builder.cbranch(is_odd, odd_block, shift_block)

        builder.position_at_end(odd_block)
        pair = builder.call(
            self.smul_overflow, [builder.load(res_ptr), builder.load(base_ptr)])
        builder.store(
            self._overflow_checked_in(func, builder, pair, "mul"), res_ptr)
        builder.branch(shift_block)

        builder.position_at_end(shift_block)
        e = builder.ashr(builder.load(exp_ptr), one, "")
        builder.store(e, exp_ptr)
        # the last squaring would overflow without ever being used
        builder.cbranch(
            builder.icmp_signed(">", e, zero), square_block, loop_block)

        builder.position_at_end(square_block)
        pair = builder.call(
            self.smul_overflow,
            [builder.load(base_ptr), builder.load(base_ptr)])
        builder.store(
            self._overflow_checked_in(func, builder, pair, "mul"), base_ptr)
        builder.branch(loop_block)

        builder.position_at_end(end_block)
        return builder.load(res_ptr)

    def _typed_shift(self, op: str, l_val: Any, r_val: Any) -> Tuple:
        """x << n / x >> n with CPython's shift-count rules, on i64.

        LLVM makes a shift POISON when the count is negative or at
        least the bit width: `1 << 64` and `1 << -1` printed whatever
        happened to be in the register. A constant count in 0..63 keeps
        the bare historical instruction. Otherwise a negative count
        panics (ValueError, as in Python), a right shift by 64 or more
        is 0 / -1 (as in Python), and a left shift whose result leaves
        the i64 range panics - the language's answer to every integer
        overflow. Shifts by a runtime count check at run time."""
        builder = self.current_builder
        i64 = ir.IntType(64)
        if op == "<<" and not self.checks:
            return (I64, builder.shl(l_val, r_val, ""))
        if op == ">>" and not self.checks:
            return (I64, builder.ashr(l_val, r_val, ""))
        count = _extract_i64_const(r_val)
        if count is not None:
            if 0 <= count <= 63:
                if op == "<<" and count > 0:
                    shifted = builder.shl(l_val, r_val, "")
                    fits = builder.icmp_signed(
                        "==", builder.ashr(shifted, r_val, ""), l_val
                    )
                    self._panic_if(
                        builder.not_(fits),
                        "OverflowError: integer overflow in shl",
                    )
                    return (I64, shifted)
                if op == "<<":
                    return (I64, builder.shl(l_val, r_val, ""))
                return (I64, builder.ashr(l_val, r_val, ""))
            if count < 0:
                self._panic_if(
                    ir.const_(ir.IntType(1), 1),
                    "ValueError: negative shift count",
                )
                return (I64, l_val)
            if op == ">>":
                return (I64, builder.ashr(l_val, ir.const_(i64, 63), ""))
            # x << 64 or more: 0 for x == 0, an overflow otherwise
            self._panic_if(
                builder.icmp_signed("!=", l_val, ir.const_(i64, 0)),
                "OverflowError: integer overflow in shl",
            )
            return (I64, ir.const_(i64, 0))
        zero = ir.const_(i64, 0)
        self._panic_if(
            builder.icmp_signed("<", r_val, zero),
            "ValueError: negative shift count",
        )
        big = builder.icmp_signed(">=", r_val, ir.const_(i64, 64))
        if op == ">>":
            cnt = builder.select(big, ir.const_(i64, 63), r_val)
            return (I64, builder.ashr(l_val, cnt, ""))
        self._panic_if(
            builder.and_(big, builder.icmp_signed("!=", l_val, zero)),
            "OverflowError: integer overflow in shl",
        )
        cnt = builder.select(big, zero, r_val)
        shifted = builder.shl(l_val, cnt, "")
        # bits shifted out must all equal the sign bit (includes
        # (-1) << 63 == i64::MIN; 1 << 63 is +2^63 > i64::MAX and overflows)
        fits = builder.icmp_signed("==", builder.ashr(shifted, cnt, ""), l_val)
        self._panic_if(
            builder.not_(fits),
            "OverflowError: integer overflow in shl",
        )
        return (I64, shifted)

    def _float_to_int_checked(self, value: Any) -> Any:
        """fptosi, but only for a finite double whose truncated value
        fits i64. LLVM makes fptosi POISON for NaN, infinity and
        out-of-range operands: int(1e30) printed 6, int(nan) printed
        0. CPython raises for exactly these."""
        builder = self.current_builder
        f64 = ir.DoubleType()
        as_int = builder.fptosi(value, ir.IntType(64))
        if not self.checks:
            return as_int
        not_nan = builder.fcmp_ordered("==", value, value)
        self._panic_if(
            builder.not_(not_nan),
            "ValueError: cannot convert float NaN to integer",
        )
        in_range = builder.and_(
            builder.fcmp_ordered(
                ">=", value, ir.const_(f64, -9223372036854775808.0)),
            builder.fcmp_ordered(
                "<", value, ir.const_(f64, 9223372036854775808.0)),
        )
        self._panic_if(
            builder.not_(in_range),
            "OverflowError: cannot convert float to int (out of i64 range)",
        )
        return as_int

    def _overflow_checked(self, pair: Any, op: str) -> Any:
        """The value of an llvm.*.with.overflow result, a loud
        OverflowError when it overflowed - in the function being
        converted (_overflow_checked_in is the same for any function)."""
        return self._overflow_checked_in(
            self.current_function, self.current_builder, pair, op)

    def _overflow_checked_in(self, func: Any, builder: Any, pair: Any,
                             op: str) -> Any:
        result = builder.extract_value(pair, 0)
        overflowed = builder.extract_value(pair, 1)
        self._panic_if_in(
            func, builder, overflowed, f"OverflowError: integer overflow in {op}")
        return result

    def _floor_div_inline(self, left: Any, right: Any) -> Any:
        i64 = ir.IntType(64)
        builder = self.current_builder
        quotient = builder.sdiv(left, right)
        remainder = builder.srem(left, right)
        r_ne_zero = builder.icmp_signed("!=", remainder, ir.const_(i64, 0))
        r_negative = builder.icmp_signed("<", remainder, ir.const_(i64, 0))
        right_negative = builder.icmp_signed("<", right, ir.const_(i64, 0))
        signs_differ = builder.xor(r_negative, right_negative)
        adjust = builder.and_(r_ne_zero, signs_differ)
        adjustment = builder.select(adjust, ir.const_(i64, -1), ir.const_(i64, 0))
        return builder.add(quotient, adjustment)

    def _py_mod_inline(self, left: Any, right: Any) -> Any:
        i64 = ir.IntType(64)
        builder = self.current_builder
        # INT64_MIN % -1 is 0 in Python, but executing `srem INT64_MIN,
        # -1` is undefined (clang folded the literal form into a trap
        # instruction). The remainder by -1 is 0 for every left operand
        # - and so is the remainder by 1: -1 never reaches the srem. A
        # select AFTER the srem would not do - the srem would still
        # execute (the runtime twin: _py_mod_apply).
        divisor = builder.select(
            builder.icmp_signed("==", right, ir.const_(i64, -1)),
            ir.const_(i64, 1),
            right,
        )
        remainder = builder.srem(left, divisor)
        r_ne_zero = builder.icmp_signed("!=", remainder, ir.const_(i64, 0))
        r_negative = builder.icmp_signed("<", remainder, ir.const_(i64, 0))
        right_negative = builder.icmp_signed("<", right, ir.const_(i64, 0))
        signs_differ = builder.xor(r_negative, right_negative)
        adjust = builder.and_(r_ne_zero, signs_differ)
        adjustment = builder.select(adjust, right, ir.const_(i64, 0))
        return builder.add(remainder, adjustment)

    def _rawstr_cstr_operands(self, left, right, left_node, right_node, op) -> Any:
        """(raw_ptr, cdata, clen, flipped) when one side is a rawstr and
        the other a string constant - the constant compares straight
        out of its global with no allocation. Ordering ops flip when
        the constant is on the left."""
        const_node = raw_tv = None
        flipped = False
        if (
            isinstance(left_node, (list, tuple))
            and len(left_node) >= 2
            and left_node[0] == "const"
            and isinstance(left_node[1], str)
            and right[0] == RAWSTR
        ):
            const_node, raw_tv, flipped = left_node, right, True
        elif (
            isinstance(right_node, (list, tuple))
            and len(right_node) >= 2
            and right_node[0] == "const"
            and isinstance(right_node[1], str)
            and left[0] == RAWSTR
        ):
            const_node, raw_tv = right_node, left
        if const_node is None:
            return None
        text = const_node[1]
        data_ptr = self._create_global_string(text)
        return (
            raw_tv[1],
            data_ptr,
            ir.const_(ir.IntType(64), len(text.encode("utf-8"))),
            flipped,
        )

    def _is_pure_index_expr(self, node) -> bool:
        """True when an index expression can be re-evaluated without
        repeating any side effect. Used when _rawstr_at_eq_fusion runs
        after operands have already been evaluated (so s[idx()] == 'a',
        'a' == s[idx()], s[idx()] < 'z', and chained comparisons reuse
        the already-evaluated stack view instead of calling idx() twice)."""
        if not isinstance(node, (list, tuple)) or not node:
            return False
        tag = node[0]
        if tag == "const" or tag == "name":
            return True
        if tag in ("-", "+", "~") and len(node) == 2:
            return self._is_pure_index_expr(node[1])
        if tag in ("+", "-", "*", "//", "%", "|", "&", "^", "<<", ">>") and len(node) == 3:
            return (
                self._is_pure_index_expr(node[1])
                and self._is_pure_index_expr(node[2])
            )
        if tag == "subscript" and len(node) >= 3:
            return (
                isinstance(node[1], (list, tuple))
                and len(node[1]) >= 2
                and node[1][0] == "name"
                and self._is_pure_index_expr(node[2])
            )
        if tag == "call" and len(node) >= 3:
            callee = node[1]
            args = node[2]
            if (
                isinstance(callee, (list, tuple))
                and len(callee) >= 2
                and callee[0] == "name"
                and callee[1] == "len"
                and isinstance(args, (list, tuple))
                and len(args) == 1
            ):
                return self._is_pure_index_expr(args[0])
        return False

    def _rawstr_at_eq_fusion(
        self, op, left, right, left_node, right_node
    ):
        """s[i] == "c" (any order, == or !=) fused to one runtime call:
        code point offset + length check + memcmp, no char allocation.
        Returns an (I1, value) TypedValue or None when not applicable."""
        if op not in ("==", "!=", "<", "<=", ">", ">="):
            return None

        def const_side(node):
            return (
                isinstance(node, (list, tuple))
                and len(node) >= 2
                and node[0] == "const"
                and isinstance(node[1], str)
            )

        def index_side_node(node):
            return (
                isinstance(node, (list, tuple))
                and len(node) >= 3
                and node[0] == "subscript"
                and isinstance(node[1], (list, tuple))
                and node[1][0] == "name"
                and not (
                    isinstance(node[2], list)
                    and len(node[2]) >= 4
                    and node[2][0] == "slice"
                )
            )

        def index_side(tv, node):
            return tv[0] == RAWSTR and index_side_node(node)

        left_is_index = left is not None and index_side(left, left_node)
        right_is_index = right is not None and index_side(right, right_node)
        if left_node is None:
            # lazy mode: decide from the nodes alone
            left_is_index = index_side_node(left_node)
            right_is_index = index_side_node(right_node)
        if left_is_index and const_side(right_node):
            sub_node, _const_node = left_node, right_node
            text, flip = right_node[1], False
        elif right_is_index and const_side(left_node):
            sub_node, _const_node = right_node, left_node
            text, flip = left_node[1], True
        else:
            return None
        if left is not None and not self._is_pure_index_expr(sub_node[2]):
            return None

        base_tv = self._convert_node(sub_node[1])
        if base_tv[0] != RAWSTR:
            return None
        index = self._coerce(self._convert_node(sub_node[2]), I64)[1]
        data_ptr = self._create_global_string(text)
        clen = ir.const_(ir.IntType(64), len(text.encode("utf-8")))
        if op in ("==", "!="):
            eq = self.current_builder.call(
                self.rawstr_at_eq_cstr,
                [base_tv[1], index, data_ptr, clen],
            )
            if op == "!=":
                eq = self.current_builder.not_(eq)
            return (I1, eq)
        if flip:
            op = {"<": ">", "<=": ">=", ">": "<", ">=": "<="}[op]
        order = self.current_builder.call(
            self.rawstr_at_cmp_cstr, [base_tv[1], index, data_ptr, clen]
        )
        return (
            I1,
            self.current_builder.icmp_signed(
                op, order, ir.const_(ir.IntType(64), 0)
            ),
        )

    def _typed_compare(self, op: str, left: Tuple[str, Any], right: Tuple[str, Any], left_node: Any, right_node: Any):
        if op in ("<", "<=", ">", ">=") and (
            self._is_none_node(left_node) or self._is_none_node(right_node)
            # an instance has no ordering either (no operator
            # overloading): never its address, which the integer promote
            # below would compare
            or self._operand_is_instance(left, left_node)
            or self._operand_is_instance(right, right_node)
        ):
            raise TypeError(_at(
                "'" + op + "' not supported between instances of '"
                + self._operand_type_name(left, left_node) + "' and '"
                + self._operand_type_name(right, right_node) + "'"
            ))
        if op in ("==", "!=") and self._instance_vs_other_kind(
            left, right, left_node, right_node
        ):
            # an instance against a value that is statically of another
            # kind is simply unequal: CPython's default equality answers
            # NotImplemented and falls back to identity. Answered here,
            # with no coercion - the float promote below refused
            # `c == 1.5` ("cannot coerce instance:C to f64"), the int
            # one compared the address
            return (
                I1,
                ir.const_(ir.IntType(1), 1 if op == "!=" else 0),
            )
        if left[0] == RAWCHAR_VIEW or right[0] == RAWCHAR_VIEW:
            # view <op> view / const / rawstr: wrap each side in a
            # stack header (borrowed, no allocation) and memcmp.
            # Non-string operands: coerce views to owned and fall
            # through to the generic paths below.
            def view_parts(tv):
                if tv[0] == RAWCHAR_VIEW:
                    return (
                        self.current_builder.extract_value(tv[1], 0),
                        self.current_builder.extract_value(tv[1], 1),
                    )
                return None, None

            l_data, l_seq = view_parts(left)
            r_data, r_seq = view_parts(right)
            if l_data is not None:
                left = (
                    RAWSTR,
                    self._rawstr_stack_view(l_data, l_seq),
                )
            if r_data is not None:
                right = (
                    RAWSTR,
                    self._rawstr_stack_view(r_data, r_seq),
                )
        def _is_str_const(n):
            return isinstance(n, (list, tuple)) and len(n) >= 2 and \
                n[0] == "const" and isinstance(n[1], str)

        if op in ("==", "!=") and (
            left[0] in RAWDICT_KINDS or right[0] in RAWDICT_KINDS
            or left[0] in RAWLIST_KINDS or right[0] in RAWLIST_KINDS
        ):
            # typed containers compare structurally through the boxed
            # deep comparison. A typed dict fell through to the integer
            # promote: "cannot coerce rawdict_ii to i64" (and `d == e`
            # of two equal dict[int,int] values did not compile at all).
            l_obj = self._box(left)
            r_obj = self._box(right)
            eq = self.current_builder.call(self.pyobj_deep_eq, [l_obj, r_obj])
            return (I1, eq if op == "==" else self.current_builder.not_(eq))

        if op in ("==", "!=") and (
            (left[0] == OBJ and _is_str_const(right_node))
            or (right[0] == OBJ and _is_str_const(left_node))
        ):
            # a dynamic box against a string constant: tag-check +
            # memcmp with zero allocation (the IR-tree dispatch shape,
            # node[0] == "assign" - boxed pyobj_eq leaks one bool per
            # comparison in the never-freeing dynamic world)
            if left[0] == OBJ:
                box_tv, const_node = left, right_node
            else:
                box_tv, const_node = right, left_node
            text = const_node[1]
            cdata = self._create_global_string(text)
            clen = ir.const_(ir.IntType(64), len(text.encode("utf-8")))
            eq = self.current_builder.call(
                self.pyobj_str_eq_cstr, [box_tv[1], cdata, clen]
            )
            return (I1, eq if op == "==" else self.current_builder.not_(eq))

        if (
            (left[0] == RAWSTR or right[0] == RAWSTR)
            and (left[0] != OBJ or _is_str_const(left_node))
            and (right[0] != OBJ or _is_str_const(right_node))
        ):
            # raw string comparisons: memcmp semantics, which on UTF-8
            # bytes equals Python's code point ordering; coerced
            # temporaries are dropped after the call. A string constant
            # compares straight out of its global - no allocation.
            # s[i] <op> "<const>" never materializes the character.
            # Any other dynamic (OBJ) side - a variable, a None - goes
            # to pyobj_cmp instead: coercing a null or non-string box
            # into rawstr would crash, and pyobj_eq already answers
            # None == "x" as False.
            fused = self._rawstr_at_eq_fusion(
                op, left, right, left_node, right_node
            )
            if fused is not None:
                return fused
            if op in ("==", "!="):
                pair = self._rawstr_cstr_operands(left, right, left_node, right_node, op)
                if pair is not None:
                    raw_ptr, cdata, clen, _flipped = pair
                    eq = self.current_builder.call(
                        self.rawstr_eq_cstr, [raw_ptr, cdata, clen]
                    )
                    return (I1, eq if op == "==" else self.current_builder.not_(eq))
            else:
                pair = self._rawstr_cstr_operands(left, right, left_node, right_node, op)
                if pair is not None:
                    raw_ptr, cdata, clen, flipped = pair
                    if flipped:
                        op = {"<": ">", "<=": ">=", ">": "<", ">=": "<="}[op]
                    order = self.current_builder.call(
                        self.rawstr_cmp_cstr, [raw_ptr, cdata, clen]
                    )
                    return (
                        I1,
                        self.current_builder.icmp_signed(
                            op, order, ir.const_(ir.IntType(64), 0)
                        ),
                    )
            a_ptr, a_temp = self._rawstr_operand(left)
            b_ptr, b_temp = self._rawstr_operand(right)
            if op in ("==", "!="):
                eq = self.current_builder.call(self.rawstr_eq, [a_ptr, b_ptr])
                result = eq if op == "==" else self.current_builder.not_(eq)
            else:
                order = self.current_builder.call(self.rawstr_cmp, [a_ptr, b_ptr])
                result = self.current_builder.icmp_signed(
                    op, order, ir.const_(ir.IntType(64), 0)
                )
            for temp in (a_temp, b_temp):
                if temp is not None:
                    self.current_builder.call(self.rawstr_free, [temp])
            return (I1, result)

        if left[0] == OBJ or right[0] == OBJ:
            l_obj = self._box(left)
            r_obj = self._box(right)
            runtime = self.pyobj_cmp[op]
            return (OBJ, self.current_builder.call(runtime, [l_obj, r_obj]))

        if op in ("==", "!=") and (
            left[0] == I64 or _is_inst(left[0])
        ) and (right[0] == I64 or _is_inst(right[0])) and (
            _is_inst(left[0]) or _is_inst(right[0])
            or self._word_value_class(left) is not None
            or self._word_value_class(right) is not None
        ):
            # identity of two instances: their addresses. An instance is
            # no int (_coerce refuses the pointer as i64), so the word
            # is taken explicitly here - the same instructions the
            # integer promote below used to emit for it
            l_val = (
                left[1] if left[0] == I64
                else self.current_builder.ptrtoint(left[1], ir.IntType(64))
            )
            r_val = (
                right[1] if right[0] == I64
                else self.current_builder.ptrtoint(right[1], ir.IntType(64))
            )
            return (I1, self.current_builder.icmp_signed(op, l_val, r_val))

        target = F64 if left[0] == F64 or right[0] == F64 else I64
        __ptup = self._promote_pair(left, right, target)
        l_kind, l_val = __ptup[0]
        r_kind, r_val = __ptup[1]
        if target == F64:
            if op == "!=":
                return (I1, self.current_builder.fcmp_unordered("!=", l_val, r_val))
            return (I1, self.current_builder.fcmp_ordered(op, l_val, r_val))
        return (I1, self.current_builder.icmp_signed(op, l_val, r_val))
