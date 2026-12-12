"""The int-only planes answer what CPython answers on the int subset.

tools/irvm (Rust) compiles the front end's IR to a byte stream and
runs it on a stack VM; selfhost/ir_vm.si is its Silu twin and must
produce the same bytes; selfhost/ir_interp.si walks the same IR as a
tree. The reference is CPython running the program itself - the probes
are Python programs. One documented deviation: these planes have no
bool and print it as 0/1. Everything outside the subset is loud: a
non-zero exit and no program output.

With the defect each part found (probe outputs in the commit that
introduced the test):

- `and` / `or` answered 0/1 on every plane (`x = 1 and 2` gave 1), and
  the two VMs popped the operand twice: `print(1, 0 or 2)` bailed
  "stack underflow at print". The tree interpreter looked at the first
  two operands of a chain in a condition: `if 1 and 1 and 0` was true
  and `while 1 and 1 and 0` never ended.
- outside the subset the Rust VM answered silently: a str const read
  as 0 (`print("hi")` printed 0), a float const cut (`7.5` -> 7), an
  int past 2**53 rounded through an f64, arithmetic past i64 wrapped,
  `2 ** -1` gave 0, a program's main() was never called, and every pop
  of an empty stack gave 0. The tree interpreter read a name nothing
  bound as 0 (`print(q)` printed 0), took too many arguments, crashed
  on too few, and answered 0 for a function that ended without a
  return. `2 ** -1` gave 0 there too.
- two bugs cancelled in the twin: a print statement emitted an extra
  OP_POP (the Rust VM swallowed it) and OP_PRINT left its values on
  the stack (that pop took one of them).
"""

import glob
import os
import re
import subprocess
import sys

import pytest

from tests import REPO, ensure_fe_binary

PY = sys.executable
IRVM_DIR = os.path.join(REPO, "tools", "irvm")
RUST_VM = os.path.join(IRVM_DIR, "target", "release", "silu-irvm")
PROBES = sorted(glob.glob(os.path.join(IRVM_DIR, "probes", "*.si")))

VALUES = [
    # CPython: 2 / 0 / 3 / 2 / 7 / 0 / 5
    "print(1 and 2)\nprint(0 and 2)\nprint(0 or 3)\nprint(2 or 3)\n"
    "print(1 and 1 and 7)\nprint(1 and 0 and 7)\nprint(0 or 0 or 5)\n",
    # CPython: 2 9 / 1 2 3 4
    "x = 2 and 3\ny = 0 or 9\nprint(x, y)\n"
    "print(7, 0 or 2, 3 and 4)\n",
    # CPython: 4 0 7 2
    "def f(a: int) -> int:\n    return a and a + 1\n\n\n"
    "def g(a: int) -> int:\n    return a or 7\n\n\n"
    "print(f(3), f(0), g(0), g(2))\n",
    # CPython: 3 / 1 / 2 - three-operand chains in conditions
    "i = 0\nwhile i < 5 and i != 3 and i < 9:\n    i += 1\nprint(i)\n"
    "if i == 3 or i == 4 or i == 5:\n    print(1)\n"
    "if i > 3 and i < 9 and i:\n    print(2)\n",
    # CPython: 1 0 / 0 / 1 2 (`not` answers a bool: 0/1 here)
    "print(not 5, not 0)\nb = not 7\nprint(b)\n"
    "print(not 0 and 1, not 1 or 2)\n",
    # CPython: 9007199254740993 -9223372036854775808 9223372036854775807
    # / 9007199254740995 9223372036854775806 / -1152921504606846976 6
    # - the int past 2**53 and both ends of i64, exact
    "x = 9007199254740993\ny = -9223372036854775808\n"
    "z = 9223372036854775807\nprint(x, y, z)\nprint(x + 2, z - 1)\n"
    "print(y // 8, y % 7)\n",
    # CPython: 1 2 / 3 / 4 5 6 / 0 0 / 1 2 / 2 4
    "print(1, 2)\nprint(3)\nprint(4, 5, 6)\ni = 0\nwhile i < 3:\n"
    "    print(i, i * 2)\n    i += 1\n",
    # CPython: 1 / 2 / 3 / 6 - a call in print's argument prints first
    "def g(n: int) -> int:\n    print(n)\n    return n * 2\n\n\n"
    "g(1)\ng(2)\nprint(g(3))\n",
]

LOUD = [
    # CPython: hi - a str const
    'print("hi")\n',
    # CPython: 7.5 - a float const
    "x = 7.5\nprint(x)\n",
    # CPython: 0.5 - a negative exponent leaves the int subset
    "print(2 ** -1)\n",
    # CPython: 9223372036854775808 - past i64
    "x = 9223372036854775807\nx += 1\nprint(x)\n",
    "x = 4611686018427387904\nprint(x * 2)\n",
    "print(2 ** 63)\n",
    "x = -9223372036854775808\nprint(x // -1)\n",
    # CPython: ZeroDivisionError
    "print(1 // 0)\n",
    "print(1 % 0)\n",
    # CPython: NameError - a name nothing bound
    "print(q)\n",
    "x = 5\nif x == 4:\n    y = 1\nprint(y)\n",
    # CPython: TypeError - the number of arguments
    "def f(a: int) -> int:\n    return a\n\n\nprint(f())\n",
    "def f(a: int) -> int:\n    return a\n\n\nprint(f(1, 2))\n",
    "def f(a: int, b: int, c: int) -> int:\n    return a\n\n\n"
    "print(f(1))\n",
    # CPython: None - a function that ends without a return
    "def f(a: int) -> int:\n    if a > 1:\n        return 1\n\n\n"
    "print(f(0))\n",
    # CPython: 1 - a program with a main(): the native planes call it
    "print(1)\n\n\ndef main() -> int:\n    return 3\n",
    # CPython: [1, 2] / 2 - outside the subset
    "x = [1, 2]\nprint(x)\n",
    'print(len("ab"))\n',
]


@pytest.fixture(scope="module")
def planes(tmp_path_factory):
    """The three planes, built: the Rust VM, and its Silu twin and the
    tree interpreter through the self-hosted compiler."""
    sys.path.insert(0, os.path.join(REPO, "tools"))
    import selfhost_build
    selfhost_build.ensure_siluc()
    ensure_fe_binary()
    env = dict(os.environ)
    env["PATH"] = (os.path.expanduser("~/.cargo/bin") + os.pathsep
                   + env.get("PATH", ""))
    subprocess.run(["cargo", "build", "--release", "-q"], cwd=IRVM_DIR,
                   env=env, check=True, capture_output=True)
    built = {}
    for name, source in (("twin", "ir_vm.si"), ("tree", "ir_interp.si")):
        built[name] = str(tmp_path_factory.mktemp("irvm") / name)
        subprocess.run(
            [PY, "-m", "silu", "build",
             os.path.join(REPO, "selfhost", source), "-o", built[name]],
            cwd=REPO, check=True, capture_output=True)

    def rust(ir, dump=False):
        env = dict(os.environ, IRVM_DUMP="1") if dump else None
        return subprocess.run([RUST_VM], input=ir, capture_output=True,
                              text=True, timeout=60, env=env)

    def twin(ir, dump=False):
        return subprocess.run([built["twin"]],
                              input=("@dump\n" if dump else "") + ir,
                              capture_output=True, text=True, timeout=60)

    def tree(ir):
        return subprocess.run([built["tree"]], input=ir,
                              capture_output=True, text=True, timeout=60)

    return {"rust": rust, "twin": twin, "tree": tree}


def _ir(source, tmp_path):
    """The front end's IR JSON of `source`."""
    path = tmp_path / "prog.si"
    path.write_text(source)
    front = subprocess.run([ensure_fe_binary()], stdin=open(path, "rb"),
                           capture_output=True, text=True, timeout=120,
                           cwd=str(tmp_path))
    assert front.returncode == 0, "the front end refused a program of the subset:\n" + front.stderr[-300:]
    return front.stdout


def _cpython(source):
    """What CPython prints, a bool as 0/1."""
    ref = subprocess.run([PY, "-c", source], capture_output=True,
                         text=True, timeout=60)
    assert ref.returncode == 0, "CPython does not run the program:\n" + ref.stderr[-300:]
    return re.sub(r"\bTrue\b", "1", re.sub(r"\bFalse\b", "0", ref.stdout))


def _assert_cpython(planes, source, tmp_path):
    ir = _ir(source, tmp_path)
    want = _cpython(source)
    for name in ("rust", "twin", "tree"):
        got = planes[name](ir)
        assert got.returncode == 0 and got.stdout == want, (
            f"{name}: rc={got.returncode} stdout={got.stdout!r} "
            f"(CPython {want!r}) stderr={got.stderr[-200:]!r}")
    # the two VMs compile the IR to one byte stream
    assert planes["rust"](ir, dump=True).stdout == planes["twin"](ir, dump=True).stdout


# how a plane explains a failure: its own bail line (the Rust VM's is
# on stderr), or the overflow / division failure of the Silu it is
# written in (the compiled twin and the tree interpreter)
FAILURE = ("irvm bail: ", "ir_vm bail: ", "ir_interp bail: ",
           "OverflowError: ", "ZeroDivisionError: ")


def _assert_loud(planes, source, tmp_path):
    """Every plane exits non-zero, and what it printed first is its
    explanation - no program output before it."""
    ir = _ir(source, tmp_path)
    for name in ("rust", "twin", "tree"):
        got = planes[name](ir)
        said = got.stderr if name == "rust" else got.stdout
        assert got.returncode != 0 and said.startswith(FAILURE), (
            f"{name}: rc={got.returncode} stdout={got.stdout[:200]!r} "
            f"stderr={got.stderr[-200:]!r}")
        assert name != "rust" or not got.stdout.strip(), (
            f"rust printed before it bailed: {got.stdout[:200]!r}")


@pytest.mark.parametrize("probe", PROBES,
                         ids=[os.path.basename(p) for p in PROBES])
def test_probe_program(planes, probe, tmp_path):
    with open(probe) as handle:
        _assert_cpython(planes, handle.read(), tmp_path)


def test_the_probes_are_there():
    """The probe directory is a gate input: an empty or moved directory
    would parametrize the test above over nothing and pass."""
    assert len(PROBES) >= 10


@pytest.mark.parametrize("source", VALUES)
def test_values_are_cpythons(planes, source, tmp_path):
    _assert_cpython(planes, source, tmp_path)


@pytest.mark.parametrize("source", LOUD)
def test_outside_the_subset_is_loud(planes, source, tmp_path):
    _assert_loud(planes, source, tmp_path)
