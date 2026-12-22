"""An import whose module has no .si file is refused at the import.

Until 2026-12-23 such an import was left in place as a "builtin/foreign
module" on every plane: the program ran on without the module, and the
first use of its name failed as a NameError - or nothing failed at all
when nothing used it. CPython raises ModuleNotFoundError at the import.

Now the three front ends refuse it where it stands, in the same words,
naming the module; the interpreter - the reference plane - raises
CPython's ModuleNotFoundError when execution reaches the import, and
only then. Two imports are known without a file: `from c import f`
(the C ABI) and `from __future__ import ...` (inert; the self-hosted
sources carry it).
"""

import pytest

from tests.planes import (COMPILED, FRONT_ENDS, Program, oracle,  # noqa: F401
                          selfhosted, workdir)

MISSING = "there is no nosuchmod.si next to the importing file"

REFUSED = {
    "import": "import nosuchmod\nprint(\"after\")\n",
    "import as": "import nosuchmod as m\nprint(\"after\")\n",
    "from": "from nosuchmod import f\nprint(\"after\")\n",
    "in a function that is never called":
        "def g():\n    import nosuchmod\n    return 1\nprint(\"after\")\n",
    "in a function that is called":
        "def g():\n    import nosuchmod\n    return 1\nprint(g())\n",
}

# CPython has these modules; Silu has no module of that name, and the
# words say so
STDLIB = {
    "math": "import math\nprint(\"after\")\n",
    "dotted": "import os.path\nprint(\"after\")\n",
}


@pytest.mark.parametrize("src", REFUSED.values(), ids=list(REFUSED))
def test_every_compiled_plane_refuses_it_naming_the_module(src, workdir, selfhosted, oracle):  # noqa: F811
    program = Program(src, workdir, name="missing")
    for plane in COMPILED:
        got = program(plane)
        assert got[0] == "refused", f"{plane} answers {got}"
        assert MISSING in got[1], got
    for plane in FRONT_ENDS:
        got = program(plane)
        assert got[0] == "refused", f"{plane} answers {got}"
        assert MISSING in got[1], got


RAISES = [src for key, src in REFUSED.items() if "never" not in key]


@pytest.mark.parametrize("src", RAISES, ids=[k for k in REFUSED if "never" not in k])
def test_the_interpreter_raises_what_cpython_raises(src, workdir):  # noqa: F811
    program = Program(src, workdir, name="missing")
    reference = program("cpython")
    got = program("interp")
    assert reference[0] == "refused" and "ModuleNotFoundError" in reference[1]
    assert got[0] == "refused" and "No module named 'nosuchmod'" in got[1], got


def test_an_import_inside_a_function_nothing_calls(workdir, selfhosted, oracle):  # noqa: F811
    """CPython runs it and so does the interpreter: the import is never
    reached. The compilers refuse it when they expand imports - they
    hoist an in-body import to module level, and a module that is not
    there cannot be inlined."""
    src = REFUSED["in a function that is never called"]
    program = Program(src, workdir, name="never")
    reference = program("cpython")
    assert reference == ("ok", "after\n")
    assert program("interp") == reference
    for plane in COMPILED:
        got = program(plane)
        assert got[0] == "refused" and MISSING in got[1], (plane, got)


def test_an_import_nothing_uses_still_refuses_to_run_without_its_module(
        workdir, selfhosted):  # noqa: F811
    """CPython runs `import math` (the module exists) and so did every
    Silu plane, without the module. That is the difference the rule
    closes: what Silu cannot import it says it cannot."""
    src = "import math\nprint(\"after\")\n"
    program = Program(src, workdir, name="stdlib")
    assert program("cpython") == ("ok", "after\n")
    assert program("interp")[0] == "refused"
    assert program("pybuild")[0] == "refused"


@pytest.mark.parametrize("src", [
    "from c import sqrt\nprint(sqrt(4.0))\n",
    "from __future__ import annotations\nprint(\"after\")\n",
])
def test_the_two_imports_known_without_a_file_still_work(
        src, workdir, selfhosted):  # noqa: F811
    program = Program(src, workdir, name="known")
    for plane in COMPILED:
        assert program(plane)[0] == "ok", plane
    for plane in FRONT_ENDS:
        assert program(plane)[0] == "ok", plane


@pytest.mark.parametrize("src,line", [
    ("x = 1\ny = 2\nimport nosuchmod\nprint(\"after\")\n", 3),
    ("def g():\n    y = 1\n    import nosuchmod\n    return 1\nprint(g())\n",
     3),
], ids=["third-statement", "in-a-function"])
def test_the_refusal_says_on_which_line_the_import_stands(
        src, line, workdir, selfhosted, oracle):  # noqa: F811
    program = Program(src, workdir, name="line")
    assert f"(line {line})" in program("pybuild")[1]
    assert f"line {line} :" in program("siluc1")[1]
    assert f"line {line} :" in program("silu_fe")[1]
    assert f"line {line}:" in program("rustfe")[1]


A = "def fa() -> int:\n    return 1\n"
B = "import a\n\ndef fb() -> int:\n    return a.fa() + 1\n"


@pytest.mark.parametrize("src,expected", [
    ("import a\n\nprint(a.fa())\n", "1\n"),
    ("import a as x\n\nprint(x.fa())\n", "1\n"),
    ("import a\nimport b\n\nprint(b.fb())\n", "2\n"),
    ("def g() -> int:\n    import a\n    import b\n    return b.fb()\n\n\nprint(g())\n",
     "2\n"),
    ("from __future__ import annotations\nimport b\n\nprint(b.fb())\n", "2\n"),
    ("from a import fa\n\nprint(fa())\n", "1\n"),
], ids=["plain", "alias", "diamond", "two-in-a-function", "after-a-future",
        "from"])
def test_imports_that_resolve_still_inline_on_every_plane(
        tmp_path, src, expected, selfhosted, oracle):  # noqa: F811
    """The rule refuses what Silu does not have; a .si file next to the
    program inlines as before. CPython is no reference here (it cannot
    import a .si file): the interpreter is."""
    (tmp_path / "a.si").write_text(A)
    (tmp_path / "b.si").write_text(B)
    program = Program(src, str(tmp_path), name="main")
    reference = program("interp")
    assert reference == ("ok", expected), reference
    for plane in COMPILED:
        assert program(plane) == reference, plane
    irs = [program(plane) for plane in FRONT_ENDS]
    for got in irs:
        assert got[0] == "ok", got
    assert irs[0][1] == irs[1][1], "the two hand-written front ends differ"


def test_plain_import_c_is_refused_with_the_form_that_works(workdir, selfhosted, oracle):  # noqa: F811
    program = Program("import c\nprint(\"after\")\n", workdir, name="plainc")
    for plane in COMPILED + FRONT_ENDS:
        got = program(plane)
        assert got[0] == "refused", f"{plane} answers {got}"
        assert "the C functions are declared with 'from c import ...'" in got[1], got
