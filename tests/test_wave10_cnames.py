"""Wave 10: a module-level name the generated code already uses is
refused by name.

A module-level name (a variable, a def, a match capture, a for target)
used to become the LLVM symbol `@name` of the user part - the same
namespace the runtime's own symbols live in (`rawstr_append`,
`pyobj_eq`, `silu_panic`, the C functions the runtime calls: `printf`,
`malloc`, `pow`, `exit`, ...). Nothing escaped:

   - `printf = 5` + `print(printf)`: the Python plane refused with a
     bare `printf` (clang's complaint, not a refusal); siluc1's binary
     merged the module variable into the callee symbol and died with
     SIGBUS (signal 10); the oracle emitted clang-rejected .ll;
   - `malloc = 5`: siluc1 answered 5 - accepted, and the binary was a
     landmine (the first call of the runtime's malloc would jump into
     the data segment);
   - `__silu_line = 5`: siluc1 answered 2, the runtime's line counter -
     a silent wrong answer;
   - `def pow(a: float, b: float) -> float`: siluc1 SIGSEGV, the oracle
     clang-rejected; `def __silu_line`: siluc1 SIGBUS;
   - `main = 6` + `__silu_main_var = 5`: all compiled planes printed
     `5 5` (the rename of the module variable `main` took the user's
     own `__silu_main_var` slot - `print(main)` printed 5 where CPython
     prints 6);
   - `def main` + `def __silu_user_main`: silently accepted, and the
     user's def vanished into the rename (its body ran as main's);
   - `def main` + `__silu_user_main = 5`: refused with the wrong words
     (`a function name cannot be rebound by an assignment: 'main'`).

Now a module-level binding of such a name is refused before anything is
declared:

    'printf' is a name the generated code already uses (a runtime, C,
    or entry symbol): choose another name for the module-level binding

- the Python plane, the self-hosted twin and the Rust oracle give the
  same words. The reserved set is DERIVED, never hand-maintained: the
  Python plane reads its module's symbol table after the runtime is
  created (the table the .ll renderer prints); the oracle scans its
  embedded prefix snapshots for the same names; the tests here harvest
  the emitted .ll text of a trivial program and hold every plane to it.
- the same name inside a function (a parameter, a local, a nested def,
  a for target) still compiles and runs like CPython everywhere: locals
  are allocas, nested defs are hoisted under their scope-chain name
  (`go__pow`), neither is a module symbol.
- class names never become symbols: `class printf` compiles and runs
  like CPython (with no methods there is nothing to collide).
- names the runtime text does not mention were never broken and stay
  legal (`sqrt = 5`, `def floor`, `def memcpy`, `abs = 5`).
- one family beyond the .ll text: the C math functions clang folds on
  sight. A module-level `def` under one of those names with the C
  prototype (float -> float) compiles to an internal function of the
  source name, and clang replaces every call of it with the real libc
  call - the body never runs, silently (`def sqrt(x: float) -> float:
  return 1.5` printed 1.4142135623730951 on all three planes before
  the fix). Those defs are refused too, same words; the curated list
  (silu_ir_to_llvm._RESERVED_LIBM_NAMES) is the names verified to
  fold on this toolchain, and section 2b holds every listed name to
  the refusal on both the Python plane and the oracle. Two-argument
  names and other prototypes are not folded and stay legal (section
  4: `def floor(x: float) -> int`, `def abs(n: int) -> int`,
  `def atan2(a: float, b: float) -> float`).

Pre-fix evidence: probes m01-m40 (baseline runs in the wave-10
session's /tmp/wave10_cnames/base_*.txt) - pybuild rejected 22 of the
module-family probes with clang fragments, siluc1 crashed on 4
(signal 10/11) and silently accepted or mis-answered the rest, and the
oracle emitted clang-rejected .ll for 22.
"""

import ast
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

from silu.ir_generator import SiluIRGenerator  # noqa: E402
from silu.silu_ir_to_llvm import (  # noqa: E402
    _RESERVED_LIBM_1ARG,
    _RESERVED_LIBM_2ARG,
)
from silu.typed_codegen import TypedCodegen  # noqa: E402

from tests import test_rust_oracle_ir_validity as roa  # noqa: E402
from tests import test_semantics_vs_cpython as sem  # noqa: E402
from tests.test_wave8_entry_exit_code import (  # noqa: E402
    _norm_refusal,
    _oracle,
)

PLANES = ["python", "selfhosted"]
WORKERS = 4

# the words of the refusal (silu/silu_ir_to_llvm.py
# _RESERVED_NAME_TAIL; the oracle's silu-conv.rs RESERVED_NAME_TEXT)
RESERVED_TEXT = (
    "' is a name the generated code already uses (a runtime, C, or "
    "entry symbol): choose another name for the module-level binding"
)


def _reserved_text(name):
    return "'" + name + RESERVED_TEXT


def _convert(source):
    """The Python plane's .ll for a source, in process."""
    tree = ast.parse(source)
    ir_result = SiluIRGenerator().visit(tree)
    return TypedCodegen().convert(json.dumps(ir_result))


def _emitted_symbols(source):
    """Every symbol the generated .ll defines or declares - harvested
    from the emitted text itself (the same derivation the refusal
    reads off the module's symbol table, taken from the other side)."""
    text = _convert(source)
    names = set(re.findall(
        r'^(?:define|declare) [^@]*@"([A-Za-z0-9_.$]+)"', text, re.M))
    # globals (with or without a linkage word: `@"x" = internal global`)
    names |= set(re.findall(
        r'^@"([A-Za-z0-9_.$]+)" = ', text, re.M))
    # the private names the entry point / the module-main rename / the
    # funcref table take (absent from a funcref-free program's text)
    names |= {"__silu_user_main", "__silu_main_var", "silu_fn_table"}
    return names


@pytest.fixture(scope="module", autouse=True)
def fresh_planes():
    sys.path.insert(0, os.path.join(REPO, "tools"))
    import selfhost_build
    selfhost_build.ensure_siluc()
    selfhost_build.ensure_frontend()
    roa._ensure_rust_binaries()


@pytest.fixture(scope="module")
def reserved_names():
    """The legal-identifier members of the universe, derived from the
    emitted .ll of a trivial program. `main` is exempt (the entry owns
    the symbol; a module variable of the name is renamed)."""
    names = _emitted_symbols('print("r")\n')
    return sorted(n for n in names if n.isidentifier() and n != "main")


# ---------------------------------------------------------------------------
# 1. The derived universe holds the names the family is about
# ---------------------------------------------------------------------------
HAND_PINS = ["printf", "malloc", "pow", "rawstr_append", "__silu_line"]
NOT_IN_THE_TEXT = ["sqrt", "abs", "floor", "memcpy"]


def test_the_derived_universe_holds_the_hand_pins(reserved_names):
    for name in HAND_PINS:
        assert name in reserved_names, (name, reserved_names[:20])


def test_names_the_runtime_text_lacks_are_not_in_the_universe(reserved_names):
    """sqrt/abs/floor/memcpy were never broken (llvm.sqrt.f64 and
    llvm.floor.f64 are the intrinsics' own names) - the universe must
    not grow beyond the emitted text, or legal programs would refuse."""
    for name in NOT_IN_THE_TEXT:
        assert name not in reserved_names, name


# ---------------------------------------------------------------------------
# 2. EVERY reserved name is refused as a module-level binding
# ---------------------------------------------------------------------------
def test_every_reserved_name_is_refused_as_a_module_variable(reserved_names):
    """The Python plane, in process - one fresh converter per name (a
    module variable of an earlier program would poison the next
    conversion's symbol table)."""
    for name in reserved_names:
        with pytest.raises(TypeError) as excinfo:
            _convert(f"{name} = 5\n")
        got = _norm_refusal(str(excinfo.value))
        assert got == _reserved_text(name), (name, got)


def test_the_oracle_refuses_every_reserved_name_too(reserved_names):
    """The oracle derives its set from the same runtime text (its
    embedded prefix snapshots): every name refused with the same
    words."""

    def one(name):
        rc, ll, err = _oracle(f"{name} = 5\n")
        assert rc == 3 and ll == "", (name, rc, ll[:200], err)
        assert err.endswith(_reserved_text(name)), (name, err)

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        list(ex.map(one, reserved_names))


# ---------------------------------------------------------------------------
# 2b. The C math names clang folds on sight are refused as module defs
# ---------------------------------------------------------------------------
# A module-level `def` under a C math name, arity-matched, whose
# annotations do not prove another representation compiles to an
# internal function of that name and clang -O1 replaces every call of
# it with the real libc call - the body never runs. On the pre-fix
# tree `def sqrt(x: float) -> float: return 1.5` + `print(sqrt(2.0))`
# printed 1.4142135623730951 on pybuild, siluc1 and the oracle alike;
# the printed answer followed libc whatever the body said (a body
# returning 2.8 printed 1.414 too), and it reproduced on the
# hand-compiled .ll at -O1 while -O0 answered the body: the
# name+prototype alone is the trigger. FULLY UNANNOTATED defs fold
# too (the kinds are inferred from the body / the call: `def sqrt(x):
# return 42.5` printed 1.414), so an arity-matched def under these
# names refuses unless an annotation proves another representation.
# `def floor(x: float) -> int`, `def abs(n: int) -> int`, a 3-arg
# `def fma` and a `def atan2(x: float)` (wrong arity) are NOT folded
# and stay legal = CPython (section 4); `pow` is refused anyway (the
# runtime declares it).
LIBM_1ARG_TEMPLATE = (
    "def {0}(x: float) -> float:\n    return 1.5\nprint({0}(2.0))\n"
)
LIBM_2ARG_TEMPLATE = (
    "def {0}(a: float, b: float) -> float:\n    return 1.5\n"
    "print({0}(1.0, 2.0))\n"
)


def test_every_libm_name_is_refused_as_a_module_def():
    """The Python plane, in process: each C math name of the two
    curated lists refused at its foldable prototype."""
    for name in _RESERVED_LIBM_1ARG:
        with pytest.raises(TypeError) as excinfo:
            _convert(LIBM_1ARG_TEMPLATE.format(name))
        got = _norm_refusal(str(excinfo.value))
        assert got == _reserved_text(name), (name, got)
    for name in _RESERVED_LIBM_2ARG:
        with pytest.raises(TypeError) as excinfo:
            _convert(LIBM_2ARG_TEMPLATE.format(name))
        got = _norm_refusal(str(excinfo.value))
        assert got == _reserved_text(name), (name, got)


def test_the_oracle_refuses_every_libm_name_as_a_def_too():
    def one(item):
        name, src = item
        rc, ll, err = _oracle(src)
        assert rc == 3 and ll == "", (name, rc, ll[:200], err)
        assert err.endswith(_reserved_text(name)), (name, err)

    cases = ([(n, LIBM_1ARG_TEMPLATE.format(n)) for n in _RESERVED_LIBM_1ARG]
             + [(n, LIBM_2ARG_TEMPLATE.format(n)) for n in _RESERVED_LIBM_2ARG])
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        list(ex.map(one, cases))


# ---------------------------------------------------------------------------
# 3. The three planes refuse the family with the same words
# ---------------------------------------------------------------------------
# (id, the name the program takes, source): the hand pins of the goal
# plus one name of every family the runtime text has
REFUSED = [
    ("var_printf", "printf",
     "printf = 5\nprint(printf)\n"),
    ("var_malloc", "malloc",
     "malloc = 5\nprint(malloc)\n"),
    ("var_exit", "exit",
     "exit = 5\nprint(exit)\n"),
    ("var_pow", "pow",
     "pow = 5\nprint(pow)\n"),
    ("var_rawstr_append", "rawstr_append",
     "rawstr_append = 5\nprint(rawstr_append)\n"),
    ("var_pyobj_eq", "pyobj_eq",
     "pyobj_eq = 5\nprint(pyobj_eq)\n"),
    ("var_silu_panic", "silu_panic",
     "silu_panic = 5\nprint(silu_panic)\n"),
    ("var_silu_true", "silu_true",
     "silu_true = 5\nprint(silu_true)\n"),
    ("var_char1_pool", "char1_pool",
     "char1_pool = 5\nprint(char1_pool)\n"),
    ("var_silu_line", "__silu_line",
     "__silu_line = 5\nprint(__silu_line)\n"),
    ("var_user_main", "__silu_user_main",
     "__silu_user_main = 5\nprint(__silu_user_main)\n"),
    ("var_main_var", "__silu_main_var",
     "main = 6\n__silu_main_var = 5\nprint(main)\n"),
    ("var_fn_table", "silu_fn_table",
     "silu_fn_table = 5\nprint(silu_fn_table)\n"),
    ("def_pow", "pow",
     "def pow(a: float, b: float) -> float:\n    return a ** b\n"
     "print(pow(2.0, 3.0))\n"),
    ("def_printf", "printf",
     "def printf(n: int) -> int:\n    return n + 1\nprint(printf(7))\n"),
    ("def_rawstr_append", "rawstr_append",
     "def rawstr_append(a: str, b: str) -> str:\n    return a + b\n"
     "print(rawstr_append('x', 'y'))\n"),
    ("def_silu_line", "__silu_line",
     "def __silu_line(n: int) -> int:\n    return n\n"
     "print(__silu_line(4))\n"),
    ("def_user_main", "__silu_user_main",
     "def main() -> int:\n    return 0\n"
     "def __silu_user_main() -> int:\n    return 3\nprint('ok')\n"),
    ("def_sqrt", "sqrt",
     "def sqrt(x: float) -> float:\n    return 1.5\n"
     "print(sqrt(2.0))\n"),
    ("def_sin", "sin",
     "def sin(x: float) -> float:\n    return 1.5\n"
     "print(sin(2.0))\n"),
    ("def_atan2", "atan2",
     "def atan2(a: float, b: float) -> float:\n    return a + b\n"
     "print(atan2(1.0, 2.0))\n"),
    ("def_sqrt_unannotated", "sqrt",
     "def sqrt(x):\n    return 42.5\nprint(sqrt(2.0))\n"),
]


def _run_planes(cases):
    """{id: {'python': (rc|None, msg), 'selfhosted': ..., 'oracle': ...}}
    for (id, name, source) cases, the planes in parallel."""
    sem._ensure_siluc1()
    roa._ensure_rust_binaries()

    def one(item):
        cid, _name, src = item
        out = {"oracle": _oracle(src)}
        for plane in PLANES:
            out[plane] = sem._plane(plane)(src)
        return cid, out

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        return dict(ex.map(one, cases))


@pytest.fixture(scope="module")
def refused_answers():
    return _run_planes(REFUSED)


@pytest.mark.parametrize("cid,name,src", REFUSED, ids=[c[0] for c in REFUSED])
def test_the_interpreter_still_runs_the_reference_answer(cid, name, src):
    """The interpreter is the reference plane: CPython semantics, no
    refusal (`printf = 5; print(printf)` prints 5)."""
    got = sem._interp(src)
    ref = sem._cpython(src)
    assert got == ref, (cid, got, ref)


@pytest.mark.parametrize("plane", PLANES)
@pytest.mark.parametrize("cid,name,src", REFUSED, ids=[c[0] for c in REFUSED])
def test_the_compiled_planes_refuse_with_the_same_words(refused_answers,
                                                        plane, cid, name, src):
    rc, message = refused_answers[cid][plane]
    assert rc is None, (
        f"{cid} [{plane}]: expected a compile-time refusal, ran "
        f"rc={rc} out={message!r}")
    got = _norm_refusal(message)
    assert got == _reserved_text(name), f"{cid} [{plane}]: {message!r}"


@pytest.mark.parametrize("cid,name,src", REFUSED, ids=[c[0] for c in REFUSED])
def test_the_oracle_refuses_with_the_same_words(refused_answers, cid, name,
                                                src):
    rc, ll, err = refused_answers[cid]["oracle"]
    assert rc == 3 and ll == "", (cid, rc, ll[:200], err)
    assert err.endswith(_reserved_text(name)), (cid, err)


# ---------------------------------------------------------------------------
# 4. The same name inside a function is the program's own: = CPython
# ---------------------------------------------------------------------------
RUN = [
    ("param_printf_malloc",
     "def go(printf: int, malloc: int) -> int:\n"
     "    return printf + malloc\nprint(go(2, 3))\n"),
    ("local_rawstr_append",
     "def go() -> int:\n    rawstr_append = 5\n    return rawstr_append\n"
     "print(go())\n"),
    ("local_silu_true_str",
     "def go() -> str:\n    silu_true = 'x'\n    return silu_true + 'y'\n"
     "print(go())\n"),
    ("nested_def_pow",
     "def go(a: float, b: float) -> float:\n"
     "    def pow(x: float, y: float) -> float:\n        return x * y\n"
     "    return pow(a, b)\nprint(go(2.0, 3.0))\n"),
    ("nested_def_printf",
     "def go(n: int) -> int:\n"
     "    def printf(x: int) -> int:\n        return x + 1\n"
     "    return printf(n)\nprint(go(7))\n"),
    ("for_target_exit",
     "def go(xs: list[int]) -> int:\n    total = 0\n"
     "    for exit in xs:\n        total += exit\n    return total\n"
     "print(go([1, 2, 3]))\n"),
    ("class_printf", "class printf:\n    pass\nprint('ok')\n"),
    ("module_sqrt_var", "sqrt = 5\nprint(sqrt)\n"),
    ("module_floor_def",
     "def floor(x: float) -> int:\n    return 9\nprint(floor(2.5))\n"),
    ("module_memcpy_def",
     "def memcpy() -> int:\n    return 3\nprint(memcpy())\n"),
    ("module_abs_fn",
     "def abs(n: int) -> int:\n    return 42\nprint(abs(-7))\n"),
    ("module_fma_three_args",
     "def fma(a: float, b: float, c: float) -> float:\n    return 42.5\n"
     "print(fma(1.0, 2.0, 3.0))\n"),
]


@pytest.fixture(scope="module")
def run_answers():
    """Every plane's answer for each program of section 4, in parallel."""
    sources = {cid: src for cid, src in RUN}
    answers = {}

    def one(cid_src):
        cid, src = cid_src
        cells = {"cpython": sem._cpython(src), "interp": sem._interp(src)}
        for plane in PLANES:
            cells[plane] = sem._plane(plane)(src)
        return cid, cells

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        for cid, cells in ex.map(one, list(sources.items())):
            answers[cid] = cells
    return answers


@pytest.mark.parametrize("cid,src", RUN, ids=[c[0] for c in RUN])
def test_a_local_or_a_class_under_a_reserved_name_runs_like_cpython(
        run_answers, cid, src):
    """No module symbol of the name is defined: the program runs and
    answers CPython on the interpreter and both compiled planes."""
    ref = run_answers[cid]["cpython"]
    assert ref[0] == 0, (cid, ref)
    for plane in ["interp"] + PLANES:
        got = run_answers[cid][plane]
        assert got == ref, f"{cid} [{plane}]: {got!r} != {ref!r}"


# ---------------------------------------------------------------------------
# 5. The exemptions keep working
# ---------------------------------------------------------------------------
EXEMPT = [
    ("module_var_main", "main = 5\nprint(main)\n", (0, "5\n")),
    ("def_main_only", "def main() -> int:\n    print(7)\n    return 0\n",
     (0, "7\n")),
]


@pytest.mark.parametrize("cid,src,want", EXEMPT, ids=[c[0] for c in EXEMPT])
def test_the_entry_point_names_stay_legal(cid, src, want):
    """A module variable `main` is renamed, `def main` is the entry -
    neither is touched by the reserved-name refusal."""
    interp = sem._interp(src)
    assert interp == want, (cid, interp)
    for plane in PLANES:
        got = sem._plane(plane)(src)
        assert got == want, f"{cid} [{plane}]: {got!r} != {want!r}"
    rc, ll, err = _oracle(src)
    assert rc == 0 and ll != "", (cid, rc, err)
