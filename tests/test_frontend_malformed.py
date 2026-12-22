"""Malformed and edge-shaped programs through all three front ends.

The self-hosted (silu_fe) and the Rust (silu-fe) front ends are written
by hand; the python front end rides CPython's ast. For an illegal
program each of them has to refuse - a non-zero exit, never IR - and
for a legal one they have to agree on the IR.

Every program in the malformed tables is offered to CPython first
(compile()), so they cannot pin a shape that is legal Python; every
program that has to be accepted is compiled by CPython as well. Where
the three refuse legal Python (the Silu subset), the test says so.
Error TEXT is not pinned unless the hand-written front ends own it.

Shapes, with the defect each one found (all three planes unless noted):

- a literal whose text is a delimiter (`xs = ["]"]`): the hand-written
  front ends compared token text without the OP kind check and read the
  literal as the closing bracket - a legal program rejected;
- diamond imports / a second import of a module that imports
  something: the self-hosted front end mutated the caller's import
  stack and reported a bogus "import cycle";
- `from m import x as y`: the alias was dropped by all three, the IR
  used an unknown `y`; `class C(Enum)` and `A = B = 3` were missing
  from the module exports the hand-written front ends rewrite `m.X`
  with;
- an unterminated string / f-string brace: accepted, the rest of the
  file became the constant;
- CRLF / CR line endings: rejected ("expected end of line"), or the
  whole file vanished into one token, or the literal kept the CR;
- indentation: a mis-indented line joined a block, or a dedent to a
  column no open block owns started a new statement one level out;
- the Rust front end alone: `-2 ** 2` parsed as (-2) ** 2, and an
  f-string's format spec / conversion was dropped instead of refused;
- `from c import fn as f`: the python front end rebuilt the kept import
  node without the alias;
- a backslash-newline inside a string literal kept both characters.
"""

import json
import os
import subprocess
import sys

import pytest

from tests import REPO, ensure_fe_binary

RUST_FE = os.path.join(REPO, "reference", "rust", "target", "debug",
                       "silu-fe")


# ---------- the three planes ----------

def _write(tmp_path, name, text):
    """text is written byte-exact: line endings are the test's business."""
    path = tmp_path / name
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)
    return path


def _planes(tmp_path, files):
    """{'py'|'sh'|'rs': CompletedProcess} for files['main.si']."""
    for name, text in files.items():
        _write(tmp_path, name, text)
    main = str(tmp_path / "main.si")
    py = subprocess.run(
        [sys.executable, "-m", "silu", "ir", main, "--format", "json"],
        capture_output=True, timeout=120, cwd=REPO)
    # the front end binary resolves imports relative to ITS cwd
    sh = subprocess.run(
        [ensure_fe_binary()], stdin=open(main, "rb"), capture_output=True,
        timeout=120, cwd=str(tmp_path))
    planes = {"py": py, "sh": sh}
    if os.path.exists(RUST_FE):
        planes["rs"] = subprocess.run(
            [RUST_FE, main], capture_output=True, timeout=120, cwd=REPO)
    return planes


def _cpython_rejects(source):
    with pytest.raises(SyntaxError):
        compile(source, "<silu>", "exec")


def _hand_written(planes):
    """stdout + stderr of each hand-written front end that is built."""
    return [planes[name].stdout + planes[name].stderr
            for name in ("sh", "rs") if name in planes]


def _assert_rejected(tmp_path, files):
    """Every front end exits non-zero (and says why on its own terms)."""
    planes = _planes(tmp_path, files)
    for name, r in planes.items():
        assert r.returncode != 0, (
            f"the {name} front end accepted a malformed program:\n"
            f"{r.stdout.decode('utf-8', 'replace')[:400]}")
    return planes


def _assert_agree(tmp_path, files):
    """Every front end accepts, and the IR is one."""
    planes = _planes(tmp_path, files)
    for name, r in planes.items():
        assert r.returncode == 0, (
            f"the {name} front end rejected a legal program: "
            f"{(r.stdout + r.stderr).decode('utf-8', 'replace')[-400:]}")
    irs = [json.loads(r.stdout.decode("utf-8")) for r in planes.values()]
    for other in irs[1:]:
        assert other == irs[0]
    return irs[0]


def _ir_text(ir):
    return json.dumps(ir, separators=(",", ":"))


# ---------- delimiters: a delimiter-shaped literal is a value ----------

@pytest.mark.parametrize("source,needle", [
    ('xs = ["]"]\nprint(xs[0])\n', '["const","]"]'),
    ('xs = [1, "]"]\nprint(len(xs))\n', '["const","]"]'),
    ('t = (1, ")")\nprint(t[1])\n', '["const",")"]'),
    ('t = (")",)\nprint(t[0])\n', '["tuple",[["const",")"]]]'),
    ('x = {"}"}\nprint(len(x))\n', '["set",[["const","}"]]]'),
    ('x = {b"}"}\nprint(len(x))\n', '["set",[["const_b","}"]]]'),
    ('d = {1: 2, "}": 3}\nprint(d[1])\n',
     '["dict",[[["const",1],["const",2]],[["const","}"],["const",3]]]]'),
    ('d = {1: {"}": 3}}\nprint(len(d[1]))\n', '["const","}"]'),
    ("def f(a: str, b: str) -> str:\n    return a + b\n\n"
     'print(f("x", ")"))\n',
     '["call",["name","f"],[["const","x"],["const",")"]],[]]'),
    # a slice bound that is a ":" / "]" string: the bound test used to
    # skip the expression and fail on the literal
    ('s = "abcd"\nprint(s[:":"])\n',
     '["subscript",["name","s"],["slice",null,["const",":"],null]]'),
    ('s = "abcd"\nprint(s[":":2])\n',
     '["subscript",["name","s"],["slice",["const",":"],["const",2],null]]'),
    ('s = "abcd"\nprint(s[1:":":2])\n',
     '["slice",["const",1],["const",":"],["const",2]]'),
    ('d = {}\nprint(d[1, "]"])\n',
     '["subscript",["name","d"],["tuple",[["const",1],["const","]"]]]'),
    ('d = {}\nprint(d["]", ])\n',
     '["subscript",["name","d"],["tuple",[["const","]"]]]'),
])
def test_delimiter_shaped_literal_is_a_value(tmp_path, source, needle):
    """Legal Python; the hand-written parsers used to answer "expected
    ']', got ']'" - they matched the literal's TEXT as the bracket."""
    compile(source, "<silu>", "exec")
    ir = _assert_agree(tmp_path, {"main.si": source})
    assert needle in _ir_text(ir)


# ---------- delimiters: missing or replaced, nobody parses on ----------

MALFORMED_DELIMITERS = [
    "def f(a: int)\n    return a\n",
    "x = [1, 2\nprint(x)\n",
    "x = 1\nif x\n    print(1)\n",
    "x = (1 + 2\n",
    "d = {1 2}\n",
    "def f(a: int, b: int) -> int:\n    return a + b\n\nprint(f(1 2))\n",
    "for i in range(3)\n    print(i)\n",
    "class A\n    pass\n",
    "x = lambda a b: a\n",
    "x = 1 y = 2\n",
    "x = ]\n",
    "x = [1,)\n",
    "def f(:):\n    pass\n",
    "x = 1\nmatch x:\n    case 1\n        pass\n",
    "x = {1: }\n",
    "print(1,\n",
    "x = 1\nprint(:x)\n",
    "x = 1\nprint(x..)\n",
    "def f(a: int) -> int:\n    return a\n\nprint(f(if=1))\n",
    "x = 1\nif x:\n    print(1)\nelse\n    print(2)\n",
    "while True\n    break\n",
    "def f() -> int:\n    return (1\n\nprint(f())\n",
    "x = 1\nprint(x * * 2)\n",
    "x = 1\nprint(x y)\n",
    "@export\nx = 1\n",
    "def f() -> int:\n    return 0\n\nf() = 1\n",
    "1 = x\n",
    "import ,\n",
    "from x a, b\n",
    "import x as\n",
    "x:\n",
    "x = 1 $ 2\n",
    "x = a ? b : c\n",
    "x = a \\ b\n",
]


@pytest.mark.parametrize("source", MALFORMED_DELIMITERS,
                         ids=lambda s: s.splitlines()[0][:40])
def test_malformed_delimiters_rejected(tmp_path, source):
    _cpython_rejects(source)
    _assert_rejected(tmp_path, {"main.si": source})


# ---------- unterminated literals ----------

UNTERMINATED = [
    's = "abc\n',                       # file ends inside the string
    "s = 'abc\n",
    's = "abc\nprint(s)\n',             # the quote never closes on the line
    's = b\'abc\n',
    's = f"abc{n}\n',
    's = "abc\\\n',                      # the escape eats the end of file
    's = """abc\ndef g() -> int:\n    return 1\n',
    'def f() -> int:\n    s = "abc\n    return 1\n\nprint(f())\n',
]


@pytest.mark.parametrize("source", UNTERMINATED,
                         ids=lambda s: s.splitlines()[0][:40])
def test_unterminated_literal_rejected(tmp_path, source):
    """CPython: "unterminated string literal". The hand-written lexers
    ran on to the end of the file and made the rest of the program the
    constant - `s = "abc` / `print(1)` compiled to a string named s."""
    _cpython_rejects(source)
    planes = _assert_rejected(tmp_path, {"main.si": source})
    for out in _hand_written(planes):
        assert b"unterminated" in out


@pytest.mark.parametrize("source", [
    's = """abc\ndef"""\nprint(s)\n',
    's = "a\\"b"\nprint(s)\n',
    "s = \"a'b\"\nprint(s)\n",
    'n = 3\ns = f"a{n}b"\nprint(s)\n',
    "s = b'ab'\nprint(len(s))\n",
    's = "it\'s \\n \\t \\\\ \\x41 \\u00e9"\nprint(len(s))\n',
])
def test_terminated_literals_agree(tmp_path, source):
    compile(source, "<silu>", "exec")
    _assert_agree(tmp_path, {"main.si": source})


# ---------- f-string braces ----------

@pytest.mark.parametrize("source,message", [
    ('n = 3\ns = f"a{n}b}"\n', b"single '}' is not allowed"),
    ('s = f"}a"\n', b"single '}' is not allowed"),
    ('n = 3\ns = f"a{n"\n', b"never closed"),
    ('s = f"a{"\n', b"never closed"),
])
def test_fstring_brace_errors_rejected(tmp_path, source, message):
    """CPython 3.12: "f-string: single '}' is not allowed" / "expecting
    '}'". The hand-written parsers took the stray brace as text and ran
    the replacement field to the end of the literal."""
    _cpython_rejects(source)
    planes = _assert_rejected(tmp_path, {"main.si": source})
    for out in _hand_written(planes):
        assert message in out


@pytest.mark.parametrize("source", [
    's = f"a{{b}}"\nprint(s)\n',
    'n = 3\ns = f"{n}}}"\nprint(s)\n',
    's = f"{{}}"\nprint(s)\n',
    "d = {\"a\": 1}\ns = f\"{d['a']}\"\nprint(s)\n",
    'n = 3\ns = f"{{{n}}}"\nprint(s)\n',
])
def test_fstring_escaped_braces_agree(tmp_path, source):
    compile(source, "<silu>", "exec")
    _assert_agree(tmp_path, {"main.si": source})


@pytest.mark.parametrize("source", [
    'n = 3.14159\nprint(f"{n:.2f}")\n',
    'n = 1\nprint(f"{n!r}")\n',
    'n = 1\nprint(f"{n=}")\n',
])
def test_fstring_spec_conversion_rejected_by_all(tmp_path, source):
    """Legal Python, outside the Silu subset: every front end refuses.
    The Rust front end used to parse only the leading expression, so
    f"{x:.2f}" and f"{x!r}" came out as fmt(x) - the spec dropped."""
    compile(source, "<silu>", "exec")
    planes = _assert_rejected(tmp_path, {"main.si": source})
    for out in _hand_written(planes):
        assert b"f-string" in out


# ---------- expression and literal values the front ends decide ----------

@pytest.mark.parametrize("source,needle", [
    # unary minus binds looser than ** on the left: -(2 ** 2), CPython's -4.
    # The Rust parser fed parse_unary into the pow base: (-2) ** 2
    ("x = -2 ** 2\nprint(x)\n", '["-",["**",["const",2],["const",2]]]'),
    ("x = 2\nprint(-x ** 2)\n", '["-",["**",["name","x"],["const",2]]]'),
    ("print(2 ** -2)\n", '["**",["const",2],["-",["const",2]]]'),
    ("print(2 ** 3 ** 2)\n", '["**",["const",2],["**",["const",3],["const",2]]]'),
    # backslash-newline is a line continuation: "ab". Both hand-written
    # unescapers kept the two characters (a four-character constant)
    ('s = "a\\\nb"\nprint(len(s))\n', '["assign","s",["const","ab"],null]'),
    ('s = """a\\\nb"""\nprint(len(s))\n', '["assign","s",["const","ab"],null]'),
])
def test_expression_values_agree(tmp_path, source, needle):
    compile(source, "<silu>", "exec")
    ir = _assert_agree(tmp_path, {"main.si": source})
    assert needle in _ir_text(ir)


# ---------- line endings ----------

PROGRAM = (
    "# leading comment\n"
    '"""module doc\nsecond line"""\n'
    "G: int = 1\n\n\n"
    "def add(a: int,\n"
    "         b: int) -> int:\n"
    "    # inner comment\n"
    '    s = "x"\n'
    "    return a + b + G\n\n\n"
    "def main() -> int:\n"
    "    t = (1,\n"
    "         2)\n"
    "    if t[0] < 2:\n"
    "        print(add(1,\n"
    "                  2), t[1])\n"
    "    return 0\n\n\n"
    "main()\n"
)


@pytest.mark.parametrize("ending", ["\r\n", "\r"],
                         ids=["CRLF", "CR"])
def test_program_line_endings_agree_with_lf(tmp_path, ending):
    """A CRLF file is the same program as the LF file. The hand-written
    lexers took the CR for an operator ("expected end of line") - and
    a CR-only file, having no LF at all, became one unterminated token:
    an empty module with exit status 0."""
    compile(PROGRAM.replace("\n", ending), "<silu>", "exec")
    lf = _assert_agree(tmp_path / "lf", {"main.si": PROGRAM})
    other = _assert_agree(tmp_path / "other",
                          {"main.si": PROGRAM.replace("\n", ending)})
    assert other == lf
    assert '"module doc\\nsecond line"' in _ir_text(lf)


def test_crlf_inside_triple_quoted_literal(tmp_path):
    """The line break inside the literal is one LF, as in CPython (and
    as in the python front end's text-mode read); it kept the CR."""
    source = 's = """a\r\nb"""\r\nprint(len(s))\r\n'
    compile(source, "<silu>", "exec")
    ir = _assert_agree(tmp_path, {"main.si": source})
    assert '["const","a\\nb"]' in _ir_text(ir)


def test_raw_cr_in_single_quoted_literal_rejected(tmp_path):
    """A CR ends the line (CPython: "unterminated string literal")."""
    source = 's = "a\rb"\n'
    _cpython_rejects(source)
    _assert_rejected(tmp_path, {"main.si": source})


# ---------- indentation ----------

BAD_INDENTATION = [
    "x = 1\nif x:\nprint(\"a\")\n",                       # no block
    "x = 1\nif x:\n",                                     # nothing after the header
    "x = 0\nwhile x < 3:\nx += 1\n",
    "for i in range(2):\nprint(i)\n",
    "def f() -> int:\nreturn 1\n",
    "class A:\npass\n",
    "x = 1\nmatch x:\ncase 1:\n    pass\n",
    "x = 1\nmatch x:\n",
    "x = 1\nif x:\n    a = 1\n        b = 2\n",          # deeper than the block
    "x = 1\ny = 2\n    z = 3\n",                         # indented at module level
    "    x = 1\n",
    "def f(n: int) -> int:\n    if n == 0:\n        return 1\n"
    "  return n\n\nprint(f(1))\n",                        # column no block owns
    "class Box:\n    w: int\n\n  def area(self) -> int:\n        return 1\n",
    "class Box:\n  w: int\n\n    def area(self) -> int:\n        return 1\n",
    "a = 1\nif a:\n    if a:\n        b = 1\n      c = 2\n",
    "x = 1\nif x:\n    pass\nelse:\n    pass\n      q = 1\n",
    "match 2:\n  case 1:\n        print(\"one\")\n    case _:\n        print(\"other\")\n",
]


@pytest.mark.parametrize("source", BAD_INDENTATION,
                         ids=lambda s: s.splitlines()[0][:40])
def test_bad_indentation_rejected(tmp_path, source):
    """CPython: "expected an indented block" / "unexpected indent" /
    "unindent does not match any outer indentation level". The
    hand-written parsers accepted any column >= the block's first: a
    mis-indented line joined the block, and a dedent to a column no
    open block owns became a statement one level out - a method that
    left its class this way turned into a free function, silently."""
    _cpython_rejects(source)
    _assert_rejected(tmp_path, {"main.si": source})


@pytest.mark.parametrize("source", [
    "def f(\n    a: int,\n    b: int,\n) -> int:\n    return a + b\n\n\n"
    "print(f(1,\n          2))\n",
    "x = 1\nif x:\n# comment at column 0\n    print(1)\n\n\nelse:\n    print(2)\n",
    "def f() -> int:\n\n    \n\t\n    return 1\n",
    "def f(n: int) -> int:\n    if n == 0:\n        return 1\n    return n\n\nprint(f(1))\n",
    "x = 2\nif x == 1:\n    print(1)\nelif x == 2:\n    print(2)\nelse:\n    print(3)\n",
    "x = 1\nif x:\n    if x:\n        print(1)\n    else:\n        print(2)\n"
    "else:\n    print(3)\n",
    "class A:\n    def f(self) -> int:\n        for i in range(2):\n"
    "            while i < 1:\n                if i:\n                    return 1\n"
    "        return 0\n",
    "def f() -> int:\n\tif True:\n\t\treturn 1\n\treturn 0\n",
    "@export\ndef f() -> int:\n    return 1\n",
    "xs = [\n    1,\n    2,\n]\nif xs:\n    print(xs[0])\n",
    "x = 2\nmatch x:\n    case 1:\n        print(1)\n    case _:\n        print(2)\n",
    "def f() -> int:\n    return 1\n\n\ndef g() -> int:\n    return 2\n",
], ids=lambda s: s.splitlines()[0][:40])
def test_legal_indentation_agree(tmp_path, source):
    compile(source, "<silu>", "exec")
    _assert_agree(tmp_path, {"main.si": source})


# ---------- imports ----------

LEAF = ("SCALE: int = 7\n\n"
        "def scale(x: int) -> int:\n    return x * SCALE\n")


def _count(ir, head, name):
    """occurrences of a `head` node whose first payload is `name`."""
    n = 0
    if isinstance(ir, list):
        if ir and ir[0] == head and len(ir) > 1 and ir[1] == name:
            n += 1
        for child in ir:
            n += _count(child, head, name)
    return n


@pytest.mark.parametrize("main_file,modules,inlined", [
    # the shared leaf imports a module of its own: after `import a` the
    # importer's stack still held a.si, so `import b` (which imports a)
    # died with "import cycle through 'a.si'"
    ("import a\nimport b\n\ndef main() -> int:\n"
     "    print(a.one() + b.two())\n    return 0\n",
     {"a.si": "import z\n\ndef one() -> int:\n    return 1\n",
      "b.si": "import a\n\ndef two() -> int:\n    return 2\n",
      "z.si": "pass\n"},
     ("func_def", "one")),
    ("import a\nimport a as a2\n\ndef main() -> int:\n"
     "    print(a.one() + a2.one())\n    return 0\n",
     {"a.si": "import z\n\ndef one() -> int:\n    return 1\n",
      "z.si": "pass\n"},
     ("func_def", "one")),
    ("import a\n\ndef use() -> int:\n    import a as a2\n    return a2.one()\n\n"
     "def main() -> int:\n    print(a.one() + use())\n    return 0\n",
     {"a.si": "import z\n\ndef one() -> int:\n    return 1\n",
      "z.si": "pass\n"},
     ("func_def", "one")),
    ("import b\nimport c\n\ndef main() -> int:\n"
     "    print(b.bv() + c.cv())\n    return 0\n",
     {"a.si": "import z\n\ndef one() -> int:\n    return 1\n",
      "b.si": "import a\n\ndef bv() -> int:\n    return 10 + a.one()\n",
      "c.si": "import e\n\ndef cv() -> int:\n    return 20 + e.ev()\n",
      "e.si": "import a\n\ndef ev() -> int:\n    return 5 + a.one()\n",
      "z.si": "pass\n"},
     ("func_def", "one")),
], ids=["diamond", "reimport-as-alias", "nested-reimport", "deep-diamond"])
def test_diamond_imports_agree_and_inline_once(tmp_path, main_file, modules,
                                               inlined):
    """Each module is inlined once, like CPython executes a module once
    (import b / import c with both importing a)."""
    files = dict(modules, **{"main.si": main_file})
    ir = _assert_agree(tmp_path, files)
    head, name = inlined
    assert _count(ir, head, name) == 1


def test_import_cycle_rejected(tmp_path):
    files = {
        "main.si": "import x\n\nprint(x.xv())\n",
        "x.si": "import y\n\ndef xv() -> int:\n    return 1\n",
        "y.si": "import x\n\ndef yv() -> int:\n    return 2\n",
    }
    planes = _assert_rejected(tmp_path, files)
    for name, r in planes.items():
        assert b"cycle" in r.stdout + r.stderr


def test_import_as_alias_agrees(tmp_path):
    """`import m as a`: the alias is bound to the module's exports."""
    main = ("import leafx as lx\n\ndef main() -> int:\n"
            "    print(lx.SCALE + lx.scale(1))\n    return 0\n")
    ir = _assert_agree(tmp_path, {"main.si": main, "leafx.si": LEAF})
    text = _ir_text(ir)
    assert '["name","SCALE"]' in text and '["name","scale"]' in text
    assert "lx" not in text


@pytest.mark.parametrize("files", [
    {"main.si": "from leafx import scale as sc\n\ndef main() -> int:\n"
                "    print(sc(6))\n    return 0\n", "leafx.si": LEAF},
    {"main.si": "def use(n: int) -> int:\n"
                "    from leafx import scale as sc\n    return sc(n)\n\n"
                "def main() -> int:\n    print(use(3))\n    return 0\n",
     "leafx.si": LEAF},
    {"main.si": "from os import path as p\n\nprint(\"ok\")\n"},
    # `__future__` is known without a file; its alias is refused all the
    # same (the reference front end exempted it for a day)
    {"main.si": "from __future__ import annotations as a\n\nprint(\"ok\")\n"},
], ids=["top-level", "nested", "foreign-module", "future-module"])
def test_from_import_alias_rejected(tmp_path, files):
    """`from m import x as y`: inlining leaves x under its own name; the
    alias y never binds. All three front ends used to drop it and emit
    a use of an unknown `y`."""
    planes = _assert_rejected(tmp_path, files)
    for name, r in planes.items():
        assert b"not part of Silu" in r.stdout + r.stderr


def test_from_c_import_alias_agrees(tmp_path):
    """The one from-import that honors an alias: external C-ABI names.
    The python front end rebuilt the kept import node without the
    alias, so the IR declared fn under its own name and every use of
    the alias was an unknown name, in the interpreter and in every
    compiled plane."""
    files = {"main.si": "from c import putchar as pc\n\n"
                        "def main() -> int:\n    return pc(65)\n"}
    ir = _assert_agree(tmp_path, files)
    assert '["c_extern",[["putchar","pc"]]]' in _ir_text(ir)


def test_the_one_import_known_without_a_si_file_agrees(tmp_path):
    """`from __future__ import ...` stays an inert import node on every
    front end: the self-hosted sources carry it and no backend reads it."""
    source = "from __future__ import annotations\n\nprint(\"ok\")\n"
    ir = _assert_agree(tmp_path, {"main.si": source})
    assert '["from_import","__future__",[["annotations",null]],0]' in _ir_text(ir)


@pytest.mark.parametrize("source,needle", [
    ("import os\n\nprint(\"ok\")\n",
     "there is no os.si next to the importing file"),
    ("import os as o\n\nprint(\"ok\")\n", "import of 'os'"),
    ("import os, sys\n\nprint(\"ok\")\n", "import of 'os'"),
    ("import a.b as c\n\nprint(\"ok\")\n",
     "dotted names are not part of Silu"),
    ("from os import path\n\nprint(\"ok\")\n",
     "there is no os.si next to the importing file"),
    ("from . import x\n\nprint(\"ok\")\n",
     "relative imports are not part of Silu"),
    ("import c\n\nprint(\"ok\")\n",
     "the C functions are declared with 'from c import ...'"),
    ("def f() -> int:\n    import os\n    return 1\n\n\nprint(f())\n",
     "there is no os.si next to the importing file"),
], ids=["plain", "as", "two", "dotted-as", "from", "relative", "plain-c",
        "in-a-function"])
def test_an_import_without_a_si_file_is_refused_by_every_front_end(
        tmp_path, source, needle):
    """A name with no .si file behind it is refused where it stands, by
    all three front ends in the same words (2026-12-23). It used to stay
    an inert import node, alias included, and the program failed at the
    first use of the name - as a NameError, whatever module was meant;
    never called, it ran on without the module."""
    compile(source, "<silu>", "exec")
    planes = _assert_rejected(tmp_path, {"main.si": source})
    for name, r in planes.items():
        text = (r.stdout + r.stderr).decode("utf-8", "replace")
        assert needle in text, f"the {name} front end says: {text[-400:]}"


@pytest.mark.parametrize("source,line", [
    ("x = 1\ny = 2\nimport os\n\nprint(\"ok\")\n", 3),
    ("import os\n\nprint(\"ok\")\n", 1),
    ("def f() -> int:\n    y = 1\n    import os\n    return 1\n\n\nprint(f())\n",
     3),
    ("x = 1\nif x:\n    import os\n\nprint(\"ok\")\n", 3),
    ("for i in range(2):\n    from os import path\n\nprint(\"ok\")\n", 2),
], ids=["third-statement", "first-statement", "in-a-function", "in-an-if",
        "in-a-for"])
def test_the_refusal_names_the_line_of_the_import(tmp_path, source, line):
    """Where the import stands: the python front end says `(line N)`, the
    hand-written ones the line in their parser's own prefix."""
    planes = _assert_rejected(tmp_path, {"main.si": source})
    text = {name: (r.stdout + r.stderr).decode("utf-8", "replace")
            for name, r in planes.items()}
    assert f"(line {line})" in text["py"], text["py"][-300:]
    assert f"M4 error line {line} :" in text["sh"], text["sh"][-300:]
    if "rs" in text:
        assert f"silu-fe error line {line}:" in text["rs"], text["rs"][-300:]


@pytest.mark.parametrize("module_name,module,main,rewritten", [
    # `class C(Enum)` is an enum_def node in the IR: not in the export
    # list of the hand-written front ends, so colors.Color stayed an
    # attribute of an unknown name
    ("colors",
     "class Color(Enum):\n    RED = 1\n    GREEN = 2\n",
     "import colors\n\ndef main() -> int:\n    print(colors.Color.GREEN)\n"
     "    return 0\n",
     '["attribute",["name","Color"],"GREEN"]'),
    ("colors",
     "class Color(Enum):\n    RED = 1\n    GREEN = 2\n",
     "import colors as col\n\ndef main() -> int:\n    print(col.Color.RED)\n"
     "    return 0\n",
     '["attribute",["name","Color"],"RED"]'),
    # `A = B = 3` is one multi_assign holding two assigns
    ("consts",
     "A = B = 3\n",
     "import consts\n\ndef main() -> int:\n    print(consts.A + consts.B)\n"
     "    return 0\n",
     '["+",["name","A"],["name","B"]]'),
], ids=["enum", "enum-through-alias", "multi-assign"])
def test_module_exports_agree(tmp_path, module_name, module, main, rewritten):
    """`import m` rewrites `m.X` to `X` for every name the module binds.
    The hand-written front ends collect those names from the IR and had
    no rule for these two; the python front end (ast-level) had."""
    ir = _assert_agree(tmp_path, {module_name + ".si": module,
                                  "main.si": main})
    text = _ir_text(ir)
    assert rewritten in text
    for module_obj in ("colors", "col", "consts"):
        assert f'["name","{module_obj}"]' not in text
