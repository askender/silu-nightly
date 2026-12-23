"""A refusal from the typed converter names the line of the statement
it refused - on both compiled planes, in the same words.

Before 2026-12-23 (RATTLE_PLAN B3) the converter's refusals carried no
line at all: `Error building p.si: method 'zfill' is not supported on
dynamic values`, and the same from the shipped compiler behind
`siluc1 failed on the input: TypeError: ...`. On the probe battery that
was 111 of 477 probes; the front ends' refusals had lines, the
converter's had none.

IR marks a statement with a `line` node in front of it. The one funnel
a statement goes through (TypedCodegen._convert_statement_scoped)
keeps the line of the statement being converted, and every raise in
the converter goes through _at. The cases below are the shapes that
made a naive version report another line: a statement after a nested
block, a statement after nested defs (skipped by the pass that collects
them), a function body converted after the module's statements.

A refusal from a pass over the whole module (before any statement is
converted) names no line rather than a stale one.
"""

import os
import re

import pytest

from tests.planes import (  # noqa: F401 - the fixtures are used by name
    REPO, Program, selfhosted, workdir,
)


CASES = [
    ("top-level statement", "print(len(1, 2))\n",
     "len() takes exactly one argument (2 given)", 1),
    ("after other functions",
     "def a(n: int) -> int:\n    return n\n\n\ndef b(s: str) -> int:\n"
     "    return 1\n\n\nprint(b(None))\n",
     "None cannot be used as str", 9),
    ("inside a block inside a loop",
     "xs: list[int] = [1]\nfor x in xs:\n    if x:\n        print(x.upper())\n",
     "'int' object has no attribute 'upper'", 4),
    ("the else arm of an if whose body converted",
     "x = 1\nif x:\n    pass\nelse:\n    print(len(x, 1))\n",
     "len() takes exactly one argument (2 given)", 5),
    ("a statement after nested defs",
     "def outer(n):\n    def double(x):\n        return x * 2\n"
     "    def triple(x):\n        return x * 3\n"
     "    return double(n) + triple(n)\n\n\nprint(outer(4))\nprint(len(1, 2))\n",
     "len() takes exactly one argument (2 given)", 10),
    ("a module statement after functions",
     "def f(s: str) -> int:\n    return 1\n\nx = 5\nprint(x)\nprint(f(None))\n",
     "None cannot be used as str", 6),
    ("a function body after the module's statements",
     "def f(n: int) -> int:\n    return n\n\nx = 5\nprint(x)\n\n\n"
     "def g(s: str) -> int:\n    return len(s, 1)\n",
     "len() takes exactly one argument (2 given)", 9),
    ("a method body",
     "class C:\n    n: int\n\n    def twice(self) -> int:\n"
     "        return self.n + self.n\n\n    def bad(self) -> int:\n"
     "        return len(1, 2)\n\n\nprint(1)\n",
     "len() takes exactly one argument (2 given)", 8),
    ("a loop body",
     "xs: list[int] = [1, 2]\nfor x in xs:\n    print(x)\n    print(len(x, 1))\n",
     "len() takes exactly one argument (2 given)", 4),
    ("the second case of a match",
     "x = 2\nmatch x:\n    case 1:\n        print(1)\n    case _:\n"
     "        print(len(x, 1))\n",
     "len() takes exactly one argument (2 given)", 6),
    ("a statement spread over lines names its first",
     "def f(a: int, b: int) -> int:\n    return a + b\n\n\nprint(\n    f(\n"
     "        1,\n        2,\n        3,\n    )\n)\n",
     "call to 'f' with 3 args (expected 2)", 5),
    ("a keyword argument",
     "def f(a: int, b: int) -> int:\n    return a + b\n\n\nprint(f(1,\n"
     "      b=2,\n      a=3))\n",
     "f() got multiple values for argument 'a'", 5),
    # a NotImplementedError inside a function, as every other refusal:
    # the line once, the same words on both planes. The Python plane
    # used to wrap the body in a re-raise with a lead (`in function 'h':
    # ...`, a lead the self-hosted plane never had) and run the message
    # through _at a second time: `(line 7) (line 7)`
    ("a NotImplementedError inside a function, the line once",
     "def g(xs, ys):\n    xs[0] = 5\n    return ys[0]\n\n\n"
     "def h(a: list[int], b: list[int]):\n    return g(a, b)\n\n\n"
     "print(h([1, 2], [7, 8]))\n",
     "cannot compile the call of 'g' with the argument "
     "'a' (a list of another representation inside 'g', where its "
     "parameter 'xs' is a copy): the function reads its parameter 'ys' "
     "after changing its copy, and that may be the same list", 7),
    # a pass over the whole module, before any statement is converted:
    # no line, and none made up
    ("a pass over the whole module", "def sqrt(x):\n    return x\n\n\nprint(sqrt(4.0))\n",
     "is a name the generated code already uses", None),
]


def _tail(verdict):
    """What the plane says after its own prefix. The shipped compiler
    adds the exception's class; the Python plane does not."""
    last = verdict[1].strip().split("\n")[-1]
    # the path ends at the first ": " - the message may hold more of them
    m = re.search(r"Error building .*?: (.*)$", last)
    if m is None:
        m = re.search(r"failed on the input: (.*)$", last)
    tail = m.group(1) if m else last
    return re.sub(r"^[A-Za-z.]*Error: ", "", tail)


@pytest.mark.parametrize("shape,src,words,line", CASES,
                         ids=[case[0] for case in CASES])
def test_a_converter_refusal_names_its_line_on_both_planes(
        shape, src, words, line, workdir, selfhosted):
    program = Program(src, workdir, name="p")
    got = {plane: program(plane) for plane in ("pybuild", "siluc")}
    for plane, verdict in got.items():
        assert verdict[0] == "refused", f"{plane} on {shape}: {verdict}"
    assert _tail(got["pybuild"]) == _tail(got["siluc"]), got
    tail = _tail(got["pybuild"])
    assert words in tail, tail
    if line is None:
        assert "(line " not in tail, tail
    else:
        assert tail.endswith(f"{words} (line {line})"), tail
        # once: a message that embeds another refusal's message must not
        # go through _at again
        assert tail.count(" (line ") == 1, tail


def test_an_accepted_program_still_builds_identically_on_both_planes(
        workdir, selfhosted):
    """The bookkeeping changes no byte of what is built: the shapes
    above with the refusing statement replaced by a legal one."""
    src = ("def outer(n):\n    def double(x):\n        return x * 2\n"
           "    def triple(x):\n        return x * 3\n"
           "    return double(n) + triple(n)\n\n\n"
           "def b(s: str) -> int:\n    return len(s)\n\n"
           "xs: list[int] = [1, 2]\nfor x in xs:\n    if x:\n"
           "        print(x)\n    else:\n        print(0 if False else len(xs))\n"
           "print(outer(4), b('abc'))\n")
    program = Program(src, workdir, name="p")
    expected = program("cpython")
    assert expected[0] == "ok", expected
    for plane in ("pybuild", "siluc"):
        assert program(plane) == expected, plane


TYPED = ("silu/typed_codegen.py", "silu/typed_call.py", "silu/typed_expr.py",
         "silu/typed_match.py", "silu/typed_helpers.py")


def _inside_the_parentheses(text, open_at):
    """The argument text of the call whose `(` is at open_at."""
    depth = 0
    for i in range(open_at, len(text)):
        if text[i] == "(":
            depth += 1
        elif text[i] == ")":
            depth -= 1
            if depth == 0:
                return text[open_at + 1:i]
    return text[open_at:]


@pytest.mark.parametrize("rel", TYPED)
def test_no_refusal_passes_another_refusals_message_through_at(rel):
    """A message that already went through _at ends in `(line N)`. The
    wrapper around a function's body embedded the caught refusal's
    message in its own and called _at on that - the line came out twice.
    A message with a caught exception's text in it is not given to _at."""
    text = open(os.path.join(REPO, rel), encoding="utf-8").read()
    for m in re.finditer(r"\b_at\(", text):
        argument = _inside_the_parentheses(text, m.end() - 1)
        embedded = re.search(r"\{e\}|\{_e\}|\{exc\}|str\(e\)|str\(_e\)",
                             argument)
        assert embedded is None, (rel, argument.strip()[:120])
