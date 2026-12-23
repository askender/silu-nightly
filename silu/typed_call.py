"""The call-expression compiler of TypedCodegen.

Split out of silu/typed_codegen.py (module step C, part 2): the
single dispatch for every call shape - static/dynamic/funcref/
extern-C/builtin/method. tools/flatten_codegen.py splices this
block back at its historical position (the end of the class), so
the flattened output stays byte-identical.
"""

from typing import Any, Tuple

from silu.ir_iface import ir
from silu.typed_helpers import (
    BUF, F64, I1, I64, INSTANCE, JSON, JSON_TAG_STR, JSON_TAG_LIST, JSON_TAG_DICT, RAWLIST_JSON, RAWDICT_SJ, OBJ, RAWCHAR_VIEW, RAWDICT_KINDS, RAWDICT_STR_KINDS, RAWLIST_KINDS, RAWLIST_S, RAWSTR, _inst_kind, _is_inst, _rawdict_call_fn, _rawstr_load_data, _rawstr_load_len, _twin_utf8_len, _type_ret, _type_text,
    _RANGE_AS_VALUE, _is_range_call, _range_const_span, _range_len,
    _range_values, _STR_REJECTED_METHODS, _NONE_RESULT_METHODS, _kind_cls,
    _BUILTIN_ARITY, _METHOD_ARITY, _SCALAR_NAMES, _check_arity,
    _fnref_arity, _source_name, _at,
)


class TypedCallMixin:

    def _builtin_arg_name(self, arg_node, arg_tv) -> str:
        """CPython's name for the type of a builtin argument in a
        compile-time TypeError: the class of an instance, NoneType for
        the None literal, the scalar and container names."""
        return self._operand_type_name(arg_tv, arg_node)

    def _refuse_sum_iterable(self, arg_node, arg_tv, start_tv) -> None:
        """sum()'s iterable argument when the static analysis can name
        it. CPython's TypeError for the kinds that never iterate (a
        scalar, the None literal, an instance) and for the folds the
        planes cannot serve that CPython refuses too: a str iterable
        folds its characters into the int start ('int' and 'str'), and
        so does a str-keyed dict folding its keys or a list[str] - all
        three answer the strings error instead when the START is a
        str, which CPython checks first. An int-keyed dict folds fine
        in CPython and a Json value has no CPython name - both honest
        refusals. A dynamic value is not decided here: list_sum
        iterates whatever box arrives through pyobj_iter_keys, which
        refuses the rest by name."""
        kind = arg_tv[0]
        if kind == OBJ or kind in RAWLIST_KINDS and kind != RAWLIST_S:
            return
        if kind in (RAWSTR, RAWCHAR_VIEW, BUF, RAWLIST_S) or (
            kind in RAWDICT_STR_KINDS
        ):
            if start_tv is not None and start_tv[0] in (
                RAWSTR, RAWCHAR_VIEW, BUF
            ):
                raise TypeError(_at(
                    "sum() can't sum strings [use ''.join(seq) instead]"))
            raise TypeError(_at(
                "unsupported operand type(s) for +: 'int' and 'str'"))
        if kind in RAWDICT_KINDS:
            raise TypeError(_at(
                "sum() over a dict is not supported in compiled code"))
        if kind == JSON:
            raise TypeError(_at(
                "sum() over a Json value is not supported in compiled code"))
        raise TypeError(_at(
            f"'{self._builtin_arg_name(arg_node, arg_tv)}' object "
            "is not iterable"))

    def _refuse_sum_str_start(self, start_box) -> None:
        """A dynamic START of sum: CPython refuses a str start before
        iterating, whatever the elements are. One tag test at the call
        site; a null box (None) passes - pyobj_add then names it in
        CPython's own + text."""
        b = self.current_builder
        bad_block = self.current_function.append_basic_block("sum_start_str")
        ok_block = self.current_function.append_basic_block("sum_start_ok")
        tag = b.load(b.gep(
            start_box, [ir.const_(ir.IntType(32), 0), ir.const_(ir.IntType(32), 0)]
        ))
        b.cbranch(
            b.icmp_signed("==", tag, ir.const_(ir.IntType(32), 2)),
            bad_block, ok_block,
        )
        b.position_at_end(bad_block)
        self._emit_panic(b, self._create_global_string_with_builder(
            "TypeError: sum() can't sum strings [use ''.join(seq) instead]",
            b,
        ))
        b.position_at_end(ok_block)

    def _print_kw_literal(self, text) -> None:
        """print's `sep=`/`end=` literal, byte for byte. With no '%' it
        is its own printf format - one global, no value, the shape every
        print always had. With one it goes through `%.*s` like a string
        literal argument: the text is never READ as a format
        (`end="%d\\n"` printed a value out of a dead register and
        `sep="%s"` died reading one - the class of the `%` operator's
        symbol, 2026-12-23)."""
        b = self.current_builder
        if "%" in text:
            data = self._create_global_string(text)
            fmt = self._create_global_string("%.*s")
            b.call(self.printf, [
                fmt,
                ir.const_(ir.IntType(64), _twin_utf8_len(text)),
                data,
            ])
        else:
            b.call(self.printf, [self._create_global_string(text)])

    def _convert_call(self, node: list) -> Tuple[str, Any]:
        func_node = node[1]
        args_node = node[2] if len(node) > 2 else []

        # class construction: JointState(1.0, 2.0) - dataclass semantics
        if (
            isinstance(func_node, list)
            and len(func_node) >= 2
            and func_node[0] == "name"
            and func_node[1] in self._class_layouts
        ):
            return self._emit_construct(
                func_node[1], args_node, node[3] if len(node) > 3 else []
            )

        # method calls stay fully dynamic
        if (
            isinstance(func_node, list)
            and len(func_node) >= 3
            and func_node[0] == "attribute"
        ):
            if len(node) > 3 and node[3]:
                # l.index(1, start=0) used to drop `start` on the floor
                raise NotImplementedError(_at(
                    "keyword arguments are not supported for method "
                    f"calls ('.{func_node[2]}')"))
            _r = self._call_method(func_node, args_node)
            if _r is not None:
                return _r

        if (
            isinstance(func_node, list)
            and len(func_node) >= 2
            and func_node[0] == "name"
        ):
            _r = self._call_named(func_node, args_node, node)
            if _r is not None:
                return _r

        if (
            isinstance(func_node, (list, tuple))
            and len(func_node) >= 2
            and func_node[0] == "name"
            and func_node[1] in self.variables
            and self.var_kinds.get(func_node[1]) == OBJ
        ):
            # through the variable's value (the slot holds a box); also
            # with no argument - `f()` used to fall through to the
            # refusal below while `f(1)` dispatched
            return self._call_obj_var(func_node, args_node)

        if (
            isinstance(func_node, (list, tuple))
            and len(func_node) >= 2
            and func_node[0] == "name"
            and func_node[1] in ("list", "dict", "set", "tuple")
        ):
            return self._call_container(func_node, args_node)
        # a callee that is not a name or attribute: the IR spells it as
        # the expression itself. Say which shape it is instead of
        # printing its repr - `str(func_node)` used to leak the whole
        # node (`call to unknown function '['lambda', ['x'], ...]'`),
        # which tells the user nothing they can act on. A name node
        # falls through: `_call_named` answers for it.
        if (
            isinstance(func_node, (list, tuple))
            and func_node
            and func_node[0] != "name"
        ):
            kind = func_node[0]
            if kind == "funcref":
                # `(lambda x: ...)(2)` inside a function: the hoist
                # pass names the lambda and the call refers to it.
                raise NotImplementedError(_at(
                    "a lambda called immediately is outside the "
                    "compiled Silu subset; assign it to a local name "
                    "first (f = lambda x: ...; f(2))"))
            if kind == "lambda":
                # the same call at module level: nothing hoists there.
                raise NotImplementedError(_at(
                    "a module-level lambda is outside the compiled "
                    "Silu subset; define it inside a function"))
            # a call of a call, a subscript, any other expression: the
            # callee is a value, not something to dispatch by name.
            raise NotImplementedError(_at(
                "a call whose callee is not a name or attribute is "
                "outside the compiled Silu subset"))
        # unknown callee: fail at compile time. A silent null leaks into
        # containers and crashes far from its origin at runtime.
        callee_desc = (
            func_node[1]
            if isinstance(func_node, (list, tuple))
            and len(func_node) >= 2
            and func_node[0] == "name"
            else str(func_node)
        )
        raise NotImplementedError(_at(f"call to unknown function '{callee_desc}'"))

    def _bind_keyword_args(self, func_name, args_node, kwargs):
        """Keyword arguments of a call to a function with a known
        definition are bound by name and the call goes on as positional.

        Returns (slots, eval_order). When kwargs is empty (or handled by
        dict()/print()/a class constructor), eval_order is None so
        positional call sites stay untouched. Otherwise eval_order lists
        (param_index, arg_node) in call-site source order (positionals
        first, then keyword arguments as written) so side effects run
        left-to-right."""
        if not kwargs:
            return (args_node, None)
        if (
            (func_name == "dict" or func_name == "print")
            and func_name not in self.function_defs
        ) or func_name in self._class_layouts:
            return (args_node, None)
        if func_name not in self.function_defs:
            raise NotImplementedError(_at(
                f"keyword arguments are not supported for '{func_name}'"))
        params = list(self.function_defs[func_name][2])
        if len(args_node) > len(params):
            raise TypeError(_at(
                f"{func_name}() takes {len(params)} arguments "
                f"({len(args_node)} given)"))
        slots = list(args_node)
        filled = []
        eval_order = []
        for idx, arg_node in enumerate(args_node):
            filled.append(True)
            eval_order.append((idx, arg_node))
        for _ in range(len(params) - len(args_node)):
            slots.append(None)
            filled.append(False)
        for kw_name, kw_node in kwargs:
            if kw_name not in params:
                raise TypeError(_at(
                    f"{func_name}() got an unexpected keyword argument "
                    f"'{kw_name}'"))
            index = params.index(kw_name)
            if filled[index]:
                raise TypeError(_at(
                    f"{func_name}() got multiple values for argument "
                    f"'{kw_name}'"))
            slots[index] = kw_node
            filled[index] = True
            eval_order.append((index, kw_node))
        missing = []
        for index, ok in enumerate(filled):
            if not ok:
                missing.append(params[index])
        if missing:
            raise TypeError(_at(
                f"{func_name}() missing {len(missing)} required "
                "argument(s): " + ", ".join(missing)))
        return (slots, eval_order)

    def _call_method(self, func_node, args_node):
        method_name = func_node[2]
        raw_obj_tv = self._convert_node(func_node[1])
        raw_kind = raw_obj_tv[0]
        if _is_inst(raw_kind) or (
            raw_kind == I64
            and self._class_of_node(func_node[1]) is not None
        ):
            # an instance-list element rides as an i64 word but
            # still has a resolvable class - the method-call
            # emitter coerces self to the callee's ABI (and checks the
            # callee's own parameter count). A bare name keeps
            # _emit_method_call for corpus byte parity with the Rust
            # oracle; any compound receiver (make().get(), xs[i].get())
            # reuses raw_obj_tv so side effects execute once.
            if (
                isinstance(func_node[1], (list, tuple))
                and len(func_node[1]) >= 2
                and func_node[1][0] == "name"
            ):
                return self._emit_method_call(
                    func_node[1], method_name, args_node
                )
            cls = _kind_cls(raw_kind) or self._class_of_node(func_node[1])
            if cls is None:
                raise AttributeError(_at(
                    f"method '{method_name}' on non-instance receiver"
                ))
            mangled = self._class_layouts[cls]["methods"].get(method_name)
            if mangled is None:
                raise AttributeError(_at(
                    f"'{cls}' object has no attribute '{method_name}'"
                ))
            return self._emit_class_method(
                cls, mangled, method_name, raw_obj_tv, args_node
            )
        if not self._dyn_member_classes(method_name, True):
            # ONE gate for every builtin method call: the argument count
            # in the table's span, or a compile-time TypeError in
            # CPython's wording. It used to be each emitter's own
            # business: the boxed map below truncated extra arguments
            # and padded missing ones with None (d.get() printed None,
            # xs.append(2, 3) dropped the 3, d.update() segfaulted on
            # the None it was padded with). A method some user class
            # defines under the same name (IRBuilder.add, a user get) is
            # not gated here - the call may be that method; its builtin
            # fallback arm checks the count at run time instead.
            _check_arity(_METHOD_ARITY, method_name, len(args_node))
        if raw_kind in RAWLIST_KINDS:
            elem_kind = RAWLIST_KINDS[raw_kind]
            list_ptr = raw_obj_tv[1]
            if method_name == "append" and args_node:
                arg_tv = self._convert_node(args_node[0])
                # a list[Class]: the argument is an instance of the
                # class or the call is refused (an int used to ride
                # along unchecked - and the next field read faulted)
                elem_word = self._instance_elem_word(
                    self._elem_class_of_node(func_node[1]), args_node[0], arg_tv
                )
                if elem_word is not None:
                    self.current_builder.call(
                        self.rawlist_push, [list_ptr, elem_word]
                    )
                    return (OBJ, ir.const_(
                        ir.PointerType(self.pyobj.pyobj_type), None
                    ))
                # a list of another element kind: an instance (or an
                # instance word: an element of a list[Class]) is refused
                # by the coercion below - it rode along as its address
                elem = self._coerce(arg_tv, elem_kind)
                if raw_kind == RAWLIST_S:
                    # the list stores its own copy of the string
                    self.current_builder.call(
                        self.rawlist_str_push, [list_ptr, elem[1]]
                    )
                    # P9: the arg conversion's owned temps (obj->rawstr
                    # coercions / concat results) die once the push has
                    # copied the bytes
                    if arg_tv[0] == RAWSTR:
                        nm = arg_tv[1].name
                        if nm in self._owned_str_fresh:
                            self._owned_fresh_del(self._owned_str_fresh, nm)
                            self.current_builder.call(
                                self.rawstr_free, [arg_tv[1]]
                            )
                    # P9: the arg's pystr->rawstr coercion temp (const /
                    # str() / dynamic pyobj sources) or char1 view temp
                    # dies with the push too. Only when the KIND had to
                    # convert: a RAWSTR arg's _coerce result is the
                    # rawstr_copy the list now owns - freeing it would
                    # corrupt the list
                    if arg_tv[0] != RAWSTR:
                        en = elem[1].name
                        if en != arg_tv[1].name:
                            if en in self._owned_str_fresh:
                                self._owned_fresh_del(
                                    self._owned_str_fresh, en
                                )
                            self.current_builder.call(
                                self.rawstr_free, [elem[1]]
                            )
                else:
                    elem_bits = elem[1]
                    if elem_kind == F64:
                        # doubles travel as their bit pattern (8 bytes)
                        elem_bits = self.current_builder.bitcast(
                            elem[1], ir.IntType(64)
                        )
                    if elem_kind == JSON:
                        # tagged blocks ride the slots as pointer bits
                        elem_bits = self.current_builder.ptrtoint(
                            elem[1], ir.IntType(64)
                        )
                    self.current_builder.call(
                        self.rawlist_push,
                        [list_ptr, elem_bits],
                    )
                # append answers None in Python (it used to hand
                # back the list itself)
                return (OBJ, ir.const_(
                    ir.PointerType(self.pyobj.pyobj_type), None
                ))
            if method_name == "len":
                return (
                    I64,
                    self.current_builder.call(self.rawlist_len, [list_ptr]),
                )
            if method_name == "pop" and not args_node:
                if raw_kind == RAWLIST_S:
                    return (
                        RAWSTR,
                        self.current_builder.call(
                            self.rawlist_str_pop, [list_ptr]
                        ),
                    )
                bits = self.current_builder.call(self.rawlist_pop, [list_ptr])
                if elem_kind == F64:
                    return (
                        F64,
                        self.current_builder.bitcast(bits, ir.DoubleType()),
                    )
                if elem_kind == JSON:
                    return (
                        JSON,
                        self.current_builder.inttoptr(
                            bits, ir.PointerType(ir.IntType(8))
                        ),
                    )
                if elem_kind == I64:
                    # an element of a list[Class] pops as an instance
                    # word: the class is noted beside it
                    return self._note_instance_word(
                        ["call", func_node, [], []], (I64, bits)
                    )
                return (elem_kind, bits)
            if method_name == "clear" and not args_node:
                if raw_kind == RAWLIST_S:
                    self.current_builder.call(
                        self.rawlist_str_clear, [list_ptr]
                    )
                else:
                    self.current_builder.call(self.rawlist_clear, [list_ptr])
                return (OBJ, ir.const_(
                    ir.PointerType(self.pyobj.pyobj_type), None
                ))
            if method_name == "count" and len(args_node) == 1:
                # typed lists had neither count nor index: both compiled
                # and raised AttributeError at run time
                return (
                    I64,
                    self._rawlist_elem_call(
                        raw_kind, list_ptr, args_node[0],
                        self.rawlist_count_bits, self.rawlist_str_count,
                    ),
                )
            if method_name == "index" and len(args_node) == 1:
                found = self._rawlist_elem_call(
                    raw_kind, list_ptr, args_node[0],
                    self.rawlist_index_bits, self.rawlist_str_index,
                )
                self._panic_if(
                    self.current_builder.icmp_signed(
                        "<", found, ir.const_(ir.IntType(64), 0)
                    ),
                    "ValueError: list.index(x): x not in list",
                )
                return (I64, found)
            elem_class = self._elem_class_of_node(func_node[1])
            if elem_class is not None:
                # the program says list[Class], so does the refusal (the
                # raw kind names an int list - which is how an unchecked
                # element of one used to end in it)
                raise NotImplementedError(_at(
                    f"method '{method_name}' is not supported on "
                    f"list[{elem_class}]"))
            return self._unsupported_raw_method(raw_kind, method_name)
        if raw_kind in RAWDICT_KINDS:
            value_kind = RAWDICT_KINDS[raw_kind]

            if method_name == "pop" and args_node:
                # the None literal is never a str key (the rule the
                # subscript already applies); the str-key view trapped
                # on the null box
                self._refuse_none_str_key(raw_kind, args_node[0])
                key_tv = self._convert_node(args_node[0])
                if len(args_node) == 1:
                    # pop(k): an absent key is CPython's KeyError - the
                    # rawdict_del panic, or KeyError: None for a None key
                    bits = self._rawdict_key_call_tv(
                        raw_kind, raw_obj_tv[1], args_node[0], key_tv,
                        self.rawdict_del, self.rawdict_str_del,
                        (),
                        "raise",
                    )
                elif len(args_node) == 2:
                    # pop(k, default): an absent key - a None key too -
                    # answers the default
                    default_bits = self._dict_value_bits(args_node[1], value_kind)
                    bits = self._rawdict_key_call_tv(
                        raw_kind, raw_obj_tv[1], args_node[0], key_tv,
                        self.rawdict_pop_or, self.rawdict_str_pop_or,
                        (default_bits,),
                        ("answer", default_bits),
                    )
                else:
                    bits = None
                if bits is not None:
                    return self._dict_bits_to_value(bits, value_kind)
            if method_name == "get" and args_node:
                self._refuse_none_str_key(raw_kind, args_node[0])
                key_tv = self._convert_node(args_node[0])
                if len(args_node) == 2:
                    default_bits = self._dict_value_bits(args_node[1], value_kind)
                    bits = self._rawdict_key_call_tv(
                        raw_kind, raw_obj_tv[1], args_node[0], key_tv,
                        self.rawdict_get_or, self.rawdict_str_get_or,
                        (default_bits,),
                        ("answer", default_bits),
                    )
                    return self._dict_result(bits, value_kind, True)
                if len(args_node) == 1:
                    # get(k): value when present, None (null)
                    # otherwise. Materialize the key once: the view
                    # helper may branch (tag check), which would
                    # break the hit/miss phi if done per call. A None
                    # key is absent: its branch goes straight to the miss
                    self._refuse_unhashable_item(
                        raw_kind, args_node[0], key_tv)
                    none_branch = self._none_key_branch(
                        args_node[0], key_tv, "miss"
                    )
                    if raw_kind in RAWDICT_STR_KINDS:
                        key_ptr, key_temp = self._rawstr_key_view_tv(key_tv)
                    else:
                        key_ptr = self._coerce(key_tv, I64)[1]
                        key_temp = None
                    if value_kind == RAWSTR:
                        raise NotImplementedError(_at(
                            "dict[str, str].get() requires an explicit "
                            "default argument (e.g. d.get(k, ''))"
                        ))
                    present = self.current_builder.call(
                        _rawdict_call_fn(
                            raw_kind, self.rawdict_has,
                            self.rawdict_str_has,
                        ),
                        [raw_obj_tv[1], key_ptr],
                    )
                    func = self.current_builder.function
                    hit_block = func.append_basic_block("get_hit")
                    miss_block = func.append_basic_block("get_miss")
                    merge_block = func.append_basic_block("get_merge")
                    self.current_builder.cbranch(
                        present, hit_block, miss_block
                    )
                    self.current_builder.position_at_end(hit_block)
                    bits = self.current_builder.call(
                        _rawdict_call_fn(
                            raw_kind, self.rawdict_get,
                            self.rawdict_str_get,
                        ),
                        [raw_obj_tv[1], key_ptr],
                    )
                    if key_temp is not None:
                        self.current_builder.call(
                            self.rawstr_free, [key_temp]
                        )
                    boxed_hit = self._box(self._dict_bits_to_value(bits, value_kind))
                    self.current_builder.branch(merge_block)
                    self.current_builder.position_at_end(miss_block)
                    if key_temp is not None:
                        self.current_builder.call(
                            self.rawstr_free, [key_temp]
                        )
                    self.current_builder.branch(merge_block)
                    if none_branch is not None:
                        # the None key never reaches the probe
                        self.current_builder.position_at_end(none_branch[0])
                        self.current_builder.branch(miss_block)
                    self.current_builder.position_at_end(merge_block)
                    result = self.current_builder.phi(
                        ir.PointerType(self.pyobj.pyobj_type)
                    )
                    result.add_incoming(boxed_hit, hit_block)
                    result.add_incoming(
                        ir.const_(
                            ir.PointerType(self.pyobj.pyobj_type), None
                        ),
                        miss_block,
                    )
                    return (OBJ, result)
            if method_name == "setdefault" and len(args_node) == 2:
                # a None key can never be stored in a typed dict: refused
                # the way a key of the wrong kind is (the view trapped on it)
                self._refuse_none_str_key(raw_kind, args_node[0])
                key_tv = self._convert_node(args_node[0])
                bits = self._rawdict_key_call_tv(
                    raw_kind, raw_obj_tv[1], args_node[0], key_tv,
                    self.rawdict_setdefault, self.rawdict_str_setdefault,
                    (self._dict_value_bits(args_node[1], value_kind),),
                    "insert",
                )
                return self._dict_result(bits, value_kind, True)
            if method_name == "clear" and not args_node:
                self.current_builder.call(
                    _rawdict_call_fn(
                        raw_kind, self.rawdict_clear,
                        self.rawdict_str_clear,
                    ),
                    [raw_obj_tv[1]],
                )
                return (OBJ, ir.const_(
                    ir.PointerType(self.pyobj.pyobj_type), None
                ))
            return self._unsupported_raw_method(raw_kind, method_name)
        if raw_kind in (RAWSTR, RAWCHAR_VIEW, BUF) or (
            # string literal receiver: "a,b".split(",")
            isinstance(func_node[1], list)
            and len(func_node[1]) >= 2
            and func_node[1][0] == "const"
            and isinstance(func_node[1][1], str)
        ):
            if raw_kind != BUF and method_name == "join" and len(args_node) == 1:
                # Evaluate the iterable once: previously _rawstr_method_call
                # evaluated args_node[0], returned None for a dynamic list,
                # and _box_method_args evaluated args_node[0] a second time.
                s_ptr, s_temp = self._rawstr_operand(raw_obj_tv)
                parts_tv = self._convert_node(args_node[0])
                if parts_tv[0] == RAWSTR:
                    raise NotImplementedError(_at(
                        "str.join() of a str is not supported (join a list "
                        "of str)"))
                if parts_tv[0] == RAWLIST_S:
                    joined = self.current_builder.call(
                        self.rawlist_str_join, [parts_tv[1], s_ptr]
                    )
                    if s_ptr.name in self._owned_str_fresh:
                        self._owned_fresh_del(self._owned_str_fresh, s_ptr.name)
                        self.current_builder.call(self.rawstr_free, [s_ptr])
                    return self._rawstr_finish(s_temp, (RAWSTR, joined))
                if raw_obj_tv[0] == OBJ:
                    self._rawstr_finish(s_temp, None)
                    obj = raw_obj_tv[1]
                else:
                    obj = self._box((RAWSTR, s_ptr))
                    self._rawstr_finish(s_temp, None)
                boxed_parts = self._box(parts_tv)
                if obj is not None and boxed_parts is not None:
                    return (OBJ, self._call_method_shim(
                        self.str_join_boxed, obj, [boxed_parts], "join"
                    ))
            handled = self._rawstr_method_call(
                raw_obj_tv, method_name, args_node
            )
            if handled is not None:
                return handled
            # fail closed: the boxed map below dispatches by name only,
            # and a container operation would run on a string box
            if method_name in _STR_REJECTED_METHODS:
                raise NotImplementedError(_at(
                    f"method '{method_name}' is not supported on str"))
        if (
            raw_kind == OBJ
            and method_name in (
                "find", "rfind", "index", "startswith", "endswith"
            )
            and 2 <= len(args_node) <= 3
        ):
            # CPython's start/end arguments on a dynamic receiver: the
            # boxed map truncates extra arguments silently
            # (args_node[:arg_count]) - route through the rawstr arms,
            # whose pystr coercion temp dies with the call
            # the None box came through the rawstr boundary as "" (a
            # missing string, silently); the gate stops it
            self._require_tag(
                self.current_builder, raw_obj_tv[1], 1 << 2, method_name)
            handled = self._rawstr_method_call(
                raw_obj_tv, method_name, args_node
            )
            if handled is not None:
                return handled
        obj = self._box(raw_obj_tv)
        # everything below serves DYNAMIC receivers: one whose static
        # kind is a scalar, or the None constant, carries none of these
        # methods. Refused here, in CPython's words - the shims used to
        # be handed the box and read it as a container (SIGSEGV). A
        # dynamic receiver that turns out wrong at run time is stopped
        # by the shims' own receiver gate (pyobj_require_tag).
        if raw_kind in (I64, F64, I1):
            raise AttributeError(_at(
                f"'{_SCALAR_NAMES[raw_kind]}' object has no attribute "
                f"'{method_name}'"))
        if isinstance(obj, ir.Constant):
            raise AttributeError(_at(
                f"'NoneType' object has no attribute '{method_name}'"))
        user_method = self._dyn_member_classes(method_name, True)
        if (
            method_name == "__getitem__"
            and obj is not None
            and not user_method
        ):
            # Guard receiver against None / non-subscriptable boxes
            # (pyobj_subscript assumes a non-null box), then dispatch
            # through pyobj_subscript so missing dict keys raise KeyError
            # instead of returning None via dict_get_or.
            self._require_tag(
                self.current_builder,
                obj,
                (1 << 2) | (1 << 4) | (1 << 5) | (1 << 9),
                "__getitem__",
            )
            arg_vals = self._box_method_args(args_node, 1)
            if all(arg_vals):
                return (
                    OBJ,
                    self.current_builder.call(
                        self.pyobj_subscript, [obj, arg_vals[0]]
                    ),
                )
        # built once, then cached: this 28-entry dict was rebuilt on
        # EVERY method call - one fresh pyobj dict (with its rehash
        # chain) per call was the converter's single largest
        # allocation (629MB on its own IR). Values are self-runtime
        # attributes fixed after emitter init.
        if self._method_map_cache is None:
            # name -> (runtime shim, how many PObj* arguments its ABI
            # takes): optional trailing arguments arrive as None. The
            # spans every entry must serve are _METHOD_ARITY; the count
            # itself was checked at the top of _call_method.
            self._method_map_cache = {
                "append": (self.list_append, 1),
                "reverse": (self.list_reverse, 0),
                "insert": (self.list_insert, 2),
                # tag-dispatched: str.count(sub) or list.count(item) - bound
                # to list_count outright it segfaulted on every str receiver
                "count": (self.pyobj_count_dispatch, 1),
                # tag-dispatched: str.index(sub) or list.index(item)
                "index": (self.pyobj_index_dispatch, 1),
                "add": (self.pyobj_set_add, 1),
                "discard": (self.pyobj_set_discard, 1),
                "items": (self.dict_items_rt, 0),
                "join": (self.str_join_boxed, 1),
                "keys": (self.dict_keys_rt, 0),
                "values": (self.dict_values_rt, 0),
                "update": (self.pyobj_update_dispatch, 1),
                "setdefault": (self.dict_setdefault, 2),
                "copy": (self.pyobj_copy_dispatch, 0),
                "clear": (self.pyobj_clear, 0),
                "upper": (self.str_upper, 0),
                "lower": (self.str_lower, 0),
                "isdigit": (self.str_isdigit, 0),
                "isalpha": (self.str_isalpha, 0),
                "isspace": (self.str_isspace, 0),
                "find": (self.str_find, 1),
                "startswith": (self.boxed_affix["str_starts_with"], 1),
                "endswith": (self.boxed_affix["str_ends_with"], 1),
                "rfind": (self.str_rfind, 1),
                "get": (self.dict_get_or, 2),
                "pop": (self.pyobj_pop_dispatch, 2),
                "__setitem__": (self.dict_set, 2),
                "__delitem__": (self.dict_pop, 2),
            }
        method_map = self._method_map_cache
        entry = method_map.get(method_name)
        if obj is not None and entry and not user_method:
            func, arg_count = entry
            if method_name == 'pop':
                # the 2-arg pop never raises (CPython): route to the
                # def-domain dispatch, whose dict arm returns the default
                # on a miss; the 1-arg pop panics KeyError there
                func = (self.pyobj_pop_def_dispatch
                        if len(args_node) >= 2 else func)
            arg_vals = self._method_shim_args(func, args_node, arg_count)
            if all(arg_vals):
                return (OBJ, self._call_method_shim(
                    func, obj, arg_vals, method_name))
        # boxed instance receiver with user-class methods: class-id
        # dispatch into the compiled methods; a same-named builtin
        # shim is the fallback arm for non-instance receivers
        if user_method:
            return self._emit_dyn_method_call(
                raw_obj_tv, method_name, args_node,
                (entry, obj) if entry else None,
            )
        raise NotImplementedError(_at(
            f"method '{method_name}' is not supported on dynamic values"
        ))

    def _box_method_args(self, args_node: list, arg_count: int) -> list:
        """The PObj* arguments of a builtin method behind the method
        map's uniform ABI: every argument of the call, in source order,
        then None for the optional trailing ones the call left out
        (`d.get(k)` is `dict_get_or(d, k, None)`). An arity gate always
        runs first (_call_method, or the builtin fallback arm of
        _emit_dyn_method_call), so a call never brings more arguments
        than the ABI takes: nothing is truncated, and the None below is
        only ever an optional argument CPython defaults to None too.
        A value that cannot be boxed comes back as None, and the caller
        refuses the call."""
        arg_vals = []
        for arg in args_node:
            arg_tv = self._convert_node(arg)
            arg_vals.append(self._box(arg_tv))
        while len(arg_vals) < arg_count:
            arg_vals.append(
                ir.const_(ir.PointerType(self.pyobj.pyobj_type), None)
            )
        return arg_vals

    def _method_shim_args(self, shim_func, args_node: list, arg_count: int) -> list:
        """The arguments of a method-map call (_box_method_args), with
        what the uniform PObj* ABI cannot carry: the pop and the update
        dispatch are told how many arguments the call supplied. A None
        box is the null pointer an omitted argument is padded with, so
        only the count tells `pop()` from `pop(None)` and `update()`
        from `update(None)`."""
        arg_vals = self._box_method_args(args_node, arg_count)
        if shim_func.name in ("pyobj_pop_dispatch", "pyobj_update_dispatch"):
            arg_vals.append(ir.const_(ir.IntType(64), len(args_node)))
        return arg_vals

    def _call_method_shim(self, shim_func, obj, arg_vals: list,
                          method_name: str):
        """Call a method-map shim behind its uniform PObj* ABI and
        return its answer as a dynamic value: raw i1/i64/double results
        are boxed (several entries - startswith, isdigit... - answer a
        raw scalar), and a mutating method answers None like in Python
        (the void call behind clear() used to be handed on as a value:
        invalid IR that clang rejected; append() answered the list)."""
        result = self.current_builder.call(shim_func, [obj] + arg_vals)
        ret_ty = _type_ret(shim_func.ftype)
        if ret_ty is None:
            ret_ty = shim_func.ftype.ret
        if ret_ty is not None and ret_ty != self.pyobj.pyobj_type:
            if str(ret_ty) == "i1" or _type_text(ret_ty) == "i1":
                result = self.current_builder.call(self.create_bool, [result])
            elif str(ret_ty) == "i64" or _type_text(ret_ty) == "i64":
                result = self.current_builder.call(self.create_int, [result])
            elif str(ret_ty) == "double" or _type_text(ret_ty) == "double":
                result = self.current_builder.call(
                    self.create_float, [result])
        if method_name in _NONE_RESULT_METHODS:
            return ir.const_(ir.PointerType(self.pyobj.pyobj_type), None)
        return result

    def _method_in_arity(self, method_name: str, args_node: list) -> bool:
        """Does a builtin method call's argument count lie in the span
        _METHOD_ARITY holds for its name? The compile-time gate skips
        names a user class also defines; the builtin fallback arm asks
        this at run time instead."""
        span = _METHOD_ARITY.get(method_name)
        return span is not None and span[0] <= len(args_node) <= span[1]

    def _call_named(self, func_node, args_node, node):
        func_name = func_node[1]

        # `print("a", sep="-", sep="+")` printed with the second
        # separator: a keyword passed twice is a SyntaxError in CPython
        seen = set()
        for kw_name, _kw_node in node[3] if len(node) > 3 else []:
            if kw_name in seen:
                raise SyntaxError(_at(f"keyword argument repeated: {kw_name}"))
            seen.add(kw_name)

        args_node, eval_order = self._bind_keyword_args(
            func_name, args_node, node[3] if len(node) > 3 else [])
        # the name is the program's own (see _callee_is_bound): the
        # builtin of that name, if there is one, is never called for it
        bound = self._callee_is_bound(func_name)
        if not bound:
            # ONE gate for every builtin call (see _BUILTIN_ARITY)
            _check_arity(_BUILTIN_ARITY, func_name, len(args_node))

            # range(...) as a value: intercepted before the argument is
            # converted, so the bare-range handler below never runs for it.
            # len(range(<literals>)) folds to its count, list(range(<literals>))
            # to the equivalent list literal. Only the builtin range: a
            # range the program defines is an ordinary call of it
            if (
                func_name in ("len", "list")
                and len(args_node) == 1
                and _is_range_call(args_node[0])
                and not self._callee_is_bound("range")
            ):
                span = _range_const_span(args_node[0])
                if func_name == "len":
                    if span is not None:
                        return (
                            I64,
                            ir.const_(ir.IntType(64),
                                      _range_len(span[0], span[1], span[2])),
                        )
                elif span is not None and _range_len(
                    span[0], span[1], span[2]
                ) <= 65536:
                    values = _range_values(span[0], span[1], span[2])
                    return self._convert_node(
                        ["list", [["const", v] for v in values]]
                    )
                raise NotImplementedError(_at(_RANGE_AS_VALUE))


        if func_name in self._c_externs:
            return self._emit_c_extern_call(
                self._c_externs[func_name], args_node
            )
        if func_name in self._funcref_var:
            # indirect call through a funcref local: resolve the
            # target statically (the slot itself is never read)
            self._check_name_read(func_node)
            mangled = self._funcref_var[func_name]
            static = self.static_funcs.get(mangled)
            fn = static[2] if static is not None else self.functions.get(mangled)
            if fn is None:
                raise NameError(_at(
                    f"funcref to unknown function '{mangled}'"
                ))
            if static is not None:
                param_kinds, ret_kind = static[0], static[1]
            else:
                param_kinds = self._dyn_func_kinds.get(mangled)
                ret_kind = OBJ
            want = _fnref_arity(list(fn.args))
            if len(args_node) != want:
                # the target is resolved here, so its parameter count is
                # a compile-time fact like for any named call (the extra
                # arguments used to be boxed and passed along)
                raise NotImplementedError(_at(
                    f"call to '{func_name}' with {len(args_node)} args "
                    f"(expected {want})"))
            raw_args = []
            syncs = []
            arg_kinds = []
            for index, arg_node in enumerate(args_node):
                kind = (
                    param_kinds[index]
                    if param_kinds and index < len(param_kinds)
                    else OBJ
                )
                arg_tv = self._convert_node(arg_node)
                arg_kinds.append(arg_tv[0])
                if kind == OBJ:
                    raw_args.append(self._box(arg_tv))
                elif kind == RAWSTR and arg_tv[0] == RAWSTR:
                    # borrow, not copy (see the method-call site)
                    raw_args.append(arg_tv[1])
                else:
                    self._refuse_int_word(arg_node, arg_tv, kind)
                    self._refuse_word_arg(arg_node, arg_tv, kind)
                    list_arg = self._instance_list_arg(
                        arg_node, arg_tv, self.function_defs.get(mangled), index
                    )
                    raw_args.append(
                        list_arg if list_arg is not None
                        else self._coerce_call_arg(
                            arg_tv, kind, self.function_defs.get(mangled), index
                        )[1]
                    )
                self._alias_note(
                    syncs, mangled, index, arg_node, arg_tv, kind,
                    raw_args[-1],
                )
            call = self.current_builder.call(fn, raw_args)
            for plan in syncs:
                self._alias_sync(plan, arg_kinds, args_node)
            if ret_kind == INSTANCE:
                cls = self._call_ret_class.get(mangled)
                return (_inst_kind(cls) if cls else INSTANCE, call)
            return self._note_classed_list(node, (ret_kind, call))

        if bound:
            # a module function, or a variable of the program: through
            # the function or through the variable's value - every arm
            # below answers a BUILTIN of the callee's name
            return self._call_program_name(
                func_node, args_node, node, eval_order
            )

        if func_name == "print":
            kwargs = node[3] if len(node) > 3 else []
            end_str = "\n"
            sep_str = " "
            for kw_name, kw_value_node in kwargs or ():
                # only `end` was honoured: print("a", "b", sep="") printed
                # "a b" and a non-literal end (or file=, flush=) vanished
                literal = (
                    isinstance(kw_value_node, (list, tuple))
                    and len(kw_value_node) >= 2
                    and kw_value_node[0] == "const"
                    and isinstance(kw_value_node[1], str)
                )
                if kw_name not in ("end", "sep"):
                    raise NotImplementedError(_at(
                        f"print() does not support the keyword argument "
                        f"'{kw_name}'"))
                if not literal:
                    raise NotImplementedError(_at(
                        f"print({kw_name}=...) takes a string literal"))
                if kw_name == "end":
                    end_str = kw_value_node[1]
                else:
                    sep_str = kw_value_node[1]
            if args_node:
                for index, arg_node in enumerate(args_node):
                    if index > 0:
                        self._print_kw_literal(sep_str)
                    # print specialisation: a statically-typed scalar
                    # or string renders straight through printf /
                    # float_repr - no box, no pyobj_print (the only
                    # pyobj reference fully static programs had)
                    if (
                        isinstance(arg_node, (list, tuple))
                        and len(arg_node) >= 2
                        and arg_node[0] == "const"
                        and isinstance(arg_node[1], str)
                    ):
                        # a string LITERAL prints straight out of its
                        # global - no create_str box at all
                        data = self._create_global_string(arg_node[1])
                        fmt = self._create_global_string("%.*s")
                        self.current_builder.call(
                            self.printf,
                            [fmt,
                             ir.const_(
                                 ir.IntType(64),
                                 _twin_utf8_len(arg_node[1]),
                             ),
                             data],
                        )
                        continue
                    arg_tv = self._convert_node(arg_node)
                    b = self.current_builder
                    printed = False
                    if arg_tv[0] == I64 and (
                        self._word_value_class(arg_tv) is None
                    ):
                        # (an instance word is no int: it prints like the
                        # instance it is, through the box below - this
                        # arm printed its address)
                        fmt = self._create_global_string("%lld")
                        b.call(self.printf, [fmt, arg_tv[1]])
                        printed = True
                    elif arg_tv[0] == F64:
                        # floats render through float_repr (shortest
                        # round-trip + ".0" fixup) - the same runtime
                        # call the boxed path uses, byte-identical
                        rep = b.call(self.float_repr, [arg_tv[1]])
                        fmt = self._create_global_string("%s")
                        b.call(self.printf, [fmt, rep])
                        printed = True
                    elif arg_tv[0] == I1:
                        if (
                            isinstance(arg_node, (list, tuple))
                            and len(arg_node) >= 2
                            and arg_node[0] == "const"
                            and isinstance(arg_node[1], bool)
                        ):
                            fmt = self._create_global_string(
                                "True" if arg_node[1] else "False"
                            )
                            b.call(self.printf, [fmt])
                        else:
                            t_str = self._create_global_string("True")
                            f_str = self._create_global_string("False")
                            chosen = b.select(arg_tv[1], t_str, f_str)
                            fmt = self._create_global_string("%s")
                            b.call(self.printf, [fmt, chosen])
                        printed = True
                    elif arg_tv[0] == RAWSTR:
                        # {len, cap, data, cp}: print by (byte len,
                        # data) exactly like the boxed %.*s path
                        sc = b.bitcast(
                            arg_tv[1],
                            ir.PointerType(self.rawstr_struct_type), "",
                        )
                        i0 = ir.const_(ir.IntType(32), 0)
                        i2 = ir.const_(ir.IntType(32), 2)
                        len_slot = b.gep(sc, [i0, i0], "")
                        slen = b.load(len_slot, "")
                        dat_slot = b.gep(sc, [i0, i2], "")
                        sdata = b.load(dat_slot, "")
                        fmt = self._create_global_string("%.*s")
                        sl64 = b.sext(slen, ir.IntType(64), "")
                        b.call(self.printf, [fmt, sl64, sdata])
                        printed = True
                    if not printed:
                        boxed = self._box(arg_tv)
                        if boxed is not None:
                            b.call(self.pyobj_print, [boxed])
            if end_str:
                self._print_kw_literal(end_str)
            return (OBJ, ir.const_(ir.PointerType(self.pyobj.pyobj_type), None))

        if func_name == "input":
            return (
                OBJ,
                self.current_builder.call(self.pyobj_input, []),
            )

        if func_name == "read_stdin":
            # read stdin to EOF (Rust io::read_to_string)
            return (
                OBJ,
                self.current_builder.call(self.pyobj_read_stdin, []),
            )

        if func_name == "isinstance" and len(args_node) == 2:
            return (I1, self._emit_isinstance(args_node[0], args_node[1]))

        if func_name == "ord" and len(args_node) == 1:
            arg_node = args_node[0]
            arg_tv = self._convert_node(arg_node)
            if arg_tv[0] == RAWCHAR_VIEW:
                # a borrowed char view decodes in place - zero
                # allocation (the lexer hot loop: ord(src[i]))
                data = self.current_builder.extract_value(arg_tv[1], 0)
                seq = self.current_builder.extract_value(arg_tv[1], 1)
                return (
                    I64,
                    self.current_builder.call(self.view_ord, [data, seq]),
                )
            # code point of a one-character string (panics otherwise).
            # CPython's wording names what arrived: kinds the static
            # analysis names are refused here, a dynamic value is
            # tag-checked at the entry (the str coercion's own
            # "expected str" used to answer instead). An instance word
            # (an element of a list[Class]) is named by its class
            word_cls = self._word_value_class(arg_tv)
            if word_cls is not None:
                raise TypeError(_at(
                    "ord() expected string of length 1, but "
                    f"'{word_cls}' found"))
            if arg_tv[0] not in (RAWSTR, BUF, OBJ):
                raise TypeError(_at(
                    "ord() expected string of length 1, but "
                    f"{self._builtin_arg_name(arg_node, arg_tv)} found"))
            if arg_tv[0] == OBJ and self._is_none_node(arg_node):
                raise TypeError(_at(
                    "ord() expected string of length 1, but NoneType "
                    "found"))
            # a dynamic value rides the str coercion's own checked
            # unbox: loud TypeError, no crash (its text is the plane
            # boundary; the mirrored emission is what keeps the Rust
            # oracle byte-identical on this corpus)
            raw_ptr, temp = self._rawstr_operand(arg_tv)
            result = self.current_builder.call(self.rawstr_ord, [raw_ptr])
            if temp is not None:
                self.current_builder.call(self.rawstr_free, [temp])
            return (I64, result)

        if func_name == "chr" and len(args_node) == 1:
            # one-character string from a code point (UTF-8 encode).
            # The argument must be int-like: kinds the static analysis
            # names are CPython's TypeError here, a dynamic value is
            # tag-checked at the entry (a float box used to reach the
            # checked int coercion and die on its internal wording)
            arg_node = args_node[0]
            arg_tv = self._convert_node(arg_node)
            word_cls = self._word_value_class(arg_tv)
            if word_cls is not None:
                # an instance word (an element of a list[Class]) is no
                # code point: this arm answered chr() of its address
                raise TypeError(_at(
                    f"'{word_cls}' object cannot be interpreted as an "
                    "integer"))
            if arg_tv[0] not in (I64, I1, OBJ):
                raise TypeError(_at(
                    f"'{self._builtin_arg_name(arg_node, arg_tv)}' object "
                    "cannot be interpreted as an integer"))
            if arg_tv[0] == OBJ and self._is_none_node(arg_node):
                raise TypeError(_at(
                    "'NoneType' object cannot be interpreted as an "
                    "integer"))
            # a dynamic value rides the checked int unbox (loud,
            # no crash); see the ord arm on the Rust mirror
            cp = self._coerce(arg_tv, I64)[1]
            return (
                RAWSTR,
                self.current_builder.call(self.rawstr_chr, [cp]),
            )

        if func_name == "file_exists":
            # file_exists(path) -> bool (Rust Path::exists)
            path_ptr, path_temp = self._rawstr_operand(
                self._convert_node(args_node[0])
            )
            path_struct = self.current_builder.bitcast(
                path_ptr, ir.PointerType(self.rawstr_struct_type)
            )
            exists_i1 = self.current_builder.call(
                self.path_exists,
                [
                    _rawstr_load_data(self.current_builder, path_struct),
                    _rawstr_load_len(self.current_builder, path_struct),
                ],
            )
            if path_temp is not None:
                self.current_builder.call(
                    self.rawstr_free, [path_temp]
                )
            return (I1, exists_i1)

        if func_name == "read_file":
            # read_file(path) -> str (Rust fs::read_to_string); the
            # arity table saw exactly one argument (read_file() used to
            # print None)
            data_ptr, byte_len, temp = self._rawstr_append_operand(
                args_node[0]
            )
            result = self.current_builder.call(
                self.pyobj_read_file, [data_ptr, byte_len]
            )
            if temp is not None:
                self.current_builder.call(self.rawstr_free, [temp])
            return (OBJ, result)

        if func_name == "strbuf":
            # strbuf(): an empty mutable buffer; strbuf(s) a copy of s.
            # Same rawstr header, reference semantics from here on.
            if len(args_node) == 0:
                empty = self._create_global_string("")
                return (BUF, self.current_builder.call(
                    self.rawstr_new_copy, [empty, ir.const_(ir.IntType(64), 0)]
                ))
            if len(args_node) == 1:
                # ALWAYS a fresh independent buffer (from a str OR from
                # another buffer's content); aliasing is spelled `b = a`
                src_tv = self._convert_node(args_node[0])
                if src_tv[0] == BUF:
                    return (BUF, self.current_builder.call(
                        self.rawstr_copy, [src_tv[1]]
                    ))
                if (isinstance(args_node[0], list) and len(args_node[0]) >= 2
                        and args_node[0][0] == "const"
                        and isinstance(args_node[0][1], str)):
                    # the const operand keeps the pinned shape: the
                    # conversion above is a dead gep+create_str and the
                    # append-operand rebuilds a fresh gep (probe make
                    # evidence); the dead conversion allocates without
                    # side effects so the bytes stay as pinned
                    data, length, temp = self._rawstr_append_operand(
                        args_node[0]
                    )
                    result = self.current_builder.call(
                        self.rawstr_new_copy, [data, length]
                    )
                    if temp is not None:
                        self.current_builder.call(self.rawstr_free, [temp])
                    return (BUF, result)
                # a non-const arg unpacks from the ALREADY-converted
                # value: re-converting the node would double side
                # effects (a pop in the ctor arg executed twice turned
                # the hit into a KeyError - x2 probe)
                if src_tv[0] == RAWSTR:
                    raw_ptr = src_tv[1]
                    temp = None
                else:
                    raw_ptr = self._coerce(src_tv, RAWSTR)[1]
                    temp = raw_ptr
                struct_ptr = self.current_builder.bitcast(
                    raw_ptr, ir.PointerType(self.rawstr_struct_type), ''
                )
                length = self.current_builder.load(
                    self.current_builder.gep(
                        struct_ptr,
                        [ir.const_(ir.IntType(32), 0),
                         ir.const_(ir.IntType(32), 0)], '',
                    ), ''
                )
                data = self.current_builder.load(
                    self.current_builder.gep(
                        struct_ptr,
                        [ir.const_(ir.IntType(32), 0),
                         ir.const_(ir.IntType(32), 2)], '',
                    ), ''
                )
                result = self.current_builder.call(
                    self.rawstr_new_copy, [data, length]
                )
                if temp is not None:
                    self.current_builder.call(self.rawstr_free, [temp])
                return (BUF, result)
        if func_name == "str":
            # scalar str() conversion; boxed path, the result coerces
            # back to rawstr at the use site when annotated
            if not args_node:
                # str() is the empty string (it answered None, the
                # fallback of the old any-count handler)
                return (
                    OBJ,
                    self.current_builder.call(self.create_str, [
                        self._create_global_string(""),
                        ir.const_(ir.IntType(32), 0),
                    ]),
                )
            boxed = self._box(self._convert_node(args_node[0]))
            return (
                OBJ,
                self.current_builder.call(self.pyobj_str_conv, [boxed]),
            )

        if func_name == "fmt" and args_node:
            # fmt(parts...): concatenate str() of every arg (the
            # f-string desugar target - one buffer, no intermediate
            # joins at the source level)
            empty = self.current_builder.call(
                self.create_str,
                [
                    self._create_global_string(""),
                    ir.const_(ir.IntType(32), 0),
                ],
            )
            acc = empty
            for arg_node in args_node:
                boxed = self._box(self._convert_node(arg_node))
                as_str = self.current_builder.call(
                    self.pyobj_str_conv, [boxed]
                )
                acc = self.current_builder.call(self.pyobj_add, [acc, as_str])
            return (OBJ, acc)

        if func_name == "float" and len(args_node) == 1:
            # float(x): numbers coerce directly; strings parse with
            # Python's literal grammar (rawstr_parse_float)
            arg_tv = self._convert_node(args_node[0])
            if arg_tv[0] == F64:
                return (F64, arg_tv[1])
            if arg_tv[0] in (I64, I1):
                return (F64, self._coerce(arg_tv, F64)[1])
            if arg_tv[0] == OBJ:
                if self._is_none_node(args_node[0]):
                    raise TypeError(_at(
                        "float() argument must be a string or a real "
                        "number, not 'NoneType'"))
                # a dynamic value rides the boxed conversion's own
                # checked unbox (loud, no crash); see the ord arm on
                # the Rust mirror
                return self._convert_obj_number(arg_tv, True)
            if arg_tv[0] in (RAWSTR, RAWCHAR_VIEW):
                raw_ptr, temp = self._rawstr_operand(arg_tv)
                return (F64, self._rawstr_float_value(raw_ptr, temp))
            if arg_tv[0] in RAWLIST_KINDS:
                tname = "list"
            elif arg_tv[0] in RAWDICT_KINDS:
                tname = "dict"
            else:
                tname = _kind_cls(arg_tv[0]) or arg_tv[0]
            raise TypeError(_at(
                "float() argument must be a string or a real number, "
                f"not '{tname}'"
            ))

        if func_name == "int" and len(args_node) == 1:
            # int(x): floats truncate like Python's int(); the
            # annotation contract (x: int = f) keeps its panic via
            # the implicit-coercion path, this builtin does not
            arg_tv = self._convert_node(args_node[0])
            word_cls = self._word_value_class(arg_tv)
            if word_cls is not None:
                # an instance word (an element of a list[Class]) is no
                # real number: this arm answered its address
                raise TypeError(_at(
                    "int() argument must be a string, a bytes-like object "
                    f"or a real number, not '{word_cls}'"
                ))
            if arg_tv[0] == I64:
                return (I64, arg_tv[1])
            if arg_tv[0] == I1:
                return (I64, self._coerce(arg_tv, I64)[1])
            if arg_tv[0] == F64:
                # int(2.5) truncates; NaN / out of range panics instead
                # of reading the poison fptosi leaves behind
                return (I64, self._float_to_int_checked(arg_tv[1]))
            if arg_tv[0] == OBJ:
                if self._is_none_node(args_node[0]):
                    raise TypeError(_at(
                        "int() argument must be a string, a bytes-like "
                        "object or a real number, not 'NoneType'"))
                # a dynamic value rides the boxed conversion's own
                # checked unbox (loud, no crash); see the ord arm on
                # the Rust mirror
                return self._convert_obj_number(arg_tv, False)
            if arg_tv[0] in (RAWSTR, RAWCHAR_VIEW):
                raw_ptr, temp = self._rawstr_operand(arg_tv)
                return (I64, self._rawstr_int_value(
                    raw_ptr, temp, ir.const_(ir.IntType(64), 10)))
            if arg_tv[0] in RAWLIST_KINDS:
                tname = "list"
            elif arg_tv[0] in RAWDICT_KINDS:
                tname = "dict"
            else:
                tname = _kind_cls(arg_tv[0]) or arg_tv[0]
            raise TypeError(_at(
                "int() argument must be a string, a bytes-like object "
                f"or a real number, not '{tname}'"
            ))

        if func_name == "int" and len(args_node) == 2:
            # int(text, base): the same grammar, radix included
            # (0b/0o/0x prefixes, base 0, underscores between digits)
            arg_tv = self._convert_node(args_node[0])
            if arg_tv[0] not in (RAWSTR, RAWCHAR_VIEW, OBJ):
                # the static type is known not to be a string (it used
                # to die on "cannot coerce i64 to rawstr"); a dynamic
                # value is checked by the str coercion at run time
                raise TypeError(_at(
                    "int() can't convert non-string with explicit base"))
            base_tv = self._coerce(self._convert_node(args_node[1]), I64)
            raw_ptr, temp = self._rawstr_operand(arg_tv)
            return (I64, self._rawstr_int_value(raw_ptr, temp, base_tv[1]))

        # len(x): the arity table saw exactly one argument
        if func_name == "len":
            arg_tv = self._borrowed_field_str(args_node[0], None)
            if arg_tv is None:
                arg_tv = self._convert_node(args_node[0])
            if arg_tv[0] in RAWLIST_KINDS:
                # raw list: the length field is the answer; boxing
                # the whole list to ask pyobj_len would allocate
                # every element on each call
                return (
                    I64,
                    self.current_builder.call(self.rawlist_len, [arg_tv[1]]),
                )
            if arg_tv[0] in RAWDICT_KINDS:
                # same story for raw dicts: read the count field
                return (
                    I64,
                    self.current_builder.load(
                        self.current_builder.gep(
                            self.current_builder.bitcast(
                                arg_tv[1],
                                ir.PointerType(self.raw_dict_struct_type),
                            ),
                            [
                                ir.const_(ir.IntType(32), 0),
                                ir.const_(ir.IntType(32), 0),
                            ],
                        )
                    ),
                )
            if arg_tv[0] == BUF:
                # buffer length: same field as str (code points)
                struct_ptr = self.current_builder.bitcast(
                    arg_tv[1],
                    ir.PointerType(self.rawstr_struct_type),
                )
                return (
                    I64,
                    self.current_builder.load(
                        self.current_builder.gep(
                            struct_ptr,
                            [
                                ir.const_(ir.IntType(32), 0),
                                ir.const_(ir.IntType(32), 3),
                            ],
                        )
                    ),
                )
            if arg_tv[0] == RAWSTR:
                # raw string: len() counts code points (field 3)
                struct_ptr = self.current_builder.bitcast(
                    arg_tv[1],
                    ir.PointerType(self.rawstr_struct_type),
                )
                return (
                    I64,
                    self.current_builder.load(
                        self.current_builder.gep(
                            struct_ptr,
                            [
                                ir.const_(ir.IntType(32), 0),
                                ir.const_(ir.IntType(32), 3),
                            ],
                        )
                    ),
                )
            if arg_tv[0] in (I64, F64, I1) or _is_inst(arg_tv[0]):
                # len(5) printed 0: the static type is known and
                # has no length - CPython's own TypeError
                type_name = (
                    self._word_value_class(arg_tv)
                    or _kind_cls(arg_tv[0])
                    or _SCALAR_NAMES[arg_tv[0]]
                )
                raise TypeError(_at(
                    f"object of type '{type_name}' has no len()"))
            boxed = self._box(arg_tv)
            # RAW result: len() feeds loop bounds and subscripts -
            # the boxed form allocated an int box per call and
            # forced `i < len(x)` through pyobj_lt (a bool box per
            # iteration). Dynamic consumers box at their boundary.
            # A null box is None: len(None) answered 0 here and
            # segfaulted on a variable; pyobj_len_raw refuses every
            # other value without a length at run time.
            if isinstance(boxed, ir.Constant):
                raise TypeError(_at("object of type 'NoneType' has no len()"))
            return (
                I64,
                self.current_builder.call(self.pyobj_len_raw, [boxed]),
            )

        if func_name == "require" and args_node:
            # proof-time contract: compiles to no runtime work
            return (I1, ir.const_(ir.IntType(1), True))
        if func_name == "json_tag" and len(args_node) == 1:
            jv = self._eval_to_kind(args_node[0], JSON)[1]
            tag = self.current_builder.call(self.tagged_tag, [jv])
            return (I64, self.current_builder.sext(tag, ir.IntType(64)))
        if func_name == "json_free" and len(args_node) == 1:
            jv = self._eval_to_kind(args_node[0], JSON)[1]
            self.current_builder.call(
                self.tagged_free,
                [
                    jv,
                    ir.const_(ir.IntType(32), JSON_TAG_STR),
                    ir.const_(ir.IntType(32), JSON_TAG_LIST),
                    ir.const_(ir.IntType(32), JSON_TAG_DICT),
                ],
            )
            return (I64, ir.const_(ir.IntType(64), 0))
        if func_name == "json_int" and len(args_node) == 1:
            jv = self._eval_to_kind(args_node[0], JSON)[1]
            return (I64, self.current_builder.call(self.json_unwrap_int, [jv]))
        if func_name == "json_float" and len(args_node) == 1:
            jv = self._eval_to_kind(args_node[0], JSON)[1]
            return (F64, self.current_builder.call(self.json_unwrap_float, [jv]))
        if func_name == "json_bool" and len(args_node) == 1:
            jv = self._eval_to_kind(args_node[0], JSON)[1]
            return (I1, self.current_builder.call(self.json_unwrap_bool, [jv]))
        if func_name == "json_str" and len(args_node) == 1:
            jv = self._eval_to_kind(args_node[0], JSON)[1]
            borrowed = self.current_builder.call(self.json_unwrap_str, [jv])
            return (RAWSTR, self.current_builder.call(self.rawstr_copy, [borrowed]))
        if func_name == "json_list" and len(args_node) == 1:
            jv = self._eval_to_kind(args_node[0], JSON)[1]
            ptr = self.current_builder.call(self.json_unwrap_list, [jv])
            return (RAWLIST_JSON, ptr)
        if func_name == "json_dict" and len(args_node) == 1:
            jv = self._eval_to_kind(args_node[0], JSON)[1]
            ptr = self.current_builder.call(self.json_unwrap_dict, [jv])
            return (RAWDICT_SJ, ptr)
        if func_name == "repr" and len(args_node) == 1:
            # repr(x) as a VALUE: the quoted string CPython hands back
            # (repr("a") was an identity pass-through, so the quotes
            # never materialized)
            boxed = self._box(self._convert_node(args_node[0]))
            return (OBJ, self.current_builder.call(
                self.pyobj_repr_value, [boxed]
            ))
        # set(...) falls through to the general constructor branch
        # (tag-8 box, construction dedup, real copy)
        if func_name in ("bool", "all", "sorted", "zip"):
            shim = "_builtin_" + func_name
            if shim in self.functions or shim in self.static_funcs:
                return self._convert_node(
                    ["call", ["name", shim], list(args_node), []]
                )
            raise NotImplementedError(_at(
                f"builtin '{func_name}' is not supported in compiled code"
            ))
        if func_name == "sum":
            if args_node:
                arg_node = args_node[0]
                arg_tv = self._convert_node(arg_node)
                # sum(xs, start): both arguments in order, then the
                # start on top of the total. The start used to be
                # accepted by the arity table and dropped. CPython
                # checks the START's type before iterating
                # (sum([1, 2], "a") is the strings error even with an
                # int list), so the start converts before the iterable
                # refusal sees it: a start the static analysis names as
                # str is refused, a dynamic one is tested at the call's
                # entry, and every other start rides pyobj_add's own
                # type names
                start = None
                start_tv = None
                if len(args_node) > 1:
                    start_tv = self._convert_node(args_node[1])
                self._refuse_sum_iterable(arg_node, arg_tv, start_tv)
                boxed = self._box(arg_tv)
                if isinstance(boxed, ir.Constant):
                    # the None literal boxed to a null constant: the
                    # generic iteration would read the tag word of a
                    # null pointer - CPython's own TypeError instead
                    raise TypeError(_at("'NoneType' object is not iterable"))
                if start_tv is not None:
                    if start_tv[0] in (RAWSTR, RAWCHAR_VIEW, BUF):
                        raise TypeError(_at(
                            "sum() can't sum strings "
                            "[use ''.join(seq) instead]"))
                    start = self._box(start_tv)
                    if start_tv[0] == OBJ and not isinstance(
                        start, ir.Constant
                    ):
                        # a null start (the None literal) rides
                        # pyobj_add, which names NoneType in CPython's
                        # own + text
                        self._refuse_sum_str_start(start)
                total = self.current_builder.call(self.list_sum, [boxed])
                if start is not None:
                    total = self.current_builder.call(
                        self.pyobj_add, [start, total]
                    )
                return (OBJ, total)
            return (OBJ, ir.const_(ir.PointerType(self.pyobj.pyobj_type), None))

        if func_name == "dict":
            dict_obj = self.current_builder.call(self.create_dict, [])
            for arg_node in args_node:
                # the None literal boxed to a null constant and the
                # `is not None` below skipped it: dict(None) printed {}
                self._refuse_none_node(
                    arg_node, "'NoneType' object is not iterable")
                arg_tv = self._convert_node(arg_node)
                # a scalar or an instance never iterates: CPython's
                # TypeError here instead of the boxed walk's refusal
                # after the dict was built
                if arg_tv[0] != OBJ and arg_tv[0] not in RAWLIST_KINDS \
                        and arg_tv[0] not in RAWDICT_KINDS \
                        and arg_tv[0] not in (RAWSTR, RAWCHAR_VIEW, BUF):
                    raise TypeError(_at(
                        f"'{self._builtin_arg_name(arg_node, arg_tv)}' "
                        "object is not iterable"))
                boxed = self._box(arg_tv)
                if boxed is not None:
                    # the source is validated inside dict_update: a
                    # dict, or an iterable of pairs
                    self.current_builder.call(self.dict_update, [dict_obj, boxed])
            for kw_name, kw_value_node in node[3] if len(node) > 3 else []:
                key = self._convert_node(["const", kw_name])
                value = self._convert_node(kw_value_node)
                self.current_builder.call(
                    self.dict_set, [dict_obj, self._box(key), self._box(value)]
                )
            return (OBJ, dict_obj)

        if func_name == "range":
            # a bare range object (stored, indexed, membership-tested).
            # The two exact value forms never reach here; the literal
            # walker runs first so arity and step errors read the same.
            _range_const_span(node)
            raise NotImplementedError(_at(_RANGE_AS_VALUE))

    def _callee_is_bound(self, name: str) -> bool:
        """Is the called name the program's own, in the scope the call is
        written in? A called name resolves like any read of it
        (_load_var): to the enclosing function's own variable first (its
        parameters and every name its body binds - `_scope_rebound`,
        local throughout the function, also where no slot is declared
        yet), then to a module-level binding (a def, or a variable the
        module's code has bound by this statement), and only then to a
        builtin. It used to be the other way round for a builtin: the
        builtin arms came first, whatever the program had bound under
        the name - `def sum(n) -> int` and `sum(7)` boxed the argument
        and called the builtin on it (a segfault), `def str(n) -> int`
        and `str(7)` printed 7, `len = 5` and `len("abc")` printed 3,
        and `def g(len): return len([1, 2])` printed the builtin's
        answer for the parameter's.

        `fmt` is never the program's: the front end lowers every
        f-string to a call of that name, which nothing down here tells
        from a call of a variable or function of the program that
        happens to be called `fmt` (the converter's own `_call_named`
        has a local `fmt` AND f-strings) - it stays the builtin for
        both. The front ends refuse every program in which the two
        differ (importer._flag_fmt_functions: the module binding the
        name, a function calling it under a parameter or variable of
        that name, a nested function of that name in a function with an
        f-string), so what reaches this is the builtin's call."""
        if name == "fmt":
            return False
        if name in self._scope_rebound:
            return True
        if name in self.var_kinds and not self._is_comp_retired(name):
            return True
        return name in self.variables or name in self.function_defs

    def _not_callable_text(self, name: str, own: bool) -> str:
        """CPython's TypeError for a called non-callable, and what the
        name is: its slot is of a kind that holds no function, so the
        error is a fact at compile time (a dynamic slot is checked at
        run time, by the function-value dispatch). `own`: the name is a
        variable of the function being converted; else it is a module
        variable (also one a function reads)."""
        type_name = self._operand_type_name(
            (self.var_kinds.get(name), None), ["name", name]
        )
        if own:
            what = "' is a variable of the function '"
            what += _source_name(self.current_function.name) + "'"
        else:
            what = "' is a module variable"
        if name in _BUILTIN_ARITY:
            # a reader would look for the builtin: say that it is not it
            what += ", not the builtin"
        return "'" + type_name + "' object is not callable: '" + name + what

    def _call_program_name(self, func_node, args_node, node, eval_order):
        """A call of a name the program binds (_callee_is_bound): a
        module function, or a variable - through the function, or
        through the variable's VALUE (the object-call path of the
        caller), never the builtin of that name."""
        func_name = func_node[1]
        if func_name in self._scope_rebound:
            # The callee is this function's own variable - a parameter
            # or a local (also one that has the name of a module-level
            # function): the call goes through its VALUE, never to the
            # module's function. `v(2)` inside `def g(v): return v(2)`
            # beside a module-level `def v(a)` called the module's
            # function and printed its answer for the parameter's.
            # `_scope_rebound` names what the function being converted
            # rebinds (_forget_module_bindings); at module level it is
            # empty and every named call is what it was.
            if func_name not in self.variables:
                # assigned later in the body: local throughout the
                # function (Python raises UnboundLocalError)
                raise NameError(_at(self._unbound_local_message(func_name)))
            if self.var_kinds.get(func_name) != OBJ:
                # a slot of a kind that holds no function
                raise TypeError(_at(self._not_callable_text(func_name, True)))
            return None
        if func_name in self.static_funcs:
            # the argument count of the MODULE's function is a fact
            # here, before any argument is converted (a no-parameter
            # function called with one used to die on the parameter
            # list of the coercion below)
            if len(args_node) != len(self.static_funcs[func_name][0]):
                raise NotImplementedError(_at(
                    f"call to '{func_name}' with {len(args_node)} args "
                    f"(expected {len(self.static_funcs[func_name][0])})"))
        if func_name not in self.static_funcs and func_name not in self.functions:
            # a module-level variable (no def under the name): through
            # its value when it is dynamic; a slot of a kind that holds
            # no function is refused here
            if (
                func_name not in self.variables
                or self.var_kinds.get(func_name, OBJ) != OBJ
            ):
                raise TypeError(_at(self._not_callable_text(func_name, False)))
            return None

        if func_name in self.static_funcs:
            param_kinds, ret_kind, func = self.static_funcs[func_name]
            eval_tvs = []
            if eval_order is not None:
                for _ in args_node:
                    eval_tvs.append(None)
                for p_idx, a_node in eval_order:
                    eval_tvs[p_idx] = self._convert_node(a_node)
            raw_args = []
            syncs = []
            arg_kinds = []
            for index, arg_node in enumerate(args_node):
                kind = (
                    param_kinds[index]
                    if index < len(param_kinds)
                    else param_kinds[-1]
                )
                arg_tv = (
                    eval_tvs[index]
                    if eval_order is not None
                    else self._convert_node(arg_node)
                )
                arg_kinds.append(arg_tv[0])
                if kind == RAWSTR and arg_tv[0] == RAWSTR:
                    # borrow, not copy (the callee only reads)
                    raw_args.append(arg_tv[1])
                else:
                    # an int is an instance parameter's only as a word
                    self._refuse_int_word(arg_node, arg_tv, kind)
                    self._refuse_word_arg(arg_node, arg_tv, kind)
                    list_arg = self._instance_list_arg(
                        arg_node, arg_tv, self.function_defs.get(func_name), index
                    )
                    raw_args.append(
                        list_arg if list_arg is not None
                        else self._coerce_call_arg(
                            arg_tv, kind, self.function_defs.get(func_name), index
                        )[1]
                    )
                self._alias_note(
                    syncs, func_name, index, arg_node, arg_tv, kind,
                    raw_args[-1],
                )
            if len(raw_args) == len(param_kinds):
                call = self.current_builder.call(func, raw_args)
                for plan in syncs:
                    self._alias_sync(plan, arg_kinds, args_node)
                if ret_kind == INSTANCE:
                    # instance returns carry their class into the box
                    cls = self._call_ret_class.get(func_name)
                    return (_inst_kind(cls) if cls else INSTANCE, call)
                return self._note_classed_list(node, (ret_kind, call))
            # a wrong number of arguments used to yield a CONSTANT of
            # the return type: f() on a one-parameter function printed 0
            raise NotImplementedError(_at(
                f"call to '{func_name}' with {len(args_node)} args "
                f"(expected {len(param_kinds)})"))

        if func_name in self.functions:
            func = self.functions[func_name]
            callee_def = self.function_defs.get(func_name)
            callee_kinds = (
                self._dyn_func_kinds.get(func_name)
                or (
                    self._dynamic_param_kinds(callee_def)
                    if callee_def
                    else []
                )
            )
            eval_tvs = []
            if eval_order is not None:
                for _ in args_node:
                    eval_tvs.append(None)
                for p_idx, a_node in eval_order:
                    eval_tvs[p_idx] = self._convert_node(a_node)
            boxed_args = []
            writebacks = []
            syncs = []
            arg_kinds = []
            for arg_index, arg_node in enumerate(args_node):
                arg_tv = (
                    eval_tvs[arg_index]
                    if eval_order is not None
                    else self._convert_node(arg_node)
                )
                arg_kinds.append(arg_tv[0])
                expected = (
                    callee_kinds[arg_index]
                    if arg_index < len(callee_kinds)
                    else OBJ
                )
                if expected == OBJ:
                    boxed_args.append(self._box(arg_tv))
                elif expected in RAWLIST_KINDS:
                    list_arg = self._instance_list_arg(
                        arg_node, arg_tv, callee_def, arg_index
                    )
                    if list_arg is not None:
                        boxed_args.append(list_arg)
                    elif arg_tv[0] == expected:
                        boxed_args.append(arg_tv[1])
                    elif arg_tv[0] in RAWLIST_KINDS:
                        raise TypeError(_at(
                            f"expected {expected}, got {arg_tv[0]}"
                        ))
                    else:
                        # the unbox picks its converter by kind: through
                        # the int one a str list handed the callee each
                        # str box's payload for a rawstr (segfault)
                        boxed_args.append(
                            self._coerce(arg_tv, expected)[1]
                        )
                elif expected == RAWSTR and arg_tv[0] == RAWSTR:
                    # borrow, not copy: the callee treats str params
                    # as read-only (a += rebinds via concat)
                    boxed_args.append(arg_tv[1])
                else:
                    # proven raw scalar/str parameter: coerce in place
                    # (str coercion copies at the boundary). An int is
                    # an instance parameter's only as a word
                    self._refuse_int_word(arg_node, arg_tv, expected)
                    self._refuse_word_arg(arg_node, arg_tv, expected)
                    boxed_args.append(
                        self._coerce_call_arg(
                            arg_tv, expected, callee_def, arg_index
                        )[1]
                    )
                # a container that crossed into the other representation
                # is a copy: a callee that may change it gets a
                # copy-back after the call (_alias_sync), one that only
                # reads it the write-back it always had
                reads_only = self._alias_note(
                    syncs, func_name, arg_index, arg_node, arg_tv,
                    expected, boxed_args[-1],
                )
                if (
                    reads_only
                    and expected == OBJ
                    and arg_tv[0] in RAWLIST_KINDS
                ):
                    before_len = self.current_builder.call(
                        self.rawlist_len, [arg_tv[1]]
                    )
                    writebacks.append(
                        (arg_node, boxed_args[-1], before_len)
                    )
            if len(boxed_args) == len(func.args):
                result = self.current_builder.call(func, boxed_args)
                for wb_node, wb_boxed, wb_len in writebacks:
                    self._rawlist_writeback(
                        wb_node, wb_boxed, self.current_builder, wb_len
                    )
                for plan in syncs:
                    self._alias_sync(plan, arg_kinds, args_node)
                return (OBJ, result)
            raise NotImplementedError(_at(
                f"call to '{func_name}' with {len(args_node)} args "
                f"(expected {len(func.args)})"
            ))

    def _rawlist_elem_call(self, raw_kind, list_ptr, item_node, bits_fn, str_fn):
        """One typed-list scan (count / index) with the element prepared
        the way the list stores it: machine-word bits for int/float
        (f64 as its bit pattern), a rawstr pointer for str elements,
        pointer bits for tagged blocks and instances."""
        if raw_kind == RAWLIST_S:
            elem = self._coerce(self._convert_node(item_node), RAWSTR)
            return self.current_builder.call(str_fn, [list_ptr, elem[1]])
        elem_kind = RAWLIST_KINDS[raw_kind]
        item_tv = self._convert_node(item_node)
        if elem_kind == I64 and (
            _is_inst(item_tv[0])
            or self._word_value_class(item_tv) is not None
        ):
            # an instance (the pointer, as the word a list of instances
            # stores it) looked up in a list: count / index. The i64
            # coercion is refused for an instance - it read the address
            return self.current_builder.call(bits_fn, [
                list_ptr,
                item_tv[1] if item_tv[0] == I64
                else self.current_builder.ptrtoint(item_tv[1], ir.IntType(64)),
            ])
        elem = self._coerce(item_tv, elem_kind)
        elem_bits = elem[1]
        if elem_kind == F64:
            elem_bits = self.current_builder.bitcast(
                elem[1], ir.IntType(64)
            )
        elif elem_kind == JSON or _is_inst(elem_kind):
            elem_bits = self.current_builder.ptrtoint(
                elem[1], ir.IntType(64)
            )
        return self.current_builder.call(bits_fn, [list_ptr, elem_bits])

    def _call_obj_var(self, func_node, args_node):
        # indirect call through a funcref local: dispatch via the
        # function table (arity from the call site)
        callee_name = func_node[1]
        self._check_name_read(func_node)
        fn_box = self.current_builder.load(self.variables[callee_name])
        arg_boxes = []
        for an in args_node:
            arg_tv = self._convert_node(an)
            # a typed container is boxed into a COPY and nothing can
            # look into the callee here to tell whether it changes it
            self._alias_refuse_value_call(arg_tv, an, callee_name)
            arg_boxes.append(self._box(arg_tv))
        result = self.current_builder.call(
            self._fn_call_dispatch(len(arg_boxes)),
            [fn_box] + arg_boxes,
        )
        return (OBJ, result)

    def _call_container(self, func_node, args_node):
        # constructor call over an iterable: a COPY into a fresh box
        # (Python's constructors copy; returning the same box would
        # alias the source and later mutations would corrupt
        # instructions already built from it)
        b = self.current_builder
        if args_node:
            arg_tv = self._convert_node(args_node[0])
            # a scalar or an instance never iterates: CPython's
            # TypeError here, not the boxed walk's refusal after the
            # fresh box was built (list(5) built an empty list once)
            if arg_tv[0] != OBJ and arg_tv[0] not in RAWLIST_KINDS \
                    and arg_tv[0] not in RAWDICT_KINDS \
                    and arg_tv[0] not in (RAWSTR, RAWCHAR_VIEW, BUF):
                raise TypeError(_at(
                    f"'{self._builtin_arg_name(args_node[0], arg_tv)}' "
                    "object is not iterable"))
            src = self._box(arg_tv)
            if isinstance(src, ir.Constant):
                # the None literal: the generic iteration would read
                # the tag word of a null pointer
                raise TypeError(_at("'NoneType' object is not iterable"))
            is_set_ctor = func_node[1] == "set"
            is_tuple_ctor = func_node[1] == "tuple"
            # a tuple gets its own tag-9 box: it used to be built as a
            # list, so tuple([1, 2]) printed as [1, 2]
            out = (
                b.call(self.create_set, [])
                if is_set_ctor
                else b.call(self.create_tuple, [])
                if is_tuple_ctor
                else b.call(self.create_list, [])
            )
            keys = b.call(self.pyobj_iter_keys, [src])
            idx_ptr = self._entry_alloca(ir.IntType(64), "ctor_i")
            b.store(ir.const_(ir.IntType(64), 0), idx_ptr)
            cond = self.current_function.append_basic_block("ctor_cond")
            body = self.current_function.append_basic_block("ctor_body")
            done = self.current_function.append_basic_block("ctor_done")
            total = b.call(self.list_length, [keys])
            b.branch(cond)
            b.position_at_end(cond)
            cur = b.load(idx_ptr)
            b.cbranch(
                b.icmp_signed("<", cur, total), body, done
            )
            b.position_at_end(body)
            key = b.call(
                self.list_get, [keys, b.call(self.create_int, [cur])]
            )
            if func_node[1] == "dict":
                val = b.call(self.pyobj_subscript, [src, key])
                b.call(self.dict_set, [out, key, val])
            elif is_set_ctor:
                b.call(self.pyobj_set_add, [out, key])
            else:
                # list(...) and tuple(...) alike: a builder filling the
                # box it made (list_append's receiver gate is the
                # method's - lists only)
                b.call(self.pyobj_push, [out, key])
            b.store(b.add(cur, ir.const_(ir.IntType(64), 1)), idx_ptr)
            b.branch(cond)
            b.position_at_end(done)
            return (OBJ, out)
        # no-arg constructors: empty containers (all PyObj; sets
        # keep their tag-8 box)
        if func_node[1] == "dict":
            return self._convert_node(["dict", []])
        if func_node[1] == "set":
            return (OBJ, self.current_builder.call(self.create_set, []))
        if func_node[1] == "tuple":
            return self._convert_node(["tuple", []])
        return self._convert_node(["list", []])
