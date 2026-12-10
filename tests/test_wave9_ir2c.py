"""Wave 9: the Silu-written C backend (selfhost/ir2c.si) on the shapes
that still answered wrongly, emitted a C file clang rejects, or crashed.

Every program is run on a reference first and that run is the only
source of the expected answer:

* CPython - `test_wave9_matches_cpython`:
  - a code point outside the BMP is ONE character (len, indexing, ord,
    chr): it came out as six bytes and a surrogate;
  - chr() / ord() check their argument (chr(-1) answered a byte);
  - abs(-0.0) is 0.0 (it kept the sign);
  - a list is one object: a typed list handed out as a dynamic value is
    the caller's list (`a = [inner]; a[0].append(2)` changed a copy), a
    list literal element / an append argument / a function's result is
    never copied;
  - a None that does work (`r = xs.append(2)`) still runs - the whole
    call used to be dropped;
  - a dict loop stops when a key is inserted or deleted under it (pop +
    insert ran on), and overwriting values under the loop visits every
    key (a table rebuilt at its growth threshold moved the slots the
    loop had written down: 9 of 16 keys were visited);
  - `raise SystemExit(x)` is CPython's exit protocol (a str used to be
    cast to int: the status was the low byte of its pointer);
  - find / rfind / index with a start past the end or past the end
    argument: nothing is found there;
  - tuple.count / tuple.index; tuple.pop is an AttributeError (it
    answered (1,) and exit 0);
  - a callee whose NAME is a local value raises TypeError at run time.
* the reference interpreter - `test_wave9_entry_matches_interpret` and
  `test_wave9_records_match_interpret`: the entry convention (`main()`'s
  value is the exit status when it is an int, also for a dynamic value)
  and the record classes, whose implicit constructor is not Python;
  `test_wave9_class_named_like_a_c_identifier` compiles a record class
  under each of 29 identifiers of the generated C (`class Str:`,
  `class main:` were a redefinition).
* the compiled language's own rule - `test_wave9_integer_overflow_panic`:
  an int is 64 bits wide in every compiled plane and an overflow is an
  OverflowError (CPython and the interpreter go on with a big int), with
  the words of the .ll planes.
* refused by name before any C is written -
  `test_wave9_refuses_by_name`: a class, an enum, a function or a method
  defined twice, a `main()` with a parameter, a call of a value that is
  no function (`len = 5; len([1])`). These are CPython's own run-time
  errors or "the later definition wins" there; the backend has one C
  form per name and no exception object, so it refuses - it used to
  emit C clang rejects, or to call the builtin / the function of that
  name and answer.

`SILU_IR2C_SOURCE` builds another revision of the backend (a copy of
ir2c.si from before a fix) instead of the work tree's, to see these
shapes red there:

    python3 -m pytest tests/test_wave9_ir2c.py -q
    SILU_IR2C_SOURCE=/tmp/old-ir2c.si python3 -m pytest tests/test_wave9_ir2c.py -q
"""

import os
import re
import shutil
import subprocess
import sys
import textwrap

import pytest

from tests.test_ir2c_semantics import (
    IR2C,
    REPO,
    _assert_same,
    _build,
    _ir2c_verdict,
    _through_ir2c,
)


@pytest.fixture(scope="module")
def ir2c_bin(tmp_path_factory):
    if shutil.which("clang") is None:
        pytest.skip("clang not available")
    source = os.environ.get("SILU_IR2C_SOURCE", IR2C)
    return _build(source, str(tmp_path_factory.mktemp("wave9_ir2c") / "ir2c"))


def _run_cpython(si_path):
    return subprocess.run([sys.executable, str(si_path)], capture_output=True,
                          text=True, timeout=60)


def _run_interpret(si_path):
    return subprocess.run(
        [sys.executable, "-m", "silu", "interpret", str(si_path)],
        capture_output=True, text=True, timeout=120, cwd=REPO)


def P(program, pid):
    return pytest.param(textwrap.dedent(program), id=pid)



def R(entry, pid):
    """(program, what the reference does with it, ...) - the program dedented."""
    return pytest.param(textwrap.dedent(entry[0]), *entry[1:], id=pid)


# ------------------------------------------------------------ CPython
CPYTHON_PROGRAMS = [
    # ---- a code point outside the BMP is one character
    P('''\
    s = "\U0001F600"
    print(s, len(s), ord(s), s[0] == s)
    t = "a\U0001F600b"
    print(len(t), t[0], t[1] == s, t[2], len(t + t))
    print(chr(0x1F600) == s, len(chr(0x10FFFF)), ord("\U0010FFFF"))
    ''', "non_bmp_escapes"),
    P('''\
    s = "😀"
    print(s, len(s), s[0], ord(s), chr(128512))
    u = "\U0001F600\U0001F601"
    print(len(u), u[0] == s, u[1] == s, len(u + u))
    print("é😀中"[1], len("é😀中"))
    ''', "non_bmp_raw"),
    # ---- chr() and ord() check their argument
    P('''\
    print("before")
    print(chr(-1))
    ''', "chr_negative"),
    P('''\
    print("before")
    print(chr(1114112))
    ''', "chr_too_large"),
    P('''\
    print(ord("a"), "before")
    print(ord(""))
    ''', "ord_empty"),
    P('''\
    print("before")
    print(ord("ab"))
    ''', "ord_two"),
    # ---- abs(-0.0)
    P('''\
    print(abs(-0.0), abs(0.0), abs(-0), abs(-2.5), abs(-7))
    ''', "abs_negative_zero"),
    # ---- a list is one object
    P('''\
    inner = [1]
    a = [inner]
    a[0].append(2)
    print(a, inner)
    ''', "literal_element_is_not_copied"),
    P('''\
    def get() -> list:
        return data

    data = [1]
    x = get()
    x.append(2)
    print(data, x)
    ''', "returned_list_is_not_copied"),
    P('''\
    ys = ["a"]
    b = [ys]
    b[0].append("x")
    print(ys, b)
    ''', "append_argument_is_not_copied"),
    P('''\
    inner = [1]
    outer = []
    outer.append(inner)
    outer.append(inner)
    outer[0].append(2)
    print(outer, inner, outer[0] is outer[1])
    rows = [inner, inner]
    grid = [rows] * 2
    grid[0][0].append(9)
    print(grid, inner)
    t = (inner, inner)
    t[0].append(4)
    print(t, inner)
    sl = outer[:]
    sl[0].append(5)
    print(sl, outer, inner)
    ''', "aliases_share_one_list"),
    P('''\
    def get():
        return data

    data = [1]
    get().append(7)
    print(data)
    print(get()[0])
    get()[0] = 3
    print(data)
    ''', "call_result_is_the_module_list"),
    P('''\
    def g(xs):
        xs.append("x")
    ys = ["a"]
    g(ys)
    print(ys)
    ''', "unannotated_parameter_is_the_callers_list"),
    # a typed list read as a dynamic value is the same list
    P('''\
    xs = [1, 2]
    d: object = xs
    print(d)
    d.append(3)
    print(xs, d)
    ''', "typed_list_as_dynamic_value"),
    P('''\
    xs: list[int] = [1, 2, 3]
    d: object = xs
    d.append(3)
    print(xs, d, len(d), d[0], d == xs)
    d[0] = 9
    print(xs, d)
    for x in d:
        print(x, end=" ")
    print()
    d += [7]
    print(xs, d)
    print(d[:2], 2 in d, d.index(3), xs is xs)
    ''', "int_list_view"),
    P('''\
    ys: list[str] = ["a", "b"]
    d: object = ys
    d.append("c")
    print(ys, d)
    d[0] = "z"
    print(ys, d, d[1] + "!")
    for s in d:
        print(s)
    d[1] += "x"
    print(ys, d)
    ''', "str_list_view"),
    P('''\
    def total(ys: list[int]) -> int:
        s = 0
        for y in ys:
            s += y
        return s

    xs: list[int] = [1, 2, 3]
    d: object = xs
    print(total(d))
    def push(ys: list[int], n: int):
        ys.append(n)
    push(d, 9)
    print(xs, d)
    ''', "view_into_a_typed_list_parameter"),
    P('''\
    def g(xs, k):
        if k:
            xs.append(4)
        return len(xs)
    xs: list[int] = [1]
    print(g(xs, 0), g(xs, 1), xs)
    ''', "typed_list_into_an_unannotated_parameter"),
    P('''\
    xs = [1.5, 2.5]
    d: object = xs
    d.append(3.5)
    print(xs, d, d[0] + 1)
    bs = [True, False]
    e: object = bs
    e.append(True)
    print(bs, e)
    ''', "float_and_bool_list_views"),
    P('''\
    xs: list[int] = [1, 2]
    d: object = xs
    d2 = d
    d2.append(3)
    print(xs, d, d2, d == d2)
    e = d + [4]
    e.append(5)
    print(d, e, xs)
    f = d * 2
    f.append(6)
    print(d, f)
    ''', "view_aliases_and_derivations"),
    # a typed list that reaches a dynamic value through a function's
    # RESULT is the caller's list when the callee may answer one the
    # caller reaches another way (it used to be a copy whatever the callee did)
    P('''\
    def id(v: list[int]) -> list[int]:
        return v
    xs: list[int] = [1, 2]
    d: object = id(xs)
    d.append(3)
    print(xs, d)
    ''', "call_result_is_the_argument"),
    P('''\
    data: list[int] = [1]
    def get() -> list[int]:
        return data
    d: object = get()
    d.append(2)
    print(data, d)
    ''', "call_result_is_a_module_list"),
    P('''\
    xs: list[int] = [1, 2]
    def tail(v: list[int]) -> list[int]:
        return v
    def id2(v: list[int]) -> list[int]:
        return tail(v)
    d: object = id2(xs)
    d.append(3)
    print(xs, d)
    ''', "call_result_through_two_functions"),
    P('''\
    def choose(a: list[int], b: list[int], k: int) -> list[int]:
        if k:
            return a
        return b
    xs: list[int] = [1]
    ys: list[int] = [2]
    d: object = choose(xs, ys, 0)
    d.append(9)
    print(xs, ys, d)
    ''', "call_result_is_one_of_the_arguments"),
    # a function that builds its own list: a dynamic name takes the
    # result and other element kinds after it
    P('''\
    def make() -> list[int]:
        return [1, 2]
    xs = make()
    xs.append("s")
    print(xs)
    ''', "fresh_result_into_a_dynamic_name"),
    P('''\
    def make(n: int) -> list[int]:
        out: list[int] = []
        for i in range(n):
            out.append(i)
        return out
    xs = make(2)
    xs.append("s")
    print(xs)
    ''', "fresh_result_built_in_a_loop"),
    # ---- a None that does work still runs
    P('''\
    def f():
        print("in f")

    r = f()
    print(r)
    xs = [1]
    r = xs.append(2)
    print(r, xs)
    r = xs.clear()
    print(r, xs)
    ys = [3, 1]
    r = ys.reverse()
    print(r, ys)
    zs = []
    r = zs.extend([4, 5])
    print(r, zs)
    r = zs.insert(0, 9)
    print(r, zs)
    d = {"a": 1}
    r = d.clear()
    print(r, d)
    ''', "none_that_does_work"),
    P('''\
    xs = [1, 2]
    if xs.pop():
        print("t")
    if xs.clear():
        print("never")
    print(xs, not xs.append(3), xs)
    x = xs.append(4) and 1
    print(x, xs)
    y = 1 if x else xs.append(5)
    print(y, xs)
    print(str(xs.clear()), repr(xs.clear()), xs)
    ''', "none_in_conditions"),
    P('''\
    def f():
        return None

    print(f(), f() is None, str(f()), repr(f()))
    x = f()
    print(x)
    if f():
        print("never")
    print(1 if f() else 2)
    ''', "return_none"),
    P('''\
    def g(n):
        if n:
            return None
        return n

    print(g(1), g(0), g(1) is None)
    print(g(5))
    ''', "none_among_ints"),
    P('''\
    def f(xs):
        return xs.append(1)

    xs = []
    r = f(xs)
    print(r, xs)
    def h():
        return f([2])
    print(h())
    ''', "none_through_a_call"),
    P('''\
    def a(xs):
        return xs.append(1)

    def b(xs):
        return a(xs)

    def c(xs):
        return b(xs)

    xs = []
    r = c(xs)
    print(r, xs)
    y = b(xs)
    print(y, y is None)
    ''', "none_through_three_calls"),
    P('''\
    def f() -> object:
        return None

    print(f(), f() is None)
    ''', "none_as_object"),
    P('''\
    def f(c):
        if c:
            return None
        return 1

    print(f(1), f(0), f(1) is None)
    ''', "none_or_int"),
    # ---- a dict changed under its own loop
    P('''\
    d = {"a": 1, "b": 2}
    for k in d:
        d.pop(k)
        d[k + k] = 1
    print(len(d))
    ''', "dict_pop_and_insert_under_loop"),
    P('''\
    d = {1: "a", 2: "b", 3: "c"}
    for k, v in d.items():
        print(k, v)
        d.pop(k)
        d[k + k] = 1
    print(len(d))
    ''', "dict_items_pop_and_insert_under_loop"),
    P('''\
    d = {"a": 1, "b": 2, "c": 3}
    for k in d.keys():
        print(k)
        d.setdefault(k + "!", 5)
    print(len(d))
    ''', "dict_setdefault_under_loop"),
    P('''\
    d = {1: "a"}
    for k in d:
        d.pop(k)
    print(len(d), "done")
    ''', "dict_pop_in_the_last_body"),
    P('''\
    d = {"a": 1, "b": 2, "c": 3}
    for k in d:
        print(k)
        d.pop("zzz", 0)
    print(len(d))
    ''', "dict_pop_a_missing_key_under_loop"),
    P('''\
    d = {0: 0}
    for i in range(1, 16):
        d[i] = i
    n = 0
    for k in d:
        d[k] = k * 10
        n = n + 1
    print(len(d), d[0], d[15], n)
    ''', "dict_overwrite_under_loop_16_keys"),
    P('''\
    d = {"k0": 0}
    for i in range(1, 32):
        d["k" + str(i)] = i
    n = 0
    for k in d:
        d[k] = d[k] * 10
        n = n + 1
    print(len(d), d["k0"], d["k31"], n)
    ''', "dict_overwrite_under_loop_32_keys"),
    P('''\
    d = {0: 0}
    for i in range(1, 64):
        d[i] = i
    for i in range(0, 40):
        d.pop(i)
    n = 0
    for k in d:
        d[k] = k * 10
        n = n + 1
    print(len(d), d[40], d[63], n)
    ''', "dict_overwrite_under_loop_after_pops"),
    # ---- raise SystemExit(x): CPython's exit protocol
    P('''\
    print("start")
    raise SystemExit
    ''', "system_exit_bare"),
    P('''\
    print("start")
    raise SystemExit()
    ''', "system_exit_no_arguments"),
    P('''\
    print("start")
    raise SystemExit(None)
    ''', "system_exit_none"),
    P('''\
    print("start")
    raise SystemExit("bye")
    ''', "system_exit_str"),
    P('''\
    print("start")
    raise SystemExit(3.5)
    ''', "system_exit_float"),
    P('''\
    raise SystemExit(True)
    ''', "system_exit_true"),
    P('''\
    raise SystemExit(False)
    ''', "system_exit_false"),
    P('''\
    raise SystemExit(2, "msg")
    ''', "system_exit_two_arguments"),
    P('''\
    raise SystemExit(256)
    ''', "system_exit_256"),
    P('''\
    raise SystemExit(-1)
    ''', "system_exit_negative"),
    P('''\
    raise SystemExit(258)
    ''', "system_exit_258"),
    P('''\
    raise SystemExit([1, 2])
    ''', "system_exit_list"),
    P('''\
    def f():
        print("in f")
        raise SystemExit("x")
    print("start")
    f()
    print("unreachable")
    ''', "system_exit_in_a_function"),
    P('''\
    raise SystemExit("")
    ''', "system_exit_empty_str"),
    P('''\
    m = "a" + "b"
    raise SystemExit(m)
    ''', "system_exit_str_variable"),
    P('''\
    def id(x):
        return x
    raise SystemExit(id("m"))
    ''', "system_exit_dynamic_str"),
    P('''\
    def id(x):
        return x
    raise SystemExit(id(5))
    ''', "system_exit_dynamic_int"),
    P('''\
    print("start")
    raise SystemExit("with\\nnewline")
    ''', "system_exit_str_with_newline"),
    P('''\
    d = {"a": 1}
    raise SystemExit(d)
    ''', "system_exit_dict"),
    P('''\
    raise SystemExit(0)
    ''', "system_exit_zero"),
    # ---- find / rfind / index: a start past the end finds nothing
    P('''\
    s = "hello"
    print(s.find("", 6), s.find("", 3, 1), s.rfind("", 10, 5))
    ''', "str_range_start_past_end"),
    P('''\
    s = "hello"
    print(s.rfind("", 6), s.rfind("", 5), s.rfind("", 0, 100), s.rfind("", -100, -3))
    ''', "str_rfind_empty_needle"),
    P('''\
    s = ""
    print(s.find("", 1), s.rfind("", 1), s.find("", 0, 5))
    ''', "str_range_on_the_empty_str"),
    # ---- tuple methods
    P('''\
    t = (1, 2)
    print(t.index(2), t.count(1))
    ''', "tuple_index_count"),
    P('''\
    t = (1, 2, True, 2)
    print(t.index(2), t.count(1), t.count(2), t.count(9), t.index(True))
    xs = [1, True, 2]
    print(xs.count(1), xs.index(True))
    ''', "count_and_index_equality"),
    P('''\
    t = (1, 2)
    t.pop()
    print(t)
    ''', "tuple_pop"),
    P('''\
    t = (1, 2)
    print(t + (3,), t * 2, len(t), t[1])
    ''', "tuple_operators"),
    # ---- a sequence held in a dynamic value: negative indices, and
    # count / index of a str
    P('''\
    def get() -> object:
        return "hello"
    d = get()
    print(d.count("l"), d.count("z"), d.index("l"), d.count(""))
    t = (1, "a", 3.0)
    print(t, len(t), t[1], t[-1], t[0:2], t[::-1])
    xs = [1, 2, 3]
    d2: object = xs
    print(d2[-1], d2[-3], d2[0])
    ys = [1, 2]
    print(ys[-1], ys[-2])
    ''', "dynamic_sequence_negative_index"),
    P('''\
    t = (1, 2)
    print(t[-3])
    ''', "dynamic_tuple_index_out_of_range"),
    P('''\
    xs = [1]
    d: object = xs
    print(d[-5])
    ''', "dynamic_list_index_out_of_range"),
    P('''\
    def get() -> object:
        return "hello"
    d = get()
    print(d.index("z"))
    ''', "dynamic_str_index_missing"),
    P('''\
    def get() -> object:
        return "hello"
    d = get()
    print(d.count(1))
    ''', "dynamic_str_count_of_an_int"),
    # ---- the callee's name is looked up lexically: a runtime TypeError
    P('''\
    def g(n: list) -> int:
        return n(1)
    print("before")
    print(g([1]))
    ''', "call_a_list_value"),
]


@pytest.mark.parametrize("program", CPYTHON_PROGRAMS)
def test_wave9_matches_cpython(ir2c_bin, program, tmp_path):
    si = tmp_path / "p.si"
    si.write_text(program, encoding="utf-8")
    ref = _run_cpython(si)
    _assert_same(_through_ir2c(ir2c_bin, si, tmp_path), ref)


RANGE_IDX = [-100, -6, -3, -1, 0, 1, 2, 3, 5, 6, 7, 100]


def _range_differential():
    """find / rfind / index / startswith / endswith on eight strings and
    eleven needles for every (start,) and (start, end) pair of RANGE_IDX
    (about 76,000 calls): the text of every answer goes into one rolling
    hash. The same text is what CPython computes."""
    lines = [
        "def show(s: str, sub: str) -> int:",
        "    out: str = \"\"",
        "    for a in %r:" % RANGE_IDX,
        "        out = out + str(s.find(sub, a)) + \",\" + str(s.rfind(sub, a)) + \",\" + str(s.startswith(sub, a)) + \",\" + str(s.endswith(sub, a)) + \";\"",
        "        if s.find(sub, a) >= 0:",
        "            out = out + str(s.index(sub, a)) + \"!\"",
        "    for a in %r:" % RANGE_IDX,
        "        for b in %r:" % RANGE_IDX,
        "            out = out + str(s.find(sub, a, b)) + \",\" + str(s.rfind(sub, a, b)) + \",\" + str(s.startswith(sub, a, b)) + \",\" + str(s.endswith(sub, a, b)) + \";\"",
        "            if s.find(sub, a, b) >= 0:",
        "                out = out + str(s.index(sub, a, b)) + \"!\"",
        "    h: int = 0",
        "    for ch in out:",
        "        h = (h * 131 + ord(ch)) % 1000000007",
        "    return h",
        "n = 0",
    ]
    for s in ["hello", "", "aé", "héllo wörld", "日本語x", "ab", "x", "\U0001F600z"]:
        for needle in ["", "l", "o", "é", "x", "hello", "日", "zz", "a", "z", "\U0001F600"]:
            lines.append("n = n + show(%r, %r)" % (s, needle))
    lines.append("print(n)")
    return "\n".join(lines) + "\n"


def test_wave9_str_ranges_match_cpython(ir2c_bin, tmp_path):
    si = tmp_path / "p.si"
    si.write_text(_range_differential(), encoding="utf-8")
    ref = _run_cpython(si)
    assert ref.returncode == 0, ref.stderr
    run = _through_ir2c(ir2c_bin, si, tmp_path)
    assert (run[0], run[1]) == (ref.returncode, ref.stdout), (run, ref.stdout)


# ------------------------------------------------------ the interpreter
ENTRY_PROGRAMS = [
    P('''\
    def main():
        return None
    ''', "returns_none"),
    P('''\
    def main() -> object:
        return 7
    ''', "object_7"),
    P('''\
    def main() -> object:
        return True
    ''', "object_true"),
    P('''\
    def main() -> object:
        return False
    ''', "object_false"),
    P('''\
    def main() -> object:
        return 2.5
    ''', "object_float"),
    P('''\
    def main() -> object:
        return "s"
    ''', "object_str"),
    P('''\
    def main() -> object:
        return None
    ''', "object_none"),
    P('''\
    def main() -> object:
        return [1, 2]
    ''', "object_list"),
    P('''\
    def main() -> object:
        return (1, 2)
    ''', "object_tuple"),
    P('''\
    def main() -> object:
        return 300
    ''', "object_300"),
    P('''\
    def main() -> object:
        return -1
    ''', "object_negative"),
    P('''\
    def f(n: int) -> object:
        if n > 0:
            return n
        return None
    def main() -> object:
        return f(9)
    ''', "object_through_a_call"),
    P('''\
    def main() -> object:
        print("hi")
    ''', "object_falls_off_the_end"),
    P('''\
    def main() -> int:
        return -1
    ''', "int_negative"),
    P('''\
    x = 300
    def main():
        return x + 1
    ''', "unannotated_module_value"),
    P('''\
    def main():
        print(2)
    ''', "prints_and_returns_none"),
]


@pytest.mark.parametrize("program", ENTRY_PROGRAMS)
def test_wave9_entry_matches_interpret(ir2c_bin, program, tmp_path):
    """The entry: module statements, then main() with no arguments; an
    int or bool it returns is the exit status, anything else exits 0."""
    si = tmp_path / "p.si"
    si.write_text(program)
    ref = _run_interpret(si)
    run = _through_ir2c(ir2c_bin, si, tmp_path)
    assert (run[0], run[1]) == (ref.returncode, ref.stdout), (
        run[0], run[1], run[2][-400:])


# a class named after an identifier of the generated C: the runtime's
# own types and functions, the C library's, the entry's
C_IDENTIFIER_CLASS_NAMES = [
    "Str", "Dict", "DictI", "List", "PObj", "FILE",
    "char", "double", "void", "NULL", "int64_t", "uint8_t", "size_t",
    "free", "malloc", "memcpy", "printf", "index", "silu_malloc", "exit",
    "Obj", "Value", "JValue", "JKind", "Func", "Box", "data",
    "Pair", "Node",
]


@pytest.mark.parametrize("name", C_IDENTIFIER_CLASS_NAMES)
def test_wave9_class_named_like_a_c_identifier(ir2c_bin, name, tmp_path):
    program = ("class %s:\n"
               "    x: int\n"
               "    def get(self) -> int:\n"
               "        return self.x + 1\n"
               "\n"
               "c = %s(3)\n"
               "print(c.x, c.get())\n" % (name, name))
    si = tmp_path / "p.si"
    si.write_text(program)
    ref = _run_interpret(si)
    assert (ref.returncode, ref.stdout) == (0, "3 4\n"), (ref.returncode, ref.stdout, ref.stderr)
    run = _through_ir2c(ir2c_bin, si, tmp_path)
    assert (run[0], run[1]) == (0, "3 4\n"), (run[0], run[1], run[2][-600:])


RECORD_PROGRAMS = [
    P('''\
    class Foo:
        x: int
    class rec_Foo:
        y: int
    a = Foo(1)
    b = rec_Foo(2)
    print(a.x, b.y)
    ''', "a_class_whose_name_has_the_prefix"),
    P('''\
    class Tok(Enum):
        NUM = 0
        PLUS = 1
    class T(Enum):
        A = 5
    def kind(t: Tok) -> int:
        if t == Tok.PLUS:
            return 100
        return t
    print(kind(Tok.NUM), kind(Tok.PLUS), T.A, Tok.NUM == 0)
    ''', "enums"),
    P('''\
    class int64_t(Enum):
        free = 1
        printf = 2
    class Str(Enum):
        main = 3
    x = 0
    if x == 0:
        x = int64_t.free
    print(x + int64_t.printf + Str.main)
    ''', "enums_named_like_c_identifiers"),
    P('''\
    class rec_E(Enum):
        X = 1
    print(rec_E.X)
    ''', "an_enum_whose_name_has_the_prefix"),
    # a typed list that reaches a dynamic value through a function's or a
    # method's RESULT is the caller's list: the callee answers a field
    P('''\
    class Box:
        xs: list[int]
    def get(b: Box) -> list[int]:
        return b.xs
    b = Box([1, 2])
    d: object = get(b)
    d.append(3)
    print(b.xs, d)
    ''', "call_result_is_a_field"),
    P('''\
    class Box:
        xs: list[int]
        def get(self) -> list[int]:
            return self.xs
    b = Box([1])
    d: object = b.get()
    d.append(2)
    print(b.xs, d)
    ''', "method_result_is_a_field"),
    # the JSON node class: the only class that bridges into the dynamic layer
    P('''\
    class JKind(Enum):
        BOOL = 0
        NUM = 1
        STR = 2
        ARR = 3
        OBJ = 4
    class JValue:
        kind: JKind
        n: int
        s: str
        arr: list
        key: str
    nodes = JValue(JKind.NUM, 5, "", [1, 2, 3], "")
    print(len(nodes.arr), nodes.n, nodes.kind == JKind.NUM)
    ''', "json_node_class"),
]


@pytest.mark.parametrize("program", RECORD_PROGRAMS)
def test_wave9_records_match_interpret(ir2c_bin, program, tmp_path):
    si = tmp_path / "p.si"
    si.write_text(program)
    ref = _run_interpret(si)
    assert ref.returncode == 0, ref.stderr
    run = _through_ir2c(ir2c_bin, si, tmp_path)
    assert (run[0], run[1]) == (ref.returncode, ref.stdout), (
        run[0], run[1], run[2][-400:])


# --------------------------------------------- the compiled language's rule
# (program, the operation the .ll planes name in its panic)
OVERFLOW_PROGRAMS = [
    P('''\
    x = 9223372036854775807
    print("before")
    print(x + 1)
    print("after")
    ''', "add"),
    P('''\
    x = -9223372036854775807 - 2
    print(x - 1)
    ''', "sub"),
    P('''\
    x = 3037000500
    print(x * x)
    ''', "mul"),
    P('''\
    x = -9223372036854775807 - 1
    print(-x)
    ''', "sub"),

    P('''\
    x = -9223372036854775807 - 1
    print(abs(x))
    ''', "sub"),

    P('''\
    x = 4611686018427387904
    x += x
    print(x)
    ''', "add"),

    P('''\
    def same(v):
        return v
    x = same(9223372036854775807)
    print(x + 1)
    ''', "add"),

    P('''\
    d = {"x": 9223372036854775807}
    print(d["x"] + 1)
    ''', "add"),

    P('''\
    acc = 1
    i = 1
    while i <= 26:
        acc = acc * i
        i += 1
    print(acc)
    ''', "mul"),
]


# every entry's id is the operation its panic names
OVERFLOW_CASES = [(p.values[0], p.id) for p in OVERFLOW_PROGRAMS]


@pytest.mark.parametrize("program,operation", OVERFLOW_CASES,
                         ids=['add', 'sub', 'mul', 'negate', 'abs', 'augmented', 'boxed', 'dict_value', 'factorial'])
def test_wave9_integer_overflow_panic(ir2c_bin, program, operation, tmp_path):
    """An int is 64 bits wide in every compiled plane: the overflow is an
    OverflowError with the words of the .ll planes (it wrapped silently:
    9223372036854775807 + 1 printed -9223372036854775808)."""
    si = tmp_path / "p.si"
    si.write_text(program)
    rc, out, err = _through_ir2c(ir2c_bin, si, tmp_path)
    assert rc == 1, (rc, out, err)
    assert "OverflowError: integer overflow in " + operation in err, err[-400:]


def test_wave9_dict_churn_under_loop_is_refused(ir2c_bin, tmp_path):
    """A key popped and another one inserted under the loop, the size
    back to what it was: the compiled planes of Silu refuse any change of
    the key set under a loop (a documented rule that is stricter than
    CPython 3.12, which notices it on some tables only - see
    dict_churn_under_loop in tests/test_semantics_vs_cpython.py). This
    table is one CPython runs on; the backend ran on too - it compared
    the size alone."""
    program = ("d = {\"a\": 1, \"b\": 2, \"c\": 3}\n"
               "for k in d:\n"
               "    d.pop(k)\n"
               "    d[k + \"!\"] = 1\n"
               "print(len(d))\n")
    si = tmp_path / "p.si"
    si.write_text(program)
    assert _run_cpython(si).returncode == 0
    rc, out, err = _through_ir2c(ir2c_bin, si, tmp_path)
    assert (rc, out) == (1, ""), (rc, out, err)
    assert "RuntimeError: dictionary modified during iteration" in err, err


def test_wave9_dict_loop_says_what_the_ll_planes_say(ir2c_bin, tmp_path):
    """The watchdog's two messages are the other compiled planes': the
    count moved - `changed size`; the same count with other keys -
    `modified` (the probe battery compares the planes' words)."""
    for program, words in (
        ("d = {1: 1, 2: 2}\nfor k in d:\n    d.pop(k)\nprint(len(d))\n",
         "RuntimeError: dictionary changed size during iteration"),
        ("d = {\"a\": 1, \"b\": 2}\nfor k in d:\n    d.pop(k)\n    d[k + \"!\"] = 1\n"
         "print(len(d))\n",
         "RuntimeError: dictionary modified during iteration"),
    ):
        si = tmp_path / "p.si"
        si.write_text(program)
        rc, out, err = _through_ir2c(ir2c_bin, si, tmp_path)
        assert (rc, out) == (1, ""), (rc, out, err)
        assert words in err, err


def test_wave9_range_loop_stops_at_the_end_of_the_int_range(ir2c_bin, tmp_path):
    """The loop variable's last step overflowed and wrapped negative, so
    `i < stop` held again: the loop never ended."""
    program = textwrap.dedent("""\
        n = 0
        for i in range(9223372036854775800, 9223372036854775807, 4):
            n += 1
        print(n)
    """)
    si = tmp_path / "p.si"
    si.write_text(program)
    rc, out, err = _through_ir2c(ir2c_bin, si, tmp_path)
    assert (rc, out) == (0, "2\n"), (rc, out, err)


# (program, what Python does with it - "cpython-runs": the later
#  definition wins; "cpython-typeerror": TypeError at the call; "interp":
#  a record class or the entry, the reference interpreter answers - then
#  the words of the refusal)
#  the refusal)
REFUSALS = [
    # the same name defined twice: the later definition wins in Python
    R(('''\
    def f(n: int) -> int:
        return n + 1
    def f(n: int) -> int:
        return n * 10
    print(f(3))
    ''', "cpython-runs", "ir2c: function 'f' is defined twice"), "function_twice"),
    R(('''\
    class P:
        x: int
        def get(self) -> int:
            return self.x
        def get(self) -> int:
            return self.x * 2
    p = P(5)
    print(p.get())
    ''', "interp", "ir2c: class 'P': method 'get' is defined twice"), "method_twice"),
    R(('''\
    class P:
        x: int
    class P:
        y: str
    p = P("a")
    print(p.y)
    ''', "interp", "ir2c: class 'P' is defined twice"), "class_twice"),
    R(('''\
    class K(Enum):
        A = 0
    class K(Enum):
        A = 7
    def f(k: K) -> int:
        return k
    print(f(K.A))
    ''', "interp", "ir2c: enum 'K' is defined twice"), "enum_twice"),
    R(('''\
    class E(Enum):
        A = 0
        A = 1
    print(E.A)
    ''', "interp", "ir2c: enum 'E': member 'A' is defined twice"), "enum_member_twice"),
    R(('''\
    def main(n: int) -> int:
        return n
    ''', "interp", "ir2c: main() takes no parameters"), "main_with_a_parameter"),
    R(('''\
    def main() -> int:
        return 1
    def main() -> int:
        return 2
    ''', "interp", "ir2c: function 'main' is defined twice"), "main_twice"),
    R(('''\
    def main() -> int:
        return 1
    main = 5
    ''', "interp", "ir2c: the name 'main' is both a function and a module variable here"),
     "main_rebound"),
    # a class or an enum whose name is a builtin type (an annotation of
    # that name is the builtin, never the class)
    R(('''\
    class str:
        x: int
    c = str(3)
    print(c.x)
    ''', "interp", "ir2c: class 'str': the name is a builtin type here"), "class_str"),
    R(('''\
    class list:
        x: int
    c = list(3)
    print(c.x)
    ''', "interp", "ir2c: class 'list': the name is a builtin type here"), "class_list"),
    R(('''\
    class int(Enum):
        A = 1
    print(int.A)
    ''', "interp", "ir2c: enum 'int': the name is a builtin type here"), "enum_int"),
    # two enum members with one C name
    R(('''\
    class A(Enum):
        B_C = 0
    class A_B(Enum):
        C = 1
    print(A.B_C + A_B.C)
    ''', "interp", "ir2c: enum 'A_B': member 'C' has one C name with 'A.B_C'"),
     "two_enum_members_one_c_name"),
    # the callee's name is a value: TypeError in Python, at the call
    R(('''\
    def g(len):
        return len([1, 2])
    print(g(5))
    ''', "cpython-typeerror", "ir2c: TypeError: 'int' object is not callable"), "parameter_named_len"),
    R(('''\
    def g():
        len = 5
        return len([1])
    print(g())
    ''', "cpython-typeerror", "ir2c: TypeError: 'int' object is not callable"), "local_named_len"),
    R(('''\
    def f() -> int:
        return 1
    def g(f):
        return f()
    print(g(7))
    ''', "cpython-typeerror", "ir2c: TypeError: 'int' object is not callable"), "parameter_shadows_a_function"),
    R(('''\
    len = 5
    print(len([1, 2]))
    ''', "cpython-typeerror", "ir2c: TypeError: 'int' object is not callable"), "module_variable_named_len"),
    R(('''\
    len = 5
    def h():
        return len([1, 2])
    print(h())
    ''', "cpython-typeerror", "ir2c: TypeError: 'int' object is not callable"), "module_variable_named_len_in_a_function"),
    R(('''\
    def go() -> int:
        return 4
    go = 9
    print(go())
    ''', "cpython-typeerror", "ir2c: TypeError: 'int' object is not callable"), "function_rebound_to_an_int"),
    R(('''\
    class Node:
        x: int
    def g(Node):
        return Node(3).x
    print(g(1))
    ''', "cpython-typeerror", "ir2c: TypeError: 'int' object is not callable"), "parameter_shadows_a_class"),
    R(('''\
    def g(n) -> int:
        return n(1)
    print(g([1]))
    ''', "cpython-typeerror", "ir2c: TypeError: 'list' object is not callable"), "unannotated_parameter_called"),
    R(('''\
    x = 3
    def g():
        return x(3)
    print(g())
    ''', "cpython-typeerror", "ir2c: TypeError: 'int' object is not callable"), "module_variable_called_in_a_function"),
]


@pytest.mark.parametrize("program,reference,words", REFUSALS)
def test_wave9_refuses_by_name(ir2c_bin, program, reference, words, tmp_path):
    """Refused before any C is written, naming what it is. For the
    callee shapes CPython raises the same TypeError - at the call; the
    reference run shows the program is Python and what it does there."""
    si = tmp_path / "p.si"
    si.write_text(program)
    if reference == "cpython-typeerror":
        ref = _run_cpython(si)
        assert ref.returncode == 1 and "TypeError" in ref.stderr, (
            ref.returncode, ref.stdout, ref.stderr)
    elif reference == "cpython-runs":
        ref = _run_cpython(si)
        assert ref.returncode == 0, (ref.returncode, ref.stdout, ref.stderr)
    else:
        ref = _run_interpret(si)
        assert "Traceback" not in ref.stderr, ref.stderr
    rc, text = _ir2c_verdict(ir2c_bin, si, tmp_path)
    assert rc != 0, "ir2c wrote C for a shape it has one name too many for"
    assert words in text, text[-600:]


# shapes that must keep compiling: the rules above do not reach them
STILL_COMPILED = [
    # a user function or class named like a builtin that is DEFINED by
    # the program is called, not the builtin
    R(('''\
    def str(n: int) -> int:
        return 42
    print(str(7))
    ''', "cpython"), "function_named_str"),
    R(('''\
    def int(n) -> int:
        return 42
    print(int(7))
    ''', "cpython"), "function_named_int"),
    # a function rebound AFTER the call: the call still reaches it
    R(('''\
    def go() -> int:
        return 4
    print(go())
    go = 9
    ''', "cpython"), "function_rebound_after_the_call"),
    # a function nothing calls cannot raise: its parameter's kind is a guess
    R(('''\
    def g(len):
        return len([1, 2])
    def h() -> int:
        return 7
    print(h())
    ''', "cpython"), "uncalled_parameter_named_len"),
    R(('''\
    def g(n):
        return n(1)
    print("ok")
    ''', "cpython"), "uncalled_called_parameter"),
    # methods of one name on two classes
    R(('''\
    class A:
        x: int
        def get(self) -> int:
            return self.x
    class B:
        y: int
        def get(self) -> int:
            return self.y + 100
    def show(a: A, b: B) -> int:
        return a.get() + b.get()
    print(show(A(1), B(2)))
    ''', "interp"), "one_method_name_two_classes"),
]


@pytest.mark.parametrize("program,reference", STILL_COMPILED)
def test_wave9_still_compiles(ir2c_bin, program, reference, tmp_path):
    si = tmp_path / "p.si"
    si.write_text(program)
    ref = _run_cpython(si) if reference == "cpython" else _run_interpret(si)
    assert ref.returncode == 0, ref.stderr
    run = _through_ir2c(ir2c_bin, si, tmp_path)
    assert (run[0], run[1]) == (0, ref.stdout), (run[0], run[1], run[2][-400:])


# ------------------------------------------------- invariants of the source
def _runtime_items():
    """The C lines of the runtime prelude, as the backend holds them."""
    src = open(IR2C, encoding="utf-8").read()
    start = src.index("RUNTIME: list[str] = [")
    body = src[start:src.index("\n]\n", start)]
    return re.findall(r'^\s*"((?:[^"\\]|\\.)*)",\s*$', body, flags=re.M), src


def test_wave9_no_runtime_identifier_has_the_class_prefixes():
    """c_class puts a record class's C name behind `rec_` and an enum
    member's behind `en_`: that is a private namespace only if nothing
    of the runtime lives there."""
    items, _ = _runtime_items()
    assert len(items) > 200
    hits = set()
    for item in items:
        hits.update(re.findall(r"\b(?:rec_|en_)[A-Za-z0-9_]*", item))
    assert not hits, sorted(hits)


def test_wave9_the_typed_runtime_never_names_the_dynamic_family():
    """A program that uses no dynamic value gets the whole dynamic-value
    family stripped from its prelude: every runtime line holding one of
    the family's names (OBJ_FNS) goes. A line the typed world needs must
    not mention one by accident - `p_count(` was added to OBJ_FNS for
    tuple.count and is a substring of `str_cp_count(`, so str_find (which
    calls it) vanished from every such program. Two lines of the typed
    world carry a family's name on purpose: they exist for the family
    alone (list_put is called through the box, silu_same_list refuses a
    call that hands over the dynamic lists)."""
    items, src = _runtime_items()
    line = [ln for ln in src.split("\n") if ln.startswith("OBJ_FNS: list[str]")][0]
    family = re.findall(r'"([^"]+)"', line)
    assert len(family) > 30
    typed_lines_with_a_family_name = set()
    for item in items:
        if "PObj" in item:
            continue
        if any(name in item for name in family):
            m = re.match(r"static [A-Za-z0-9_ ]*?\b([A-Za-z_][A-Za-z0-9_]*)\(", item)
            assert m is not None, item[:120]
            typed_lines_with_a_family_name.add(m.group(1))
    assert typed_lines_with_a_family_name == {"list_put", "silu_same_list"}


def test_wave9_class_names_are_privatised_in_the_c(ir2c_bin, tmp_path):
    """The C the backend writes names a class rec_<name> and its enum
    members en_<enum>_<member> - whatever the source names are."""
    si = tmp_path / "inv.si"
    si.write_text("class Str:\n"
                  "    main: int\n"
                  "\n"
                  "class printf(Enum):\n"
                  "    free = 1\n"
                  "\n"
                  "c = Str(3)\n"
                  "print(c.main, printf.free)\n")
    ir_json = tmp_path / "inv.ir.json"
    gen = subprocess.run(
        [sys.executable, "-m", "silu", "ir", str(si), "--output", str(ir_json),
         "--format", "json"], capture_output=True, text=True, cwd=REPO)
    assert gen.returncode == 0, gen.stderr
    to_c = subprocess.run([ir2c_bin], input=ir_json.read_text(),
                          capture_output=True, text=True, timeout=120)
    assert to_c.returncode == 0, to_c.stderr
    c = to_c.stdout
    assert "typedef struct rec_Str rec_Str;" in c
    assert "rec_Str* rec_Str__new(" in c
    assert "en_printf_free = 1" in c
    # the prelude's own Str (the runtime's string type) is defined once
    assert c.count("} Str;") == 1
    assert c.count("rec_Str") > 5
