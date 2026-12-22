"""Deep nesting through every plane, after rattle's tests/deep.

The parity gates compare planes on the corpus; none of them asks what
happens to a program that nests further than anything in it. Measured
on 2026-12-22 (STATUS item 7): every plane had a different floor and no
test or document named any of them. The interpreter stops near 490
terms of an operator chain where CPython reaches 9,997; the Rust
oracle's front end dies with signal 6 on inputs the self-hosted front
end answers; above CPython's own parenthesis limit the self-hosted and
Rust front ends accept what the Python plane refuses.

What this file pins:

* a regression floor - well inside every plane's limit, each plane
  answers what CPython answers, CPython being run by the test itself;
* the Python-family planes refuse exactly where CPython refuses, at
  CPython's own parenthesis and indentation limits (bisected at run
  time: the numbers belong to the Python version and the machine);
* the known defect of the reference planes, as strict xfails that go
  red when it is fixed (RATTLE_PLAN B6).

The oracle's stack overflow is NOT pinned here: pinning it means
aborting the oracle in every test run, and macOS writes a crash report
for each abort. Its floor is asserted (a thousand deep must answer);
its crash is recorded in RATTLE_PLAN B1.

No number below is a measured limit: the depths are far enough from
every known floor that another platform or Python build lands on the
same verdict.
"""

import os
import subprocess
import sys

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "reference"))
sys.path.insert(0, os.path.join(REPO, "tools"))

import diff_harness as dh  # noqa: E402
import selfhost_build  # noqa: E402

RUST_FE = os.path.join(REPO, "reference", "rust", "target", "debug", "silu-fe")


# --- the shapes: source, and the one line each program prints ------------

def _parens(n):
    return "x = " + "(" * n + "1" + ")" * n + "\nprint(x)\n", "1\n"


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


SHAPES = {"parens": _parens, "calls": _calls, "left": _left,
          "strcat": _strcat, "unary": _unary, "ifs": _ifs}

# well inside every known floor: CPython 200 / 98 / 9,997, the reference
# planes 195-493, the oracle's front end 2,000
MODERATE = {"parens": 150, "calls": 150, "left": 300, "strcat": 300,
            "unary": 300, "ifs": 50}

# CPython itself takes none of these (200 nested parentheses, 9,997
# terms of a chain); the shipped compiler has neither limit. The str
# chain stops at 1,000 because the self-hosted compiler is superlinear
# on it (3 s at 1,000, 8.6 s at 2,000)
BEYOND_CPYTHON = {"parens": 3000, "calls": 3000, "left": 10000,
                  "unary": 10000, "strcat": 1000, "ifs": 2000}


# --- running one shape on one plane --------------------------------------

def _last_line(text):
    lines = [line for line in text.strip().split("\n") if line.strip()]
    return lines[-1] if lines else ""


def _classify(returncode, out, err):
    """('ok', stdout) | ('refused', last message line) | ('signal', N)."""
    if returncode < 0:
        return "signal", f"signal {-returncode}"
    if returncode == 0:
        return "ok", out
    return "refused", _last_line(err + out)


def _run(cmd, stdin=None, timeout=300):
    try:
        r = subprocess.run(cmd, input=stdin, capture_output=True,
                           cwd=REPO, timeout=timeout)
    except subprocess.TimeoutExpired:
        return "timeout", f"after {timeout} s"
    return _classify(r.returncode,
                     r.stdout.decode("utf-8", "replace"),
                     r.stderr.decode("utf-8", "replace"))


def _built(build, workdir):
    """A compile-then-run plane: build into workdir, then run the result."""
    exe = os.path.join(workdir, "prog")
    verdict = _run(build(exe))
    if verdict[0] != "ok":
        return verdict
    return _run([exe], timeout=60)


def _answer(plane, shape, n, workdir):
    """The plane's verdict on the shape at depth n, and the line the
    program prints when it runs."""
    src, expected = SHAPES[shape](n)
    path = os.path.join(workdir, f"{shape}_{n}.si")
    with open(path, "w") as h:
        h.write(src)

    def py_build(exe):
        return [sys.executable, "-m", "silu", "build", path, "-o", exe]

    def siluc_build(exe):
        return [os.path.join(REPO, "siluc"), path, "-o", exe]

    def front_end(exe):
        return [exe, path]

    runners = {
        "cpython": lambda: _run([sys.executable, path], timeout=60),
        "interp": lambda: _run([sys.executable, "-m", "silu", "interpret", path]),
        "pybuild": lambda: _built(py_build, workdir),
        "siluc": lambda: _built(siluc_build, workdir),
        "silu_fe": lambda: _run([os.path.join(REPO, "silu_fe")],
                                stdin=src.encode()),
        "rustfe": lambda: _run(front_end(RUST_FE)),
    }
    return runners[plane](), expected


@pytest.fixture(scope="module")
def workdir(tmp_path_factory):
    return str(tmp_path_factory.mktemp("deep"))


@pytest.fixture(scope="module")
def selfhosted():
    selfhost_build.ensure_frontend()
    selfhost_build.ensure_siluc()


@pytest.fixture(scope="module")
def oracle():
    try:
        ready = dh._ensure_planes({"rustfe"}, dh.CORPUS_IR)
    except OSError:                      # no cargo on this machine
        ready = False
    if not ready:
        pytest.skip("the Rust oracle could not be built (is cargo installed?)")


# --- 1. the regression floor ---------------------------------------------

@pytest.mark.parametrize("shape", sorted(SHAPES))
def test_at_moderate_depth_every_plane_answers_what_cpython_answers(
        shape, workdir, selfhosted, oracle):
    n = MODERATE[shape]
    reference, expected = _answer("cpython", shape, n, workdir)
    assert reference == ("ok", expected), reference
    for plane in ("interp", "pybuild", "siluc"):
        got, _ = _answer(plane, shape, n, workdir)
        assert got == ("ok", expected), f"{plane} on {shape} {n}: {got}"
    for plane in ("silu_fe", "rustfe"):
        got, _ = _answer(plane, shape, n, workdir)
        assert got[0] == "ok", f"{plane} on {shape} {n}: {got}"


# --- 2. past CPython's own limits ----------------------------------------

@pytest.mark.parametrize("shape", sorted(BEYOND_CPYTHON))
def test_shipped_compiler_past_cpythons_own_limits(shape, workdir, selfhosted):
    """CPython refuses more than 200 nested parentheses and cannot
    compile a 10,000-term chain. The shipped compiler has neither limit,
    and its answer is the one the shape's definition gives."""
    n = BEYOND_CPYTHON[shape]
    got, expected = _answer("siluc", shape, n, workdir)
    assert got == ("ok", expected), f"siluc on {shape} {n}: {got}"
    got, _ = _answer("silu_fe", shape, n, workdir)
    assert got[0] == "ok", f"silu_fe on {shape} {n}: {got}"


@pytest.mark.parametrize("shape", ["parens", "calls", "left", "unary"])
def test_oracle_front_end_a_thousand_deep(shape, workdir, oracle):
    """The oracle's recursive-descent parser must still answer well
    below the depth where it overflows its stack (3,000 in a plain
    build; an instrumented build overflows sooner)."""
    got, _ = _answer("rustfe", shape, 1000, workdir)
    assert got[0] == "ok", f"silu-fe on {shape} 1000: {got}"


# --- 3. CPython's own limits ---------------------------------------------

def _cpython_compiles(shape, n, workdir):
    """What `python file` does with the shape: compile it, as a fresh
    process (the reference planes get a fresh process too)."""
    src, _ = SHAPES[shape](n)
    path = os.path.join(workdir, "limit.si")
    with open(path, "w") as h:
        h.write(src)
    r = subprocess.run(
        [sys.executable, "-c",
         "import sys\ncompile(open(sys.argv[1]).read(), sys.argv[1], 'exec')",
         path], capture_output=True, timeout=60)
    return r.returncode == 0


def _cpython_limit(shape, workdir, lo, hi):
    """The largest n for which CPython compiles the shape: it compiles
    lo and refuses hi."""
    assert _cpython_compiles(shape, lo, workdir), f"CPython should take {shape} {lo}"
    assert not _cpython_compiles(shape, hi, workdir), f"CPython should refuse {shape} {hi}"
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if _cpython_compiles(shape, mid, workdir):
            lo = mid
        else:
            hi = mid
    return lo


@pytest.mark.parametrize("shape,lo,hi", [("parens", 50, 1000), ("ifs", 20, 400)])
def test_python_planes_refuse_exactly_where_cpython_refuses(
        shape, lo, hi, workdir):
    """The interpreter and the Python-plane compiler parse with CPython's
    parser: where it stops, they stop, and one level less they answer."""
    limit = _cpython_limit(shape, workdir, lo, hi)
    _, expected = SHAPES[shape](limit)
    for plane in ("interp", "pybuild"):
        got, _ = _answer(plane, shape, limit, workdir)
        assert got == ("ok", expected), \
            f"{plane} must take what CPython takes ({shape} {limit}): {got}"
        got, _ = _answer(plane, shape, limit + 1, workdir)
        assert got[0] == "refused" and got[1], \
            f"{plane} must refuse, by name, what CPython refuses ({shape} {limit + 1}): {got}"


# --- 4. the reference planes' known defect -------------------------------

@pytest.mark.xfail(strict=True, reason="the Python recursion limit: the "
                   "reference planes stop near 490 terms of an operator "
                   "chain (RATTLE_PLAN B6)")
@pytest.mark.parametrize("plane", ["interp", "pybuild"])
@pytest.mark.parametrize("shape", ["left", "strcat", "unary"])
def test_reference_plane_runs_a_thousand_term_chain_like_cpython(
        plane, shape, workdir, selfhosted):
    """CPython compiles and runs 1,000 terms of a chain; a reference
    plane that cannot is weaker than the language it is the reference
    for, and the shipped compiler (20,000 terms, above) disagrees with
    it on programs nobody can check."""
    reference, expected = _answer("cpython", shape, 1000, workdir)
    if reference[0] != "ok":
        pytest.skip(f"CPython {sys.version.split()[0]} itself does not "
                    f"compile a 1,000-term {shape} chain on this machine")
    assert reference == ("ok", expected), reference
    got, _ = _answer(plane, shape, 1000, workdir)
    assert got == ("ok", expected), f"{plane} on {shape} 1000: {got}"
