"""The name `fmt` belongs to the compiler, on every plane.

Every f-string is compiled to one call of `fmt`, and nothing after the
front ends tells that call from a call of a function, a parameter or a
variable of the program that happens to be called `fmt` - the converter
answered the builtin for both. Until 2026-12-23 a user `def fmt` was
compiled and never called (`print(fmt(7))` printed 7 where CPython
prints 14), and so was a parameter or a variable of that name; a nested
function of that name was called for every f-string of the function
that declares it (once forever). A module that bound the name and never
called it was fine, and is still.

Now the three front ends refuse the three shapes in which the two could
differ, in the same words and on the line that matters:

* the module binds the name and the program calls it somewhere;
* a function calls the name and has a parameter or a variable of it;
* a nested function of that name sits in a function with an f-string
  anywhere in it.

The interpreter - the reference plane, which is Python - runs all of
them as CPython does. A binding nobody calls, a parameter of that name
nobody calls, a method named `fmt`, and a nested function of that name
in a function without an f-string stay legal: every plane answers what
CPython answers.
"""

import re

import pytest

from tests.planes import (  # noqa: F401 - the fixtures are used by name
    COMPILED, FRONT_ENDS, Program, oracle, selfhosted, workdir,
)

BOUND = "'fmt' is bound at module level and called"
CALLED = "'fmt' is called in a function"
NESTED = "the nested function 'fmt' is declared in a function with an f-string"

H = "def h(k: int) -> int:\n    return k * 2\n"

# (id, source, words of the refusal, the line it names)
REFUSED = [
    ("module-def",
     "def fmt(n: int) -> int:\n    return n * 2\n\nprint(fmt(7))\n", BOUND, 1),
    ("module-variable-holding-a-function",
     H + "\nfmt = h\n\nprint(fmt(7))\n", BOUND, 4),
    ("class-constructed",
     "class fmt:\n    n: int\n\nx = fmt(3)\nprint(x.n)\n", BOUND, 1),
    ("called-from-a-function-below",
     H + "\nfmt = h\n\n\ndef g() -> int:\n    return fmt(7)\n\n\nprint(g())\n",
     BOUND, 4),
    ("parameter", H + "\ndef g(fmt) -> int:\n    return fmt(7)\n\nprint(g(h))\n",
     CALLED, 5),
    ("local", H + "\ndef g(f) -> int:\n    fmt = f\n    return fmt(7)\n\nprint(g(h))\n",
     CALLED, 6),
    ("comprehension-target",
     H + "\ndef g(xs) -> int:\n    return [fmt(1) for fmt in xs][0]\n\nprint(g([h]))\n",
     CALLED, 5),
    ("inside-f-string-braces",
     H + "\ndef g(n: int) -> int:\n    fmt = h\n    return int(f\"{fmt(n)}\")\n\nprint(g(3))\n",
     CALLED, 6),
    ("lambda-bound-to-it",
     "def g(n: int) -> int:\n    fmt = lambda k: k * 2\n    return fmt(n)\n\nprint(g(3))\n",
     CALLED, 3),
    ("in-a-method",
     H + "\nclass C:\n    def g(self, f) -> int:\n        fmt = f\n        return fmt(1)\n\nprint(C().g(h))\n",
     CALLED, 7),
    ("loop-target-in-a-function",
     H + "\ndef g(xs) -> int:\n    t = 0\n    for fmt in xs:\n        t += fmt(1)\n    return t\n\nprint(g([h]))\n",
     CALLED, 7),
    ("nested-with-an-f-string-after-it",
     "def g(n: int) -> int:\n    def fmt(k: int) -> int:\n        return k * 2\n    return fmt(n) + int(f\"{n}\")\n\nprint(g(7))\n",
     NESTED, 2),
    ("nested-f-string-in-an-inner-function",
     "def outer(n: int) -> int:\n    def fmt(k: int) -> int:\n        return k * 2\n\n    def inner(m: int) -> int:\n        return int(f\"{m}\")\n    return inner(n)\n\nprint(outer(3))\n",
     NESTED, 2),
    ("nested-f-string-in-its-own-body",
     "def outer(n: int) -> int:\n    def fmt(k: int) -> int:\n        return int(f\"{k}\")\n    return fmt(n)\n\nprint(outer(3))\n",
     NESTED, 2),
]

# (id, source, expected output): what every plane answers, CPython included
ACCEPTED = [
    ("module-variable-never-called", "fmt = 5\n\nprint(fmt + 1)\n", "6\n"),
    ("for-target", "for fmt in [1, 2]:\n    print(fmt)\n", "1\n2\n"),
    ("inside-an-if", "x = 1\nif x:\n    fmt = 5\nprint(fmt)\n", "5\n"),
    ("tuple-target", "fmt, g = 1, 2\nprint(g)\n", "2\n"),
    ("match-capture", "match 7:\n    case fmt:\n        print(fmt)\n", "7\n"),
    ("augmented", "fmt = 1\nfmt += 2\nprint(fmt)\n", "3\n"),
    ("read-in-a-function",
     "fmt = 5\n\ndef g(n: int) -> int:\n    return fmt + n\n\nprint(g(7))\n",
     "12\n"),
    ("read-in-an-f-string", "fmt = 5\nprint(f\"{fmt}\")\n", "5\n"),
    ("parameter-never-called",
     "def g(fmt: int, n: int) -> int:\n    return int(f\"{n}\") + fmt\n\nprint(g(1, 7))\n",
     "8\n"),
    ("local-string-and-an-f-string",
     "def g(n: int) -> int:\n    fmt = \"x\"\n    print(fmt + f\"{n}\")\n    return n\n\nprint(g(7))\n",
     "x7\n7\n"),
    ("local-and-an-f-string",
     "def g(n: int) -> int:\n    fmt = 5\n    return int(f\"{n}\") + fmt\n\nprint(g(7))\n",
     "12\n"),
    ("loop-target-never-called",
     "def g(xs) -> int:\n    t = 0\n    for fmt in xs:\n        t += fmt\n    return t\n\nprint(g([1, 2]))\n",
     "3\n"),
    ("nested-without-an-f-string",
     "def g(n: int) -> int:\n    def fmt(k: int) -> int:\n        return k * 2\n    return fmt(n)\n\nprint(g(7))\n",
     "14\n"),
    ("method-with-an-f-string",
     "class C:\n    def fmt(self, n: int) -> int:\n        return int(f\"{n}\")\n\nprint(C().fmt(3))\n",
     "3\n"),
    ("sibling-method-with-an-f-string",
     "class C:\n    def g(self, n: int) -> int:\n        return int(f\"{n}\")\n\n    def fmt(self, n: int) -> int:\n        return n * 2\n\nprint(C().g(3))\n",
     "3\n"),
    ("module-level-f-strings", "x = 7\nprint(f\"{x}\", f\"a{x + 1}b\")\n", "7 a8b\n"),
]

# the two hand-written front ends name the line in the parser's own prefix
_PREFIX = re.compile(r"^(M4 error line (\d+) : |silu-fe error line (\d+): )")


def _words(message):
    """The message without its prefix, and the line the prefix names."""
    m = _PREFIX.match(message)
    assert m, message
    line = m.group(2) or m.group(3)
    return message[m.end():], int(line)


@pytest.mark.parametrize("id_,src,words,line", REFUSED, ids=[c[0] for c in REFUSED])
def test_refused_by_every_compiled_plane_and_front_end(
        id_, src, words, line, workdir, selfhosted, oracle):  # noqa: F811
    program = Program(src, workdir, name="fmt")
    got = program("pybuild")
    assert got[0] == "refused" and words in got[1], got
    assert f"(line {line})" in got[1], got
    got = program("siluc")
    assert got[0] == "refused" and words in got[1], got
    assert f"error line {line} " in got[1], got
    said = {}
    for plane in FRONT_ENDS:
        got = program(plane)
        assert got[0] == "refused", f"{plane} accepts it: {got}"
        said[plane] = _words(got[1])
        assert words in said[plane][0], (plane, got)
    assert said["silu_fe"] == said["rustfe"], said
    assert said["silu_fe"][1] == line, said


# CPython refuses this one for a reason of its own (a Silu record class
# constructs without arguments), so the interpreter runs what CPython
# does not
NOT_PYTHON = ("class-constructed",)


@pytest.mark.parametrize("id_,src,words,line",
                         [c for c in REFUSED if c[0] not in NOT_PYTHON],
                         ids=[c[0] for c in REFUSED if c[0] not in NOT_PYTHON])
def test_the_interpreter_answers_what_cpython_answers(
        id_, src, words, line, workdir):  # noqa: F811
    program = Program(src, workdir, name="fmt")
    reference = program("cpython")
    assert reference[0] == "ok", reference
    assert program("interp") == reference, f"CPython: {reference}"


def test_the_refusal_is_the_front_ends_own(workdir, selfhosted):  # noqa: F811
    """Nothing reaches the interpreter: `silu interpret` runs a program
    with a user `def fmt` and calls the user's function."""
    src = "def fmt(n: int) -> int:\n    return n * 2\n\nprint(fmt(7))\n"
    program = Program(src, workdir, name="own")
    assert program("cpython") == program("interp") == ("ok", "14\n")


@pytest.mark.parametrize("id_,src,expected", ACCEPTED, ids=[c[0] for c in ACCEPTED])
def test_what_cannot_differ_stays_legal_on_every_plane(
        id_, src, expected, workdir, selfhosted, oracle):  # noqa: F811
    program = Program(src, workdir, name="legal")
    assert program("cpython") == ("ok", expected)
    for plane in ("interp",) + COMPILED:
        got = program(plane)
        assert got == ("ok", expected), f"{plane}: {got}"
    irs = [program(plane) for plane in FRONT_ENDS]
    for got in irs:
        assert got[0] == "ok", got
    assert irs[0][1] == irs[1][1], "the two hand-written front ends differ"


# with a .si module next to it: CPython cannot import that, so the
# interpreter is the reference
WITH_A_MODULE = [
    ("from-import", "from a import fmt\n\nprint(fmt(7))\n",
     "def fmt(n: int) -> int:\n    return n * 3\n", BOUND, 1, True),
    ("import-as", "import a as fmt\n\nprint(fmt.one())\n",
     "def one() -> int:\n    return 1\n", None, None, False),
]


@pytest.mark.parametrize("id_,src,module,words,line,refused", WITH_A_MODULE,
                         ids=[c[0] for c in WITH_A_MODULE])
def test_with_a_module_next_to_the_program(
        id_, src, module, words, line, refused, tmp_path, selfhosted, oracle):  # noqa: F811
    (tmp_path / "a.si").write_text(module)
    program = Program(src, str(tmp_path), name="main")
    reference = program("interp")
    for plane in COMPILED:
        got = program(plane)
        if refused:
            assert got[0] == "refused" and words in got[1], f"{plane}: {got}"
        else:
            assert got == reference == ("ok", "1\n"), (plane, got, reference)
    said = []
    for plane in FRONT_ENDS:
        got = program(plane)
        if refused:
            assert got[0] == "refused", f"{plane} accepts it: {got}"
            said.append(_words(got[1]))
            assert words in said[-1][0], (plane, got)
        else:
            assert got[0] == "ok", got
    if refused:
        assert said[0] == said[1] and said[0][1] == line, said


def test_the_rule_runs_on_an_imported_module_too(tmp_path, selfhosted, oracle):  # noqa: F811
    (tmp_path / "a.si").write_text(
        "def fmt(n: int) -> int:\n    return n\n\n\ndef one() -> int:\n    return fmt(1)\n")
    program = Program("import a\n\nprint(a.one())\n", str(tmp_path), name="main")
    for plane in COMPILED + FRONT_ENDS:
        got = program(plane)
        assert got[0] == "refused" and BOUND in got[1], f"{plane}: {got}"
    assert program("interp") == ("ok", "1\n")


def test_the_compilers_own_source_is_not_caught(workdir, selfhosted):  # noqa: F811
    """The converter's own `_call_named` has a local `fmt` AND f-strings,
    and never calls the name: the rule is about calling it, so the
    bootstrap's shape stays legal. (The corpus gates compile the real
    sources; this is the shape in the small.)"""
    src = ("def g(n: int) -> int:\n"
           "    fmt = \"%lld\"\n"
           "    print(f\"value {n}\")\n"
           "    return n + len(fmt)\n\n"
           "print(g(7))\n")
    program = Program(src, workdir, name="own")
    reference = program("cpython")
    assert reference == ("ok", "value 7\n11\n"), reference
    for plane in ("interp",) + COMPILED:
        assert program(plane) == reference, plane
    for plane in FRONT_ENDS:
        assert program(plane)[0] == "ok", plane
