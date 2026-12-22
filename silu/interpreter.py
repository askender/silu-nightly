"""
Silu Interpreter Module

Simplified interpreter that extends BaseASTProcessor for direct execution of Silu programs.
"""

import ast
import operator
import os
import sys
import threading
from typing import Any, Dict, List, Optional, Tuple

from .ast_processor import BaseASTProcessor
from .importer import _repeated_keyword


class ReturnException(Exception):
    """Exception used to handle return statements in functions."""

    def __init__(self, value):
        self.value = value


class BreakException(Exception):
    """Exception used to handle break statements in loops."""

    pass


class ContinueException(Exception):
    """Exception used to handle continue statements in loops."""

    pass


def _bind_call_arguments(name: str, params: List[str], args: tuple,
                         kwargs: dict) -> dict:
    """Bind a call's arguments to parameter names: positionally, then
    keywords by name, every parameter required. Shared by functions and
    lambdas, and the same contract the compiled plane implements: a
    wrong arity used to leave parameters unbound (too few: NameError
    far from the call) or to be ignored (too many), and a keyword
    argument was rejected outright."""
    label = name or "Lambda"
    if len(args) > len(params):
        raise TypeError(
            f"{label}() takes {len(params)} arguments "
            f"but {len(args)} were given"
        )
    bound = {}
    for param, value in zip(params, args):
        bound[param] = value
    for key, val in kwargs.items():
        if key not in params:
            raise TypeError(
                f"{label}() got an unexpected keyword argument '{key}'"
            )
        if key in bound:
            raise TypeError(
                f"{label}() got multiple values for argument '{key}'"
            )
        bound[key] = val
    missing = [p for p in params if p not in bound]
    if missing:
        raise TypeError(
            f"{label}() missing {len(missing)} required "
            "argument(s): " + ", ".join(missing)
        )
    return bound


# Silu frames on the interpreters' stacks. The limit is CPython's
# default: 1,000 frames, the module's own frame counted, and the call
# that would be the 1,001st is refused with CPython's error - where
# CPython refuses, on a function that recurses one frame per call.
# The interpreter used to inherit Python's limit instead: a Silu call
# is about seven Python frames, so a recursive function stopped near
# 140 calls. The CLI now runs the planes with room for their own
# recursion (cli.main), and a Silu program's recursion is bounded here.
# The IR interpreter works with the same number.
SILU_RECURSION_LIMIT = 1000
# the frames of each thread running an interpreter (Python's own limit
# is the thread's too); depth 1 is the module's own frame
_frames = threading.local()


def _enter_call() -> None:
    """A Silu function is called: the next frame, or CPython's error
    when the stack is full. _leave_call when its body is done."""
    depth = getattr(_frames, "depth", 1)
    if depth >= SILU_RECURSION_LIMIT:
        raise RecursionError("maximum recursion depth exceeded")
    _frames.depth = depth + 1


def _leave_call() -> None:
    _frames.depth -= 1


class LambdaFunction:
    """Represents a lambda function."""

    def __init__(self, params: List[str], body_node: ast.AST, env: "Environment"):
        self.params = params
        self.body_node = body_node
        self.env = env

    def __call__(self, *args, **kwargs):
        _enter_call()
        try:
            bound = _bind_call_arguments("", self.params, args, kwargs)

            # Create lambda environment with parameter bindings
            lambda_env = Environment(parent=self.env)
            for param in self.params:
                lambda_env.set(param, bound[param])

            # Evaluate lambda body
            interpreter = SiluInterpreter(env=lambda_env)
            return interpreter.visit(self.body_node)
        finally:
            _leave_call()


class Function:
    """Represents a user-defined function."""
    def __init__(
        self, name: str, args: List[str], body: List[ast.stmt], env: "Environment"
    ):
        self.name = name
        self.args = args
        self.body = body
        self.env = env
        self.bound_names = _scope_bound_names(body)

    def __call__(self, *args, **kwargs):
        _enter_call()
        try:
            # Create function environment with argument bindings
            bound = _bind_call_arguments(self.name, self.args, args, kwargs)
            func_env = Environment(parent=self.env, local_names=self.bound_names)
            for name in self.args:
                func_env.set(name, bound[name])

            # Execute function body
            interpreter = SiluInterpreter(env=func_env)
            try:
                for stmt in self.body:
                    interpreter.visit(stmt)
            except ReturnException as ret:
                return ret.value
            return None
        finally:
            _leave_call()


def _coerce_field_value(annotation: Any, value: Any) -> Any:
    """Coerce a value to a class field's annotated type (user contract).

    Mirrors IRInterpreter._coerce_for_annotation: int rejects float (no
    silent truncation), int coerces to float, str requires str; container
    annotations (list[...], dict[...]) pass through unchecked.

    None passes every annotation but str: a str slot is never None (the
    converters refuse the literal at compile time and panic at run time,
    with the same words)."""
    if not isinstance(annotation, str):
        return value
    base = annotation.split("[", 1)[0].strip()
    if value is None:
        if base in ("str", "char*"):
            raise TypeError("None cannot be used as str")
        return value
    if base == "int":
        if isinstance(value, float):
            raise TypeError(
                f"field annotated 'int' received float value {value!r}"
            )
        try:
            return int(float(value)) if isinstance(value, str) else int(value)
        except (ValueError, TypeError):
            raise TypeError(f"field annotated 'int' received value {value!r}")
    if base in ("float", "double"):
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return float(value)
        raise TypeError(f"field annotated 'float' received value {value!r}")
    if base == "bool":
        return bool(value)
    if base in ("str", "char*"):
        if isinstance(value, str):
            return value
        raise TypeError(f"field annotated 'str' received value {value!r}")
    return value


class SiluClass:
    """A Silu class: dataclass semantics (the Rust struct + impl analog).

    Calling it constructs an instance: positional arguments bind fields in
    declaration order, keywords bind by name, defaults fill the rest."""

    def __init__(self, name: str, fields: list, methods: dict):
        self.name = name
        # [(field_name, annotation, has_default, default_value)]
        self.fields = fields
        self.methods = methods  # {method_name: Function}

    def __call__(self, *args, **kwargs):
        if len(args) > len(self.fields):
            raise TypeError(
                f"{self.name}() takes at most {len(self.fields)} arguments "
                f"but {len(args)} given"
            )
        values = {}
        for (fname, ann, _, _), arg in zip(self.fields, args):
            values[fname] = _coerce_field_value(ann, arg)
        field_names = {f[0] for f in self.fields}
        for key, val in kwargs.items():
            if key not in field_names:
                raise TypeError(
                    f"{self.name}() got an unexpected keyword argument '{key}'"
                )
            if key in values:
                raise TypeError(
                    f"{self.name}() got multiple values for argument '{key}'"
                )
            ann = next(f[1] for f in self.fields if f[0] == key)
            values[key] = _coerce_field_value(ann, val)
        for fname, ann, has_default, default in self.fields:
            if fname not in values:
                if not has_default:
                    raise TypeError(
                        f"{self.name}() missing required argument: '{fname}'"
                    )
                # container defaults are fresh per instance (no shared-
                # mutable-default gotcha; matches the compiled side)
                if isinstance(default, (list, dict)):
                    default = type(default)(default)
                values[fname] = _coerce_field_value(ann, default)
        return SiluInstance(
            self, {f[0]: values[f[0]] for f in self.fields}
        )


class SiluInstance:
    """A class instance: the class reference plus its field values."""

    def __init__(self, cls: SiluClass, values: dict):
        self.__silu_class__ = cls
        self.__silu_fields__ = values

    def __repr__(self):
        fields = ", ".join(
            f"{k}={v!r}" for k, v in self.__silu_fields__.items()
        )
        return f"{self.__silu_class__.name}({fields})"


class SiluEnum:
    """A Silu enum namespace: members are plain ints (Rust bare-
    discriminant enum), accessed as attributes (`Color.RED`)."""

    __slots__ = ("__silu_name__", "__silu_members__")

    def __init__(self, name: str, members: Dict[str, int]):
        self.__silu_name__ = name
        self.__silu_members__ = members

    def __getattr__(self, attr: str) -> Any:
        if attr in self.__silu_members__:
            return self.__silu_members__[attr]
        raise AttributeError(
            f"'{self.__silu_name__}' object has no attribute '{attr}'"
        )

    def __repr__(self) -> str:
        return f"<enum '{self.__silu_name__}'>"


def _scope_bound_names(body) -> frozenset:
    """Names a function body binds anywhere in its own scope: assignment,
    aug/ann assignment, for/with targets, del, nested def/class names,
    imports, except/match captures. Nested scopes (def, lambda, class)
    and comprehension generators bind their own names and are not
    entered. This is Python's compile-time local table."""
    names = set()

    def walk(node):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                             ast.Lambda, ast.ClassDef)):
            if not isinstance(node, ast.Lambda):
                names.add(node.name)
            return
        if isinstance(node, ast.comprehension):
            return
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            names.add(node.id)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                names.add((alias.asname or alias.name).split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                names.add(alias.asname or alias.name)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            names.add(node.name)
        elif isinstance(node, (ast.MatchAs, ast.MatchStar)):
            if node.name:
                names.add(node.name)
        for child in ast.iter_child_nodes(node):
            walk(child)

    for stmt in body:
        walk(stmt)
    return frozenset(names)


# Syntax CPython's parser accepts that Silu has no semantics for, by
# AST class. The compiled planes refuse every one of them before the
# program runs. Keyed by class so one dict lookup classifies a node.
_NOT_IN_SILU = {
    ast.Try: "try/except/finally is not part of Silu",
    ast.With: "'with' statements are not part of Silu",
    ast.AsyncFunctionDef: "'async def' is not part of Silu",
    ast.Global: "'global' statements are not part of Silu",
    ast.Nonlocal: "'nonlocal' statements are not part of Silu",
    ast.NamedExpr: "the walrus operator ':=' is not part of Silu",
    ast.Yield: "'yield' is not part of Silu",
    ast.YieldFrom: "'yield from' is not part of Silu",
    ast.Await: "'await' is not part of Silu",
    ast.AsyncFor: "'async for' is not part of Silu",
    ast.AsyncWith: "'async with' statements are not part of Silu",
    ast.Starred: "'*' unpacking is not part of Silu",
    # syntax younger than the oldest CPython the package installs on
    **{getattr(ast, kind): message for kind, message in (
        ("TryStar", "try/except* is not part of Silu"),
        ("TypeAlias", "'type' alias statements are not part of Silu"),
    ) if hasattr(ast, kind)},
}


def _flat_names(target: ast.AST) -> bool:
    """An assignment or for-loop target the interpreter binds: a name,
    or a tuple of names (no nested tuple, no subscript, attribute)."""
    return isinstance(target, ast.Name) or (
        isinstance(target, ast.Tuple)
        and all(isinstance(elt, ast.Name) for elt in target.elts)
    )


def _bindable(target: ast.AST) -> bool:
    """A comprehension target the interpreter binds: a name, or a tuple
    of bindable targets (nested tuples are fine here)."""
    return isinstance(target, ast.Name) or (
        isinstance(target, ast.Tuple)
        and all(_bindable(elt) for elt in target.elts)
    )


def _is_none_literal(node) -> bool:
    return isinstance(node, ast.Constant) and node.value is None


def _never_leaves_loop(body: list) -> bool:
    """A `while True:` body with no break at the loop's own level (a
    nested loop's break belongs to that loop)."""
    for stmt in body:
        if isinstance(stmt, ast.Break):
            return False
        if isinstance(stmt, (ast.For, ast.While)):
            continue
        if isinstance(stmt, ast.Match):
            if any(not _never_leaves_loop(case.body) for case in stmt.cases):
                return False
            continue
        for field in ("body", "orelse", "finalbody"):
            inner = getattr(stmt, field, None)
            if isinstance(inner, list) and not _never_leaves_loop(inner):
                return False
    return True


def _is_const_true(node) -> bool:
    """`while True:` / `while 1:` - a condition that never ends the loop."""
    if isinstance(node, ast.Constant):
        if node.value is True:
            return True
        return (isinstance(node.value, int)
                and not isinstance(node.value, bool) and node.value != 0)
    return False


def _match_always_returns(node: ast.Match) -> bool:
    """Every case body exits via return/raise behind an unguarded
    wildcard, so no value falls past the match."""
    wildcard = False
    for case in node.cases:
        if not _definitely_returns(case.body):
            return False
        if (isinstance(case.pattern, ast.MatchAs)
                and case.pattern.pattern is None and case.guard is None):
            wildcard = True
    return wildcard


def _definitely_returns(body: list) -> bool:
    """True when every path through the statements exits via return or
    raise: the statement itself; an if/else whose arms both do; a
    `while True:` loop no break leaves; a match behind a wildcard whose
    every case does. The compiled converters run the same analysis on
    the IR (typed_helpers._definitely_returns); a function that can
    fall off the end yields None there, which an annotated raw result
    cannot hold."""
    for stmt in body:
        if isinstance(stmt, (ast.Return, ast.Raise)):
            return True
        if isinstance(stmt, ast.If) and stmt.orelse:
            if _definitely_returns(stmt.body) and _definitely_returns(stmt.orelse):
                return True
        if (isinstance(stmt, ast.While) and _is_const_true(stmt.test)
                and _never_leaves_loop(stmt.body)):
            return True
        if isinstance(stmt, ast.Match) and _match_always_returns(stmt):
            return True
    return False


# return annotations whose raw result cannot hold None. A class name
# is one too, but which names are classes is not known node by node -
# the compiled converters refuse those, this check does not.
_RAW_RETURN_ANNOTATIONS = ("int", "float", "bool", "str", "strbuf", "Json")


def _annotated_raw(node) -> bool:
    return (isinstance(node, ast.Name)
            and node.id in _RAW_RETURN_ANNOTATIONS) or isinstance(node, ast.Subscript)


def _returns_none_literal(body: list) -> bool:
    """A `return None` in these statements, nested defs excluded."""
    for stmt in body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if isinstance(stmt, ast.Return):
            if _is_none_literal(stmt.value):
                return True
        for field in ("body", "orelse", "finalbody"):
            inner = getattr(stmt, field, None)
            if isinstance(inner, list) and _returns_none_literal(inner):
                return True
        if isinstance(stmt, ast.Match) and any(
                _returns_none_literal(case.body) for case in stmt.cases):
            return True
    return False


def _refusal(node: ast.AST) -> Optional[Tuple[type, str]]:
    """(error class, message) to raise on node, or None when node is
    inside the Silu subset.

    SyntaxError: syntax the language does not have. The interpreter has
    no visitor for most of these, and the base class's answer to an
    unvisited node is to run its children: `try: pass / except
    ValueError: x = 99` executed the handler, `print(*xs)` printed
    None, `async def f(): ...` ran the body at the definition site.

    NotImplementedError / TypeError: syntax the interpreter knows but
    supports in one shape only. Reaching any other shape raises this
    same error, so no program containing it can run to the end.

    This is what the INTERPRETER cannot run like CPython, nothing more:
    it stays the reference plane for everything it can run (a
    comprehension with two `for` clauses, for/else, an integer literal
    beyond i64 - the battery's `list/comprehension` probe and
    tests/test_dynamic_semantics.py pin that). The Python front end
    checks every file against this table and then against its own
    (importer._front_end_refusal): constructs the interpreter runs like
    CPython but no compiler translates correctly. The self-hosted and
    Rust front ends refuse both lists at parse time.
    """
    if isinstance(node, (ast.FunctionDef, ast.Lambda)):
        a = node.args
        if (a.defaults or [d for d in a.kw_defaults if d is not None]
                or a.vararg or a.kwarg or a.kwonlyargs):
            return SyntaxError, ("default parameter values are not part "
                                 "of Silu (every parameter is required)")
        if a.posonlyargs:
            return SyntaxError, ("positional-only parameters ('/') are "
                                 "not part of Silu")
    message = _NOT_IN_SILU.get(type(node))
    if message:
        return SyntaxError, message
    if isinstance(node, ast.ClassDef) and node.decorator_list:
        first = node.decorator_list[0]
        if isinstance(first, ast.Name) and first.id == "export":
            return SyntaxError, "@export must decorate a def"
        return SyntaxError, "only @export is supported"
    if isinstance(node, ast.FunctionDef) and node.decorator_list and any(
            not (isinstance(d, ast.Name) and d.id == "export")
            for d in node.decorator_list):
        return SyntaxError, "only @export is supported"
    if isinstance(node, ast.For) and not _flat_names(node.target):
        if isinstance(node.target, ast.Tuple):
            return NotImplementedError, (
                "Only simple names are supported in tuple unpacking"
            )
        # `for xs[0] in ...` binds nothing on any plane
        return NotImplementedError, (
            "Only simple names are supported in for-loop targets"
        )
    if isinstance(node, ast.While) and node.orelse:
        return SyntaxError, "'else' on a while loop is not part of Silu"
    if isinstance(node, ast.comprehension):
        if node.is_async:
            return SyntaxError, "'async for' is not part of Silu"
        if not _bindable(node.target):
            return TypeError, "unsupported comprehension target"
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Invert):
        # the interpreter has no visitor for it ("Unsupported operator")
        return SyntaxError, "the operator '~' is not part of Silu"
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.MatMult):
        return SyntaxError, "the operator '@' is not part of Silu"
    if isinstance(node, ast.AugAssign) and isinstance(node.op, ast.MatMult):
        return SyntaxError, "the operator '@=' is not part of Silu"
    if isinstance(node, ast.Call) and any(
            kw.arg is None for kw in node.keywords):
        return SyntaxError, "'**' dictionary unpacking in a call is not part of Silu"
    if isinstance(node, ast.Call) and _repeated_keyword(node) is not None:
        # `f(a=1, a=2)` is a SyntaxError in CPython; the keywords were
        # collected in a dict, so the call ran with the last value
        return SyntaxError, (
            f"keyword argument repeated: {_repeated_keyword(node)}")
    if isinstance(node, ast.Dict) and any(key is None for key in node.keys):
        return SyntaxError, "'**' dictionary unpacking is not part of Silu"
    if isinstance(node, ast.FormattedValue) and (
            node.format_spec is not None or node.conversion != -1):
        return NotImplementedError, "f-string format specs/conversions are not supported"
    if isinstance(node, ast.Raise):
        if node.cause is not None:
            return SyntaxError, "'raise ... from ...' is not part of Silu"
        if node.exc is None:
            return SyntaxError, "bare 'raise' is not part of Silu"
    if isinstance(node, ast.Delete):
        for target in node.targets:
            if not isinstance(target, ast.Subscript):
                return NotImplementedError, (
                    f"Delete of {type(target).__name__} not supported"
                )
    if isinstance(node, ast.AnnAssign) and not isinstance(node.target, ast.Name):
        return NotImplementedError, "Only simple variable annotation assignments supported"
    # A str slot is never None (the compiled converters refuse the
    # literal at compile time: every str consumer reads the buffer)
    if (isinstance(node, ast.AnnAssign) and _is_none_literal(node.value)
            and isinstance(node.annotation, ast.Name)
            and node.annotation.id == "str"):
        return SyntaxError, "None cannot be used as str"
    if isinstance(node, ast.FunctionDef) and node.returns is not None:
        ret = node.returns
        if _annotated_raw(ret) and not _definitely_returns(node.body):
            # the annotation is the contract: a raw result has no None
            # form, so a path that falls off the end (None in Python)
            # cannot be compiled - the converters refuse it too
            return SyntaxError, (
                f"function '{node.name}' can fall off the end without "
                f"returning, but its '-> {ast.unparse(ret)}' result cannot "
                "be None - return on every path or annotate '-> object'"
            )
        if (isinstance(ret, ast.Name) and ret.id == "str"
                and _returns_none_literal(node.body)):
            return SyntaxError, "None cannot be used as str"
    if isinstance(node, ast.Assign):
        for target in node.targets:
            if isinstance(target, ast.Tuple) and not _flat_names(target):
                return NotImplementedError, (
                    "Only simple names are supported in tuple unpacking"
                )
            if not isinstance(target, (ast.Name, ast.Subscript, ast.Tuple,
                                       ast.Attribute)):
                return NotImplementedError, (
                    f"Assignment to {type(target).__name__} not supported"
                )
    return None


def _reject_outside_subset(tree: ast.AST) -> None:
    """Refuse every construct the program can never run past, before
    the first statement executes, naming the first one in source order.

    The compiled planes reject all of these up front. The interpreter
    used to run the SyntaxError ones as if the construct were not
    there, and reached the others only after printing whatever came
    before them. The walk covers the expanded tree, imported modules
    included.
    """
    offenders = []
    for node in ast.walk(tree):
        refusal = _refusal(node)
        if refusal is None:
            continue
        # ast.comprehension carries no position; its target does
        line = getattr(node, "lineno", None) or node.target.lineno
        offenders.append((line, *refusal))
    if offenders:
        # on one line, syntax the language lacks outranks a shape
        # restriction: `a, *rest = xs` is '*' unpacking, not a tuple
        # unpacking problem
        line, error, message = min(
            offenders,
            key=lambda offender: (offender[0], offender[1] is not SyntaxError),
        )
        raise error(f"{message} (line {line})")


class Environment:
    """Manages variable and function storage with built-in functions."""

    def __init__(self, parent: Optional["Environment"] = None,
                 local_names: frozenset = frozenset()):
        self.vars: Dict[str, Any] = {}
        self.parent = parent
        # names the function owning this environment binds SOMEWHERE in
        # its body: Python makes them local for the whole function
        self.local_names = local_names
        if parent is None:  # Global environment gets built-ins
            self._register_builtins()

    def _register_builtins(self):
        # the standard exception classes, so raise ValueError("...")
        # evaluates (uncaught they abort the program)
        import builtins as _py_builtins

        self.set("bytes", bytes)
        self.set("bytearray", bytearray)
        self.set("setattr", setattr)
        self.set("getattr", getattr)
        self.set("hasattr", hasattr)
        # the language's full builtin surface (mirrors the list the
        # self-hosted front end treats as global names)
        self.set("set", set)
        self.set("sorted", sorted)
        # Json sum-type builtins (typed plane: tagged blocks; here the
        # values are plain Python and the tags mirror the fixed table:
        # 0=null 1=int 2=float 3=bool 4=str 5=list 6=dict)
        def _json_tag(v):
            if v is None:
                return 0
            if isinstance(v, bool):
                return 3
            if isinstance(v, int):
                return 1
            if isinstance(v, float):
                return 2
            if isinstance(v, str):
                return 4
            if isinstance(v, list):
                return 5
            if isinstance(v, dict):
                return 6
            raise TypeError("not a Json value")
        def _json_unwrap(v, want, label):
            if isinstance(v, bool) != (want is bool) or type(v) is not want:
                if want is bool and isinstance(v, bool):
                    pass
                elif not (want is int and isinstance(v, int) and not isinstance(v, bool)):
                    if not (want is float and isinstance(v, float)) and not (
                        want is str and isinstance(v, str)
                    ):
                        raise TypeError(f"json_{label}: wrong member")
            return v
        self.set("json_tag", _json_tag)
        self.set("json_int", lambda v: _json_unwrap(v, int, "int"))
        self.set("json_float", lambda v: _json_unwrap(v, float, "float"))
        self.set("json_bool", lambda v: _json_unwrap(v, bool, "bool"))
        self.set("json_str", lambda v: _json_unwrap(v, str, "str"))
        self.set("json_list", lambda v: _json_unwrap(v, list, "list"))
        self.set("json_dict", lambda v: _json_unwrap(v, dict, "dict"))
        self.set("json_free", lambda v: 0)
        # proof-time contract marker: a no-op in every plane except
        # silu prove (docs/symbolic_roadmap.md contracts)
        self.set("require", lambda *a: None)
        self.set("zip", zip)
        self.set("any", any)
        self.set("all", all)
        self.set("map", map)
        self.set("sum", sum)
        self.set("min", min)
        self.set("max", max)
        self.set("abs", abs)
        self.set("repr", repr)
        self.set("ord", ord)
        self.set("chr", chr)
        self.set("enumerate", enumerate)
        self.set("tuple", tuple)
        for _exc_name in (
            "Exception", "ValueError", "TypeError", "NameError",
            "AttributeError", "NotImplementedError", "RuntimeError",
            "KeyError", "IndexError", "ZeroDivisionError",
            "StopIteration", "OverflowError",
        ):
            self.set(_exc_name, getattr(_py_builtins, _exc_name))

        """Register all built-in functions and types."""
        self.vars.update(
            {
                "__name__": "__main__",
                "print": lambda *args, **kwargs: print(*args, **kwargs),
                "type": type,
                "isinstance": self._isinstance,
                "int": int,
                "file_exists": lambda p: os.path.exists(p),
                "float": float,
                "str": str,
                "bool": bool,
                "list": list,
                "dict": dict,
                "tuple": tuple,
                "len": len,
                "range": range,
                "min": min,
                "max": max,
                "int_type": int,
                "float_type": float,
                "str_type": str,
                "bool_type": bool,
                "input": input,
                "read_file": self._read_file,
                "read_stdin": lambda: sys.stdin.read(),
                "ord": ord,
                "chr": chr,
                "enumerate": enumerate,
                "SystemExit": SystemExit,
                "MemoryError": MemoryError,
            }
        )

    def _read_file(self, path: str) -> str:
        """Built-in read_file: whole file as str (Rust fs::read_to_string)."""
        with open(path, "r", encoding="utf-8") as handle:
            return handle.read()

    def _isinstance(self, obj, cls) -> bool:
        """Built-in isinstance with type name support."""
        type_map = {
            "int": int,
            "float": float,
            "str": str,
            "bool": bool,
            "list": list,
            "tuple": tuple,
            "dict": dict,
        }

        # tuple form: isinstance(x, (A, B))
        if isinstance(cls, tuple):
            for c in cls:
                if self._isinstance(obj, c):
                    return True
            return False

        # a user class: match the instance's class exactly (Silu has
        # no inheritance)
        if isinstance(cls, SiluClass):
            return (
                isinstance(obj, SiluInstance)
                and obj.__silu_class__ is cls
            )

        # If cls is already a type object, use it directly
        if cls in type_map.values():
            return isinstance(obj, cls)

        # If cls has a name that's in our type map, use the mapped type
        if hasattr(cls, "__name__") and cls.__name__ in type_map:
            actual_type = type_map[cls.__name__]
            return isinstance(obj, actual_type)

        # Delegate to Python's isinstance so invalid arg 2 raises TypeError
        return isinstance(obj, cls)

    def get(self, name: str) -> Any:
        """Get variable value, checking parent environments.

        A name the function binds later is local from the start: reading
        it before that is Python's UnboundLocalError, never a fall-through
        to the enclosing binding (it used to read the module global here,
        where CPython and both compiled planes refuse)."""
        if name in self.vars:
            return self.vars[name]
        if name in self.local_names:
            raise UnboundLocalError(
                f"cannot access local variable '{name}' where it is not "
                "associated with a value"
            )
        if self.parent:
            return self.parent.get(name)
        raise NameError(f"Name '{name}' is not defined")

    def set(self, name: str, value: Any) -> None:
        """Set variable value."""
        self.vars[name] = value


class SiluInterpreter(BaseASTProcessor):
    """Simplified Silu interpreter."""

    def __init__(self, env: Optional[Environment] = None):
        self.env = env if env is not None else Environment()

    # ================== Program Entry ==================

    def visit_Module(self, node: ast.Module) -> Any:
        """Run the program - after the whole tree, imported modules
        included, passed the subset check."""
        _reject_outside_subset(node)
        return super().visit_Module(node)

    def generic_visit(self, node) -> None:
        """A node without a visitor is not part of Silu. The base class
        would run its children; visit_Module's pre-check names the
        construct with its line before anything runs, and this is the
        same refusal for a subtree handed to visit() directly."""
        raise NotImplementedError(
            f"{type(node).__name__} is not part of Silu"
        )

    # the two statements that carry no code; generic_visit refuses
    # every other unvisited node
    def visit_Pass(self, node) -> Any:
        return None

    def visit_Import(self, node) -> Any:
        """An import is expanded away when it resolves to a .si file; one
        left in the tree names no module Silu has, and CPython raises
        here too. (Until 2026-12-23 it was inert on every plane and the
        program went on without the module; the compilers refuse it when
        they expand imports, naming the module.)"""
        # CPython imports `a.b.c` one name at a time and reports the
        # first one it cannot find
        raise ModuleNotFoundError(
            f"No module named '{node.names[0].name.split('.')[0]}'")

    # ================== Abstract Method Implementations ==================

    def process_assign(self, target: str, value: Any) -> None:
        """Set variable in environment."""
        self.env.set(target, value)

    def process_tuple_assign(self, targets: List[str], value: Any) -> None:
        """Process tuple unpacking assignment (e.g., a, b = 1, 2)."""
        # Convert value to list/tuple if it's iterable
        try:
            if isinstance(value, (list, tuple)):
                values = value
            else:
                # Handle other iterables
                values = list(value)
        except TypeError:
            # CPython's own words and class (`cannot unpack non-iterable
            # int object`; "non-sequence int" was this interpreter's)
            raise TypeError(
                f"cannot unpack non-iterable {type(value).__name__} object")

        # Check that the number of targets matches the number of values
        if len(targets) != len(values):
            raise ValueError(
                f"too many values to unpack (expected {len(targets)})"
                if len(values) > len(targets)
                else f"not enough values to unpack (expected {len(targets)}, got {len(values)})"
            )

        # Assign each value to its corresponding target
        for target, val in zip(targets, values):
            self.env.set(target, val)

    def _aug_load(self, target: Any) -> Any:
        """Current value of an augmented-assignment target: a variable
        name, an (object, key) pair for obj[key], or the
        ("attribute", object, name) triple for obj.attr."""
        if isinstance(target, str):
            return self.env.get(target)
        if isinstance(target, tuple) and len(target) == 2:
            return target[0][target[1]]
        if (isinstance(target, tuple) and len(target) == 3
                and target[0] == "attribute"):
            return self.process_attribute(target[1], target[2])
        raise NotImplementedError(
            f"Unsupported augmented assignment target: {target}"
        )

    def _aug_store(self, target: Any, value: Any) -> None:
        """Store the result of an augmented assignment into its target."""
        if isinstance(target, str):
            self.env.set(target, value)
        elif isinstance(target, tuple) and len(target) == 2:
            self.process_subscript_assign(target[0], target[1], value)
        else:
            self.process_attribute_assign(target[1], target[2], value)

    def process_aug_assign(self, target: Any, op: str, value: Any) -> None:
        """Process augmented assignment operations (+=, -=, etc.)."""
        current_value = self._aug_load(target)
        self._aug_store(target, self.process_operation(op, current_value, value))

    def visit_AugAssign(self, node: ast.AugAssign) -> Any:
        """CPython evaluates the target first - the object, the index,
        the current value - then the right-hand side, and stores last:
        in `xs[i] += f()` the index is read before f() runs. The base
        class evaluated the right-hand side first, so an f() that
        reassigned the index wrote through the new one."""
        target = node.target
        if isinstance(target, ast.Name):
            place = self.visit(target)
        elif isinstance(target, ast.Subscript):
            place = (self.visit(target.value), self.visit(target.slice))
        elif isinstance(target, ast.Attribute):
            place = ("attribute", self.visit(target.value), target.attr)
        else:
            raise NotImplementedError(
                f"Augmented assignment to {type(target).__name__} not supported"
            )
        op = self._get_operator(node.op)
        current_value = self._aug_load(place)
        value = self.visit(node.value)
        self._aug_store(place, self.process_operation(op, current_value, value))

    def process_attribute_assign(self, obj: Any, attr: str, value: Any) -> None:
        """Handle attribute assignment (obj.attr = value)."""
        if isinstance(obj, SiluInstance):
            cls = obj.__silu_class__
            if attr not in obj.__silu_fields__:
                raise AttributeError(
                    f"'{cls.name}' object has no field '{attr}'"
                )
            ann = next(f[1] for f in cls.fields if f[0] == attr)
            obj.__silu_fields__[attr] = _coerce_field_value(ann, value)
            return
        if isinstance(obj, SiluEnum):
            raise AttributeError(
                f"cannot assign to enum '{obj.__silu_name__}'"
            )
        setattr(obj, attr, value)

    def process_subscript_assign(self, obj: Any, key: Any, value: Any) -> None:
        """Handle subscript assignment (e.g., dict[key] = value)."""
        if isinstance(obj, dict):
            obj[key] = value
        elif isinstance(obj, list):
            if not isinstance(key, int):
                raise TypeError("list indices must be integers")
            if key < 0:
                key = len(obj) + key
            if key < 0 or key >= len(obj):
                raise IndexError("list index out of range")
            obj[key] = value
        else:
            raise TypeError(
                f"'{type(obj).__name__}' object does not support item assignment"
            )

    def process_delete_subscript(self, obj: Any, key: Any) -> None:
        """Handle subscript deletion (e.g., del dict[key])."""
        if isinstance(obj, dict):
            del obj[key]
        elif isinstance(obj, list):
            # `del xs[i]`: negative indices count from the end, as in
            # the store path (the compiled planes gained it in the same
            # round; the interpreter used to refuse it here)
            if not isinstance(key, int):
                raise TypeError("list indices must be integers")
            if key < 0:
                key = len(obj) + key
            if key < 0 or key >= len(obj):
                raise IndexError("list index out of range")
            del obj[key]
        else:
            raise TypeError(
                f"'{type(obj).__name__}' object does not support item deletion"
            )

    def process_name(self, name: str, context: ast.AST) -> Any:
        """Handle variable lookup or return name for assignment."""
        if isinstance(context, ast.Load):
            return self.env.get(name)
        elif isinstance(context, ast.Store):
            return name
        raise NotImplementedError(f"Unsupported name context: {type(context)}")

    def process_constant(self, value: Any) -> Any:
        """Return constant value."""
        return value

    def visit_BoolOp(self, node: ast.BoolOp) -> Any:
        """Boolean operations with Python short-circuit semantics.

        Returns the deciding operand itself (all()/any() would boolify the
        result and evaluate every operand, which contradicts Python and
        the Rust-style && / || semantics the compiled backend implements).
        """
        is_and = isinstance(node.op, ast.And)
        if not is_and and not isinstance(node.op, ast.Or):
            raise NotImplementedError(f"Unsupported operator: {type(node.op).__name__}")
        result = self.visit(node.values[0])
        for value_node in node.values[1:]:
            if is_and and not result:
                return result
            if not is_and and result:
                return result
            result = self.visit(value_node)
        return result

    _COMPARE = {
        "==": operator.eq, "!=": operator.ne,
        "<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge,
        "in": lambda left, right: left in right,
        "not in": lambda left, right: left not in right,
        "is": operator.is_, "is not": operator.is_not,
    }

    def visit_Compare(self, node: ast.Compare) -> Any:
        """A comparison with CPython's evaluation rule: each operand
        once, left to right, stopping at the first false link. The
        base class visited every comparator up front, so `5 < f(2) <
        f(3)` called f(3) where CPython stops after f(2)."""
        left = self.visit(node.left)
        for op, comparator in zip(node.ops, node.comparators):
            op_str = self._get_operator(op)
            if op_str not in self._COMPARE:
                raise NotImplementedError(
                    f"Unsupported comparison operator: {op_str}"
                )
            right = self.visit(comparator)
            if not self._COMPARE[op_str](left, right):
                return False
            left = right
        return True

    def process_operation(self, op: str, *operands) -> Any:
        """Handle all operations using consolidated logic."""
        # Define all operation mappings
        unary_ops = {"+": lambda x: +x, "-": lambda x: -x, "not": lambda x: not x}
        binary_ops = {
            "+": lambda left, r: left + r,
            "-": lambda left, r: left - r,
            "*": lambda left, r: left * r,
            "/": lambda left, r: left / r,
            "//": lambda left, r: left // r,
            "%": lambda left, r: left % r,
            "|": lambda left, r: left | r,
            "&": lambda left, r: left & r,
            "^": lambda left, r: left ^ r,
            "<<": lambda left, r: left << r,
            ">>": lambda left, r: left >> r,
            "**": lambda left, r: left**r,
        }
        comp_ops = {
            "==": lambda left, r: left == r,
            "!=": lambda left, r: left != r,
            "<": lambda left, r: left < r,
            "<=": lambda left, r: left <= r,
            ">": lambda left, r: left > r,
            ">=": lambda left, r: left >= r,
            "in": lambda left, r: left in r,
            "not in": lambda left, r: left not in r,
            "is": lambda left, r: left is r,
            "is not": lambda left, r: left is not r,
        }

        if len(operands) == 1:  # Unary
            if op not in unary_ops:
                raise NotImplementedError(f"Unsupported unary operator: {op}")
            return unary_ops[op](operands[0])
        elif op in ("and", "or"):  # Boolean
            return all(operands) if op == "and" else any(operands)
        elif len(operands) == 2:  # Binary
            if op not in binary_ops:
                raise NotImplementedError(f"Unsupported binary operator: {op}")
            self.validate_operation(op, operands[0], operands[1])
            return binary_ops[op](operands[0], operands[1])
        elif op == "compare":  # Comparison
            left, ops, comparators = operands
            if len(ops) != len(comparators):
                raise ValueError("Mismatch between comparators and operators")
            current = left
            for op_str, comparator in zip(ops, comparators):
                if op_str not in comp_ops:
                    raise NotImplementedError(
                        f"Unsupported comparison operator: {op_str}"
                    )
                if not comp_ops[op_str](current, comparator):
                    return False
                current = comparator
            return True
        else:
            raise NotImplementedError(f"Unsupported operation: {op}")

    def process_call(self, func: Any, args: List[Any], keywords: Dict[str, Any]) -> Any:
        """Execute function calls."""
        if not callable(func):
            raise TypeError(f"'{type(func).__name__}' object is not callable")

        # Memory protection for potentially dangerous function calls
        if hasattr(func, "__name__"):
            func_name = func.__name__
        elif hasattr(func, "__class__") and hasattr(func.__class__, "__name__"):
            func_name = func.__class__.__name__
        else:
            func_name = str(func)

        # Protect against large range() calls
        if func_name == "range" and args:
            if len(args) >= 1 and isinstance(args[0], int) and args[0] > 10000000:
                raise MemoryError(
                    f"Memory protection: range({args[0]}) exceeds limit (10,000,000)"
                )
            elif len(args) >= 2 and isinstance(args[1], int) and args[1] > 10000000:
                raise MemoryError(
                    f"Memory protection: range(..., {args[1]}) exceeds limit (10,000,000)"
                )

        # Protect against extend() with large iterables
        if func_name == "extend" and args:
            # Check if the argument is a range or large iterable
            if len(args) >= 1:
                arg = args[0]
                if hasattr(arg, "__len__"):
                    try:
                        length = len(arg)
                        if length > 10000000:
                            raise MemoryError(
                                f"Memory protection: extend() with {length} elements exceeds limit (10,000,000)"
                            )
                    except (TypeError, OverflowError):
                        # Some iterables like range might not have a reliable len()
                        # Check if it's a range with large values
                        if hasattr(arg, "start") and hasattr(arg, "stop"):
                            size = abs(arg.stop - arg.start)
                            if size > 10000000:
                                raise MemoryError(
                                    f"Memory protection: extend() with range of {size} elements exceeds limit (10,000,000)"
                                )

        return func(*args, **keywords)

    def _define_function(self, kwargs: dict) -> None:
        func = Function(kwargs["name"], kwargs["args"], kwargs["body"], self.env)
        self.env.set(kwargs["name"], func)

    def _define_enum_class(self, name: str, kwargs: dict) -> SiluEnum:
        """Enum base: members are plain ints (Rust bare-discriminant enum)."""
        members: Dict[str, int] = {}
        next_value = 0
        for stmt in kwargs["body"]:
            if isinstance(stmt, ast.Assign) and isinstance(
                stmt.targets[0], ast.Name
            ):
                value = self.visit(stmt.value)
                if not isinstance(value, int) or isinstance(
                    value, bool
                ):
                    raise TypeError(
                        f"enum '{name}': member "
                        f"'{stmt.targets[0].id}' must be an int"
                    )
                members[stmt.targets[0].id] = value
                next_value = value + 1
            elif isinstance(stmt, ast.Expr) and isinstance(
                stmt.value, ast.Name
            ):
                members[stmt.value.id] = next_value
                next_value += 1
            elif isinstance(stmt, ast.Pass):
                continue
            else:
                raise TypeError(
                    f"enum '{name}': only 'NAME = value' or "
                    "bare NAME members are allowed"
                )
        enum_obj = SiluEnum(name, members)
        self.env.set(name, enum_obj)
        return enum_obj

    def _define_silu_class(self, name: str, kwargs: dict) -> SiluClass:
        """Silu class = dataclass semantics (Rust struct + impl):
        annotated fields + methods only, no inheritance."""
        fields = []  # [(field_name, annotation, has_default, default)]
        methods: dict = {}
        seen_default = False
        for stmt in kwargs["body"]:
            if isinstance(stmt, ast.AnnAssign) and isinstance(
                stmt.target, ast.Name
            ):
                field_name = stmt.target.id
                if stmt.annotation is None:
                    raise TypeError(
                        f"class '{name}': field '{field_name}' must be "
                        "annotated"
                    )
                annotation = ast.unparse(stmt.annotation)
                has_default = stmt.value is not None
                default = self.visit(stmt.value) if has_default else None
                if seen_default and not has_default:
                    raise TypeError(
                        f"class '{name}': field '{field_name}' without "
                        "default follows a field with a default"
                    )
                seen_default = seen_default or has_default
                fields.append((field_name, annotation, has_default, default))
            elif isinstance(stmt, ast.FunctionDef):
                method_name = stmt.name
                if method_name == "__init__":
                    raise TypeError(
                        f"class '{name}': __init__ is not supported; "
                        "construction assigns fields in declaration order"
                    )
                method_args = [arg.arg for arg in stmt.args.args]
                if not method_args:
                    raise TypeError(
                        f"class '{name}': method '{method_name}' must "
                        "take 'self'"
                    )
                methods[method_name] = Function(
                    method_name, method_args, stmt.body, self.env
                )
            elif isinstance(stmt, ast.Assign):
                raise TypeError(
                    f"class '{name}': fields must be annotated "
                    "(class variables are not supported)"
                )
            elif isinstance(stmt, ast.Pass):
                pass
            elif isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant) and stmt.value.value is Ellipsis:
                pass
            else:
                raise TypeError(
                    f"class '{name}': unsupported statement "
                    f"'{type(stmt).__name__}' in class body"
                )

        cls = SiluClass(name, fields, methods)
        self.env.set(name, cls)
        return cls

    def _define_class(self, kwargs: dict) -> Any:
        name = kwargs["name"]
        bases = kwargs.get("bases", [])
        if bases:
            # the one sanctioned base is Enum
            if (
                len(bases) == 1
                and isinstance(bases[0], ast.Name)
                and bases[0].id == "Enum"
            ):
                return self._define_enum_class(name, kwargs)
            raise TypeError(
                f"class '{name}': inheritance is not supported"
            )
        return self._define_silu_class(name, kwargs)

    def _run_for_body(self, kwargs: dict) -> None:
        """Run the loop body once; Continue/Break propagate to the caller."""
        for stmt in kwargs["body"]:
            self.visit(stmt)

    def _run_for_loop(self, kwargs: dict, assign_item) -> None:
        try:
            for item in kwargs["iter"]:
                assign_item(item)
                try:
                    self._run_for_body(kwargs)
                except ContinueException:
                    continue
                except BreakException:
                    break
            else:
                # Execute else clause if loop completed normally (no break)
                if kwargs.get("orelse"):
                    for stmt in kwargs["orelse"]:
                        self.visit(stmt)
        except BreakException:
            pass

    def process_control_flow(self, node_type: str, **kwargs) -> Any:
        """Handle control flow statements."""
        if node_type == "function_def":
            self._define_function(kwargs)
        elif node_type == "class_def":
            return self._define_class(kwargs)
        elif node_type == "return":
            raise ReturnException(kwargs["value"])
        elif node_type == "if":
            if kwargs["test"]:
                for stmt in kwargs["body"]:
                    self.visit(stmt)
            elif kwargs["orelse"]:
                for stmt in kwargs["orelse"]:
                    self.visit(stmt)
        elif node_type == "while":
            try:
                while self.visit(kwargs["test_node"]):
                    try:
                        for stmt in kwargs["body"]:
                            self.visit(stmt)
                    except ContinueException:
                        continue
                    except BreakException:
                        break
            except BreakException:
                pass
        elif node_type == "for":
            target = kwargs["target"]

            # Handle tuple unpacking
            if isinstance(target, tuple) and target[0] == "tuple_unpack":
                _, target_names = target

                def assign_unpacked(item):
                    # each element is unpacked as `a, b = item` is
                    # (CPython): a str by its characters, a dict by its
                    # keys, a TypeError naming the type of what has no
                    # iteration. This refused every str and dict element
                    # and raised ValueError where CPython raises TypeError
                    self.process_tuple_assign(list(target_names), item)

                self._run_for_loop(kwargs, assign_unpacked)

            # Handle simple variable targets
            elif isinstance(target, str):
                def assign_named(item):
                    self.env.set(target, item)

                self._run_for_loop(kwargs, assign_named)

            else:
                raise NotImplementedError(
                    f"Unsupported for loop target type: {type(target)}"
                )

    def process_container(self, container_type: str, elements: List[Any]) -> Any:
        """Handle containers."""
        containers = {
            "list": lambda e: e,
            "tuple": lambda e: tuple(e),
            "dict": lambda e: {k: v for k, v in e},
            "module": lambda e: None,
        }
        return containers[container_type](elements)

    def process_expr(self, value: Any) -> Any:
        """Process expression statements."""
        return value

    def process_attribute(self, obj: Any, attr: str) -> Any:
        """Process attribute access."""
        # Class instance: field read or bound method (self prepended)
        if isinstance(obj, SiluInstance):
            cls = obj.__silu_class__
            if attr in obj.__silu_fields__:
                return obj.__silu_fields__[attr]
            if attr in cls.methods:
                func = cls.methods[attr]
                return lambda *args, **kwargs: func(obj, *args, **kwargs)
            # attributes installed by setattr (the class declares no
            # field for them, but they are plain object state)
            if attr in vars(obj):
                return vars(obj)[attr]
            raise AttributeError(
                f"'{cls.name}' object has no attribute '{attr}'"
            )

        # Enum namespace: bare int members (`Color.RED`)
        if isinstance(obj, SiluEnum):
            if attr in obj.__silu_members__:
                return obj.__silu_members__[attr]
            raise AttributeError(
                f"'{obj.__silu_name__}' object has no attribute '{attr}'"
            )

        return getattr(obj, attr)

    def process_subscript(self, obj: Any, index: Any) -> Any:
        """Process subscript operation."""
        return obj[index]

    def process_break_continue(self, statement_type: str) -> Any:
        """Process break/continue statements."""
        if statement_type == "break":
            raise BreakException()
        elif statement_type == "continue":
            raise ContinueException()
        else:
            raise NotImplementedError(f"Unsupported statement type: {statement_type}")

    def visit_Assert(self, node: ast.Assert) -> Any:
        """Evaluate the assertion message only when the condition fails,
        matching CPython (`assert True, boom()` must not evaluate boom()).
        The base class visits both children up front for IR generation."""
        test = self.visit(node.test)
        if not test:
            if node.msg is not None:
                raise AssertionError(self.visit(node.msg))
            raise AssertionError()
        return None

    def process_assert(self, test: Any, msg: Any = None) -> Any:
        """Process assert statements."""
        if not test:
            if msg is not None:
                raise AssertionError(str(msg))
            else:
                raise AssertionError()
        return None

    def process_ann_assign(self, target: str, value: Any, annotation: Any) -> Any:
        """Process annotated assignment."""
        has_value = getattr(self, "_ann_assign_has_value", True)
        if value is not None or (value is None and has_value):
            # `x: T = <expr>` (incl. an explicit None) binds the name
            self.env.set(target, value)
        # bare `x: T`: a declaration only, no binding
        self._ann_assign_has_value = True
        return None

    def process_lambda(self, params: List[str], body_node: ast.AST) -> Any:
        """Process lambda function."""
        return LambdaFunction(params, body_node, self.env)

    # ================== Special Node Handlers ==================

    def visit_Call(self, node: ast.Call) -> Any:
        """Handle method calls and regular function calls."""
        if isinstance(node.func, ast.Attribute):
            # Method call. Keyword arguments go through to the method:
            # Python's own builtins reject the ones they do not take
            # (l.index(1, start=0) used to drop `start` on the floor).
            obj = self.visit(node.func.value)
            method_name = node.func.attr
            args = [self.visit(arg) for arg in node.args]
            keywords = {kw.arg: self.visit(kw.value) for kw in node.keywords}

            if isinstance(obj, SiluInstance):
                # class method: process_attribute returns a bound method
                method = self.process_attribute(obj, method_name)
                return method(*args, **keywords)

            method = getattr(obj, method_name)
            return method(*args, **keywords)
        else:
            # Regular function call
            return super().visit_Call(node)

    def visit_Set(self, node: ast.Set) -> Any:
        return {self.visit(e) for e in node.elts}

    def visit_Match(self, node: ast.Match) -> Any:
        """Handle match/case statements (structural pattern matching).

        Supports value, or, capture, wildcard, singleton, sequence, class
        and guard patterns as CPython does (a mapping pattern is
        refused); the compiled backends implement a smaller subset."""
        subject = self.visit(node.subject)
        for case in node.cases:
            bindings = {}
            if not self._match_ast_pattern(case.pattern, subject, bindings):
                continue
            # bind captures before the guard (it may reference them)
            for name, value in bindings.items():
                self.env.set(name, value)
            if case.guard is not None and not self.visit(case.guard):
                continue
            for stmt in case.body:
                self.visit(stmt)
            return None
        return None

    def visit_ImportFrom(self, node):
        """from c import ...: bind ctypes externs; from __future__
        import ...: nothing to do; any other module left in the tree is
        one Silu does not have."""
        if node.module == "c" and node.level == 0:
            names = [
                (a.name, a.asname or a.name) for a in node.names
            ]
            self._bind_c_externs(names)
            return None
        if node.level:
            raise ImportError(
                "attempted relative import with no known parent package")
        if node.module == "__future__":
            return None
        raise ModuleNotFoundError(f"No module named '{node.module}'")

    def _match_ast_pattern(self, pattern: ast.AST, value: Any, bindings: dict) -> bool:
        """Match one pattern against a value, collecting captures.
        Returns True on match."""
        if isinstance(pattern, ast.MatchValue):
            return self.visit(pattern.value) == value
        if isinstance(pattern, ast.MatchOr):
            return any(
                self._match_ast_pattern(alt, value, bindings)
                for alt in pattern.patterns
            )
        if isinstance(pattern, ast.MatchAs):
            if pattern.pattern is not None:
                if not self._match_ast_pattern(pattern.pattern, value, bindings):
                    return False
            if pattern.name is not None:
                bindings[pattern.name] = value
            return True
        if isinstance(pattern, ast.MatchSingleton):
            return pattern.value is value
        if isinstance(pattern, ast.MatchSequence):
            # str is a sequence too, but never matches a sequence pattern
            if not isinstance(value, (list, tuple)):
                return False
            pats = pattern.patterns
            star_at = -1
            for i, sub in enumerate(pats):
                if isinstance(sub, ast.MatchStar):
                    star_at = i
            if star_at < 0:
                if len(value) != len(pats):
                    return False
                pairs = list(zip(pats, value))
            else:
                # at most one star item (the parser sees to that): the
                # items before it match from the left, the items after it
                # from the right, and it takes what is left - as a new
                # list, whatever the subject is (CPython)
                after = pats[star_at + 1:]
                cut = len(value) - len(after)
                if cut < star_at:
                    return False
                pairs = list(zip(pats[:star_at], value[:star_at]))
                pairs += list(zip(after, value[cut:]))
            saved = dict(bindings)
            for sub, item in pairs:
                if not self._match_ast_pattern(sub, item, bindings):
                    bindings.clear()
                    bindings.update(saved)
                    return False
            if star_at >= 0 and pats[star_at].name is not None:
                bindings[pats[star_at].name] = list(value[star_at:cut])
            return True
        if isinstance(pattern, ast.MatchClass):
            # class pattern: exact-class check + positional field
            # binding in declaration order (dataclass __match_args__
            # semantics), then keyword patterns by attribute name
            cls_obj = self.visit(pattern.cls)
            if not isinstance(value, SiluInstance) or \
                    value.__silu_class__ is not cls_obj:
                return False
            saved = dict(bindings)
            for sub, (fname, _ann, _has_d, _d) in zip(
                pattern.patterns, cls_obj.fields
            ):
                if not self._match_ast_pattern(
                    sub, value.__silu_fields__[fname], bindings
                ):
                    bindings.clear()
                    bindings.update(saved)
                    return False
            for attr, sub in zip(
                pattern.kwd_attrs, pattern.kwd_patterns
            ):
                if attr not in value.__silu_fields__:
                    bindings.clear()
                    bindings.update(saved)
                    return False
                if not self._match_ast_pattern(
                    sub, value.__silu_fields__[attr], bindings
                ):
                    bindings.clear()
                    bindings.update(saved)
                    return False
            return True
        raise NotImplementedError(
            f"match pattern {type(pattern).__name__} is not supported"
        )

    def _comprehension_items(self, generators):
        """Yield once per element a comprehension selects, with the
        targets bound in a scope of their own: in Python 3 the names a
        comprehension binds do not leak (they used to overwrite the
        enclosing bindings here - `x = 5; [x for x in r]` left x at 2)."""
        outer = self.env
        self.env = Environment(outer)
        try:
            yield from self._iter_comprehension(generators, 0, 0)
        finally:
            self.env = outer

    def _iter_comprehension(self, generators, index, env_depth):
        """Yield (gens_done) as nested loops over comprehension
        generators, binding targets; conditions filter."""
        if index >= len(generators):
            yield True
            return
        gen = generators[index]
        iterable = self.visit(gen.iter)
        if not hasattr(iterable, "__iter__"):
            raise TypeError("comprehension over non-iterable")
        for item in iterable:
            self._bind_pattern(gen.target, item)
            if all(self.visit(cond) for cond in gen.ifs):
                yield from self._iter_comprehension(
                    generators, index + 1, env_depth
                )

    def _bind_pattern(self, target, value):
        """Bind a comprehension target (name or tuple) to a value."""
        if isinstance(target, ast.Name):
            self.env.set(target.id, value)
        elif isinstance(target, ast.Tuple):
            try:
                it = iter(value)
            except TypeError:
                raise TypeError(
                    f"cannot unpack non-iterable {type(value).__name__} object"
                )
            expected = len(target.elts)
            values = []
            for _ in range(expected):
                try:
                    values.append(next(it))
                except StopIteration:
                    raise ValueError(
                        f"not enough values to unpack "
                        f"(expected {expected}, got {len(values)})"
                    )
            try:
                next(it)
            except StopIteration:
                pass
            else:
                raise ValueError(
                    f"too many values to unpack (expected {expected})"
                )
            for element, part in zip(target.elts, values):
                self._bind_pattern(element, part)
        else:
            raise TypeError("unsupported comprehension target")

    def visit_ListComp(self, node: ast.ListComp) -> Any:
        return [
            self.visit(node.elt)
            for _ in self._comprehension_items(node.generators)
        ]

    def visit_SetComp(self, node: ast.SetComp) -> Any:
        return {
            self.visit(node.elt)
            for _ in self._comprehension_items(node.generators)
        }

    def visit_DictComp(self, node: ast.DictComp) -> Any:
        result = {}
        for _ in self._comprehension_items(node.generators):
            key = self.visit(node.key)
            result[key] = self.visit(node.value)
        return result

    def visit_GeneratorExp(self, node: ast.GeneratorExp) -> Any:
        """A generator expression yields later, between the statements
        around it, so its scope cannot be this interpreter's env slot
        (the swap _comprehension_items makes for the eager
        comprehensions): the swap stayed in effect while the generator
        was suspended, and `for v in g: n += v` bound v and n in the
        generator's scope - v was gone and n back at its old value
        after the loop. The generator runs in an interpreter of its
        own, whose env is the comprehension scope."""
        scope = SiluInterpreter(env=Environment(self.env))
        return (
            scope.visit(node.elt)
            for _ in scope._iter_comprehension(node.generators, 0, 0)
        )

    def visit_JoinedStr(self, node: ast.JoinedStr) -> Any:
        """f-string: concatenate parts, converting each expr with str()."""
        out = ""
        for value in node.values:
            if isinstance(value, ast.Constant):
                out += value.value
            elif isinstance(value, ast.FormattedValue):
                if value.format_spec is not None or value.conversion != -1:
                    raise NotImplementedError(
                        "f-string format specs/conversions are not supported"
                    )
                out += str(self.visit(value.value))
        return out

    def visit_IfExp(self, node: ast.IfExp) -> Any:
        """Handle conditional expressions (ternary operator): value if test else other_value"""
        test_result = self.visit(node.test)
        if test_result:
            return self.visit(node.body)
        else:
            return self.visit(node.orelse)
