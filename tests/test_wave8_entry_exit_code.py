"""Wave 8: the exit code of the program entry on the typed planes.

The language's rule (the reference interpreter, `silu interpret`): the
module's statements run in order, then `main()` is called with no
argument, and what it answers is the process exit code - an int is the
code (the process keeps the low 8 bits: -1 is 255, 300 is 44), True is
1 (a bool is an int in Python), and None, False, a float, a str, a
container, an instance or a function is 0. CPython never calls main, so
it is no reference for these programs: every expected value below is
the interpreter's answer at test time, and `code` pins the rule itself.

1. The typed planes read an int answer only. `convert` (silu/
   silu_ir_to_llvm.py) and the Rust oracle's walk_module answered 0 for
   every other type of `__silu_user_main`: a boxed answer (`def main():
   return fib(7)` exited 0 where the interpreter exits 13; `return
   len(xs)`, `return x` for a module variable, and `-> object: return
   True` likewise) and a bool one (`-> bool: return True` exited 0).
   Now a bool answer is `zext`-ed to i32, and a boxed one goes through
   the runtime function `pyobj_exit_code`: a null box (None) is 0, an
   int box is its value, a bool box is 0 or 1, every other box is 0 -
   read at run time, so an answer whose type is only known then is
   right too. An int answer keeps the `trunc` it always had; a float, a
   str, a container or an instance keeps `ret i32 0`.
2. `def main(n)`: the entry calls main with no argument. The Python
   plane died in the call (`Error building x.si: list index out of
   range`), siluc1 and the oracle emitted a call with a missing
   argument (siluc1's binary printed None). Every compile plane now
   refuses the program by name, with the wasm backend's words:
   `main() takes N argument(s); the program entry calls it with none`.
   The interpreter raises at run time (`main() missing N required
   argument(s)`) - a compile-time refusal is the planes' usual answer
   for what they cannot lower.

3. A module VARIABLE named `main` (no `def main`) took the entry
   point's own symbol: `@main` was data and no function, so the Python
   plane refused with `Error building x.si: main`, siluc1 built a module
   whose C startup code jumped into the data (SIGBUS, no output), and
   the oracle's .ll failed in clang. `_module_name_clashes` now renames
   the variable to `__silu_main_var` in the IR - every read and every
   binding of the identifier, inside functions too; a parameter, a
   keyword, a field or a method spelled the same way is untouched - the
   way a user `def main` takes `__silu_user_main`. The interpreter
   calls whatever the name `main` holds when the module ends and these
   planes only call a `def main`, so `main` may be assigned a literal
   and augmented; any other binding (`main = g`, `main = x`, a for, a
   comprehension or a tuple target) is refused by name.
4. A function name rebound by a module-level assignment (`def f() ...
   then `f = 5`) took the function's symbol: its definition vanished
   and `f()` jumped into the data. These planes bind a function name
   for the whole module, so the program is refused by name (every
   refused program of section 7 runs on the interpreter).

The Rust oracle mirrors the four: walk_module emits the entry slot by
slot like siluc1, and module_name_clashes is the same pass on its tree.

Found while probing, NOT changed here - nothing below asserts them:
- a module variable that takes the name of a runtime or libc symbol
  (`printf = 5`, `malloc = 5`, `create_int = 5`) is the same collision:
  the Python plane refuses with the bare name, the oracle's .ll fails
  in clang, siluc1 builds a binary that dies when the symbol is used.
- the message of a possibly-unbound read of a module variable `main`
  names the private symbol (`name '__silu_main_var' is not defined`).
- ir2c answers 0 for `-> object: return 7` and for `return True`, and
  refuses `def main(): return None`; it runs a rebound function name
  like the interpreter instead of refusing it.
- the Rust oracle keeps its own signature inference for a few shapes
  (`return len(xs)` is an int-returning main in the oracle and a boxed
  one in siluc1) - they answer the same at run time and are listed in
  ORACLE_DIVERGENT. (It used to emit `call @"main"` - the C entry
  itself - for a call of `main()` written in the program, and not to
  see a `def main` inside a module-level `if`; wave 9 mirrors the call
  site rename and the three front ends refuse the `if`.)
- module-level `return` / `raise` as the last statement next to a
  `def main`: the Python plane refuses with an empty message, siluc1
  refuses `return` with an empty message and runs `raise`.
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
from tests import refusal_words  # noqa: E402
from tests import test_semantics_vs_cpython as sem  # noqa: E402

asan_run = ap.asan_run

PLANES = ["python", "selfhosted"]
WORKERS = min(6, (os.cpu_count() or 2) * 2)

# ---------------------------------------------------------------------------
# 1. (id, source, exit code[, stdout]) - the interpreter's answer. A case
#    without stdout is a 3-tuple; _cases pads every case to four.
# ---------------------------------------------------------------------------
FIB = "def fib(n):\n    if n < 2:\n        return n\n    return fib(n - 1) + fib(n - 2)\n\n"


def _cases(rows):
    return [tuple(c) + ("",) * (4 - len(c)) for c in rows]


EXIT_CASES = [
    # a boxed answer: the callee is a dynamic-ABI function
    ("boxed_callee_call", FIB + "def main():\n    return fib(7)\n", 13),
    ("boxed_len_of_module_list", "xs = [1, 2, 3]\ndef main():\n    return len(xs)\n", 3),
    ("boxed_module_int", "x = 7\ndef main():\n    return x\n", 7),
    ("boxed_module_int_300", "x = 300\ndef main():\n    return x\n", 44),
    ("boxed_module_int_plus_one", "x = 300\ndef main():\n    return x + 1\n", 45),
    ("boxed_module_bool", "x = True\ndef main():\n    return x\n", 1),
    ("boxed_module_none", "x = None\ndef main():\n    return x\n", 0),
    ("boxed_none_literal", "def main():\n    return None\n", 0),
    ("boxed_list_literal", "def main():\n    return [1]\n", 0),
    ("boxed_dict_literal", 'def main():\n    return {"a": 1}\n', 0),
    ("boxed_tuple_literal", "def main():\n    return (1, 2)\n", 0),
    ("boxed_set_literal", "def main():\n    return {1, 2}\n", 0),
    ("boxed_instance",
     "class C:\n    x: int\ndef main():\n    return C(3)\n", 0),
    ("boxed_function_value", "def g():\n    return 1\ndef main():\n    return g\n", 0),
    ("boxed_bare_return", "def main():\n    return\n", 0),
    ("boxed_falls_off_the_end", 'def main():\n    print("fall off")\n', 0, "fall off\n"),
    # a bool answer
    ("bool_true_literal", "def main():\n    return True\n", 1),
    ("bool_false_literal", "def main():\n    return False\n", 0),
    ("bool_runtime_comparison", "n = 3\ndef main():\n    return n > 2\n", 1),
    ("bool_true_or_zero", "n = 3\ndef main():\n    if n > 2:\n        return True\n    return 0\n",
     1),
    ("bool_true_or_str",
     'n = 3\ndef main():\n    if n > 5:\n        return True\n    return "x"\n', 0),
    # the type of the answer is known at run time only
    ("runtime_list_element_int",
     "n = 1\nxs = [None, 7, True, 2.5, \"s\", [1]]\ndef main():\n    return xs[n]\n", 7),
    ("runtime_callee_answers_str",
     'k = 3\ndef pick(n):\n    if n == 1:\n        return 5\n    return "x"\n'
     "def main():\n    return pick(k)\n", 0),
    ("runtime_callee_answers_int",
     "k = 1\ndef pick(n):\n    if n == 1:\n        return 5\n    return \"x\"\n"
     "def main():\n    return pick(k)\n", 5),
    ("runtime_and_takes_right", "n = 3\ndef main():\n    return n > 1 and 5\n", 5),
    ("runtime_or_takes_right", "n = 3\ndef main():\n    return n > 5 or 7\n", 7),
    ("runtime_or_answers_true", "n = 3\ndef main():\n    return n > 1 or 7\n", 1),
    ("runtime_and_answers_false", "n = 3\ndef main():\n    return n > 5 and 7\n", 0),
    ("runtime_ternary_answers_str",
     'n = 3\ndef main():\n    return 9 if n > 5 else "x"\n', 0),
    ("runtime_list_element_literal", "xs = [7, 8]\ndef main():\n    return xs[0]\n", 7),
    ("runtime_dict_value", 'd = {"k": 6}\ndef main():\n    return d["k"]\n', 6),
    ("runtime_list_element_float",
     "n = 3\nxs = [None, 7, True, 2.5]\ndef main():\n    return xs[n]\n", 0),
    # an int answer: the path the entry always had
    ("int_minus_one", "def main():\n    return -1\n", 255),
    ("int_256", "def main():\n    return 256\n", 0),
    ("int_257", "def main():\n    return 257\n", 1),
    ("int_ternary", "n = 3\ndef main():\n    return 4 if n > 1 else 9\n", 4),
    ("int_of_str", 'def main():\n    return int("42")\n', 42),
    ("int_len_times_ten_plus_one", 'def main():\n    return len("abc") * 10 + 1\n', 31),
    ("int_minus_300", "def main():\n    return -300\n", 212),
    ("int_255", "def main():\n    return 255\n", 255),
    # every other type of answer is 0
    ("str_literal", 'def main():\n    return "x"\n', 0),
    ("float_literal", "def main():\n    return 2.5\n", 0),
    ("float_whole", "def main():\n    return 7.0\n", 0),
    # where main stands, and what runs around it
    # the module's statements run first, then the entry calls main
    ("module_code_after_main", 'def main():\n    print("in main")\n    return 3\nprint("after")\n',
     3, "after\nin main\n"),
    ("module_code_before_main", 'print("before")\ndef main():\n    print("in main")\n    return 3\n',
     3, "before\nin main\n"),
    ("explicit_call_then_entry", 'def main():\n    print("in main")\n    return 3\nmain()\n',
     3, "in main\nin main\n"),
    ("main_recursion",
     "c = [3]\ndef main():\n    c[0] = c[0] - 1\n    if c[0] > 0:\n        return main()\n    return 7\n",
     7),
    # annotated
    ("annotated_bool_true", "def main() -> bool:\n    return True\n", 1),
    ("annotated_bool_false", "def main() -> bool:\n    return False\n", 0),
    ("annotated_bool_runtime", "n = 3\ndef main() -> bool:\n    return n > 2\n", 1),
    ("annotated_int_minus_one", "def main() -> int:\n    return -1\n", 255),
    ("annotated_int_300", "def main() -> int:\n    return 300\n", 44),
    ("annotated_float", "def main() -> float:\n    return 2.5\n", 0),
    ("annotated_str", 'def main() -> str:\n    return "x"\n', 0),
    ("annotated_list", "def main() -> list[int]:\n    return [1]\n", 0),
    ("annotated_instance",
     "class C:\n    x: int\ndef main() -> C:\n    return C(3)\n", 0),
    ("annotated_enum", "class E(Enum):\n    A = 300\ndef main() -> E:\n    return E.A\n", 44),
    ("annotated_tuple", "def main() -> tuple:\n    return (1, 2)\n", 0),
    ("annotated_none_int", 'def main() -> None:\n    return 7\n', 7),
    ("annotated_none_falls_off_the_end", 'def main() -> None:\n    print("x")\n', 0, "x\n"),
    ("annotated_int_dynamic_callee", "def f():\n    return 9\ndef main() -> int:\n    return f()\n",
     9),
    ("annotated_int_typed_callee",
     "def f(n) -> int:\n    return n * 2\ndef main() -> int:\n    return f(6)\n", 12),
    ("object_int", "def main() -> object:\n    return 7\n", 7),
    ("object_true", "def main() -> object:\n    return True\n", 1),
    ("object_false", "def main() -> object:\n    return False\n", 0),
    ("object_float", "def main() -> object:\n    return 2.5\n", 0),
    ("object_none", "def main() -> object:\n    return None\n", 0),
    ("object_str", 'def main() -> object:\n    return "s"\n', 0),
    ("object_list", "def main() -> object:\n    return [1]\n", 0),
    ("object_dict", 'def main() -> object:\n    return {"a": 1}\n', 0),
    ("object_runtime_comparison", "n = 3\ndef main() -> object:\n    return n > 2\n", 1),
    ("object_runtime_list_element",
     "n = 1\nxs = [None, 7, True, 2.5, \"s\", [1]]\ndef main() -> object:\n    return xs[n]\n", 7),
    ("object_variable_int", "x: object = 7\ndef main():\n    return x\n", 7),
    ("object_variable_true", "x: object = True\ndef main():\n    return x\n", 1),
    ("object_variable_none", "x: object = None\ndef main():\n    return x\n", 0),
    ("object_variable_str", 'x: object = "s"\ndef main():\n    return x\n', 0),
    # no main at all
    ("script_print", "print(1)\n", 0, "1\n"),
    ("script_variable", "x = 5\nprint(x)\n", 0, "5\n"),
    ("script_function", "def f():\n    return 3\nprint(f())\n", 0, "3\n"),
]

# (id, source, stdout before the panic, the panic) - main raises; the
# compiled planes print the panic line on stdout where the interpreter
# reports on stderr, with their own wording for these two (documented
# differences of the runtime, not of the entry)
PANIC_CASES = [
    ("panic_division_by_zero", 'def main():\n    print("a")\n    return 1 // 0\n', "a\n",
     "ZeroDivisionError: "),
    ("panic_index_out_of_range", 'xs = []\ndef main():\n    print("b")\n    return xs[0]\n',
     "b\n", "IndexError: "),
]

# (id, source, N) - the entry calls main with no argument
ARITY_CASES = [
    ("one_parameter", "def main(n):\n    print(n)\n    return 0\n", 1),
    ("two_parameters", "def main(a, b):\n    return a + b\n", 2),
    ("annotated_parameter_after_module_code", 'print("before")\ndef main(n) -> int:\n    return n\n',
     1),
]


def _arity_text(n):
    return f"main() takes {n} argument(s); the program entry calls it with none"


# (id, source, exit code[, stdout]): main answers a box of every tag the
# runtime has, through one shape (an object-annotated module variable)
# and through two read at run time. Under the sanitizer below.
BOXED_ANSWERS = [
    ("none", "x: object = None\ndef main():\n    return x\n", 0),
    ("int_zero", "x: object = 0\ndef main():\n    return x\n", 0),
    ("int_256", "x: object = 256\ndef main():\n    return x\n", 0),
    ("int_7", "x: object = 7\ndef main():\n    return x\n", 7),
    ("int_minus_one", "x: object = -1\ndef main():\n    return x\n", 255),
    ("boxed_int_2_pow_40_plus_300", "x: object = 2 ** 40 + 300\ndef main():\n    return x\n", 44),
    ("bool_true", "x: object = True\ndef main():\n    return x\n", 1),
    ("bool_false", "x: object = False\ndef main():\n    return x\n", 0),
    ("float", "x: object = 2.5\ndef main():\n    return x\n", 0),
    ("float_whole", "x: object = 7.0\ndef main():\n    return x\n", 0),
    ("str", 'x: object = "s"\ndef main():\n    return x\n', 0),
    ("list", "x: object = [1]\ndef main():\n    return x\n", 0),
    ("dict", 'x: object = {"a": 1}\ndef main():\n    return x\n', 0),
    ("boxed_set", "x: object = {1, 2}\ndef main():\n    return x\n", 0),
    ("tuple", "x: object = (1, 2)\ndef main():\n    return x\n", 0),
    ("instance", "class C:\n    n: int\nx: object = C(3)\ndef main():\n    return x\n", 0),
    ("boxed_function", "def g():\n    return 1\nx: object = g\ndef main():\n    return x\n", 0),
    ("runtime_int", "xs = [None, 7, True, 2.5]\nn = 1\ndef main():\n    print(len(xs))\n"
     "    return xs[n]\n", 7, "4\n"),
    ("runtime_true", "xs = [None, 7, True, 2.5]\nn = 2\ndef main():\n    return xs[n]\n", 1),
    ("runtime_none", "xs = [None, 7, True, 2.5]\nn = 0\ndef main():\n    return xs[n]\n", 0),
]

EXIT_CASES = _cases(EXIT_CASES)
BOXED_ANSWERS = _cases(BOXED_ANSWERS)

# The Rust oracle's own signature inference and its two open bugs - the
# entry is the same on both planes, the function it calls is not. These
# answer the same at run time (or are refused by the oracle); every
# other case above must be the same bytes from siluc1 and silu-conv.
ORACLE_DIVERGENT = {
    # `return len(xs)`, `return n * 10 + 1`, `return int("42")`,
    # `return f(6)` for a typed callee: the oracle infers an int-returning
    # main (or an int parameter) where the Python planes keep the boxed ABI
    "boxed_len_of_module_list": "signature inference",
    "runtime_callee_answers_int": "signature inference",
    "runtime_callee_answers_str": "signature inference",
    "int_ternary": "signature inference",
    "int_of_str": "signature inference",
    "int_len_times_ten_plus_one": "signature inference",
    "annotated_int_typed_callee": "signature inference",
    "annotated_none_int": "the oracle keeps a `-> None` main on the boxed ABI",
    "annotated_enum": "the oracle answers 0 for an enum member",
    # a call of `main()` written in the program (MAIN_CALLED) is no
    # longer here: the oracle renames its call sites like the Python
    # plane and emits siluc1's bytes (test_wave9_names.py pins it)
    # outside the oracle's alphabet (it bails)
    "boxed_module_bool": "bails: auto decl type",
    "boxed_set_literal": "bails: a set literal",
    "boxed_function_value": "bails: a function as a value",
    "runtime_and_takes_right": "bails: i1 expr",
    "runtime_or_takes_right": "bails: i1 expr",
    "runtime_or_answers_true": "bails: i1 expr",
    "runtime_and_answers_false": "bails: i1 expr",
    "annotated_list": "bails: a list-returning function",
    "instance": "the oracle's module differs for an instance box",
    "boxed_function": "bails: a function as a value",
    "boxed_int_2_pow_40_plus_300": "bails: pow exponent",
    "boxed_set": "bails: a set literal",
}
# every case the oracle accepts AND emits like siluc1: pinned byte for byte
ORACLE_CASES = [c for c in EXIT_CASES + BOXED_ANSWERS if c[0] not in ORACLE_DIVERGENT]

# the modules the structural assertions read, one per type of answer
STRUCT_SOURCES = [
    ("boxed", FIB + "def main():\n    return fib(7)\n"),
    ("bool", "def main() -> bool:\n    return True\n"),
    ("int", "def main() -> int:\n    return 300\n"),
    ("float", "def main() -> float:\n    return 2.5\n"),
    ("str", 'def main() -> str:\n    return "x"\n'),
    ("plain", "xs = [1, 2, 3]\nprint(xs)\n"),
]

_PATH_PREFIX = re.compile(r"^Error building \S+: ")
_ERR_CLASS = re.compile(r"^[A-Za-z]+Error: ")
_LINE_SUFFIX = re.compile(r" \(line \d+\)$")


def _norm_refusal(message):
    """A refusal without its plane's wrapper (`Error building <path>: `
    on the Python plane, the `TypeError: ` of the twin's printer)."""
    return refusal_words(
        _ERR_CLASS.sub("", _PATH_PREFIX.sub("", (message or "").strip())).strip())


def _split_runtime_panic(out):
    """Silu stdout as (what was printed before the panic, the panic line
    without the source-line suffix)."""
    lines = out.splitlines(keepends=True)
    if not lines:
        return "", ""
    return "".join(lines[:-1]), _LINE_SUFFIX.sub("", lines[-1].strip())


def _oracle(src):
    """silu-conv's (rc, .ll text, last stderr line) for a source."""
    roa._ensure_rust_binaries()
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "prog.si")
        with open(path, "w", encoding="utf-8") as h:
            h.write(src)
        r = subprocess.run([roa.SILU_CONV, path], cwd=td, capture_output=True,
                           text=True, timeout=120)
    err = r.stderr.strip().splitlines()
    return r.returncode, r.stdout, err[-1] if err else ""


def _host_independent(text):
    """The target triple and datalayout lines come from the HOST (the
    snapshot was extracted on an arm64 mac; a linux CI host emits linux
    lines there - the normalisation of `diff_harness._canonical_ll`)."""
    out = []
    for line in text.split("\n"):
        if (line.startswith("target triple = ")
                or line.startswith("target datalayout = ")):
            out.append(line.split(" = ", 1)[0] + " = <host>")
        else:
            out.append(line)
    return "\n".join(out)


def _same_bytes(a, b):
    return _host_independent(a).rstrip("\n") == _host_independent(b).rstrip("\n")


@pytest.fixture(scope="module")
def answers():
    """The interpreter and both compiled planes for every program that
    runs (the ASan programs included: their reference answers)."""
    sem._ensure_siluc1()
    jobs = {}
    for case in EXIT_CASES + BOXED_ANSWERS:
        jobs[case[0]] = case[1]
    for cid, src, _before, _text in PANIC_CASES:
        jobs[cid] = src
    for cid, src, _n in ARITY_CASES:
        jobs[cid] = src

    def run_one(item):
        cid, src = item
        return cid, {"interp": sem._interp(src),
                     "python": sem._build_and_run(src),
                     "selfhosted": sem._selfhosted_and_run(src)}

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        return dict(ex.map(run_one, jobs.items()))


def _expected(code, out):
    return code, out


# ---------------------------------------------------------------------------
# 2. Exit code and output: the interpreter, and both planes after it
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("cid,src,code,out", EXIT_CASES + BOXED_ANSWERS,
                         ids=[c[0] for c in EXIT_CASES + BOXED_ANSWERS])
def test_the_interpreter_answers_the_rule(answers, cid, src, code, out):
    """The reference plane still answers what the language rule says
    (a compiled plane compared against a moved reference proves
    nothing)."""
    assert answers[cid]["interp"] == _expected(code, out), (
        f"{cid}: the interpreter answers {answers[cid]['interp']!r}, "
        f"the rule says {_expected(code, out)!r}")


@pytest.mark.parametrize("plane", PLANES)
@pytest.mark.parametrize("cid,src,code,out", EXIT_CASES + BOXED_ANSWERS,
                         ids=[c[0] for c in EXIT_CASES + BOXED_ANSWERS])
def test_exit_code_and_output_match_the_interpreter(answers, plane, cid, src,
                                                    code, out):
    assert answers[cid][plane] == _expected(code, out), (
        f"{cid} [{plane}]: {answers[cid][plane]!r} != interpreter "
        f"{answers[cid]['interp']!r}")


@pytest.mark.parametrize("plane", PLANES)
@pytest.mark.parametrize("cid,src,before,text", PANIC_CASES,
                         ids=[c[0] for c in PANIC_CASES])
def test_main_that_raises_never_answers_an_exit_code(answers, plane, cid, src,
                                                     before, text):
    """main raises: the process dies with the panic (exit 1), after the
    output before it - no stale value is read as an exit code."""
    rc, out = answers[cid][plane]
    assert rc is not None, f"{cid} [{plane}]: build error {out!r}"
    assert rc != 0 and out.startswith(before), f"{cid} [{plane}]: {rc} {out!r}"
    prefix, panic = _split_runtime_panic(out)
    assert (prefix, panic) == (before, text + panic[len(text):]), out
    assert panic.startswith(text), f"{cid} [{plane}]: {panic!r}"


# ---------------------------------------------------------------------------
# 3. main with parameters: refused by name, before anything runs
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("cid,src,n", ARITY_CASES, ids=[c[0] for c in ARITY_CASES])
def test_the_interpreter_calls_main_and_reports_the_missing_argument(answers, cid,
                                                                     src, n):
    """The interpreter runs the module (`before` is printed), calls
    main with no argument and reports the missing one: exit 1."""
    rc, out = answers[cid]["interp"]
    before = "before\n" if src.startswith("print(") else ""
    assert rc == 1 and out == before, (rc, out)


@pytest.mark.parametrize("plane", PLANES)
@pytest.mark.parametrize("cid,src,n", ARITY_CASES, ids=[c[0] for c in ARITY_CASES])
def test_a_main_with_parameters_is_refused_by_name(answers, plane, cid, src, n):
    """Both compile planes refuse the program before running any of it
    (the interpreter prints `before` and raises at run time)."""
    rc, message = answers[cid][plane]
    assert rc is None, (
        f"{cid} [{plane}]: expected a compile-time refusal, ran rc={rc} out={message!r}")
    assert _norm_refusal(message) == _arity_text(n), (
        f"{cid} [{plane}]: refusal {message!r}")


@pytest.mark.parametrize("cid,src,n", ARITY_CASES, ids=[c[0] for c in ARITY_CASES])
def test_the_oracle_refuses_a_main_with_parameters_with_the_same_words(cid, src, n):
    rc, ll, err = _oracle(src)
    assert rc == 3 and ll == "", (rc, ll[:200], err)
    assert err.endswith(_arity_text(n)), err


# ---------------------------------------------------------------------------
# 4. The Rust oracle: the same module as siluc1
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def oracle_modules():
    """{cid: (siluc1 .ll, silu-conv rc, silu-conv .ll, last stderr line)}."""
    sem._ensure_siluc1()
    roa._ensure_rust_binaries()

    def one(case):
        cid, src = case[0], case[1]
        a = subprocess.run([roa.SILUC1], input=src, capture_output=True,
                           text=True, cwd=REPO, timeout=120)
        return cid, (a.stdout, _oracle(src))

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        return dict(ex.map(one, EXIT_CASES + BOXED_ANSWERS))


@pytest.mark.parametrize("cid,src,code,out", ORACLE_CASES,
                         ids=[c[0] for c in ORACLE_CASES])
def test_the_oracle_emits_the_selfhosted_planes_bytes(oracle_modules, cid, src,
                                                      code, out):
    """Every entry form - boxed, bool, int, float, str - through the
    oracle and through siluc1: the same module, byte for byte (the ll
    gate's comparison, off the corpus)."""
    selfhosted, (rc, ll, err) = oracle_modules[cid]
    assert rc == 0, f"{cid}: silu-conv refused the program: {err}"
    assert _same_bytes(selfhosted, ll), (
        f"{cid}: silu-conv and siluc1 disagree\n" + _first_difference(selfhosted, ll))


def _first_difference(a, b):
    x, y = _host_independent(a).split("\n"), _host_independent(b).split("\n")
    for i, (p, q) in enumerate(zip(x, y)):
        if p != q:
            return f"line {i + 1}:\n  siluc1: {p}\n  oracle: {q}"
    return f"lengths {len(x)} vs {len(y)}"


@pytest.mark.parametrize("cid,reason", sorted(ORACLE_DIVERGENT.items()),
                         ids=sorted(ORACLE_DIVERGENT))
def test_the_list_of_oracle_divergences_only_shrinks(oracle_modules, cid, reason):
    """An entry whose program the oracle now answers with siluc1's bytes
    is stale - drop it (the list documents what is NOT pinned above)."""
    selfhosted, (rc, ll, _err) = oracle_modules[cid]
    assert not (rc == 0 and _same_bytes(selfhosted, ll)), (
        f"{cid} ({reason}): the oracle now emits siluc1's bytes - drop it "
        f"from ORACLE_DIVERGENT")


# ---------------------------------------------------------------------------
# 5. Real ASan on both planes: every box tag through pyobj_exit_code
# ---------------------------------------------------------------------------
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
             for cid, src, _code, _out in BOXED_ANSWERS]
    built = ap.build_cells(cells)
    yield built
    ap.discard(built)


@pytest.mark.parametrize("cid,src,code,out", BOXED_ANSWERS,
                         ids=[c[0] for c in BOXED_ANSWERS])
@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_every_box_tag_is_read_without_a_report(asan_built, answers, cid, src,
                                                code, out, plane):
    """A null box, int, bool, float, str, list, dict, set, tuple,
    instance and function boxes: the entry reads the tag word only of a
    non-null box and the payload only of an int or bool box - nothing
    reads past a box of another kind."""
    _work, asan_bin, plain_bin = asan_built[(cid, plane)]
    assert "pyobj_exit_code" in ap.reached(plane, src.encode("utf-8")), (
        f"{cid} [{plane}]: the module's entry does not reach pyobj_exit_code")
    result, plain = ap.verdict(asan_bin, plain_bin, b"")
    assert result.kind is None, (
        f"{cid} [{plane}]: ASan reported {result.summary}\n{result.stderr[-3000:]}")
    assert (result.returncode, result.stdout) == plain, (
        f"{cid} [{plane}]: ASan {(result.returncode, result.stdout)!r} != plain {plain!r}")
    assert (result.returncode, result.stdout.decode()) == _expected(code, out), (
        f"{cid} [{plane}]: {(result.returncode, result.stdout)!r} != {_expected(code, out)!r}")


# ---------------------------------------------------------------------------
# 6. Structure of the emitted code
# ---------------------------------------------------------------------------
def _function_text(ll, name):
    """(the define line, the body) of `define ... @"name"(...)`."""
    m = re.search(r'^(define [^\n]*@"%s"\([^\n]*)\n\{\n(.*?)\n\}\n'
                  % re.escape(name), ll, re.S | re.M)
    assert m, f"function {name} is not emitted"
    return m.group(1), m.group(2)


_LABEL = re.compile(r"^[A-Za-z$._0-9-]+:$")


def _blocks(body):
    """{label: [stripped instruction lines]} of a function body, in
    textual order."""
    out = {"entry": []}
    last = out["entry"]
    for raw in body.split("\n"):
        line = raw.strip()
        if not line:
            continue
        if _LABEL.match(line):
            last = out.setdefault(line[:-1], [])
        else:
            last.append(line)
    if not out["entry"]:
        del out["entry"]
    return out


_SSA = r'%("\.\d+")'


@pytest.fixture(scope="module")
def modules():
    """{name: {plane: module text}} for the structural sources."""
    return {name: {plane: ap.plane_ll(plane, src.encode("utf-8"))
                   for plane in ap.PLANE_NAMES}
            for name, src in STRUCT_SOURCES}


def _entry_tail(ll):
    """(register, type, [the instruction lines after it]) of the entry
    point's call of `__silu_user_main`."""
    _sig, body = _function_text(ll, "main")
    lines = [ln for lines in _blocks(body).values() for ln in lines]
    at = max(i for i, ln in enumerate(lines)
             if "= call " in ln and '@"__silu_user_main"()' in ln)
    m = re.match(r'%"(\.\d+)" = call (.+) @"__silu_user_main"\(\)$', lines[at])
    assert m, lines[at]
    return m.group(1), m.group(2), lines[at + 1:]


def _num(reg):
    """The number of an anonymous register: 4 for its `.4`."""
    return int(reg[1:])


def _one_register_apart(test, line, reg):
    """`test` is the right-hand side of `line` with a `%"(.N)"` group
    for the operand. It must use `reg` (main's answer) and define the
    register right after it - the slot after main's call, which the
    Rust oracle mirrors slot by slot. Returns the register as the .ll
    spells it."""
    m = re.match(r'%"(\.\d+)" = ' + test, line)
    assert m, line
    assert m.group(2) == reg, line
    assert _num(m.group(1)) == _num(reg) + 1, line
    return '%"' + m.group(1) + '"'


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_a_boxed_answer_goes_through_pyobj_exit_code(modules, plane):
    reg, rty, tail = _entry_tail(modules["boxed"][plane])
    assert rty == "{i32, i8*}*"
    assert len(tail) == 2, tail
    code = _one_register_apart(
        r'call i32 @"pyobj_exit_code"\(\{i32, i8\*\}\* %"(\.\d+)"\)', tail[0], reg)
    assert tail[1] == "ret i32 " + code, tail


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_a_bool_answer_is_zero_extended(modules, plane):
    reg, rty, tail = _entry_tail(modules["bool"][plane])
    assert rty == "i1"
    assert len(tail) == 2, tail
    code = _one_register_apart(r'zext i1 %"(\.\d+)" to i32', tail[0], reg)
    assert tail[1] == "ret i32 " + code, tail


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_an_int_answer_keeps_its_trunc(modules, plane):
    """The path the entry always had, to the instruction: an int-returning
    main's module did not change with this work."""
    reg, rty, tail = _entry_tail(modules["int"][plane])
    assert rty == "i64"
    assert len(tail) == 2, tail
    code = _one_register_apart(r'trunc i64 %"(\.\d+)" to i32', tail[0], reg)
    assert tail[1] == "ret i32 " + code, tail


@pytest.mark.parametrize("name,call_type", [("float", "double"), ("str", "i8*")])
@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_every_other_answer_is_zero(modules, plane, name, call_type):
    _reg, rty, tail = _entry_tail(modules[name][plane])
    assert rty == call_type
    assert tail == ["ret i32 0"], tail


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_a_module_without_main_calls_nothing(modules, plane):
    _sig, body = _function_text(modules["plain"][plane], "main")
    assert '@"__silu_user_main"' not in body and "pyobj_exit_code" not in body
    assert body.rstrip().endswith("ret i32 0")


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def _ops(line):
    """The right-hand side of an instruction that defines a register
    (`ret i32 0` stays as it is)."""
    return line.split(" = ", 1)[1] if line.startswith('%"') else line


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_pyobj_exit_code_reads_a_payload_only_for_a_number_box(modules, plane):
    """The null test is the first instruction and comes before the tag
    word is read; the payload (field 1) is read in one block only, the
    one the tag test `0 or 3` branches to; every other path answers 0."""
    _sig, body = _function_text(modules["plain"][plane], "pyobj_exit_code")
    blocks = {label: [_ops(ln) for ln in lines]
              for label, lines in _blocks(body).items()}
    assert list(blocks) == ["entry", "exit_code_have", "exit_code_number",
                            "exit_code_zero"], list(blocks)
    entry = blocks["entry"]
    assert len(entry) == 2 and entry[0] == 'icmp ne {i32, i8*}* %".1", null', entry
    assert re.fullmatch(r'br i1 %"\.\d+", label %"exit_code_have", '
                        r'label %"exit_code_zero"', entry[1]), entry
    have = blocks["exit_code_have"]
    assert [ln.split(" ", 1)[0] for ln in have] == [
        "getelementptr", "load", "icmp", "icmp", "or", "br"], have
    assert have[0].endswith(', {i32, i8*}* %".1", i32 0, i32 0'), have
    assert re.fullmatch(r'load i32, i32\* %"\.\d+"', have[1]), have
    assert [ln[-1] for ln in have[2:4]] == ["0", "3"], have
    assert re.fullmatch(r'or i1 %"\.\d+", %"\.\d+"', have[4]), have
    assert have[5].endswith('label %"exit_code_number", label %"exit_code_zero"'), have
    number = blocks["exit_code_number"]
    assert [ln.split(" ", 1)[0] for ln in number] == [
        "getelementptr", "load", "bitcast", "load", "trunc", "ret"], number
    assert number[0].endswith(', {i32, i8*}* %".1", i32 0, i32 1'), number
    assert re.fullmatch(r'load i8\*, i8\*\* %"\.\d+"', number[1]), number
    assert re.fullmatch(r'bitcast i8\* %"\.\d+" to i64\*', number[2]), number
    assert re.fullmatch(r'load i64, i64\* %"\.\d+"', number[3]), number
    assert re.fullmatch(r'trunc i64 %"\.\d+" to i32', number[4]), number
    assert re.fullmatch(r'ret i32 %"\.\d+"', number[5]), number
    # field 1 (the payload) is addressed in the number block only
    for label, lines in blocks.items():
        if label != "exit_code_number":
            assert not [ln for ln in lines if ln.endswith("i32 0, i32 1")], label
    assert blocks["exit_code_zero"] == ["ret i32 0"]


def test_both_planes_emit_the_same_bytes():
    for _name, src in STRUCT_SOURCES:
        a = ap.plane_ll("conv", src.encode("utf-8"))
        b = ap.plane_ll("pyll", src.encode("utf-8"))
        assert _same_bytes(a, b), _name


@pytest.fixture(scope="module")
def snapshot():
    with open(os.path.join(REPO, "reference", "rust", "const_prefix.ll"),
              encoding="utf-8") as h:
        return h.read()


def test_the_new_runtime_function_lives_in_the_prefix_before_pyobj_pow(snapshot):
    """pyobj_pow is the LAST function of the const prefix (a global
    first created after it falls outside the snapshot the Rust oracle
    emits), so pyobj_exit_code has to come before it."""
    defines = [(m.start(), m.group(1))
               for m in re.finditer(r'^define [^\n]*?"([^"]+)"\(', snapshot, re.M)]
    names = [n for _at, n in defines]
    assert names[-1] == "pyobj_pow", names[-1]
    assert names.count("pyobj_exit_code") == 1, names
    assert names.index("pyobj_exit_code") < names.index("pyobj_pow")


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_a_plain_module_starts_with_the_snapshot(modules, snapshot, plane):
    plain = _host_independent(modules["plain"][plane])
    norm = _host_independent(snapshot)
    assert plain.startswith(norm + "\n")
    assert plain[len(norm) + 1:].startswith("define "), plain[len(norm):len(norm) + 120]


# ---------------------------------------------------------------------------
# 7. A module variable named `main`, and a function name rebound
# ---------------------------------------------------------------------------
# A module variable's LLVM global is named after its source name, in the
# namespace the functions live in. `main = 5` (no `def main`) therefore
# took the entry point's own symbol: the Python plane refused with
# `Error building x.si: main`, siluc1 and the oracle built a module whose
# `@main` was data - the C startup code called it (SIGBUS, no output).
# The variable now takes a private name in the IR, `__silu_main_var`,
# the way a user `def main` takes `__silu_user_main` (_module_name_
# clashes, mirrored by the oracle's module_name_clashes): every read and
# every binding of the identifier, inside functions too, so a parameter,
# a local, a keyword or a field spelled the same way stays consistent.
# A function name that the module rebinds (`def f() ...` then `f = 5`)
# took the function's symbol - its definition vanished and `f()` jumped
# into the data. These planes bind a function name for the whole module
# (CPython: `f()` raises TypeError there), so that is refused by name.

# (id, source, exit code[, stdout]): the module binds `main` to a
# literal; the interpreter prints and exits 0, the entry calls nothing
MODULE_MAIN_CASES = _cases([
    ("int", "main = 5\nprint(main)\n", 0, "5\n"),
    ("list", "main = [1, 2]\nmain.append(3)\nprint(main)\n", 0, "[1, 2, 3]\n"),
    ("str", 'main = "hello"\nprint(main)\n', 0, "hello\n"),
    ("str_method", 'main = "hello"\nprint(main.upper(), main + "!")\n', 0,
     "HELLO hello!\n"),
    ("float", "main = 1.5\nprint(main)\n", 0, "1.5\n"),
    ("dict", 'main = {"a": 1, "b": [2, 3]}\nprint(main)\n', 0, "{'a': 1, 'b': [2, 3]}\n"),
    ("set", "main = {1, 2}\nmain.add(3)\nprint(main)\n", 0, "{1, 2, 3}\n"),
    ("negative", "main = -5\nprint(main)\n", 0, "-5\n"),
    ("augmented", "main = 5\nmain += 2\nprint(main)\n", 0, "7\n"),
    ("annotated", "main: int = 4\nprint(main + 1)\n", 0, "5\n"),
    ("annotated_without_a_value", "main: int\nmain = 3\nprint(main)\n", 0, "3\n"),
    ("chained_assignment", "main = other = 7\nprint(main, other)\n", 0, "7 7\n"),
    ("assigned_in_a_branch",
     "n = 3\nif n > 2:\n    main = 7\nelse:\n    main = 9\nprint(main)\n", 0, "7\n"),
    ("read_by_a_function",
     "main = 5\ndef f():\n    return main * 2\nprint(f())\n", 0, "10\n"),
    ("read_by_a_nested_function",
     "main = 2\ndef outer():\n    def inner():\n        return main * 10\n"
     "    return inner()\nprint(outer())\n", 0, "20\n"),
    ("function_local_of_the_same_name",
     "main = 5\ndef f():\n    main = 9\n    return main\ndef g():\n    return main\n"
     "print(f(), g(), main)\n", 0, "9 5 5\n"),
    ("method_reads_it",
     "main = 5\nclass C:\n    n: int\n\n    def get(self):\n"
     "        return self.n + main\nprint(C(1).get())\n", 0, "6\n"),
    ("parameter_of_the_same_name",
     "main = 5\ndef f(main):\n    return main + 1\nprint(f(10), main)\n", 0, "11 5\n"),
    ("keyword_of_the_same_name",
     "main = 5\ndef g(main):\n    return main * 2\nprint(g(main=4), main)\n", 0, "8 5\n"),
    # a function's keyword names its parameter (renamed with it); a
    # constructor's keyword names a field, which keeps its name
    ("constructors_keyword_of_the_same_name",
     "class C:\n    main: int\nmain = 5\nc = C(main=7)\nprint(c.main, main)\n", 0, "7 5\n"),
    ("field_of_the_same_name",
     "class C:\n    main: int\nmain = 5\nc = C(7)\nprint(c.main, main)\n", 0, "7 5\n"),
    ("method_of_the_same_name",
     "class C:\n    n: int\n\n    def main(self):\n        return self.n\nmain = 5\n"
     "c = C(7)\nprint(c.main(), main)\n", 0, "7 5\n"),
    ("read_in_a_comprehension",
     "main = 5\nxs = [main + i for i in range(3)]\nprint(xs)\n", 0, "[5, 6, 7]\n"),
    ("its_name_in_a_string",
     'main = {"k": 1}\nprint(main["k"], "main", len(main))\n', 0, "1 main 1\n"),
])

# (id, source, the interpreter's (exit code, stdout)): a binding of the
# module variable `main` these planes cannot rename safely. The
# interpreter calls whatever the name `main` holds at the end and these
# planes only call a `def main`: `main = g` would leave them exiting 0
# where the interpreter exits with g's answer. So `main` may be
# assigned a literal and augmented - every other binding is refused.
MODULE_MAIN_REFUSED = _cases([
    ("main_from_a_function", "def g():\n    return 3\nmain = g\n", 3, ""),
    ("main_from_another_variable", "x = 5\nmain = x\nprint(main)\n", 0, "5\n"),
    ("main_from_a_call", "def g() -> int:\n    return 3\nmain = g()\n", 0, ""),
    ("main_as_a_for_target", "for main in [1, 2]:\n    print(main)\n", 0, "1\n2\n"),
    ("main_as_a_comprehension_target",
     "main = 1\nxs = [main for main in range(3)]\nprint(xs)\n", 0, "[0, 1, 2]\n"),
    ("main_in_a_tuple_unpack", "main, other = 1, 2\nprint(main, other)\n", 0, "1 2\n"),
])
_MODULE_MAIN_TEXT = (
    "the module variable 'main' can only be bound by a plain assignment of a "
    "literal here: the program entry owns the name main, and a value that may "
    "be a function would be called by the interpreter")

# (id, source, the function): a module-level binding of a function name
REBIND_CASES = [
    ("rebind_after_the_definition", "def f() -> int:\n    return 1\nf = 5\nprint(f())\n", "f"),
    ("rebind_before_the_definition", "f = 5\ndef f() -> int:\n    return 1\nprint(f())\n", "f"),
    ("rebind_read_without_a_call", "def f() -> int:\n    return 1\nf = 5\nprint(f)\n", "f"),
    ("rebind_augmented", "def f() -> int:\n    return 1\nf += 1\n", "f"),
    ("rebind_annotated", "def f() -> int:\n    return 1\nf: int = 5\n", "f"),
    ("rebind_for_target", "def f() -> int:\n    return 1\nfor f in [1, 2]:\n    print(f)\n",
     "f"),
    ("rebind_tuple_unpack", "def f() -> int:\n    return 1\nf, g = 1, 2\n", "f"),
    ("rebind_the_entry_itself", "def main():\n    return 3\nmain = 5\nprint(main)\n", "main"),
    # (`def f` inside a module-level if, then `f = 5` in the else: the
    # front ends refuse the def first - tests/test_wave9_names.py)
]

# (id, source, exit code, stdout): names that are no function symbol -
# nothing is refused for them, both planes answer like the interpreter.
# A method is registered under its mangled name (`C__get`), so a module
# variable may share a method's name; a function's own local is no
# module binding
NOT_A_REBIND = _cases([
    ("function_name_rebound_inside_a_function_only",
     "def f() -> int:\n    return 1\ndef g():\n    f = 5\n    return f\nprint(g(), f())\n",
     0, "5 1\n"),
    ("module_variable_named_like_a_method",
     "class C:\n    def get(self) -> int:\n        return 1\nget = 5\nprint(get, C().get())\n",
     0, "5 1\n"),
])

# the module-variable-main programs the oracle emits like siluc1 (its
# own gaps keep the others: a set literal, a chained assignment, a
# keyword argument, an annotation without a value, a str method on a
# dynamic name, a method reading a module variable, the parameter it
# keeps on the boxed ABI)
ORACLE_MODULE_MAIN = (
    "int", "list", "str", "float", "dict", "negative", "augmented", "annotated",
    "assigned_in_a_branch", "read_by_a_function", "read_by_a_nested_function",
    "function_local_of_the_same_name", "field_of_the_same_name",
    "method_of_the_same_name", "read_in_a_comprehension", "its_name_in_a_string")


# (id, source): the program calls main() itself. The entry calls it once
# more, so it runs twice - both planes answer like the interpreter. The
# oracle renames the call sites the same way (it used to emit a call of
# the entry point itself, and the binary died with SIGSEGV) and emits
# siluc1's bytes.
MAIN_CALLED = _cases([
    ("called_at_module_level", 'def main():\n    print("hi")\nmain()\n', 0, "hi\nhi\n"),
    ("called_for_its_answer", "def main() -> int:\n    return 3\nmain()\n", 3, ""),
    ("called_inside_a_function",
     "def main() -> int:\n    return 1\n\ndef f() -> int:\n    return main()\nprint(f())\n",
     1, "1\n"),
])


def _rebind_text(name):
    return f"a function name cannot be rebound by an assignment: '{name}'"


@pytest.fixture(scope="module")
def name_answers():
    """The interpreter and both compiled planes for the programs of
    this section, and the oracle's (rc, .ll, last stderr line)."""
    sem._ensure_siluc1()
    tables = (MODULE_MAIN_CASES, MODULE_MAIN_REFUSED, REBIND_CASES, NOT_A_REBIND,
              MAIN_CALLED)
    ids = [c[0] for table in tables for c in table]
    assert len(set(ids)) == len(ids), "a case id names two programs"
    jobs = {c[0]: c[1] for table in tables for c in table}

    def run_one(item):
        cid, src = item
        return cid, {"interp": sem._interp(src),
                     "python": sem._build_and_run(src),
                     "selfhosted": sem._selfhosted_and_run(src),
                     "oracle": _oracle(src)}

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        return dict(ex.map(run_one, jobs.items()))


@pytest.mark.parametrize("cid,src,code,out", MODULE_MAIN_CASES,
                         ids=[c[0] for c in MODULE_MAIN_CASES])
def test_the_interpreter_prints_a_module_variable_main(name_answers, cid, src,
                                                       code, out):
    assert name_answers[cid]["interp"] == (code, out), name_answers[cid]["interp"]


@pytest.mark.parametrize("plane", PLANES)
@pytest.mark.parametrize("cid,src,code,out", MODULE_MAIN_CASES,
                         ids=[c[0] for c in MODULE_MAIN_CASES])
def test_a_module_variable_named_main_is_a_variable(name_answers, plane, cid, src,
                                                    code, out):
    """`main = 5`, `main = [1, 2]`, `main = "hello"`, `main = 1.5` and
    the rest: the value is printed, the process exits 0, nothing is
    called - where siluc1's binary used to die with SIGBUS."""
    assert name_answers[cid][plane] == (code, out), (
        f"{cid} [{plane}]: {name_answers[cid][plane]!r} != interpreter "
        f"{name_answers[cid]['interp']!r}")


@pytest.mark.parametrize("cid,src,code,out", MODULE_MAIN_REFUSED,
                         ids=[c[0] for c in MODULE_MAIN_REFUSED])
def test_the_interpreter_runs_the_refused_module_main_forms(name_answers, cid, src,
                                                            code, out):
    """Legal programs, refused loudly by the compiled planes - never a
    value, never a crash. `main = g` is the shape the refusal is for:
    the interpreter calls g through main and exits 3."""
    assert name_answers[cid]["interp"] == (code, out), name_answers[cid]["interp"]


@pytest.mark.parametrize("plane", PLANES)
@pytest.mark.parametrize("cid,src,code,out", MODULE_MAIN_REFUSED,
                         ids=[c[0] for c in MODULE_MAIN_REFUSED])
def test_a_module_variable_main_that_may_hold_a_function_is_refused(name_answers,
                                                                    plane, cid,
                                                                    src, code, out):
    rc, message = name_answers[cid][plane]
    assert rc is None, (
        f"{cid} [{plane}]: expected a compile-time refusal, ran rc={rc} out={message!r}")
    assert _norm_refusal(message) == _MODULE_MAIN_TEXT, f"{cid} [{plane}]: {message!r}"


@pytest.mark.parametrize("cid,src,code,out", MODULE_MAIN_REFUSED,
                         ids=[c[0] for c in MODULE_MAIN_REFUSED])
def test_the_oracle_refuses_the_same_module_main_forms(name_answers, cid, src, code,
                                                       out):
    rc, ll, err = name_answers[cid]["oracle"]
    assert rc == 3 and ll == "", (rc, ll[:200], err)
    assert err.endswith(_MODULE_MAIN_TEXT), err


@pytest.mark.parametrize("cid,src,name", REBIND_CASES, ids=[c[0] for c in REBIND_CASES])
def test_a_rebound_function_name_is_refused_by_name(name_answers, cid, src, name):
    """Both compile planes refuse the program before running any of it;
    the interpreter runs it (CPython: `TypeError: 'int' object is not
    callable` at the call, or the value at a read). Where siluc1's
    binary used to die with SIGBUS."""
    for plane in PLANES:
        rc, message = name_answers[cid][plane]
        assert rc is None, (
            f"{cid} [{plane}]: expected a compile-time refusal, ran rc={rc} "
            f"out={message!r}")
        assert _norm_refusal(message) == _rebind_text(name), (
            f"{cid} [{plane}]: {message!r}")
    rc, ll, err = name_answers[cid]["oracle"]
    assert rc == 3 and ll == "", (cid, rc, ll[:200], err)
    assert err.endswith(_rebind_text(name)), err


@pytest.mark.parametrize("plane", PLANES)
@pytest.mark.parametrize("cid,src,code,out", NOT_A_REBIND,
                         ids=[c[0] for c in NOT_A_REBIND])
def test_a_name_that_is_no_function_symbol_is_not_refused(name_answers, plane, cid,
                                                          src, code, out):
    rc, out_got = name_answers[cid][plane]
    assert (rc, out_got) == (code, out), f"{cid} [{plane}]: {(rc, out_got)!r}"


@pytest.mark.parametrize("cid,src,code,out", MAIN_CALLED,
                         ids=[c[0] for c in MAIN_CALLED])
def test_a_main_the_program_calls_runs_once_more(name_answers, cid, src, code, out):
    assert name_answers[cid]["interp"] == (code, out), name_answers[cid]["interp"]
    for plane in PLANES:
        assert name_answers[cid][plane] == (code, out), (
            f"{cid} [{plane}]: {name_answers[cid][plane]!r} != interpreter "
            f"{name_answers[cid]['interp']!r}")


@pytest.mark.parametrize("cid", [c[0] for c in MAIN_CALLED])
def test_the_oracle_emits_the_selfhosted_planes_bytes_for_a_main_the_program_calls(
        name_answers, cid):
    """The oracle renames the program's own `main()` calls to
    `__silu_user_main` like the Python plane (also one written inside a
    function, also after the def), and generates the user main last
    like the Python plane does. It used to refuse these programs: its
    `call @"main"` was a call of the C entry itself."""
    src = dict((c[0], c[1]) for c in MAIN_CALLED)[cid]
    selfhosted = ap.plane_ll("conv", src.encode("utf-8"))
    rc, ll, err = name_answers[cid]["oracle"]
    assert rc == 0, f"{cid}: silu-conv refused the program: {err}"
    assert _same_bytes(selfhosted, ll), (
        f"{cid}: silu-conv and siluc1 disagree\n" + _first_difference(selfhosted, ll))


@pytest.mark.parametrize("cid", ORACLE_MODULE_MAIN)
def test_the_oracle_emits_the_selfhosted_planes_bytes_for_a_module_variable_main(
        name_answers, cid):
    src = dict((c[0], c[1]) for c in MODULE_MAIN_CASES)[cid]
    selfhosted = ap.plane_ll("conv", src.encode("utf-8"))
    rc, ll, err = name_answers[cid]["oracle"]
    assert rc == 0, f"{cid}: silu-conv refused the program: {err}"
    assert _same_bytes(selfhosted, ll), (
        f"{cid}: silu-conv and siluc1 disagree\n" + _first_difference(selfhosted, ll))


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_the_module_variable_main_takes_a_private_symbol(plane):
    """The entry point keeps `main`; the variable's global is
    `__silu_main_var`, read and written under that name."""
    ll = ap.plane_ll(plane, b"main = 5\nprint(main)\n")
    assert 'define i32 @"main"()\n' in ll
    # the module's globals close the file: no newline after the last one
    assert re.search(r'^@"__silu_main_var" = global i64 0$', ll, re.M), ll[-200:]
    assert ll.rstrip("\n").endswith('@"__silu_main_var" = global i64 0')
    assert '@"main" = ' not in ll
    assert ll.count('@"__silu_main_var"') == 3, ll.count('@"__silu_main_var"')


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_a_program_without_the_name_main_is_not_renamed(plane):
    """The rename touches a module that binds `main` and declares no
    `def main` only: every other module has the bytes it always had."""
    ll = ap.plane_ll(plane, b"x = 5\nprint(x)\n")
    assert "__silu_main_var" not in ll and '@"main"()' in ll
