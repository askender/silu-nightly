"""Cross-file imports for Silu (Rust `mod` shape).

`import foo` reads foo.si next to the importing file, recursively
expands its own imports, and inlines its top-level statements at the
import position. References `foo.X` rewrite to the plain name `X`.
`from foo import a, b` inlines the same way and leaves a/b directly
usable; `import foo as f` aliases. `from foo import a as b` is
rejected: inlining binds a under its own name, never the alias.

Imports nested inside function/class bodies (Python's deferred-import
syntax) hoist to compile time the same way: the module inlines at
module level, before the top-level statement enclosing the import,
and the in-body import statement becomes `pass` - a no-op for every
backend. Observable behaviour matches CPython running the same source
against twin .py modules (the call works either way).

Every file is inlined once (diamond imports are safe); a cycle or a
missing .si file is a compile error. Names that do not resolve to a
.si file (os, sys, ...) keep their import node untouched so the
backends keep ignoring them.

The expansion is a pure front-end desugar: the IR handed to every
backend is indistinguishable from a single-file program. Because the
modules share one namespace afterwards, a name bound at module level by
two files (the importer and a module, or two modules) is a compile
error: in Python they are distinct (`m1.total` and `m2.total`), in the
inlined program one would silently replace the other.

Every file - the entry file and each imported module - goes through
the same choke point (_parse_file): CPython's parser, then the token
rules and two rule tables. The interpreter's own table
(interpreter._reject_outside_subset) is what no plane can run; the
front end's (_reject_untranslatable) is what the interpreter runs like
CPython but no compiler translates correctly - for/else, a
comparison chain with `in`, an integer literal beyond i64. The
self-hosted and Rust front ends refuse both at parse time. The choke
point used to see the entry file alone, so `import a` carried a
default parameter value, a `;` or a `for ... else` into the IR
unchecked.

`a.X` becomes `X` only where `a` is the module. A function that binds
`a` itself - a parameter or a local named like the module, a lambda
parameter, a comprehension target - shadows it there exactly as in
Python, and `a.X` stays an attribute of that variable. (The rewrite
used to be scope-blind: with `import a` in the file, every `a.X` in
the file became the module's `X`, so `def h(a: Q) -> int: return
a.n` answered the module's `n` for every argument.) A file that binds
the name again at MODULE level (`import a` and later `a = 1`) is
refused: the module-level `a` is then one name standing for two
things over time, which the inlined program cannot express.

The name `a` is the module only in the files that import it. The
rewrite is per file, with the names that file's own import statements
bind: `import a` binds `a`, `import a as f` binds `f` alone, and
`from a import x` binds nothing but `x`. A module one file imports is
not a name in another file - `d.X` there is an attribute of an unbound
name, a NameError as in Python - and a file's statements are rewritten
against that file's imports alone, never against an alias of a file
that imported it. (The rewrite used to run once over the inlined
program, with every alias of every file.) An import nested in a
function body hoists, so its name counts for the whole file it is
written in.
"""

import ast
import os
from typing import Optional, Tuple

_I64_MIN = -(2 ** 63)
_I64_MAX = 2 ** 63 - 1


class ImportError_(Exception):
    pass


def _exports_of(tree: ast.Module) -> set:
    names = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    names.add(target.id)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
    return names


def _claim_names(bound: dict, names: set, label: str) -> None:
    """Register the module-level names of one file; refuse a name two
    files bind (`bound` maps an already registered name to its file)."""
    for name in sorted(names):
        if name in bound:
            raise SyntaxError(
                f"import collision: the name '{name}' is bound at module "
                f"level in both {bound[name]} and {label}; imported files "
                f"are inlined into one module, so their module-level "
                f"names must differ")
        bound[name] = label


def _reject_alias_reuse(name, own: set, node) -> None:
    """The name of a module this file imports is one the same file
    binds at module level (`import a` and a later `a = 1`). After the
    inlining there is one module-level `a`; as the alias it is never
    read (every `a.X` became `X`), as the variable it would be read
    where Python still reads the module. Refuse, in the words every
    front end uses."""
    if name in own:
        raise SyntaxError(
            f"import alias reused: the name '{name}' names an imported "
            f"module and is bound again at module level (line "
            f"{getattr(node, 'lineno', '?')}); imported files are "
            f"inlined into one module, so that name cannot also be a "
            f"variable")


# the modules a `from` import reaches without a .si file next to the
# importing file: the C ABI (`from c import f`), and the compiler
# directive `from __future__ import ...`, which the self-hosted sources
# carry and no backend reads. Every other import resolves to a .si file
# or is refused where it stands (2026-12-23): it used to be left in
# place as a "builtin/foreign module", the program ran on without the
# module, and the first use of its name failed as a NameError.
_KNOWN_FROM_MODULES = ("c", "__future__")

_RELATIVE_IMPORT = ("relative imports are not part of Silu: a module is "
                    "a .si file next to the importing file")


def _missing_module(name: str) -> str:
    """Why an import of `name` is refused. The same words on the three
    front ends (the hand-written ones print them after
    `M4 import error: `), so a test can ask for them by one needle."""
    text = (f"import of '{name}': there is no {name}.si next to the "
            f"importing file, and Silu has no module of that name "
            f"(CPython: ModuleNotFoundError: No module named '{name}')")
    if name == "c":
        text += "; the C functions are declared with 'from c import ...'"
    return text


def _refuse_import(text: str, node, front_end: bool) -> None:
    """The compilers refuse the import here, naming the module. The
    interpreter keeps the node and raises ModuleNotFoundError when
    execution reaches it - as CPython does, and only then."""
    if front_end:
        raise SyntaxError(f"{text} (line {getattr(node, 'lineno', '?')})")


def _resolve_import_node(node, base_dir: str, seen: set, stack: tuple,
                         aliases: dict, bound: dict, own: set,
                         front_end: bool, visible: set):
    """Resolve one Import/ImportFrom node against .si modules. `visible`
    collects the names the importing file's own statements may write
    `name.X` for (what an `import` statement binds; a from-import binds
    no module name).

    Returns (spliced, replacement): spliced holds the top-level nodes
    to inline for resolved modules; replacement is the node to keep at
    the original position (None when every spec resolved, i.e. the
    import is fully consumed - nested callers substitute pass)."""
    if isinstance(node, ast.ImportFrom) and not (
            node.level == 0 and node.module == "c"):
        # `from m import x as y`: inlining leaves x under its own name,
        # so the alias y is never bound. The alias used to be dropped
        # here and in the self-hosted and Rust front ends alike - all
        # three emitted a use of an unknown `y` and the program failed
        # downstream. Silu has no renaming from-import; the three front
        # ends reject it. The one that honors an alias is the external
        # C-ABI form, `from c import fn as a`.
        if any(a.asname is not None for a in node.names):
            raise SyntaxError(
                "'from ... import ... as ...' is not part of Silu "
                f"(line {getattr(node, 'lineno', '?')})")
    if isinstance(node, ast.Import):
        specs = [(a.name, a.asname or a.name, None) for a in node.names]
    elif (isinstance(node, ast.ImportFrom) and node.level == 0
          and node.module != "c"):
        # third slot: the alias a kept node has to carry onwards. `c` is
        # the C-ABI module and never inlines, file c.si or not - the
        # self-hosted and Rust front ends bind it as c_extern outright
        specs = [(node.module, a.name, a.asname) for a in node.names]
    else:
        if isinstance(node, ast.ImportFrom) and node.level != 0:
            _refuse_import(_RELATIVE_IMPORT, node, front_end)
        return [], node
    remaining = []
    spliced = []
    for module_name, alias, source_alias in specs:
        if not module_name or "." in module_name:
            _refuse_import(
                f"import of '{module_name}': a Silu module is a single name "
                f"- a .si file next to the importing file; dotted names "
                f"are not part of Silu", node, front_end)
            remaining.append((module_name, alias, source_alias))
            continue
        path = os.path.join(base_dir, module_name + ".si")
        if not os.path.exists(path):
            if not (isinstance(node, ast.ImportFrom)
                    and module_name in _KNOWN_FROM_MODULES):
                _refuse_import(_missing_module(module_name), node, front_end)
            remaining.append((module_name, alias, source_alias))
            continue
        path = os.path.abspath(path)
        # `import a as f` binds f; `from a import x` binds nothing here,
        # but the module name is registered as an alias all the same
        _reject_alias_reuse(
            alias if isinstance(node, ast.Import) else module_name,
            own, node)
        if path in stack:
            chain = " -> ".join(
                os.path.basename(p) for p in (*stack, path)
            )
            raise ImportError_(f"import cycle: {chain}")
        if path not in seen:
            seen.add(path)
            with open(path, "r", encoding="utf-8") as handle:
                sub_source = handle.read()
            label = os.path.basename(path)
            sub_tree = _parse_file(sub_source, path, front_end)
            _claim_names(bound, _file_scope_names(sub_tree), label)
            _expand(
                sub_tree, os.path.dirname(path), seen,
                (*stack, path), aliases, bound, front_end,
            )
            spliced.extend(sub_tree.body)
            sub_exports = _exports_of(sub_tree)
            aliases.setdefault(module_name, set()).update(sub_exports)
        # record the alias even when the module was already inlined:
        # a second import under a new name still needs foo.X rewriting
        if alias != module_name:
            aliases.setdefault(alias, set()).update(aliases[module_name])
        if isinstance(node, ast.Import):
            visible.add(alias)
    if not remaining:
        return spliced, None
    if isinstance(node, ast.Import):
        node.names = [
            ast.alias(name=m, asname=(a if a != m else None))
            for m, a, _source_alias in remaining
        ]
    else:
        # keep the alias. `from c import fn as f` always lands here (c is
        # never a .si module) and the backends bind f; rebuilt without
        # it, the IR declared fn under its own name and every use of f
        # was an unknown name - in the interpreter and in every compiled
        # plane, while the self-hosted and Rust front ends bound f.
        node.names = [
            ast.alias(name=a, asname=source_alias)
            for _m, a, source_alias in remaining
        ]
    return spliced, node


class _PassSubstitutor(ast.NodeTransformer):
    """Turn fully-consumed nested import statements into pass."""

    def __init__(self, consumed: set):
        self.consumed = consumed

    def visit_Import(self, node):
        if id(node) in self.consumed:
            return ast.copy_location(ast.Pass(), node)
        return node

    def visit_ImportFrom(self, node):
        if id(node) in self.consumed:
            return ast.copy_location(ast.Pass(), node)
        return node


def _hoist_nested_imports(tree: ast.Module, base_dir: str, seen: set,
                          stack: tuple, aliases: dict, bound: dict,
                          own: set, front_end: bool, visible: set) -> None:
    """Hoist .si imports found inside function/class bodies: splice the
    module at module level before the enclosing top-level statement;
    substitute the in-body import with pass. The imports that need no
    file (`from c import ...`, `from __future__ import ...`) keep their
    nodes; any other is refused (front_end) or left for the interpreter
    to raise on."""
    inserts = {}
    consumed_by_stmt = {}
    for i, stmt in enumerate(tree.body):
        consumed = set()
        for sub in ast.walk(stmt):
            if not isinstance(sub, (ast.Import, ast.ImportFrom)):
                continue
            spliced, replacement = _resolve_import_node(
                sub, base_dir, seen, stack, aliases, bound, own, front_end,
                visible,
            )
            if spliced:
                inserts.setdefault(i, []).extend(spliced)
            if replacement is None:
                consumed.add(id(sub))
            # partial resolution mutated sub.names in place
        if consumed:
            consumed_by_stmt[i] = consumed
    if not inserts and not consumed_by_stmt:
        return
    for i, consumed in consumed_by_stmt.items():
        _PassSubstitutor(consumed).visit(tree.body[i])
    if inserts:
        new_body = []
        for i, stmt in enumerate(tree.body):
            new_body.extend(inserts.get(i, []))
            new_body.append(stmt)
        tree.body = new_body


def _expand(tree: ast.Module, base_dir: str, seen: set, stack: tuple,
            aliases: dict, bound: dict, front_end: bool) -> None:
    """Splice imported .si files into tree.body in place; record
    alias -> exported-names in aliases; rewrite this file's own
    statements with the names its own imports bind."""
    # this file's own module-level names, taken before anything is
    # spliced into it: the alias-reuse check is about this file alone
    own = _file_scope_names(tree)
    # and its own statements, by identity: what gets spliced in is
    # another file's, already rewritten against that file's imports
    own_nodes = {id(node) for node in tree.body}
    visible = set()
    new_body = []
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            spliced, replacement = _resolve_import_node(
                node, base_dir, seen, stack, aliases, bound, own, front_end,
                visible,
            )
            new_body.extend(spliced)
            if replacement is not None:
                new_body.append(replacement)
        else:
            new_body.append(node)
    tree.body = new_body
    _hoist_nested_imports(tree, base_dir, seen, stack, aliases, bound, own,
                          front_end, visible)
    if visible:
        rewriter = _AliasRewriter({name: aliases[name] for name in visible})
        for index, node in enumerate(tree.body):
            if id(node) in own_nodes:
                tree.body[index] = rewriter.visit(node)


def _pattern_names(pattern, names: set) -> None:
    """Names a match pattern captures."""
    if isinstance(pattern, (ast.MatchAs, ast.MatchStar)):
        if pattern.name is not None:
            names.add(pattern.name)
    elif isinstance(pattern, ast.MatchMapping):
        if pattern.rest is not None:
            names.add(pattern.rest)
    if isinstance(pattern, ast.MatchOr):
        for p in pattern.patterns:
            _pattern_names(p, names)
    elif isinstance(pattern, ast.MatchSequence):
        for p in pattern.patterns:
            _pattern_names(p, names)
    elif isinstance(pattern, ast.MatchClass):
        for p in pattern.patterns:
            _pattern_names(p, names)
        for p in pattern.kwd_patterns:
            _pattern_names(p, names)


def _scope_bound_names(func) -> set:
    """What one function (or lambda) binds in its own, function-wide
    scope - the hoist pass's definition (nested_hoist._bound_names) on
    the AST: its parameters, assignment, loop and `with ... as`
    targets, match captures. Not what a nested def, lambda or
    comprehension binds: those are scopes of their own."""
    names = {a.arg for a in func.args.args}
    todo = list(func.body)
    while todo:
        node = todo.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                             ast.ClassDef, ast.Lambda, ast.comprehension)):
            continue
        if isinstance(node, ast.Assign):
            for target in node.targets:
                _target_names(target, names)
        elif isinstance(node, (ast.AnnAssign, ast.AugAssign, ast.For,
                               ast.AsyncFor)):
            _target_names(node.target, names)
        elif isinstance(node, (ast.With, ast.AsyncWith)):
            for item in node.items:
                _target_names(item.optional_vars, names)
        elif isinstance(node, ast.match_case):
            _pattern_names(node.pattern, names)
        todo.extend(ast.iter_child_nodes(node))
    return names


class _AliasRewriter(ast.NodeTransformer):
    """foo.X -> X for imported aliases (attribute access only), in every
    scope that does not bind `foo` itself.

    `shadowed` names the aliases the current scope - or a function
    enclosing it - binds as a variable: there `foo.X` is an attribute
    of that variable and stays what it is."""

    def __init__(self, aliases: dict, shadowed: frozenset = frozenset()):
        self.aliases = aliases
        self.shadowed = shadowed

    def _inner(self, bound: set) -> "_AliasRewriter":
        """The rewriter of a scope nested in this one."""
        return _AliasRewriter(
            self.aliases, self.shadowed | (bound & self.aliases.keys())
        )

    def visit_Attribute(self, node: ast.Attribute):
        self.generic_visit(node)
        if (
            isinstance(node.value, ast.Name)
            and node.value.id in self.aliases
            and node.value.id not in self.shadowed
            and node.attr in self.aliases[node.value.id]
        ):
            return ast.copy_location(
                ast.Name(id=node.attr, ctx=node.ctx), node
            )
        return node

    def visit_FunctionDef(self, node):
        # decorators, annotations: evaluated where the def stands
        node.decorator_list = [self.visit(d) for d in node.decorator_list]
        node.args = self.visit(node.args)
        if node.returns is not None:
            node.returns = self.visit(node.returns)
        inner = self._inner(_scope_bound_names(node))
        node.body = [inner.visit(stmt) for stmt in node.body]
        return node

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Lambda(self, node: ast.Lambda):
        node.args = self.visit(node.args)
        inner = self._inner({a.arg for a in node.args.args})
        node.body = inner.visit(node.body)
        return node

    def _comprehension(self, node, fields):
        """`fields`: the attributes holding the element expressions.
        The first iterable is evaluated where the comprehension stands;
        the targets, the conditions and the elements live inside it."""
        node.generators[0].iter = self.visit(node.generators[0].iter)
        names = set()
        for gen in node.generators:
            _target_names(gen.target, names)
        inner = self._inner(names)
        for gen in node.generators[1:]:
            gen.iter = inner.visit(gen.iter)
        for gen in node.generators:
            gen.ifs = [inner.visit(cond) for cond in gen.ifs]
        for field in fields:
            setattr(node, field, inner.visit(getattr(node, field)))
        return node

    def visit_ListComp(self, node: ast.ListComp):
        return self._comprehension(node, ("elt",))

    visit_SetComp = visit_ListComp
    visit_GeneratorExp = visit_ListComp

    def visit_DictComp(self, node: ast.DictComp):
        return self._comprehension(node, ("key", "value"))


# directory of the file being compiled (set by the CLI); --source
# stdin programs have no import surface
SOURCE_DIR = "."


def _reject_semicolons(source: str) -> None:
    """Silu has no `;` statement separators. CPython's ast would
    accept them (the Python plane rides ast.parse), while the
    self-hosted and Rust front ends reject - pin the strict subset
    at the shared parse choke point. Error path only: no accepted
    program's IR changes; separators inside strings/comments are
    untouched (tokenize-based scan)."""
    import io
    import tokenize

    try:
        for tok in tokenize.generate_tokens(io.StringIO(source).readline):
            if tok.type == tokenize.OP and tok.string == ";":
                raise SyntaxError(
                    f"; statement separators are not part of Silu "
                    f"(line {tok.start[0]})"
                )
    except tokenize.TokenError:
        pass  # let ast.parse produce the real diagnostic


def _repeated_keyword(call: ast.Call):
    """The name a call passes twice (`f(a=1, a=2)`), else None. CPython
    refuses it as a SyntaxError; the IR keeps a call's keywords in a
    dict, so the first value used to vanish without a trace."""
    seen = set()
    for keyword in call.keywords:
        if keyword.arg is not None and keyword.arg in seen:
            return keyword.arg
        seen.add(keyword.arg)
    return None


def _target_names(target: ast.AST, names: set) -> None:
    """Names an assignment/for target binds (subscript and attribute
    targets bind nothing)."""
    if isinstance(target, ast.Name):
        names.add(target.id)
    elif isinstance(target, (ast.Tuple, ast.List)):
        for elt in target.elts:
            _target_names(elt, names)


def _file_scope_names(tree: ast.Module) -> set:
    """Names a file binds in its own module scope, as far as the
    inlined program is concerned. Import statements are left out:
    `import m` binds nothing the IR names, a from-import of an inlined
    module binds that module's own names, and one kept in the tree
    (`from c import ...`, `from __future__ import ...`) binds none of
    the inlined program's."""
    names = set()

    def walk(node):
        if isinstance(node, ast.Import):
            return
        if isinstance(node, ast.ImportFrom):
            return
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                             ast.ClassDef)):
            names.add(node.name)
            return  # its body is another scope
        if isinstance(node, (ast.comprehension, ast.Lambda)):
            return
        if isinstance(node, ast.Assign):
            for target in node.targets:
                _target_names(target, names)
        elif isinstance(node, (ast.AnnAssign, ast.AugAssign, ast.For,
                               ast.AsyncFor)):
            _target_names(node.target, names)
        for child in ast.iter_child_nodes(node):
            walk(child)

    for stmt in tree.body:
        walk(stmt)
    return names


def _has_named_escape(text: str) -> bool:
    """A named escape (`backslash N {`), i.e. preceded by an odd number of
    backslashes (`"\\\\N{"` is a backslash and the letter N)."""
    i = text.find("N{")
    while i >= 0:
        j = i - 1
        backslashes = 0
        while j >= 0 and text[j] == "\\":
            backslashes += 1
            j -= 1
        if backslashes % 2 == 1:
            return True
        i = text.find("N{", i + 2)
    return False


def _reject_string_token(tok) -> None:
    """Named escapes (`backslash N {name}`): CPython decodes them, the
    hand-written lexers refuse.
    refuse."""
    text = tok.string
    quotes = (i for i in (text.find("'"), text.find('"')) if i >= 0)
    prefix = text[:min(quotes)]
    if "r" not in prefix.lower() and _has_named_escape(text):
        raise SyntaxError(
            f"'\\N{{...}}' escapes are not part of Silu "
            f"(line {tok.start[0]})"
        )


def _reject_source_tokens(source: str) -> None:
    """Token-level forms CPython 3.12 takes that Silu has no lexer for.
    The self-hosted and Rust front ends refuse all of them at lex time;
    pin them here so no plane accepts them.

    - identifiers outside ASCII
    - named escapes (`backslash N {name}`)
    - f-string syntax from PEP 701: a nested f-string, a comment, a line
      break or a backslash inside the braces, a string literal quoted
      like the enclosing f-string (`f"{d["k"]}"`)
    """
    import io
    import tokenize

    fstring_start = getattr(tokenize, "FSTRING_START", None)  # 3.12+
    fstring_end = getattr(tokenize, "FSTRING_END", None)
    # [quote, is_triple_quoted, brace_depth] per open f-string
    stack = []
    last_end_line = 1

    def refuse(what, line):
        raise SyntaxError(
            f"f-string syntax that needs Python 3.12 ({what}) is not part "
            f"of Silu (line {line})"
        )

    try:
        for tok in tokenize.generate_tokens(io.StringIO(source).readline):
            if tok.type == tokenize.NAME and not tok.string.isascii():
                raise SyntaxError(
                    f"non-ASCII identifiers are not part of Silu "
                    f"(line {tok.start[0]})"
                )
            if tok.type == tokenize.STRING:
                _reject_string_token(tok)
            if fstring_start is None:  # before 3.12 ast.parse refuses these
                continue
            if tok.type == fstring_start:
                if stack and stack[-1][2] > 0:
                    refuse("a nested f-string", tok.start[0])
                quote = tok.string[-1]
                stack.append([quote, tok.string.endswith(quote * 3), 0])
            elif tok.type == fstring_end:
                if stack:
                    stack.pop()
            elif stack:
                top = stack[-1]
                if tok.type == tokenize.OP and tok.string == "{":
                    top[2] += 1
                elif tok.type == tokenize.OP and tok.string == "}":
                    top[2] -= 1
                elif top[2] > 0:
                    if tok.type == tokenize.COMMENT:
                        refuse("a comment inside the braces", tok.start[0])
                    if tok.start[0] != last_end_line:
                        refuse("a line break inside the braces",
                               tok.start[0])
                    if (tok.type == tokenize.STRING and not top[1]
                            and tok.string[-1] == top[0]):
                        refuse("a string quoted like the f-string",
                               tok.start[0])
            last_end_line = tok.end[0]
    except tokenize.TokenError:
        # the tokenizer cannot read every f-string CPython 3.12 takes
        # (a backslash inside the braces); ast.parse decides whether
        # the file is malformed at all
        pass


def _reject_for_else(tree: ast.AST) -> None:
    """The interpreter runs for/else like CPython; the compilers have
    no lowering for it, so the front ends refuse it."""
    for node in ast.walk(tree):
        if isinstance(node, (ast.For, ast.AsyncFor)) and node.orelse:
            raise SyntaxError(
                f"'else' on a {type(node).__name__.lower()} loop is not "
                f"part of Silu (line {getattr(node, 'lineno', '?')})"
            )


def _reject_parenthesized_i64_min(tree: ast.AST, source: str) -> None:
    """`-9223372036854775808` is the one out-of-range literal every
    front end folds into the i64 minimum. CPython's parser forgets the
    parentheses, so `-(9223372036854775808)` looks the same; the
    hand-written lexers refuse that spelling."""
    lines = source.splitlines()
    for node in ast.walk(tree):
        operand = getattr(node, "operand", None)
        if (isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub)
                and isinstance(operand, ast.Constant)
                and isinstance(operand.value, int)
                and not isinstance(operand.value, bool)
                and operand.value == 2 ** 63):
            line = lines[operand.lineno - 1]
            if operand.col_offset == 0 or line[operand.col_offset - 1] != "-":
                raise SyntaxError(
                    f"integer literal out of i64 range: {operand.value} "
                    f"(line {operand.lineno})"
                )


def _mark_one_line_else(tree: ast.AST, source: str) -> None:
    """`if x: ... / else: pass`: an else arm whose first statement
    shares the line of the `else` keyword. CPython's parser records
    no position for the keyword; the statement's first source line
    starting with `else` is the whole test."""
    lines = source.splitlines()
    for node in ast.walk(tree):
        if (isinstance(node, ast.If) and node.orelse
                and not isinstance(node.orelse[0], ast.If)):
            first = node.orelse[0]
            line = lines[first.lineno - 1] if first.lineno <= len(lines) else ""
            if line.lstrip().startswith("else"):
                node._silu_one_line_else = True


def _flat_names(target: ast.AST) -> bool:
    """A for-loop or comprehension target every compiler binds: a
    name, or a non-empty tuple of names. The interpreter binds more
    (a nested tuple in a comprehension, an empty one in a for loop)."""
    return isinstance(target, ast.Name) or (
        isinstance(target, ast.Tuple) and bool(target.elts)
        and all(isinstance(elt, ast.Name) for elt in target.elts)
    )


# ---- the module's own layout ----
# Three refusals are relations between statements - a def knows
# neither the statement it sits in nor the def that follows it - and
# the per-node table below sees one node at a time. _flag_module_layout
# walks the statements the module itself runs and flags each offending
# node with its message; the table answers a flag first. The hand-written
# front ends run the same walk over their parsed module.
#
# The same goes for the name `fmt`: every f-string is one call of it in
# the IR, and nothing downstream tells that call from a call of a
# function or variable of the program that happens to be called `fmt`
# (the converter answers the builtin for both). So the front ends refuse
# every program in which the two could differ - where the module binds
# the name and the program calls it, where a function calls it and has
# a parameter or variable of that name, and where a nested function of
# that name sits in a function with an f-string. Only the AST (and the
# hand-written parsers, as they lower the f-string) knows which is
# which; a binding nobody calls stays legal.

_DEF_IN_CONTROL = (
    "a def inside a control-flow statement at module level is not "
    "compiled: define it on the module's top level"
)
_DEFINED_TWICE = "a {} '{}' is defined twice at module level"
_USED_BEFORE_DEF = (
    "'{}' is used at module level before its def statement: CPython "
    "raises NameError there"
)
_FMT_BOUND = (
    "'fmt' is bound at module level and called: the call reaches the "
    "function f-strings are compiled to, never what the module bound - "
    "rename it"
)
_FMT_CALLED = (
    "'fmt' is called in a function that has a parameter or a variable of "
    "that name: the call reaches the function f-strings are compiled to, "
    "never that parameter or variable - rename it"
)
_FMT_NESTED = (
    "the nested function 'fmt' is declared in a function with an "
    "f-string: every f-string there is compiled to a call of the name "
    "'fmt' and would reach the nested function - rename it"
)


def _scope_names(node: ast.AST, shadow: frozenset = frozenset()):
    """(name node, is a read) for every Name under node that the scope
    containing node evaluates or binds itself: not one under a lambda
    (its body is a function's), and inside a comprehension not one its
    own targets bind. An annotation is metadata, not a read."""
    if isinstance(node, (ast.Lambda, ast.FunctionDef, ast.AsyncFunctionDef,
                         ast.ClassDef)):
        return
    if isinstance(node, ast.AnnAssign):
        yield from _scope_names(node.target, shadow)
        if node.value is not None:
            yield from _scope_names(node.value, shadow)
        return
    if isinstance(node, (ast.ListComp, ast.SetComp, ast.GeneratorExp,
                         ast.DictComp)):
        for gen in node.generators:
            yield from _scope_names(gen.iter, shadow)
            shadow = shadow | _target_set(gen.target)
            for cond in gen.ifs:
                yield from _scope_names(cond, shadow)
        parts = ((node.key, node.value) if isinstance(node, ast.DictComp)
                 else (node.elt,))
        for part in parts:
            yield from _scope_names(part, shadow)
        return
    if isinstance(node, ast.Name):
        if node.id not in shadow:
            yield node, isinstance(node.ctx, ast.Load)
        return
    for child in ast.iter_child_nodes(node):
        yield from _scope_names(child, shadow)


def _target_set(target: ast.AST) -> set:
    names = set()
    _target_names(target, names)
    return names


def _imported_names(stmt: ast.AST) -> set:
    """The names an import statement binds (a dotted one as it is
    spelled: `import a.b` binds nothing a def can be named)."""
    if isinstance(stmt, ast.Import):
        return {a.asname or a.name for a in stmt.names}
    if isinstance(stmt, ast.ImportFrom):
        return {a.asname or a.name for a in stmt.names if a.name != "*"}
    return set()


def _flag_use(name: ast.Name, bound: frozenset, defs: set) -> None:
    if name.id in defs and name.id not in bound:
        name._silu_layout = _USED_BEFORE_DEF.format(name.id)


def _flag_uses(expr: ast.AST, bound: frozenset, defs: set) -> None:
    for name, is_read in _scope_names(expr):
        if is_read:
            _flag_use(name, bound, defs)


def _flag_fmt_binding(st: ast.AST, names, fmt_bindings: list) -> None:
    """A statement of the module's own scope that binds the name
    f-strings are compiled to: _flag_fmt_functions refuses it when the
    program also calls the name."""
    if "fmt" in names:
        fmt_bindings.append(st)


def _flag_layout_in(stmts, bound: frozenset, defs: set, defined: dict,
                    nested: bool, fmt_bindings: list) -> set:
    """The statements of one block of the module's own scope, in
    source order, with the names the statements before it bound; flags
    the offending nodes (see the comment above) and returns every name
    these statements bind."""
    binds = set()
    for st in stmts:
        if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef,
                           ast.ClassDef)):
            kind = "class" if isinstance(st, ast.ClassDef) else "function"
            if nested:
                st._silu_layout = _DEF_IN_CONTROL
            elif st.name in defined and ast.dump(defined[st.name][1]) != ast.dump(st):
                # a definition the same as the first changes nothing any
                # plane can answer (the flattened converter repeats its
                # five _builtin_ helpers); two different ones do
                st._silu_layout = _DEFINED_TWICE.format(kind, st.name)
            else:
                defined.setdefault(st.name, (kind, st))
            binds.add(st.name)
            _flag_fmt_binding(st, binds, fmt_bindings)
        elif isinstance(st, (ast.If, ast.While)):
            _flag_uses(st.test, bound, defs)
            binds |= _flag_layout_in(st.body, bound, defs, defined, True, fmt_bindings)
            binds |= _flag_layout_in(st.orelse, bound, defs, defined, True, fmt_bindings)
        elif isinstance(st, (ast.For, ast.AsyncFor)):
            _flag_uses(st.iter, bound, defs)
            target = _target_set(st.target)
            binds |= target
            _flag_fmt_binding(st, target, fmt_bindings)
            binds |= _flag_layout_in(st.body, bound | target, defs, defined,
                                      True, fmt_bindings)
            binds |= _flag_layout_in(st.orelse, bound | target, defs,
                                      defined, True, fmt_bindings)
        elif isinstance(st, ast.Match):
            _flag_uses(st.subject, bound, defs)
            for case in st.cases:
                captured = set()
                _pattern_names(case.pattern, captured)
                binds |= captured
                _flag_fmt_binding(st, captured, fmt_bindings)
                if case.guard is not None:
                    _flag_uses(case.guard, bound | captured, defs)
                binds |= _flag_layout_in(case.body, bound | captured, defs,
                                         defined, True, fmt_bindings)
        else:
            own = set()
            for name, is_read in _scope_names(st):
                if is_read:
                    _flag_use(name, bound, defs)
                else:
                    own.add(name.id)
            binds |= own | _imported_names(st)
            _flag_fmt_binding(st, binds, fmt_bindings)
        bound = bound | binds
    return binds


def _own_nodes(nodes):
    """Each node and everything under it that the scope containing it
    evaluates or binds itself: not inside a nested function or class,
    which is another scope."""
    stack = list(nodes)
    while stack:
        node = stack.pop()
        yield node
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                                 ast.Lambda, ast.ClassDef)):
            stack.extend(ast.iter_child_nodes(node))


def _scope_bound(func) -> set:
    """What a function's own scope binds: its parameters, and every
    name its body assigns, loops over, opens, captures in a match or
    imports - comprehension targets included, a nested function's names
    not."""
    args = func.args
    names = {a.arg for a in (*args.posonlyargs, *args.args, *args.kwonlyargs)}
    names.update(a.arg for a in (args.vararg, args.kwarg) if a is not None)
    body = [func.body] if isinstance(func, ast.Lambda) else func.body
    for node in _own_nodes(body):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            names.add(node.id)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names.update(_imported_names(node))
        elif isinstance(node, (ast.MatchAs, ast.MatchStar)):
            if node.name:
                names.add(node.name)
        elif isinstance(node, ast.MatchMapping) and node.rest:
            names.add(node.rest)
    return names


def _calls_fmt(node: ast.AST) -> bool:
    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id == "fmt")


def _flag_fmt_functions(tree: ast.AST, fmt_bindings: list) -> None:
    """Three ways a program's own `fmt` and the one f-strings are
    compiled to could differ, each refused. Inside every function (a
    method and a lambda too): a call of the name the program wrote
    where the function has a parameter or a variable of that name, and
    a nested function of that name in a function with an f-string
    anywhere in it. And a module that binds the name and calls it
    somewhere. An f-string is a JoinedStr here and a call of `fmt` in
    the IR: this is the one place the two can be told apart."""
    called = False
    for func in ast.walk(tree):
        if not isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef,
                                 ast.Lambda)):
            continue
        bound = "fmt" in _scope_bound(func)
        fstrings = any(isinstance(n, ast.JoinedStr) for n in ast.walk(func))
        body = [func.body] if isinstance(func, ast.Lambda) else func.body
        for node in _own_nodes(body):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.name == "fmt" and fstrings:
                    node._silu_layout = _FMT_NESTED
            elif _calls_fmt(node):
                called = True
                if bound:
                    node._silu_layout = _FMT_CALLED
    if any(_calls_fmt(node) for node in _own_nodes(tree.body)):
        called = True
    if called:
        # a statement already flagged keeps its words: the hand-written
        # front ends raise their layout refusals in the same order
        for st in fmt_bindings:
            if getattr(st, "_silu_layout", None) is None:
                st._silu_layout = _FMT_BOUND


def _flag_module_layout(tree: ast.Module) -> None:
    defs = {st.name for st in tree.body
            if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef))}
    fmt_bindings = []
    _flag_layout_in(tree.body, frozenset(), defs, {}, False, fmt_bindings)
    _flag_fmt_functions(tree, fmt_bindings)

def _front_end_refusal(node: ast.AST) -> Optional[Tuple[type, str]]:
    """(error class, message) to raise on node, or None: what the
    Python front end refuses beyond the interpreter's own table
    (interpreter._refusal).

    Every construct here is one CPython and the interpreter run
    correctly and no compiler translated correctly - the program
    reached a compiler and answered something else (`[x for r in rs
    for x in r]`, `for xs[0] in ...`, `x **= 3` on the C backend), or
    reached it as something the hand-written parsers never read (a
    one-line suite, a type parameter). The self-hosted and Rust front
    ends refuse each of them at parse time: this table is what keeps
    the three front ends on one language. The interpreter does NOT run
    it - it stays the reference plane for everything it can execute.

    A node flagged by _flag_module_layout (a def inside one of the
    module's compound statements, a second def or class of a name the
    module's top level defined, a module-level read of a function the
    module defines further down; a binding of the name `fmt`, a call of
    it in a function that binds it, a nested function of that name in a
    function with an f-string) is answered first.
    """
    # the marker _flag_module_layout sets is a str: a mock node (or any
    # other object that manufactures attributes) is not a refusal
    flagged = getattr(node, "_silu_layout", None)
    if isinstance(flagged, str):
        return SyntaxError, flagged
    if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and getattr(
            node, "type_params", None):
        return SyntaxError, "type parameters ('def f[T]') are not part of Silu"
    if isinstance(node, (ast.If, ast.While, ast.For, ast.FunctionDef,
                         ast.ClassDef)) and node.body and (
            node.body[0].lineno == node.lineno):
        # `if x: pass`, `def f(): return 1`: CPython accepts, the
        # hand-written parsers refuse ("expected end of line")
        return SyntaxError, "one-line suites are not part of Silu"
    if isinstance(node, ast.If) and getattr(node, "_silu_one_line_else", False):
        # `else: pass` on the keyword's line: only the source shows it
        # (_mark_one_line_else sets the flag)
        return SyntaxError, "one-line suites are not part of Silu"
    if isinstance(node, ast.For):
        target = node.target
        if isinstance(target, ast.Tuple) and not target.elts:
            return NotImplementedError, (
                "Only simple names are supported in for-loop targets"
            )
    if isinstance(node, ast.comprehension) and not _flat_names(node.target):
        return TypeError, "unsupported comprehension target"
    if isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp,
                         ast.GeneratorExp)):
        if len(node.generators) != 1:
            # `[x for r in rs for x in r]` compiled to a wrong answer
            return SyntaxError, (
                "a comprehension with more than one 'for' clause is not "
                "part of Silu"
            )
        if isinstance(node, ast.GeneratorExp) and len(
                node.generators[0].ifs) > 1:
            return SyntaxError, (
                "a generator expression with more than one 'if' clause is "
                "not part of Silu"
            )
    if isinstance(node, ast.Compare) and len(node.ops) > 1 and any(
            not isinstance(op, (ast.Lt, ast.LtE, ast.Gt, ast.GtE,
                                ast.Eq, ast.NotEq))
            for op in node.ops):
        # the compiled planes evaluate `in`/`is` links eagerly
        return SyntaxError, (
            "'in'/'is' inside a comparison chain is not part of Silu"
        )
    if isinstance(node, ast.AugAssign) and isinstance(node.op, ast.Pow):
        # `x **= 3` compiled to a plain assignment on the C backend
        return SyntaxError, "the operator '**=' is not part of Silu"
    if isinstance(node, ast.Call):
        seen = set()
        for kw in node.keywords:
            if kw.arg in seen:
                # CPython: SyntaxError; the IR kept the last value only
                return SyntaxError, f"keyword argument repeated: {kw.arg}"
            seen.add(kw.arg)
    if isinstance(node, ast.Constant):
        value = node.value
        if value is Ellipsis:
            return SyntaxError, "'...' is not part of Silu"
        if isinstance(value, complex):
            return SyntaxError, "complex numbers are not part of Silu"
        if (isinstance(value, int) and not isinstance(value, bool)
                and not (_I64_MIN <= value <= _I64_MAX)):
            # the converters' own words (typed_codegen): every plane
            # names an i64 range the same way
            return SyntaxError, f"integer literal out of i64 range: {value}"
        if isinstance(value, str) and any(
                0xD800 <= ord(ch) <= 0xDFFF for ch in value):
            # no UTF-8 encoding exists for it
            return SyntaxError, "a lone surrogate character is not part of Silu"
    return None


def _reject_untranslatable(tree: ast.AST) -> None:
    """The front end's own table over the whole file, naming the first
    offender in source order (the interpreter's _reject_outside_subset
    over _front_end_refusal)."""
    _flag_module_layout(tree)
    offenders = []
    # `-9223372036854775808` is the i64 minimum; its operand is the one
    # out-of-range exception (the front ends fold the minus in)
    negated = {
        id(neg.operand) for neg in ast.walk(tree)
        if isinstance(neg, ast.UnaryOp) and isinstance(neg.op, ast.USub)
    }
    for node in ast.walk(tree):
        refusal = _front_end_refusal(node)
        if refusal is None:
            continue
        if (refusal[1].startswith("integer literal out of i64 range")
                and id(node) in negated and node.value == 2 ** 63):
            continue
        # ast.comprehension carries no position; its target does
        line = getattr(node, "lineno", None) or node.target.lineno
        offenders.append((line, *refusal))
    if offenders:
        # on one line, syntax the language lacks outranks a shape
        # restriction
        line, error, message = min(
            offenders,
            key=lambda offender: (offender[0], offender[1] is not SyntaxError),
        )
        raise error(f"{message} (line {line})")


def _parse_file(source: str, filename=None,
                front_end: bool = True) -> ast.Module:
    """One file through CPython's parser and the subset choke point -
    the entry file and every imported module alike, same words (the
    line number is the file's own).

    Token rules first (they need the source), then ast.parse, then the
    two rule tables: the front end's own (what it cannot translate)
    and the interpreter's (what no plane can run - the interpreter
    runs the same check before executing). `front_end=False` is the
    interpreter's road in (parse_with_imports): it keeps the
    interpreter's table alone, so the interpreter stays the reference
    plane for every program it can run."""
    _reject_semicolons(source)
    if front_end:
        _reject_source_tokens(source)
    tree = ast.parse(source, filename=filename) if filename else ast.parse(source)
    if front_end:
        _mark_one_line_else(tree, source)
        _reject_for_else(tree)
        _reject_parenthesized_i64_min(tree, source)
    from .interpreter import _reject_outside_subset
    _reject_outside_subset(tree)
    if front_end:
        _reject_untranslatable(tree)
    return tree


def expand_imports_tree(source: str, base_dir: str,
                        front_end: bool = True) -> ast.Module:
    """Expand .si imports in source; returns the merged AST. Line
    numbers keep each file's original positions (no re-parse).
    `front_end=False` parses for the interpreter (see _parse_file);
    the callers are the two interpreter entry points of the CLI."""
    base_dir = os.path.abspath(base_dir)
    tree = _parse_file(source, None, front_end)
    aliases: dict = {}
    bound: dict = {}
    _claim_names(bound, _file_scope_names(tree), "<main>")
    _expand(tree, base_dir, set(), (), aliases, bound, front_end)
    # unconditionally: partially-resolved import nodes get REBUILT
    # ast.alias children with no locations, and compile() requires
    # lineno on them even when no alias rewriting happened
    ast.fix_missing_locations(tree)
    return tree


def parse_with_imports(source: str, front_end: bool = True) -> ast.Module:
    return expand_imports_tree(source, SOURCE_DIR, front_end)
