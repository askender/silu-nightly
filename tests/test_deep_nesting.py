"""Deep nesting through every plane, after rattle's tests/deep.

The parity gates compare planes on the corpus; none of them asks what
happens to a program that nests further than anything in it. Measured
on 2026-12-22 (STATUS item 7): every plane had a different floor and no
test or document named any of them. The interpreter stops near 490
terms of an operator chain where CPython reaches 9,997; the Rust
oracle's front end died with signal 6 on inputs the self-hosted front
end answered; above CPython's own parenthesis limit the self-hosted and
Rust front ends accepted what the Python plane refuses.

What this file pins:

* a regression floor - well inside every plane's limit, each plane
  answers what CPython answers, CPython being run by the test itself;
* CPython's own limits, where every front end refuses: the interpreter,
  the Python-plane compiler and the two hand-written front ends take
  exactly what CPython takes at its parenthesis and indentation limits
  (bisected at run time: the numbers belong to the Python version and
  the machine), and one level past them the hand-written ones refuse in
  CPython's words on CPython's line (2026-12-23, RATTLE_PLAN B1 - they
  used to take anything and to die on a stack overflow);
* what nests with neither a bracket nor an indent (unary operators,
  `not`, conditional expressions, `elif` arms, lambda bodies), where
  the two hand-written front ends have a limit of their own, one number
  in both, past every CPython limit but lambda's;
* past every limit nothing dies: every plane refuses, none exits on a
  signal, however deep the source goes;
* the known defect of the reference planes, as strict xfails that go
  red when it is fixed (RATTLE_PLAN B6).

No limit of CPython's is written below as a number: each is bisected
at run time. The regression floor and the far-past depths are far
enough from every limit that another platform or Python build lands on
the same verdict.
"""

import re
import subprocess
import sys

import pytest

from tests.planes import (  # noqa: F401 - the fixtures are used by name
    COMPILED, FRONT_ENDS, Program, oracle, selfhosted, workdir,
)


# --- the shapes: source, and the one line each program prints ---------

def _parens(n):
    return "x = " + "(" * n + "1" + ")" * n + "\nprint(x)\n", "1\n"


def _brackets(n):
    return "x = " + "[" * n + "1" + "]" * n + "\nprint(len(x))\n", "1\n"


def _calls(n):
    return ("def same(x: int) -> int:\n    return x\n\nx = "
            + "same(" * n + "7" + ")" * n + "\nprint(x)\n"), "7\n"


def _left(n):
    return "a = 1\nx = a" + " + a" * n + "\nprint(x)\n", f"{n + 1}\n"


def _strcat(n):
    return 's = "x"\nt = s' + " + s" * n + "\nprint(len(t))\n", f"{n + 1}\n"


def _unary(n):
    return ("x = " + "-" * n + "1\nprint(x)\n",
            "1\n" if n % 2 == 0 else "-1\n")


def _ifs(n):
    lines = ["x = 0"] + ["    " * i + "if 1:" for i in range(n)]
    lines.append("    " * n + "x = 5")
    return "\n".join(lines) + "\nprint(x)\n", "5\n"


def _ternary(n):
    # `1 if 1 else (1 if 1 else ...)`: every condition holds, the first
    # value is the answer
    return "x = " + "1 if 1 else " * n + "2\nprint(x)\n", "1\n"


def _not(n):
    return ("x = " + "not " * n + "1\nprint(x)\n",
            "True\n" if n % 2 == 0 else "False\n")


def _elifs(n):
    lines = ["x = 0", "if 0:", "    pass"] + ["elif 0:", "    pass"] * n
    lines.append("print(x)")
    return "\n".join(lines) + "\n", "0\n"


def _lambdas(n):
    return ("def g() -> int:\n    x = " + "lambda: " * n
            + "1\n    return 1\n\nprint(g())\n"), "1\n"


SHAPES = {"parens": _parens, "brackets": _brackets, "calls": _calls,
          "left": _left, "strcat": _strcat, "unary": _unary, "ifs": _ifs,
          "ternary": _ternary, "not": _not, "elifs": _elifs,
          "lambdas": _lambdas}

# well inside every floor: CPython 200 / 98 / 5,900, the hand-written
# front ends 500 lambdas - and the Python planes' recursion limit, which
# stops a chain of `elif` arms near 250 (RATTLE_PLAN B6)
MODERATE = {"parens": 150, "brackets": 150, "calls": 150, "left": 300,
            "strcat": 300, "unary": 300, "ifs": 50, "ternary": 300,
            "not": 300, "elifs": 100, "lambdas": 100}

# CPython's own limits, each found by bisecting the Python that runs
# this file: brackets open at once, and indentation levels. Each shape
# nests one level per n; the pair is (a depth CPython takes, one it
# refuses)
CPYTHON_LIMITS = {"parens": (50, 1000), "brackets": (50, 1000),
                  "calls": (50, 1000), "ifs": (20, 400)}
LINE_WORDS = {"parens": "too many nested parentheses",
              "brackets": "too many nested parentheses",
              "calls": "too many nested parentheses",
              "ifs": "too many levels of indentation"}

# what nests with neither a bracket nor an indent. CPython has no rule
# for it, only its parser's stack (a MemoryError near 6,000 levels,
# lower for lambdas, and it moves with the machine). The two
# hand-written front ends count it in parser frames and stop at one
# number, a quarter of where their stack runs out; a lambda body
# restarts the whole chain of precedence and counts 24. These two are
# Silu's own numbers, the same in both front ends
FRAMES = 12000
LAMBDA_WEIGHT = 24
FRAME_SHAPES = ["unary", "ternary", "not", "elifs"]
LAMBDAS = FRAMES // LAMBDA_WEIGHT

# operator chains past what CPython can compile: the shipped compiler
# has no limit on them. The str chain stops at 1,000 because the
# self-hosted compiler is superlinear on it (3 s at 1,000, 8.6 s at
# 2,000)
PAST_CPYTHON = {"left": 10000, "unary": 10000, "strcat": 1000}

# far past every limit, in every dimension
FAR_PAST = {"parens": 100000, "calls": 100000, "ifs": 2000,
            "unary": 1000000, "ternary": 200000, "not": 200000,
            "elifs": 100000, "lambdas": 100000}
EVERY_PLANE = ("interp", "pybuild", "siluc", "silu_fe", "rustfe")


def _program(shape, n, workdir):
    src, expected = SHAPES[shape](n)
    return Program(src, workdir, name=f"{shape}_{n}"), expected


def _line_of(text):
    m = re.search(r"line (\d+)", text)
    return int(m.group(1)) if m else None


# --- 1. the regression floor ---------------------------------------------

@pytest.mark.parametrize("shape", sorted(SHAPES))
def test_at_moderate_depth_every_plane_answers_what_cpython_answers(
        shape, workdir, selfhosted, oracle):
    n = MODERATE[shape]
    program, expected = _program(shape, n, workdir)
    assert program("cpython") == ("ok", expected)
    for plane in COMPILED:
        got = program(plane)
        assert got == ("ok", expected), f"{plane} on {shape} {n}: {got}"
    for plane in FRONT_ENDS:
        got = program(plane)
        assert got[0] == "ok", f"{plane} on {shape} {n}: {got}"


# --- 2. past CPython's own limits ----------------------------------------

@pytest.mark.parametrize("shape", sorted(PAST_CPYTHON))
def test_shipped_compiler_past_cpythons_own_limits(shape, workdir, selfhosted):
    """CPython cannot compile a 10,000-term chain. The shipped compiler
    has no limit on chain length, and its answer is the one the shape's
    definition gives."""
    n = PAST_CPYTHON[shape]
    program, expected = _program(shape, n, workdir)
    got = program("siluc", timeout=300)
    assert got == ("ok", expected), f"siluc on {shape} {n}: {got}"
    got = program("silu_fe")
    assert got[0] == "ok", f"silu_fe on {shape} {n}: {got}"


@pytest.mark.parametrize("shape,n", [("left", 10000), ("unary", FRAMES),
                                     ("ternary", FRAMES), ("elifs", FRAMES),
                                     ("lambdas", LAMBDAS)])
def test_oracle_front_end_takes_what_the_self_hosted_one_takes(
        shape, n, workdir, oracle):
    """The oracle's front end takes nesting as deep as the self-hosted
    one does. It used to overflow its stack (3,000 brackets, 1,300
    nested lambdas) and to copy the whole subtree below every node it
    read (20 GB, then killed by the system, at 10,000 elif arms)."""
    program, _ = _program(shape, n, workdir)
    got = program("rustfe", timeout=120)
    assert got[0] == "ok", f"silu-fe on {shape} {n}: {got}"


# --- 3. CPython's own limits ---------------------------------------------

def _cpython_compiles(shape, n, workdir):
    """(compiled?, the line CPython names when it refuses): what
    `python file` does with the shape, as a fresh process (the
    reference planes get a fresh process too)."""
    program, _ = _program(shape, n, workdir)
    r = subprocess.run(
        [sys.executable, "-c",
         "import sys\ncompile(open(sys.argv[1]).read(), sys.argv[1], 'exec')",
         program.path], capture_output=True, text=True, timeout=60)
    # the last `line N` is the compile error's own; the one before it
    # is the traceback's frame in the -c script
    found = re.findall(r"line (\d+)", r.stderr)
    return r.returncode == 0, (int(found[-1]) if found else None)


def _cpython_limit(shape, workdir):
    """The largest n for which CPython compiles the shape."""
    lo, hi = CPYTHON_LIMITS[shape]
    ok, _ = _cpython_compiles(shape, lo, workdir)
    assert ok, f"CPython should take {shape} {lo}"
    ok, _ = _cpython_compiles(shape, hi, workdir)
    assert not ok, f"CPython should refuse {shape} {hi}"
    while hi - lo > 1:
        mid = (lo + hi) // 2
        ok, _ = _cpython_compiles(shape, mid, workdir)
        if ok:
            lo = mid
        else:
            hi = mid
    return lo


@pytest.mark.parametrize("shape", ["parens", "ifs"])
def test_python_planes_refuse_exactly_where_cpython_refuses(
        shape, workdir):
    """The interpreter and the Python-plane compiler parse with CPython's
    parser: where it stops, they stop, and one level less they answer."""
    limit = _cpython_limit(shape, workdir)
    _, expected = SHAPES[shape](limit)
    for plane in ("interp", "pybuild"):
        program, _ = _program(shape, limit, workdir)
        got = program(plane)
        assert got == ("ok", expected), \
            f"{plane} must take what CPython takes ({shape} {limit}): {got}"
        program, _ = _program(shape, limit + 1, workdir)
        got = program(plane)
        assert got[0] == "refused" and got[1], \
            f"{plane} must refuse, by name, what CPython refuses ({shape} {limit + 1}): {got}"


@pytest.mark.parametrize("shape", sorted(CPYTHON_LIMITS))
def test_hand_written_front_ends_refuse_where_cpython_refuses(
        shape, workdir, selfhosted, oracle):
    """The two hand-written front ends have CPython's limits, in
    CPython's words on CPython's line: at the limit they answer, one
    level past it they refuse. They used to take anything, and the
    shipped compiler built what the Python plane refuses."""
    limit = _cpython_limit(shape, workdir)
    _, expected = SHAPES[shape](limit)
    _, cpython_line = _cpython_compiles(shape, limit + 1, workdir)
    assert cpython_line is not None
    for plane in FRONT_ENDS + ("siluc",):
        program, _ = _program(shape, limit, workdir)
        got = program(plane)
        if plane == "siluc":
            assert got == ("ok", expected), \
                f"siluc must take what CPython takes ({shape} {limit}): {got}"
        else:
            assert got[0] == "ok", f"{plane} must take {shape} {limit}: {got}"
        program, _ = _program(shape, limit + 1, workdir)
        got = program(plane)
        assert got[0] == "refused", f"{plane} must refuse {shape} {limit + 1}: {got}"
        last = got[1].strip().split("\n")[-1]
        assert last.endswith(LINE_WORDS[shape]), f"{plane} on {shape} {limit + 1}: {last}"
        assert _line_of(last) == cpython_line, \
            f"{plane} names another line than CPython ({cpython_line}): {last}"


# --- 4. what nests with neither a bracket nor an indent ------------------

@pytest.mark.parametrize("shape", FRAME_SHAPES)
def test_frame_counted_nesting_is_taken_to_the_limit_and_refused_past_it(
        shape, workdir, selfhosted, oracle):
    """One budget of parser frames in each hand-written front end, the
    same number in both: at the limit every plane answers, one level
    past it the shipped compiler refuses by name - never by dying, as
    the self-hosted front end did (2,371 lambdas, 56,234 unary
    operators)."""
    program, expected = _program(shape, FRAMES, workdir)
    for plane in FRONT_ENDS:
        assert program(plane)[0] == "ok", f"{plane} on {shape} {FRAMES}"
    assert program("siluc", timeout=300) == ("ok", expected)
    program, _ = _program(shape, FRAMES + 1, workdir)
    for plane in FRONT_ENDS + ("siluc",):
        got = program(plane)
        assert got[0] == "refused", f"{plane} on {shape} {FRAMES + 1}: {got}"
        assert "too deeply nested" in got[1], f"{plane} on {shape} {FRAMES + 1}: {got}"


def test_a_lambda_body_counts_24_frames_of_the_same_budget(
        workdir, selfhosted, oracle):
    """A lambda body restarts the whole chain of precedence, so it
    costs what a level of each of them costs: 500 are taken and the
    501st is refused, alone or on top of other nesting."""
    program, expected = _program("lambdas", LAMBDAS, workdir)
    for plane in FRONT_ENDS:
        assert program(plane)[0] == "ok", f"{plane} on lambdas {LAMBDAS}"
    assert program("siluc", timeout=300) == ("ok", expected)
    program, _ = _program("lambdas", LAMBDAS + 1, workdir)
    for plane in FRONT_ENDS + ("siluc",):
        got = program(plane)
        assert got[0] == "refused" and "too deeply nested" in got[1], \
            f"{plane} on lambdas {LAMBDAS + 1}: {got}"

    # one budget: a lambda and unary operators add up
    for n, taken in ((FRAMES - LAMBDA_WEIGHT, True),
                     (FRAMES - LAMBDA_WEIGHT + 1, False)):
        src = ("def g() -> int:\n    x = lambda: " + "-" * n
               + "1\n    return 1\n\nprint(g())\n")
        program = Program(src, workdir, name=f"mixed_{n}")
        for plane in FRONT_ENDS:
            got = program(plane)
            assert (got[0] == "ok") == taken, \
                f"{plane} on 1 lambda and {n} unary operators: {got}"


# --- 5. far past every limit ---------------------------------------------

@pytest.mark.parametrize("shape", sorted(FAR_PAST))
def test_far_past_every_limit_every_plane_refuses_and_none_dies(
        shape, workdir, selfhosted, oracle):
    n = FAR_PAST[shape]
    program, _ = _program(shape, n, workdir)
    for plane in EVERY_PLANE:
        got = program(plane, timeout=300)
        assert got[0] == "refused", f"{plane} on {shape} {n}: {got}"
        assert got[1].strip(), f"{plane} on {shape} {n}: refused without a word"


# --- 6. the reference planes' known defect -------------------------------

@pytest.mark.xfail(strict=True, reason="the Python recursion limit: the "
                   "reference planes stop near 490 terms of an operator "
                   "chain (RATTLE_PLAN B6)")
@pytest.mark.parametrize("plane", ["interp", "pybuild"])
@pytest.mark.parametrize("shape", ["left", "strcat", "unary"])
def test_reference_plane_runs_a_thousand_term_chain_like_cpython(
        plane, shape, workdir, selfhosted):
    """CPython compiles and runs 1,000 terms of a chain; a reference
    plane that cannot is weaker than the language it is the reference
    for, and the shipped compiler (10,000 terms, above) disagrees with
    it on programs nobody can check."""
    program, expected = _program(shape, 1000, workdir)
    reference = program("cpython")
    if reference[0] != "ok":
        pytest.skip(f"CPython {sys.version.split()[0]} itself does not "
                    f"compile a 1,000-term {shape} chain on this machine")
    assert reference == ("ok", expected), reference
    got = program(plane)
    assert got == ("ok", expected), f"{plane} on {shape} 1000: {got}"
