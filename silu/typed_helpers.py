# Leaf helpers and kind constants for the typed LLVM backend (split out
# of typed_codegen.py): stateless module-level functions over IR nodes and
# kind strings, the kind vocabulary, and the kind -> LLVM type table.
# tools/flatten_codegen.py inlines this file verbatim into the self-hosted
# converter, so everything here must stay in the dual-valid subset.

from typing import Any, Dict, List, Optional, Tuple  # noqa: F401 -
# Dict/List ride the star-export (dual-valid sources use them)

from silu.ir_iface import ir

__all__ = [
    "_dict_loop_names",
    "_target_mentions",
    "_node_rebinds",
    "_body_rebinds",
    "_target_name",
    "_loop_can_break",
    "_is_const_true",
    "_match_always_returns",
    "_definitely_returns",
    "_annotation_text",
    "_source_name",
    "_comp_target_names",
    "_const_int_of",
    "_rawlist_elem_size",
    "_rawdict_call_fn",
    "_extract_i64_const",
    "_targets_parent",
    "_all_name_parts",
    "_all_of_kind",
    "_all_non_obj",
    "_all_str",
    "_non_obj_param_env",
    "_clamp_str_bound",
    "_is_ws_byte",
    "_pred_digit",
    "_pred_alpha",
    "_load_byte",
    "_chr_store",
    "_struct_gep",
    "_rawstr_load_len",
    "_rawstr_load_data",
    "_rawstr_load_cp",
    "I64",
    "F64",
    "I1",
    "OBJ",
    "_type_text",
    "_type_ret",
    "ANNOTATION_KINDS",
    "RAWLIST_I",
    "RAWLIST_F",
    "BUF",
    "RAWSTR",
    "RAWCHAR_VIEW",
    "RAWLIST_S",
    "RAWLIST_KINDS",
    "JSON",
    "JSON_TAG_NULL",
    "JSON_TAG_INT",
    "JSON_TAG_FLOAT",
    "JSON_TAG_BOOL",
    "JSON_TAG_STR",
    "JSON_TAG_LIST",
    "JSON_TAG_DICT",
    "RAWLIST_JSON",
    "RAWDICT_SJ",
    "RAWDICT_SS",
    "RAWDICT_II",
    "RAWDICT_IF",
    "RAWDICT_SI",
    "RAWDICT_SF",
    "RAWDICT_KINDS",
    "RAWDICT_STR_KINDS",
    "INSTANCE",
    "RAW_STORAGE_KINDS",
    "LLVM_KIND_TYPES",
    "_inst_kind",
    "_is_inst",
    "_kind_cls",
    "_kind_llvm_key",
    "_twin_utf8_len",
    "_RANGE_AS_VALUE",
    "_is_range_call",
    "_range_const_span",
    "_range_len",
    "_range_values",
    "_STR_REJECTED_METHODS",
    "_NONE_RESULT_METHODS",
    "_BUILTIN_ARITY",
    "_METHOD_ARITY",
    "_BINOP_SYMBOLS",
    "ir_size",
    "ALWAYSINLINE_MAX_IR_NODES",
    "_arity_error",
    "_arity_span",
    "_check_arity",
    "_fnref_arity",
    "_SCALAR_NAMES",
    "_at",
    "_lines_reset",
    "_line_enter",
    "_line_leave",
    "_lines_close",
    "_REFUSE_LINE",
    "_LINE_DEPTH",
]



def _dict_loop_names(target_node: Any, mode: str) -> Tuple[Any, Any, Any]:
    """Classify a dict for-loop target for `mode` ('keys'/'values'/'items'):
    - ("kv", key_name_or_None, val_name_or_None) for single-name keys/values
      or 2-name items unpacking;
    - ("pair", pair_name, None) for `for pair in d.items():`;
    - ("unpack_mismatch", None, None) for `items()` with tuple len != 2;
    - ("unpack", target_names, None) for `keys()`/`values()` with a tuple
      target."""
    if (
        isinstance(target_node, (list, tuple))
        and len(target_node) >= 2
        and target_node[0] == "tuple_unpack"
    ):
        names = target_node[1]
        if mode == "items":
            if len(names) == 2:
                return "kv", names[0], names[1]
            return "unpack_mismatch", None, None
        return "unpack", names, None
    if (
        isinstance(target_node, (list, tuple))
        and len(target_node) >= 2
        and target_node[0] == "name"
    ):
        name = target_node[1]
    elif isinstance(target_node, str):
        name = target_node
    else:
        raise ValueError(_at("unsupported for-loop target"))
    if mode == "items":
        return "pair", name, None
    if mode == "values":
        return "kv", None, name
    return "kv", name, None


def _target_mentions(target: Any, name: str) -> bool:
    """Does a binding target (a bare name, ["name", n], or a nested
    tuple_unpack of them) rebind `name`?"""
    if isinstance(target, str):
        return target == name
    if not isinstance(target, (list, tuple)):
        return False
    if len(target) >= 2 and target[0] == "name":
        return target[1] == name
    for part in target:
        if _target_mentions(part, name):
            return True
    return False


def _node_rebinds(node: Any, name: str) -> bool:
    if not isinstance(node, (list, tuple)) or not node:
        return False
    head = node[0]
    if head in ("assign", "ann_assign", "tuple_assign", "multi_assign"):
        if _target_mentions(node[1], name):
            return True
    elif head in ("aug_assign", "delete", "for", "with"):
        if _target_mentions(node[1], name):
            return True
    for child in node:
        if _node_rebinds(child, name):
            return True
    return False


def _body_rebinds(stmts: Any, name: str) -> bool:
    """True when anything in a loop body (nested statements included)
    rebinds `name`: plain, annotated, augmented or multiple assignment,
    tuple unpacking, a for/with target, or del. Conservative by design -
    a same-named local inside a nested def counts too. It decides
    whether a loop over the str bound to `name` must walk a snapshot:
    the rebind drops or grows the buffer under the walked pointer."""
    if not isinstance(stmts, (list, tuple)):
        return False
    for stmt in stmts:
        if _node_rebinds(stmt, name):
            return True
    return False


def _target_name(target: Any) -> Optional[str]:
    """The name an assignment, aug-assignment or for target binds: the
    IR spells it as a bare string (module statements, assign) or as a
    name node (aug_assign, for). None for any other target."""
    if isinstance(target, str):
        return target
    if (
        isinstance(target, (list, tuple))
        and len(target) >= 2
        and target[0] == "name"
        and isinstance(target[1], str)
    ):
        return target[1]
    return None


def _loop_can_break(stmts: Any) -> bool:
    """True when a `break` at the loop's own nesting level exists in
    its body - a nested loop's break belongs to that loop."""
    if not isinstance(stmts, (list, tuple)):
        return False
    for stmt in stmts:
        if not isinstance(stmt, (list, tuple)) or not stmt:
            continue
        head = stmt[0]
        if head == "break":
            return True
        if head in ("for", "while"):
            continue
        if head == "match" and len(stmt) >= 3:
            cases = stmt[2] if isinstance(stmt[2], (list, tuple)) else []
            for case in cases:
                if (
                    isinstance(case, (list, tuple))
                    and len(case) >= 4
                    and _loop_can_break(case[3])
                ):
                    return True
        elif head == "if" and len(stmt) >= 4:
            if _loop_can_break(stmt[2]) or _loop_can_break(stmt[3]):
                return True
    return False


def _is_const_true(node: Any) -> bool:
    """`while True:` / `while 1:`: a constant condition that never ends
    the loop."""
    if not isinstance(node, (list, tuple)) or len(node) < 2:
        return False
    if node[0] != "const":
        return False
    value = node[1]
    if value is True:
        return True
    return isinstance(value, int) and not isinstance(value, bool) and value != 0


def _match_always_returns(cases: Any) -> bool:
    """Every case body exits via return/raise, and one case is an
    unguarded wildcard - so no value falls past the match."""
    if not isinstance(cases, (list, tuple)) or not cases:
        return False
    wildcard = False
    for case in cases:
        if not isinstance(case, (list, tuple)) or len(case) < 4:
            return False
        if not _definitely_returns(case[3]):
            return False
        pattern = case[1]
        if (
            isinstance(pattern, (list, tuple))
            and len(pattern) >= 2
            and pattern[0] == "match_as"
            and pattern[1] is None
            and case[2] is None
        ):
            wildcard = True
    return wildcard


def _definitely_returns(stmts: Any) -> bool:
    """True when every path through the statements exits via return or
    raise: the statement itself; an if/else whose arms both do; a
    `while True:` loop no break leaves; a match behind a wildcard whose
    every case does. A function that can fall off the end yields None
    there - which an annotated raw result cannot hold (refused), and
    which keeps an unannotated one on the dynamic return ABI."""
    if not isinstance(stmts, (list, tuple)):
        return False
    for stmt in stmts:
        if not isinstance(stmt, (list, tuple)) or not stmt:
            continue
        head = stmt[0]
        if head in ("return", "raise"):
            return True
        if head == "if" and len(stmt) >= 4 and stmt[3]:
            if _definitely_returns(stmt[2]) and _definitely_returns(stmt[3]):
                return True
        elif head == "while" and len(stmt) >= 3:
            if _is_const_true(stmt[1]) and not _loop_can_break(stmt[2]):
                return True
        elif head == "match" and len(stmt) >= 3:
            if _match_always_returns(stmt[2]):
                return True
    return False


def _source_name(name: Any) -> str:
    """A function's source-level name for messages: the entry point is
    the user's `main`, and a method is tabled as Class__method. (No str
    methods here: `name` is a dynamic value in the .si twin, where
    they are not supported.)"""
    if name == "__silu_user_main":
        return "main"
    i = 1
    while i + 2 < len(name):
        if name[i:i + 2] == "__":
            return name[:i] + "." + name[i + 2:]
        i += 1
    return name


def _annotation_text(node: Any) -> str:
    """Source spelling of an annotation node: int, list[int],
    dict[str, int] (refusal messages)."""
    if not isinstance(node, (list, tuple)) or len(node) < 2:
        return "?"
    if node[0] == "name" and isinstance(node[1], str):
        return node[1]
    if node[0] == "subscript" and len(node) >= 3:
        inner = node[2]
        if isinstance(inner, (list, tuple)) and len(inner) >= 2 and inner[0] == "tuple":
            parts = inner[1]
        else:
            parts = (inner,)
        texts = []
        for part in parts:
            texts.append(_annotation_text(part))
        return _annotation_text(node[1]) + "[" + ", ".join(texts) + "]"
    return "?"


def _comp_target_names(generators: Any) -> list:
    """The names a comprehension's generators bind (a plain name or a
    tuple of names per generator), each once, in order."""
    names = []
    for gen in generators:
        if not isinstance(gen, (list, tuple)) or not gen:
            continue
        target = gen[0]
        if not isinstance(target, (list, tuple)) or not target:
            continue
        parts = target[1] if target[0] == "tuple" else (target,)
        for part in parts:
            if (
                isinstance(part, (list, tuple))
                and len(part) >= 2
                and part[0] == "name"
                and part[1] not in names
            ):
                names.append(part[1])
    return names


def _const_int_of(node: Any) -> Optional[int]:
    """Compile-time int for ('const', n) and unary minus thereof."""
    if (
        isinstance(node, list)
        and len(node) >= 2
        and node[0] == "const"
        and isinstance(node[1], int)
        and not isinstance(node[1], bool)
    ):
        return node[1]
    if (
        isinstance(node, list)
        and len(node) == 2
        and node[0] == "-"
        and isinstance(node[1], list)
        and len(node[1]) >= 2
        and node[1][0] == "const"
        and isinstance(node[1][1], int)
        and not isinstance(node[1][1], bool)
    ):
        return -node[1][1]
    return None


# range(...) OUTSIDE a for header. The old handler "degraded to the
# dynamic view" - it handed back the STOP VALUE as a boxed int - so
# len(range(10)) answered 0, list(range(3)) built [] and any other use
# silently meant something else. Two value forms are exact (folded from
# literal arguments, see _range_const_span); everything else is this.
_RANGE_AS_VALUE = (
    "range(...) as a value is only supported with literal arguments, as "
    "len(range(...)) or list(range(...)); use range(...) as the iterable "
    "of a for loop"
)


def _is_range_call(node: Any) -> bool:
    return (
        isinstance(node, list)
        and len(node) >= 3
        and node[0] == "call"
        and isinstance(node[1], list)
        and len(node[1]) >= 2
        and node[1][0] == "name"
        and node[1][1] == "range"
    )


def _range_const_span(call_node: Any):
    """[start, stop, step] of a range(...) call whose arguments are all
    compile-time ints, else None. Arity and step errors raise exactly as
    the for-loop form does."""
    args = call_node[2] if len(call_node) > 2 else []
    vals = []
    for a in args:
        v = _const_int_of(a)
        if v is None:
            return None
        vals.append(v)
    start = 0
    stop = 0
    step = 1
    if len(vals) == 1:
        stop = vals[0]
    elif len(vals) == 2:
        start = vals[0]
        stop = vals[1]
    elif len(vals) == 3:
        start = vals[0]
        stop = vals[1]
        step = vals[2]
    else:
        raise NotImplementedError(_at(
            "range() takes 1 to 3 arguments, got " + str(len(vals))))
    if step == 0:
        raise ValueError(_at("range() arg 3 must not be zero"))
    return [start, stop, step]


def _range_len(start: int, stop: int, step: int) -> int:
    # number of values the span yields; ceil division per sign
    diff = stop - start
    if step > 0:
        n = (diff + step - 1) // step
    else:
        n = (diff + step + 1) // step
    if n < 0:
        n = 0
    return n


def _range_values(start: int, stop: int, step: int) -> list:
    out = []
    v = start
    if step > 0:
        while v < stop:
            out.append(v)
            v += step
    else:
        while v > stop:
            out.append(v)
            v += step
    return out


# ---------------------------------------------------------------- call arity
# Every builtin call passes ONE gate before anything is emitted: its
# argument count must lie in the table's span for the name (_check_arity).
# Before the tables existed each emitter read whichever arguments it
# happened to use: `d.get()` padded its key with None and printed None,
# `xs.append(2, 3)` and `"-".join(["x"], ["y"])` dropped the extra
# argument without evaluating it, `xs.insert(0)` inserted None,
# `"abc".find()` reached str_find with a null needle (SIGSEGV),
# `read_file()` printed None and len(1, 2) printed 0. A count outside
# the span is a compile-time TypeError in CPython's own wording.
#
# Builtins: name -> (least, most) positional arguments, i.e. what the
# compiled planes implement. Supported builtins only: an arity error for
# an unknown builtin would wrongly suggest it works.
_BUILTIN_ARITY = {
    "len": (1, 1), "chr": (1, 1), "ord": (1, 1), "repr": (1, 1),
    "input": (0, 0), "read_stdin": (0, 0), "isinstance": (2, 2),
    "file_exists": (1, 1), "read_file": (1, 1), "strbuf": (0, 1),
    "int": (1, 2), "bool": (1, 1), "float": (1, 1), "str": (0, 1),
    "list": (0, 1), "tuple": (0, 1), "set": (0, 1), "dict": (0, 1),
    "sum": (1, 2), "sorted": (1, 1), "all": (1, 1), "zip": (2, 2),
    "json_tag": (1, 1), "json_free": (1, 1), "json_int": (1, 1),
    "json_float": (1, 1), "json_bool": (1, 1), "json_str": (1, 1),
    "json_list": (1, 1), "json_dict": (1, 1),
}

# Builtin METHODS, by name: the boxed dispatch has no receiver type to
# key on. name -> (least, most, owner) positional arguments as the
# compiled planes implement them. Where receiver kinds disagree the span
# is the union (`pop`: a list takes 0..1, a dict 1..2) and the run-time
# dispatch refuses what the receiver actually cannot take. A form inside
# the span that a receiver kind does not serve is still refused by the
# arm that would serve it ("method 'pop' is not supported on ...").
# The owner is the type CPython names in the message when exactly one
# type owns the name ("list.append() takes exactly one argument (2
# given)", "set.add()", "dict.keys()", and "str.join()"); "" for a name
# several types share (pop, clear, count, index, copy, update, get,
# setdefault, insert) and for the str methods CPython words bare
# (find(), startswith()).
_METHOD_ARITY = {
    "append": (1, 1, "list"), "reverse": (0, 0, "list"),
    "insert": (2, 2, ""),
    "count": (1, 1, ""), "index": (1, 3, ""), "pop": (0, 2, ""),
    "clear": (0, 0, ""), "copy": (0, 0, ""), "len": (0, 0, ""),
    "get": (1, 2, ""), "setdefault": (1, 2, ""), "update": (0, 1, ""),
    "keys": (0, 0, "dict"), "values": (0, 0, "dict"),
    "items": (0, 0, "dict"),
    "__getitem__": (1, 1, ""), "__setitem__": (2, 2, ""),
    "__delitem__": (1, 1, ""),
    "find": (1, 3, ""), "rfind": (1, 3, ""), "startswith": (1, 3, ""),
    "endswith": (1, 3, ""), "split": (0, 1, ""), "strip": (0, 0, ""),
    "replace": (2, 2, ""), "join": (1, 1, "str"),
    "upper": (0, 0, ""), "lower": (0, 0, ""), "isdigit": (0, 0, ""),
    "isalpha": (0, 0, ""), "isspace": (0, 0, ""),
    "add": (1, 1, "set"), "discard": (1, 1, "set"),
    "remove": (1, 1, "set"),
    "push": (1, 1, ""), "to_str": (0, 0, ""),
}

def _arity_error(name: str, least: int, most: int, given: int) -> str:
    """CPython's wording for a violated argument count. `name` is the
    callee as CPython prints it: "len", "list.append", "find"."""
    label = name + "()"
    if least == most:
        if least == 0:
            return f"{label} takes no arguments ({given} given)"
        if least == 1:
            return f"{label} takes exactly one argument ({given} given)"
        return f"{label} takes exactly {least} arguments ({given} given)"
    if given < least:
        plural = "" if least == 1 else "s"
        return (f"{label} takes at least {least} argument{plural} "
                f"({given} given)")
    plural = "" if most == 1 else "s"
    return (f"{label} takes at most {most} argument{plural} "
            f"({given} given)")


def _arity_span(table: dict, name: str):
    """(least, most, label) for `name` in an arity table, or None. The
    label is the callee as CPython prints it: "list.append" when the
    entry names the owning type, else the bare name."""
    span = table.get(name)
    if span is None:
        return None
    if len(span) == 3 and span[2] != "":
        return span[0], span[1], span[2] + "." + name
    return span[0], span[1], name


def _check_arity(table: dict, name: str, given: int) -> None:
    """The one gate for a call's argument count: raises TypeError,
    worded like CPython, when `given` lies outside the span `table`
    holds for `name`. A name the table does not list is not checked
    here (the emitter that serves it refuses what it cannot do)."""
    span = _arity_span(table, name)
    if span is not None and not (span[0] <= given <= span[1]):
        raise TypeError(_at(_arity_error(span[2], span[0], span[1], given)))


def _fnref_arity(target_args) -> int:
    """How many arguments a call through a function value passes to the
    target: a method's raw self (an i8* first argument) rides in the
    funcref box, never in the call. _type_text, not str(): the twin's
    Type str() is its repr in the Silu plane, so self-first methods
    would never match and every dispatch arity would shift by 1."""
    if len(target_args) > 0 and _type_text(target_args[0].type) == "i8*":
        return len(target_args) - 1
    return len(target_args)


# The boxed method map dispatches BY NAME ONLY. These are its container
# operations (list / dict / set): a STRING receiver that the typed rawstr
# arms did not handle must never reach them - `count` on a str went to
# list_count, which read the string box as a list and segfaulted.
# Boxed methods that mutate and answer None in Python. The boxed
# dispatch must hand back the None box for them, not the call's result:
# clear() is void (a stored void was invalid IR), append() answered the
# list itself, and so did reverse() and insert() (`print(xs.reverse())`
# printed the reversed list). Decided BY NAME, never by a column of the
# method map: startswith/endswith answer a raw i1 that gets boxed
# afterwards, so "no result" read off the shim turned those into None
# and took the converter's own _is_inst (a startswith) down.
_NONE_RESULT_METHODS = (
    "clear", "add", "discard", "update", "append", "reverse", "insert",
    "__setitem__", "__delitem__",
)

_STR_REJECTED_METHODS = (
    "append", "reverse", "insert", "add", "discard", "items", "keys",
    "values", "update", "setdefault", "copy", "clear", "get", "pop",
    "index", "__getitem__", "__setitem__", "__delitem__",
)

# the internal pyobj_<name> of every numeric/bitwise/shift builder
# (pyobj_runtime._create_numeric_binary_function) and the operator
# symbol CPython prints in the mismatch TypeError
_BINOP_SYMBOLS = {
    "sub": "-", "mul": "*", "truediv": "/", "floordiv": "//", "mod": "%",
    "bitor": "|", "bitand": "&", "bitxor": "^", "shl": "<<", "shr": ">>",
}


def _rawlist_elem_size(kind: str) -> int:
    return 8  # both i64 and double elements are 8 bytes


def _rawdict_call_fn(kind: str, int_fn: Any, str_fn: Any):
    return str_fn if kind in RAWDICT_STR_KINDS else int_fn


def _extract_i64_const(value: Any) -> Optional[int]:
    # NOT `isinstance(value.type, ir.IntType)`: the text layer's
    # IntType is a factory function, not a class, so that check raised
    # TypeError under SILU_LLVM_IR=text and took every `**` and every
    # `s * n` down with it. Both layers cache their type objects, so
    # the i64 type compares equal to itself (no getattr either: this
    # helper is compiled into the self-hosted converter).
    if isinstance(value, ir.Constant) and value.type == ir.IntType(64):
        return int(value.constant)
    return None


def _targets_parent(target_node, parent_names) -> bool:
    if isinstance(target_node, str):
        return target_node in parent_names
    if (
        isinstance(target_node, (list, tuple))
        and len(target_node) >= 2
        and target_node[0] == "name"
        and isinstance(target_node[1], str)
    ):
        return target_node[1] in parent_names
    if (
        isinstance(target_node, (list, tuple))
        and len(target_node) >= 3
        and target_node[0] == "subscript"
        and isinstance(target_node[1], (list, tuple))
        and len(target_node[1]) >= 2
        and target_node[1][0] == "name"
    ):
        return target_node[1][1] in parent_names
    return False


def _all_name_parts(parts) -> bool:
    for part in parts:
        if not (
            isinstance(part, list) and len(part) >= 2 and part[0] == "name"
        ):
            return False
    return True


def _all_of_kind(kinds, want) -> bool:
    for k in kinds:
        if k != want:
            return False
    return True


def _all_non_obj(kinds) -> bool:
    for k in kinds:
        if k == OBJ:
            return False
    return True


def _all_str(names) -> bool:
    for name in names:
        if not isinstance(name, str):
            return False
    return True


def _non_obj_param_env(params, param_kinds, keep_obj):
    env = {}
    for name, kind in zip(params, param_kinds):
        if keep_obj or kind != OBJ:
            env[name] = kind
    return env


def _clamp_str_bound(b, bound, s_cp):
    """Python slice-index clamp: negatives count from s_cp."""
    i64 = ir.IntType(64)
    zero64 = ir.const_(i64, 0)
    adjusted = b.select(
        b.icmp_signed("<", bound, zero64), b.add(bound, s_cp), bound
    )
    floored = b.select(
        b.icmp_signed("<", adjusted, zero64), zero64, adjusted
    )
    return b.select(b.icmp_signed(">", floored, s_cp), s_cp, floored)


def _is_ws_byte(b, byte):
    """ASCII whitespace: space, \\t \\n \\v \\f \\r. UTF-8
    continuation/lead bytes (>= 0x80) are never whitespace."""
    b8 = ir.IntType(8)
    return b.or_(
        b.icmp_signed("==", byte, ir.const_(b8, 32)),
        b.and_(
            b.icmp_signed(">=", byte, ir.const_(b8, 9)),
            b.icmp_signed("<=", byte, ir.const_(b8, 13)),
        ),
    )


def _pred_digit(b, byte):
    b8 = ir.IntType(8)
    return b.and_(
        b.icmp_signed(">=", byte, ir.const_(b8, 0x30)),
        b.icmp_signed("<=", byte, ir.const_(b8, 0x39)),
    )


def _pred_alpha(b, byte):
    b8 = ir.IntType(8)
    lowered = b.or_(byte, ir.const_(b8, 0x20))
    ascii_alpha = b.and_(
        b.icmp_signed(">=", lowered, ir.const_(b8, 0x61)),
        b.icmp_signed("<=", lowered, ir.const_(b8, 0x7A)),
    )
    # i8 is signed: test the high bit, not >= 0x80 (which is -128)
    non_ascii = b.icmp_signed(
        "!=", b.and_(byte, ir.const_(b8, 0x80)), ir.const_(b8, 0)
    )
    return b.or_(ascii_alpha, non_ascii)


def _load_byte(builder, data, offset):
    i64 = ir.IntType(64)
    return builder.zext(
        builder.load(builder.gep(data, [ir.const_(i64, offset)])),
        i64,
    )


def _chr_store(builder, chr_buf, offset, value):
    b8 = ir.IntType(8)
    i32 = ir.IntType(32)
    builder.store(
        builder.trunc(value, b8),
        builder.gep(chr_buf, [ir.const_(i32, offset)]),
    )


def _struct_gep(builder, struct_ptr, index):
    """builder.gep(struct_ptr, [0, index]) - field address in a struct."""
    return builder.gep(
        struct_ptr,
        [
            ir.const_(ir.IntType(32), 0),
            ir.const_(ir.IntType(32), index),
        ],
    )


def _rawstr_load_len(b, struct_ptr):
    return b.load(_struct_gep(b, struct_ptr, 0))


def _rawstr_load_data(b, struct_ptr):
    return b.load(_struct_gep(b, struct_ptr, 2))


def _rawstr_load_cp(b, struct_ptr):
    return b.load(_struct_gep(b, struct_ptr, 3))


I64 = "i64"
F64 = "f64"
I1 = "i1"
OBJ = "obj"

def _type_text(t):
    txt = getattr(t, "text", None)
    if txt is not None:
        return txt
    return str(t)


def _type_ret(ftype):
    return getattr(ftype, "return_type", None)


# a function body larger than this (in IR nodes, see ir_size) gets no
# always-inline hint; the Rust oracle carries the same number
ALWAYSINLINE_MAX_IR_NODES = 200


def ir_size(node):
    """Number of IR nodes in a subtree: every list or tuple node.

    The size of a function before codegen. The converter marks every
    typed function `alwaysinline`; for a body made of many small
    helpers that call each other that is exponential - the always-
    inliner copies each callee into every caller, including into the
    copies - so past ALWAYSINLINE_MAX_IR_NODES the function stays
    `internal` and LLVM's regular inliner decides. (The C backend's
    rewrite: 9,000 lines of IR became 115,000 after always-inline and
    clang -O2 took 137 s instead of 6.)
    """
    if not isinstance(node, list) and not isinstance(node, tuple):
        return 0
    n = 1
    for child in node:
        n += ir_size(child)
    return n


ANNOTATION_KINDS = {"int": I64, "float": F64, "bool": I1}
RAWLIST_I = "rawlist_i64"  # list[int]: Vec<i64>-style raw element array
RAWLIST_F = "rawlist_f64"  # list[float]
RAWSTR = "rawstr"  # str: {len, cap, data} with exclusive slot ownership
# strbuf: the SAME rawstr header, but a REFERENCE-semantics mutable
# buffer (assignment/passing share the pointer, no copies); push()
# appends in place anywhere - the explicit contract the local
# `x = x + t` in-place window only approximates (see
# reference/P1_STRING_RESEARCH.md)
BUF = "strbuf"

# CPython's name for the type behind a scalar kind (a str or instance
# kind answers through _kind_cls)
_SCALAR_NAMES = {I64: "int", F64: "float", I1: "bool"}
# transient: a borrowed {i8* data, i64 seq} window into a parent
# rawstr (SSA struct value, no allocation). Lives inside one
# expression; any consumer needing an owned string coerces to
# RAWSTR (a copy).
RAWCHAR_VIEW = "rawchar_view"
RAWLIST_S = "rawlist_str"  # list[str]: slots own a copy of each element
JSON = "json"  # built-in sum type: one 16-byte {i32 tag, i64 payload}
# block (RFC docs/rfc_sum_types.md). Tag table (fixed, built-in):
# 0=null 1=int 2=float 3=bool 4=str 5=list 6=dict
JSON_TAG_NULL = 0
JSON_TAG_INT = 1
JSON_TAG_FLOAT = 2
JSON_TAG_BOOL = 3
JSON_TAG_STR = 4
JSON_TAG_LIST = 5
JSON_TAG_DICT = 6
RAWLIST_JSON = "rawlist_json"  # list[Json]: slots own the blocks
RAWLIST_KINDS = {
    RAWLIST_I: I64,
    RAWLIST_F: F64,
    RAWLIST_S: RAWSTR,
    RAWLIST_JSON: JSON,
}
RAWDICT_II = "rawdict_ii"  # dict[int, int]: machine-word open addressing
RAWDICT_IF = "rawdict_if"  # dict[int, float] (values as f64 bit patterns)
RAWDICT_SI = "rawdict_si"  # dict[str, int]: same table, rawstr keys
RAWDICT_SF = "rawdict_sf"  # dict[str, float]
RAWDICT_SJ = "rawdict_sj"  # dict[str, Json]: str keys, tagged values
RAWDICT_SS = "rawdict_ss"  # dict[str, str]: str keys, rawstr-pointer values
RAWDICT_KINDS = {
    RAWDICT_II: I64,
    RAWDICT_IF: F64,
    RAWDICT_SI: I64,
    RAWDICT_SF: F64,
    RAWDICT_SJ: JSON,
    RAWDICT_SS: RAWSTR,
}  # kind -> value kind
RAWDICT_STR_KINDS = (RAWDICT_SI, RAWDICT_SF, RAWDICT_SJ, RAWDICT_SS)  # kinds with rawstr keys
# class instance: an opaque heap block of 8-byte field slots (the
# class name lives in the compile-time _var_class side table, never
# in the object itself - Rust struct layout, no vtable, no header)
INSTANCE = "instance"
RAW_STORAGE_KINDS = {}
for _k in RAWLIST_KINDS:
    RAW_STORAGE_KINDS[_k] = RAWLIST_KINDS[_k]
for _k in RAWDICT_KINDS:
    RAW_STORAGE_KINDS[_k] = RAWDICT_KINDS[_k]
RAW_STORAGE_KINDS[RAWSTR] = RAWSTR
RAW_STORAGE_KINDS[INSTANCE] = INSTANCE
RAW_STORAGE_KINDS[JSON] = JSON  # tagged block pointer, null-initialized
RAW_STORAGE_KINDS[RAWDICT_SJ] = RAWDICT_SJ
RAW_STORAGE_KINDS[RAWDICT_SS] = RAWDICT_SS
RAW_STORAGE_KINDS[BUF] = BUF  # i8* slot like rawstr
LLVM_KIND_TYPES = {
    I64: ir.IntType(64),
    F64: ir.DoubleType(),
    I1: ir.IntType(1),
    RAWSTR: ir.PointerType(ir.IntType(8)),  # rawstr passes as i8* in ABIs
    BUF: ir.PointerType(ir.IntType(8)),  # strbuf: same header, shared ref
    RAWLIST_I: ir.PointerType(ir.IntType(8)),
    RAWLIST_F: ir.PointerType(ir.IntType(8)),
    RAWLIST_S: ir.PointerType(ir.IntType(8)),
    RAWLIST_JSON: ir.PointerType(ir.IntType(8)),
    JSON: ir.PointerType(ir.IntType(8)),  # tagged block pointer
    RAWDICT_SJ: ir.PointerType(ir.IntType(8)),
    RAWDICT_II: ir.PointerType(ir.IntType(8)),
    RAWDICT_IF: ir.PointerType(ir.IntType(8)),
    RAWDICT_SI: ir.PointerType(ir.IntType(8)),
    RAWDICT_SF: ir.PointerType(ir.IntType(8)),
    RAWDICT_SS: ir.PointerType(ir.IntType(8)),  # dict[str, str] as a param
    INSTANCE: ir.PointerType(ir.IntType(8)),
}


def _inst_kind(cls):
    """INSTANCE kind carrying its class. Box dispatch reads the cid
    from the kind, so class identity survives the value's whole
    compile-time lifetime - loads, call results and parameters - not
    just the construction site."""
    return INSTANCE + ":" + cls


def _is_inst(kind) -> bool:
    if not isinstance(kind, str):
        return False
    return kind == INSTANCE or kind.startswith(INSTANCE + ":")


def _kind_cls(kind):
    """The class of an instance kind, None for plain/other kinds."""
    if isinstance(kind, str) and kind.startswith(INSTANCE + ":"):
        return kind[len(INSTANCE) + 1:]
    return None


def _kind_llvm_key(kind):
    """LLVM_KIND_TYPES key for a possibly classed instance kind."""
    return INSTANCE if _is_inst(kind) else kind



def _twin_utf8_len(s):
    """UTF-8 byte length, computed in the dual-valid subset (no str
    .encode, no twin-module attribute): 1 byte for ASCII, the UTF-8
    leading-byte ranges give 2/3/4 otherwise - the same table the
    twin's utf8_len uses."""
    n = 0
    for ch in s:
        o = ord(ch)
        if o < 0x80:
            n += 1
        elif o < 0x800:
            n += 2
        elif o < 0x10000:
            n += 3
        else:
            n += 4
    return n


# ---- the source line of the statement being converted -------------------
# A refusal raised while a statement is converted names its line: every
# raise in the converter goes through _at, and
# TypedCodegen._convert_statement_scoped - the one funnel a statement
# goes through - keeps the line in _REFUSE_LINE. Outside statement
# conversion (a pass over the whole module, before or after the
# statements) it is 0: a refusal names no line rather than a stale one.
#
# IR marks a statement with a `line` node in front of it. The funnel
# sees both as statements: a marker announces "the next statement
# converted at this depth is mine" and remembers the line around it
# (_LINE_ENCLOSING); when that statement is done, the line around it is
# back in effect - so a later statement of the same enclosing one is
# not reported at the inner line, and a top-level statement leaves 0.
# A marker whose statement is not converted at that depth (a nested
# def, skipped in the pass that collects them) leaves the flag
# standing; the next marker of the same list finds it and keeps the
# line around, which is the same. The tables end where the statement
# being converted ends: nothing deeper is in effect, and a longer table
# would cost every later statement a walk over its length.
_REFUSE_LINE: list[int] = [0]
_LINE_DEPTH: list[int] = [0]
_LINE_ENCLOSING: list[int] = [0]
_LINE_MARKED: list[int] = [0]


def _at(msg: str) -> str:
    """A refusal's message, with the line of the statement being
    converted when there is one."""
    if _REFUSE_LINE[0] > 0:
        return msg + " (line " + str(_REFUSE_LINE[0]) + ")"
    return msg


def _lines_reset() -> None:
    """A conversion starts: no statement is being converted."""
    _REFUSE_LINE[0] = 0
    _LINE_DEPTH[0] = 0
    while len(_LINE_ENCLOSING) > 1:
        _LINE_ENCLOSING.pop()
        _LINE_MARKED.pop()
    _LINE_ENCLOSING[0] = 0
    _LINE_MARKED[0] = 0


def _line_enter(stmt: Any) -> int:
    """A statement enters conversion. The depth whose line the caller
    puts back when the statement is done, or -1 when it changes nothing
    (a marker, or a statement no marker announced)."""
    depth: int = _LINE_DEPTH[0]
    _LINE_DEPTH[0] = depth + 1
    while len(_LINE_ENCLOSING) <= depth:
        _LINE_ENCLOSING.append(0)
        _LINE_MARKED.append(0)
    if isinstance(stmt, (list, tuple)) and len(stmt) >= 1 and stmt[0] == "line":
        if _LINE_MARKED[depth] == 0:
            _LINE_ENCLOSING[depth] = _REFUSE_LINE[0]
        _LINE_MARKED[depth] = 1
        return -1
    if _LINE_MARKED[depth] == 0:
        return -1
    _LINE_MARKED[depth] = 0
    return depth


def _line_leave(depth: int) -> None:
    """The statement _line_enter answered `depth` for is done: the line
    around it is back in effect, and nothing of it is in effect one
    level deeper."""
    _LINE_DEPTH[0] = depth
    _REFUSE_LINE[0] = _LINE_ENCLOSING[depth]
    _lines_close(depth)


def _lines_close(depth: int) -> None:
    """No statement is being converted deeper than `depth`: the tables
    end there. A flag left deeper belongs to a block that is over (the
    marker of a nested def the collecting pass skips); kept, it would
    be taken for the next statement converted at that depth, which
    would then put back a line that is no longer around."""
    while len(_LINE_MARKED) > depth + 1:
        _LINE_MARKED.pop()
        _LINE_ENCLOSING.pop()
