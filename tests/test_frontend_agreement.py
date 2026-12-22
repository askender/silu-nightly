"""The three front ends and the interpreter agree on what they accept.

The python front end rides CPython's parser, so every legal Python
program used to pass it; what it cannot translate it either dropped or
mis-lowered. The self-hosted (silu_fe) and Rust (silu-fe) front ends are
written by hand and refused some of the same programs and some legal
ones the python front end translated. Now two rule tables decide, both
run on the entry file and on every imported module by
silu/importer.py::_parse_file: the interpreter's own
(silu/interpreter.py::_refusal - what no plane can run) and the front
end's (silu/importer.py::_front_end_refusal - what the interpreter
runs like CPython and no compiler translated correctly). The
interpreter keeps running the second kind: it is the reference plane.
The hand-written front ends refuse both, in their own words.

With the defect each table found (probe outputs in the commit that
introduced the test):

- `for xs[0] in range(3)` bound nothing: pybuild and the C backend
  printed `[9, 9]` where CPython prints `[0, 9]`;
- `x **= 3` was a plain assignment on the C backend (5, CPython 8);
- a parameter named like an imported module read the module's global,
  not its own field (`import leafx` and `def h(leafx: Q)` printed
  `7 7 7` where CPython prints `3 3 7`);
- `[q for row in rows for q in row]` compiled to a wrong answer on
  pybuild (`[3, 3, 3, 4]` for `[1, 2, 3, 4]`);
- `5 < f(2) < f(3)` called f(3): the compiled planes and the interpreter
  evaluated every operand of a comparison chain up front (test tables
  CHAINS, CHAINS_PANIC);
- `if __name__ == "__main__":` compiled to `pass` on the python plane
  and the C backend: the guarded body ran nowhere, silently;
- an imported module skipped the choke point: `import a` carried a
  default parameter, a `for ... else` or a `;` into the IR unchecked
  (pybuild printed 3 where CPython prints 103);
- two files binding one module-level name were inlined into one
  module silently (`import a` with `total` in both files printed
  `5 5` where CPython prints `100 5`);
- `import os, a`: the self-hosted and Rust front ends dropped the
  statement's line marker and, inside a function, kept the resolved
  name in the node - the IR differed from the python front end's;
- an imported module's name was a name of the whole program: with
  `import d` inside a.si, the main file's `print(d.v)` read the module
  (printed 1 where CPython raises NameError: name 'd' is not defined;
  the same for an `import d as n` of another file).
"""

import os
import subprocess
import sys

import pytest

from tests import REPO
from tests.test_frontend_malformed import (
    _assert_agree,
    _planes,
    _write,
)

PY = sys.executable
FOR_TARGET = "Only simple names are supported in for-loop targets"
TUPLE = "Only simple names are supported in tuple unpacking"
ONE_LINE = "one-line suites are not part of Silu"


# ---------- the fourth plane ----------

@pytest.fixture(scope="module", autouse=True)
def fresh_planes():
    """The compiled planes are gitignored build artifacts: rebuild what
    is older than its sources, so no verdict measures a stale binary."""
    sys.path.insert(0, os.path.join(REPO, "tools"))
    import selfhost_build
    selfhost_build.ensure_siluc()
    selfhost_build.ensure_frontend()
    cargo = os.path.expanduser("~/.cargo/bin")
    env = dict(os.environ)
    env["PATH"] = cargo + os.pathsep + env.get("PATH", "")
    subprocess.run(["cargo", "build", "-q"],
                   cwd=os.path.join(REPO, "reference", "rust"), env=env,
                   capture_output=True, check=True)

def _interpret(tmp_path, files):
    for name, text in files.items():
        _write(tmp_path, name, text)
    return subprocess.run(
        [PY, "-m", "silu", "interpret", str(tmp_path / "main.si")],
        capture_output=True, timeout=120, cwd=REPO)


def _text(result):
    return (result.stdout + result.stderr).decode("utf-8", "replace")


def _every_plane(tmp_path, files):
    planes = _planes(tmp_path, files)
    planes["intr"] = _interpret(tmp_path, files)
    return planes


def _assert_refused_by_front_ends(tmp_path, files, needle):
    """The three front ends exit non-zero, and the python front end
    says `needle` (the hand-written ones speak their parser's words)."""
    planes = _planes(tmp_path, files)
    for name, result in planes.items():
        text = _text(result)
        assert result.returncode != 0, (
            f"the {name} front end accepted a program it cannot translate:\n"
            f"{text[:400]}")
    assert needle in _text(planes["py"]), (
        f"the python front end:\n{_text(planes['py'])[-400:]}")
    return planes


def _assert_refused_everywhere(tmp_path, files, needle):
    """Every front end and the interpreter exit non-zero, and each
    says `needle` (the python front end's words)."""
    planes = _assert_refused_by_front_ends(tmp_path, files, needle)
    intr = _interpret(tmp_path, files)
    assert intr.returncode != 0, (
        "the interpreter accepted a program it cannot run:\n"
        f"{_text(intr)[:400]}")
    assert needle in _text(intr), (
        f"the interpreter refused with other words:\n{_text(intr)[-400:]}")
    return planes


def _assert_interpreter_like_cpython(tmp_path, files):
    """The interpreter is the reference plane: a program CPython runs,
    it answers exactly what CPython answers; one CPython cannot run, it
    does not answer either."""
    for name, text in files.items():
        _write(tmp_path, name[:-3] + ".py", text)
    reference = subprocess.run(
        [PY, str(tmp_path / "main.py")], capture_output=True, timeout=60)
    intr = _interpret(tmp_path, files)
    if reference.returncode == 0:
        assert intr.returncode == 0 and intr.stdout == reference.stdout, (
            "the interpreter does not answer what CPython answers:\n"
            f"CPython rc=0 {_text(reference)[:200]!r}\n"
            f"interpreter rc={intr.returncode} {_text(intr)[:300]!r}")
    else:
        assert intr.returncode != 0 and not intr.stdout.strip(), (
            "CPython cannot run the program and the interpreter answered:\n"
            f"{_text(intr)[:300]!r}")


# ---------- refusals: the interpreter's rule table ----------

@pytest.mark.parametrize("source,needle", [
    # a for target that is not a name (or a tuple of names)
    ("xs = [9, 9]\nfor xs[0] in range(3):\n    pass\nprint(xs[0])\n",
     FOR_TARGET),
    ("class P:\n    n: int\n\n\np = P(1)\nfor p.n in [1, 2]:\n    pass\n",
     FOR_TARGET),
    ("for [a, b] in [(1, 2)]:\n    print(a, b)\n", FOR_TARGET),
    ("for (a, b), c in [((1, 2), 3)]:\n    print(a, b, c)\n", TUPLE),
    ("xs = [1, 2]\nxs[0], xs[1] = 1, 2\nprint(xs)\n", TUPLE),
    # operators the interpreter has no visitor for either
    ("print(~5)\n", "the operator '~' is not part of Silu"),
    ("x = 1\nx @= 2\nprint(x)\n", "the operator '@=' is not part of Silu"),
    # raise
    ("raise ValueError(\"a\") from None\n",
     "'raise ... from ...' is not part of Silu"),
    ("raise\n", "bare 'raise' is not part of Silu"),
])
def test_refused_by_every_front_end(tmp_path, source, needle):
    """No plane can run these: the interpreter's table
    (interpreter._refusal), which the python front end runs too."""
    _assert_refused_everywhere(tmp_path, {"main.si": source}, needle)


@pytest.mark.parametrize("source,needle", [
    # a for target no compiler binds
    ("for () in [()]:\n    print(\"x\")\n", FOR_TARGET),
    # `x **= 3` was a plain assignment on the C backend
    ("x = 2\nx **= 3\nprint(x)\n", "the operator '**=' is not part of Silu"),
    # one-line suites: CPython and the interpreter read them, the
    # hand-written parsers do not
    ("x = 1\nif x:\n    pass\nelse: print(1)\n", ONE_LINE),
    ("x = 1\nif x == 1: print(1)\nelse:\n    print(2)\n", ONE_LINE),
    ("for i in [1]: pass\n", ONE_LINE),
    ("while False: pass\n", ONE_LINE),
    ("class C: pass\n", ONE_LINE),
    ("def f() -> int: return 1\n\n\nprint(f())\n", ONE_LINE),
    ("x = 1\nif x == 0:\n    pass\nelif x == 1: print(1)\n", ONE_LINE),
    # identifiers, escapes, literals the hand-written lexers never read
    ("é = 1\nprint(é)\n", "non-ASCII identifiers are not part of Silu"),
    ('print(len("\\N{LATIN SMALL LETTER A}"))\n',
     "'\\N{...}' escapes are not part of Silu"),
    ('s = "\\ud83d"\nprint(len(s))\n',
     "a lone surrogate character is not part of Silu"),
    ("x = 9223372036854775808\nprint(x)\n",
     "integer literal out of i64 range: 9223372036854775808"),
    ("x = -(9223372036854775808)\nprint(x)\n",
     "integer literal out of i64 range: 9223372036854775808"),
    ("x = -9223372036854775809\nprint(x)\n",
     "integer literal out of i64 range: 9223372036854775809"),
    ("print(...)\n", "'...' is not part of Silu"),
    ("print(1j, 2 + 3j)\n", "complex numbers are not part of Silu"),
    ("def f[T](x):\n    return x\n\n\nprint(f(1))\n",
     "type parameters ('def f[T]') are not part of Silu"),
    # f-string syntax that needs Python 3.12
    ('d = {"k": 1}\nprint(f"{d["k"]}")\n', "f-string syntax that needs Python 3.12"),
    ('x = 1\nprint(f"{f\'{x}\'}")\n', "a nested f-string"),
    ("x = 1\nprint(f\"{x  # a comment\n}\")\n", "a comment inside the braces"),
    ("x = 1\ny = 2\nprint(f\"{x +\n y}\")\n", "a line break inside the braces"),
    ('x = 1\nprint(f"{\'a\' if x else "b"}")\n',
     "a string quoted like the f-string"),
    # comprehension shapes: `[x for r in rs for x in r]` compiled to a
    # wrong answer on pybuild
    ("print([x for r in [[1, 2], [3]] for x in r])\n",
     "a comprehension with more than one 'for' clause"),
    ("print(list(x for x in range(9) if x > 1 if x < 8))\n",
     "a generator expression with more than one 'if' clause"),
    ("print([a + b + c for (a, b), c in [((1, 2), 3)]])\n",
     "unsupported comprehension target"),
    ("print([xs[0] for xs[0] in [[1]]])\n", "unsupported comprehension target"),
    # a comparison chain through `in` / `is`: the compiled planes
    # evaluated every link eagerly
    ("print(1 < 2 in [True])\n",
     "'in'/'is' inside a comparison chain is not part of Silu"),
    ("print(1 in [1] < 2)\n",
     "'in'/'is' inside a comparison chain is not part of Silu"),
    # for/else: the python front end dropped the else clause
    ("r = 0\nfor i in [1, 2]:\n    r += i\nelse:\n    r += 100\nprint(r)\n",
     "'else' on a for loop is not part of Silu"),
    # a nested function that shares its name with a parameter or a
    # variable of the function that declares it: a call of the name
    # reached the nested function and a read of it the variable (2 and 6
    # where CPython raises TypeError; the third one CPython runs)
    ("def outer(x: int) -> int:\n    def x(k: int) -> int:\n"
     "        return k + 1\n\n    return x(x)\n\n\nprint(outer(1))\n",
     "'x' shares its name with a parameter or a variable"),
    ("def outer(x: int) -> int:\n    def x(k: int) -> int:\n"
     "        return k + 1\n\n    return x(1) + x\n\n\nprint(outer(5))\n",
     "'x' shares its name with a parameter or a variable"),
    ("def outer() -> int:\n    def b() -> int:\n        return 1\n"
     "    b = 5\n    return b\n\n\nprint(outer())\n",
     "'b' shares its name with a parameter or a variable"),
    # the name f-strings are compiled to: a module that binds it and
    # calls it (7 where CPython answers 14), a function that calls it
    # under a parameter of that name, and a nested function of that
    # name in a function with an f-string (28 where CPython answers 21)
    ("def fmt(n: int) -> int:\n    return n * 2\n\nprint(fmt(7))\n",
     "'fmt' is bound at module level and called"),
    ("def g(fmt) -> int:\n    return fmt(7)\n\n\nprint(g(abs))\n",
     "'fmt' is called in a function"),
    ("def g(n: int) -> int:\n    def fmt(k: int) -> int:\n        return k * 2\n"
     "    return fmt(n) + int(f\"{n}\")\n\n\nprint(g(7))\n",
     "the nested function 'fmt' is declared in a function with an f-string"),
])
def test_refused_by_the_front_ends_and_run_by_the_interpreter(
        tmp_path, source, needle):
    """The front end's own table (importer._front_end_refusal): CPython
    and the interpreter run each of these correctly; the compilers
    dropped it or answered something else. The interpreter stays the
    reference plane for them - it used to refuse them too, which took
    the battery's `list/comprehension` probe from it."""
    files = {"main.si": source}
    _assert_refused_by_front_ends(tmp_path, files, needle)
    _assert_interpreter_like_cpython(tmp_path, files)


# ---------- refusals inside an imported module ----------

@pytest.mark.parametrize("module,needle,everywhere", [
    ("def one(x: int, y: int = 5) -> int:\n    return x + y\n\n\n"
     "def one() -> int:\n    return one(1)\n",
     "default parameter values are not part of Silu", True),
    ("x = 1; y = 2\n\n\ndef one() -> int:\n    return x + y\n",
     "; statement separators are not part of Silu", True),
    ("def one() -> int:\n    r = 0\n    for i in [1, 2]:\n        r += i\n"
     "    else:\n        r += 100\n    return r\n",
     "'else' on a for loop is not part of Silu", False),
    ("def one() -> int:\n    xs = [9, 9]\n    for xs[0] in range(3):\n"
     "        pass\n    return xs[0]\n", FOR_TARGET, True),
    ("def one() -> int:\n    if True: return 1\n    return 0\n", ONE_LINE, False),
    ("def one() -> int:\n    if (n := 10) > 5:\n        return n\n    return 0\n",
     "the walrus operator ':=' is not part of Silu", True),
    ("x = 2\nx **= 3\n\n\ndef one() -> int:\n    return x\n",
     "the operator '**=' is not part of Silu", False),
    ("é = 1\n\n\ndef one() -> int:\n    return é\n",
     "non-ASCII identifiers are not part of Silu", False),
    ("def fmt(n: int) -> int:\n    return n\n\n\ndef one() -> int:\n    return fmt(1)\n",
     "'fmt' is bound at module level and called", False),
], ids=["default", "semicolon", "for_else", "for_target", "one_line",
        "walrus", "pow_aug", "non_ascii", "fmt"])
def test_rule_table_runs_on_imported_modules(tmp_path, module, needle,
                                             everywhere):
    """The choke point used to see the entry file alone: `import a` carried
    a default parameter or a `for ... else` into the IR unchecked
    (pybuild printed 3 where CPython prints 103). Both tables run on
    every file; the interpreter refuses the first kind itself and runs
    the second like CPython."""
    files = {"main.si": "import a\n\nprint(a.one())\n", "a.si": module}
    _assert_refused_by_front_ends(tmp_path, files, needle)
    if everywhere:
        intr = _interpret(tmp_path, files)
        assert intr.returncode != 0 and needle in _text(intr), (
            f"the interpreter:\n{_text(intr)[-400:]}")
    else:
        _assert_interpreter_like_cpython(tmp_path, files)


# ---------- imports: one module-level name, one file ----------

def _collision(tmp_path, main, modules):
    files = {"main.si": main}
    files.update({name + ".si": text for name, text in modules.items()})
    needle = "import collision: the name '"
    planes = _every_plane(tmp_path, files)
    for name, result in planes.items():
        text = _text(result)
        assert result.returncode != 0, (
            f"the {name} plane inlined two files that bind one name "
            f"(the later one silently replaced the other):\n{text[:400]}")
        assert needle in text, f"the {name} plane:\n{text[-400:]}"
    return _text(planes["py"])


def test_import_collision_variable(tmp_path):
    """CPython prints `100 5`; every plane printed `5 5`."""
    text = _collision(
        tmp_path, "import a\n\ntotal = 5\nprint(a.get(), total)\n",
        {"a": "total = 100\n\n\ndef get() -> int:\n    return total\n"})
    assert ("the name 'total' is bound at module level in both <main> "
            "and a.si") in text


def test_import_collision_defined_before_the_import(tmp_path):
    """CPython prints `100 5`; every plane printed `100 100`."""
    _collision(
        tmp_path, "total = 5\nimport a\n\nprint(a.get(), total)\n",
        {"a": "total = 100\n\n\ndef get() -> int:\n    return total\n"})


def test_import_collision_function(tmp_path):
    """CPython prints `1 7`; every plane printed `7 7`."""
    _collision(
        tmp_path,
        "import a\n\n\ndef one() -> int:\n    return 7\n\n\n"
        "print(a.one(), one())\n",
        {"a": "def one() -> int:\n    return 1\n"})


def test_import_collision_between_two_modules(tmp_path):
    """CPython prints `1 2`; every plane printed `2 2`."""
    _collision(
        tmp_path, "import a\nimport b\n\nprint(a.val(), b.val())\n",
        {"a": "v = 1\n\n\ndef val() -> int:\n    return v\n",
         "b": "v = 2\n\n\ndef val() -> int:\n    return v\n"})


def test_import_collision_from_import_shadows_module_function(tmp_path):
    _collision(
        tmp_path, "from a import f\n\n\ndef f() -> int:\n    return 7\n\n\n"
        "print(f())\n",
        {"a": "def f() -> int:\n    return 1\n\n\ndef g() -> int:\n    return f()\n"})


def test_import_collision_nested_import(tmp_path):
    _collision(
        tmp_path,
        "total = 5\n\n\ndef f() -> int:\n    import a\n    return a.get()\n\n\n"
        "print(f(), total)\n",
        {"a": "total = 100\n\n\ndef get() -> int:\n    return total\n"})


def test_import_collision_class(tmp_path):
    _collision(
        tmp_path,
        "import a\n\n\nclass P:\n    x: int\n\n\nprint(a.make().x, P(3).x)\n",
        {"a": "class P:\n    x: int\n\n\ndef make() -> P:\n    return P(1)\n"})


@pytest.mark.parametrize("main,modules", [
    # the same module twice is one inlining
    ("import a\nimport a as a2\n\nprint(a.one(), a2.one())\n",
     {"a": "def one() -> int:\n    return 1\n"}),
    # a diamond: b and c both import a; a's names are a's
    ("import b\nimport c\n\nprint(b.bv() + c.cv())\n",
     {"a": "def one() -> int:\n    return 1\n",
      "b": "import a\n\n\ndef bv() -> int:\n    return 10 + a.one()\n",
      "c": "import a\n\n\ndef cv() -> int:\n    return 20 + a.one()\n"}),
    # a function local is no module-level name
    ("import a\n\n\ndef own() -> int:\n    one = 5\n    return one\n\n\n"
     "print(a.one(), own())\n",
     {"a": "def one() -> int:\n    return 1\n"}),
    # a module that binds the name of another one is no collision
    ("import a\nimport b\n\nprint(a.x, b.b)\n",
     {"a": "x = 1\n", "b": "a = 5\nb = 2\n"}),
    # `from c import f` declares a function; it is not looked at
    ("from c import sqrt\n\nprint(\"ok\")\n", {}),
])
def test_no_false_import_collision(tmp_path, main, modules):
    files = {"main.si": main}
    files.update({name + ".si": text for name, text in modules.items()})
    _assert_agree(tmp_path, files)


# ---------- accepted by all three, one IR ----------

@pytest.mark.parametrize("files", [
    {"main.si": "for a, b in [(1, 2)]:\n    print(a, b)\n"},
    {"main.si": "for (a, b) in [(1, 2)]:\n    print(a, b)\n"},
    {"main.si": "for (a) in [1]:\n    print(a)\n"},
    {"main.si": "for a, in [(1,)]:\n    print(a)\n"},
    {"main.si": "for (a, b,) in [(1, 2)]:\n    print(a, b)\n"},
    # chained assignment with a tuple target
    {"main.si": "c, d = a, b = 1, 2\nprint(a, b, c, d)\n"},
    {"main.si": "e = a, b = 1, 2\nprint(a, b, e)\n"},
    {"main.si": "a, b = c = 1, 2\nprint(a, b, c)\n"},
    # annotations are expressions
    {"main.si": "def f(a: int | None) -> int:\n    return a or 0\n\n\n"
                "print(f(1), f(None))\n"},
    {"main.si": "def f(a: \"Node\") -> int:\n    return a\n\n\nprint(f(1))\n"},
    {"main.si": "def f(a: 5) -> int:\n    return a\n\n\nprint(f(1))\n"},
    {"main.si": "def f() -> int | None:\n    return 1\n\n\nprint(f())\n"},
    {"main.si": "def f(a: (int, str)) -> int:\n    return a\n\n\nprint(f(1))\n"},
    {"main.si": "def f(a: int or str) -> int:\n    return a\n\n\nprint(f(1))\n"},
    {"main.si": "def f(a: int if True else str) -> int:\n    return a\n\n\n"
                "print(f(1))\n"},
    {"main.si": "x = \"int\"\n\n\ndef f(a: f\"{x}\") -> int:\n    return a\n\n\n"
                "print(f(1))\n"},
    {"main.si": "class P:\n    x: int | None\n\n\nprint(\"ok\")\n"},
    # class keywords, stacked @export
    {"main.si": "class P(metaclass=type):\n    x: int\n\n\nprint(\"ok\")\n"},
    {"main.si": "@export\n@export\ndef f() -> int:\n    return 1\n\n\nprint(f())\n"},
    # the i64 minimum
    {"main.si": "x = -9223372036854775808\nprint(x)\n"},
    {"main.si": "a = [-9223372036854775808]\nprint(a[0] < 0)\n"},
    {"main.si": "x = +9223372036854775807\nprint(x)\n"},
    # raw strings keep `\N{`; an escaped backslash is not an escape
    {"main.si": "print(r\"\\N{X}\" == \"\\\\N{X}\")\n"},
    {"main.si": "print(len(\"\\\\N{x}\"))\n"},
    # an empty tuple target and a two-line else are fine
    {"main.si": "() = ()\nprint(\"ok\")\n"},
    {"main.si": "x = 1\nif x == 1:\n    print(1)\nelse:\n    print(2)\n"},
    # imports: two modules in one statement, an alias, and the same
    # inside a function body (`import os, a` used to be the shape here,
    # with the foreign name kept after the inlined module; an import of
    # a module without a .si file is refused since 2026-12-23)
    {"main.si": "import b, a\n\nprint(a.fa(), b.fb())\n",
     "a.si": "def fa() -> int:\n    return 1\n",
     "b.si": "def fb() -> int:\n    return 2\n"},
    {"main.si": "import a, b as x\n\nprint(a.fa(), x.fb())\n",
     "a.si": "def fa() -> int:\n    return 1\n",
     "b.si": "def fb() -> int:\n    return 2\n"},
    {"main.si": "def f() -> int:\n    import b, a\n    return a.fa() + b.fb()\n\n\n"
                "print(f())\n",
     "a.si": "def fa() -> int:\n    return 1\n",
     "b.si": "def fb() -> int:\n    return 2\n"},
    {"main.si": "def f() -> int:\n    import b\n    import a\n    return a.fa() + b.fb()\n\n\n"
                "print(f())\n",
     "a.si": "def fa() -> int:\n    return 1\n",
     "b.si": "def fb() -> int:\n    return 2\n"},
    # `c` is the C-ABI module even next to a c.si
    {"main.si": "from c import sqrt\n\nprint(\"ok\")\n",
     "c.si": "def sqrt(x: float) -> float:\n    return x / 4.0\n"},
])
def test_accepted_by_all_three_with_one_ir(tmp_path, files):
    _assert_agree(tmp_path, files)


@pytest.mark.parametrize("files,needle", [
    ({"main.si": "import os, a\n\nprint(a.fa())\n",
      "a.si": "def fa() -> int:\n    return 1\n"},
     "import of 'os': there is no os.si next to the importing file"),
    ({"main.si": "def f() -> int:\n    import os, a\n    return a.fa()\n\n\n"
                 "print(f())\n",
      "a.si": "def fa() -> int:\n    return 1\n"},
     "import of 'os': there is no os.si next to the importing file"),
    ({"main.si": "from os import *\n\nprint(\"ok\")\n"},
     "import of 'os': there is no os.si next to the importing file"),
    ({"main.si": "import a.b\n\nprint(\"ok\")\n"},
     "dotted names are not part of Silu"),
    ({"main.si": "from .a import fa\n\nprint(fa())\n",
      "a.si": "def fa() -> int:\n    return 1\n"},
     "relative imports are not part of Silu"),
    # the rule runs on an imported file too
    ({"main.si": "import b\n\nprint(b.fb())\n",
      "b.si": "import sys\n\ndef fb() -> int:\n    return 1\n"},
     "import of 'sys': there is no sys.si next to the importing file"),
], ids=["mixed", "mixed-in-a-function", "star", "dotted", "relative",
        "in-an-imported-file"])
def test_an_import_of_a_module_without_a_si_file_is_refused_by_every_front_end(
        tmp_path, files, needle):
    """2026-12-23: named at the import, in the same words on the three
    front ends. These used to be accepted with the foreign name left in
    place - and the program failed at the first use of it, as a
    NameError, or ran on without the module when nothing used it."""
    planes = _planes(tmp_path, files)
    for name, result in planes.items():
        text = _text(result)
        assert result.returncode != 0, (
            f"the {name} front end accepted an import of a module Silu "
            f"does not have:\n{text[:400]}")
        assert needle in text, f"the {name} front end says:\n{text[-400:]}"


# ---------- the compiled planes and the interpreter against CPython ----------

def _battery():
    """tools/probe_battery.py, with the C backend built (its plane
    runner needs the binary)."""
    sys.path.insert(0, os.path.join(REPO, "tools"))
    import probe_battery
    if probe_battery.IR2C_BIN is None:
        import tempfile
        probe_battery.IR2C_BIN = probe_battery._build_ir2c(
            tempfile.mkdtemp(prefix="agreement-ir2c-"))
    return probe_battery


def _assert_verdict(cells, kind):
    """Every cell holds a verdict the probe battery accepts for `kind`
    (MATCH for a program, PANIC for a program that raises, REJECT for
    one Silu refuses) - never DIFF, SILENT, BADCODE or CRASH."""
    accepted = _battery().ACCEPTED[kind]
    for plane, cell in cells.items():
        assert cell.verdict in accepted, f"{plane}: {cell.verdict} {cell.detail}"


def _single_file(source, kind, planes):
    """{plane: Cell} of one program against CPython, through the probe
    battery's own plane runners."""
    probe_battery = _battery()
    _probe, reference, cells = probe_battery.run_probe(
        probe_battery._probe("agreement", kind, source), planes)
    assert reference is not None, "CPython does not run the program as its kind"
    return cells


def _cpython_cells(tmp_path, files, planes, twins):
    """(the CPython run of the twin .py tree, {plane: Cell} of the
    planes' answers to it)."""
    for name, text in files.items():
        _write(tmp_path, name, text)
        _write(tmp_path, name[:-3] + ".py", twins.get(name, text))
    reference = subprocess.run(
        [PY, str(tmp_path / "main.py")], capture_output=True, text=True,
        timeout=60)
    probe_battery = _battery()
    cells = {
        plane: probe_battery.PLANES[plane](
            str(tmp_path / "main.si"), str(tmp_path), "",
            reference.returncode, reference.stdout)
        for plane in planes
    }
    return reference, {
        plane: cell._replace(detail=cell.detail.replace(str(tmp_path), "<tmp>"))
        for plane, cell in cells.items()}


def _against_cpython(tmp_path, files, planes, twins=None):
    """{plane: Cell} of a multi-file program against CPython running the
    twin .py tree (`twins` replaces the twin of a file whose Silu form
    CPython cannot run: a record class has no constructor there)."""
    reference, cells = _cpython_cells(tmp_path, files, planes, twins or {})
    assert reference.returncode == 0, (
        "the CPython twin does not run:\n" + reference.stderr[-400:])
    return cells


def _against_cpython_raising(tmp_path, files, planes):
    """{plane: Cell} of a multi-file program whose CPython twin raises
    after the output it printed first."""
    reference, cells = _cpython_cells(tmp_path, files, planes, {})
    assert reference.returncode != 0, (
        "the CPython twin runs the program:\n" + reference.stdout[-200:])
    return cells


F = "def f(x: int) -> int:\n    print(\"f\", x)\n    return x\n\n\n"

CHAINS = [
    # CPython: f 2 / False / f 6 / f 7 / True - f(3) is never called
    F + "print(5 < f(2) < f(3))\nprint(5 < f(6) < f(7))\n",
    # every operand once, left to right
    F + "print(f(1) < f(2) < f(3) < f(4) < f(5))\n"
        "print(1 < f(5) < f(4) < f(3))\n",
    # the link after a false one is not evaluated, in every context
    F + "x = 5\n"
        "if 1 < x < 10:\n    print(\"in\")\n"
        "if 1 < f(0) < f(3):\n    print(\"never\")\n"
        "r = 1 < x < f(6) < f(7)\nprint(r)\n"
        "print([1 < f(2) < 3, 1 < f(0) < 3])\n"
        "print(1 < x < 10 and x < f(6) < f(7))\n"
        "print(f\"{1 < f(2) < 3} {1 < f(0) < 3}\")\n",
    "x = 2.5\n"
    "print(1.0 < x < 3.0, 1.0 < x < 2.0)\n"
    "s = \"m\"\n"
    "print(\"a\" < s < \"z\", \"a\" < s < \"k\")\n"
    "y = 3\n"
    "print(y == 3 == 3, y == 3 != 3, 1 <= y <= 3 <= 3, 3 >= y >= 3 >= 4)\n"
    "i = 0\n"
    "while not (2 < i < 5):\n    i += 1\n"
    "print(i)\n",
]

CHAINS_PANIC = [
    # CPython: one / False / skipped bad / one / bad / ZeroDivisionError:
    # bad() runs only when the link before it is true
    "def bad() -> int:\n    print(\"bad\")\n    return 1 // 0\n\n\n"
    "def one() -> int:\n    print(\"one\")\n    return 1\n\n\n"
    "print(5 < one() < bad())\nprint(\"skipped bad\")\n"
    "print(0 < one() < bad())\nprint(\"never\")\n",
    # CPython: False / skipped at(5) / IndexError
    "xs = [1, 2]\n\n\ndef at(i: int) -> int:\n    return xs[i]\n\n\n"
    "print(9 < at(0) < at(5))\nprint(\"skipped at(5)\")\n"
    "print(0 < at(0) < at(5))\nprint(\"never\")\n",
]

# every plane that lowers a comparison chain; the Rust converter and
# the C backend refuse it (test_comparison_chain_on_the_rust_and_c_planes)
TRANSLATED = ("pybuild", "siluc", "siluc1", "interpret")
# siluc1 reads its program from stdin and resolves imports against the
# compiler's own directory: it cannot see a test's module files
MULTI_FILE = ("pybuild", "siluc", "interpret", "rust", "ir2c")


@pytest.mark.parametrize("source", CHAINS,
                         ids=["short_link", "each_operand_once", "contexts",
                              "kinds"])
def test_comparison_chain_matches_cpython(source):
    """The compiled planes and the interpreter used to evaluate every
    operand up front: `5 < f(2) < f(3)` printed `f 2 / f 3 / False`."""
    _assert_verdict(_single_file(source, "match", TRANSLATED), "match")


@pytest.mark.parametrize("source", CHAINS_PANIC, ids=["zero_division", "index"])
def test_comparison_chain_skips_a_panicking_operand(source):
    _assert_verdict(_single_file(source, "panic", TRANSLATED), "panic")


def test_comparison_chain_on_the_rust_and_c_planes(source=CHAINS[0]):
    """The Rust converter and the C backend have no lowering for a chain;
    they refuse it loudly rather than answering eagerly."""
    cells = _single_file(source, "match", ("rust", "ir2c"))
    for plane, cell in cells.items():
        assert cell.verdict in ("MATCH", "REJECT"), (
            f"{plane}: {cell.verdict} {cell.detail}")


WRONG_BEFORE = [
    # CPython: [0, 9] [1, 9] [2, 9] - pybuild and the C backend printed
    # [9, 9] three times
    "xs = [9, 9]\nfor xs[0] in range(3):\n    print(xs)\n",
    # CPython: 8 - the C backend printed 5
    "x = 2\nx **= 3\nprint(x)\n",
    # CPython: [1, 2, 3, 4] - pybuild printed [3, 3, 3, 4]
    "print([q for row in [[1, 2], [3, 4]] for q in row])\n",
]


@pytest.mark.parametrize("source", WRONG_BEFORE, ids=["for_target", "pow_aug",
                                                      "two_fors"])
def test_silently_wrong_programs_are_refused_on_every_plane(source):
    cells = _single_file(source, "reject",
                         TRANSLATED + ("rust", "ir2c"))
    _assert_verdict(cells, "reject")


def test_main_guard_is_not_dropped():
    """`if __name__ == "__main__":` compiled to `pass` on the python
    plane and the C backend; the guarded body ran nowhere, silently.
    The interpreter has `__name__` and runs it like CPython; the
    compilers refuse it (undefined `__name__`), loudly."""
    source = "if __name__ == \"__main__\":\n    print(\"main\")\n"
    cells = _single_file(source, "match",
                         TRANSLATED + ("rust", "ir2c"))
    assert cells["interpret"].verdict == "MATCH", cells["interpret"].detail
    for plane in ("pybuild", "siluc", "siluc1", "rust", "ir2c"):
        assert cells[plane].verdict == "REJECT", (
            f"{plane}: {cells[plane].verdict} {cells[plane].detail}")


IMPORTS_MATCH = [
    # CPython: 1 2
    {"main.si": "import a\nimport b\n\nprint(a.fa(), b.fb())\n",
     "a.si": "def fa() -> int:\n    return 1\n",
     "b.si": "def fb() -> int:\n    return 2\n"},
    # CPython: 14
    {"main.si": "import leafx\n\nprint(leafx.scale(2))\n",
     "leafx.si": "SCALE: int = 7\n\n\ndef scale(x: int) -> int:\n"
                 "    return x * SCALE\n"},
    # CPython: 3 - the module sees its own `total`
    {"main.si": "import a\n\nprint(a.get())\n",
     "a.si": "total = 100\n\n\ndef get() -> int:\n    return total - 97\n"},
    # CPython: 1 2 - two modules in one statement
    {"main.si": "import b, a\n\nprint(a.fa(), b.fb())\n",
     "a.si": "def fa() -> int:\n    return 1\n",
     "b.si": "def fb() -> int:\n    return 2\n"},
]


@pytest.mark.parametrize("files", IMPORTS_MATCH, ids=["two", "leaf", "own",
                                                      "mixed"])
def test_imports_match_cpython(tmp_path, files):
    cells = _against_cpython(tmp_path, files, MULTI_FILE)
    _assert_verdict(cells, "match")


# (files, needle on every compiled plane, does the interpreter refuse
#  too): a collision merges two files' names in the interpreter as well;
#  for/else and `**=` it runs like CPython (the reference plane)
IMPORTS_REFUSED = [
    # CPython: 100 5 - every plane printed 5 5
    ({"main.si": "import a\n\ntotal = 5\nprint(a.get(), total)\n",
      "a.si": "total = 100\n\n\ndef get() -> int:\n    return total\n"},
     "import collision", True),
    # CPython: 103 - pybuild printed 3
    ({"main.si": "import a\n\nprint(a.one())\n",
      "a.si": "def one() -> int:\n    r = 0\n    for i in [1, 2]:\n"
              "        r += i\n    else:\n        r += 100\n    return r\n"},
     "'else' on a for loop", False),
    # CPython: 2 - pybuild and the C backend printed 9
    ({"main.si": "import a\n\nprint(a.one())\n",
      "a.si": "def one() -> int:\n    xs = [9, 9]\n"
              "    for xs[0] in range(3):\n        pass\n    return xs[0]\n"},
     FOR_TARGET, True),
    # CPython: 8 - the C backend printed 5
    ({"main.si": "import a\n\nprint(a.one())\n",
      "a.si": "def one() -> int:\n    x = 2\n    x **= 3\n    return x\n"},
     "'**='", False),
    # CPython: 100 5 - every plane printed 5 5 (the import sits in a function)
    ({"main.si": "total = 5\n\n\ndef f() -> int:\n    import a\n"
                 "    return a.get()\n\n\nprint(f(), total)\n",
      "a.si": "total = 100\n\n\ndef get() -> int:\n    return total\n"},
     "import collision", True),
]


@pytest.mark.parametrize("files,needle,everywhere", IMPORTS_REFUSED,
                         ids=["collision", "for_else", "for_target",
                              "pow_aug", "nested_collision"])
def test_imported_program_no_plane_answers_wrongly(tmp_path, files, needle,
                                                   everywhere):
    cells = _against_cpython(tmp_path, files, MULTI_FILE)
    _assert_verdict(cells, "reject")
    for plane, cell in cells.items():
        if plane == "interpret" and not everywhere:
            # the interpreter answers what CPython answers
            assert cell.verdict == "MATCH", f"{plane}: {cell}"
            continue
        assert needle in cell.detail, f"{plane}: {cell.detail}"


# ---------- an imported module's name, shadowed inside a function ----------

# Silu record classes take positional arguments; the CPython twin does not
REC = "class Q:\n    SCALE: int\n\n\n"
REC_PY = ("class Q:\n    def __init__(self, s: int) -> None:\n"
          "        self.SCALE = s\n\n\n")
ALIAS_FILES = {"main.si": None, "leafx.si": "SCALE = 7\n"}
# the planes that lower every shape below; the Rust oracle converter
# refuses an attribute read on a function-local instance and the C
# backend has no comprehension or lambda - both loudly (asserted apart)
ALIAS_PLANES = ("pybuild", "siluc", "interpret")
ALIAS_LOUD = ("rust", "ir2c")


def _alias_program(body):
    files = dict(ALIAS_FILES)
    files["main.si"] = "import leafx\n\n" + REC + body
    return files, {"main.si": "import leafx\n\n" + REC_PY + body.replace(
        "class R:\n    k: int\n",
        "class R:\n    def __init__(self, k: int) -> None:\n"
        "        self.k = k\n")}


ALIAS_MATCH = [
    # CPython: 3 3 7 - every plane printed 7 7 7: the parameter and the
    # local read the module's SCALE, not their own field
    ("def h(leafx: Q) -> int:\n    return leafx.SCALE\n\n\n"
     "def g() -> int:\n    leafx = Q(3)\n    return leafx.SCALE\n\n\n"
     "print(h(Q(3)), g(), leafx.SCALE)\n"),
    # CPython: 13 7 - a method's parameter
    ("class R:\n    k: int\n\n"
     "    def m(self, leafx: Q) -> int:\n"
     "        return self.k + leafx.SCALE\n\n\n"
     "print(R(10).m(Q(3)), leafx.SCALE)\n"),
    # CPython: [1, 2] / 8 - comprehension targets
    ("print([leafx.SCALE for leafx in [Q(1), Q(2)]])\n"
     "print([q.SCALE + leafx.SCALE for q in [Q(1)]])\n"),
    # CPython: [6] / 1 7 - a tuple comprehension target, a dict one
    ("print([(leafx.SCALE + b) for leafx, b in [(Q(5), 1)]])\n"
     "d = {leafx.SCALE: 1 for leafx in [Q(4)]}\n"
     "print(len(d), leafx.SCALE)\n"),
    # CPython: 3 7 - a loop target
    ("def g() -> int:\n    t = 0\n"
     "    for leafx in [Q(1), Q(2)]:\n        t += leafx.SCALE\n"
     "    return t\n\n\n"
     "print(g(), leafx.SCALE)\n"),
    # CPython: 16 - a lambda's parameter
    ("def g() -> int:\n    f = lambda leafx: leafx.SCALE\n"
     "    return f(Q(9)) + leafx.SCALE\n\n\n"
     "print(g())\n"),
]


@pytest.mark.parametrize("body", ALIAS_MATCH,
                         ids=["param_local", "method", "comprehension",
                              "tuple_dict_target", "loop_target", "lambda"])
def test_a_shadowed_module_name_is_that_variable(tmp_path, body):
    """`a.X` becomes `X` only where `a` is the module. The rewrite was
    scope-blind: with `import leafx` in the file every `leafx.SCALE`
    became the module's, so a parameter named leafx answered 7 for
    every argument (CPython: its own field)."""
    files, twins = _alias_program(body)
    _assert_agree(tmp_path, files)
    cells = _against_cpython(tmp_path, files, ALIAS_PLANES, twins)
    _assert_verdict(cells, "match")
    for plane, cell in _against_cpython(
            tmp_path, files, ALIAS_LOUD, twins).items():
        assert cell.verdict in ("MATCH", "REJECT"), f"{plane}: {cell}"


ALIAS_REFUSED = [
    # CPython: 3 - every plane printed 7
    "leafx = Q(3)\nprint(leafx.SCALE)\n",
    # CPython: 7 / 3 - the module first, the variable after
    "print(leafx.SCALE)\nleafx = Q(3)\nprint(leafx.SCALE)\n",
    # CPython: 1 1 - a module-level loop target
    "t = 0\nfor leafx in [Q(1)]:\n    t += leafx.SCALE\nprint(t, leafx.SCALE)\n",
    # CPython: 1 - a def of that name
    "def leafx() -> int:\n    return 1\n\n\nprint(leafx())\n",
]


@pytest.mark.parametrize("body", ALIAS_REFUSED,
                         ids=["assigned", "after_a_use", "loop_target", "def"])
def test_a_module_name_rebound_at_module_level_is_refused(tmp_path, body):
    """One module-level name cannot be the alias and a variable: the
    inlined program has a single `leafx`. Loud on every plane."""
    files, twins = _alias_program(body)
    cells = _against_cpython(tmp_path, files, MULTI_FILE, twins)
    _assert_verdict(cells, "reject")
    for plane, cell in cells.items():
        assert "import alias reused: the name 'leafx'" in cell.detail, (
            f"{plane}: {cell.detail}")


def test_an_alias_bound_by_a_nested_import(tmp_path):
    """CPython: 1. The alias of an `import a as a2` inside a function is
    registered once the module is spliced in - when the alias-reuse
    check moved that registration ahead of the splice, the self-hosted
    and Rust front ends stopped rewriting `a2.one()` and their IR
    differed from the python front end's."""
    files = {
        "main.si": "def f() -> int:\n    import a as a2\n    return a2.one()\n"
                   "\n\nprint(f())\n",
        "a.si": "def one() -> int:\n    return 1\n"}
    _assert_agree(tmp_path, files)
    _assert_verdict(_against_cpython(tmp_path, files, ALIAS_PLANES), "match")
    # the Rust oracle converter refuses a `pass` inside a function (the
    # node the nested import becomes) - by name
    rust = _against_cpython(tmp_path, files, ("rust",), )["rust"]
    assert rust.verdict in ("MATCH", "REJECT"), f"rust: {rust}"


def test_a_plain_variable_of_the_modules_name_is_refused_too(tmp_path):
    """CPython: 5. `import a` then `a = 5`: after the inlining there is
    one module-level `a`, the alias the rewrite consumed and the
    variable. Loud on every plane, collision and reuse named apart."""
    files = {"main.si": "import a\n\na = 5\nprint(a)\n", "a.si": "x = 1\n"}
    cells = _against_cpython(tmp_path, files, MULTI_FILE)
    _assert_verdict(cells, "reject")
    for plane, cell in cells.items():
        assert "import alias reused: the name 'a'" in cell.detail, (
            f"{plane}: {cell.detail}")


def test_a_from_import_and_a_variable_of_the_modules_name(tmp_path):
    """CPython: 3 7. `from leafx import SCALE` binds no `leafx`, but the
    module name is an alias all the same (`leafx.X` becomes `X`), so a
    module-level `leafx` variable makes it ambiguous: refused."""
    main = ("from leafx import SCALE\n\n" + REC
            + "leafx = Q(3)\nprint(leafx.SCALE, SCALE)\n")
    files = dict(ALIAS_FILES, **{"main.si": main})
    twins = {"main.si": "from leafx import SCALE\n\n" + REC_PY
             + "leafx = Q(3)\nprint(leafx.SCALE, SCALE)\n"}
    cells = _against_cpython(tmp_path, files, MULTI_FILE, twins)
    _assert_verdict(cells, "reject")
    for plane, cell in cells.items():
        assert "import alias reused: the name 'leafx'" in cell.detail, (
            f"{plane}: {cell.detail}")


# ---------- an import's name is a name of its own file ----------

D_SI = "print(\"d\")\nv = 1\n"
M_SI = "v = 3\n\n\ndef f() -> int:\n    return 4\n"


@pytest.mark.parametrize("files", [
    # CPython: d / 1 - a.si imports d for itself
    {"main.si": "import a\n\nprint(a.x)\n",
     "a.si": "import d\n\nx = d.v\n", "d.si": D_SI},
    # CPython: a sees 7 / 1 - a.si has a variable of the module's name
    {"main.si": "import a\nimport d\n\nprint(d.v)\n",
     "a.si": "d = 7\nprint(\"a sees\", d)\n", "d.si": "v = 1\n"},
    # CPython: d / 1 1 - the main file imports d under two names
    {"main.si": "import d\nimport d as n\n\nprint(d.v, n.v)\n",
     "d.si": D_SI},
], ids=["own_import", "variable_of_its_name", "two_names"])
def test_an_imports_name_is_a_name_of_its_own_file(tmp_path, files):
    _assert_agree(tmp_path, files)
    _assert_verdict(_against_cpython(tmp_path, files, MULTI_FILE), "match")


def test_a_nested_import_of_another_file(tmp_path):
    """CPython: d / 1 1. The import sits in a function of a.si; the
    main file imports the module under its own name."""
    files = {
        "main.si": "import a\nimport d\n\nprint(a.g(), d.v)\n",
        "a.si": "def g() -> int:\n    import d\n    return d.v\n",
        "d.si": D_SI}
    _assert_agree(tmp_path, files)
    cells = _against_cpython(
        tmp_path, files, tuple(p for p in MULTI_FILE if p != "rust"))
    _assert_verdict(cells, "match")
    # the Rust oracle converter refuses a `pass` inside a function (the
    # node the nested import becomes) - by name
    rust = _against_cpython(tmp_path, files, ("rust",))["rust"]
    assert rust.verdict in ("MATCH", "REJECT"), f"rust: {rust}"


@pytest.mark.parametrize("files", [
    # CPython: d / a 1, then NameError: name 'd' is not defined - the
    # import sits in a.si
    {"main.si": "import a\n\nprint(d.v)\n",
     "a.si": "import d\nprint(\"a\", d.v)\n", "d.si": D_SI},
    # CPython: d / a 1, then NameError: name 'n' is not defined - so
    # does the alias
    {"main.si": "import a\n\nprint(n.v)\n",
     "a.si": "import d as n\nprint(\"a\", n.v)\n", "d.si": D_SI},
    # CPython: NameError: name 'm' is not defined - `from m import v`
    # binds v, not m
    {"main.si": "from m import v\n\nprint(m.f())\n", "m.si": M_SI},
    # CPython: NameError: name 'm' is not defined - `import m as n`
    # binds n, not m
    {"main.si": "import m as n\n\nprint(m.v)\n", "m.si": M_SI},
], ids=["other_files_import", "other_files_alias", "from_import",
        "alias_only"])
def test_an_imports_name_is_invisible_in_the_other_files(tmp_path, files):
    """The alias table was the whole program's: `import d` in a.si made
    `d` an alias for the main file too, and `print(d.v)` there printed
    the module's 1 where CPython raises NameError - the same for an
    `import d as n` of another file. The typed planes and the
    interpreter name the name; the Rust oracle converter and the C
    backend refuse the attribute read on their own terms."""
    _assert_agree(tmp_path, files)
    cells = _against_cpython_raising(tmp_path, files, MULTI_FILE)
    for plane, cell in cells.items():
        assert cell.verdict in _battery().ACCEPTED["reject"], (
            f"{plane}: {cell.verdict} {cell.detail}")
        if plane in ("pybuild", "siluc", "interpret"):
            assert "is not defined" in cell.detail + (cell.msg or ""), (
                f"{plane}: {cell.verdict} {cell.detail}")


def test_alias_scoping_unit():
    """The scoping helpers themselves, on one AST (no process)."""
    import ast
    from silu.importer import _scope_bound_names

    tree = ast.parse(
        "def f(a, b):\n"
        "    c = a\n"
        "    for d in b:\n"
        "        with open(d) as e:\n"
        "            pass\n"
        "    def g(h):\n        i = 1\n        return i\n"
        "    lam = lambda j: j\n"
        "    xs = [k for k in b]\n"
        "    match a:\n"
        "        case [m, *_rest]:\n            pass\n"
        "    if a:\n"
        "        n = 0\n"
        "    a += 1\n")
    assert _scope_bound_names(tree.body[0]) == {
        "a", "b", "c", "d", "e", "m", "_rest", "n", "lam", "xs"}


def test_unit_rule_table():
    """Both rule tables themselves, on one AST per rule (no process)."""
    import ast
    from silu.importer import (
        _file_scope_names,
        _has_named_escape,
        _reject_parenthesized_i64_min,
        _reject_untranslatable,
    )
    from silu.interpreter import _reject_outside_subset

    def refused(check, source):
        try:
            check(ast.parse(source))
        except (SyntaxError, NotImplementedError, TypeError) as error:
            return str(error)
        return None

    # the interpreter's table: what no plane can run ...
    assert refused(_reject_outside_subset,
                   "for xs[0] in range(3):\n    pass\n").endswith(
        FOR_TARGET + " (line 1)")
    # the first offender in source order, syntax before shape on a line
    assert "try/except" in refused(
        _reject_outside_subset,
        "try:\n    pass\nexcept ValueError:\n    for xs[0] in [1]:\n"
        "        pass\n")
    # ... and nothing of what the interpreter runs like CPython
    for source in ("print(1 < 2 < 3)", "print(1 < 2 in [True])",
                   "x = 9223372036854775808", "x = -9223372036854775808",
                   "print([q for row in [[1, 2]] for q in row])",
                   "x = 2\nx **= 3\n", "if 1: pass\n",
                   "r = 0\nfor i in [1]:\n    r += i\nelse:\n    r += 9\n"):
        assert refused(_reject_outside_subset, source) is None, source

    # the front end's table: what the interpreter runs and no compiler
    # translated correctly
    assert refused(_reject_untranslatable, "print(1 < 2 in [True])").endswith(
        "'in'/'is' inside a comparison chain is not part of Silu (line 1)")
    assert refused(_reject_untranslatable, "print(1 < 2 < 3)") is None
    assert refused(_reject_untranslatable,
                   "x = -9223372036854775808") is None
    assert refused(_reject_untranslatable, "x = 9223372036854775808").endswith(
        "integer literal out of i64 range: 9223372036854775808 (line 1)")
    assert refused(_reject_untranslatable, "x = 2\nx **= 3\n").endswith(
        "the operator '**=' is not part of Silu (line 2)")
    assert "a comprehension with more than one 'for' clause" in refused(
        _reject_untranslatable, "print([q for row in [[1, 2]] for q in row])")
    # syntax the language lacks outranks a shape restriction on a line
    assert "one-line suites" in refused(
        _reject_untranslatable, "for () in [()]: pass\n")
    # the parenthesized i64 minimum is the import stage's own check
    source = "x = -(9223372036854775808)\n"
    assert refused(lambda tree: _reject_parenthesized_i64_min(tree, source),
                   source).endswith(
        "integer literal out of i64 range: 9223372036854775808 (line 1)")

    assert _has_named_escape('"\\N{LATIN SMALL LETTER A}"')
    assert not _has_named_escape('"\\\\N{x}"')

    tree = ast.parse("import os\nfrom c import sqrt\nfrom m import f\n"
                     "x = 1\nx += 2\n\n\ndef g(a, b):\n    y = 3\n"
                     "    return a\n\n\nclass C:\n    z: int\n\n"
                     "if x:\n    w = 0\nfor i in [1]:\n    v = i\n"
                     "for a, b in [(1, 2)]:\n    pass\n")
    assert _file_scope_names(tree) == {"x", "g", "C", "w", "i", "v", "a", "b"}
