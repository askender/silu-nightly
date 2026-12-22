"""Nested def / lambda hoisting with Rust nested-item semantics.

Both front ends (silu/ir_generator.py and selfhost/silu_fe.si) run this
pass over the finished module IR:

- a nested ``def`` lifts to module level under a path-mangled name - one
  segment per enclosing function (``Class__outer__inner``, and
  ``outer__a__b`` for ``b`` inside ``a`` inside ``outer``) - so two
  functions may share a source name as long as they are not declared
  twice in one function; a ``lambda`` becomes a hoisted one-statement
  function named ``<enclosing>__L<n>`` and the lambda expression itself
  becomes a ``("funcref", name)`` node (a function reference as a value)
- nested functions never capture enclosing locals - referencing one is an
  error (pass it as a parameter instead), also when a module global
  happens to carry the same name: the name means the enclosing
  function's local, which a module-level function cannot see. The single
  sanctioned binding is ``self``: a hoisted function that touches
  ``self`` directly or by calling one that does gets ``self`` prepended
  (annotated with the class), and every call site in the group passes
  ``self`` along
- a nested function may not carry the name of a parameter or variable of
  the function that declares it (refused): a call of the name reached the
  function while a read of it gave the variable. A name that a nearer
  function binds, or a comprehension target in effect, is that variable
  wherever it is used further in - a local, or a capture where a nested
  function reads it - never a nested def declared further out
- direct calls to hoisted names are rewritten to the mangled names; the
  nested defs of a function are all known before its body is walked, so
  a sibling may be called ahead of its def

The pass is pure tree rewriting: backends only ever see module-level
func_defs, plain direct calls, and funcref nodes.
"""

# opcodes whose first element is a string head; everything else in a
# tuple that is not an opcode position is data
_STMT_OPS_WITH_BODY = {
    "if": (2, 3),
    "while": (2,),
    "for": (3,),
    "match": (2,),  # per-case bodies handled via match_case
}

_BUILTIN_NAMES = {
    "len", "range", "str", "int", "float", "bool", "print", "fmt",
    "min", "max", "abs", "input", "enumerate", "isinstance",
    "read_stdin", "read_file", "ord", "chr", "repr", "tuple", "list",
    "dict", "set", "type", "sorted", "zip", "map", "sum", "any", "all",
    "getattr", "setattr", "hasattr", "bytes", "bytearray", "id",
}


class HoistError(Exception):
    """A nested function captures locals, repeats a name, or a lambda
    needs self."""


def _is_node(x):
    return isinstance(x, (list, tuple)) and len(x) > 0 and isinstance(x[0], str)


def _mentions_name(node, name):
    """Does the tree contain ("name", name)? Descends through both IR
    nodes and statement/argument lists (tuples whose head is not a
    string). Assignment targets are bare strings, never ("name", ...)
    nodes, so a match is a load."""
    if not isinstance(node, (list, tuple)):
        return False
    if (
        len(node) == 2
        and isinstance(node[0], str)
        and node[0] == "name"
        and node[1] == name
    ):
        return True
    return any(_mentions_name(c, name) for c in node if isinstance(c, (list, tuple)))


def _calls_one_of(node, names):
    if not isinstance(node, (list, tuple)):
        return False
    if (
        len(node) >= 2
        and isinstance(node[0], str)
        and node[0] == "call"
        and isinstance(node[1], (list, tuple))
        and len(node[1]) == 2
        and node[1][0] == "name"
        and node[1][1] in names
    ):
        return True
    return any(_calls_one_of(c, names) for c in node if isinstance(c, (list, tuple)))


def _stmt_lists(st):
    """The statement lists directly inside one statement: the bodies of
    if/while/for/with and of every match case. Never those of a nested
    def, which belong to the function it declares."""
    if not _is_node(st):
        return []
    op = st[0]
    if op == "if" and len(st) >= 4:
        return [st[2], st[3]]
    if op == "while" and len(st) >= 3:
        return [st[2]] + ([st[3]] if len(st) > 3 else [])
    if op == "for" and len(st) >= 4:
        return [st[3]] + ([st[4]] if len(st) > 4 else [])
    if op == "with" and len(st) >= 3:
        return [st[2]]
    if op == "match" and len(st) >= 3 and isinstance(st[2], (list, tuple)):
        return [c[3] for c in st[2] if _is_node(c) and len(c) > 3]
    return []


def _target_names(target, out):
    """Names an assignment, loop or ``with ... as`` target binds."""
    if isinstance(target, str):
        out.add(target)
        return
    if not _is_node(target):
        return
    if target[0] == "name" and len(target) >= 2 and isinstance(target[1], str):
        out.add(target[1])
    elif target[0] in ("tuple", "tuple_unpack"):
        for part in target[1] if isinstance(target[1], (list, tuple)) else ():
            _target_names(part, out)


def _pattern_names(pattern, out):
    """Names a match pattern captures (`case [p, q]`, `case Pt(x=dx)`):
    every ("match_as", _, name) in it."""
    if not isinstance(pattern, (list, tuple)):
        return
    if (
        _is_node(pattern)
        and pattern[0] == "match_as"
        and len(pattern) >= 3
        and isinstance(pattern[2], str)
    ):
        out.add(pattern[2])
    for child in pattern:
        if isinstance(child, (list, tuple)):
            _pattern_names(child, out)


def _collect_assigned_names(stmts, sink):
    """Names the function binds anywhere in its own (function-wide)
    scope: assignment, loop and ``with ... as`` targets, match captures.
    Comprehension targets are not among them - Python scopes those to
    the comprehension, which _rec tracks lexically."""
    for st in stmts if isinstance(stmts, (list, tuple)) else []:
        if not _is_node(st):
            continue
        op = st[0]
        if op in ("assign", "ann_assign", "aug_assign"):
            _target_names(st[1], sink)
        elif op == "tuple_assign":
            for target in st[1] if isinstance(st[1], (list, tuple)) else ():
                _target_names(target, sink)
        elif op == "for":
            _target_names(st[1], sink)
        elif op == "with" and isinstance(st[1], (list, tuple)):
            for item in st[1]:
                if isinstance(item, (list, tuple)) and len(item) >= 2:
                    _target_names(item[1], sink)
        elif op == "match" and isinstance(st[2], (list, tuple)):
            for case in st[2]:
                if _is_node(case) and len(case) >= 2:
                    _pattern_names(case[1], sink)
        for lst in _stmt_lists(st):
            _collect_assigned_names(lst, sink)


def _comprehension_names(node, out):
    """Comprehension targets in a function body: bound where they stand,
    so never a free name of the function owning the comprehension."""
    if not isinstance(node, (list, tuple)):
        return
    if _is_node(node) and node[0] in ("list_comp", "set_comp", "dict_comp"):
        for gen in node[2] if isinstance(node[2], (list, tuple)) else ():
            if isinstance(gen, (list, tuple)) and gen:
                _target_names(gen[0], out)
    for child in node:
        if isinstance(child, (list, tuple)):
            _comprehension_names(child, out)


def _free_names(node, out):
    if not isinstance(node, (list, tuple)):
        return
    if (
        len(node) == 2
        and isinstance(node[0], str)
        and node[0] == "name"
        and isinstance(node[1], str)
    ):
        out.add(node[1])
        return
    for c in node:
        if isinstance(c, (list, tuple)):
            _free_names(c, out)


def _bound_names(params, body):
    """Everything a function binds: its parameters and every name its
    body assigns, loops over, opens with or captures in a match."""
    bound = set(params) if isinstance(params, (list, tuple)) else set()
    _collect_assigned_names(body, bound)
    return bound


class _Scope:
    """One function's view while its body is rewritten.

    ``mangled`` prefixes the nested defs declared here and ``renames``
    maps their source names to it - all of them, before the body is
    walked. ``bound`` is what the function itself binds and ``outer`` the
    same for every enclosing function: a free name of a nested function
    that is in ``outer`` is a capture, whatever else it is at module
    level.
    """

    def __init__(self, mangled, bound, outer):
        self.mangled = mangled
        self.bound = bound
        self.outer = outer
        self.renames = {}


class _Group:
    """One outer function's hoisting context."""

    def __init__(self, prefix, cls_name, is_method, global_names, taken):
        self.prefix = prefix
        self.cls_name = cls_name
        self.is_method = is_method
        self.global_names = global_names
        self.taken = taken          # mangled names used anywhere in the module
        self.hoisted = []           # module-level func_def nodes
        self.outers = []            # per hoisted node: the _Scope.outer it was given
        self.counter = 0


def _unique(group, mangled):
    """A hoisted function shares the module's name space: a name a
    module-level def, class or global already uses would be defined
    twice."""
    if mangled in group.global_names or mangled in group.taken:
        raise HoistError(
            "nested function name '%s' collides with a module-level name "
            "after mangling; rename the function or its enclosing function"
            % mangled
        )
    group.taken.add(mangled)


def _declare(stmts, scope, group):
    """Register the nested defs a function declares, before its body is
    walked: a sibling may be called ahead of its def. A name declared
    twice in one function is refused - a call between the two defs means
    the first function, one after them the second, and no single
    module-level name stands for both."""
    for st in stmts if isinstance(stmts, (list, tuple)) else []:
        if not _is_node(st):
            continue
        if st[0] == "class_def":
            # its methods would be nested defs of this function; no
            # backend has a local class
            raise HoistError(
                "class '%s' is defined inside a function, which is not "
                "supported; define it at module level" % st[1]
            )
        if st[0] == "func_def":
            name = st[1]
            if name in scope.renames:
                raise HoistError(
                    "nested function '%s' is defined twice in the same "
                    "function; give each definition its own name" % name
                )
            if name in scope.bound:
                # the function's own parameter or variable: a call of the
                # name reached the nested function and a read of it the
                # variable - two meanings for one name
                raise HoistError(
                    "nested function '%s' shares its name with a parameter "
                    "or a variable of the function that declares it; a call "
                    "of the name would reach the function and a read of it "
                    "the variable - rename one of them" % name
                )
            mangled = "%s__%s" % (scope.mangled, name)
            _unique(group, mangled)
            scope.renames[name] = mangled
        for lst in _stmt_lists(st):
            _declare(lst, scope, group)


def _lookup(scopes, name):
    """The mangled name of the nested def `name`, innermost function
    first: `b` inside `a` is a's `b`, never a sibling's. A function in
    between that binds the name decides the other way: there the name is
    its variable, and a use further in is that local or a capture of it
    - never the nested def declared further out."""
    for scope in reversed(scopes):
        if name in scope.renames:
            return scope.renames[name]
        if name in scope.bound:
            return None
    return None


def hoist_module(module):
    """Run the pass over ("module", stmts). Returns a new module node."""
    global_names = set(_BUILTIN_NAMES)
    for stmt in module[1]:
        if _is_node(stmt) and stmt[0] in ("func_def", "class_def"):
            global_names.add(stmt[1])
    # every name the module binds is a global, whatever statement binds
    # it - a loop target or a match capture read by a nested function is
    # no capture (only plain assignments were collected, so `for i in
    # ...` at module level made a nested function's `i` a "capture")
    _collect_assigned_names(module[1], global_names)

    taken = set()
    out = []
    for stmt in module[1]:
        if _is_node(stmt) and stmt[0] == "func_def":
            extra = []
            out.append(_hoist_def(stmt, None, False, global_names, taken, extra))
            out.extend(extra)  # right after the parent: registration order
        elif _is_node(stmt) and stmt[0] == "class_def":
            cls = stmt[1]
            body = []
            extra = []
            for m in stmt[3]:
                if _is_node(m) and m[0] == "func_def":
                    is_method = len(m[2]) > 0 and m[2][0] == "self"
                    body.append(_hoist_def(m, cls, is_method, global_names, taken, extra))
                else:
                    body.append(m)
            out.append((stmt[0], stmt[1], stmt[2], tuple(body)))
            out.extend(extra)
        else:
            out.append(stmt)
    return (module[0], tuple(out))


def _hoist_def(func_def, cls_name, is_method, global_names, taken, extra):
    """Hoist one (possibly method) def; append results to extra."""
    prefix = ("%s__%s" % (cls_name, func_def[1])) if cls_name else func_def[1]
    group = _Group(prefix, cls_name, is_method, global_names, taken)
    top = _Scope(prefix, _bound_names(func_def[2], func_def[3]), set())
    _declare(func_def[3], top, group)
    new_body = _rec(func_def[3], [top], set(), group)

    # transitive self-need fixpoint over the whole group
    needs = {}
    for h in group.hoisted:
        needs[h[1]] = _mentions_name(h[3], "self")
    changed = True
    while changed:
        changed = False
        for h in group.hoisted:
            if needs[h[1]]:
                continue
            callees = [m for m, v in needs.items() if v]
            if _calls_one_of(h[3], callees):
                needs[h[1]] = True
                changed = True
    needing = {m for m, v in needs.items() if v}

    final = []
    for h, outer in zip(group.hoisted, group.outers):
        mangled = h[1]
        body2 = _insert_self_calls(h[3], needing) if mangled in needing else h[3]
        if mangled in needing:
            cls_anno = (("name", cls_name) if cls_name else None)
            h = (
                h[0], mangled,
                ("self",) + tuple(h[2]),
                body2,
                (cls_anno,) + tuple(h[4]),
                h[5] if len(h) > 5 else None,
            )
        # capture check: free names must be globals, params, the
        # function's own locals, self, or sibling hoisted names within
        # the same group (calls already renamed to mangled names). A
        # name of an enclosing function is a capture even when a module
        # global shares it: in the source it means the enclosing local
        bound = _bound_names(h[2], h[3])
        _comprehension_names(h[3], bound)
        bound |= {"self"} | {g[1] for g in group.hoisted}
        free = set()
        _free_names(h[3], free)
        unbound = free - bound
        bad = sorted(unbound & outer) or sorted(unbound - group.global_names)
        if bad:
            raise HoistError(
                "nested function '%s' captures enclosing variable(s) "
                "%s; pass them as parameters (Rust nested-item "
                "semantics: no captures)" % (mangled, bad)
            )
        final.append(h)

    if is_method and needing:
        new_body = _insert_self_calls(new_body, needing)
    extra.extend(final)
    return func_def[0:3] + (new_body,) + func_def[4:]


def _rec(node, scopes, comp, group):
    """Rewrite one statement list / expression tree in place.

    A tuple with a string head is an IR node; any other list/tuple is a
    statement/argument sequence (rebuilt, Nones from extracted defs
    dropped). `scopes` is the chain of enclosing function scopes
    (innermost last) and `comp` the comprehension targets in lexical
    effect at this point."""
    if isinstance(node, (list, tuple)):
        if len(node) > 0 and isinstance(node[0], str):
            pass  # IR node - fall through to the opcode dispatch below
        else:
            items = []
            for x in node:
                r = _rec(x, scopes, comp, group)
                if r is not None:
                    items.append(r)
            return tuple(items) if isinstance(node, tuple) else items
    if not _is_node(node):
        return node
    op = node[0]
    scope = scopes[-1]

    if op == "func_def":
        # nested def: hoist under the name its scope declared for it
        mangled = scope.renames[node[1]]
        inner = _Scope(
            mangled, _bound_names(node[2], node[3]),
            scope.outer | scope.bound | comp,
        )
        _declare(node[3], inner, group)
        body = _rec(node[3], scopes + [inner], set(), group)
        group.hoisted.append(
            ("func_def", mangled, node[2], body, node[4],
             node[5] if len(node) > 5 else None)
        )
        group.outers.append(inner.outer)
        return None  # removed from the enclosing statement list

    if op == "lambda":
        group.counter += 1
        mangled = "%s__L%d" % (scope.mangled, group.counter)
        _unique(group, mangled)
        if _mentions_name(node[2], "self"):
            raise HoistError(
                "lambda capturing 'self' is not supported; use a nested def"
            )
        inner = _Scope(
            mangled, set(node[1]),
            scope.outer | scope.bound | comp,
        )
        lbody = _rec(node[2], scopes + [inner], set(), group)
        group.hoisted.append(
            ("func_def", mangled, node[1], (("return", lbody),),
             tuple(None for _ in node[1]), None)
        )
        group.outers.append(inner.outer)
        return ("funcref", mangled)

    if op in ("list_comp", "set_comp", "dict_comp"):
        # a target is bound, not read: it stays as written and joins the
        # names in lexical effect for what follows it (the iterable of a
        # later generator sees the earlier targets, the ifs their own)
        seen = set(comp)
        gens = []
        for gen in node[2] if isinstance(node[2], (list, tuple)) else ():
            iterv = _rec(gen[1], scopes, seen, group)
            names = set(seen)
            _target_names(gen[0], names)
            conds = gen[2] if len(gen) > 2 and isinstance(gen[2], (list, tuple)) else ()
            ifs = tuple(_rec(c, scopes, names, group) for c in conds)
            gens.append((gen[0], iterv, ifs))
            seen = names
        return (op, _rec(node[1], scopes, seen, group), tuple(gens))

    if op == "call" and _is_node(node[1]) and node[1][0] == "name":
        # a comprehension target in effect shadows a nested def like a
        # variable does
        mangled = None if node[1][1] in comp else _lookup(scopes, node[1][1])
        if mangled is not None:
            args = tuple(_rec(a, scopes, comp, group) for a in node[2])
            return ("call", ("name", mangled), args, node[3])

    if op == "name" and isinstance(node[1], str):
        # a hoisted function referenced as a VALUE (passed as an
        # argument): point at the mangled name; the typed backend
        # resolves funcref values statically. A name a nearer function
        # binds (or a comprehension target in effect) is a variable that
        # shadows the nested def - uses read the variable, never the
        # funcref (_lookup answers None for those)
        mangled = None if node[1] in comp else _lookup(scopes, node[1])
        if mangled is not None:
            return ("funcref", mangled)

    return tuple(_rec(x, scopes, comp, group) for x in node)


def _insert_self_calls(body, needing):
    """Second pass: prepend the self argument at direct call sites of
    self-needing hoisted functions (call sites already use mangled names).
    Descends through both IR nodes and statement lists."""
    if isinstance(body, (list, tuple)):
        if (
            len(body) >= 2
            and isinstance(body[0], str)
            and body[0] == "call"
            and isinstance(body[1], (list, tuple))
            and len(body[1]) == 2
            and body[1][0] == "name"
            and body[1][1] in needing
        ):
            return (
                body[0], body[1],
                (("name", "self"),)
                + tuple(_insert_self_calls(a, needing) for a in body[2]),
                body[3],
            )
        rebuilt = tuple(_insert_self_calls(x, needing) for x in body)
        return list(rebuilt) if isinstance(body, list) else rebuilt
    return body
