"""The converter's work grows with the program, not with its square.

A module of 2,000 functions and 2,000 module-level names converted for
105 s (2026-12-24). Four walks asked a growing list about each of its
names: `_late_module_names` (module statements x late names x the names
bound so far), `_func_call_reads` (every module name for every
function), the class scan of `_infer_assign_kinds` (it walked every
module statement again for every function while no class had been
found) and the functions' return kinds (rebuilt for every scope). With
the same questions put to dicts, or asked once, the module converts in
2.5 s to the same bytes.

The pins count the converter's own steps - string comparisons and
calls - never seconds.

    python3 -m pytest tests/test_compile_time.py -q
"""

import ast

import pytest


typed_codegen = pytest.importorskip("silu.typed_codegen")


class Counting(str):
    """A name that counts how many times a list was searched with it.
    A dict finds it by hash: no comparison."""

    comparisons = 0

    def __eq__(self, other):
        Counting.comparisons += 1
        return str.__eq__(self, other)

    __hash__ = str.__hash__


def _counted_names(node):
    """The IR tree (tuples from the generator) as lists, with every
    string but a node's tag turned into a Counting one."""
    if not isinstance(node, (list, tuple)):
        return node
    out = []
    for index, child in enumerate(node):
        if isinstance(child, str):
            out.append(child if index == 0 else Counting(child))
        elif isinstance(child, (list, tuple)):
            out.append(_counted_names(child))
        else:
            out.append(child)
    return out


def _module(functions, statements):
    """`statements` module-level names and `functions` functions, each
    reading one of the names; the functions are called after every name
    is bound: the shape of the slow module, and no name is late in it."""
    lines = [f"g{i} = {i}" for i in range(statements)]
    lines += [f"def f{i}(x):\n    return x + g{i}" for i in range(functions)]
    lines.append("print(f0(1), g0)")
    return "\n".join(lines) + "\n"


def _ir_of(source):
    """The IR of a source, its names counted: the whole tree."""
    from silu.ir_generator import SiluIRGenerator

    return _counted_names(SiluIRGenerator().visit(ast.parse(source)))


def _body_of(source):
    """The IR module's statement list (what the converter keeps as its
    module statement list)."""
    return _ir_of(source)[1]


def _functions_of(body):
    return [st[1] for st in body if isinstance(st, list) and st[0] == "func_def"]


N = 300


def test_late_module_names_does_not_search_a_list_per_name():
    """Every function reads a module name, so every module statement
    asked `assigned` and `out` (two lists) about every one of them."""
    body = _body_of(_module(N, N))
    Counting.comparisons = 0
    late = typed_codegen._late_module_names(body, _functions_of(body), False)
    assert late == []
    # every name is bound before the call: none is late
    # N names looked for in the lists of bound and read names is the
    # irreducible N x N; the walks that were removed cost N x N x N
    # (13,500,000 comparisons here)
    assert Counting.comparisons < 5 * N * N, Counting.comparisons


def test_the_call_reads_do_not_search_a_list_per_module_name():
    """`shadow` (a list) received every name the module binds, for every
    function, each append searching the whole list again."""
    body = _body_of(_module(N, N))
    bound = [st[1] for st in body if isinstance(st, list) and st[0] == "assign"]
    Counting.comparisons = 0
    table = typed_codegen._module_call_reads(body, _functions_of(body), [], bound)
    assert len(table) == N
    # each function reads its own module name and calls nothing
    assert table[_functions_of(body)[7]] == [["g7"], [], False]
    assert Counting.comparisons < 5 * N * N, Counting.comparisons


def test_the_walks_still_answer_what_they_answered():
    """The pins above are worth nothing if the walks answer differently.
    A name is late when a function that reads it is called at a module
    statement no assignment is sure to have reached; they come back in
    the order the functions read them."""
    def late_of(source, fns):
        return typed_codegen._late_module_names(_body_of(source), fns, False)

    # every name is bound before the call
    assert late_of(_module(3, 3), ["f0", "f1", "f2"]) == []
    # b is bound on one branch only; a and d are bound only later
    assert late_of(
        "print(f(1))\n"
        "a = 1\n"
        "if c:\n"
        "    b = 2\n"
        "c = 3\n"
        "d = 4\n"
        "\n"
        "def f(x):\n"
        "    return x + b + a + d\n",
        ["f"],
    ) == ["b", "a", "d"]
    # f reads no module name itself; the function it calls does
    assert late_of(
        "def f(x):\n"
        "    return x + g(x)\n"
        "\n"
        "def g(x):\n"
        "    return x + late\n"
        "\n"
        "print(f(1))\n"
        "late = 1\n",
        ["f", "g"],
    ) == ["late"]
    # a callee this walk cannot follow may read any name the functions
    # read (a name no function reads is not a candidate at all)
    assert late_of(
        "def f(x):\n"
        "    h = x\n"
        "    return h(1) + used\n"
        "\n"
        "print(f(len))\n"
        "used = 1\n"
        "other = 2\n",
        ["f"],
    ) == ["used"]


def _convert(tree):
    from silu.ir_utils import ir_to_json
    from silu.typed_codegen import TypedCodegen

    return TypedCodegen().convert(ir_to_json(tree))


def test_the_functions_return_kinds_are_read_once(monkeypatch):
    """`_infer_assign_kinds` rebuilt the table of annotated return kinds
    for every scope: functions x functions reads of an annotation."""
    calls = []
    original = typed_codegen.TypedCodegen._annotation_kind

    def counting(self, node):
        calls.append(1)
        return original(self, node)

    monkeypatch.setattr(typed_codegen.TypedCodegen, "_annotation_kind", counting)
    _convert(_ir_of(_module(N, N)))
    # each scope still reads its own statements' and parameters'
    # annotations (a few per function) and the table is N reads once;
    # it was N reads per scope: 2 x N x N (180,000 here)
    assert len(calls) < 12 * N, len(calls)


def test_the_class_scan_walks_the_module_once(monkeypatch):
    """While no class had been found in a module, every function made
    `_infer_assign_kinds` walk every module statement again."""
    visited = []
    original = typed_codegen.TypedCodegen._detach_annos

    def counting(self, stmts, kinds, classes):
        if isinstance(stmts, (list, tuple)):
            visited.append(len(stmts))
        return original(self, stmts, kinds, classes)

    monkeypatch.setattr(typed_codegen.TypedCodegen, "_detach_annos", counting)
    _convert(_ir_of(_module(N, N)))
    # each function's own two statements, a few times over, and the
    # module's 2N statements once; it was the module once per function
    # scope (2 x N x 2N = 360,000 here)
    assert sum(visited) < 30 * N, sum(visited)


def test_a_class_the_signature_pass_records_later_is_still_found():
    """The class scan asks again while nothing has been found, because
    the tables it asks grow: a class the signature inference records
    after the first ask (`h = make_box()`: a function known to answer
    an instance) must reach the scopes asked after that."""
    body = _body_of(_module(1, 0))
    first = [st for st in body if isinstance(st, list) and st[0] == "func_def"][0]
    body_of_f = first[3]
    # the function's body, with `h = make_box()` in front of its return
    assign = [
        st for st in _body_of("h = make_box()\n") if st[0] == "assign"
    ][0]
    body_of_f.insert(0, assign)
    codegen = typed_codegen.TypedCodegen()
    codegen._module_stmt_list = body
    codegen.function_defs = {"f0": first}
    codegen._call_ret_class = {}
    codegen._infer_assign_kinds(first[3], {"x": "i64"})
    assert dict(codegen._scope_class_names) == {}
    # the signature inference records make_box's class
    codegen._call_ret_class["make_box"] = "Box"
    codegen._infer_assign_kinds(first[3], {"x": "i64"})
    assert dict(codegen._scope_class_names) == {"h": "Box"}
