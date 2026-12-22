"""The gap table of reference/README.md is data.

The Rust oracle implements the shapes of its corpus, not the language
of Silu: there are constructs both Silu compilers take that it refuses.
This file holds one program per row of that table. Each program must

* compile with the shipped compiler (`siluc1`: what Silu turns into
  `.ll`, whether or not the program then runs) - it is Silu, and
* be refused LOUDLY by the oracle: its front end takes it, its
  converter stops with `silu-conv: ...` and the words the row names -
  never accepted, never a crash.

When the oracle learns a construct its row goes red here: delete the
row, and with it the README's. When Silu stops compiling a construct
the row goes red too. The README's table is this table rendered
(`render_table`), so the two cannot drift apart.

The complete measured list is longer than the table: every probe the
battery sends to the rust plane is recorded with the oracle's answer
in tools/probe_battery_baseline.json (the keys ending in `/rust`).

Refusals that are Silu's own rules - default parameter values, `del`
of a name, `else` on a loop, inheritance, ... - are not gaps of the
oracle: its front end refuses them where the self-hosted front end
does, in the same words (SILU_RULES below).
"""

import os
import re

import pytest

from tests import REPO
from tests.planes import Program, oracle, selfhosted, workdir  # noqa: F401

README = os.path.join(REPO, "reference", "README.md")

CONV_PREFIX = "silu-conv: unsupported in R2 milestone: "

# (label, source, the start of the converter's message; `...` at the
# end = the message goes on, usually with the IR node in Rust's notation)
GAPS = [
    # ---- statements
    ("`pass`",
     "def f():\n    pass\nf()\nprint(1)\n",
     "pass"),
    ("a keyword argument on a call",
     "def g(x):\n    return x\nprint(g(x=2))\n",
     "keyword arguments on a call to 'g'"),
    ("`print(sep=...)`",
     "print(1, 2, sep=\"-\")\n",
     "keyword arguments on a call to 'print'"),
    ("a tuple assignment",
     "a, b = 1, 2\nprint(a + b)\n",
     "tuple_assign"),
    ("a chained assignment `a = b = 1`",
     "a = b = 1\nprint(a + b)\n",
     "multi_assign"),
    ("`raise`",
     "raise ValueError(\"boom\")\n",
     "raise target"),
    ("`del xs[i]`",
     "xs = [1, 2]\ndel xs[0]\nprint(xs[0])\n",
     "delete"),
    ("a `for` over a `range` at module level",
     "for i in range(3):\n    print(i)\n",
     "range for target"),
    ("a `for` over a str at module level",
     "s = \"ab\"\nfor c in s:\n    print(c)\n",
     "module-level str for target"),
    ("a conditional expression at module level",
     "x = 1 if True else 2\nprint(x)\n",
     "main if_expr"),
    ("`range` with more than one argument",
     "def f():\n    for i in range(0, 6):\n        print(i)\n    return 1\nprint(f())\n",
     "range arity"),
    ("adding up the elements of an untyped list",
     "t = 0\nfor x in [1, 2]:\n    t += x\nprint(t)\n",
     "expr_i64 type"),
    ("a `match` capture pattern",
     "def f():\n    x = 5\n    match x:\n        case 1:\n            return 10\n"
     "        case y:\n            return y\nprint(f())\n",
     "enum variant"),
    ("a local that may be read before it is bound",
     "def f():\n    if 1:\n        x = 1\n    return x\nprint(f())\n",
     "a local of 'f' may be read before any statement that assigns it has run (x)"),
    ("a module variable read before its assignment",
     "def f():\n    return z\nprint(f())\nz = 1\n",
     "a module variable may be read before any statement that assigns it has run (z)"),
    # ---- expressions
    ("`**`",
     "print(2 ** 10)\n",
     "pow exponent"),
    ("`-x` on an int name (a negative literal is taken)",
     "x = 5\nprint(-x)\n",
     "unary minus int"),
    ("float `//` and `%`",
     "print(7.5 // 2.0)\n",
     "float op"),
    ("the bitwise operators `&` `|` `^`",
     "print(5 & 3)\n",
     "eval expr: List([Str(\"&\"), ..."),
    ("the shift operators `<<` `>>`",
     "print(1 << 3)\n",
     "eval expr: List([Str(\"<<\"), ..."),
    ("a chained comparison",
     "print(1 < 2 < 3)\n",
     "eval expr: List([Str(\"chained_compare\"), ..."),
    ("`is not`",
     "a = 1\nprint(a is not None)\n",
     "eval expr: List([Str(\"is not\"), ..."),
    ("`is` between two names (`is None` is taken)",
     "a = None\nb = None\nprint(a is b)\n",
     "eval expr: List([Str(\"is\"), ..."),
    ("`<` on str",
     "print(\"a\" < \"b\")\n",
     "cond types: List([Str(\"<\"), ..."),
    ("`==` on dict",
     "print({} == {})\n",
     "cond types: List([Str(\"==\"), ..."),
    ("a list slice",
     "xs = [1, 2, 3]\nprint(xs[0:2][0])\n",
     "eval expr: List([Str(\"slice\"), ..."),
    ("a set literal",
     "s = {1, 2}\nprint(2 in s)\n",
     "eval expr: List([Str(\"set\"), ..."),
    ("a dict comprehension",
     "print({k: 1 for k in [\"a\"]}[\"a\"])\n",
     "eval expr: List([Str(\"dict_comp\"), ..."),
    ("an f-string",
     "x = 1\nprint(f\"x={x}\")\n",
     "unknown function: fmt"),
    ("an int name as a condition",
     "def f():\n    n = 0\n    if n:\n        return 1\n    return 0\nprint(f())\n",
     "i1 expr: List([Str(\"name\"), Str(\"n\")])"),
    ("a bool local",
     "def f():\n    b = True\n    if b:\n        return 1\n    return 0\nprint(f())\n",
     "auto decl type"),
    ("`s += t` on a str",
     "s = \"a\"\ns += \"b\"\nprint(s)\n",
     "expr_i64 type"),
    ("`sum(...)`",
     "print(sum([1, 2]))\n",
     "unknown function: sum"),
    ("`list(...)`",
     "print(list([1, 2]))\n",
     "unknown function: list"),
    ("`dict(...)`",
     "print(dict([(1, 2)]))\n",
     "unknown function: dict"),
    ("a function bound to a name",
     "def sq(x):\n    return x * x\nf = sq\nprint(f(3))\n",
     "unknown name: sq"),
    ("printing a typed list",
     "xs: list[int] = [1, 2]\nprint(xs)\n",
     "print instance"),
    ("a typed list that is a local of a function",
     "def f():\n    xs: list[int] = [1, 2]\n    return xs[0]\nprint(f())\n",
     "local list literal elem"),
    ("a `for` over a typed dict",
     "d: dict[str, int] = {\"a\": 1}\nfor k in d:\n    print(k)\n",
     "for iter type in : ..."),
    ("a field read on an element of a typed list of records",
     "class P:\n    x: int\n\ndef f():\n    xs: list[P] = [P(1)]\n    return xs[0].x\nprint(f())\n",
     "local list literal elem"),
    # ---- methods
    ("`xs.pop()` `insert` `clear` `reverse`",
     "xs = [1, 2]\nprint(xs.pop())\n",
     "method base type"),
    ("`xs.count(x)`",
     "print([1, 1].count(1))\n",
     "method base in : List([Str(\"call\"), ..."),
    ("the dict methods `get` `keys` `items` `values` `pop` `setdefault` `update` `clear`",
     "d = {\"a\": 1}\nprint(d.get(\"b\", 0))\n",
     "method base type"),
    ("`s.count(x)` `rfind`",
     "s = \"abc\"\nprint(s.count(\"a\"), s.rfind(\"b\"))\n",
     "method base type"),
    ("`print(s.split())`",
     "s = \"a b\"\nprint(s.split())\n",
     "print instance"),
    ("`s.split()[i]`",
     "print(\"a b\".split()[1])\n",
     "subscript base"),
    # ---- records
    ("a record passed to a function without an annotation",
     "class P:\n    x: int\n\ndef f(p):\n    return p.x\nprint(f(P(3)))\n",
     "attribute base p in f: ..."),
    ("a field store through a list element",
     "class P:\n    x: int\nxs = [P(1), P(2)]\nxs[0].x = 5\nprint(xs[0].x)\n",
     "attribute assign class"),
    ("a record constructor with keyword arguments",
     "class P:\n    x: int\n    y: int\np = P(y=2, x=1)\nprint(p.x)\n",
     "class default ctor: non-strbuf field"),
]

LABELS = [gap[0] for gap in GAPS]


def _words(text):
    """The start of the message a row names: `...` marks that the
    message goes on."""
    return text[:-3].rstrip() if text.endswith("...") else text


def render_table():
    lines = ["| Silu compiles | the oracle's converter stops with |",
             "|---|---|"]
    lines += [f"| {label} | `{text}` |" for label, _source, text in GAPS]
    return "\n".join(lines)


@pytest.mark.parametrize("label, source, text", GAPS, ids=LABELS)
def test_the_oracle_refuses_it_loudly(label, source, text,
                                      workdir, selfhosted, oracle):  # noqa: F811
    program = Program(source, workdir, name="gap")
    shipped = program("siluc1")
    assert shipped[0] == "ok", \
        f"Silu no longer compiles this ({shipped[1][-300:]}): drop the row here and in reference/README.md"
    assert program("rustfe")[0] == "ok", \
        "the oracle's front end refuses it: not a gap of the converter"
    verdict = program("rustconv")
    assert verdict[0] == "refused", verdict
    assert verdict[1].startswith(CONV_PREFIX + _words(text)), verdict[1]


def test_the_table_names_no_label_twice():
    assert len(set(LABELS)) == len(LABELS)


TABLE_HEAD = "| Silu compiles | the oracle's converter stops with |"


def test_the_readme_shows_this_table():
    """The README's table is this table, line for line: no row there
    that is not here, none here that is not there."""
    with open(README) as h:
        readme = h.read()
    assert readme.count(TABLE_HEAD) == 1
    start = readme.index(TABLE_HEAD)
    end = readme.index("\n\n", start)
    assert readme[start:end] == render_table()


# Silu's own rules, not gaps of the oracle: its front end refuses each of
# these where the self-hosted front end does, and in the same words.
SILU_RULES = [
    ("default parameter values",
     "def f(x=1):\n    return x\nprint(f())\n"),
    ("`del` of a name",
     "x = 1\ndel x\n"),
    ("`else` on a `for`",
     "for i in range(2):\n    pass\nelse:\n    print(\"done\")\n"),
    ("`else` on a `while`",
     "i = 0\nwhile i < 2:\n    i += 1\nelse:\n    print(\"done\")\n"),
    ("inheritance",
     "class A:\n    pass\nclass B(A):\n    pass\nprint(1)\n"),
    ("a decorator other than `@export`",
     "class C:\n    @staticmethod\n    def f():\n        return 1\nprint(C.f())\n"),
    ("a user decorator",
     "def deco(f):\n    return f\n@deco\ndef g():\n    return 1\nprint(g())\n"),
    ("a `def` inside a control-flow statement at module level",
     "if True:\n    def f():\n        return 1\nprint(f())\n"),
    ("a class inside a function",
     "def f():\n    class C:\n        pass\n    return 1\nprint(f())\n"),
    ("a nested function that captures",
     "def outer(n):\n    def inner(k):\n        return k + n\n    return inner(1)\nprint(outer(3))\n"),
    ("`try`",
     "try:\n    x = 1\nexcept NameError:\n    x = 2\nprint(x)\n"),
    ("`async def`",
     "async def f():\n    return 1\nprint(1)\n"),
    ("`yield`",
     "def g():\n    yield 1\nprint(1)\n"),
    ("`global`",
     "x = 1\ndef f():\n    global x\n    x = 2\nf()\nprint(x)\n"),
    ("`with`",
     "with open(\"x\") as f:\n    pass\n"),
    ("a generator expression",
     "print(sum(x for x in [1, 2]))\n"),
    ("an f-string with a format spec",
     "x = 1.5\nprint(f\"{x:.1f}\")\n"),
    ("a module that binds the name `fmt` and calls it",
     "def fmt(n: int) -> int:\n    return n\n\nprint(fmt(1))\n"),
]

_FRONT_END_PREFIX = re.compile(
    r"^(silu-fe error line \d+: |M4 error line \d+ : |M4 hoist error: )")


def _same_words(message):
    """A front end's message without its prefix: the two front ends
    print the same words after `silu-fe error line 2: ` and
    `M4 error line 2 : `."""
    return _FRONT_END_PREFIX.sub("", message)


@pytest.mark.parametrize("label, source", SILU_RULES, ids=[r[0] for r in SILU_RULES])
def test_silus_own_rules_are_refused_by_the_oracles_front_end_too(
        label, source, workdir, selfhosted, oracle):  # noqa: F811
    """Not gaps of the oracle: these are Silu's rules. The README lists
    them apart from the gap table; this holds the list to the fact."""
    program = Program(source, workdir, name="rule")
    shipped = program("silu_fe")
    rust = program("rustfe")
    assert shipped[0] == rust[0] == "refused", (shipped, rust)
    assert _same_words(rust[1]) == _same_words(shipped[1]), (shipped, rust)
