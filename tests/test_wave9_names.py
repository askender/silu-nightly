"""Wave 9: what a called name refers to, and the module's own layout.

A. A call `name(args)` resolves `name` like every read of it
   (typed_call._callee_is_bound): to the enclosing function's own
   variable first (a parameter, a local), then to a module-level binding
   (a def, or a name the module's code binds anywhere - the rule a read
   follows), and only then to the builtin of that name. The compiled
   planes used to take the builtin first, whatever the program had bound
   under the name:

   - `def sum(n: int) -> int: return 42` and `sum(7)` boxed the argument
     and called the builtin on it: SIGSEGV on both typed planes;
   - `def str(n: int) -> int: return 42` and `str(7)` printed 7 (the
     builtin's answer) where CPython prints 42 - the same for `int`,
     and for `print`: `7 None` where CPython prints nothing;
   - `sum = 5; print(sum("abc"))` died with SIGSEGV on the typed planes;
     `len = 5; print(len("abc"))` printed 3 where CPython raises
     `TypeError: 'int' object is not callable`;
   - `def g(len): return len([1, 2])` printed 2 and `def g(): len = 5;
     return len([1])` printed 1: the builtin ran on the parameter's and
     the local's value;
   - a zero-parameter user `print` called with an argument died in the
     converter (`list index out of range`), and `f()` through a
     function-valued variable with no argument fell through to
     `call to unknown function`.

   Now a called name is the program's own whenever the program binds it
   in the scope of the call. A slot whose kind holds no function (an
   int, a float, a str, a list) is refused at compile time in CPython's
   words, saying which name and what it is; a dynamic slot is checked at
   run time by the function-value dispatch (`TypeError: 'int' object is
   not callable (line N)`, exit 1). At module level the name is what the
   code bound by that statement: the builtin `sum` still answers a call
   written above the module's `sum = 5`.

   The Rust oracle mirrors the resolution: the same refusal words for a
   module variable, its own reason for what it does not lower (a call
   through a function's own variable or a dynamic module variable).

B. Three facts about the module's own layout are refused by the three
   front ends at parse time (importer._flag_module_layout flags the
   nodes, _front_end_refusal answers the flags; the hand-written front
   ends walk their parsed module). The interpreter stays the reference
   plane and runs each program like CPython:
   - a def inside one of the module's compound statements
     (`if c: def f` compiled both branches' f and answered the other
     one's: 2 where CPython prints 1);
   - a second def or class of a name the module's top level defined,
     when the two definitions differ (two `def f` answered the second
     one at a call above it: 2 where CPython prints 1). A definition
     repeated verbatim changes nothing any plane can answer and stays
     allowed - the flattened converter repeats its five _builtin_
     helpers;
   - a module-level read of a function the module defines further down
     (`main()` above `def main` ran the function where CPython raises
     NameError).

   Only a direct read at module level is refused: a function body that
   reads a name the module defines later runs after the def and is not
   this rule's business.

C. The Rust oracle renames the program's own `main()` call sites to
   `__silu_user_main` like the Python plane, generates the user main
   last like it, and converts the last def of a name only (the Python
   plane's function_defs is a dict). It used to emit `call @"main"` -
   the C entry itself - and to refuse the program.

Found while probing, NOT changed here - nothing below asserts them:
- a user function called `fmt` is never called: every f-string is
  lowered to a call of `fmt`, which stays the builtin (the converter's
  own code depends on it);
- a user function called `pow` clashes with libc's `pow` (the same
  collision as a module variable called `printf` or `malloc`);
- a function the module binds by a LATER assignment, called by name from
  a function body above it (`def g(): return len("ab")`, `print(g())`,
  `len = 5`): CPython runs the builtin there (the module variable is
  not bound yet), the typed planes refuse the program - the call names
  the module variable, which is what a read of it resolves to;
- the oracle keeps its gaps: a keyword argument to a user function, a
  function as a value, a for head over a program-bound `range`;
- ir2c and the wasm backend were not looked at this round.
"""

import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))

from tests import asan_programs as ap  # noqa: E402
from tests import test_rust_oracle_ir_validity as roa  # noqa: E402
from tests import test_semantics_vs_cpython as sem  # noqa: E402
from tests.test_frontend_agreement import (  # noqa: E402
    _assert_interpreter_like_cpython,
    _assert_refused_by_front_ends,
    _interpret,
    _text,
)
from tests.test_frontend_malformed import _assert_agree  # noqa: E402
from tests.test_wave8_entry_exit_code import (  # noqa: E402
    _first_difference,
    _norm_refusal,
    _oracle,
    _same_bytes,
)

asan_run = ap.asan_run

PLANES = ["python", "selfhosted"]
WORKERS = 4


def _ids(table):
    return [c[0] for c in table]


def _cpython(src):
    """(rc, stdout) of CPython on the program."""
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "p.py")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(src)
        r = subprocess.run([sys.executable, path], stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=60)
    return r.returncode, r.stdout


def _run_all(sources):
    """{id: {'cpython', 'interp', 'python', 'selfhosted', 'oracle'}} for
    {id: source}: every plane's answer, the planes in parallel."""
    sem._ensure_siluc1()
    roa._ensure_rust_binaries()

    def one(item):
        cid, src = item
        return cid, {"cpython": _cpython(src),
                     "interp": sem._interp(src),
                     "python": sem._build_and_run(src),
                     "selfhosted": sem._selfhosted_and_run(src),
                     "oracle": _oracle(src)}

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        return dict(ex.map(one, sources.items()))


@pytest.fixture(scope="module", autouse=True)
def fresh_planes():
    """The compiled planes are gitignored build artifacts: rebuild what
    is older than its sources, so no verdict measures a stale binary."""
    sys.path.insert(0, os.path.join(REPO, "tools"))
    import selfhost_build
    selfhost_build.ensure_siluc()
    selfhost_build.ensure_frontend()
    roa._ensure_rust_binaries()


# ---------------------------------------------------------------------------
# 1. A user function under a builtin's name is a function like any other
# ---------------------------------------------------------------------------
SHADOW_NAMES = ["abs", "bool", "chr", "dict", "enumerate", "float", "int",
                "len", "list", "max", "min", "print", "range", "repr",
                "str", "sum"]
CONTROL_NAME = "user_fn_w9"

# (id, names the shape is not written for, source): {0} is the function's
# name. The control is the same program under CONTROL_NAME. A shape the
# name `print` is left out of calls the builtin print with a value the
# user print of that shape does not take; `len` likewise.
SHADOW_SHAPES = [
    ("one_int_parameter", [],
     "def {0}(x: int) -> int:\n    return 42\n\nprint({0}(7))\n"),
    ("no_parameter", ["print"],
     "def {0}() -> int:\n    return 7\n\nprint({0}())\n"),
    ("str_answer", ["len", "print"],
     'def {0}(x: int) -> str:\n    return "u"\n\ns = {0}(7)\nprint(len(s), s + "!")\n'),
    ("two_parameters", ["print"],
     "def {0}(a: int, b: int) -> int:\n    return a + b\n\nprint({0}(3, 4))\n"),
    ("keyword_argument", [],
     "def {0}(x: int) -> int:\n    return x\n\nprint({0}(x=3))\n"),
]

SHADOW = [("%s_under_%s" % (shape, name), template.format(name))
          for shape, skip, template in SHADOW_SHAPES
          for name in SHADOW_NAMES if name not in skip and name != "print"]
CONTROL = [("control_" + shape, template.format(CONTROL_NAME))
           for shape, _skip, template in SHADOW_SHAPES]
# the name `print` is the one name that changes what the program SAYS:
# `print(len(7))` prints the user len's answer, `print(print(7))` calls
# the user print and prints nothing. There is no renamed control for
# it: CPython and the interpreter are the reference.
PRINT_SHADOW = [
    ("print_one_int_parameter", "def print(x: int) -> int:\n    return 42\n\nprint(print(7))\n"),
    ("print_keyword_argument", "def print(x: int) -> int:\n    return x\n\nprint(print(x=3))\n"),
]


@pytest.fixture(scope="module")
def answers():
    """Every plane's answer for each program that runs or raises at run
    time (sections 1-3)."""
    sources = {cid: src for cid, src in SHADOW + PRINT_SHADOW + CONTROL + RUN}
    sources.update((cid, src) for cid, src, _a, _b in RUNTIME + REFUSED + REFUSED_CPYTHON_RUNS)
    return _run_all(sources)


@pytest.mark.parametrize("plane", PLANES)
@pytest.mark.parametrize("cid,src", CONTROL, ids=_ids(CONTROL))
def test_the_control_answers_cpython(answers, plane, cid, src):
    """The renamed program prints what CPython prints: the yardstick the
    shadows are measured with."""
    assert answers[cid]["cpython"][0] == 0, answers[cid]["cpython"]
    assert answers[cid][plane] == answers[cid]["cpython"], (
        f"{cid} [{plane}]: {answers[cid][plane]!r} != CPython {answers[cid]['cpython']!r}")


@pytest.mark.parametrize("plane", PLANES)
@pytest.mark.parametrize("cid,src", SHADOW, ids=_ids(SHADOW))
def test_a_function_under_a_builtins_name_answers_like_the_renamed_one(answers, plane, cid, src):
    """`def len(x: int) -> int: return 42; print(len(7))` prints 42, the
    builtin's 3 no longer; where the typed planes segfaulted on `sum`
    and printed 7 for `str` and `int`."""
    control = "control_" + cid.split("_under_")[0]
    assert answers[control]["cpython"][0] == 0, control
    expected = answers[control]["cpython"]
    assert answers[cid]["cpython"] == expected, (
        f"{cid}: CPython itself answers {answers[cid]['cpython']!r} for the "
        f"shadow and {expected!r} for the control")
    assert answers[cid][plane] == expected, (
        f"{cid} [{plane}]: {answers[cid][plane]!r} != {expected!r}")
    assert answers[cid]["interp"] == expected, (
        f"{cid} [interpreter]: {answers[cid]['interp']!r} != {expected!r}")


@pytest.mark.parametrize("plane", PLANES)
@pytest.mark.parametrize("cid,src", PRINT_SHADOW, ids=_ids(PRINT_SHADOW))
def test_the_user_print_is_called_and_prints_nothing(answers, plane, cid, src):
    """`def print(x: int) -> int: return 42; print(print(7))` calls the
    user's print with 7 and prints nothing, as CPython does - where the
    typed planes printed `7 None` through the builtin."""
    assert answers[cid]["cpython"] == (0, ""), answers[cid]["cpython"]
    assert answers[cid][plane] == answers[cid]["cpython"], (
        f"{cid} [{plane}]: {answers[cid][plane]!r}")
    assert answers[cid]["interp"] == answers[cid]["cpython"], answers[cid]["interp"]


@pytest.fixture(scope="module")
def shadow_modules():
    """{(id, plane): module text} for the one-parameter shadows and their
    control, through both typed planes and the oracle."""
    sem._ensure_siluc1()
    roa._ensure_rust_binaries()
    programs = [(cid, src) for cid, src in SHADOW if cid.startswith("one_int_parameter")]
    programs += [("control_one_int_parameter", CONTROL[0][1])]
    jobs = [(cid, src, plane) for cid, src in programs
            for plane in ("conv", "pyll", "oracle")]

    def one(job):
        cid, src, plane = job
        if plane == "oracle":
            rc, ll, err = _oracle(src)
            assert rc == 0, f"{cid}: silu-conv refused the program: {err}"
            return (cid, plane), ll
        return (cid, plane), ap.plane_ll(plane, src.encode("utf-8"))

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        return dict(ex.map(one, jobs))


def _renamed(text, name):
    return text.replace('@"%s"' % name, '@"%s"' % CONTROL_NAME)


@pytest.mark.parametrize("plane", ["conv", "pyll", "oracle"])
@pytest.mark.parametrize("name", [n for n in SHADOW_NAMES if n != "print"])
def test_it_compiles_to_the_module_of_the_renamed_one(shadow_modules, plane, name):
    """The module of `def len(x: int) -> int` under the name `len` IS the
    module of the same function under any other name: the same bytes
    once the symbol is renamed (the ll gate's comparison, off the
    corpus). `print` is left out: there the program's own print call is
    the user function's, so the control prints and the shadow does
    not."""
    shadow = shadow_modules[("one_int_parameter_under_" + name, plane)]
    control = shadow_modules[("control_one_int_parameter", plane)]
    assert shadow.count('@"%s"' % name) == 2, shadow.count('@"%s"' % name)
    assert _same_bytes(_renamed(shadow, name), control), (
        f"{name} [{plane}]: the shadow is not the renamed control\n"
        + _first_difference(_renamed(shadow, name), control))


@pytest.mark.parametrize("plane", ["conv", "pyll"])
def test_the_oracle_emits_the_typed_planes_bytes_for_every_shadow(shadow_modules, plane):
    """The oracle resolves the called name like the typed planes: all 16
    shadows and the control, the same module as siluc1."""
    for (cid, got_plane), oracle_ll in sorted(shadow_modules.items()):
        if got_plane != "oracle":
            continue
        assert _same_bytes(shadow_modules[(cid, plane)], oracle_ll), (
            f"{cid}: silu-conv and {plane} disagree\n"
            + _first_difference(shadow_modules[(cid, plane)], oracle_ll))


# ---------------------------------------------------------------------------
# 2. What the name is: a program CPython runs
# ---------------------------------------------------------------------------
# (id, source): CPython runs it; the typed planes answer exactly that
RUN = [
    # the module's code bound the name AFTER the call: there it is the
    # builtin's, as in CPython
    ("builtin_above_the_modules_binding",
     "print(sum([1, 2]))\nsum = 5\nprint(sum)\n"),
    ("a_parameter_of_a_builtins_name_is_read", "def g(len):\n    return len + 1\n\nprint(g(4))\n"),
    ("call_through_a_module_variable", "def h(x):\n    return x + 1\n\nf = h\nprint(f(2))\n"),
    ("call_through_a_local", "def h(x):\n    return x + 1\n\ndef g():\n    f = h\n    return f(2)\n\nprint(g())\n"),
    ("call_through_a_parameter_with_no_argument",
     "def h() -> int:\n    return 5\n\ndef g(f):\n    return f()\n\nprint(g(h))\n"),
    ("call_through_a_parameter_with_an_argument",
     "def h(x):\n    return x + 1\n\ndef g(f, n):\n    return f(n)\n\nprint(g(h, 2))\n"),
    ("for_head_over_a_user_range",
     "def range(n: int) -> list[int]:\n    return [n, n + 1]\n\nfor i in range(5):\n    print(i)\n"),
    ("comprehension_over_a_user_range",
     "def range(n: int) -> list[int]:\n    return [n]\n\nprint([i for i in range(3)])\n"),
    ("len_of_a_user_range",
     "def range(n: int) -> list[int]:\n    return [n]\n\nprint(len(range(9)))\n"),
    ("enumerate_desugar_under_a_user_name",
     "def enumerate(x: int) -> int:\n    return x + 1\n\nprint(enumerate(4))\n"),
    # the callee is g's parameter v: the arity of the module's typed
    # function `v` is not its own
    ("a_parameter_named_like_a_typed_function",
     "def v(a: int, b: int) -> int:\n    return a + b\n\ndef h(x):\n    return x + 1\n\n"
     "def g(v):\n    return v(1)\n\nprint(g(h), v(2, 3))\n"),
]


@pytest.mark.parametrize("plane", PLANES)
@pytest.mark.parametrize("cid,src", RUN, ids=_ids(RUN))
def test_the_typed_planes_answer_cpython(answers, plane, cid, src):
    assert answers[cid]["cpython"][0] == 0, answers[cid]["cpython"]
    assert answers[cid][plane] == answers[cid]["cpython"], (
        f"{cid} [{plane}]: {answers[cid][plane]!r} != CPython {answers[cid]['cpython']!r}")
    assert answers[cid]["interp"] == answers[cid]["cpython"], (
        f"{cid} [interpreter]: {answers[cid]['interp']!r} != CPython")


# ---------------------------------------------------------------------------
# 3. A slot that holds no function: refused at compile time
# ---------------------------------------------------------------------------
_SAME = None
# the oracle lowers no call through a function's own variable: its reason
_OWN = ("'{0}' is a variable of the function '{1}' and is called: a call through "
       "a function's own variable is not lowered here")

# (id, source, the typed planes' refusal, the oracle's - None: the same
# words). CPython raises TypeError at the call on every one of them.
REFUSED = [
    ("module_int_under_sum", "sum = 5\nprint(sum)\nprint(sum(\"abc\"))\n",
     "'int' object is not callable: 'sum' is a module variable, not the builtin", _SAME),
    ("module_int_under_len", "len = 5\nprint(len)\nprint(len(\"abc\"))\n",
     "'int' object is not callable: 'len' is a module variable, not the builtin", _SAME),
    ("module_int_under_a_plain_name", "f = 5\nprint(f())\n",
     "'int' object is not callable: 'f' is a module variable", _SAME),
    ("module_str", "s = \"ab\"\nprint(s())\n",
     "'str' object is not callable: 's' is a module variable", _SAME),
    ("module_float", "x = 1.5\nprint(x())\n",
     "'float' object is not callable: 'x' is a module variable", _SAME),
    ("int_parameter_called", "def g(f: int):\n    return f(2)\n\nprint(g(7))\n",
     "'int' object is not callable: 'f' is a variable of the function 'g'", _SAME),
    ("int_parameter_under_a_builtins_name_called",
     "def g(len: int):\n    return len([1])\n\nprint(g(5))\n",
     "'int' object is not callable: 'len' is a variable of the function 'g', not the builtin", _SAME),
    ("local_under_a_builtins_name_called",
     "def g():\n    len = 5\n    return len([1])\n\nprint(g())\n",
     "'int' object is not callable: 'len' is a variable of the function 'g', not the builtin",
     _SAME),
    ("local_called_through_a_parameter",
     "def f() -> int:\n    return 1\n\ndef g(f):\n    return f()\n\nprint(g(7))\n",
     "'int' object is not callable: 'f' is a variable of the function 'g'",
     _OWN.format("f", "g")),
    ("user_print_called_with_an_argument", "def print() -> int:\n    return 7\n\nprint(print(3))\n",
     "call to 'print' with 1 args (expected 0)", _SAME),
    ("user_function_called_with_the_wrong_count",
     "def str(a: int, b: int) -> int:\n    return a + b\n\nprint(str(7))\n",
     "call to 'str' with 1 args (expected 2)", _SAME),
]


def _cpython_raises(answers, cid):
    assert answers[cid]["cpython"][0] != 0, (
        f"{cid}: CPython runs the program {answers[cid]['cpython']!r}")


def _layout_refusal(plane, message, text, line):
    """Is a compiled plane's last line the front end's refusal of
    `text` at `line`? The Python plane: `... (line N)`; the self-hosted
    one prints its own `M4 error line N : ...`."""
    message = (message or "").strip()
    if plane == "python":
        return message.endswith(f"{text} (line {line})")
    return message == f"M4 error line {line} : {text}"


@pytest.mark.parametrize("plane", PLANES)
@pytest.mark.parametrize("cid,src,text,oracle_text", REFUSED, ids=_ids(REFUSED))
def test_a_slot_that_holds_no_function_is_refused_in_cpythons_words(
        answers, plane, cid, src, text, oracle_text):
    """Before anything runs (CPython prints the value bound to the name
    first, then raises): the callee's kind is a fact at compile time."""
    _cpython_raises(answers, cid)
    rc, message = answers[cid][plane]
    assert rc is None, (
        f"{cid} [{plane}]: expected a compile-time refusal, ran rc={rc} out={message!r}")
    assert _norm_refusal(message) == text, f"{cid} [{plane}]: {message!r}"
    assert answers[cid]["interp"][0] != 0, (
        f"{cid}: the interpreter ran the program {answers[cid]['interp']!r}")


@pytest.mark.parametrize("cid,src,text,oracle_text", REFUSED, ids=_ids(REFUSED))
def test_the_oracle_refuses_it_with_the_same_words_or_its_own_reason(
        answers, cid, src, text, oracle_text):
    rc, ll, err = answers[cid]["oracle"]
    assert rc == 3 and ll == "", (cid, rc, ll[:200], err)
    assert err.endswith(oracle_text if oracle_text is not None else text), (
        f"{cid}: {err}")


# (id, source, the typed planes' refusal, the oracle's): CPython RUNS
# the program - a function reads, by a builtin's name, a name the module
# binds below the call. The call names the module variable (what a read
# of it resolves to), so the planes refuse instead of guessing.
REFUSED_CPYTHON_RUNS = [
    ("function_reads_a_name_the_module_binds_below_the_call",
     "def g():\n    return len(\"ab\")\n\nprint(g())\nlen = 5\nprint(len)\n",
     "'int' object is not callable: 'len' is a module variable, not the builtin",
     "a module variable may be read before any statement that assigns it has run "
     "(len) - definite assignment is not lowered here"),
]


@pytest.mark.parametrize("plane", PLANES)
@pytest.mark.parametrize("cid,src,text,oracle_text", REFUSED_CPYTHON_RUNS,
                         ids=_ids(REFUSED_CPYTHON_RUNS))
def test_a_name_the_module_binds_below_the_call_is_refused(answers, plane, cid, src,
                                                            text, oracle_text):
    """CPython prints `2` and `5` (the module variable is not bound when
    g runs, so `len` is still the builtin's). The interpreter agrees with
    CPython; the planes refuse the program by name."""
    assert answers[cid]["cpython"] == (0, "2\n5\n"), answers[cid]["cpython"]
    assert answers[cid]["interp"] == answers[cid]["cpython"], answers[cid]["interp"]
    rc, message = answers[cid][plane]
    assert rc is None and _norm_refusal(message) == text, (
        f"{cid} [{plane}]: rc={rc} {message!r}")
    rc, ll, err = answers[cid]["oracle"]
    assert rc == 3 and ll == "" and err.endswith(oracle_text), (rc, ll[:200], err)


# ---------------------------------------------------------------------------
# 4. A dynamic slot: CPython's TypeError at run time
# ---------------------------------------------------------------------------
# (id, source, what CPython prints before it raises, line of the call)
RUNTIME = [
    ("parameter_rebound_to_an_int",
     "def h(x):\n    return x + 1\n\ndef g(k):\n    f = h\n    if k:\n"
     "        f = 5\n    return f(2)\n\nprint(g(0))\nprint(g(1))\n", "3\n", 8),
    ("local_rebound_to_an_int_no_argument",
     "def g(f):\n    f = 5\n    return f()\n\nprint(g(7))\n", "", 3),
    ("module_list_called", "xs = [1]\nprint(xs())\n", "", 2),
]
_TYPE_ERROR = "TypeError: 'int' object is not callable"


def _runtime_answer(kind, before, line):
    return 1, before + f"TypeError: '{kind}' object is not callable (line {line})\n"


@pytest.mark.parametrize("plane", PLANES)
@pytest.mark.parametrize("cid,src,before,line", RUNTIME, ids=_ids(RUNTIME))
def test_a_dynamic_slot_is_checked_at_run_time(answers, plane, cid, src, before, line):
    """The slot may hold a function: the call goes through its value, and
    the function-value dispatch raises what CPython raises, with the
    line of the call. It used to be `call to unknown function` (a
    zero-argument call) or the builtin's answer."""
    _cpython_raises(answers, cid)
    assert answers[cid]["cpython"][1] == before, answers[cid]["cpython"]
    kind = "list" if cid == "module_list_called" else "int"
    expected = _runtime_answer(kind, before, line)
    assert answers[cid][plane] == expected, (
        f"{cid} [{plane}]: {answers[cid][plane]!r} != {expected!r}")


@pytest.fixture(scope="module")
def asan_control():
    """The proof that this toolchain really reports an over-read."""
    kind = asan_run.control()
    assert kind == "heap-buffer-overflow", (
        f"a silent sanitizer is worse than none: the control over-read "
        f"answered {kind!r}")


@pytest.fixture(scope="module")
def asan_built(asan_control):
    ap.ensure_siluc1()
    cells = [(cid, src.encode("utf-8"), b"", ap.PLANE_NAMES)
             for cid, src, _before, _line in RUNTIME]
    built = ap.build_cells(cells)
    yield built
    ap.discard(built)


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
@pytest.mark.parametrize("cid,src,before,line", RUNTIME, ids=_ids(RUNTIME))
def test_the_run_time_check_reports_nothing_under_asan(asan_built, answers, plane, cid, src,
                                                       before, line):
    """The dispatch reads the tag of a box that is no function, formats
    the message and panics - under the real sanitizer, and it answers
    what the plain binary answers."""
    kind = "list" if cid == "module_list_called" else "int"
    _work, asan_bin, plain_bin = asan_built[(cid, plane)]
    # the dispatch (pyobj_fn_call0/1: emitted per module, on demand) is
    # what this run goes through
    assert 'call {i32, i8*}* @"pyobj_fn_call' in ap.plane_ll(plane, src.encode("utf-8")), (
        f"{cid} [{plane}]: the module calls no function-value dispatch")
    result, plain = ap.verdict(asan_bin, plain_bin, b"")
    assert result.kind is None, (
        f"{cid} [{plane}]: ASan reported {result.summary}\n{result.stderr[-3000:]}")
    assert (result.returncode, result.stdout) == plain, (
        f"{cid} [{plane}]: ASan {(result.returncode, result.stdout)!r} != plain {plain!r}")
    assert (result.returncode, result.stdout.decode()) == _runtime_answer(kind, before, line), (
        f"{cid} [{plane}]: {(result.returncode, result.stdout)!r}")


# ---------------------------------------------------------------------------
# 5. The module's layout: three refusals, the interpreter the reference
# ---------------------------------------------------------------------------
DEF_IN_CONTROL = (
    "a def inside a control-flow statement at module level is not "
    "compiled: define it on the module's top level")
_DEFINED_TWICE = "a {0} '{1}' is defined twice at module level"
_USED_BEFORE_DEF = (
    "'{0}' is used at module level before its def statement: CPython "
    "raises NameError there")

# (id, source, line of the def)
IN_CONTROL = [
    ("if", "k = 1\nif k:\n    def f() -> int:\n        return 1\nprint(f())\n", 3),
    ("else",
     "k = 0\nif k:\n    pass\nelse:\n    def f() -> int:\n        return 2\nprint(f())\n", 5),
    ("elif",
     "k = 0\nif k:\n    pass\nelif k == 0:\n    def f() -> int:\n        return 2\nprint(f())\n", 5),
    ("while",
     "k = 0\nwhile k:\n    def f() -> int:\n        return 1\nprint(\"done\")\n", 3),
    ("for",
     "for i in range(1):\n    def f(i) -> int:\n        return i\nprint(f(1))\n", 2),
    ("match_case",
     "match 1:\n    case 1:\n        def f() -> int:\n            return 1\nprint(f())\n", 3),
    ("nested",
     "k = 1\nif k:\n    for i in range(1):\n        def f() -> int:\n"
     "            return 1\nprint(f())\n", 4),
    ("both_branches",
     "x = 1\nif x == 1:\n    def f() -> int:\n        return 1\nelse:\n"
     "    def f() -> int:\n        return 2\n\nprint(f())\n", 3),
    ("never_called",
     "k = 0\nif k:\n    def f() -> int:\n        return 1\nprint(\"done\")\n", 3),
]


@pytest.mark.parametrize("cid,src,line", IN_CONTROL, ids=_ids(IN_CONTROL))
def test_a_def_inside_a_compound_statement_is_refused(tmp_path, cid, src, line):
    """The three front ends refuse the file (also one never called): the
    compiled planes bound whichever branch ran last. The interpreter
    runs it like CPython (the taken branch's f, or NameError)."""
    files = {"main.si": src}
    planes = _assert_refused_by_front_ends(tmp_path, files, DEF_IN_CONTROL)
    assert f"{DEF_IN_CONTROL} (line {line})" in _text(planes["py"]), _text(planes["py"])[-300:]
    _assert_interpreter_like_cpython(tmp_path, files)


def test_an_exported_def_inside_a_compound_statement_is_refused(tmp_path):
    """`@export` is Silu's: CPython has no such name and fails on it, so
    the interpreter is the reference - it runs the program."""
    files = {"main.si": "k = 1\nif k:\n    @export\n    def f() -> int:\n        return 1\n"
                        "print(f())\n"}
    planes = _assert_refused_by_front_ends(tmp_path, files, DEF_IN_CONTROL)
    assert f"{DEF_IN_CONTROL} (line 4)" in _text(planes["py"]), _text(planes["py"])[-300:]
    intr = _interpret(tmp_path, files)
    assert (intr.returncode, intr.stdout) == (0, b"1\n"), _text(intr)[-300:]


# (id, source): the def is in a scope of its own - nothing is refused
IN_A_SCOPE = [
    ("nested_in_a_function",
     "def g() -> int:\n    if 1:\n        def f() -> int:\n            return 1\n"
     "        return f()\n    return 0\n\nprint(g())\n"),
    ("a_method",
     "class C:\n    def f(self) -> int:\n        return 1\n\nprint(C().f())\n"),
    ("a_branch_without_a_def", "k = 0\nif k:\n    x = 1\nelse:\n    x = 2\nprint(x)\n"),
]


@pytest.mark.parametrize("cid,src", IN_A_SCOPE, ids=_ids(IN_A_SCOPE))
def test_a_def_inside_a_function_or_a_class_is_not_module_level(tmp_path, cid, src):
    """A def inside a function (also inside one of ITS compound
    statements) and a method are scopes of their own: one IR, and the
    interpreter answers CPython."""
    _assert_agree(tmp_path, {"main.si": src})
    _assert_interpreter_like_cpython(tmp_path, {"main.si": src})


# (id, source, the refusal, line of the second definition)
TWICE = [
    ("function",
     "def f():\n    return 1\n\nprint(f())\n\n\ndef f() -> int:\n    return 2\n",
     _DEFINED_TWICE.format("function", "f"), 7),
    ("class",
     "class C:\n    x: int\n\n\nclass C:\n    y: int\n\nprint(\"done\")\n",
     _DEFINED_TWICE.format("class", "C"), 5),
    ("function_then_class",
     "def C() -> int:\n    return 1\n\n\nclass C:\n    x: int\n\nprint(\"done\")\n",
     _DEFINED_TWICE.format("class", "C"), 5),
    ("class_then_function",
     "class C:\n    x: int\n\n\ndef C() -> int:\n    return 1\n\nprint(\"done\")\n",
     _DEFINED_TWICE.format("function", "C"), 5),
]


@pytest.mark.parametrize("cid,src,text,line", TWICE, ids=_ids(TWICE))
def test_a_second_definition_of_a_name_is_refused(tmp_path, cid, src, text, line):
    """The second definition is named (the line of ITS def). CPython
    binds the name at each def: `print(f())` above the second def ran
    the first f; the compiled planes answered the second one's."""
    files = {"main.si": src}
    planes = _assert_refused_by_front_ends(tmp_path, files, text)
    assert _text(planes["py"]).strip().endswith(f"{text} (line {line})"), (
        _text(planes["py"])[-300:])
    _assert_interpreter_like_cpython(tmp_path, files)


# (id, source, the interpreter's answer): a definition repeated verbatim
# changes nothing any plane can answer. (The record class is Silu's:
# `C(3)` is no CPython call, so the interpreter is the reference.)
SAME_DEFINITION = [
    ("function", "def f() -> int:\n    return 1\n\n\ndef f() -> int:\n    return 1\n\nprint(f())\n",
     (0, "1\n")),
    ("class",
     "class C:\n    x: int\n\n\nclass C:\n    x: int\n\nc = C(3)\nprint(c.x)\n", (0, "3\n")),
]


@pytest.mark.parametrize("cid,src,expected", SAME_DEFINITION, ids=_ids(SAME_DEFINITION))
def test_a_definition_repeated_verbatim_stays_allowed(tmp_path, name_answers, cid, src,
                                                      expected):
    """The flattened converter repeats its five _builtin_ helpers."""
    _assert_agree(tmp_path, {"main.si": src})
    assert name_answers["same_" + cid]["interp"] == expected, name_answers["same_" + cid]["interp"]
    for plane in PLANES:
        assert name_answers["same_" + cid][plane] == expected, (
            f"{cid} [{plane}]: {name_answers['same_' + cid][plane]!r} != interpreter {expected!r}")


# (id, source, line of the first read)
BEFORE_DEF = [
    ("main_called_above_its_def",
     "main()\n\n\ndef main() -> int:\n    print(\"late\")\n    return 2\n", 1),
    ("call", "print(g())\n\n\ndef g() -> int:\n    return 2\n", 1),
    ("as_a_value", "f = g\n\n\ndef g() -> int:\n    return 2\n\nprint(f())\n", 1),
    ("in_a_condition", "if g() > 1:\n    print(1)\n\n\ndef g() -> int:\n    return 2\n", 1),
    ("in_a_module_level_if",
     "k = 1\nif k:\n    print(g())\n\n\ndef g() -> int:\n    return 2\n", 3),
    ("in_a_module_level_for",
     "for i in range(2):\n    print(g(i))\n\n\ndef g(i) -> int:\n    return i\n", 2),
    ("in_a_comprehension",
     "xs = [1, 2]\nys = [g(i) for i in xs]\n\n\ndef g(i) -> int:\n    return i\n\nprint(ys)\n", 2),
    ("below_a_module_variable",
     "print(g())\n\ng = 5\nprint(g)\n\n\ndef g() -> int:\n    return 2\n", 1),
]


@pytest.mark.parametrize("cid,src,line", BEFORE_DEF, ids=_ids(BEFORE_DEF))
def test_a_module_level_read_above_the_def_is_refused(tmp_path, cid, src, line):
    """Only a direct read at module level. CPython raises NameError
    there; the interpreter too; the compiled planes ran the function."""
    name = "main" if cid.startswith("main") else "g"
    text = _USED_BEFORE_DEF.format(name)
    files = {"main.si": src}
    planes = _assert_refused_by_front_ends(tmp_path, files, text)
    assert f"{text} (line {line})" in _text(planes["py"]), _text(planes["py"])[-300:]
    intr = _interpret(tmp_path, files)
    cpython = _cpython(src)
    assert cpython[0] != 0 and cpython[1] == "", cpython
    assert intr.returncode != 0 and not intr.stdout.strip(), _text(intr)[-300:]


# (id, source): bound by then, or read inside a function - nothing is
# refused, and the interpreter answers CPython
AFTER_OR_INSIDE = [
    ("after_the_def", "def g() -> int:\n    return 2\n\nprint(g())\n"),
    ("inside_a_function_body",
     "def g() -> int:\n    return h()\n\n\ndef h() -> int:\n    return 2\n\nprint(g())\n"),
    ("bound_by_a_lambda_first",
     "f = lambda: 1\n\n\ndef g() -> int:\n    return f()\n\nprint(g())\n"),
    ("a_comprehension_target",
     "xs = [1, 2]\nys = [g for g in xs]\n\n\ndef g() -> int:\n    return 2\n\nprint(ys, g())\n"),
    ("a_match_capture",
     "match 5:\n    case g:\n        print(g)\n\n\ndef g() -> int:\n    return 2\n\nprint(g())\n"),
    ("a_match_capture_read_by_its_guard",
     "match 5:\n    case g if g > 1:\n        print(g)\n\n\ndef g() -> int:\n    return 2\n"),
    ("an_annotation_is_not_a_read",
     "x: int = 1\n\n\ndef int(n):\n    return n\n\nprint(x, int(2))\n"),
    ("a_loop_target_of_the_same_name",
     "for g in [1, 2]:\n    print(g)\n\n\ndef g() -> int:\n    return 3\n\nprint(g())\n"),
]


@pytest.mark.parametrize("cid,src", AFTER_OR_INSIDE, ids=_ids(AFTER_OR_INSIDE))
def test_what_is_bound_by_then_or_read_inside_a_function_is_not_refused(tmp_path, cid, src):
    _assert_agree(tmp_path, {"main.si": src})
    _assert_interpreter_like_cpython(tmp_path, {"main.si": src})


# (id, the module): the rule runs on an imported file too
IMPORTED = [
    ("def_in_control", "k = 1\nif k:\n    def one() -> int:\n        return 1\n", DEF_IN_CONTROL),
    ("defined_twice",
     "def one() -> int:\n    return 1\n\n\ndef one() -> int:\n    return 2\n",
     _DEFINED_TWICE.format("function", "one")),
    ("used_above_the_def",
     "print(one())\n\n\ndef one() -> int:\n    return 1\n",
     _USED_BEFORE_DEF.format("one")),
]


@pytest.mark.parametrize("cid,module,text", IMPORTED, ids=_ids(IMPORTED))
def test_the_rules_run_on_an_imported_module(tmp_path, cid, module, text):
    """`import a` used to carry the layout past the choke point: the
    three front ends refuse the entry file that imports it."""
    files = {"main.si": "import a\n\nprint(a.one())\n", "a.si": module}
    _assert_refused_by_front_ends(tmp_path, files, text)


def test_the_first_offender_in_source_order_is_named(tmp_path):
    """A def inside an `if` (line 4) and a read above a def (line 7):
    the python front end names the earlier one, as for its table."""
    files = {"main.si": "k = 1\nif k:\n    def f() -> int:\n        return 1\n\n"
                        "print(g())\n\n\ndef g() -> int:\n    return 2\n"}
    planes = _assert_refused_by_front_ends(tmp_path, files, DEF_IN_CONTROL)
    assert f"{DEF_IN_CONTROL} (line 3)" in _text(planes["py"]), _text(planes["py"])[-300:]


@pytest.fixture(scope="module")
def name_answers():
    """The interpreter and both compiled planes for the programs of
    this section that run."""
    sources = {"same_" + cid: src for cid, src, _expected in SAME_DEFINITION}
    sources.update((cid, src) for cid, src, _line in IN_CONTROL)
    sources.update((cid, src) for cid, src, _text, _line in TWICE)
    sources.update((cid, src) for cid, src, _line in BEFORE_DEF)
    return _run_all(sources)


@pytest.mark.parametrize("plane", PLANES)
@pytest.mark.parametrize("cid,src,line", IN_CONTROL, ids=_ids(IN_CONTROL))
def test_the_compiled_planes_refuse_a_def_in_a_compound_statement_before_running(
        name_answers, plane, cid, src, line):
    """A compile-time refusal of the whole program, never a run: where
    the typed planes printed the other branch's answer."""
    rc, message = name_answers[cid][plane]
    assert rc is None, (
        f"{cid} [{plane}]: expected a compile-time refusal, ran rc={rc} out={message!r}")
    assert _layout_refusal(plane, message, DEF_IN_CONTROL, line), f"{cid} [{plane}]: {message!r}"


@pytest.mark.parametrize("plane", PLANES)
@pytest.mark.parametrize("cid,src,text,line", TWICE, ids=_ids(TWICE))
def test_the_compiled_planes_refuse_a_second_definition(name_answers, plane, cid, src, text,
                                                        line):
    rc, message = name_answers[cid][plane]
    assert rc is None, f"{cid} [{plane}]: ran rc={rc} out={message!r}"
    assert _layout_refusal(plane, message, text, line), f"{cid} [{plane}]: {message!r}"


@pytest.mark.parametrize("plane", PLANES)
@pytest.mark.parametrize("cid,src,line", BEFORE_DEF, ids=_ids(BEFORE_DEF))
def test_the_compiled_planes_refuse_a_read_above_the_def(name_answers, plane, cid, src, line):
    name = "main" if cid.startswith("main") else "g"
    rc, message = name_answers[cid][plane]
    assert rc is None, f"{cid} [{plane}]: ran rc={rc} out={message!r}"
    assert _layout_refusal(plane, message, _USED_BEFORE_DEF.format(name), line), (
        f"{cid} [{plane}]: {message!r}")


# ---------------------------------------------------------------------------
# 6. The oracle mirrors the call-site rename of the user main
# ---------------------------------------------------------------------------
MAIN_CALLED = [
    ("inside_a_function_after_it",
     "def main() -> int:\n    return 1\n\ndef f() -> int:\n    return main()\nprint(f())\n"),
    ("inside_a_function_before_it",
     "def f() -> int:\n    return main()\n\ndef main() -> int:\n    return 1\n\nprint(f())\n"),
    ("twice_at_module_level", "def main() -> int:\n    return 3\n\nprint(main() + main())\n"),
]


@pytest.fixture(scope="module")
def main_modules():
    sem._ensure_siluc1()
    roa._ensure_rust_binaries()

    def one(item):
        cid, src = item
        a = subprocess.run([roa.SILUC1], input=src, capture_output=True, text=True,
                           cwd=REPO, timeout=120)
        return cid, (a.stdout, _oracle(src))

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        return dict(ex.map(one, MAIN_CALLED))


@pytest.mark.parametrize("cid,src", MAIN_CALLED, ids=_ids(MAIN_CALLED))
def test_the_oracle_emits_siluc1s_bytes_for_a_called_main(main_modules, cid, src):
    """The bytes, not only the answer (tests/test_wave8_entry_exit_code.py
    pins three more, recursion included)."""
    selfhosted, (rc, ll, err) = main_modules[cid]
    assert rc == 0, f"{cid}: silu-conv refused the program: {err}"
    assert _same_bytes(selfhosted, ll), (
        f"{cid}: silu-conv and siluc1 disagree\n" + _first_difference(selfhosted, ll))


@pytest.mark.parametrize("cid,src,calls", [(c[0], c[1], n) for c, n in zip(MAIN_CALLED, (2, 2, 3))],
                         ids=_ids(MAIN_CALLED))
def test_the_programs_calls_go_to_the_user_main(main_modules, cid, src, calls):
    """Every `main()` the program writes is a call of __silu_user_main -
    inside a function too - and nothing calls the entry point itself."""
    selfhosted, (_rc, oracle_ll, _err) = main_modules[cid]
    for text in (selfhosted, oracle_ll):
        assert text.count('call i64 @"__silu_user_main"()') == calls, (
            f"{cid}: {text.count('call i64 %\"__silu_user_main\"()')} calls")
        assert re.search(r'^define i32 @"main"\(\)\n', text, re.M), cid
        assert not re.search(r'call i32 @"main"\(', text), cid
