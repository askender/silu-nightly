"""Names that collide, on every plane - after rattle's collisions test.

rattle renames the items of a program and requires each renaming to be
either refused for a collision or to behave as the original name did.
In Silu, collisions are a recurring class of defect: two sibling nested
functions hoisted to one name, a hoisted name meeting a module-level
one, a call of a user's `sum` that reached the builtin.

This file renames a user function to each of a list of dangerous names
and states, per name, who takes it and who refuses:

* TAKEN - the name is the user's: the interpreter and both compilers
  answer what CPython answers (CPython being run by the test), and the
  self-hosted and Rust front ends accept it;
* RESERVED - the front ends accept (they know nothing of what the
  converter will emit) and the converter refuses, naming the name: an
  emitted runtime symbol, a C symbol, a libm name that clang folds;
* the entry point - a module-level `main` with a parameter is refused
  by every Silu plane.

A name the converter refuses but that is missing from RESERVED turns
the test red, so a new refusal cannot arrive unclassified; so does a
listed name that is in fact taken.

Around nested functions: a second definition under one name, a hoisted
name meeting a module-level one, and a second module-level definition
are refused by name on every compiling plane, while the interpreter -
the reference plane, which is Python - runs the program as CPython
does.

Two names are refused where they used to answer something else. A
user `def fmt` was compiled and never called (the name is the one
f-strings are compiled to; RATTLE_PLAN B8) - refused by every front
end now, the whole family of it in `tests/test_reserved_fmt.py`. And a
nested function that shares its name with a parameter of its enclosing
function - a call of the name reached the function, a read of it the
parameter (RATTLE_PLAN B9) - is refused by name on every front end.
"""

import re

import pytest

from tests.planes import (  # noqa: F401 - the fixtures are used by name
    COMPILED, FRONT_ENDS, Program, oracle, selfhosted, workdir,
)

# --- 1. a module-level function under a dangerous name -------------------

BASE = '''def twice(n: int) -> int:
    def helper(k: int) -> int:
        return k + 1
    total = 0
    for i in [0, 1, 2]:
        total = total + helper(i)
    return n * 2 + total

print(twice(4))
'''


def renamed(new):
    return re.sub(r"\btwice\b", new, BASE)


# soft keywords, names of the self-hosted front end's own world, builtins,
# a hoisted name's form, names clang could fold (annotated, so they are
# this program's ints), dunders
TAKEN = [
    "case", "match", "self", "object", "type", "id",
    "print", "len", "str", "int", "float", "bool", "list", "dict",
    "range", "sum", "min", "abs", "input", "enumerate",
    "helper", "twice__helper", "silu_user_main",
    "memcpy", "floor", "sqrt", "atan2",
    "__name__", "__init__", "__main__", "_", "__",
]

# refused by the converter with "'<name>' is a name the generated code
# already uses": symbols the emitted module defines or declares
RESERVED = [
    "__silu_line", "silu_panic", "__silu_main_var", "silu_fn_table",
    "printf", "exit", "malloc", "free", "strlen", "pow",
]

TAKEN_TEXT = "'{}' is a name the generated code already uses"


@pytest.mark.parametrize("name", TAKEN)
def test_a_dangerous_name_is_still_the_users(name, workdir, selfhosted, oracle):
    program = Program(renamed(name), workdir, name="renamed")
    reference = program("cpython")
    assert reference[0] == "ok", (name, reference)
    for plane in ("interp",) + COMPILED:
        got = program(plane)
        assert got == reference, f"{name} on {plane}: {got}; CPython: {reference}"
    for plane in FRONT_ENDS:
        got = program(plane)
        assert got[0] == "ok", f"{name} on {plane}: {got}"


@pytest.mark.parametrize("name", RESERVED)
def test_a_name_the_generated_code_uses_is_refused_by_name(
        name, workdir, selfhosted, oracle):
    program = Program(renamed(name), workdir, name="renamed")
    for plane in FRONT_ENDS:
        got = program(plane)
        assert got[0] == "ok", f"{name} on {plane}: {got}"
    for plane in COMPILED:
        got = program(plane)
        assert got[0] == "refused", f"{name} on {plane}: {got}"
        assert TAKEN_TEXT.format(name) in got[1], f"{name} on {plane}: {got}"
    got = program("interp")
    assert got[0] == "ok", f"{name} on interp: {got}"


def test_a_module_level_main_with_a_parameter_is_refused_by_every_silu_plane(
        workdir, selfhosted, oracle):
    program = Program(renamed("main"), workdir, name="renamed")
    for plane in FRONT_ENDS:
        got = program(plane)
        assert got[0] == "ok", f"main on {plane}: {got}"
    for plane in ("interp",) + COMPILED:
        got = program(plane)
        assert got[0] == "refused" and "main()" in got[1], f"main on {plane}: {got}"


# the names that belong to the compiler: the front ends themselves
# refuse them, in the same words (a program of the shape of BASE under
# the name calls it)
COMPILER_OWN = {
    "fmt": "'fmt' is bound at module level and called",
}


@pytest.mark.parametrize("name,words", sorted(COMPILER_OWN.items()))
def test_a_name_that_belongs_to_the_compiler_is_refused_by_every_front_end(
        name, words, workdir, selfhosted, oracle):
    program = Program(renamed(name), workdir, name="renamed")
    reference = program("cpython")
    assert reference == ("ok", "14\n"), reference
    assert program("interp") == reference, "the interpreter is Python"
    for plane in COMPILED + FRONT_ENDS:
        got = program(plane)
        assert got[0] == "refused" and words in got[1], f"{name} on {plane}: {got}"


# --- 2. around nested functions ------------------------------------------

NESTED = '''def outer(x: int) -> int:
    def a(k: int) -> int:
        return k + 1
    def b(k: int) -> int:
        return k + 2
    return a(x) + b(x)

def other(x: int) -> int:
    def a(k: int) -> int:
        return k * 10
    return a(x)

print(outer(1), other(1))
'''


def in_body(func, old, new):
    """NESTED with `old` renamed inside the body of `func` only."""
    out, inside = [], False
    for line in NESTED.split("\n"):
        if line.startswith(f"def {func}("):
            inside = True
        elif line.startswith("def ") or (line and not line[0].isspace()):
            inside = False
        out.append(re.sub(rf"\b{old}\b", new, line) if inside else line)
    return "\n".join(out)


# (source, words its refusal must contain): the two hand-written front
# ends raise these in their hoist pass, the Python plane in its twin
REFUSED_AROUND_NESTED = [
    pytest.param(in_body("outer", "a", "b"),
                 "'b' is defined twice", id="twice_under_one_name"),
    pytest.param(re.sub(r"\bother\b", "outer__a", NESTED),
                 "'outer__a' collides with a module", id="hoisted_name_is_taken"),
    pytest.param(re.sub(r"\bother\b", "outer__b", NESTED),
                 "'outer__b' collides with a module", id="hoisted_name_is_taken_b"),
    pytest.param(re.sub(r"\bouter\b", "other", NESTED),
                 "'other' is defined twice at module level", id="twice_at_module_level"),
]

TAKEN_AROUND_NESTED = [
    pytest.param(in_body("outer", "a", "outer"), id="nested_takes_enclosing_name"),
    pytest.param(in_body("outer", "a", "print"), id="nested_takes_builtin"),
    pytest.param(in_body("outer", "a", "helper"), id="nested_takes_free_name"),
    pytest.param(re.sub(r"\bother\b", "case", NESTED), id="module_takes_soft_keyword"),
    pytest.param(re.sub(r"\bother\b", "len", NESTED), id="module_takes_builtin"),
]


@pytest.mark.parametrize("src,words", REFUSED_AROUND_NESTED)
def test_a_collision_around_nested_functions_is_refused_by_name(
        src, words, workdir, selfhosted, oracle):
    program = Program(src, workdir, name="nested")
    for plane in COMPILED + FRONT_ENDS:
        got = program(plane)
        assert got[0] == "refused" and words in got[1], f"{plane}: {got}"
    # the reference plane is Python: there the later definition replaces
    # the earlier one, and the program runs
    reference = program("cpython")
    got = program("interp")
    assert got == reference, f"interp: {got}; CPython: {reference}"


@pytest.mark.parametrize("src", TAKEN_AROUND_NESTED)
def test_a_safe_rename_around_nested_functions_answers_cpython(
        src, workdir, selfhosted, oracle):
    program = Program(src, workdir, name="nested")
    reference = program("cpython")
    assert reference == ("ok", "5 10\n"), reference
    for plane in ("interp",) + COMPILED:
        got = program(plane)
        assert got == reference, f"{plane}: {got}"
    for plane in FRONT_ENDS:
        got = program(plane)
        assert got[0] == "ok", f"{plane}: {got}"


SHADOWS_A_PARAMETER = [
    pytest.param(
        "def outer(x: int) -> int:\n    def x(k: int) -> int:\n        return k + 1\n"
        "\n    return x(x)\n\nprint(outer(1))\n", id="read_as_an_argument"),
    pytest.param(
        "def outer(x: int) -> int:\n    def x(k: int) -> int:\n        return k + 1\n"
        "\n    return x(1) + x\n\nprint(outer(5))\n", id="read_as_an_operand"),
]


@pytest.mark.parametrize("src", SHADOWS_A_PARAMETER)
def test_a_nested_function_that_shares_its_name_with_a_parameter_is_refused(
        src, workdir, selfhosted, oracle):
    """CPython refuses both programs: after the nested `def`, `x` is the
    function, and a function is not something an int is added to. The
    compiled planes printed 2 and 6 - a call of the name reached the
    nested function and a read of it the parameter. Every front end
    refuses it by name now, in the same words, and the interpreter
    answers what CPython answers (RATTLE_PLAN B9)."""
    program = Program(src, workdir, name="shadow")
    reference = program("cpython")
    assert reference[0] == "refused" and "TypeError" in reference[1], reference
    got = program("interp")
    assert got[0] == "refused", f"the interpreter answers {got}"
    for plane in COMPILED + FRONT_ENDS:
        got = program(plane)
        assert got[0] == "refused", f"{plane} answers {got} where CPython refuses"
        assert "'x' shares its name with a parameter or a variable" in got[1], got


# --- 3. programs that shadow a builtin -----------------------------------

SHADOWING_A_BUILTIN = {
    "len": "def len(x: int) -> int:\n    return 7\n\nprint(len(5))\n",
    "range": "def range(n: int) -> int:\n    return n * 100\n\nprint(range(3))\n",
    "str": "def str(x: int) -> int:\n    return 3\n\nprint(str(9))\n",
    "abs": "def abs(x: int) -> int:\n    return 5\n\nprint(abs(-1))\n",
    "min": "def min(a: int, b: int) -> int:\n    return 99\n\nprint(min(1, 2))\n",
    "sum": "def sum(xs: list[int]) -> int:\n    return 42\n\nprint(sum([1, 2, 3]))\n",
    "rebound": "len = 5\n\nprint(len)\n",
}


@pytest.mark.parametrize("name", sorted(SHADOWING_A_BUILTIN))
def test_a_program_that_shadows_a_builtin_answers_cpython(
        name, workdir, selfhosted, oracle):
    program = Program(SHADOWING_A_BUILTIN[name], workdir, name="shadowing")
    reference = program("cpython")
    assert reference[0] == "ok", (name, reference)
    for plane in ("interp",) + COMPILED:
        got = program(plane)
        assert got == reference, f"{name} on {plane}: {got}; CPython: {reference}"
    for plane in FRONT_ENDS:
        got = program(plane)
        assert got[0] == "ok", f"{name} on {plane}: {got}"
