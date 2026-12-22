"""Nested def / lambda hoisting (silu/nested_hoist.py), on the IR the
python front end produces.

The pass runs in all three front ends (selfhost/silu_fe.si and
reference/rust/src/main.rs mirror it; the IR gates hold them identical on
selfhost/nested_scope.si). These tests pin the behaviour that used to go
wrong silently:

  * every nested function got ONE mangled name per outer function, so
    two siblings declaring the same inner name collided (the second
    definition won) and a nested function named like its enclosing
    function recursed into itself forever
  * a sibling called ahead of its def was not renamed and fell through
    to a module-level function of the same name
  * a capture was excused whenever a module global carried the same
    name - the lifted function then read the global instead
  * a call of a name was rewritten to the nested def of that name even
    where a read of the name gave a variable: the parameter of the same
    name (`x(x)` printed 2 where CPython raises TypeError), a local of a
    function in between (which also slipped past the capture check), a
    comprehension target
"""

import ast
import json
import os
import subprocess
import sys

import pytest

from silu.ir_generator import SiluIRGenerator
from silu.nested_hoist import HoistError, hoist_module

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SIBLINGS = (
    "def outer() -> int:\n"
    "    def a() -> int:\n"
    "        def b() -> int:\n"
    "            return 1\n"
    "        return b()\n"
    "    def c() -> int:\n"
    "        def b() -> int:\n"
    "            return 2\n"
    "        return b()\n"
    "    return a() + c()\n"
)


def _ir(source):
    """(IR JSON, None) of the python front end, or (None, message)."""
    r = subprocess.run(
        [sys.executable, "-m", "silu", "ir", "--source", source,
         "--format", "json"],
        capture_output=True, text=True, cwd=REPO,
    )
    if r.returncode != 0:
        return None, (r.stderr + r.stdout).strip()
    return json.loads(r.stdout), None


def _walk(node, visit):
    if isinstance(node, list):
        visit(node)
        for child in node:
            _walk(child, visit)


def _funcs(ir):
    return {st[1]: st for st in ir[1]
            if isinstance(st, list) and st[0] == "func_def"}


def _calls(func):
    names = []
    _walk(func[3], lambda n: names.append(n[1][1])
          if n[:1] == ["call"] and isinstance(n[1], list)
          and n[1][:1] == ["name"] else None)
    return names


def _nodes(func, op):
    found = []
    _walk(func[3], lambda n: found.append(n) if n[:1] == [op] else None)
    return found


def test_siblings_may_each_declare_an_inner_function_of_the_same_name():
    ir, err = _ir(SIBLINGS)
    assert ir is not None, err
    funcs = _funcs(ir)
    assert set(funcs) == {
        "outer", "outer__a", "outer__a__b", "outer__c", "outer__c__b"
    }
    assert _calls(funcs["outer__a"]) == ["outer__a__b"]
    assert _calls(funcs["outer__c"]) == ["outer__c__b"]


def test_a_nested_function_may_carry_its_enclosing_functions_name():
    # two levels of `a` inside `outer` were both lifted to outer__a
    ir, err = _ir(
        "def outer() -> int:\n"
        "    def a() -> int:\n"
        "        def a() -> int:\n"
        "            return 1\n"
        "        return a()\n"
        "    return a()\n"
    )
    assert ir is not None, err
    funcs = _funcs(ir)
    assert set(funcs) == {"outer", "outer__a", "outer__a__a"}
    assert _calls(funcs["outer__a__a"]) == []
    assert _calls(funcs["outer__a"]) == ["outer__a__a"]
    assert _calls(funcs["outer"]) == ["outer__a"]


def test_a_sibling_is_resolved_ahead_of_its_def():
    # without the module-level `b` this used to be refused as a capture;
    # with it the call silently reached the module function
    ir, err = _ir(
        "def b() -> int:\n"
        "    return 100\n"
        "def outer() -> int:\n"
        "    def first() -> int:\n"
        "        return b() + second()\n"
        "    def second() -> int:\n"
        "        return 7\n"
        "    def b() -> int:\n"
        "        return 1\n"
        "    return first()\n"
    )
    assert ir is not None, err
    funcs = _funcs(ir)
    assert set(funcs) == {"b", "outer", "outer__first", "outer__second",
                          "outer__b"}
    assert _calls(funcs["outer__first"]) == ["outer__b", "outer__second"]
    assert _calls(funcs["outer"]) == ["outer__first"]


@pytest.mark.parametrize("source", [
    # an assigned local
    "n = 1\ndef outer(k: int) -> int:\n    n = k\n"
    "    def inner() -> int:\n        return n + 1\n    return inner()\n",
    # a parameter
    "k = 1\ndef outer(k: int) -> int:\n"
    "    def inner() -> int:\n        return k + 1\n    return inner()\n",
    # a loop target
    "t = 1\ndef outer() -> int:\n    for t in [5, 6]:\n        pass\n"
    "    def inner() -> int:\n        return t + 1\n    return inner()\n",
    # a match capture
    "m = 1\ndef outer(v) -> int:\n    match v:\n        case [m, _]:\n"
    "            pass\n        case _:\n            m = 0\n"
    "    def inner() -> int:\n        return m + 1\n    return inner()\n",
], ids=["assigned", "parameter", "loop-target", "match-capture"])
def test_a_capture_stays_a_capture_under_a_module_global_of_that_name(source):
    # CPython reads the enclosing function's binding; a lifted function
    # cannot, so it must refuse instead of reading the global
    ir, err = _ir(source)
    assert ir is None
    assert "captures" in err


WITH_AS = (
    "fh = 1\ndef outer(p: str) -> int:\n    with open(p) as fh:\n"
    "        pass\n    def inner() -> int:\n        return fh + 1\n"
    "    return inner()\n"
)


def test_a_with_as_target_is_a_binding_of_its_function():
    # The fifth binding form, apart from the four above: on the module
    # node the pass counts the `with ... as` target as a binding of the
    # enclosing function, so the nested function's read is a capture and
    # is not excused by the module global of that name.
    # End to end no program gets that far any more: `with` is outside
    # Silu and the python front end's rule table now refuses it when it
    # parses the file - the stage at which the self-hosted and Rust
    # front ends refuse it too ("unexpected token 'with'"). Before, the
    # python front end alone parsed the statement and reached the pass.
    gen = SiluIRGenerator()
    module = ("module", gen._visit_stmts(ast.parse(WITH_AS).body))
    with pytest.raises(HoistError, match="captures"):
        hoist_module(module)
    ir, err = _ir(WITH_AS)
    assert ir is None
    assert "'with' statements are not part of Silu" in err


def test_a_siblings_own_local_does_not_hide_the_module_global():
    ir, err = _ir(
        "n = 1\n"
        "def outer() -> int:\n"
        "    def a() -> int:\n"
        "        n = 5\n"
        "        return n\n"
        "    def reads_the_global() -> int:\n"
        "        return n\n"
        "    return a() + reads_the_global()\n"
    )
    assert ir is not None, err
    assert _nodes(_funcs(ir)["outer__reads_the_global"], "name") == [
        ["name", "n"]
    ]


def test_a_lambda_capturing_a_comprehension_variable_is_a_capture():
    # the comprehension's `x`, not the module global
    ir, err = _ir(
        "x = 9\n"
        "def outer(xs) -> int:\n"
        "    fs = [(lambda: x) for x in xs]\n"
        "    return fs[0]()\n"
    )
    assert ir is None
    assert "captures" in err


def test_a_functions_own_comprehension_target_is_not_a_capture():
    ir, err = _ir(
        "g = 1\n"
        "def outer(xs) -> int:\n"
        "    g = 5\n"
        "    def inner(ys) -> int:\n"
        "        t = [g for g in ys]\n"
        "        return len(t)\n"
        "    return inner(xs) + g\n"
    )
    assert ir is not None, err
    assert "outer__inner" in _funcs(ir)


def test_a_comprehension_target_named_like_a_nested_def_is_the_element():
    # `[y for y in xs]`: the element is the comprehension's own `y`, and
    # a call inside the comprehension would be of it too - never a
    # funcref of the nested def, never a call of that
    ir, err = _ir(
        "def outer(xs) -> int:\n"
        "    def y(v: int) -> int:\n"
        "        return v + 1\n"
        "    t = [y for y in xs]\n"
        "    return len(t) + y(1)\n"
    )
    assert ir is not None, err
    outer = _funcs(ir)["outer"]
    (comp,) = _nodes(outer, "list_comp")
    assert comp[1] == ["name", "y"]
    assert _nodes(outer, "funcref") == []
    assert _calls(outer) == ["len", "outer__y"]


@pytest.mark.parametrize("source", [
    # a loop target: CPython's `y` is the last element when `y(1)` runs
    "def outer(xs) -> int:\n"
    "    def y(v: int) -> int:\n        return v + 1\n"
    "    n = 0\n"
    "    for y in xs:\n        n += y\n"
    "    return n + y(1)\n",
    # a parameter: after the nested def CPython's `x` is the function,
    # and a function is not something an int is added to
    "def outer(x: int) -> int:\n"
    "    def x(k: int) -> int:\n        return k + 1\n\n"
    "    return x(x)\n",
    "def outer(x: int) -> int:\n"
    "    def x(k: int) -> int:\n        return k + 1\n\n"
    "    return x(1) + x\n",
    # a local: CPython runs this one (5). The pass cannot tell a call of
    # the name from a read of the local apart, so it refuses the name
    "def outer() -> int:\n"
    "    def b() -> int:\n        return 1\n"
    "    b = 5\n"
    "    return b\n",
], ids=["loop-target", "parameter-call", "parameter-read", "local"])
def test_a_nested_def_named_like_a_variable_of_its_function_is_refused(source):
    # A call of the name reached the nested function and a read of it the
    # variable - two meanings for one name (the two parameter programs
    # printed 2 and 6 where CPython raises TypeError).
    ir, err = _ir(source)
    assert ir is None
    assert "shares its name with a parameter or a variable" in err


def test_a_name_a_nearer_function_binds_is_never_the_nested_def():
    # `a` is a nested def of outer and a local of b. In b it is b's local:
    # a read gives it, and a call of it is a call of the local (the
    # converter refuses it in CPython's words - 'int' object is not
    # callable). Further in, in c, it is a capture of b's local - refused
    # as one. Before, both were rewritten to a call of outer's nested `a`.
    ir, err = _ir(
        "def outer() -> int:\n"
        "    def a() -> int:\n"
        "        return 1\n"
        "    def b() -> int:\n"
        "        a = 5\n"
        "        return a\n"
        "    return a() + b()\n"
    )
    assert ir is not None, err
    assert _nodes(_funcs(ir)["outer__b"], "name") == [["name", "a"]]
    assert _calls(_funcs(ir)["outer__b"]) == []
    ir, err = _ir(
        "def outer() -> int:\n"
        "    def a() -> int:\n"
        "        return 1\n"
        "    def b() -> int:\n"
        "        a = 5\n"
        "        def c() -> int:\n"
        "            return a()\n"
        "        return c()\n"
        "    return a() + b()\n"
    )
    assert ir is None
    assert "captures" in err


def test_a_nested_def_referenced_as_a_value_points_at_its_lifted_name():
    ir, err = _ir(
        "def outer() -> int:\n"
        "    def b() -> int:\n"
        "        return 1\n"
        "    f = b\n"
        "    return f()\n"
    )
    assert ir is not None, err
    assert _nodes(_funcs(ir)["outer"], "funcref") == [
        ["funcref", "outer__b"]
    ]


def test_lambdas_get_a_name_per_enclosing_function():
    ir, err = _ir(
        "def outer() -> int:\n"
        "    def a() -> int:\n"
        "        f = lambda x: x + 1\n"
        "        return f(1)\n"
        "    def c() -> int:\n"
        "        g = lambda x: x * 2\n"
        "        return g(2)\n"
        "    return a() + c()\n"
    )
    assert ir is not None, err
    assert {"outer__a__L1", "outer__c__L2"} <= set(_funcs(ir))


@pytest.mark.parametrize("source", [
    # rebound between two calls: the first call means the first def
    "def outer() -> int:\n"
    "    def b() -> int:\n        return 1\n"
    "    x = b()\n"
    "    def b() -> int:\n        return 2\n"
    "    return x + b()\n",
    # one per branch: whichever ran last would have to be the callee
    "def outer(k: int) -> int:\n"
    "    if k > 0:\n"
    "        def pick() -> int:\n            return 1\n"
    "    else:\n"
    "        def pick() -> int:\n            return 2\n"
    "    return pick()\n",
], ids=["rebound", "one-per-branch"])
def test_a_nested_def_declared_twice_in_one_function_is_refused(source):
    ir, err = _ir(source)
    assert ir is None
    assert "is defined twice in the same function" in err


def test_a_lifted_name_may_not_collide_with_a_module_level_name():
    ir, err = _ir(
        "def outer__b() -> int:\n"
        "    return 1\n"
        "def outer() -> int:\n"
        "    def b() -> int:\n"
        "        return 2\n"
        "    return b()\n"
    )
    assert ir is None
    assert "collides with a module-level name" in err


def test_a_class_inside_a_function_names_the_reason():
    ir, err = _ir(
        "def outer() -> int:\n"
        "    class C:\n"
        "        n: int\n"
        "    return 1\n"
    )
    assert ir is None
    assert "class 'C' is defined inside a function" in err


@pytest.mark.parametrize("source,name", [
    ("for i in range(3):\n    pass\ndef f() -> int:\n"
     "    def g() -> int:\n        return i\n    return g()\nprint(f(), i)\n",
     "i"),
    ("def f() -> int:\n    def g() -> int:\n        return a + b\n"
     "    return g()\na, b = 10, 20\nprint(f(), a, b)\n", "a"),
    ("def f() -> int:\n    def g() -> int:\n        return y\n"
     "    return g()\nif True:\n    y = 7\nprint(f(), y)\n", "y"),
    ("def f() -> int:\n    def g() -> int:\n        return z\n"
     "    return g()\nwhile True:\n    z = 9\n    break\nprint(f(), z)\n",
     "z"),
    ("def f() -> int:\n    def g() -> int:\n        return w\n"
     "    return g()\nmatch 1:\n    case w if w > 0:\n        pass\n"
     "    case _:\n        w = 0\nprint(f(), w)\n", "w"),
], ids=["loop-target", "tuple-assignment", "if-branch", "while-body",
        "match-capture"])
def test_every_name_the_module_binds_is_a_global(source, name):
    # only plain assignments were collected: `for i in ...` at module
    # level made a nested function's `i` a "capture"
    ir, err = _ir(source)
    assert ir is not None, err
    g = _funcs(ir)["f__g"]
    assert ["name", name] in _nodes(g, "name")
    assert _nodes(g, "funcref") == []
