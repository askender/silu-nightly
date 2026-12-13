"""Reachers: small programs for runtime functions no other gate ran.

tests/test_runtime_reachability.py holds the invariant that every
function of the runtime prefix is reachable from at least one program
of the ASan gates. When the invariant was built (2026-12-05) 46 of the
237 functions were reachable from no gate program even with the panic
and probe-battery programs added: the boxed bit operations, the
str-ordering comparisons against literals, every `read_*`/`file_exists`
builtin, the dict "counting idiom" probe, the typed-list `clear`, the
Json float/bool unwrappers, ... Each program below exists to run a few
of them (the `reaches` column says which, and a test holds the claim to
the emitted module). They are memory-safety A/B runs like the rest of
the gates: no report, same bytes as the uninstrumented build.

SLOW LAYER: four times the cost of one ASan gate cell per program (two
planes, two builds), so the CI `fast` job ignores it; the `gates` job
and the full local pytest run it.

Two wrong answers turned up while writing the reachers. They are not
memory-safety findings and their root causes are converter arms outside
the runtime emitters, so they are pinned strict here rather than fixed:
the pins flip to red (XPASS) the moment someone fixes them.
"""

import pytest

from tests import asan_programs as ap  # noqa: E402

BOTH = ("conv", "pyll")

# (id, source, stdin, reaches). `reaches` lists the runtime functions
# the program exists for - each was reachable from no gate program
# before this module; at least one listed plane must reach each.
REACHERS = [
    ("boxed_arithmetic",
     "def arith(a: object, b: object) -> None:\n"
     "    print(a // b, a / b, a & b, a | b, a ^ b, a << b, a >> b, a ** b)\n"
     "    print(a >= b, a <= b, a > b, a < b, a == b, a != b)\n\n"
     "o: object = 6\np: object = 2\narith(o, p)\n"
     "x = 7\ny = 2\n"
     "print(x // y, x / y, x & y, x | y, x ^ y, x << y, x >> y, x ** y)\n",
     b"",
     ("pyobj_floordiv", "pyobj_truediv", "pyobj_bitand", "pyobj_bitor",
      "pyobj_bitxor", "pyobj_shl", "pyobj_shr", "pyobj_pow", "pyobj_ge")),
    # bf698e1 rewrote the three bit operations two days before this
    # module existed; nothing could run them under a sanitizer
    ("boxed_methods",
     "def methods(xs: object, s: object) -> None:\n"
     "    ys = xs.copy()\n    xs.reverse()\n    xs.insert(0, 9)\n"
     "    print(ys, xs)\n    print(s.isalpha(), s.isdigit(), s.isspace())\n\n"
     'methods([1, 2], "ab")\n'
     "t = {1, 2, 3}\nt.discard(1)\nprint(t)\n",
     b"",
     ("list_copy", "list_insert", "list_reverse", "pyobj_copy_dispatch",
      "pyobj_set_discard")),
    ("typed_str_classify",
     't: str = "abc"\nu: str = "123"\nw: str = " \\t"\n'
     "print(t.isalpha(), u.isalpha(), w.isalpha())\n"
     "print(t.isdigit(), u.isdigit(), w.isdigit())\n"
     "print(t.isspace(), u.isspace(), w.isspace())\n",
     b"", ("rawstr_isspace",)),
    ("typed_list_clear",
     "li: list[int] = [1, 2, 3]\nli.clear()\nprint(li, len(li))\n"
     'ls: list[str] = ["a", "b"]\nls.clear()\nprint(ls, len(ls))\n'
     "lf: list[float] = [1.5]\nlf.clear()\nprint(lf, len(lf))\n",
     b"", ("rawlist_clear", "rawlist_str_clear")),
    # "take a literal's NUL-terminated bytes and compare" is where
    # over-reads gather
    ("str_order",
     "def lt(a: str, b: str) -> int:\n    return 1 if a < b else 0\n\n"
     'x: str = "abc"\ny: str = "abd"\n'
     "print(x < y, x > y, x <= y, x >= y, x == y, x != y)\n"
     'print(x < "abd", x > "aba", x >= "abc", lt(x, y))\n',
     b"", ("rawstr_cmp", "rawstr_cmp_cstr")),
    ("slice_as_dict_key",
     'd: dict[str, int] = {"ab": 1, "cd": 2}\ns: str = "xaby"\n'
     "print(d[s[1:3]])\nd[s[1:3]] = 5\nprint(d)\n",
     b"", ("rawstr_slice_parts",)),
    # the file read reallocs its buffer; stdin is read to EOF. The path
    # of the file to read arrives on stdin's first line (a temporary
    # file the fixture writes), the rest is the text read_stdin() sees
    ("io_builtins",
     "p: str = input()\ns: str = read_stdin()\nprint(len(s), s)\n"
     "t: str = read_file(p)\nprint(len(t), t)\n"
     'print(file_exists(p), file_exists(p + "/nope"))\n',
     None,  # (b"path\nline one\nline two\n": the fixture writes the file)
     ("pyobj_read_stdin", "pyobj_read_file", "silu_path_exists")),
    # an instance crossing into the dynamic world: the box carries the
    # class id, isinstance reads it back
    ("instance_box",
     "class P:\n    x: int\n    name: str\n\n"
     'p = P(1, "a")\nprint(p.x, p.name)\n'
     "o: object = p\nprint(isinstance(o, P), isinstance(o, list))\n"
     "xs = [p, P(2, \"b\")]\nprint(len(xs), xs[0].x)\n"
     'q = P(3, "c")\nq.x = 9\nprint(q.x, p.name)\n',
     b"", ("pyobj_instance_cid", "pyobj_make_instance")),
    # a boxed bool handed to a bool parameter
    ("unbox_bool",
     "def flag(b: bool) -> int:\n    return 1 if b else 0\n\n"
     "o: object = True\nprint(flag(o), flag(False))\n"
     "f: object = False\nprint(flag(f), flag(3 > 2))\n",
     b"", ("unbox_bool",)),
    ("json_float_and_bool",
     "n: int = 3\nx: float = 2.5\nb: bool = True\ns: str = \"hi\"\n"
     "a: list[Json] = [json_int(n), json_float(x)]\n"
     'o: dict[str, Json] = {"k": json_bool(False)}\n'
     "v: Json = json_float(x)\nw: Json = json_bool(b)\nt: Json = json_str(s)\n"
     "print(json_tag(v), json_float(v), json_tag(w), json_bool(w))\n"
     "print(json_tag(t), json_str(t), json_tag(json_list(a)[0]), "
     "json_int(json_list(a)[0]))\n"
     'print(json_tag(json_dict(o)["k"]), json_bool(json_dict(o)["k"]))\n',
     b"", ("json_unwrap_float", "json_unwrap_bool")),
    # a str argument to an extern C function crosses as a NUL-terminated
    # copy (rawstr_to_cstr). The self-hosted plane does not make that
    # copy today - see the pin below - so only the Python plane reaches
    # the function
    ("extern_c_str_argument",
     "from c import strlen\n\ns: str = \"hello\"\nprint(strlen(s))\n",
     b"", ("rawstr_to_cstr",)),
    ("dynamic_index_and_values",
     "l = [7, 9, 7]\nprint(l.index(9), l.index(7))\n"
     'd = {"a": 1, "b": 2}\nvs = d.values()\nprint(vs)\n'
     "for v in d.values():\n    print(v)\nks = d.keys()\nprint(ks)\n",
     b"", ("list_index", "dict_values_rt")),
    # a typed list[float] handed to a function that only READS it keeps
    # the length-compare write-back the call always had (a cold branch:
    # the length never changes) - the only emitter of
    # pylist_to_rawlist_f64. A function that changes its copy gets the
    # copy back into the list instead (alias_copy_backs below).
    ("float_list_writeback",
     "def first(xs) -> float:\n    return xs[0]\n\n"
     "lf: list[float] = [1.5, 2.5]\nprint(first(lf), lf)\n",
     b"", ("pylist_to_rawlist_f64",)),
    # a container that crosses between the typed and the dynamic world
    # at a call is a copy; a callee that changes the copy gets it
    # written back into the caller's object, in place - every copy-back
    # function, both directions, lists of int / str / float and the
    # five dict families of the boundary converters
    ("alias_copy_backs",
     "def set0(xs: list[int]) -> None:\n    xs[0] = 7\n    xs.append(9)\n\n"
     "def upstr(xs: list[str]) -> None:\n    xs[0] = 'zed'\n\n"
     "def chg(xs) -> None:\n    xs[0] = 7\n    xs.append(9)\n\n"
     "def chgf(xs) -> None:\n    xs[0] = 7.5\n\n"
     "def chgs(xs) -> None:\n    xs[0] = 'zed'\n    xs.append('see')\n\n"
     "def chdi(d) -> None:\n    d[1] = 7\n    d[3] = 9\n\n"
     "def chdif(d) -> None:\n    d[1] = 7.5\n\n"
     "def chdsi(d) -> None:\n    d['a'] = 7\n    d['c'] = 9\n\n"
     "def chdsf(d) -> None:\n    d['a'] = 7.5\n\n"
     "def chdss(d) -> None:\n    d['a'] = 'zed'\n    d['c'] = 'see'\n\n"
     "ys = [1, 2]\nset0(ys)\nws = []\nws.append('ay')\nws.append('bee')\n"
    "upstr(ws)\n"
     "a: list[int] = [1, 2]\nchg(a)\nb: list[float] = [1.5, 2.5]\nchgf(b)\n"
     "c: list[str] = ['ay', 'bee']\nchgs(c)\n"
     "di: dict[int, int] = {1: 1, 2: 2}\nchdi(di)\n"
     "dif: dict[int, float] = {1: 1.5, 2: 2.5}\nchdif(dif)\n"
     "dsi: dict[str, int] = {'a': 1, 'b': 2}\nchdsi(dsi)\n"
     "dsf: dict[str, float] = {'a': 1.5, 'b': 2.5}\nchdsf(dsf)\n"
     "dss: dict[str, str] = {'a': 'ay', 'b': 'bee'}\nchdss(dss)\n"
     "print(ys, ws, a, b, c)\n"
     "print(di[1], di[3], dif[1], dsi['a'], dsi['c'], dsf['a'],\n"
     "      dss['a'], dss['c'])\n",
     b"", ("pylist_replace_from_rawlist", "pylist_replace_from_rawlist_str",
           "rawlist_replace_from_pylist", "rawlist_replace_from_pylist_f64",
           "rawlist_replace_from_pylist_str",
           "rawdict_replace_from_pydict_int", "rawdict_replace_from_pydict_str")),
    # d[k] = d.get(k, 0) + n: one entry probe instead of get + set
    ("dict_counting_idiom",
     "d: dict[int, int] = {1: 1}\ne: dict[str, int] = {\"a\": 1}\nk = 5\n"
     "d[k] = d.get(k, 0) + 10\nd[1] = d.get(1, 0) + 10\n"
     'e["z"] = e.get("z", 0) + 3\ne["a"] = e.get("a", 0) + 3\nprint(d, e)\n',
     b"", ("rawdict_int_entry", "rawdict_int_slotof",
           "rawdict_str_entry", "rawdict_str_slotof")),
    # a str that reaches isalpha() as a box read out of a dynamic list
    ("boxed_str_predicates",
     "def p1(o: object) -> bool:\n    return o.isalpha()\n\n"
     "def p2(o: object) -> bool:\n    return o.isdigit()\n\n"
     "def p3(o: object) -> bool:\n    return o.isspace()\n\n"
     'o: object = "ab"\nprint(o.isalpha(), o.isdigit(), o.isspace())\n'
     'print(p1("ab"), p2("12"), p3(" "))\n'
     'print("ab".isalpha(), "12".isdigit(), " ".isspace())\n'
     'x = "ab"\nprint(x.isalpha(), x.isdigit(), x.isspace())\n'
     'xs = ["ab", "12"]\nprint(xs[0].isalpha(), xs[1].isdigit())\n',
     b"", ("str_isalpha", "str_isdigit", "str_isspace")),
    # a `pos: list[int]` parameter whose every use is pos[0] is a
    # promoted scalar cursor, seeded from the list's first element
    ("promoted_cursor",
     "def skip(s: str, pos: list[int]) -> int:\n    pos[0] += 1\n"
     "    return pos[0]\n\n"
     'print(skip("abc", [0]), skip("abc", [5]))\n',
     b"", ("rawlist_get",)),
    # the program entry reads main's boxed answer through
    # pyobj_exit_code at run time. The int box 3328 (fib(7) * 256) keeps
    # the exit code 0 these runs require; the other boxes (None, a bool,
    # a float, a str, the containers, an instance, a function) and the
    # wave 11: the pyobj -> rawdict unboxers, one per kind. A typed
    # dict bound from a dynamic value was a compile-time refusal before
    # them ("cannot unbox into rawdict_si")
    ("typed_dict_unbox",
     "def get(v):\n    return v\n\n"
     "def si() -> dict[str, int]:\n    return get({\"k\": 7})\n\n"
     "def dii() -> dict[int, int]:\n    return get({1: 2})\n\n"
     "def dif() -> dict[int, float]:\n    return get({1: 2.5})\n\n"
     "def dsf() -> dict[str, float]:\n    return get({\"p\": 3.5})\n\n"
     "def dss() -> dict[str, str]:\n    return get({\"a\": \"bc\"})\n\n"
     "a = si()\nb = dii()\nc = dif()\nd = dsf()\ne = dss()\n"
     "print(a[\"k\"], b[1], c[1])\n"
     "print(d[\"p\"], e[\"a\"], len(e[\"a\"]))\n",
     b"",
     ("pydict_to_rawdict_ii", "pydict_to_rawdict_if",
      "pydict_to_rawdict_si", "pydict_to_rawdict_sf",
      "pydict_to_rawdict_ss")),
    # non-zero codes run under the sanitizer in test_wave8_entry_exit_code
    ("entry_exit_code",
     "def fib(n):\n    if n < 2:\n        return n\n"
     "    return fib(n - 1) + fib(n - 2)\n\n"
     "def main():\n    print(fib(7))\n    return fib(7) * 256\n",
     b"", ("pyobj_exit_code",)),
    # a, b = <iterable>: the dict keys and the str characters are the
    # element list pyobj_unpack_keys materializes (the arm used to
    # dereference pyobj_len's null answer for a scalar)
    ("tuple_unpack_iterables",
     'd = {"x": 1, "y": 2}\na, b = d\nprint(a, b)\n'
     's = "héllo"\nc, e = s[:2]\nprint(c, e)\n'
     "f, g = [1, 2]\nh, i = (3, 4)\nprint(f + g, h + i)\n",
     b"",
     ("pyobj_unpack_keys",)),
    # CPython's words for a tuple unpack whose lengths differ carry
    # both counts: silu_unpack_mismatch (the general tuple-assignment
    # arm, a comprehension's tuple target, the rawstr targets). The
    # mismatched branch is compiled but never runs here - the program
    # must answer and exit 0 like every other reacher
    ("tuple_unpack_count_mismatch",
     "a, b = [1, 2]\nprint(a, b)\nx = 0\nif x:\n    c, d, e = [1, 2]\n"
     "print([p for p, q in [[3, 4]]])\nprint(x + 1)\n",
     b"", ("silu_unpack_mismatch",)),
]

# The one program that SHOULD reach pyobj_fn_self - a bound method
# taken as a value. It reaches nothing today: the call does not reach
# the method (the pin below says what it answers instead).
BOUND_METHOD = (
    "bound_method_funcref",
    "class C:\n    n: int\n\n"
    "    def twice(self, x: int) -> int:\n        return x * 2\n\n"
    "c = C(21)\nf = c.twice\nprint(f(2))\n",
    b"", ())

IO_TEXT = b"line one\nline two\n"


def gate_programs(io_stdin=b""):
    """(id, source bytes, stdin, planes): the reachers, plus the bound
    method program. `io_stdin` is what io_builtins reads (the test
    fixture builds it; the reachability invariant passes nothing)."""
    out = []
    for pid, src, _stdin, _reaches in REACHERS + [BOUND_METHOD]:
        stdin = io_stdin if pid == "io_builtins" else b""
        out.append(("reach/" + pid, src.encode("utf-8"), stdin, BOTH))
    return out


@pytest.fixture(scope="module")
def io_stdin(tmp_path_factory):
    """stdin of io_builtins: the path of a small file, then its text."""
    path = tmp_path_factory.mktemp("reach") / "data.txt"
    path.write_bytes(b"data\n")
    return str(path).encode("utf-8") + b"\n" + IO_TEXT


@pytest.fixture(scope="module")
def built(io_stdin):
    pairs = ap.build_cells(gate_programs(io_stdin))
    yield pairs, io_stdin
    ap.discard(pairs)


def _stdin(pid, io_stdin):
    return io_stdin if pid == "reach/io_builtins" else b""


CASES = [(pid, plane) for pid, _s, _i, planes in gate_programs()
         for plane in planes]

# The two programs with an answer pin below. The pin says their answer
# is still wrong; for the memory-safety half a loud refusal is as good
# as a right answer - a compiler that refuses the program refuses it
# safely - so for these the plain build may exit non-zero, but only by
# explaining itself: exit status 1 and a last line on stdout, the shape
# tools/probe_battery.py calls PANIC. A signal is never that.
PINNED = ("reach/" + BOUND_METHOD[0],)


def _explains_itself(plain):
    rc, out = plain
    lines = out.splitlines()
    return rc == 1 and bool(lines) and bool(lines[-1].strip())


@pytest.mark.parametrize("pid,plane", CASES,
                         ids=[p + "[" + pl + "]" for p, pl in CASES])
def test_reacher_is_memory_safe(built, pid, plane):
    _work, asan_binary, plain_binary = built[0][(pid, plane)]
    stdin = _stdin(pid, built[1])
    result, plain = ap.verdict(asan_binary, plain_binary, stdin)
    assert result.kind is None, "%s: %s\n%s" % (
        pid, result.summary, result.stderr[-3000:])
    if pid in PINNED:
        assert (plain[0] == 0 and plain[1]) or _explains_itself(plain), (
            "%s[%s]: the plain build %r" % (pid, plane, plain))
    else:
        assert plain[0] == 0 and plain[1], "%s: the plain build %r" % (pid, plain)
    assert (result.returncode, result.stdout) == plain, (
        "%s[%s]: instrumented run %r, plain %r" % (
            pid, plane, (result.returncode, result.stdout), plain))


@pytest.mark.parametrize("pid,src,stdin,reaches", REACHERS,
                         ids=[r[0] for r in REACHERS])
def test_reacher_reaches_what_it_exists_for(built, pid, src, stdin, reaches):
    """The claim in the table holds on the emitted modules, so the
    table cannot rot into programs that reach nothing (runtime_reach's
    table over these cells is the authoritative check; this one names
    the program)."""
    got = set()
    for plane in BOTH:
        got |= ap.reached(plane, src.encode("utf-8"))
    missing = sorted(set(reaches) - got)
    assert not missing, "%s no longer reaches %s" % (pid, missing)


# --- pins: wrong answers the reachers uncovered ------------------------
# Not memory-safety findings. Both root causes are converter arms
# outside the runtime emitters (where another workstream was editing at
# the time), so they are pinned, not fixed. Strict: the fix turns them
# red until the pin is dropped - and the bound-method fix also makes
# tests/test_runtime_reachability.py flag pyobj_fn_self as STALE.

BOUND_METHOD_REASON = (
    "a bound method taken as a value and called does not answer 4 on "
    "either compiled plane (interpreter and CPython: 4): the funcref "
    "dispatch has no table entry whose first parameter is the "
    "instance, so the call does not reach the method - it answered "
    "None with exit code 0 when this was pinned (2026-12-05), and a "
    "loud `TypeError: object is not callable` would be the same wrong "
    "answer; pyobj_fn_self is therefore reachable from no program")


def _stdout(built, pid, plane, io_stdin):
    _work, _asan, plain_binary = built[0][(pid, plane)]
    return ap.run_plain(plain_binary, _stdin(pid, io_stdin))[1]


@pytest.mark.parametrize("plane", BOTH)
@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason=BOUND_METHOD_REASON)
def test_bound_method_funcref_answers_the_method(built, plane):
    assert _stdout(built, "reach/" + BOUND_METHOD[0], plane, built[1]) == b"4\n"


@pytest.mark.parametrize("plane", BOTH)
def test_extern_c_receives_a_nul_terminated_str(built, plane):
    # pinned as an open wrong answer until 2026-12-06: the self-hosted
    # plane passed the rawstr handle (strlen answered 1) because
    # _emit_c_extern_call compared str(pt) with "i8*" - the twin trap
    assert _stdout(built, "reach/extern_c_str_argument", plane, built[1]) == b"5\n"
