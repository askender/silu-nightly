"""Semantics gate: compiled Silu must agree with CPython.

The parity gates pin BYTES between the compiler's own planes - they
prove the planes agree, not that any of them is right. In 2026-11 a
304-probe sweep found ~20 ways for `silu build` to accept a program and
produce a wrong answer or a segfault while every byte gate was green:
`a, b = b, a` on strings, `"hello".count("l")`, `print([None])`, `2 ** 3`
with runtime operands, `range(0, 10, 3)`, keyword arguments, ...

Every case here is plain Python, so the expected output is produced by
CPython when the test runs - never hand-written (STATUS lesson 1: hand
written expectations were wrong four times). `MUST_REJECT` cases are
constructs the language does not support: the contract is a loud
compile-time error, not a silently different program.

Each case runs on two planes. The converter ships twice - as the Python
module behind `silu build` and as the Silu twin that builds `siluc1` - and
a gate on one plane cannot tell whether the other kept up.
"""

import os
import subprocess
import sys
import tempfile

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SILUC1 = os.path.join(REPO, "siluc1")


def _build_and_run(src: str, stdin: str = None):
    """(rc, stdout) of `silu build` + run; (None, message) on a build
    error."""
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "p.si")
        bin_ = os.path.join(td, "p")
        with open(path, "w") as h:
            h.write(src)
        r = subprocess.run([sys.executable, "-m", "silu", "build", path,
                            "-o", bin_], capture_output=True, text=True,
                           cwd=REPO, timeout=300)
        if r.returncode != 0:
            return None, (r.stderr + r.stdout).strip().split("\n")[-1]
        r = subprocess.run([bin_], input=stdin, capture_output=True,
                           text=True, timeout=60)
        return r.returncode, r.stdout


def _ensure_siluc1():
    """The self-hosted plane binaries (gitignored build artifacts),
    rebuilt from source when missing or older than ANY of their sources -
    the .si files and the converter's .py sources alike
    (tools/selfhost_build.py keeps the dependency lists).

    This looked at selfhost/*.si alone. After a converter-source edit the
    self-hosted cells then ran the previous siluc1 and answered green
    twice on code that was still broken (2026-12-06, the list hand-off
    miscompile: its pins passed on a stale binary).
    """
    sys.path.insert(0, os.path.join(REPO, "tools"))
    import selfhost_build
    selfhost_build.ensure_siluc()


def _selfhosted_and_run(src: str, stdin: str = None):
    """(rc, stdout) of the self-hosted compiler's .ll through clang, then
    run; (None, message) when the self-hosted plane refuses the program."""
    _ensure_siluc1()
    with tempfile.TemporaryDirectory() as td:
        ll = os.path.join(td, "p.ll")
        bin_ = os.path.join(td, "p")
        r = subprocess.run([SILUC1], input=src, capture_output=True,
                           text=True, cwd=REPO, timeout=600)
        if r.returncode != 0:
            return None, (r.stdout + r.stderr).strip().split("\n")[-1]
        with open(ll, "w") as h:
            h.write(r.stdout)
        c = subprocess.run(["clang", "-O1", ll, "-lm", "-o", bin_],
                           capture_output=True, text=True, timeout=300)
        if c.returncode != 0:
            return None, "clang: " + c.stderr.strip().split("\n")[-1]
        r = subprocess.run([bin_], input=stdin, capture_output=True,
                           text=True, timeout=60)
        return r.returncode, r.stdout


def _plane(plane: str):
    return {"python": _build_and_run, "selfhosted": _selfhosted_and_run}[plane]


def _cpython(src: str, stdin: str = None):
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "p.py")
        with open(path, "w") as h:
            h.write(src)
        r = subprocess.run([sys.executable, path], input=stdin,
                           capture_output=True, text=True, timeout=60)
        return r.returncode, r.stdout


def _interp(src: str):
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "p.si")
        with open(path, "w") as h:
            h.write(src)
        r = subprocess.run([sys.executable, "-m", "silu", "interpret", path],
                           stdin=subprocess.DEVNULL, capture_output=True,
                           text=True, cwd=REPO, timeout=120)
        return r.returncode, r.stdout


PLANES = ["python", "selfhosted"]

# (id, source) - stdout must equal CPython's byte for byte
MATCH_CPYTHON = [
    # --- integer pow: the exactness guard was inverted, and the libc
    # detour rounded every result above 2**53
    ("pow_runtime_exponent",
     "a = 2\nb = 3\nprint(a ** b, 5 ** 2, 3 ** 0, 0 ** 0, (-2) ** 3, 1 ** 1000)\n"),
    ("pow_exact_beyond_double",
     "x = 7\nn = 22\nprint(x ** n, 3 ** 39, (-3) ** 39, 10 ** 18, 2 ** 62, (-2) ** 63)\n"),
    ("pow_in_loops_and_calls",
     "def pw(x: int, n: int) -> int:\n    return x ** n\n"
     "t = 0\nfor i in range(12):\n    t += 2 ** i\n"
     "print(pw(2, 10), pw(-3, 3), pw(0, 5), t, (2 ** 3) ** 2, 2 ** 3 ** 2)\n"),
    # --- range: the third argument was dropped silently
    ("range_step_literals",
     "out = []\nfor i in range(0, 10, 3):\n    out.append(i)\n"
     "for i in range(10, 0, -3):\n    out.append(i)\n"
     "for i in range(0, 0, 2):\n    out.append(-1)\n"
     "for i in range(10, 5, -1):\n    out.append(i)\nprint(out)\n"),
    ("range_step_variables",
     "n = 2\nm = -3\nout = []\nfor i in range(1, 8, n):\n    out.append(i)\n"
     "for i in range(10, 0, m):\n    out.append(i)\nprint(out)\n"),
    ("range_one_and_two_args_unchanged",
     "out = []\nfor i in range(4):\n    out.append(i)\n"
     "for i in range(2, 6):\n    out.append(i)\nprint(out)\n"),
    ("range_as_value_folded",
     "a = list(range(3))\nprint(a, len(a), len(range(10)), len(range(3, 12, 2)), "
     "len(range(10, 0, -3)), list(range(0)), list(range(10, 0, -2)))\n"),
    # --- tuple assignment: strings were stored from freed memory
    ("tuple_swap_strings",
     'a = "ab"\nb = "cd"\na, b = b, a\nprint(a, b)\n'
     'a, b = b + "1", a + "2"\nprint(a, b)\n'),
    ("tuple_rotate_strings",
     'a = "ab"\nb = "cd"\nc = "ef"\na, b, c = c, a, b\nprint(a, b, c)\n'
     'a, b, c = c, a, b\nprint(a, b, c)\n'),
    ("tuple_swap_in_function_and_annotated",
     'def f() -> None:\n    s = "s1"\n    t = "s2"\n    s, t = t, s\n'
     '    print(s, t, len(s), len(t))\nf()\n'
     'p: str = "p"\nq: str = "q"\np, q = q, p\nprint(p, q)\n'),
    ("tuple_assign_mixed_kinds",
     'x, y = "x", "y"\nm, n = 1, "m"\nm, n = n, m\n'
     'u, v = ["w", "z"]\nu += "!"\nprint(x, y, m, n, u, v)\n'),
    ("tuple_unpack_from_call",
     "def f() -> list:\n    return [1, 'x']\na, b = f()\nprint(a, b)\n"),
    # --- a, b = <iterable> unpacks what `for` iterates: a dict by its
    # keys, a str by code points. The arm subscripted with ints instead
    # (KeyError for the key 0; "hé" counted 3 bytes for 2 characters)
    ("tuple_unpack_dict_keys",
     'd = {"x": 1, "y": 2}\na, b = d\nprint(a, b)\ny, x = {"x": 1, "y": 2}\n'
     'print(x, y)\n'),
    ("tuple_unpack_dict_from_typed_dict",
     'd: dict[str, int] = {"x": 1, "y": 2}\na, b = d\nprint(a + b)\n'),
    ("tuple_unpack_dict_from_call",
     'def f():\n    return {10: "a", 20: "b"}\na, b = f()\nprint(a + b)\n'),
    ("tuple_unpack_str_code_points",
     's = "héllo wörld"\na, b, c = s[:3]\nprint(a, b, c)\n'),
    # --- a name the unpack rebinds takes its element like any other
    # assignment: two kinds make it dynamic. The kind walk let a float,
    # int or str slot stand (7.0 for 7; a TypeError on a valid program)
    ("tuple_unpack_rebinds_float_name",
     "p = 0.5\np, q = 3, 4\nprint(p + q)\n"),
    ("tuple_unpack_rebinds_in_function",
     "def f(xs):\n    p = 0.5\n    p, q = xs\n    return p + q\nprint(f([3, 4]))\n"),
    ("tuple_unpack_int_name_takes_float",
     "p = 1\nq = 1\np, q = [3.5, 4]\nprint(p + q)\n"),
    ("tuple_unpack_str_name_takes_int",
     'p = "s"\nq = "t"\np, q = [3, 4]\nprint(p + q)\n'),
    ("chained_assign_rebinds_float_name",
     "p = 0.5\nq = 0\np = q = 3\nprint(p + q)\n"),
    # --- for a, b in <iterable>: every element is unpacked like a tuple
    # assignment. A dict element answered KeyError (the loop subscripted
    # with ints), and the reference interpreter refused every str and
    # dict element
    ("for_unpack_dict_elements",
     'for a, b in [{"k": 1, "j": 2}]:\n    print(a, b)\n'),
    ("for_unpack_str_elements",
     'for a, b in ["ab", "hé"]:\n    print(a, b)\n'),
    ("for_unpack_dict_items_pairs",
     'd = {"k": 1, "j": 2}\nfor a, b in d.items():\n    print(a, b)\n'),
    ("comp_unpack_dict_elements",
     'print([a + b for a, b in [{"k": 1, "j": 2}]])\n'),
    # --- count / index: the boxed method map is keyed by NAME only
    ("str_count",
     's = "ababab"\nprint(s.count("a"), s.count("z"), s.count("ab"), s.count(""), '
     's.count("abc"))\nprint("hello".count("l"), "".count(""), "aaa".count("aa"))\n'
     't = "日本語日本"\nprint(t.count("日"), t.count("本語"), t.count(""), len(t))\n'
     'u = "héllo"\nprint(u.count("é"), u.count("l"))\n'),
    ("str_count_dynamic_receiver",
     'def get() -> object:\n    return "hello"\n\nd = get()\nprint(d.count("l"), d.count("z"))\n'),
    ("typed_list_count_index",
     "li: list[int] = [1, 2, 2, 3]\nprint(li.count(2), li.count(9), li.index(3), li.index(1))\n"
     "lf: list[float] = [1.5, 2.5, 1.5]\nprint(lf.count(1.5), lf.index(2.5))\n"
     'ls: list[str] = ["ab", "cd", "ab"]\nprint(ls.count("ab"), ls.index("cd"), ls.count("zz"))\n'
     's = "cd"\nprint(ls.count(s), ls.index(s))\n'),
    ("list_count_untyped_unchanged",
     "l = [1, 2, 2, 3]\nprint(l.count(2), l.count(9), ['a', 'b', 'a'].count('a'))\n"),
    # --- containers holding None: the element printer read a null tag
    ("print_none_in_containers",
     "print([None])\nprint({'k': None})\nprint([None, 1], {'a': [None]}, [[None], [1]])\n"
     "print([1, 'a', 2.5, True, None, [2], {'k': 1}])\n"),
    ("print_typed_object_list_with_none",
     "os: list[object] = [1, 'a', None]\nprint(os)\n"),
    # --- dict[str, str]: boxing one (print) was a bare KeyError
    ("print_str_valued_dict",
     'd: dict[str, str] = {"k": "a"}\nprint(d, len(d))\ne: dict[str, str] = {}\nprint(e)\n'
     'd["j"] = "b"\nprint(d, d["j"], len(d))\n'),
    ("print_every_typed_dict_family",
     "a: dict[int, int] = {1: 2}\nb: dict[int, float] = {1: 1.5}\n"
     'c: dict[str, int] = {"a": 1}\nd: dict[str, float] = {"a": 1.5}\n'
     'e: dict[str, str] = {"a": "x"}\nprint(a, b, c, d, e)\n'),
    # --- keyword arguments were dropped on the floor: f(b=3, a=4) was
    # a zero-argument call that printed 0
    ("keyword_arguments_bound_by_name",
     "def f(a: int, b: int) -> int:\n    return a * 10 + b\n"
     "print(f(1, 2), f(b=3, a=4), f(5, b=6), f(a=1, b=2), f(b=9, a=1))\n"),
    ("keyword_arguments_str_params",
     "def g(name: str, n: int) -> str:\n    return name + ':' + str(n)\n"
     "print(g(n=3, name='x'), g('y', n=4), g(name='z', n=5))\n"),
    ("dict_keyword_constructor",
     "d = dict(a=1, b=2)\nprint(d, d['a'], d['b'], len(d))\n"),
    ("print_separator",
     'print("a", "b", sep="")\nprint("a", "b", sep="-")\n'
     'print("x", end="")\nprint("y")\nprint(1, 2.5, [1], sep=" | ")\n'),
    # --- a '%' in the sep/end literal went to printf as a format with
    # no value: `end="%d\n"` printed a register, `sep="%s"` died
    # reading one (2026-12-23; the literal prints through %.*s now).
    # The oracle honours `end` and bails on any `sep=`
    ("print_end_percent",
     'print(1, end="%d\\n")\nprint(2, end="%%")\nprint("done", end="!\\n")\n'),
    ("print_separator_percent",
     'print(1, 2, sep="%s")\nprint(100, "%", sep="%d")\n'
     'print(3, 4, sep="%%")\nprint("plain")\n'),
    # --- a dict mutated under its own loop. The typed loop hoisted
    # table/keys/vals once: a store in the body that reindexed the table
    # left it walking freed arrays (values skipped, then a segfault) - and
    # it walked the hash table, not the insertion order CPython shows
    ("typed_dict_iteration_insertion_order",
     "d: dict[int, int] = {}\nd[5] = 50\nd[1] = 10\nd[3] = 30\nd[9] = 90\n"
     "for k in d:\n    print(k, d[k])\nprint(d)\ndel d[1]\nd[7] = 70\ndel d[3]\n"
     "for k, v in d.items():\n    print(k, v)\n"
     "for v in d.values():\n    print(v)\nprint(d)\n"),
    ("typed_dict_update_values_in_loop",
     "d: dict[int, int] = {}\ni = 0\nwhile i < 60:\n    d[i] = i\n    i += 1\n"
     "for k in d:\n    d[k] = k * 2\nprint(d[0], d[17], d[59], len(d))\n"
     'e: dict[str, int] = {"b": 2, "a": 1}\nfor w in e:\n    e[w] = e[w] * 10\n'
     'print(e, e["a"], e["b"])\n'),
    ("typed_dict_growth_keeps_insertion_order",
     "d: dict[int, int] = {}\ni = 0\nwhile i < 200:\n    d[i * 7 % 200] = i\n"
     "    i += 1\nn = 0\nfor k in d:\n    n = (n + k) % 1000003\n    d[k] = k * 2\n"
     "print(len(d), n, d[0], d[1], d[3], d[199])\n"),
    ("dynamic_dict_iteration",
     "d: dict = {1: 1, 2: 2, 3: 3}\nfor k in d:\n    d[k] = d[k] * 10\n"
     "for k, v in d.items():\n    print(k, v)\nd['x'] = 1\n"
     "for k in d:\n    print(k)\nprint(d)\n"),
    ("dict_delete_then_break_is_fine",
     "d: dict[int, int] = {1: 1, 2: 2}\nfor k in d:\n    del d[k]\n    break\n"
     "print('done', len(d), d[2])\n"),
    ("str_valued_dict_iteration_binds_copies",
     'd: dict[str, str] = {"b": "B", "a": "A"}\nfor k, v in d.items():\n'
     '    print(k, v)\n    v += "!"\n    print(v)\nprint(d)\n'
     'for v in d.values():\n    print(v)\nprint(d)\n'),
    # --- list loops kept a snapshot of the length: a worklist
    # (`for x in xs: xs.append(...)`) never saw its own additions
    ("list_grows_into_its_own_loop",
     "xs: list[int] = [1, 2, 3]\nt = 0\nfor x in xs:\n    t += x\n"
     "    if len(xs) < 30:\n        xs.append(x * 10)\nprint(t, len(xs))\n"
     "ys: list[int] = []\ni = 0\nwhile i < 20:\n    ys.append(i)\n    i += 1\n"
     "n = 0\nfor y in ys:\n    ys.pop()\n    n += 1\nprint(n, len(ys))\n"
     "dyn = [1, 2]\nc = 0\nfor e in dyn:\n    c += e\n    dyn.append(0)\n"
     "    if len(dyn) > 10:\n        break\nprint(c, len(dyn))\n"),
    # --- a str loop kept walking the buffer its body had replaced
    ("str_loop_body_rebinds_iterated_name",
     "def scan(s: str) -> int:\n    n = 0\n    for c in s:\n        n += 1\n"
     '        s = s + "x"\n    return n\n\n'
     "def grow(s: str) -> str:\n    out = \"\"\n    for c in s:\n"
     '        out += c\n        s += "."\n    return out + "|" + s\n\n'
     'print(scan("abcdefghijklmnop"))\nprint(grow("abc"))\n'
     's = "abcdefghijklmnop"\nout = ""\nfor c in s:\n    out += c\n'
     '    s = s + "x"\nprint(out, len(s))\n'),
    # --- `del xs[i]` boxed the list and ran dict_pop on the copy: SIGSEGV
    ("delete_list_elements",
     "xs: list[int] = [1, 2, 3, 4, 5]\ndel xs[0]\nprint(xs, len(xs))\n"
     "del xs[-1]\nprint(xs)\nys = ['a', 'b', 'c']\ndel ys[1]\n"
     "print(ys, len(ys))\nzs: list[str] = ['p', 'q', 'r']\ndel zs[0]\nprint(zs)\n"),
    # --- dict == compared boxes; the answer was always False
    ("dict_equality_by_content",
     "a = {1: 2, 3: 4}\nb = {3: 4, 1: 2}\nc = {1: 2}\n"
     "print(a == b, a == c, a != c, {} == {})\n"
     "x: dict[int, int] = {1: 2}\ny: dict[int, int] = {1: 2}\n"
     "z: dict[int, int] = {1: 3}\nprint(x == y, x == z, x != z)\n"
     "print({'k': [1, 2]} == {'k': [1, 2]}, {'k': [1]} == {'k': [2]})\n"),
    # --- `s += rhs` evaluated a call on the right twice
    ("aug_assign_evaluates_rhs_once",
     "n = [0]\ndef side(n: list) -> str:\n    n[0] += 1\n    return 'x'\n\n"
     "s = 'a'\ns += side(n)\nprint(s, n[0])\n"),
    # --- a comprehension with a tuple target skipped the binding: after a
    # `for n, s in rows` loop it answered [2, 2]
    ("comprehension_tuple_targets",
     'rows = [[1, "a"], [2, "b"], [3, "c"]]\nfor n, s in rows:\n    pass\n'
     "r = [n for n, s in rows]\nq = [s for n, s in rows]\n"
     "t = [n * 10 for n, s in rows if n != 2]\nprint(r, q, t, n, s)\n"
     "grid = [[1, 2], [3, 4]]\nprint([a + b for a, b in grid])\n"),
    ("comprehension_restores_shadowed_name",
     '# a dynamic and a typed (str / int / float) shadow alike\n'
     'xs: list = ["a", "b"]\nx = xs[0]\ny = [x for x in xs]\nprint(y, x)\n'
     'names = ["a", "bb", "ccc"]\nx = names[0]\nzs = [x for x in names]\n'
     'print(zs, x, len(x))\nnums: list[int] = [3, 4, 5]\nn = 0\n'
     'ns = [n for n in nums]\nrs = [n for n in range(3)]\nprint(ns, rs, n)\n'
     'fs: list[float] = [1.5, 2.5]\nf = 0.5\ngs = [f for f in fs]\nprint(gs, f)\n'
     'rows = [[1, 2], [3, 4]]\nm = [[a for a in r] for r in rows]\nprint(m)\n'),
    # --- a str-valued dict's entry is the DICT'S buffer: `x = d[k]` then
    # `x += "!"` wrote into the dict, and a get/setdefault left as a
    # statement freed the dict's own value
    ("str_valued_dict_reads_are_copies",
     'd: dict[str, str] = {"k": "ab"}\nx = d["k"]\nx += "cd"\nprint(d["k"], x)\n'
     'd.setdefault("k", "new")\nd.get("k", "")\nd.setdefault("z", "zz")\n'
     'print(d["k"], d["z"], len(d))\nv = "ab"\nd["v"] = v\nv += "!"\n'
     'print(d["v"], v)\ny = d.pop("k")\nd["k"] = "new"\ny += "!"\n'
     'print(y, d["k"])\nprint(d)\n'),
    ("str_valued_dict_as_parameter",
     "def get(m: dict[str, str], k: str) -> str:\n    return m[k]\n\n"
     "def put(m: dict[str, str], k: str, v: str) -> int:\n    m[k] = v\n"
     "    return 0\n\nd: dict[str, str] = {'a': 'xx'}\nr = get(d, 'a')\n"
     'r += "!"\nput(d, "b", "yy")\nw = "zz"\nput(d, "c", w)\nw += "!!"\n'
     'print(r, d["a"], d["b"], d["c"], w)\n'),
    # --- a str position is a code point index: find/rfind/index answered
    # the BYTE offset, so `t[t.find(x)]` read the wrong character on any
    # string with a multi-byte character before the match
    ("find_index_codepoint_positions",
     't: str = "aé中bñc"\nprint(t.find("中"), t.rfind("c"), t.index("b"), t.find("zz"))\n'
     'k: int = t.find("中")\nprint(t[k], t[t.find("é"):t.rfind("c")], len(t))\n'
     'print(t.find("ñc"), t.rfind(""), t.find(""), "é".find("é"))\n'),
    ("find_positions_untyped_and_boxed",
     'u = "aé中bñc"\nprint(u.find("中"), u[u.rfind("b"):])\n'
     'def pos(o: object) -> int:\n    return o.find("中")\n'
     'print(pos("aé中bñc"), "aé中bñc".rfind("中"))\n'),
    # --- `s = s + s` appends the buffer to itself: rawstr_append's
    # realloc could release the source under the copy (use-after-free,
    # a corrupted tail)
    ("string_doubles_in_place",
     's: str = "ab"\nfor i in range(12):\n    s = s + s\nprint(len(s), s[0], s[-1], s[1000])\n'
     'def f() -> str:\n    v = "ab"\n    return v\n'
     'a = f()\nb = a\na += "c"\nprint(a, b)\n'
     'c = f()\nd = c\nc = c + c\nprint(c, d)\n'
     'e: str = "q"\nfor i in range(10):\n    e = e + e[0:1] + e\nprint(len(e), e)\n'),
    # --- a mutating method answers None in Python: append handed back
    # the list itself, and the void call behind clear() was stored as a
    # value (invalid IR that clang rejected with an internal message)
    ("mutating_methods_return_none",
     'xs = [1, 2]\nprint(xs.append(3), xs)\n'
     'xs2: list[int] = [1]\nprint(xs2.append(2), xs2)\n'
     'xs3: list[str] = ["a"]\nprint(xs3.append("b"), xs3)\n'
     'd = {"a": 1}\nr = d.clear()\nprint(r, d)\n'
     'print(d.update({"b": 2}), d)\n'
     'print(d.setdefault("c", 3), d)\nprint(d.pop("b"), d)\n'),
    # --- tuples carry their own tag 9: they used to ride tag 4, so the
    # runtime printed [1, 2] for print((1, 2)), nested tuples inside
    # lists/dicts lost their parens, and (1, 2) == [1, 2] answered True.
    # Expected values produced by real CPython (2026-11-28).
    ("tuple_repr_and_construction",
     "t = (1, \"a\", [2])\nprint(t, t[0], t[2][0], len(t))\n"
     "print((1,), (), (1,) + (2,), (1,) * 2)\n"
     "print([1, (2, 3)], {\"k\": (1, 2)})\n"),
    ("tuple_isinstance_and_eq",
     "print((1, 2) == (1, 2), (1, 2) == [1, 2], [1, 2] == (1, 2))\n"
     "t = (1, 2)\nprint(isinstance(t, tuple), isinstance(t, list),\n"
     "      isinstance([1], tuple), isinstance((1,), tuple))\n"),
    ("tuple_slice_iter_in_order",
     "t = (10, 20, 30)\nfor x in t:\n    print(x)\n"
     "print(t[1], t[0:2], 1 in t, 5 not in t)\n"
     "print((1, 2) < (1, 3), (2,) > (1, 9), (1, 2) != (1, 2))\n"),
    # --- pow precedence: -2 ** 2 is -(2 ** 2); the self-hosted FE's
    # chain fed parse_unary into the pow base and answered 4
    ("pow_unary_precedence",
     "print(-2 ** 2, (-2) ** 2, 2 ** 3 ** 2, -(2 ** 3), -2 ** -0)\n"),
    # --- find/startswith still pin the 1-arg forms after the start/end
    # gap was identified (multi-arg forms are a known gap, STATUS 4)
    ("str_find_single_arg_forms",
     "s = \"abcabc\"\nprint(s.find(\"c\"), s.rfind(\"c\"), s.index(\"b\"),\n"
     "      s.find(\"z\"), s.rfind(\"z\"))\n"
     "print(\"abc\".startswith(\"ab\"), \"abc\".endswith(\"bc\"),\n"
     "      \"abc\".startswith(\"\"), \"\".startswith(\"a\"))\n"),
    # --- start/end arguments (2026-11-28): they used to be silently
    # truncated by the boxed method map (args_node[:arg_count]); now
    # implemented on the range runtime with CPython's clamping rules.
    # Expected values from real CPython.
    ("str_find_start_end_args",
     "s = \"abcabc\"\nprint(s.find(\"c\", 3), s.rfind(\"b\", 0, 4),\n"
     "      s.index(\"b\", 2), s.find(\"b\", -3), s.find(\"c\", 2, 5))\n"
     "print(\"abc\".startswith(\"b\", 1), \"abc\".endswith(\"b\", 0, 2),\n"
     "      \"abc\".startswith(\"bc\", 1, 2), \"abc\".endswith(\"a\", 0, 1))\n"),
    ("str_find_args_multibyte",
     "s = \"aé中bñc中\"\nprint(s.find(\"中\", 2), s.rfind(\"中\", 0, 6),\n"
     "      s.index(\"ñ\", 3), s.find(\"中\", 9))\n"
     "print(s.startswith(\"中\", 2), s.endswith(\"中\", 8),\n"
     "      \"abc\".startswith(\"bc\", 1, 2), \"abc\".endswith(\"a\", 0, 1))\n"),
    ("str_find_args_dynamic",
     "def get() -> object:\n    return \"abcabc\"\nd = get()\n"
     "print(d.find(\"c\", 3), d.startswith(\"b\", 1), d.rfind(\"b\", 0, 4))\n"),
    # --- replace with an empty pattern interleave.new at every code
    # point boundary: the runtime used to return the receiver, which
    # the caller then freed (len 0); ir2c returned s the same way.
    # Expected values from real CPython.
    ("str_replace_empty_needle",
     "print(\"abc\".replace(\"\", \"-\"), \"\".replace(\"\", \"-\"),\n"
     "      \"abc\".replace(\"\", \"\"))\n"
     "print(\"a\u00e9\u4e2d\".replace(\"\", \"+\"), \"abc\".replace(\"b\", \"\"))\n"
     "x = \"abc\".replace(\"\", \"-\")\nprint(x, len(x))\n"),
    # int()/float() of a string follow Python's literal grammar. They were
    # libc strtol/strtod: int("1_000") answered 1, int("0o17", 8) answered
    # 0 (so the self-hosted front end read its own 0o17 as 0),
    # int("12abc") answered 12, float("1_000.5") answered 1.0
    ("int_parse_python_grammar",
     'print(int("1_000"), int("  -42  "), int("+5"), int("0x_1F", 16),\n'
     '      int("0X1F", 16), int("0o17", 8), int("0b1_0", 2), int("-0x10", 16),\n'
     '      int("zz", 36), int("ZZ", 36), int("0x_1f", 0), int("0o17", 0),\n'
     '      int("0b1_0", 0), int("00", 0), int("0_0", 0), int("017", 8))\n'
     'n = 8\ns: str = "17"\nprint(int(s, n), int(s), int("101", n))\n'
     'print(int("9223372036854775807"), int("-9223372036854775808"))\n'),
    ("float_parse_python_grammar",
     'print(float("1_000.5"), float(" 2.5 "), float("+.5"), float("-.5"),\n'
     '      float("5."), float("5.e3"), float(".5_5"), float("1e1_0"), float("1E5"))\n'
     'print(float("1_2_3.4_5_6e-1_0"), float("0.1"), float("1e-400"), float("1e400"))\n'
     'print(float("inf"), float("-Infinity"), float("INFINITY"), float("-INF"))\n'
     'print(float("nan") != float("nan"), float("+nan") != float("nan"))\n'),
    # the self-hosted and Rust front ends refused 0x_1F and .5 outright
    ("numeric_literals_underscores",
     'a = 1_000_000\nb = 0o17\nc = 0b101\nd = 0x_1F\ne = 1_000.5\nf = 1e1_0\n'
     'g = 1_0.5e-1\nh = .5\ni = .1_5\nj = 1.e1_0\nk = 0X_1f\nm = .5e-1\n'
     'print(a, b, c, d, e, f, g, h, i, j, k, m)\n'),
    # CPython float repr: shortest digits (including subnormals) and
    # scientific threshold decpt <= -4 or decpt > 16 (1e15 stays fixed)
    ("float_repr_shortest_and_thresholds",
     'for x in [0.0, -0.0, 0.1 + 0.2, 1e-4, 1e-5, 9.999999999999999e-5,\n'
     '          1e15, 1e16, 1e17, 1e15 - 1.0, 1e16 - 2.0,\n'
     '          5e-324, 1e-320, -1e-320, 2.2250738585072014e-308,\n'
     '          2.225073858507201e-308, 1.7976931348623157e308,\n'
     '          float("inf"), float("-inf"), float("nan"), -float("nan")]:\n'
     '    print(x, str(x), repr(x))\n'),
    ("float_pow_specials",
     'print(float("inf") ** 2.0, float("inf") ** 0.0, 0.0 ** 0.0,\n'
     '      (-2.0) ** 3.0, 1.0 ** float("inf"), 2.0 ** float("inf"),\n'
     '      0.5 ** float("inf"))\n'),
    # sets print/repr as set() when empty and {a, b} when non-empty
    ("set_print_and_repr",
     'print({1, 2, 3}, {"a"}, set())\n'
     'print(str(set()), repr(set()), str({"a"}), repr({"a"}))\n'
     'print([set(), {"x"}])\n'),
    # str() and f-strings on containers delegate to repr() (both dynamic
    # and typed containers crossing through _box)
    ("str_of_containers_and_fstrings",
     'xs = [1, 2]\nt = (1,)\nd = {"a": 1}\ns = set()\n'
     'ti: list[int] = [3, 4]\ntd: dict[str, int] = {"k": 9}\n'
     'print(str(xs), str(t), str(d), str(s), str(ti), str(td))\n'
     'print(f"{xs} {t} {d} {s}")\n'),
    # repr(x) as a value: quote selection, escapes, control bytes, UTF-8, containers
    ("repr_values_and_escapes",
     'print(repr(""), repr("hi"), repr("a\'b"), repr(\'a"b\'), repr("a\'\\"b"))\n'
     'print(repr("a\\nb\\tc\\\\d"), repr("\\x00\\x01\\x7f"), repr("你好"))\n'
     'print(repr([1, "a", (2,)]), repr({"k": (1,)}))\n'
     'print(repr(True), repr(False), repr(None), repr(42), repr(1.5))\n'),
    # typed str * int / int * str (and char view / UTF-8 / non-positive / bool)
    ("typed_str_repeat",
     'def rep(s: str, n: int) -> str:\n    return s * n\n'
     'def rrep(n: int, s: str) -> str:\n    return n * s\n'
     's: str = "ab"\nu: str = "你"\n'
     'print(rep(s, 3), rrep(3, s), rep(s, 0), rep(s, -2), rep("", 5))\n'
     'print(s * True, s * False, s[1] * 4, u * 3, len(u * 3))\n'),
    # unannotated function returning on one path and falling off on another
    # yields None (not 0 / ""), matching CPython
    ("implicit_none_fallthrough",
     'def maybe_int(x):\n    if x:\n        return 1\n'
     'def maybe_str(x: int):\n    if x > 0:\n        return "yes"\n'
     'def always_int(x):\n    if x:\n        return 1\n    else:\n        return 2\n'
     'print(maybe_int(1), maybe_int(0), maybe_str(1), maybe_str(0))\n'
     'print(always_int(1), always_int(0))\n'),
    # a slot allocated inside a loop body is a dynamic alloca that grows
    # the stack on every iteration: int()'s out-parameter escaped into a
    # call, so no optimizer removed it and two million iterations
    # overflowed the 8 MiB stack (SIGSEGV on both planes)
    ("long_loop_int_parse_stack",
     'total = 0\ni = 0\nwhile i < 2000000:\n'
     '    total = total + int("42")\n    i = i + 1\nprint(total, i)\n'),
    # negative indices that ARE in range keep working on both sides of
    # the two-sided typed-list bounds check (read and write, int and float)
    ("typed_list_negative_indices_in_range",
     'xs: list[int] = [10, 20, 30]\nlf: list[float] = [1.5, 2.5]\n'
     'xs[-1] = 99\nlf[-2] = lf[-2] + 1\n'
     'print(xs[-3], xs[-1], xs[0], lf[-2], lf[-1])\n'),
    # l[i] += v used to address the raw index: l[-1] += v wrote in front
    # of the array and left the list unchanged
    ("typed_list_aug_assign_negative_index",
     'li: list[int] = [1, 2, 3]\nlf: list[float] = [1.5, 2.5]\n'
     'li[-1] += 10\nli[-3] *= 2\nlf[-2] += 0.25\n'
     'print(li[0], li[1], li[2], lf[0], lf[1])\n'),
    # `continue` in a str loop jumped straight back to the condition and
    # read the same character forever
    ("str_loop_continue",
     "def count_others(s: str, skip: str) -> int:\n"
     "    n: int = 0\n"
     "    for c in s:\n"
     "        if c == skip:\n"
     "            continue\n"
     "        n += 1\n"
     "    return n\n"
     "print(count_others('abcaba', 'a'))\n"),
    # a comprehension over a range read only its last argument
    ("comprehension_range_start", "print([q for q in range(2, 10)])\n"),
    ("comprehension_range_step", "print([q for q in range(0, 10, 2)])\n"),
    ("comprehension_range_down", "print([q for q in range(10, 0, -3)])\n"),
    ("comprehension_range_start_step_cond",
     "print([q for q in range(3, 12, 4) if q > 5])\n"),
    # a second `if` was emitted after the first one's terminator
    ("comprehension_two_conditions",
     "print([x for x in [1, 2, 3, 4] if x > 1 if x < 4])\n"),
    ("comprehension_three_conditions",
     "print([x for x in [1, 2, 3, 4, 5] if x > 1 if x != 3 if x < 5])\n"),
    # sum(xs, start) accepted the start and dropped it
    ("sum_with_start", "print(sum([1, 2], 10), sum([], 5), sum([1.5], 0.5))\n"),
    # tuple(xs) built a list box and printed as one
    ("tuple_constructor",
     "t = tuple([1, 2])\nprint(t, len(t), t[0], tuple())\n"),
    # a single code point read out of a str is a shared pool block:
    # `c += "x"` rewrote the pool entry, turning every later "x" into "cx"
    ("str_slot_holding_a_pooled_character",
     's = "abc"\nc: str = s[0]\nc += "x"\nprint(c, "x", s[0])\n'
     'd = "def"\ne: str = d[1]\ne = e + "z"\nprint(e, "z", d[1])\n'),
    # the same pool through a str parameter and a non-ASCII pool entry
    ("str_pool_through_a_parameter",
     "def f(x: str) -> str:\n    x += '!'\n    return x\n"
     "s = 'héllo'\nprint(f(s[0]), s[0], f(s[1]), s[1], '!')\n"),
    # a pooled slot reassigned from a list element: the buffer-reuse
    # copier used to realloc the pool entry's buffer
    ("pooled_slot_reassigned_from_a_list",
     'words = ["hello", "world", "x"]\ns = "abc"\nw: str = s[0]\n'
     'w = words[0]\nprint(w, s[0], words[2])\nw = words[2]\n'
     'print(w == "x", w, s[0])\n'),
    # buffer reuse on reassignment kept a code-point-offset cache entry
    # that validates on (pointer, byte length, cp count): a same-shaped
    # replacement ("aé" -> "éa") sliced at the old boundaries
    ("str_slot_reassigned_same_shape",
     'words = ["aé", "éa"]\nw: str = words[0]\nprint(w[1])\nw = words[1]\n'
     'print(w[1], w, len(w))\nw = words[0]\nprint(w[1], w)\n'),
    # --- a function-local binding is local: it shadows a same-named
    # module global with a slot and a kind of its own. The local used to
    # inherit the module global's kind: an int global under a
    # function-local `n = "x"` answered len(n) == 0, a str global under a
    # local list literal raised "expected str", an int global under a
    # local float raised "float cannot be used as int"
    ("local_shadows_global_same_kind",
     "n = 5\nxs = [1]\nx = 1.5\ns = 'a'\ndef f() -> int:\n    n = 7\n"
     "    xs = [2, 3]\n    xs.append(4)\n    x = 2.5\n    s = 'b'\n"
     "    return n + len(xs) + len(s)\nprint(f(), n, xs, x, s)\n"),
    ("local_shadows_global_with_another_kind",
     "n = 1\ns = 'a'\ndef f() -> int:\n    n = 'x'\n    return len(n)\n"
     "def g() -> int:\n    s = [1, 2]\n    return len(s)\n"
     "print(f(), g(), n, s)\n"),
    ("local_shadows_global_int_with_float",
     "n = 1\ndef f() -> float:\n    n = 2.5\n    return n\nprint(f(), n)\n"),
    ("local_shadows_global_float_with_int",
     "x = 1.5\ndef f() -> int:\n    x = 3\n    return x\nprint(f(), x)\n"),
    ("local_shadows_global_str_list_with_list",
     'ws = ["a"]\ndef f() -> int:\n    ws = [1, 2]\n    return len(ws)\n'
     'print(f(), len(ws))\n'),
    ("loop_variable_shadows_global",
     "i = 100\ndef f() -> int:\n    total = 0\n    for i in range(3):\n"
     "        total += i\n    return total\nprint(f(), i)\n"),
    ("local_of_one_function_leaves_the_global_alone",
     "n = 1\ns = 'a'\ndef f() -> int:\n    n = 5\n    return n\n"
     "def g() -> int:\n    return n\ndef h() -> str:\n    s = 'b'\n"
     "    return s\ndef k() -> str:\n    return s\n"
     "print(f(), g(), h(), k(), n, s)\n"),
    ("annotated_local_shadows_global",
     "n = 1\ndef f() -> int:\n    n: str = 'abc'\n    return len(n)\n"
     "print(f(), n)\n"),
    ("parameter_shadows_global",
     "n = 5\ndef f(n: int) -> int:\n    n = n + 1\n    return n\n"
     "print(f(1), n)\n"),
    # --- nested functions: every one was lifted to ONE name per outer
    # function, so two inner functions of the same name collided (the
    # second definition won: 4 instead of 3) and a nested function named
    # like its enclosing one recursed into itself forever
    ("nested_siblings_share_an_inner_name",
    "def outer() -> int:\n"
    "    def a() -> int:\n"
    "        def b() -> int:\n"
    "            return 1\n"
    "        return b()\n"
    "    def c() -> int:\n"
    "        def b() -> int:\n"
    "            return 2\n"
    "        return b()\n"
    "    return a() + c()\n\n"
     "print(outer())\n"),
    ("nested_named_like_its_enclosing_function",
     "def a() -> int:\n    def a() -> int:\n        return 1\n"
     "    return a()\n\nprint(a())\n"),
    # a sibling called ahead of its def was not renamed: the call fell
    # through to a module-level function of the same name (108 vs 8)
    ("nested_sibling_called_ahead_of_its_def",
     "def b() -> int:\n    return 100\n\n"
     "def outer() -> int:\n    def first() -> int:\n"
     "        return b() + second()\n    def second() -> int:\n"
     "        return 7\n    def b() -> int:\n        return 1\n"
     "    return first()\n\nprint(outer())\n"),
    # a sibling's own local of a global's name hides nothing
    ("nested_sibling_local_leaves_the_global_alone",
     "n = 1\n\ndef outer() -> int:\n    def a() -> int:\n        n = 5\n"
     "        return n\n    def reads_the_global() -> int:\n"
     "        return n\n    return a() + reads_the_global()\n\n"
     "print(outer(), n)\n"),
    ("nested_def_is_the_only_statement_of_a_loop_body",
     "def outer() -> int:\n    for x in [1, 2]:\n"
     "        def constant() -> int:\n            return 7\n"
     "    return constant()\n\nprint(outer())\n"),
    # --- a list literal handed to a list[str] parameter of a dynamic-ABI
    # callee crossed through the INT unbox: each str box's payload was
    # read for a rawstr pointer and the first concat segfaulted (the Rust
    # converter picked the str unbox and was right)
    ("str_list_literal_to_dynamic_callee",
     "def join(xs: list[str], extra) -> str:\n    r: str = ''\n"
     "    for x in xs:\n        r = r + x\n"
     "    return r + str(len(extra))\n\n"
     "print(join(['ab', 'cd'], [1, 2]))\nprint(join(['e'], []))\n"),
]

# CPython has no implicit record constructor, so these Silu programs are
# compared against the reference interpreter instead (class records are a
# Silu construct; the interpreter is the oracle behind `silu verify`).
MATCH_INTERPRETER = [
    ("constructor_keyword_arguments",
     "class P:\n    x: int = 0\n    y: int = 0\n"
     "p = P(y=5)\nq = P(y=1, x=2)\nr = P(7)\nprint(p.x, p.y, q.x, q.y, r.x, r.y)\n"),
    ("typed_list_count_index",
     "li: list[int] = [1, 2, 2, 3]\nprint(li.count(2), li.index(3))\n"),
    # `h.n = 5` at module level crashed the self-hosted FRONT END
    ("module_level_field_store",
     "class H:\n    n: int\n\nh = H(1)\nh.n = 5\nprint(h.n)\n"
     "class P:\n    x: int\n    name: str\n\np = P(1, 'a')\np.x = 7\n"
     "p.name = 'bee'\nprint(p.x, p.name)\n"),
    # an instance read out of a typed list rides as an i64 word: the
    # self-hosted converter gep'd that bare word (segfault on every such
    # program since 2026-10-25 - no corpus file had the shape)
    ("instance_word_local_field_store",
     "class Rec:\n    name: str\n    ret: str\n\n"
     "def update(items: list[Rec]) -> int:\n    changed: int = 0\n    i: int = 0\n"
     "    while i < len(items):\n        it: Rec = items[i]\n"
     '        if it.name != "":\n            it.ret = "obj:" + it.name\n'
     "            changed += 1\n        i += 1\n    return changed\n\n"
     "xs: list[Rec] = []\nxs.append(Rec('a', ''))\n"
     "xs.append(Rec('', 'x'))\nxs.append(Rec('c', ''))\n"
     "print(update(xs))\nfor r in xs:\n    print(r.name, r.ret)\n"),
    # a name that already holds an instance of the class, rebound from a
    # list[Class] element, keeps its ONE instance slot: the element word
    # goes back in as the pointer. Re-declaring it as a raw i64 opened a
    # second slot (st.1) where the Rust converter reuses one
    ("instance_slot_rebound_from_list_element",
     "class Tok:\n    kind: int\n    text: str\n\n"
     "def scan(toks: list[Tok], n: int) -> int:\n    st: Tok = Tok(1, 'seed')\n"
     "    total: int = st.kind\n    i: int = 0\n    while i < n:\n"
     "        st: Tok = toks[i]\n        total += st.kind\n"
     '        if st.text == "hit":\n            total += 100\n'
     "        i += 1\n    return total + st.kind\n\n"
     "ts: list[Tok] = [Tok(2, 'hit'), Tok(3, 'miss')]\n"
     "print(scan(ts, 2), scan(ts, 0))\n"),
    # a list of records crossed into a list[Class] parameter through the
    # int unbox: pylist_to_rawlist read the class id out of every instance
    # box for its word and the callee dereferenced 1 as a record (SIGSEGV
    # at 0x21, the id plus a field offset - the wasm backend's emit_stmt
    # died on its first jarr([...]) call). A literal built at the call,
    # one built for a recursive call, and a dynamic list held by a name
    ("instance_list_argument",
     "class JValue:\n    s: str\n    arr: list[JValue]\n\n"
     "def jstr(v: str) -> JValue:\n    return JValue(v, None)\n\n"
     "def jarr(items: list[JValue]) -> JValue:\n"
     "    return JValue('', items)\n\n"
     "def tag(node: JValue) -> str:\n    head: JValue = node.arr[0]\n"
     "    return head.s\n\n"
     "def widen(node: JValue, n: int) -> JValue:\n    if n == 0:\n"
     "        return node\n"
     "    grown: JValue = jarr([jstr(tag(node) + '!'), node.arr[0]])\n"
     "    return widen(grown, n - 1)\n\n"
     "a: JValue = jstr('a')\nprint(tag(jarr([a, jstr('bc')])))\n"
     "print(tag(widen(jarr([jstr('x')]), 3)))\n"
     "xs = [jstr('u'), jstr('v')]\nprint(tag(jarr(xs)))\n"),
    # a parameter annotated again as another kind: from that line on the
    # name is a slot of the new kind, the old value converted. The
    # in-place append of `s = s + e` keyed on the NEW kind and read the
    # old slot as a str - a pyobj box handed to rawstr_append, the
    # result stored back into the pyobj slot, the new str slot read as
    # null: SIGSEGV on the self-hosted plane, a verifier error on the
    # Python plane (`r: str = r + 'b'` answered nothing for `ab`)
    ("reannotate_a_parameter",
     "def f(r):\n    r: str = r + 'b'\n    return r\n\n"
     "def g(x):\n    x: int = x + 1\n    return x\n\n"
     "def h(xs):\n    xs: list[int] = xs + [3]\n    return len(xs)\n\n"
     "def twice(s):\n    s: str = s + 'b'\n    s = s + 'c'\n    return s\n\n"
     "print(f('a'), g(2), h([1, 2]), twice('x'))\n"),
    # a read that is maybe-unbound for the definite-assignment analysis
    # but bound on the path that runs: the flag its binding lowers lets
    # it through (the last one: a variable the module binds after its
    # first call, read by a function called later)
    ("maybe_unbound_but_bound_at_run_time",
     "def f(n):\n    for i in range(n):\n        pass\n    return i\n\n"
     "def g(c):\n    x = 0\n    while c:\n        x = 5\n        c = False\n    return x\n\n"
     "def h(n):\n    if n:\n        s = 'a'\n        xs = [1]\n    else:\n        s = 'b'\n        xs = [2]\n"
     "    return s + str(xs[0])\n\n"
     "def k():\n    return late + 1\n\n"
     "print('start')\nlate = 41\n"
     "print(f(3), g(True), g(False), h(1), h(0), k())\n"),
    # the same analysis, on two shapes it must not flag: a match binds
    # its captures before the guard runs, and a comprehension's target
    # shadows an enclosing local of the same name inside it
    ("match_binds_its_captures_before_the_guard",
     "x: int = 42\nmatch x:\n    case 0:\n        r = 'zero'\n    case n if n > 10:\n"
     "        r = 'big'\n    case _:\n        r = 'small'\nprint(r, n)\n"),
    ("comprehension_target_shadows_a_maybe_unbound_local",
     "def f(n: int) -> list:\n    if n:\n        x = 1\n    return [x for x in range(3)]\n"
     "print(f(0), f(1))\n"),
]

# (id, source, stdout before the failure, message fragment). CPython
# either succeeds or raises: these are the DOCUMENTED divergences of the
# language (i64 integers, no float result from an int pow) and a Python
# exception - the contract is the loud, non-zero, explained exit.
MUST_PANIC = [
    # --- a local that may be read before any statement assigning it ran:
    # UnboundLocalError in CPython. The typed planes read the slot (an
    # int: a stray number; a str: a null dereference); a flag that the
    # bindings lower is checked now, for every binding form that is not
    # guaranteed to run
    ("unbound_local_after_if",
     "def f(n):\n    if n:\n        x = 1\n    return x\nprint('before')\nprint(f(0))\n",
     "before\n", "UnboundLocalError: cannot access local variable 'x'"),
    ("unbound_local_after_empty_for",
     "def f(n):\n    for i in range(n):\n        x = i\n    return x\nprint(f(0))\n",
     "", "UnboundLocalError"),
    ("unbound_local_after_while",
     "def f(n):\n    while n > 0:\n        n -= 1\n        y = n\n    return y\nprint(f(0))\n",
     "", "UnboundLocalError"),
    ("unbound_str_local",
     "def f(n):\n    if n:\n        s = 'a'\n    return s + 'b'\nprint(f(0))\n",
     "", "UnboundLocalError"),
    ("unbound_local_aug_assign",
     "def f(n):\n    if n:\n        x = 1\n    x += 1\n    return x\nprint(f(0))\n",
     "", "UnboundLocalError"),
    ("unbound_local_in_a_method",
     "class C:\n    def m(self, n):\n        if n:\n            x = 1\n        return x\n\n"
     "print(C().m(0))\n", "", "UnboundLocalError"),
    # --- the module level: a variable the module reads where no
    # assignment is guaranteed to have run, or one a function reads that
    # the module binds only after its first call: NameError in CPython.
    # The typed planes answered 0
    ("unbound_module_after_if",
     "if 0:\n    t = 1\nprint('before')\nprint(t)\n",
     "before\n", "NameError: name 't' is not defined"),
    ("unbound_module_after_empty_for",
     "for i in range(0):\n    pass\nprint(i)\n", "",
     "NameError: name 'i' is not defined"),
    ("function_reads_module_variable_before_its_assignment",
     "def f():\n    return z\n\nprint('before')\nprint(f())\nz = 5\n",
     "before\n", "NameError: name 'z' is not defined"),
    ("function_reads_module_variable_bound_on_one_path",
     "def f():\n    return t\n\nc = 0\nif c:\n    t = 2\nprint(f())\n", "",
     "NameError: name 't' is not defined"),
    ("pow_overflow_panics",
     "a = 10\nb = 40\nprint('before')\nprint(a ** b)\n",
     "before\n", "OverflowError"),
    ("pow_negative_exponent_is_an_error",
     "a = 2\nb = -1\nprint('before')\nprint(a ** b)\n",
     "before\n", "int pow with negative exponent"),
    ("range_zero_step_runtime",
     "z = 0\nfor i in range(0, 5, z):\n    print(i)\n",
     "", "range() arg 3 must not be zero"),
    ("typed_list_index_miss_panics",
     "li: list[int] = [1, 2]\nprint('before')\nprint(li.index(9))\n",
     "before\n", "ValueError"),
    ("tuple_unpack_arity_runtime",
     "a, b = [1, 2, 3]\n", "",
     "ValueError: too many values to unpack (expected 2)"),
    ("tuple_unpack_not_enough",
     "a, b = [1]\n", "",
     "ValueError: not enough values to unpack (expected 2, got 1)"),
    ("for_unpack_count_mismatch",
     "for a, b in [[1]]:\n    pass\n", "",
     "ValueError: not enough values to unpack (expected 2, got 1)"),
    ("for_unpack_str_element_mismatch",
     "for a, b in \"ab\":\n    pass\n", "",
     "ValueError: not enough values to unpack (expected 2, got 1)"),
    ("for_items_three_targets",
     "for a, b, c in {\"x\": 1}.items():\n    pass\n", "",
     "ValueError: not enough values to unpack (expected 3, got 2)"),
    ("comp_unpack_count_mismatch",
     "print([a for a, b in [[1]]])\n", "",
     "ValueError: not enough values to unpack (expected 2, got 1)"),
    # --- a, b = <nothing iterable>: the arm read pyobj_len, which
    # answers null for a scalar (a null dereference). CPython's own text
    ("tuple_unpack_non_iterable_int", "a, b = 5\nprint(a, b)\n",
     "", "TypeError: cannot unpack non-iterable int object"),
    ("tuple_unpack_non_iterable_float", "x = 2.5\nprint('before')\na, b = x\n",
     "before\n", "TypeError: cannot unpack non-iterable float object"),
    ("tuple_unpack_non_iterable_call", "def f():\n    return 7\na, b = f()\n",
     "", "TypeError: cannot unpack non-iterable int object"),
    ("tuple_unpack_none_at_run_time",
     "def f(c):\n    if c:\n        return None\n    return [1, 2]\na, b = f(1)\n",
     "", "TypeError: cannot unpack non-iterable NoneType object"),
    ("for_unpack_non_iterable_element",
     "print('before')\nfor a, b in [1]:\n    print(a, b)\n",
     "before\n", "TypeError: cannot unpack non-iterable int object"),
    ("comp_unpack_non_iterable_element",
     "print([a for a, b in [1]])\n",
     "", "TypeError: cannot unpack non-iterable int object"),
    # --- mutating a dict or set under its own loop is a RuntimeError in
    # CPython. The compiled planes walked a stale snapshot (dynamic) or
    # freed arrays (typed). The check sits at the loop head, before the
    # bound test, so a mutation in the LAST body still raises
    ("typed_dict_insert_under_loop",
     "d: dict[int, int] = {1: 1, 2: 2}\nfor k in d:\n    d[k + 10] = k\n"
     "print('done')\n", "", "RuntimeError: dictionary changed size during iteration"),
    ("typed_dict_delete_under_loop",
     "d: dict[int, int] = {1: 1, 2: 2}\nfor k in d:\n    del d[k]\n"
     "print('done')\n", "", "RuntimeError: dictionary changed size during iteration"),
    ("dict_pop_in_last_body",
     "d: dict[int, int] = {1: 1}\nfor k in d:\n    d.pop(k)\nprint('done')\n",
     "", "RuntimeError: dictionary changed size"),
    ("dynamic_dict_insert_under_loop",
     "d: dict = {1: 1, 2: 2}\nfor k in d:\n    d[k + 10] = k\nprint('done')\n",
     "", "RuntimeError: dictionary changed size"),
    ("dynamic_dict_items_delete_under_loop",
     "d: dict = {1: 1, 2: 2}\nfor k, v in d.items():\n    print(k, v)\n"
     "    del d[k]\nprint('done')\n",
     "1 1\n", "RuntimeError: dictionary changed size"),
    ("set_insert_under_loop",
     "s = {1, 2, 3}\nfor x in s:\n    s.add(10)\nprint('done')\n",
     "", "RuntimeError: dictionary changed size"),
    # DOCUMENTED stricter divergence: CPython only compares the size, so a
    # delete paired with an insert runs on (its own docs allow "fail to
    # iterate over all entries"); Silu refuses any structural change
    ("dict_churn_under_loop",
     "d: dict[int, int] = {1: 1, 2: 2, 3: 3}\nfor k in d:\n    del d[k]\n"
     "    d[k + 10] = k\nprint('done')\n",
     "", "RuntimeError: dictionary modified during iteration"),
    # --- shift counts and float -> int at run time: LLVM makes both poison
    ("shift_count_out_of_range",
     "n = 65\nprint('before')\nprint(1 << n)\n", "before\n", "OverflowError"),
    ("shift_count_negative",
     "n = -1\nprint('before')\nprint(1 >> n)\n", "before\n", "ValueError"),
    ("int_of_huge_float",
     "x = 1e300 * 10.0\nprint('before')\nprint(int(x))\n",
     "before\n", "OverflowError"),
    # --- int()/float() refuse what Python refuses (the same grammar)
    ("int_invalid_literal",
     'print("before")\nprint(int("12abc"))\n', "before\n", "ValueError"),
    ("int_invalid_base",
     'n = 1\nprint("before")\nprint(int("10", n))\n', "before\n", "ValueError"),
    ("int_beyond_i64",
     'print("before")\nprint(int("9223372036854775808"))\n',
     "before\n", "OverflowError"),
    ("int_prefix_under_wrong_base",
     'print("before")\nprint(int("0x1F", 10))\n', "before\n", "ValueError"),
    ("int_float_text",
     'print("before")\nprint(int("1.5"))\n', "before\n", "ValueError"),
    ("float_invalid_literal",
     'print("before")\nprint(float("1.5x"))\n', "before\n", "ValueError"),
    ("int_str_slot_invalid",
     's: str = "1_"\nprint("before")\nprint(int(s))\n', "before\n", "ValueError"),
    ("float_pow_overflow_panics",
     'print("before")\nprint(2.0 ** 1024.0)\n', "before\n", "OverflowError"),
    ("float_pow_zero_negative_panics",
     'print("before")\nprint(0.0 ** -1.0)\n', "before\n", "ZeroDivisionError"),
    ("float_pow_negative_fractional_panics",
     'print("before")\nprint((-2.0) ** 1.5)\n', "before\n", "ValueError"),
    # --- a typed list checked only `adj < len`: an index below -len
    # adjusts to a negative effective index and passed the check. It read
    # heap words before the items (list[int] printed 6816471072) and the
    # write stored outside the list, silently.
    ("typed_list_negative_index_read_panics",
     "li: list[int] = [1, 2]\nprint('before')\nprint(li[-3])\n",
     "before\n", "IndexError"),
    ("typed_list_negative_index_write_panics",
     "li: list[int] = [1, 2]\nprint('before')\nli[-3] = 9\nprint('after')\n",
     "before\n", "IndexError"),
    ("typed_float_list_negative_index_read_panics",
     "lf: list[float] = [1.0, 2.0]\nprint('before')\nprint(lf[-3])\n",
     "before\n", "IndexError"),
    ("typed_list_positive_index_read_panics",
     "li: list[int] = [1, 2]\nprint('before')\nprint(li[5])\n",
     "before\n", "IndexError"),
    ("typed_list_aug_assign_out_of_range_panics",
     "li: list[int] = [1, 2]\nprint('before')\nli[-3] += 1\nprint('after')\n",
     "before\n", "IndexError"),
    ("comprehension_range_zero_step_panics",
     "s = 0\nprint('before')\nprint([q for q in range(1, 10, s)])\n",
     "before\n", "ValueError"),
]

# (id, source, text that must appear in the build error)
MUST_REJECT = [
    ("range_no_args", "for i in range():\n    print(i)\n",
     "range() takes 1 to 3 arguments"),
    ("range_four_args", "for i in range(1, 2, 3, 4):\n    print(i)\n",
     "range() takes 1 to 3 arguments"),
    ("range_zero_step_literal", "for i in range(0, 10, 0):\n    print(i)\n",
     "range() arg 3 must not be zero"),
    ("range_as_value_non_literal", "n = 10\nprint(len(range(n)))\n",
     "range(...) as a value"),
    ("bare_range_object", "r = range(5)\nprint(r)\n",
     "range(...) as a value"),
    ("range_membership", "print(3 in range(10))\n", "range(...) as a value"),
    ("del_local_name", "x = 1\ndel x\nprint(x)\n", "Delete of Name not supported"),
    ("decorator_non_export",
     "def dec(f):\n    return f\n@dec\ndef g() -> int:\n    return 1\nprint(g())\n",
     "only @export is supported"),
    ("tuple_unpack_arity", "a, b = 1, 2, 3\n", "too many values to unpack (expected 2)"),
    # --- bytes: a value on the interpreters (and printed correctly by
    # the C backend), not a kind this converter has: it used to land in
    # create_str, so b"hi" printed hi, b"ab"[0] == 97 answered False
    ("bytes_literal_print", "print(b\"hi\")\n",
     "bytes literals are outside the compiled Silu subset"),
    ("bytes_literal_subscript", "x = b\"ab\"\nprint(x, len(x), x[0])\n",
     "bytes literals are outside the compiled Silu subset"),
    ("bytes_literal_in_container", "x = {b\"}\"}\nprint(len(x))\n",
     "bytes literals are outside the compiled Silu subset"),
    # --- a method taken as a value: the funcref box binds the CURRENT
    # self, so another instance's method would ride a null self - both
    # compiled planes SIGSEGV'd on `f = c.twice; f(2)` (the interpreter
    # answers 4). A typed signature cannot ride the all-boxed funcref
    # table either: it was boxed as its address and the call panicked
    # "'int' object is not callable" (the interpreter answers the
    # method). Both refuse at compile time now.
    ("method_value_of_another_instance",
     "class C:\n    def twice(self, x):\n        return x * 2\n"
     "c = C()\nf = c.twice\nprint(f(2))\n",
     "a method value of another instance is outside the compiled Silu subset"),
    ("typed_method_value",
     "class C:\n    def twice(self, x: int) -> int:\n"
     "        return x * 2\n    def take(self) -> int:\n"
     "        f = self.twice\n        return f(21)\nc: C = C()\n"
     "print(c.take())\n",
     "signature is not all-boxed is outside the compiled Silu subset"),
    # the message without the class, like every other refusal: the
    # self-hosted plane prints the exception's class before it (it said
    # "TypeError: TypeError: ..."; 2026-12-24)
    ("tuple_unpack_none_literal", "a, b = None\nprint(a, b)\n",
     "cannot unpack non-iterable NoneType object"),
    ("container_method_on_str_append", "s = 'ab'\nprint(s.append('c'))\n",
     "is not supported on str"),
    ("container_method_on_str_get", "s = 'ab'\nprint(s.get('a'))\n",
     "is not supported on str"),
    # worded by the call-arity gate since it went in (CPython:
    # "count() takes at least 1 argument (0 given)")
    ("str_count_arity", "s = 'ab'\nprint(s.count())\n",
     "count() takes exactly one argument (0 given)"),
    ("typed_list_unsupported_method", "li: list[int] = [1, 2]\nli.sort()\n",
     "is not supported on rawlist_i64"),
    ("typed_str_dict_one_arg_get",
     'd: dict[str, str] = {"a": "x"}\nprint(d.get("a"))\n',
     "requires an explicit default argument"),
    # --- calls: every one of these used to compile into a different
    # program than the one written
    ("kwargs_duplicate_value",
     "def f(a: int, b: int) -> int:\n    return a + b\n\nprint(f(1, b=2, a=3))\n",
     "multiple values for argument"),
    ("kwargs_missing_argument",
     "def f(a: int, b: int) -> int:\n    return a + b\n\nprint(f(a=1))\n",
     "missing 1 required argument"),
    ("kwargs_unexpected_name",
     "def f(a: int, b: int) -> int:\n    return a + b\n\nprint(f(a=1, z=2))\n",
     "unexpected keyword argument 'z'"),
    ("kwargs_on_builtin", "print(len(1, key=2))\n",
     "keyword arguments are not supported"),
    ("kwargs_on_method_call", "l = [1, 2]\nprint(l.index(1, start=0))\n",
     "not supported for method calls"),
    ("static_call_too_few_args",
     "def f(a: int) -> int:\n    return a\n\nprint(f())\n",
     "call to 'f' with 0 args (expected 1)"),
    ("static_call_too_many_args",
     "def f(a: int) -> int:\n    return a\n\nprint(f(1, 2))\n",
     "call to 'f' with 2 args (expected 1)"),
    # CPython's own wording since the call-arity table went in (every
    # builtin and method call passes ONE gate, tests/test_call_arity.py)
    ("builtin_wrong_arity", "print(len(1, 2))\n",
     "len() takes exactly one argument (2 given)"),
    ("builtin_wrong_arity_zero", "print(len())\n",
     "len() takes exactly one argument (0 given)"),
    ("builtin_len_of_a_static_int", "n = 7\nprint(len(n))\n",
     "object of type 'int' has no len()"),
    ("method_get_without_a_key", 'd = {"a": 1}\nprint(d.get())\n',
     "get() takes at least 1 argument (0 given)"),
    ("method_append_with_two_arguments", "xs = [1, 2]\nxs.append(2, 3)\n",
     "list.append() takes exactly one argument (2 given)"),
    ("str_method_on_a_static_int_receiver",
     "def g():\n    r = 3\n    return r.upper()\n\nprint(g())\n",
     "'int' object has no attribute 'upper'"),
    # was a run-time panic ("TypeError: count() is not supported on this
    # object"): the receiver's static kind is known, so it is refused
    # before the program runs, in CPython's words
    ("count_on_a_non_container",
     "d = 5\nprint(d.count(1))\n", "'int' object has no attribute 'count'"),
    ("print_unknown_keyword", "print('a', file=None)\n",
     "does not support the keyword argument 'file'"),
    ("print_non_literal_separator", "n = '-'\nprint('a', 'b', sep=n)\n",
     "takes a string literal"),
    # --- constructs the self-hosted and Rust front ends reject at parse
    # time; the Python plane parsed them and dropped the meaning
    ("default_parameter_value",
     "def f(a: int, b: int = 5) -> int:\n    return a + b\n\nprint(f(1), f(1, 2))\n",
     "default parameter values are not part of Silu"),
    ("lambda_default_value", "g = lambda x, y=1: x + y\n",
     "default parameter values are not part of Silu"),
    ("star_args", "def g(*args) -> int:\n    return 0\n",
     "default parameter values are not part of Silu"),
    ("for_else",
     "for i in range(2):\n    pass\nelse:\n    print('else ran')\n",
     "'else' on a for loop is not part of Silu"),
    ("while_else",
     "i = 0\nwhile i < 1:\n    i += 1\nelse:\n    print('while else')\n",
     "'else' on a while loop is not part of Silu"),
    # --- a name assigned later in a function is local to the whole
    # function (Python's UnboundLocalError); the converter used to die
    # with a bare KeyError('x')
    ("read_before_local_assignment",
     "x = 1\ndef f() -> int:\n    y = x\n    x = 2\n    return y + x\n\n"
     "print(f(), x)\n", "is read before it is assigned"),
    # --- one loop variable, two kinds: `for k in int_dict` followed by
    # `for k in str_dict` read the string as an integer, silently
    ("loop_variable_reused_across_key_kinds",
     "d: dict[int, int] = {1: 2}\ne: dict[str, int] = {'a': 1}\n"
     "n = 0\nfor k in d:\n    n += 1\n"
     "for k in e:\n    n += len(k)\nprint(n)\n",
     "the key of this dict is str"),
    # --- a comprehension target may shadow a typed slot only with
    # elements of that slot's kind (a typed list says what they are);
    # unboxing anything else read the box with the wrong tag: [1, 1]
    ("comprehension_shadows_typed_variable",
     "x = 5\nxs = ['a', 'b']\ny = [x for x in xs]\nprint(y, x)\n",
     "shadows a i64 variable and the elements are not of that kind"),
    ("comprehension_typed_slot_from_dynamic_elements",
     "def f(s: str, items: list) -> list:\n    return [s for s in items]\n"
     "print(f('o', []))\n",
     "shadows a rawstr variable and the elements are not of that kind"),
    # the same through an augmented assignment, over a module global of
    # the same name (the global must not be read, let alone written)
    ("aug_assign_reads_local_before_its_assignment",
     "n = 1\ndef f() -> int:\n    n = n + 1\n    return n\nprint(f(), n)\n",
     "is read before it is assigned"),
    # --- a nested function that reads a binding of the function around
    # it must be refused also when a module global carries the same
    # name: the lifted function used to read the global (2 instead of 6)
    ("nested_function_captures_under_a_global_name",
     "n = 1\ndef outer(k: int) -> int:\n    n = k\n"
     "    def inner() -> int:\n        return n + 1\n    return inner()\n"
     "print(outer(5), n)\n", "captures"),
    # a lambda closing over a comprehension variable (the comprehension's
    # `x`, never the module global)
    ("lambda_captures_a_comprehension_variable",
     "x = 9\ndef outer(xs) -> int:\n    fs = [(lambda: x) for x in xs]\n"
     "    return fs[0]()\nprint(outer([1, 2]), x)\n", "captures"),
    # two nested defs of one name in one function: a call between them
    # means the first, one after them the second - no single lifted name
    # stands for both (they used to overwrite each other: 4 instead of 3)
    ("nested_function_declared_twice",
     "def outer() -> int:\n    def b() -> int:\n        return 1\n"
     "    x = b()\n    def b() -> int:\n        return 2\n"
     "    return x + b()\nprint(outer())\n",
     "is defined twice in the same function"),
    # --- lambda expressions used as the callee: the interpreter answers
    # (`(lambda x: x + 1)(2)` prints 3), the compiled planes cannot
    # dispatch an expression. The refusal used to print the whole IR
    # node (`call to unknown function '['lambda', ['x'], ...]'`), which
    # names the shape in a vocabulary the user never wrote.
    ("immediate_lambda_call",
     "def g() -> int:\n    return (lambda x: x + 1)(2)\nprint(g())\n",
     "a lambda called immediately is outside the compiled Silu subset"),
    ("module_level_lambda_call",
     "print((lambda x: x + 1)(2))\n",
     "a module-level lambda is outside the compiled Silu subset"),
]


@pytest.mark.parametrize("plane", PLANES)
@pytest.mark.parametrize("name,src", MATCH_CPYTHON, ids=[c[0] for c in MATCH_CPYTHON])
def test_compiled_matches_cpython(plane, name, src):
    rc, out = _plane(plane)(src)
    assert rc is not None, out  # build error
    crc, cout = _cpython(src)
    assert crc == 0, "case must be valid, succeeding CPython"
    assert (rc, out) == (crc, cout)


@pytest.mark.parametrize("plane", PLANES)
@pytest.mark.parametrize("name,src,text", MUST_REJECT,
                         ids=[c[0] for c in MUST_REJECT])
def test_unsupported_construct_is_a_compile_error(plane, name, src, text):
    rc, message = _plane(plane)(src)
    assert rc is None, "compiled instead of being rejected"
    assert text in message, message


@pytest.mark.parametrize("plane", PLANES)
@pytest.mark.parametrize("name,src,before,text", MUST_PANIC,
                         ids=[c[0] for c in MUST_PANIC])
def test_documented_divergence_panics_loudly(plane, name, src, before, text):
    rc, out = _plane(plane)(src)
    assert rc is not None, out  # build error
    assert rc != 0 and out.startswith(before), out
    assert text in out[len(before):], out


@pytest.mark.parametrize("plane", PLANES)
@pytest.mark.parametrize("name,src", MATCH_INTERPRETER,
                         ids=[c[0] for c in MATCH_INTERPRETER])
def test_compiled_matches_interpreter(plane, name, src):
    rc, out = _plane(plane)(src)
    assert rc is not None, out  # build error
    irc, iout = _interp(src)
    assert irc == 0 and out == iout


@pytest.mark.parametrize("name,src", MATCH_CPYTHON, ids=[c[0] for c in MATCH_CPYTHON])
def test_interpreter_agrees_too(name, src):
    """The reference interpreter is the oracle behind `silu verify` and
    `silu prove`; it used to answer for a program in isolation."""
    rc, out = _build_and_run(src)
    assert rc is not None, src
    assert out == _interp(src)[1]
