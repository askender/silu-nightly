"""The Silu-written C backend (selfhost/ir2c.si) on program shapes whose
answer used to be wrong bytes, a C file clang refuses, a crash, or a
compile-time refusal of a correct program:

* evaluation order - an augmented assignment reads its target (object,
  index, current value) before the right-hand side and evaluates the
  index once; operands, arguments and print() arguments left to right,
  each once;
* a str value read out of a container is the reader's own copy;
* the loop variable of `for i in range(n)` keeps the last value it
  took, and a local read where CPython raises NameError /
  UnboundLocalError raises here too (it used to answer 0);
* an unannotated parameter holds what its call sites pass (a list
  literal, a forwarded list) and an unannotated function's result
  type comes from its body;
* containers and None as values (==, repr, iteration in insertion
  order);
* a method call on a record: the receiver first, then the arguments;
* `x is None` / `x == None` on a record field or a list element is a
  real test (it answered the constant False / True).
* a function's read of a module variable the module binds only after
  it may have called the function raises NameError (it answered 0).
* a dynamic list (a name bound to []) handed to a typed list parameter
  is the caller's list: what the callee changes reaches it and every
  alias of it (the callee used to change a copy, and the caller printed
  `[]`). A callee that cannot be one list with its caller - it keeps
  its copy, or may meet the caller's list a second time - is refused by
  name; those programs are correct Python too, and each refusal is
  asserted (test_ir2c_refuses_a_callee_that_cannot_be_one_list).

Every program runs on a reference first - CPython, or for a record
class (whose implicit constructor is not Python) the reference
interpreter - and that run (exit code, stdout, and for a program that
raises the error class on stderr) is the only source of the expected
answer. A refusal by ir2c, or a C file clang rejects, fails the test:
these shapes are exactly the ones it has to compile (and the refusal
tests are exactly the ones it must not).

    python3 -m pytest tests/test_ir2c_semantics.py -q
"""

import os
import shutil
import subprocess
import sys
import textwrap

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IR2C = f"{REPO}/selfhost/ir2c.si"


def _build(source, out):
    """Build a .si source path to a binary."""
    result = subprocess.run(
        [sys.executable, "-m", "silu", "build", source, "-o", out],
        capture_output=True, text=True, cwd=REPO,
    )
    assert result.returncode == 0, result.stderr
    return out


@pytest.fixture(scope="module")
def ir2c_bin(tmp_path_factory):
    if shutil.which("clang") is None:
        pytest.skip("clang not available")
    return _build(IR2C, str(tmp_path_factory.mktemp("ir2c_sem") / "ir2c"))


def _error_class(stderr):
    """The exception class of a traceback / error report: the last
    non-empty stderr line up to its first colon."""
    lines = [line for line in stderr.splitlines() if line.strip()]
    return lines[-1].split(":")[0].strip() if lines else ""


def _through_ir2c(ir2c_bin, si, tmp_path):
    """silu ir -> ir2c -> clang -> run: (exit code, stdout, stderr)."""
    ir_json = tmp_path / "p.ir.json"
    gen = subprocess.run(
        [sys.executable, "-m", "silu", "ir", str(si), "--output", str(ir_json),
         "--format", "json"],
        capture_output=True, text=True, cwd=REPO)
    assert gen.returncode == 0, gen.stderr
    to_c = subprocess.run([ir2c_bin], input=ir_json.read_text(),
                          capture_output=True, text=True, timeout=120)
    # refused: the shape is one the backend has to compile
    assert to_c.returncode == 0, to_c.stderr
    c_file, binary = tmp_path / "p.c", tmp_path / "p"
    c_file.write_text(to_c.stdout)
    cc = subprocess.run(["clang", str(c_file), "-lm", "-o", str(binary)],
                        capture_output=True, text=True)
    # a C file clang rejects
    assert cc.returncode == 0, cc.stderr[:2000]
    run = subprocess.run([str(binary)], capture_output=True, text=True,
                         timeout=60)
    return run.returncode, run.stdout, run.stderr


def _assert_same(run, ref):
    assert (run[0], run[1]) == (ref.returncode, ref.stdout), (
        run[0], run[1], run[2][-400:])
    if ref.returncode != 0:
        # a program that raises: the same error class, loudly
        assert _error_class(run[2]) == _error_class(ref.stderr), (
            run[2][-400:], ref.stderr[-400:])


# every program is valid Python
PROGRAMS = [
    # evaluation order: the target of an augmented assignment first, the right-hand side after, an index once
    pytest.param(textwrap.dedent("""\
    xs = [10, 20]
    idx = [0]
    def f():
        idx[0] = 1
        return 5
    xs[idx[0]] += f()
    print(xs, idx)
"""),
                 id="augorder"),
    pytest.param(textwrap.dedent("""\
    def key(log: list) -> int:
        log.append(1)
        return 0

    def val(log: list) -> int:
        log.append(2)
        return 5

    xs = [10, 20]
    log = []
    xs[key(log)] += val(log)
    print(xs[0], xs[1], len(log), log[0], log[1])
"""),
                 id="l4_aug_index_once"),
    pytest.param(textwrap.dedent("""\
    words = ["a", "b"]
    words[1] += "c"
    print(words[1])
"""),
                 id="l5_str_list_elem_aug"),
    pytest.param(textwrap.dedent("""\
    def side(tag):
        print("eval", tag)
        return 1
    n = 10
    n += side("rhs")
    print(n)
    xs = [1, 2, 3]
    i = 0
    xs[i] += side("elem")
    print(xs, i)
"""),
                 id="aug_name_order"),
    # each operand once, left to right
    pytest.param(textwrap.dedent("""\
    def a():
        print("a")
        return 1
    def b():
        print("b")
        return 2
    print(a(), b())
    print(f"{a()}{b()}")
"""),
                 id="print_order"),
    pytest.param(textwrap.dedent("""\
    def g(a, b, c):
        return a * 100 + b * 10 + c
    def side(v):
        print("side", v)
        return v
    print(g(c=side(3), a=side(1), b=side(2)))
    print(g(side(1), c=side(3), b=side(2)))
"""),
                 id="kwargs_order"),
    pytest.param(textwrap.dedent("""\
    def gen():
        print("iter")
        return [1, 2, 3]
    for i, x in enumerate(gen()):
        print(i, x)
    total = 0
    for i in range(3):
        total += i
    print(total)
"""),
                 id="enum_once"),
    pytest.param(textwrap.dedent("""\
    def gen():
        print("gen")
        return ["a", "b"]
    i = 0
    for n, ch in enumerate(gen(), 10):
        print(n, ch)
    print(i)
"""),
                 id="enumerate_eval"),
    # a str read out of a container is the reader's own copy
    pytest.param(textwrap.dedent("""\
    s = "abc"
    t = [s[1], s[2]]
    print(t, "b", "c", s[1], s[2])
    u: str = t[0]
    u += "!"
    print(u, "b", t[0])
"""),
                 id="l1_str_slot_aug"),
    pytest.param(textwrap.dedent("""\
    s = "héllo"
    c: str = s[1]
    c += "x"
    print(c, "é", s[1], s[0])
    d = {"k": s[2]}
    v: str = s[3]
    v += "q"
    print(v, "l", s[3], d["k"])
"""),
                 id="l2_dict_literal_global_subscript"),
    pytest.param(textwrap.dedent("""\
    def f(n: int) -> int:
        xs = []
        i = 0
        while i < n:
            xs.append(i)
            i += 1
        xs[n - 1] *= 3
        return xs[n - 1]
    print(f(4))
"""),
                 id="l3_local_list_aug_elem_return"),
    pytest.param(textwrap.dedent("""\
    words = ["a", "bb", "ccc"]
    def first_len() -> int:
        w = words[1]
        return len(w)
    print(first_len())
    # CPython: 2    pybuild/siluc/siluc1/interpret/rust: 2
    # ir2c: 0  (2026-12-05, main aa3a9e2) - a function-local first assigned a
    # list[str] element (rawlist_str_copy_into into the null-initialized local)
    # answers an empty string; not a shadowing issue (no module global `w` here)
"""),
                 id="l6_fn_local_str_elem"),
    pytest.param(textwrap.dedent("""\
    d = {"k": "v"}
    s = d.setdefault("k", "w")
    s += "!"
    print(d, s)
    t = d.setdefault("n", "x")
    t += "?"
    print(d, t)
"""),
                 id="setdefault"),
    pytest.param(textwrap.dedent("""\
    d = {"k": "v"}
    print(d["k"], d.get("k"), d.get("n"))
    d["n"] = "w"
    print(len(d), d)
    s = d["k"]
    s += "!"
    print(s, d)
"""),
                 id="str_dict_family"),
    # the loop variable of a range loop, and a local read before its assignment
    pytest.param(textwrap.dedent("""\
    def f() -> int:
        for i in range(3):
            pass
        return i
    print(f())
    # CPython: 2    pybuild/siluc/siluc1/interpret: 2
    # ir2c: 3  (2026-12-05, main aa3a9e2) - the loop variable is left one past
    # the last element after a `for i in range(n)` loop
"""),
                 id="l7_loop_var_after_range"),
    pytest.param(textwrap.dedent("""\
    for i in range(5, 0, -2):
        pass
    print(i)
    for j in range(10):
        if j == 3:
            break
    print(j)
    last = -1
    for k in range(3):
        last = k
        k = 100
    print(last, k)
"""),
                 id="r7b_range_steps_break"),
    pytest.param(textwrap.dedent("""\
    for i in range(3):
        if i == 1:
            continue
        print("body", i)
    print("after", i)
    s = 0
    for n in range(2, 12, 5):
        s += n
    print(n, s)
"""),
                 id="r7c_range_continue"),
    pytest.param(textwrap.dedent("""\
    def count() -> int:
        n = 0
        for i in range(4):
            n += 1
        return n + i
    print(count())
    def outer() -> int:
        total = 0
        for a in range(3):
            for b in range(a):
                total += b
        return total * 10 + a + b
    print(outer())
"""),
                 id="r7g_nested_range"),
    pytest.param(textwrap.dedent("""\
    i = 7
    for i in range(3):
        pass
    print(i)
    while True:
        line = i
        break
    print(line)
    if i == 2:
        yes = 1
    else:
        yes = 2
    print(yes)
"""),
                 id="r7h_module_flows"),
    pytest.param(textwrap.dedent("""\
    for i in range(0):
        pass
    print("before")
    print(i)
"""),
                 id="name_error_mod"),
    pytest.param(textwrap.dedent("""\
    def f() -> int:
        for i in range(0):
            pass
        return i
    print(f())
"""),
                 id="unbound_zero_loop"),
    pytest.param(textwrap.dedent("""\
    def f(flag):
        if flag:
            y = 1
        return y
    print(f(True))
    print(f(False))
"""),
                 id="unbound_local"),
    pytest.param(textwrap.dedent("""\
    def f(c):
        if c:
            x = 1
        return x
    print(f(1))
"""),
                 id="da1"),
    pytest.param(textwrap.dedent("""\
    def f(c):
        if c:
            x = 1
        return x
    print(f(0))
"""),
                 id="da2"),
    pytest.param(textwrap.dedent("""\
    def k():
        for i in range(0):
            pass
        return i
    print(k())
"""),
                 id="da5"),
    pytest.param(textwrap.dedent("""\
    def m():
        return 1
        print(nope)
    print(m())
    def m2():
        return 1
        x = 1
        return x
    print(m2())
    def m3(c):
        if c:
            return "yes"
        else:
            return "no"
        z = 1
        return z
    print(m3(1), m3(0))
"""),
                 id="da6"),
    pytest.param(textwrap.dedent("""\
    def f(c):
        if c:
            x = "a"
        else:
            x = "b"
        return x + "!"
    print(f(1), f(0))
    def g(n):
        while n > 0:
            n -= 1
            s = n
        return s
    print(g(3))
"""),
                 id="da7"),
    # what an unannotated parameter holds, and an unannotated function's result
    pytest.param(textwrap.dedent("""\
    def total(xs):
        s = 0
        for x in xs:
            s += x
        return s
    def wrapper(xs):
        return total(xs)
    print(total([1, 2, 3]), wrapper([4, 5]))
"""),
                 id="list_literal_param"),
    pytest.param(textwrap.dedent("""\
    def first(xs):
        return xs[0]
    print(first(["a", "b"]))
"""),
                 id="pi2_list_str_param"),
    pytest.param(textwrap.dedent("""\
    def total(xs):
        s = 0
        for x in xs:
            s += x
        return s
    def a(xs):
        return total(xs)
    print(a([4, 5]))
"""),
                 id="pi3_forward_list"),
    pytest.param(textwrap.dedent("""\
    def f(n):
        for i in range(n):
            print("i", i)
        return n
    print(f(2))
"""),
                 id="pi9_int_param"),
    pytest.param(textwrap.dedent("""\
    def exclaim(s):
        return s + "!"
    def twice(n):
        return n * 2
    print(exclaim("hi"), twice(21))
"""),
                 id="str_fn_param"),
    pytest.param(textwrap.dedent("""\
    def depth(xs):
        d = 0
        for x in xs:
            if isinstance(x, list):
                d = max(d, depth(x) + 1)
        return d
    print(depth([1, [2, [3, [4]]], 5]), depth([]))
"""),
                 id="recursive_depth"),
    pytest.param(textwrap.dedent("""\
    def outer(n):
        def inner(k):
            return k * 2
        return inner(n) + 1
    print(outer(5))
    def outer2(xs):
        total = 0
        for x in xs:
            total += x
        return total
    print(outer2([1, 2]))
"""),
                 id="nested_direct"),
    # containers and None as values
    pytest.param(textwrap.dedent("""\
    xs = [1, 2]
    ys = xs + [3]
    print(ys, xs)
    print(xs * 2, 0 * xs)
    xs += [4]
    print(xs)
    xs.extend([5, 6])
    print(xs)
    print([1, 2] == [1, 2], [1, 2] == [1, 3], [1] == "1", [1, 2] != [2, 1])
"""),
                 id="list_ops"),
    pytest.param(textwrap.dedent("""\
    d = {"b": 2, "a": 1, "c": 3}
    ks = []
    for k in d:
        ks.append(k)
    print(ks)
    for k, v in d.items():
        print(k, v)
    total = 0
    for v in d.values():
        total += v
    print(total)
"""),
                 id="dict_loop"),
    pytest.param(textwrap.dedent("""\
    d = {"b": 2, "a": 1}
    print(d)
    e = {"x": [1, 2], "y": (3,)}
    print(e)
    print(d == {"a": 1, "b": 2}, d == {"a": 1})
"""),
                 id="dict_repr"),
    pytest.param(textwrap.dedent("""\
    d = {"a": 1, "b": 2}
    for k in d:
        print(k, d[k])
        d[k] = d[k] * 10
    print(d, len(d))
    e = {}
    i = 0
    while i < 20:
        e["k" + str(i)] = i
        i += 1
    out = ""
    for k in e:
        out += k + ","
    print(out)
"""),
                 id="da9_dict_loops_module"),
    pytest.param(textwrap.dedent("""\
    x = 5
    print(1 < x < 10, 1 < x < 3, 10 > x > 1, 1 <= x <= 5)
    a = "b"
    print("a" < a < "c", "a" < a < "b")
"""),
                 id="chained"),
    # a comparison chain: every operand once, left to right, and only
    # while the chain still holds. The comparison of pair k used the
    # TEXT of its right operand, which the declaration of that operand
    # had evaluated already: `5 < f(2) < f(3)` printed `f 2` twice
    pytest.param(textwrap.dedent("""\
    def f(x):
        print("f", x)
        return x
    print(5 < f(2) < f(3))
    print(5 < f(6) < f(7))
    print(f(1) < f(2) < f(3) < f(4) < f(5))
    print(1 < f(5) < f(4) < f(3))
"""),
                 id="chain_once"),
    pytest.param(textwrap.dedent("""\
    def f(x):
        print("f", x)
        return x
    x = 5
    if 1 < x < 10:
        print("in")
    if 1 < f(0) < f(3):
        print("never")
    r = 1 < x < f(6) < f(7)
    print(r)
    print([1 < f(2) < 3, 1 < f(0) < 3])
    print(1 < x < 10 and x < f(6) < f(7))
    print(f"{1 < f(2) < 3} {1 < f(0) < 3}")
"""),
                 id="chain_contexts"),
    pytest.param(textwrap.dedent("""\
    def bad():
        print("bad")
        return 1 // 0
    def one():
        print("one")
        return 1
    print(5 < one() < bad())
    print("skipped bad")
    print(0 < one() < bad())
    print("never")
"""),
                 id="chain_skips"),
    # a chain through == / != with a value that may be None answers
    # (the None constant declared as what it is: `void _cc0 = 0` was C
    # clang rejects)
    pytest.param(textwrap.dedent("""\
    def g(flag):
        if flag:
            return "text"
        return None
    a = g(True)
    b = g(False)
    print(a == "text" == a, b == None == b, a != None != b)
    x = None
    print(x == None == None, x != None != None)
"""),
                 id="chain_none"),
    pytest.param(textwrap.dedent("""\
    d = 0
    d = max(d, 5)
    print(d + 1, min(d, 3) * 2)
    print(max(2, 7), min(2, 7), max(2.5, 7), min(1, 1.0), max(1.0, 1))
"""),
                 id="minmax_tie"),
    pytest.param(textwrap.dedent("""\
    def f(flag):
        if flag:
            return "text"
        return None
    a = f(True)
    b = f(False)
    print(a, b, a is None, b is None, b == None, b != None)
    xs = []
    if b is None:
        xs.append(1)
    print(xs)
"""),
                 id="slot_none"),
    pytest.param(textwrap.dedent("""\
    s = "  Hello World  "
    t = s.strip()
    print(t, t.lower(), t.upper())
    print(t.startswith("Hell"), t.endswith("rld"), t.find("World"), t.index("o"))
    u = t.replace("l", "LL")
    print(u, t.split(" "), ",".join(["a", "b"]))
    print(t[0:5], t[-5:], t.count("l"), "ab" in t, "z" not in t)
"""),
                 id="str_methods"),
    # a variable assigned values of more than one kind is dynamic from its first assignment
    pytest.param(textwrap.dedent("""\
    def f(n):
        t = ["name", "x"]
        if n:
            t = ["tuple_unpack", ["a", "b"]]
        return t[0]
    print(f(0), f(1))
"""),
                 id="mix1"),
    pytest.param(textwrap.dedent("""\
    x = 1
    x = "s"
    print(x, x + "!")
"""),
                 id="mix2"),
    pytest.param(textwrap.dedent("""\
    def g():
        v = [1, 2]
        v = "text"
        return v
    print(g(), len(g()))
"""),
                 id="mix3"),
    pytest.param(textwrap.dedent("""\
    a = 1
    a = a / 2
    print(a)
    b = 5
    b = b * 1.5
    print(b)
"""),
                 id="mix4"),
    pytest.param(textwrap.dedent("""\
    def pick(kind):
        out = [1, 2]
        if kind == "s":
            out = ["a", "b"]
        total = 0
        for item in out:
            total += 1
        return out, total
    r = pick("s")
    print(r[0], r[1])
    r2 = pick("i")
    print(r2[0], r2[1])
"""),
                 id="mix5"),
    # a function's read of a module variable the module binds only after
    # it may have called the function: the slot used to answer 0 (the
    # module's own reads were checked already, a function's were not)
    pytest.param(textwrap.dedent("""\
    def f():
        return z
    print("before")
    print(f())
    z = 5
"""),
                 id="function_reads_a_late_module_variable"),
    pytest.param(textwrap.dedent("""\
    def f():
        return z
    print("start")
    z = 5
    print(f())
    def g():
        return t
    c = 0
    if c:
        t = 2
    print(g())
"""),
                 id="late_module_variable_bound_where_read"),
    pytest.param(textwrap.dedent("""\
    def f():
        return z
    def h(z):
        return z + 1
    print(h(10))
    z = 5
    print(f(), h(20))
"""),
                 id="parameter_shadows_a_late_module_variable"),
    # constant-result boolean ops still evaluate their operands (unbound checks
    # and side effects in left-to-right order)
    pytest.param(textwrap.dedent("""\
    def f(n):
        if n:
            x = 1
        return x is None
    print(f(1))
    print(f(0))
"""),
                 id="unbound_local_is_none"),
    pytest.param(textwrap.dedent("""\
    def f(n):
        if n:
            x = 1
        return x is not None
    print(f(1))
    print(f(0))
"""),
                 id="unbound_local_is_not_none"),
    pytest.param(textwrap.dedent("""\
    def f(n):
        if n:
            x = 1
        return x == None
    print(f(1))
    print(f(0))
"""),
                 id="unbound_local_eq_none"),
    pytest.param(textwrap.dedent("""\
    def f(n):
        if n:
            x = 1
        return x != None
    print(f(1))
    print(f(0))
"""),
                 id="unbound_local_ne_none"),
    pytest.param(textwrap.dedent("""\
    def f(n):
        if n:
            x = 1
        return x == "a"
    print(f(1))
    print(f(0))
"""),
                 id="unbound_local_eq_str"),
    pytest.param(textwrap.dedent("""\
    def f(n):
        if n:
            x = 1
        return x in ["a", "b"]
    print(f(1))
    print(f(0))
"""),
                 id="unbound_local_in_str_list"),
    pytest.param(textwrap.dedent("""\
    def f(n):
        if n:
            x = 1
        return isinstance(x, int)
    print(f(1))
    print(f(0))
"""),
                 id="unbound_local_isinstance"),
    pytest.param(textwrap.dedent("""\
    def f():
        return z is None
    print("before")
    print(f())
    z = 1
"""),
                 id="late_module_var_is_none"),
    pytest.param(textwrap.dedent("""\
    def fi(tag):
        print("fi", tag)
        return 7
    def fs(tag):
        print("fs", tag)
        return "a"
    def fsl(tag):
        print("fsl", tag)
        return ["a", "b"]
    def fv(tag):
        print("fv", tag)
    def fo(tag):
        print("fo", tag)
        return [1, "x"]
    print(fi(1) is None, fi(2) is not None, None is fi(3))
    print(fi(4) == None, fi(5) != None, None == fi(6))
    print(fv(1) == None, fv(2) != None, fv(3) is None, fv(4) is not None)
    print(fv(5) == fv(6), fv(7) is fv(8))
    print(fi(7) == "a", fi(8) != "a", fi(9) == fs(1))
    print(fi(10) == [1], fi(11) == {"a": 1}, [1] == fsl(1))
    print(fi(12) is fs(2), fo(1) is fi(13))
    print(fi(14) in ["a", "b"], fi(15) not in ["a", "b"], fi(16) in fsl(2))
    print(isinstance(fi(17), int), isinstance(fi(18), str))
    print(isinstance(fi(19), ()), isinstance(fo(2), ()))
"""),
                 id="const_bool_preserves_side_effects"),
    # aug_assign evaluates target (including unbound check) BEFORE rhs
    pytest.param(textwrap.dedent("""\
    def side():
        print("rhs ran")
        return 1
    def f(n):
        if n:
            x = 10
        x += side()
        return x
    print(f(1))
    print(f(0))
"""),
                 id="aug_assign_unbound_before_rhs"),
    pytest.param(textwrap.dedent("""\
    def side():
        print("rhs str")
        return "!"
    def f(n):
        if n:
            s = "hi"
        s += side()
        return s
    print(f(1))
    print(f(0))
"""),
                 id="aug_assign_str_unbound_before_rhs"),
    # match_as captures and match guards
    pytest.param(textwrap.dedent("""\
    def side(tag):
        print("guard", tag)
        return tag > 0
    def classify(x: int) -> str:
        match x:
            case 0 if side(x):
                return "zero-pos"
            case 0:
                return "zero"
            case n if n > 10:
                return "big:" + str(n)
            case _ if x < 0:
                return "neg:" + str(n)
            case m:
                return "mid:" + str(m) + ":" + str(n)
    print(classify(0), classify(42), classify(-5), classify(3))
    def partial(x: int):
        match x:
            case n if n > 10:
                return n
    print(partial(20), partial(5))
    x: int = 42
    match x:
        case 0:
            r = "zero"
        case n if n > 10:
            r = "big"
        case _:
            r = "small"
    print(r, n)
"""),
                 id="match_capture_and_guard"),
    pytest.param(textwrap.dedent("""\
    def f(x: int):
        match x:
            case 0:
                r = "zero"
            case n if n > 10:
                r = "big"
            case _:
                r = "small"
        return n
    print(f(42), f(3))
    print(f(0))
"""),
                 id="match_capture_unbound_on_earlier_arm"),
    pytest.param(textwrap.dedent("""\
    def get_subj(v: int) -> int:
        print("subj", v)
        return v
    def nested(a: int, b: int) -> int:
        match get_subj(a):
            case x if x > 0:
                match get_subj(b):
                    case y if y > x:
                        return x * 10 + y
                    case _:
                        return x * 10 + y
            case _:
                return x
    print(nested(2, 5), nested(5, 2), nested(-3, 1))
    s = "hello"
    match s:
        case t if len(t) > 10:
            t += "?"
            print("long", s, t)
        case _:
            t += "!"
            print("short", s, t)
    s2 = "world"
    match s2:
        case u:
            u += "!"
            print(s2, u)
"""),
                 id="match_nested_and_str_capture"),
    # a dynamic list (a name bound to []) handed to a typed list parameter:
    # the callee changes the CALLER's list - every change reaches it, and
    # every alias of it sees it (it used to change a copy: `[]`)
    pytest.param(textwrap.dedent("""\
    def push(ys: list[int], v: int):
        ys.append(v)

    a = []
    push(a, 1)
    push(a, 2)
    print(a, len(a), a == [1, 2], a is a)
    b = a
    push(a, 3)
    print(a, b, a is b)

    def rewrite(ys: list[int]):
        ys[0] = 50
        ys[-1] += 7
        ys[1] = ys[1] * 2

    xs = []
    i = 0
    while i < 4:
        xs.append(i + 1)
        i += 1
    rewrite(xs)
    print(xs)

    def shrink(ys: list[int]):
        print(ys.pop(), ys.pop(0))
        ys.remove(4)
        ys.insert(1, 99)
        ys.reverse()
        ys.extend([70, 80])
        print(ys, len(ys), 99 in ys, 5 not in ys, ys.index(99))

    shrink(xs)
    print(xs)

    def wipe(ys: list[int]):
        ys.clear()

    wipe(xs)
    print(xs, xs == [])
    c = []
    wipe(c)
    push(c, 5)
    print(c, xs)
"""),
                 id="dyn_list_into_typed_param_int"),
    # ... for every element kind a dynamic list can be unboxed into
    pytest.param(textwrap.dedent("""\
    def add_s(ys: list[str], v: str):
        ys.append(v)

    def add_f(ys: list[float], v: float):
        ys.append(v)
        ys[0] = ys[0] * 2.0

    def add_b(ys: list[bool], v: bool):
        ys.append(v)
        ys[0] = not ys[0]

    ws = []
    add_s(ws, "a")
    add_s(ws, "b")
    s = "x"
    add_s(ws, s)
    s += "y"

    def joined(ys: list[str]) -> str:
        ys.append("c")
        return "-".join(ys)

    print(ws, s, joined(ws), ws)
    fs = []
    add_f(fs, 1.5)
    add_f(fs, 2.5)
    print(fs)
    bs = []
    add_b(bs, True)
    add_b(bs, False)
    print(bs)
"""),
                 id="dyn_list_into_typed_param_kinds"),
    # where the call stands: inside a function, through a function's own
    # untyped parameter, in a loop, by keyword, as an operand
    pytest.param(textwrap.dedent("""\
    def push(ys: list[int], v: int) -> int:
        ys.append(v)
        return len(ys)

    a = []
    def run():
        a = []
        push(a, 1)
        return a
    print(run())

    def through(xs):
        push(xs, 2)
        return xs
    t = []
    r = through(t)
    print(t, r, t is r)

    i = 0
    while i < 3:
        push(a, i)
        print(a)
        i += 1

    push(ys=a, v=9)
    print(a, push(a, 10), a)
    n = push(a, 11) * 10 + len(a)
    print(n, a)
    print(push(a, 12), a, len(a))

    def val():
        print("val")
        return 20
    def mk():
        print("mk")
        m = []
        m.append(1)
        return m
    push(mk(), val())
"""),
                 id="dyn_list_into_typed_param_call_shapes"),
    # the callee forwards its parameter, recurses, aliases it, or rebinds
    # it (a list it binds afterwards is nobody else's: not written back)
    pytest.param(textwrap.dedent("""\
    def twice(zs: list[int], n: int):
        zs.append(n)
        zs.append(n)

    def rec(ys: list[int], n: int):
        if n > 0:
            ys.append(n)
            rec(ys, n - 1)

    def aliased(ys: list[int]):
        t = ys
        t.append(2)
        ys.append(len(t))

    def rebind_after(ys: list[int]) -> list[int]:
        ys.append(3)
        ys = [9]
        ys.append(1)
        return ys

    def rebind_only(ys: list[int]) -> int:
        ys = ys + [7]
        ys.append(8)
        return len(ys)

    def early(ys: list[int], k: int):
        if k:
            ys.append(1)
            return
        ys.append(2)

    a = []
    twice(a, 4)
    print(a)
    rec(a, 3)
    print(a)
    aliased(a)
    print(a)
    b = rebind_after(a)
    print(a, b, b is a)
    print(rebind_only(a), a)
    early(a, 1)
    early(a, 0)
    print(a)
"""),
                 id="dyn_list_param_forwarded_rebound"),
    # a callee that only reads the parameter keeps the code it always had
    pytest.param(textwrap.dedent("""\
    def look(ys: list[int]) -> int:
        total = 0
        for y in ys:
            total += y
        print(len(ys), ys[0], ys[-1], 2 in ys, ys == [1, 2])
        return total

    a = []
    a.append(1)
    a.append(2)
    print(look(a))
    print(a)
    a.append(3)
    print(look(a), a)
"""),
                 id="dyn_list_into_typed_param_readonly"),
    # a callee that changes it may well read module scalars and typed
    # module containers, and take a typed dict and call a typed helper
    pytest.param(textwrap.dedent("""\
    STEP = 3
    NAME = "n"
    TABLE: dict[str, int] = {"n": 5}
    ORDER: list[int] = [2, 1]
    LOG: list[int] = []

    def note(zs: list[int]):
        LOG.append(len(zs))

    def fill(ys: list[int], d: dict[str, int], k: int):
        d["n"] = d["n"] + k
        ys.append(STEP * k)
        ys.append(TABLE[NAME])
        for o in ORDER:
            ys.append(o)
        ys.append(d["n"])
        note(ys)
        ys.append(len(LOG))

    a = []
    fill(a, {"n": 4}, 2)
    print(a, LOG)
"""),
                 id="dyn_list_into_typed_param_typed_world"),
    # the written-back list grows past its box's room (after a clear, and
    # from nothing), and a slot that keeps its value keeps its element
    pytest.param(textwrap.dedent("""\
    def refill(ys: list[int]):
        ys.clear()
        i = 0
        while i < 40:
            ys.append(i * i)
            i += 1

    def tail(ys: list[int], v: int):
        ys.append(v)

    a = []
    i = 0
    while i < 12:
        a.append(i)
        i += 1
    refill(a)
    print(len(a), a[0], a[7], a[8], a[39])
    a = []
    a.append(3)
    a.append(4)
    x = a[1]
    tail(a, 9)
    print(x is a[1], x == a[1], a)
    a = []
    i = 0
    while i < 20000:
        a.append(i)
        i += 1
    tail(a, -1)
    print(len(a), a[0], a[19999], a[20000])
"""),
                 id="dyn_list_writeback_growth_identity"),
    # two dynamic lists changed by one call; one list changed by two
    # calls of one expression; the argument chosen by a conditional
    pytest.param(textwrap.dedent("""\
    def both(xs: list[int], ys: list[str], n: int):
        xs.append(n)
        ys.append("x")

    def other(zs: list[int]) -> int:
        zs.append(7)
        return 1

    def main_like(ys: list[int], n: int):
        ys.append(n)

    p = []
    p.append(1)
    q = []
    q.append("a")
    both(p, q, 2)
    print(p, q)
    a = []
    main_like(a, other(a))
    print(a)
    def pick(k):
        return a if k else p
    main_like(pick(True), 3)
    print(a, p)
    main_like(pick(False), 4)
    print(a, p)
"""),
                 id="dyn_list_into_typed_param_two_lists"),
    # a function that READS a list (or dict) parameter and answers a
    # container it builds ITSELF: the answer is nobody else's - boxed, it
    # is a COPY, and the dynamic name may take another element kind. (It
    # used to be boxed as a view of the fresh container because the body
    # read a list parameter, and the view of a list[int] could not take a
    # str: `TypeError: an int is required, got str` where CPython runs.)
    pytest.param(textwrap.dedent("""\
    def first(xs: list[int]) -> list[int]:
        ys: list[int] = []
        ys.append(xs[0])
        return ys

    a: list[int] = [1, 2]
    b = first(a)
    b.append(3)
    b.append("x")
    print(len(a), len(b), b[0], b[2])
"""),
                 id="fresh_list_from_a_list_param"),
    pytest.param(textwrap.dedent("""\
    def pair(xs: list[int]) -> list[int]:
        return [xs[0], xs[1]]

    a: list[int] = [1, 2]
    b = pair(a)
    b.append("z")
    print(len(a), len(b), b[2])
"""),
                 id="fresh_literal_from_a_list_param"),
    pytest.param(textwrap.dedent("""\
    def keys_of(d: dict[str, int]) -> list[str]:
        out: list[str] = []
        for k in d:
            out.append(k)
        return out

    d: dict[str, int] = {"a": 1}
    ks = keys_of(d)
    ks.append(7)
    print(len(d), len(ks), ks[1])
"""),
                 id="fresh_str_list_from_a_dict_param"),
    pytest.param(textwrap.dedent("""\
    a: list[int] = [1, 2]

    def of_a() -> list[int]:
        out: list[int] = []
        out.append(a[0])
        return out

    r = of_a()
    r.append("q")
    print(len(a), len(r), r[1])
"""),
                 id="fresh_list_from_a_module_list"),
    pytest.param(textwrap.dedent("""\
    def clone(xs: list[int]) -> list[int]:
        out: list[int] = []
        i = 0
        while i < len(xs):
            out.append(xs[i])
            i += 1
        return out

    a: list[int] = [1, 2]
    b = clone(a)
    b[1] = "w"
    print(a[1], b[1], len(b))
"""),
                 id="fresh_list_built_in_a_while"),
    pytest.param(textwrap.dedent("""\
    def pick(xs: list[int], n: int) -> list[int]:
        if n > 0:
            return [xs[0]]
        return [xs[1]]

    a: list[int] = [1, 2]
    b = pick(a, 1)
    b.append("p")
    print(len(a), len(b), b[1])
"""),
                 id="fresh_list_of_conditional_returns"),
    # a typed list slice: CPython's bounds (negative, out of range, a
    # step); the result is a new list, a str element copied into it
    pytest.param(textwrap.dedent("""\
    xs: list[int] = [0, 1, 2, 3, 4]
    print(xs[-3:-1], xs[1:100], xs[-100:2], xs[4:1], xs[::2], xs[4:0:-2])
    print(xs[:], xs[3:], xs[:2])
"""),
                 id="typed_slice_bounds"),
    pytest.param(textwrap.dedent("""\
    ws: list[str] = ["a", "b", "c"]
    ys = ws[1:]
    ys[0] += "!"
    print(ws[1], ys[0])
"""),
                 id="typed_slice_str_copies"),
    pytest.param(textwrap.dedent("""\
    fs: list[float] = [1.5, 2.5, 3.5]
    bs: list[bool] = [True, False, True]
    print(fs[::-1], bs[1:])
"""),
                 id="typed_slice_float_bool"),
    # base, lo and hi each once, left to right (C fixes no order between
    # a call's arguments; the bounds used to be read as written)
    pytest.param(textwrap.dedent("""\
    def base() -> list[int]:
        print("base")
        return [10, 11, 12]

    def lo() -> int:
        print("lo")
        return 1

    def hi() -> int:
        print("hi")
        return 3

    print(base()[lo():hi()])
"""),
                 id="typed_slice_operands_once"),
    # a str slice with the default hi bound read base->cp a second time:
    # s()[lo():] printed s()'s work twice
    pytest.param(textwrap.dedent("""\
    def s() -> str:
        print("base")
        return "abcd"

    def lo() -> int:
        print("lo")
        return 1

    print(s()[lo():])
"""),
                 id="str_slice_default_hi_once"),
    # a comprehension: the target is scoped to it (an outer name of the
    # same value survives), the conditions run in order, each once
    pytest.param(textwrap.dedent("""\
    i = 10
    xs = [i * 2 for i in range(3) if i > 0]
    print(i, xs)
"""),
                 id="comp_range_shadow"),
    pytest.param(textwrap.dedent("""\
    s = "aé𝄞b"
    print([c for c in s])
    print([c for c in s if c != "é"])
"""),
                 id="comp_over_str"),
    pytest.param(textwrap.dedent("""\
    ws = ["aa", "b"]
    print([w.upper() for w in ws], [len(w) for w in ws])
"""),
                 id="comp_over_str_list"),
    pytest.param(textwrap.dedent("""\
    w = "a"
    xs = [w for _ in range(2)]
    xs[0] += "!"
    print(w, xs[0], xs[1])
"""),
                 id="comp_target_owns_its_str"),
    pytest.param(textwrap.dedent("""\
    def keep(x: int) -> bool:
        print("k", x)
        return x % 2 == 0

    print([x for x in range(4) if keep(x)])
"""),
                 id="comp_conditions_left_to_right"),
    pytest.param(textwrap.dedent("""\
    def src() -> list[int]:
        print("src")
        return [1, 2]

    print([x * 2 for x in src()])
"""),
                 id="comp_iterable_once"),
    pytest.param(textwrap.dedent("""\
    print([[j for j in range(2)] for i in range(2)])
    xs: list[int] = [0, 1, 2, 3]
    print([x + 10 for x in xs[1:3]])
"""),
                 id="comp_nested"),
    pytest.param(textwrap.dedent("""\
    d = {"a": 1, "b": 2}
    print([k for k in d])
    print([v for v in d.values()])
    e = {3: "x", 1: "y"}
    print([k for k in e])
"""),
                 id="comp_over_dict"),
    pytest.param(textwrap.dedent("""\
    print({k % 2: k for k in range(4)})
    d = {"a": 1, "b": 2}
    print({k: k + "!" for k in d})
"""),
                 id="dict_comp"),
    pytest.param(textwrap.dedent("""\
    def key(k: int) -> int:
        print("k", k)
        return k

    def val(k: int) -> str:
        print("v", k)
        return "v" + str(k)

    print({key(k): val(k) for k in range(2)})
"""),
                 id="dict_comp_key_then_value"),
    pytest.param(textwrap.dedent("""\
    print({k % 3: k for k in range(6)})
"""),
                 id="dict_comp_overwrites_keep_position"),
    pytest.param(textwrap.dedent("""\
    print([None for _ in range(2)])
    print([(i, i + 1) for i in range(2)])
    print([[i] for i in range(2)])
"""),
                 id="comp_dynamic_elts"),
    pytest.param(textwrap.dedent("""\
    rows = [[1, 2], [3, 4]]
    print([row[0] for row in rows])
"""),
                 id="comp_over_list_of_lists"),
    pytest.param(textwrap.dedent("""\
    xs = [i for i in range(3)]
    xs[0] = 9
    xs.append(4)
    print(xs)
    print(f"{[i for i in range(2)]}")
"""),
                 id="comp_result_mutate_and_fmt"),
    # repr value forms (the 2026-11-28 battery-round entry's last
    # leftover): containers and a string with a quote, str() and an
    # f-string on a container)
    pytest.param(textwrap.dedent("""\
    print(repr([1, 2]), repr({"a": 1}), repr("x'y"), repr((1, 2)))
    print(str([1, "a"]), f"{[1, 2]}")
"""),
                 id="repr_value_forms"),
    # tuple assignment: the value once, then the names (a literal's
    # elements first, so a raising element binds nothing)
    pytest.param(textwrap.dedent("""\
    a, b = (1, 2)
    print(a, b, a + b)
    c, d = [3, 4]
    print(c, d)
    e, = [5]
    print(e)
"""),
                 id="tuple_assign_literals"),
    pytest.param(textwrap.dedent("""\
    ws = ["a", "b"]
    x, y = ws
    x += "!"
    print(ws[0], x, y)
"""),
                 id="tuple_assign_owns_its_str"),
    pytest.param(textwrap.dedent("""\
    def f() -> list[int]:
        return [5, 6]

    a, b = f()
    print(a, b)
    xs = [(1, 2), (3, 4)]
    u, v = xs[1]
    print(u, v)
"""),
                 id="tuple_assign_from_call_and_element"),
    pytest.param(textwrap.dedent("""\
    a, b = "xy"
    print(a, b)
    ys = []
    ys.append(7)
    ys.append(8)
    c, d = ys
    print(c, d)
"""),
                 id="tuple_assign_str_and_dynamic"),
    pytest.param(textwrap.dedent("""\
    xs = [1, 2, 3]
    a, b = xs
    print(a, b)
"""),
                 id="tuple_assign_runtime_mismatch"),
    pytest.param(textwrap.dedent("""\
    a = b = 2
    print(a, b)
    c = d = [3]
    c[0] = 9
    print(d[0])
"""),
                 id="multi_assign_names"),
    pytest.param(textwrap.dedent("""\
    def f():
        pass

    a = b = f()
    print(a, b)
    (c, d) = e = (1, 2)
    print(c, d, e)
"""),
                 id="multi_assign_none_and_tuple"),
    pytest.param(textwrap.dedent("""\
    def f() -> int:
        print("f")
        return 0

    def g() -> str:
        print("g")
        return "k"

    xs = [0]
    d = {"k": 0}
    xs[f()] = d[g()] = 5
    print(xs[0], d["k"])
"""),
                 id="multi_assign_order"),
    pytest.param(textwrap.dedent("""\
    xs = [1, 2, 3]
    del xs[1]
    print(xs)
    del xs[-1]
    print(xs)
"""),
                 id="delete_list"),
    pytest.param(textwrap.dedent("""\
    ws = ["a", "b"]
    del ws[0]
    print(ws)
"""),
                 id="delete_str_element"),
    pytest.param(textwrap.dedent("""\
    d = {"a": 1, "b": 2}
    del d["a"]
    print(len(d), d["b"])
    n = {1: "x", 2: "y"}
    del n[1]
    print(len(n), n[2])
"""),
                 id="delete_dict"),
    pytest.param(textwrap.dedent("""\
    d = {"a": 1}
    del d["z"]
    print(d)
"""),
                 id="delete_missing_key"),
    pytest.param(textwrap.dedent("""\
    xs = [1, 2]
    del xs[9]
    print(xs)
"""),
                 id="delete_out_of_range"),
    pytest.param(textwrap.dedent("""\
    a = []
    a.append(1)
    a.append(2)
    del a[0]
    print(len(a), a[0])
"""),
                 id="delete_dynamic_list"),
    pytest.param(textwrap.dedent("""\
    t = (1, 2)
    del t[0]
    print(t)
"""),
                 id="delete_tuple_is_a_type_error"),
    pytest.param(textwrap.dedent("""\
    s = "ab"
    del s[0]
    print(s)
"""),
                 id="delete_str_is_a_type_error"),
    pytest.param(textwrap.dedent("""\
    def f(c: bool) -> int:
        if c:
            a, b = (1, 2)
        return a

    print(f(False))
"""),
                 id="unbound_after_conditional_unpack"),
    # comprehension tuple targets and .items()
    pytest.param(textwrap.dedent("""\
    d = {"a": 1, "b": 2}
    print([(k, v) for k, v in d.items()])
    print([k + "=" + str(v) for k, v in d.items()])
    print([v for k, v in d.items()])
    print([k for k, v in d.items() if v > 1])
"""),
                 id="comp_items"),
    pytest.param(textwrap.dedent("""\
    d = {1: "x", 2: "y"}
    print([k * 2 for k, v in d.items()])
    print([pair for pair in d.items()])
    print([len(pair) for pair in d.items()])
"""),
                 id="comp_items_int_keys"),
    pytest.param(textwrap.dedent("""\
    pairs = [(1, 2), (3, 4)]
    print([a + b for a, b in pairs])
    print([(b, a) for a, b in pairs])
    rows = [[1, 2], [3, 4]]
    print([a * 10 + b for a, b in rows])
"""),
                 id="comp_tuple_targets"),
    pytest.param(textwrap.dedent("""\
    d = {"x": (1, 2), "y": (3, 4)}
    print([a + b for a, b in d.values()])
"""),
                 id="comp_values_tuple_targets"),
    pytest.param(textwrap.dedent("""\
    pairs = [(1, 2), (3, 4, 5)]
    print([a for a, b in pairs])
"""),
                 id="comp_tuple_target_bad_len"),
    # a for-loop tuple target: an element without an iteration is
    # CPython's TypeError naming its type. plen answered 0 for it, so a
    # None or a scalar element was a ValueError
    pytest.param(textwrap.dedent("""\
    xs = []
    xs.append(None)
    for a, b in xs:
        print(a, b)
"""),
                 id="for_tuple_target_none_element"),
    pytest.param(textwrap.dedent("""\
    xs = []
    xs.append(7)
    print("before")
    for a, b in xs:
        print(a, b)
"""),
                 id="for_tuple_target_scalar_element"),
    # a bare `tuple` annotation is the boxed kind a tuple literal has.
    # It fell through anno_type's unknown-name arm to "int", so every
    # use of the slot was refused ("cannot unpack a int value")
    pytest.param(textwrap.dedent("""\
    def f() -> tuple:
        return (1, 2)
    a, b = f()
    print(a + b)
"""),
                 id="tuple_return_annotation"),
    pytest.param(textwrap.dedent("""\
    def f(t: tuple) -> int:
        a, b = t
        return a + b
    x: tuple = (1, 2)
    print(f(x), x[0], x[-1])
"""),
                 id="tuple_annotation_local_and_param"),
    # `any` is a dynamic slot in the typed plane; the same string value
    # used to meet an int slot here
    pytest.param(textwrap.dedent("""\
    x: any = "s"
    print(x)
"""),
                 id="any_annotation"),
    # a list of str unpacks each element by codepoint, like `a, b = s`
    pytest.param(textwrap.dedent("""\
    print([a + b for a, b in ["ab"]])
    print([a for a, b in ["ab", "cd"]])
"""),
                 id="comp_tuple_target_over_str_elements"),
    pytest.param(textwrap.dedent("""\
    print([a for a, b in ["abc"]])
"""),
                 id="comp_tuple_target_over_str_too_long"),
    # a typed dict handed to an unannotated parameter takes the caller's
    # type: ir2c used to have no dynamic dict box and refused by name
    pytest.param(textwrap.dedent("""\
    def f(xs):
        return len(xs)
    d = {1: 2}
    print(f(d), f({3: 4}))
"""),
                 id="dict_argument_to_unannotated_param"),
    # a value that is no iterable, container or number only at run time:
    # CPython's TypeError. The dynamic loop ran zero times, len() printed
    # 0 and int()/float() answered 0 (2026-12-24)
    pytest.param(textwrap.dedent("""\
    def walk(n):
        for x in n:
            print(x)
        print("after")
    walk([1])
    walk(None)
    walk(5)
    """), id="rt_for_none"),
    pytest.param(textwrap.dedent("""\
    def f(n):
        return [x for x in n]
    print(f([1]))
    print(f(None))
    """), id="rt_comprehension_none"),
    pytest.param(textwrap.dedent("""\
    def f(n):
        return len(n)
    print(f("ab"), f((1, 2)))
    print(f(None))
    """), id="rt_len_none"),
    pytest.param(textwrap.dedent("""\
    def f(n):
        return int(n) + float(n)
    print(f(3), f("12"), f(True))
    print(f(None))
    """), id="rt_int_float_none"),
    pytest.param(textwrap.dedent("""\
    def f(n):
        return int(n, 16)
    print(f("1f"))
    print(f(None))
    """), id="rt_int_base_none"),
    pytest.param(textwrap.dedent("""\
    def f(n):
        return 1 in n
    print(f([1, 2]))
    print(f(None))
    """), id="rt_in_none"),
    pytest.param(textwrap.dedent("""\
    def f(n):
        return 1 in n
    print(f([1, 2]))
    print(f("ab"))
    """), id="rt_in_str_with_an_int"),
    pytest.param(textwrap.dedent("""\
    def f(n):
        return "a" in n
    print(f("ab"), f("bb"))
    """), id="rt_in_str_with_a_str"),
    pytest.param(textwrap.dedent("""\
    def f(n):
        print(n + 1)
        print(1 + n)
        print(n - 1, n * 2)
        print(n / 2, n // 2, n % 2)
        print(-n, +n)
    f(1)
    f(None)
    """), id="rt_none_operands"),
    pytest.param(textwrap.dedent("""\
    def f(n):
        print(n < 1)
    f(0)
    f(None)
    """), id="rt_none_lt"),
    pytest.param(textwrap.dedent("""\
    def f(n):
        xs = [1]
        xs += n
        print(xs)
    f([2])
    f(None)
    """), id="rt_list_aug_none"),
    # the values that do go through: a str, a list, a tuple in the
    # dynamic loop, `in` on them, the numbers in int()/float()
    pytest.param(textwrap.dedent("""\
    def f(n):
        out = []
        for x in n:
            out.append(x)
        return out, len(n), 1 in n
    print(f([1, 2]), f((1, 2)))
    print(f("ab"))
    print(int("12", 16), int(3.9), float("2.5"), int(True), float(False))
    """), id="rt_dynamic_values_that_go_through"),
]


@pytest.mark.parametrize("program", PROGRAMS)
def test_ir2c_matches_cpython(ir2c_bin, program, tmp_path):
    py, si = tmp_path / "p.py", tmp_path / "p.si"
    for path in (py, si):
        path.write_text(program)
    ref = subprocess.run([sys.executable, str(py)], capture_output=True,
                         text=True, timeout=60)
    _assert_same(_through_ir2c(ir2c_bin, si, tmp_path), ref)


# The words of a failure at run time are CPython's too (the class alone
# is compared for the programs above): "unsupported operand type(s) for
# +" named neither operand, the comparison said "unsupported
# comparison", `x in n` said "argument is not iterable" (2026-12-24)
RUN_TIME_WORDS = [
    ("for x in None", "TypeError: 'NoneType' object is not iterable",
     "def f(n):\n    for x in n:\n        print(x)\nf(None)\n"),
    ("for x in 5", "TypeError: 'int' object is not iterable",
     "def f(n):\n    for x in n:\n        print(x)\nf([1])\nf(5)\n"),
    ("len(None)", "TypeError: object of type 'NoneType' has no len()",
     "def f(n):\n    return len(n)\nf(None)\n"),
    ("int(None)",
     "TypeError: int() argument must be a string, a bytes-like object or "
     "a real number, not 'NoneType'",
     "def f(n):\n    return int(n)\nf(None)\n"),
    ("float(None)",
     "TypeError: float() argument must be a string or a real number, "
     "not 'NoneType'",
     "def f(n):\n    return float(n)\nf(None)\n"),
    ("None + 1",
     "TypeError: unsupported operand type(s) for +: 'NoneType' and 'int'",
     "def f(n):\n    return n + 1\nf(None)\n"),
    ("1 + None",
     "TypeError: unsupported operand type(s) for +: 'int' and 'NoneType'",
     "def f(n):\n    return 1 + n\nf(None)\n"),
    ("None * 2",
     "TypeError: unsupported operand type(s) for *: 'NoneType' and 'int'",
     "def f(n):\n    return n * 2\nf(None)\n"),
    ("True + None",
     "TypeError: unsupported operand type(s) for +: 'bool' and 'NoneType'",
     "def f(n):\n    return True + n\nf(None)\n"),
    ("None < 1",
     "TypeError: '<' not supported between instances of 'NoneType' "
     "and 'int'",
     "def f(n):\n    return n < 1\nf(None)\n"),
    ("1 <= None",
     "TypeError: '<=' not supported between instances of 'int' and "
     "'NoneType'",
     "def f(n):\n    return 1 <= n\nf(None)\n"),
    ("[1] < 'a'",
     "TypeError: '<' not supported between instances of 'list' and 'str'",
     "def f(n):\n    return [1] < n\nf('a')\n"),
    ("-None", "TypeError: bad operand type for unary -: 'NoneType'",
     "def f(n):\n    return -n\nf(None)\n"),
    ("1 in None", "TypeError: argument of type 'NoneType' is not iterable",
     "def f(n):\n    return 1 in n\nf(None)\n"),
    ("1 in 'ab'",
     "TypeError: 'in <string>' requires string as left operand, not int",
     "def f(n):\n    return 1 in n\nprint(f([1, 2]))\nf('ab')\n"),
    ("[1] += None",
     "TypeError: 'NoneType' object is not iterable",
     "def f(n):\n    xs = [1]\n    xs += n\nf(None)\n"),
]


@pytest.mark.parametrize("shape,words,src", RUN_TIME_WORDS,
                         ids=[w[0] for w in RUN_TIME_WORDS])
def test_ir2c_says_what_cpython_says(ir2c_bin, shape, words, src, tmp_path):
    py, si = tmp_path / "p.py", tmp_path / "p.si"
    for path in (py, si):
        path.write_text(src)
    ref = subprocess.run([sys.executable, str(py)], capture_output=True,
                         text=True, timeout=60)
    assert ref.returncode != 0 and words in ref.stderr.splitlines()[-1], (
        ref.stderr[-400:])
    run = _through_ir2c(ir2c_bin, si, tmp_path)
    assert run[0] == ref.returncode, run[2][-400:]
    mine = [line for line in run[2].splitlines() if line.strip()][-1]
    assert mine == words, (shape, mine, ref.stderr[-400:])


# Silu record classes: the implicit constructor is not Python, so the
# reference interpreter answers first
RECORD_PROGRAMS = [
    pytest.param(textwrap.dedent("""\
    class C:
        x: int
        def get(self) -> int:
            return self.x * 2
        def add(self, n: int) -> int:
            return self.x + n
        def both(self, a: int, b: int) -> int:
            return self.x * 100 + a * 10 + b
    c = C(3)
    print(c.get(), c.x)
    c.x = 5
    print(c.get(), c.add(1), c.add(n=2), c.both(1, 2), c.both(b=3, a=4), c.both(1, b=2))
    def make(n: int) -> C:
        print("make", n)
        return C(n)
    def arg(n: int) -> int:
        print("arg", n)
        return n
    print(make(7).add(arg(1)), make(1).get())
"""),
                 id="rec_methods"),
    pytest.param(textwrap.dedent("""\
    class Node:
        kind: int
        value: float
        left: Node
        right: Node
    def ev(n: Node) -> float:
        if n.kind == 1:
            return n.value
        if n.right is None:
            return -ev(n.left)
        return ev(n.left) - ev(n.right)
    print(ev(Node(2, 0.0, Node(1, 3.0, None, None), None)))
    print(ev(Node(2, 0.0, Node(1, 3.0, None, None), Node(1, 1.0, None, None))))
    x = Node(1, 2.5, None, None)
    print(x.left is None, x.left is not None, x.left == None, x.left != None)
    xs = [x, None]
    print(xs[1] is None, xs[0] is None)
"""),
                 id="mix6"),
    # a record class that is merely NAMED JValue: the backend mistook it
    # for the JSON-tree class the self-hosted sources declare and emitted
    # its bridge to the dynamic layer, which reads fields this class does
    # not have (clang: no member named 'kind' in 'struct JValue')
    pytest.param(textwrap.dedent("""\
    class JValue:
        s: str
        arr: list[JValue]
    def jstr(v: str) -> JValue:
        return JValue(v, None)
    def jarr(items: list[JValue]) -> JValue:
        return JValue('', items)
    def tag(node: JValue) -> str:
        head: JValue = node.arr[0]
        return head.s
    def widen(node: JValue, n: int) -> JValue:
        if n == 0:
            return node
        grown: JValue = jarr([jstr(tag(node) + '!'), node.arr[0]])
        return widen(grown, n - 1)
    a: JValue = jstr('a')
    print(tag(jarr([a, jstr('bc')])))
    print(tag(widen(jarr([jstr('x')]), 3)))
    xs = [jstr('u'), jstr('v')]
    print(tag(jarr(xs)))
"""),
                 id="record_named_jvalue"),
    # a method that changes a dynamic list given for its typed parameter:
    # the receiver (a record whose fields are scalars) keeps the callee in
    # the typed world
    pytest.param(textwrap.dedent("""\
    class Counter:
        n: int

        def push_all(self, ys: list[int]):
            ys.append(self.n)
            self.n += 1

    c = Counter(4)
    a = []
    c.push_all(a)
    c.push_all(a)
    print(a, c.n)
"""),
                 id="rec_dyn_list_method"),
    pytest.param(textwrap.dedent("""\
    class Bag:
        xs: list[int]
        n: int

        def fill(self, ys: list[int], k: int):
            i = 0
            while i < k:
                ys.append(self.n)
                self.xs.append(i)
                i += 1

    b = Bag([], 7)
    a = []
    b.fill(a, 3)
    print(a, b.xs)
"""),
                 id="rec_dyn_list_typed_field_callee"),
]


@pytest.mark.parametrize("program", RECORD_PROGRAMS)
def test_ir2c_matches_interpret(ir2c_bin, program, tmp_path):
    si = tmp_path / "p.si"
    si.write_text(program)
    ref = subprocess.run([sys.executable, "-m", "silu", "interpret", str(si)],
                         capture_output=True, text=True, timeout=120, cwd=REPO)
    assert ref.returncode == 0, ref.stderr
    _assert_same(_through_ir2c(ir2c_bin, si, tmp_path), ref)


def test_ir2c_refuses_match_as_subpattern(ir2c_bin, tmp_path):
    si = tmp_path / "p.si"
    si.write_text(textwrap.dedent("""\
        def f(x: int) -> int:
            match x:
                case 0 as a:
                    return a
                case _:
                    return 1
        print(f(0))
    """))
    ir_json = tmp_path / "p.ir.json"
    gen = subprocess.run(
        [sys.executable, "-m", "silu", "ir", str(si), "--output", str(ir_json),
         "--format", "json"],
        capture_output=True, text=True, cwd=REPO)
    assert gen.returncode == 0, gen.stderr
    to_c = subprocess.run([ir2c_bin], input=ir_json.read_text(),
                          capture_output=True, text=True, timeout=120)
    assert to_c.returncode != 0
    assert "match_as with sub-pattern" in (to_c.stdout + to_c.stderr)


def test_ir2c_refuses_shapes_with_no_dynamic_value_form(ir2c_bin, tmp_path):
    """Correct Python the C runtime has no representation for: a typed
    dict where a dynamic value is needed (there is no dynamic dict box -
    tag 5 is a list, tag 6 a tuple) and unpacking a dict (its keys, in
    insertion order). The backend refuses by name instead of emitting
    approximate bytes. Adding a dynamic dict turns these red on purpose,
    so the assertions can be rewritten with the new answer."""
    cases = [
        ('def f(xs):\n    return len(xs)\n'
         'print(f({1: 2}), f({"x": 1, "y": 2}))\n',
         "no dynamic form for a dict:I:int value"),
        ('a, b = {"x": 1, "y": 2}\nprint(a, b)\n',
         "cannot unpack a dict:S:int value"),
    ]
    for program, words in cases:
        si = tmp_path / "p.si"
        si.write_text(textwrap.dedent(program))
        rc, text = _ir2c_verdict(ir2c_bin, si, tmp_path)
        assert rc != 0, program
        assert words in text, (program, text[-400:])


# A dynamic list handed to a typed list parameter is unboxed into a copy,
# and the copy is written back into the caller's list after the call.
# That is exact only while the callee cannot meet the caller's list a
# second time (its two views of one object could not be kept in order)
# and does not keep its copy (Python has one list there). Each program
# here is correct Python; the backend refuses it by name.
HANDOFF_REFUSALS = [
    pytest.param(textwrap.dedent("""\
        def g(ys: list[int]):
            ys.append(2)
            return ys
        a = []
        b = g(a)
        print(a, b, a is b)
    """), "lets that copy outlive the call", id="copy_returned"),
    pytest.param(textwrap.dedent("""\
        class Cell:
            keep: list[int]

        def g(ys: list[int]):
            ys.append(2)
            c = Cell([])
            c.keep = ys

        a = []
        g(a)
        print(a)
    """), "lets that copy outlive the call", id="copy_stored_in_a_field"),
    pytest.param(textwrap.dedent("""\
        def g(ys: list[int], k: int):
            if k:
                ys = [9]
            ys.append(1)
            return ys

        a = []
        print(g(a, 0), a)
        print(g(a, 1), a)
    """), "lets that copy outlive the call", id="copy_maybe_returned"),
    pytest.param(textwrap.dedent("""\
        a = []

        def g(ys: list[int]):
            ys.append(1)
            print(a)

        a.append(0)
        g(a)
        print(a)
    """), "changes it and also evaluates a dynamic value",
                 id="reads_the_callers_list_again"),
    pytest.param(textwrap.dedent("""\
        a = []

        def g(ys: list[int]):
            a.append(5)
            ys.append(1)

        g(a)
        print(a)
    """), "changes it and also evaluates a dynamic value",
                 id="changes_the_callers_list_again"),
    pytest.param(textwrap.dedent("""\
        a = []

        def peek():
            print(a)

        def g(ys: list[int]):
            ys.append(1)
            peek()

        g(a)
        print(a)
    """), "changes it and also evaluates a dynamic value",
                 id="meets_it_in_a_function_it_calls"),
    pytest.param(textwrap.dedent("""\
        class Box:
            items: object

            def poke(self):
                self.items.append(5)

        holder = Box([])

        def g(ys: list[int]):
            ys.append(1)
            holder.poke()

        g(holder.items)
        print(holder.items)
    """), "changes it and also evaluates a dynamic value",
                 id="meets_it_through_a_field"),
    pytest.param(textwrap.dedent("""\
        def g(ys: list[int], zs):
            ys.append(1)
            zs.append(2)

        a = []
        b = []
        g(a, b)
        print(a, b)
    """), "changes it and also evaluates a dynamic value",
                 id="another_dynamic_parameter"),
]


def _ir2c_verdict(ir2c_bin, si, tmp_path):
    """(exit code, everything ir2c printed) for one program."""
    ir_json = tmp_path / "p.ir.json"
    gen = subprocess.run(
        [sys.executable, "-m", "silu", "ir", str(si), "--output", str(ir_json),
         "--format", "json"],
        capture_output=True, text=True, cwd=REPO)
    assert gen.returncode == 0, gen.stderr
    to_c = subprocess.run([ir2c_bin], input=ir_json.read_text(),
                          capture_output=True, text=True, timeout=120)
    return to_c.returncode, to_c.stdout + to_c.stderr


@pytest.mark.parametrize("program,words", HANDOFF_REFUSALS)
def test_ir2c_refuses_a_callee_that_cannot_be_one_list(ir2c_bin, program,
                                                       words, tmp_path):
    """Refused before any C is written, naming the function and the
    reason. The program itself is one the reference plane runs."""
    py, si = tmp_path / "p.py", tmp_path / "p.si"
    for path in (py, si):
        path.write_text(program)
    if "class " in program:
        # a record class: the reference interpreter
        ref = subprocess.run([sys.executable, "-m", "silu", "interpret", str(si)],
                             capture_output=True, text=True, timeout=120, cwd=REPO)
    else:
        ref = subprocess.run([sys.executable, str(py)], capture_output=True,
                             text=True, timeout=60)
    assert ref.returncode == 0, ref.stderr
    rc, text = _ir2c_verdict(ir2c_bin, si, tmp_path)
    assert rc != 0, "ir2c compiled a program whose callee cannot be one list with its caller:\n" + text[-400:]
    assert "ir2c: cannot pass a dynamic list to 'g' for its parameter 'ys'" in text, text[-400:]
    assert words in text, text[-400:]


def test_ir2c_refuses_the_comprehension_shapes_it_cannot_lower(ir2c_bin,
                                                               tmp_path):
    """A set has no lowering at all (a set literal is refused the same
    way); tuple targets and .items() are supported now (the tests above).
    The program itself is valid Python; the refusal is by name - never
    bytes."""
    cases = [
        ("xs = {i for i in range(3)}\nprint(len(xs))\n",
         "set comprehensions are not supported"),
    ]
    py, si = tmp_path / "p.py", tmp_path / "p.si"
    for program, words in cases:
        py.write_text(program)
        si.write_text(program)
        ref = subprocess.run([sys.executable, str(py)], capture_output=True,
                             text=True, timeout=60)
        assert ref.returncode == 0, ref.stderr
        rc, text = _ir2c_verdict(ir2c_bin, si, tmp_path)
        assert rc != 0, "ir2c accepted a shape it cannot lower:\n" + text[-400:]
        assert words in text, text[-400:]


def test_ir2c_refuses_the_unpack_shapes_it_cannot_lower(ir2c_bin, tmp_path):
    """A statically known mismatched literal, a non-iterable right side,
    and a tuple target over a typed int list are refused by name - the
    first two used to be a runtime crash in the typed planes, never a
    wrong answer here."""
    cases = [
        ("a, b = (1, 2, 3)\nprint(a, b)\n",
         "too many values to unpack (expected 2)"),
        ("a, b = 5\nprint(a, b)\n", "cannot unpack a int value"),
        ("xs: list[int] = [1, 2]\nprint([a for a, b in xs])\n",
         "a comprehension tuple target needs pairs"),
    ]
    si = tmp_path / "p.si"
    for program, words in cases:
        si.write_text(program)
        rc, text = _ir2c_verdict(ir2c_bin, si, tmp_path)
        assert rc != 0, "ir2c accepted a shape it cannot lower:\n" + text[-400:]
        assert words in text, text[-400:]


def test_ir2c_a_mixed_answer_keeps_the_callers_list(ir2c_bin, tmp_path):
    """A function whose answers mix a container it builds itself with one
    the caller may reach another way has no single right box: the view is
    the box that keeps the shared branch's identity (`b = f(a, 1);
    b.append(3)` changes a). The fresh branch then takes no other element
    kind - appending a str is a loud TypeError, never a silent wrong
    answer (a copy of the shared branch would leave `a` unchanged)."""
    head = textwrap.dedent("""\
    def f(xs: list[int], n: int) -> list[int]:
        if n > 0:
            return xs
        return [0]

    a: list[int] = [1, 2]
    b = f(a, 1)
""")
    py, si = tmp_path / "p.py", tmp_path / "p.si"
    shared = head + "b.append(3)\nprint(len(a), len(b))\n"
    py.write_text(shared)
    si.write_text(shared)
    ref = subprocess.run([sys.executable, str(py)], capture_output=True,
                         text=True, timeout=60)
    assert ref.returncode == 0, ref.stderr
    _assert_same(_through_ir2c(ir2c_bin, si, tmp_path), ref)
    foreign = head + 'b.append("x")\nprint(len(a), len(b))\n'
    py.write_text(foreign)
    si.write_text(foreign)
    rc, out, err = _through_ir2c(ir2c_bin, si, tmp_path)
    assert rc != 0, out
    assert "an int is required, got str" in (out + err), (out, err)


def test_ir2c_refuses_one_list_for_two_list_parameters_at_run_time(ir2c_bin,
                                                                   tmp_path):
    """Which arguments are the same list is not known at compile time:
    the C carries a check and stops loudly before the call."""
    program = textwrap.dedent("""\
        def g(ys: list[int], zs: list[int]):
            ys.append(1)
            print(len(zs))

        a = []
        g(a, a)
        print(a)
    """)
    py, si = tmp_path / "p.py", tmp_path / "p.si"
    for path in (py, si):
        path.write_text(program)
    ref = subprocess.run([sys.executable, str(py)], capture_output=True,
                         text=True, timeout=60)
    assert (ref.returncode, ref.stdout) == (0, "1\n[1]\n"), (ref.returncode, ref.stdout, ref.stderr)
    rc, out, err = _through_ir2c(ir2c_bin, si, tmp_path)
    assert rc == 1, (rc, out, err)
    assert out == "", out
    assert "ir2c: 'g' is called with one and the same dynamic list" in err, err


def test_ir2c_refuses_to_change_a_list_a_typed_value_keeps(ir2c_bin,
                                                          tmp_path):
    """A dynamic value that is a typed list (`d: object = xs`) is a box
    wrapping the typed list's own storage: a typed name for the same
    list would be a second view of it again. The C carries a check and
    stops loudly before the call."""
    program = textwrap.dedent("""\
        def g(ys: list[int], zs: list[list[int]]) -> int:
            ys.append(1)
            return len(zs)

        xs: list[list[int]] = []
        d: object = xs
        print(g(d, xs), len(xs))
    """)
    py, si = tmp_path / "p.py", tmp_path / "p.si"
    for path in (py, si):
        path.write_text(program)
    ref = subprocess.run([sys.executable, str(py)], capture_output=True,
                         text=True, timeout=60)
    assert (ref.returncode, ref.stdout) == (0, "1 1\n"), (ref.returncode, ref.stdout, ref.stderr)
    rc, out, err = _through_ir2c(ir2c_bin, si, tmp_path)
    assert rc == 1, (rc, out, err)
    assert out == "", out
    assert "ir2c: the dynamic list passed for a typed list parameter only wraps the list of a typed value" in err, err
