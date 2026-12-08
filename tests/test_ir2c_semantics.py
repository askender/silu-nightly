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

Every program runs on a reference first - CPython, or for a record
class (whose implicit constructor is not Python) the reference
interpreter - and that run (exit code, stdout, and for a program that
raises the error class on stderr) is the only source of the expected
answer. A refusal by ir2c, or a C file clang rejects, fails the test:
these shapes are exactly the ones it has to compile.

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
]


@pytest.mark.parametrize("program", PROGRAMS)
def test_ir2c_matches_cpython(ir2c_bin, program, tmp_path):
    py, si = tmp_path / "p.py", tmp_path / "p.si"
    for path in (py, si):
        path.write_text(program)
    ref = subprocess.run([sys.executable, str(py)], capture_output=True,
                         text=True, timeout=60)
    _assert_same(_through_ir2c(ir2c_bin, si, tmp_path), ref)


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
