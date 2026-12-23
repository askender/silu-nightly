"""One source through every plane, for tests that compare verdicts.

`Program(src, workdir)` writes a source and runs it on a plane: CPython
(the reference, run by the test itself), the interpreter, the Python
plane's compiler, the shipped compiler (`siluc`, or `siluc1` for the
`.ll` alone), and the two other front
ends (`silu_fe`, `silu-fe`), plus the Rust oracle's converter
(`rustconv`, which runs `silu-fe` first). A verdict is one of

    ("ok", stdout)                  accepted; the program's stdout
                                    (the IR, for a front end)
    ("refused", last message line)  a non-zero exit, by name
    ("signal", "signal N")          the process died
    ("timeout", "after N s")

so a test can say "no plane dies", "refused, by name" or "answers what
CPython answers" without parsing messages itself.

The fixtures `workdir`, `selfhosted` and `oracle` are imported by the
test modules that use them.
"""

import os
import subprocess
import sys

import pytest

from tests import REPO

RUST_DIR = os.path.join(REPO, "reference", "rust", "target", "debug")
RUST_FE = os.path.join(RUST_DIR, "silu-fe")
RUST_CONV = os.path.join(RUST_DIR, "silu-conv")

# the planes that produce a program and run it
COMPILED = ("pybuild", "siluc")
# the planes that stop at the front end
FRONT_ENDS = ("silu_fe", "rustfe")


def last_line(text):
    lines = [line for line in text.strip().split("\n") if line.strip()]
    return lines[-1] if lines else ""


def classify(returncode, out, err):
    """The message of a refusal is the last line of stderr when there is
    one (a program that printed before it failed has its output after
    the traceback in a combined stream)."""
    if returncode < 0:
        return "signal", f"signal {-returncode}"
    if returncode == 0:
        return "ok", out
    return "refused", last_line(err) or last_line(out)


def run(cmd, stdin=None, timeout=300, cwd=REPO):
    try:
        r = subprocess.run(cmd, input=stdin, capture_output=True,
                           cwd=cwd, timeout=timeout)
    except subprocess.TimeoutExpired:
        return "timeout", f"after {timeout} s"
    return classify(r.returncode,
                    r.stdout.decode("utf-8", "replace"),
                    r.stderr.decode("utf-8", "replace"))


def _fresh_selfhosted():
    """The self-hosted binaries, rebuilt when a source of theirs is
    newer. The fixture `selfhosted` does this for the tests that ask
    for it; a test that runs the binaries without it ran whatever was
    in the tree - an old front end or converter after an edit to their
    sources, green or red for the wrong reason (2026-12-24). Fresh, it
    is a lock and a stat per source (0.2 ms a call)."""
    tools = os.path.join(REPO, "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    import selfhost_build  # noqa: E402  (tools/, not a package import)

    selfhost_build.ensure_frontend()
    selfhost_build.ensure_siluc()


class Program:
    """A source, ready to be run on any plane: `program("siluc")`."""

    def __init__(self, src, workdir, name="p"):
        self.src = src
        self.path = os.path.join(workdir, name + ".si")
        self.exe = os.path.join(workdir, name)
        with open(self.path, "w") as h:
            h.write(src)

    def __call__(self, plane, timeout=300):
        return getattr(self, "_" + plane)(timeout)

    def _compiled(self, build, timeout):
        verdict = run(build(self.exe), timeout=timeout)
        if verdict[0] != "ok":
            return verdict
        return run([self.exe], timeout=60)

    def _cpython(self, timeout):
        return run([sys.executable, self.path], timeout=60)

    def _interp(self, timeout):
        return run([sys.executable, "-m", "silu", "interpret", self.path],
                   timeout=timeout)

    def _siluc1(self, timeout):
        """The shipped compiler stopping before clang: the `.ll`, on
        stdout. A program that compiles and then fails at run time is
        `ok` here."""
        _fresh_selfhosted()
        return run([os.path.join(REPO, "siluc1")], stdin=self.src.encode(),
                   timeout=timeout, cwd=os.path.dirname(self.path))

    def _pybuild(self, timeout):
        def build(exe):
            return [sys.executable, "-m", "silu", "build", self.path, "-o", exe]
        return self._compiled(build, timeout)

    def _siluc(self, timeout):
        _fresh_selfhosted()

        def build(exe):
            return [os.path.join(REPO, "siluc"), self.path, "-o", exe]
        return self._compiled(build, timeout)

    def _silu_fe(self, timeout):
        # it reads stdin and resolves imports relative to its working
        # directory (the Rust one chdirs to the file's directory itself):
        # run it where the program's files are
        _fresh_selfhosted()
        return run([os.path.join(REPO, "silu_fe")], stdin=self.src.encode(),
                   timeout=timeout, cwd=os.path.dirname(self.path))

    def _rustfe(self, timeout):
        return run([RUST_FE, self.path], timeout=timeout)

    def _rustconv(self, timeout):
        return run([RUST_CONV, self.path], timeout=timeout)


@pytest.fixture(scope="module")
def workdir(tmp_path_factory):
    return str(tmp_path_factory.mktemp("planes"))


@pytest.fixture(scope="module")
def selfhosted():
    """`silu_fe`, `siluc1` and the `siluc` driver, rebuilt when stale."""
    sys.path.insert(0, os.path.join(REPO, "tools"))
    import selfhost_build
    selfhost_build.ensure_frontend()
    selfhost_build.ensure_siluc()


@pytest.fixture(scope="module")
def oracle():
    """The Rust oracle's front end and converter, built by cargo;
    skipped where they cannot be."""
    sys.path.insert(0, os.path.join(REPO, "reference"))
    try:
        import diff_harness as dh
        ready = dh._ensure_planes({"rustconv"}, dh.CORPUS_IR)
    except OSError:                      # no cargo on this machine
        ready = False
    if not ready:
        pytest.skip("the Rust oracle could not be built (is cargo installed?)")
