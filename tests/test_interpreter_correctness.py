"""Interpreter correctness: the AST interpreter against CPython.

Every compiled plane refuses, before the program runs, the constructs
that are not part of Silu. The interpreter used to accept them. It has
no visitor for try / with / yield / async / ``*xs`` / ``**d`` and ran
their children as if the construct were not there (``try: pass /
except ValueError: x = 99`` printed 99, ``print(*xs)`` printed None),
and the constructs it refuses at run time (``del x``, ``[a, b] = ...``)
were refused only after the statements before them had printed.

Two contracts, each pinned one way:

* outside the subset -> refused before the first statement (stdout is
  empty) by a message naming the construct. Every such source is a
  valid CPython program; the test proves it by running it.
* inside the subset -> byte for byte what CPython prints. CPython
  produces the expected output when the test runs, never a literal
  here; ``tools/pycompat.py`` is its plane for Silu record classes.

Imported modules are part of the first contract: the parse choke point
checks the entry file only, so a construct inside an imported ``.si``
used to reach the interpreter unchecked.
"""

import ast
import os
import subprocess
import sys

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PYCOMPAT = os.path.join(REPO, "tools", "pycompat.py")

SYNTAX = "Syntax Error:"
RUNTIME = "Runtime Error:"


def _run(cmd, cwd=REPO):
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd,
                       timeout=120)
    return r.returncode, r.stdout, r.stderr


def _program(tmp_path, main, *modules):
    """Write main.si plus each (name, source) module next to it, and a
    twin .py tree of the same sources. Returns (si_dir, py_dir)."""
    si_dir, py_dir = tmp_path / "si", tmp_path / "py"
    for folder, suffix in ((si_dir, ".si"), (py_dir, ".py")):
        folder.mkdir(parents=True)
        (folder / ("main" + suffix)).write_text(main)
        for name, source in modules:
            (folder / (name + suffix)).write_text(source)
    return si_dir, py_dir


def _cpython(py_dir, path=None):
    return _run([sys.executable, path or "main.py"], cwd=py_dir)


def _interpret(si_dir):
    return _run([sys.executable, "-m", "silu", "interpret",
                 os.path.join(si_dir, "main.si")])


def _assert_refused(tmp_path, main, label, message, *modules):
    si_dir, py_dir = _program(tmp_path, main, *modules)
    crc, cout, cerr = _cpython(py_dir)
    assert crc == 0, cerr  # the same source is a valid CPython program
    rc, out, err = _interpret(si_dir)
    assert rc != 0 and out == "", (rc, out, err)  # refused, nothing ran
    assert err.strip().startswith(label + " " + message), err


def _assert_matches_cpython(tmp_path, main, *modules, record_classes=False):
    si_dir, py_dir = _program(tmp_path, main, *modules)
    if record_classes:
        # Silu classes construct positionally like dataclasses: the
        # pycompat runner is CPython with that one rule added
        ref = _run([sys.executable, PYCOMPAT, os.path.join(si_dir, "main.si")])
    else:
        ref = _cpython(py_dir)
    assert ref[0] == 0, ref[2]  # the case must be valid, succeeding CPython
    got = _interpret(si_dir)
    assert (got[0], got[1]) == (ref[0], ref[1]), got[2]


# --------------------------------------------------------------- refusals
# (id, source, CLI label, text the message starts with). Every program
# prints "started" first: a refusal that came after it would show in
# stdout.

START = 'print("started")\n'


def _body(body):
    return START + body


REFUSED = [
    ("try_except",
     _body("x = 1\ntry:\n    pass\nexcept ValueError:\n    x = 99\nprint(x)\n"),
     SYNTAX, "try/except/finally is not part of Silu (line 3)"),
    ("try_finally",
     _body('try:\n    print("body")\nfinally:\n    print("finally")\n'),
     SYNTAX, "try/except/finally is not part of Silu (line 2)"),
    ("try_star",
     _body('def boom():\n    raise ValueError("b")\ntry:\n    boom()\n'
           'except* ValueError:\n    print("star caught")\n'),
     SYNTAX, "try/except* is not part of Silu (line 4)"),
    ("with",
     _body('with open("/dev/null") as f:\n    print("opened")\n'),
     SYNTAX, "'with' statements are not part of Silu (line 2)"),
    ("async_def",
     _body('async def f():\n    print("in f")\nprint("after")\n'),
     SYNTAX, "'async def' is not part of Silu (line 2)"),
    ("async_for",
     _body("async def f():\n    async for x in [1]:\n        print(x)\n"
           'print("after")\n'),
     SYNTAX, "'async def' is not part of Silu (line 2)"),
    ("await",
     _body("async def f():\n    return 1\nasync def main():\n"
           "    print(await f())\n"),
     SYNTAX, "'async def' is not part of Silu (line 2)"),
    ("yield",
     _body("def g():\n    yield 1\n    yield 2\nfor x in g():\n    print(x)\n"),
     SYNTAX, "'yield' is not part of Silu (line 3)"),
    ("yield_from",
     _body("def g():\n    yield from [1, 2]\nfor x in g():\n    print(x)\n"),
     SYNTAX, "'yield from' is not part of Silu (line 3)"),
    ("star_call",
     _body("def f(a, b, c):\n    return a + b + c\nxs = [1, 2, 3]\n"
           "print(f(*xs))\n"),
     SYNTAX, "'*' unpacking is not part of Silu (line 5)"),
    ("star_call_print",
     _body("xs = [1, 2]\nprint(*xs)\n"),
     SYNTAX, "'*' unpacking is not part of Silu (line 3)"),
    ("star_in_list_literal",
     _body("xs = [2, 3]\nprint([1, *xs], (1, *xs))\n"),
     SYNTAX, "'*' unpacking is not part of Silu (line 3)"),
    ("star_in_assignment_target",
     _body("a, *rest = [1, 2, 3]\nprint(a, rest)\n"),
     SYNTAX, "'*' unpacking is not part of Silu (line 2)"),
    ("dict_unpack_in_call",
     _body('def f(a, b):\n    return a - b\nd = {"a": 5, "b": 2}\n'
           "print(f(**d))\n"),
     SYNTAX,
     "'**' dictionary unpacking in a call is not part of Silu (line 5)"),
    ("dict_unpack_in_literal",
     _body('a = {"x": 1}\nprint({**a, "y": 2})\n'),
     SYNTAX, "'**' dictionary unpacking is not part of Silu (line 3)"),
    ("type_alias",
     _body("type X = int\nx: X = 5\nprint(x)\n"),
     SYNTAX, "'type' alias statements are not part of Silu (line 2)"),
    ("global",
     _body("g = 1\ndef bump():\n    global g\n    g += 1\nbump()\nprint(g)\n"),
     SYNTAX, "'global' statements are not part of Silu (line 4)"),
    ("nonlocal",
     _body("def outer():\n    n = 0\n    def inner():\n        nonlocal n\n"
           "        n += 1\n    inner()\n    return n\nprint(outer())\n"),
     SYNTAX, "'nonlocal' statements are not part of Silu (line 5)"),
    ("walrus",
     _body("n = 10\nwhile (m := n - 1) > 5:\n    n = m\nprint(n)\n"),
     SYNTAX, "the walrus operator ':=' is not part of Silu (line 3)"),
    ("default_parameter",
     _body("def f(a, b=2):\n    return a + b\nprint(f(1))\n"),
     SYNTAX, "default parameter values are not part of Silu"),
    ("default_in_lambda",
     _body("g = lambda x, y=1: x + y\nprint(g(1))\n"),
     SYNTAX, "default parameter values are not part of Silu"),
    ("star_and_kw_params",
     _body("def f(*args, **kw):\n    return len(args) + len(kw)\n"
           "print(f(1, 2, x=3))\n"),
     SYNTAX, "default parameter values are not part of Silu"),
    ("keyword_only_parameter",
     _body("def f(a, *, b):\n    return a - b\nprint(f(5, b=2))\n"),
     SYNTAX, "default parameter values are not part of Silu"),
    ("positional_only_parameter",
     _body("def f(a, /, b):\n    return a - b\nprint(f(5, b=2))\n"),
     SYNTAX, "positional-only parameters ('/') are not part of Silu (line 2)"),
    ("while_else",
     _body("i = 0\nwhile i < 1:\n    i += 1\nelse:\n    print('while else')\n"),
     SYNTAX, "'else' on a while loop is not part of Silu (line 3)"),
    ("decorator",
     _body("def dec(f):\n    return f\n@dec\ndef g() -> int:\n    return 1\n"
           "print(g())\n"),
     SYNTAX, "only @export is supported (line 5)"),
    ("dead_code_del",
     _body("def unused():\n    x = 1\n    del x\nprint('ok')\n"),
     RUNTIME, "Delete of Name not supported (line 4)"),
    ("delete_name",
     _body("x = 1\ndel x\nprint('ok')\n"),
     RUNTIME, "Delete of Name not supported (line 3)"),
    ("delete_attribute",
     _body("class C:\n    pass\nc = C()\nc.x = 1\ndel c.x\nprint('ok')\n"),
     RUNTIME, "Delete of Attribute not supported (line 6)"),
    ("list_assignment_target",
     _body("[a, b] = [1, 2]\nprint(a, b)\n"),
     RUNTIME, "Assignment to List not supported (line 2)"),
    ("nested_tuple_assignment_target",
     _body("(a, (b, c)) = (1, (2, 3))\nprint(a, b, c)\n"),
     RUNTIME, "Only simple names are supported in tuple unpacking (line 2)"),
    ("subscript_in_tuple_target",
     _body("xs = [0, 0]\na, xs[0] = 1, 2\nprint(a, xs)\n"),
     RUNTIME, "Only simple names are supported in tuple unpacking (line 3)"),
    ("subscript_for_target",
     _body("xs = [0, 0]\nfor xs[0] in [1, 2]:\n    pass\nprint(xs)\n"),
     RUNTIME, "Only simple names are supported in for-loop targets (line 3)"),
    ("annotated_attribute_target",
     _body("class C:\n    pass\nc = C()\nc.x: int = 5\nprint(c.x)\n"),
     RUNTIME, "Only simple variable annotation assignments supported (line 5)"),
    ("subscript_comprehension_target",
     _body("xs = [0]\nprint([xs[0] for xs[0] in [1, 2]])\n"),
     RUNTIME, "unsupported comprehension target (line 3)"),
    ("fstring_format_spec",
     _body('x = "b"\nprint(f"{x!r}", f"{7:03d}")\n'),
     RUNTIME, "f-string format specs/conversions are not supported (line 3)"),
]


@pytest.mark.parametrize("where", ["entry file", "imported module"])
@pytest.mark.parametrize("name,src,label,message", REFUSED,
                         ids=[case[0] for case in REFUSED])
def test_outside_subset_is_refused_before_anything_runs(
        tmp_path, name, src, label, message, where):
    if name == "type_alias" and sys.version_info < (3, 12):
        pytest.skip("the type statement needs CPython 3.12")
    if where == "entry file":
        _assert_refused(tmp_path, src, label, message)
    else:
        # the parse choke point checks the entry file only: here the
        # interpreter's own pre-check is the one refusing (the helper
        # keeps the source's line numbers)
        _assert_refused(tmp_path, "import helper\n", label, message,
                        ("helper", src))


def test_first_offender_in_source_order(tmp_path):
    """A construct deeper in the tree can sit on an earlier line than a
    shallower one; the line decides, not the depth."""
    _assert_refused(
        tmp_path,
        _body("def g():\n    def h():\n        yield 1\n\n\ndef f():\n"
              "    try:\n        pass\n    except ValueError:\n"
              "        pass\n"),
        SYNTAX, "'yield' is not part of Silu (line 4)")


def test_imported_module_is_checked_too(tmp_path):
    """The parse choke point checks the entry file only; an imported
    module used to bring try / global / defaults / decorators / del /
    walrus straight into the interpreter."""
    main = START + "import helper\nprint(helper.answer())\n"
    helpers = {
        "try": "def answer():\n    x = 1\n    try:\n        pass\n"
               "    except ValueError:\n        x = 99\n    return x\n",
        "global": "g = 100\ndef answer():\n    global g\n    g = g + 1\n"
                  "    return g\n",
        "default": "def f(a, b=5):\n    return a + b\n\n"
                   "def answer():\n    return f(1)\n",
        "decorator": "def twice(f):\n    def w():\n        return f() * 2\n"
                     "    return w\n\n\n@twice\ndef answer():\n"
                     "    return 21\n",
        "del": "def answer():\n    x = 1\n    del x\n    return 2\n",
        "walrus": "def answer():\n    n = 10\n"
                  "    while (m := n - 1) > 5:\n        n = m\n"
                  "    return n\n",
    }
    refused = {
        "try": (SYNTAX, "try/except/finally is not part of Silu (line 3)"),
        "global": (SYNTAX, "'global' statements are not part of Silu (line 3)"),
        "default": (SYNTAX, "default parameter values are not part of Silu "
                          "(every parameter is required) (line 1)"),
        "decorator": (SYNTAX, "only @export is supported (line 8)"),
        "del": (RUNTIME, "Delete of Name not supported (line 3)"),
        "walrus": (SYNTAX, "the walrus operator ':=' is not part of Silu (line 3)"),
    }
    for name, source in helpers.items():
        label, message = refused[name]
        _assert_refused(tmp_path / name, main, label, message,
                        ("helper", source))


def test_node_without_a_visitor_is_refused():
    """The pre-check guards the module entry; a node handed to visit()
    directly must not fall through to running its children."""
    from silu.interpreter import SiluInterpreter

    statement = ast.parse("try:\n    print('ran')\nexcept ValueError:\n"
                          "    pass\n").body[0]
    with pytest.raises(NotImplementedError, match="Try is not part of Silu"):
        SiluInterpreter().visit(statement)


# --------------------------------------------- supported: answers = CPython

def test_bare_str_method_is_a_bound_method(tmp_path):
    """`s.upper` without a call crashed on a long-dead `env.variables`
    lookup; every other receiver kind already returned the method."""
    _assert_matches_cpython(tmp_path, 's = "abc"\nu = s.upper\nprint(u())\n')


def test_bound_methods_of_every_receiver_kind(tmp_path):
    _assert_matches_cpython(
        tmp_path,
        "class Box:\n    v: int\n    def get(self):\n        return self.v\n"
        'b = Box(4)\nxs = [1]\ns = "ab"\n'
        "m = b.get\na = xs.append\nu = s.upper\n"
        'a(2)\nprint(m(), xs, u())\n',
        record_classes=True)


def test_comprehension_targets_stay_in_their_scope(tmp_path):
    _assert_matches_cpython(
        tmp_path,
        "x = 5\ny = 7\n"
        "print([x for x in range(3)])\n"
        "print({x: y for x in range(2)}, {x * 2 for x in range(2)})\n"
        "print(x, y)\n"
        "def f(n):\n    x = 'outer'\n    return [x for x in range(n)], x\n"
        "print(f(3))\n")


def test_generator_expression_in_module_loop(tmp_path):
    """Iterating a generator expression bound the loop variable, and
    every name assigned in the loop body, in the generator's own
    scope: v was gone and n back at 0 after the loop."""
    _assert_matches_cpython(
        tmp_path,
        "g = (x for x in range(3))\nn = 0\nfor v in g:\n    n += v\n"
        "print(n, v)\n")


def test_generator_expression_in_function_loop(tmp_path):
    _assert_matches_cpython(
        tmp_path,
        "def f():\n    g = (x for x in range(3))\n    total = 0\n"
        "    for v in g:\n        total += v\n    print(v, total)\n"
        "    return total\nprint(f())\n")


def test_two_generator_expressions_interleaved(tmp_path):
    _assert_matches_cpython(
        tmp_path,
        "def f():\n    g1 = (x for x in range(3))\n"
        "    g2 = (x * 10 for x in range(2))\n    out = []\n    count = 0\n"
        "    for a in g1:\n        for b in g2:\n"
        "            out.append((a, b))\n            count += 1\n"
        "    return out, count, a, b\nprint(f())\n")


def test_rebinding_inside_generator_loop(tmp_path):
    """The silent one: names assigned inside the loop were written to
    the generator's scope and read back stale once it was exhausted."""
    _assert_matches_cpython(
        tmp_path,
        "def f():\n    g = (x for x in range(3))\n    last = None\n"
        "    acc = []\n    for v in g:\n        last = v\n"
        "        acc.append(last)\n    return last, acc\nprint(f())\n")


def test_generator_expression_returned_to_caller(tmp_path):
    _assert_matches_cpython(
        tmp_path,
        "def f():\n    n = 10\n    return (x + n for x in range(3))\n"
        "for y in f():\n    print(y)\n")


def test_aug_assign_reads_index_before_rhs(tmp_path):
    """CPython evaluates the target - object, index, current value -
    before the right-hand side; the right-hand side used to run first,
    so an index it reassigned was written through the new value."""
    _assert_matches_cpython(
        tmp_path,
        "xs = [10, 20]\nidx = [0]\n\n\ndef f():\n    idx[0] = 1\n"
        "    return 5\n\n\nxs[idx[0]] += f()\nprint(xs, idx)\n")


def test_aug_assign_reads_object_before_rhs(tmp_path):
    _assert_matches_cpython(
        tmp_path,
        "bufs = [[10], [20]]\ncur = [0]\n\n\ndef get():\n"
        "    return bufs[cur[0]]\n\n\ndef f():\n    cur[0] = 1\n"
        "    return 5\n\n\nget()[0] += f()\nprint(bufs, cur)\n")


def test_aug_assign_reads_slot_before_rhs(tmp_path):
    _assert_matches_cpython(
        tmp_path,
        "xs = [10]\n\n\ndef f():\n    xs[0] = 100\n    return 5\n\n\n"
        "xs[0] += f()\nprint(xs)\n")


def test_aug_assign_evaluation_order(tmp_path):
    _assert_matches_cpython(
        tmp_path,
        'def idx():\n    print("idx")\n    return 0\n\n\ndef f():\n'
        '    print("f")\n    return 5\n\n\nxs = [10]\n'
        "xs[idx()] += f()\nprint(xs)\n")


def test_aug_assign_attribute_target(tmp_path):
    _assert_matches_cpython(
        tmp_path,
        "class P:\n    x: int\n\n\nps = [P(10), P(20)]\ncur = [0]\n\n\n"
        "def f():\n    cur[0] = 1\n    return 5\n\n\n"
        "ps[cur[0]].x += f()\nprint(ps[0].x, ps[1].x)\n",
        record_classes=True)


def test_aug_assign_plain_forms_unchanged(tmp_path):
    _assert_matches_cpython(
        tmp_path,
        "x = 1\nx += 2\nxs = [[10]]\nxs[0][0] *= 3\nd = {'a': 'b'}\n"
        "d['a'] += 'c'\nprint(x, xs, d)\n")
