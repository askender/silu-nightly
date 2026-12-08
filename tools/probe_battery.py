#!/usr/bin/env python3
"""Probe battery: real Python programs on every Silu plane.

The byte gates (ir/ll parity) prove the planes agree with each other, not
that any of them is right. This tool runs each probe on CPython first and
takes that run as the only source of the expected output, then on every
Silu plane, and reports each (probe, plane) cell as one of:

    MATCH    same exit code and stdout as the reference
    REJECT   the plane refused the program before running it (compile error)
    PANIC    ran, failed loudly after printing what the reference printed
    SILENT   the reference raised, the plane exited 0
    DIFF     ran, different bytes (or failed somewhere else)
    BADCODE  the backend emitted code the system compiler refused
    CRASH    killed by a signal
    TIMEOUT  still running after RUN_TIMEOUT seconds

A probe declares what its planes may do:

    match    MATCH only
    panic    MATCH or PANIC (documented divergences: CPython raises too)
    reject   REJECT - a construct the compiled language does not support;
             the interpreter may also answer like CPython or fail at run time
    interp   the interpreter's output is the reference (Silu-only constructs)

Everything outside that contract must be listed in
tools/probe_battery_baseline.json, or it is a finding:

  * a refusal (REJECT) explains itself - --update-baseline records the
    compiler's message as the reason, which is the known-gap list;
  * any other verdict (DIFF, SILENT, CRASH, ...) is a wrong byte or a
    silent fallback: the entry needs a reason written by hand, and the
    gate stays red on an entry that has none.

A cell that got better shows up as STALE and its entry goes.

Two checks cut across the planes of one probe. Both are baselined like a
cell, in a section of their own in the baseline file:

  PARITY     both converters (siluc1, silu-conv) compiled the probe and
             their .ll differ. This is the ll gate's comparison - until
             now made on the ~32 corpus files only - made on every probe
             both converters accept; the detail is the first line each
             side has where they stop agreeing
  PANICMSG   the probe failed at run time on two or more compiled planes
             and they did not say the same thing (paths, addresses and
             line numbers masked)

The pinned programs come straight from the semantics gate
(tests/test_semantics_vs_cpython.py), which runs them on two planes only;
here they run on all six.

    python3 tools/probe_battery.py                    # gate: exit 1 on findings
    python3 tools/probe_battery.py -k str -p siluc1   # subset while debugging
    python3 tools/probe_battery.py --update-baseline  # after a fix; annotate
"""
import argparse
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
from collections import Counter, namedtuple
from concurrent.futures import ThreadPoolExecutor

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable
DEBUG = os.path.join(REPO, "reference", "rust", "target", "debug")
BASELINE = os.path.join(REPO, "tools", "probe_battery_baseline.json")
RUN_TIMEOUT = 30

VERDICTS = ("MATCH", "REJECT", "PANIC", "SILENT", "DIFF", "BADCODE", "CRASH",
            "TIMEOUT")
ACCEPTED = {
    "match": {"MATCH"},
    "panic": {"MATCH", "PANIC"},
    "reject": {"REJECT", "PANIC", "MATCH"},
    "interp": {"MATCH"},
}

# the checks that compare the planes of one probe with each other; each
# is a section of the baseline file and a finding when it is not listed
CROSS = ("parity", "panicmsg")
# the planes that ran a binary the Silu compiler built (not the interpreter)
COMPILED = ("siluc", "pybuild", "siluc1", "rust", "ir2c")
# the two converters whose .ll the ll gate holds byte-identical
CONVERTERS = ("siluc1", "rust")

# key, kind, source, stdin
Probe = namedtuple("Probe", "key kind src stdin")
# verdict, one line of explanation, the .ll a converter plane produced
# (None on the other planes) and the line a run that exited non-zero
# explained itself with (None when it exited 0)
Cell = namedtuple("Cell", "verdict detail ll msg", defaults=(None, None))


# ---------------------------------------------------------------- planes

def _run(cmd, timeout, **kw):
    """subprocess.run with capture, or None when it did not exit in time.

    A plane that prints bytes which are not UTF-8 (a string sliced at
    the wrong boundary) must come back as a DIFF cell: undecodable
    bytes are shown escaped instead of raising inside the capture."""
    try:
        return subprocess.run(cmd, capture_output=True, text=True,
                              errors="backslashreplace",
                              timeout=timeout, **kw)
    except subprocess.TimeoutExpired:
        return None


def _last(text):
    lines = [ln for ln in text.strip().split("\n") if ln.strip()]
    return lines[-1][:200] if lines else ""


def _diff(got, want):
    gl, wl = got.split("\n"), want.split("\n")
    for i in range(max(len(gl), len(wl))):
        g = gl[i] if i < len(gl) else "<eof>"
        w = wl[i] if i < len(wl) else "<eof>"
        if g != w:
            return f"line {i + 1}: got {g[:80]!r} want {w[:80]!r}"
    return "same stdout, different exit code"


def _explained(run, ref_out):
    """The line a run that exited non-zero said last: what it printed
    after the reference's output (the Silu runtimes), else its last line
    on stderr (the C backend, a Python traceback). None on exit 0."""
    if run.returncode == 0:
        return None
    tail = run.stdout[len(ref_out):] if run.stdout.startswith(ref_out) else ""
    return _last(tail) or _last(run.stderr) or None


def _executed(run, ref_rc, ref_out):
    """Verdict of a program the plane did run."""
    if run is None:
        return Cell("TIMEOUT", f"no exit within {RUN_TIMEOUT}s")
    if run.returncode < 0:
        return Cell("CRASH", f"signal {-run.returncode} "
                             f"after {len(run.stdout)} bytes of stdout; "
                             + _last(run.stderr))
    out, rc = run.stdout, run.returncode
    how = _explained(run, ref_out)
    if rc == ref_rc and out == ref_out:
        return Cell("MATCH", "", msg=how)
    if rc == 0 and ref_rc == 0:
        return Cell("MATCH", "") if out == ref_out else Cell("DIFF", _diff(out, ref_out))
    if rc == 0:
        return Cell("SILENT", "reference raised, plane exited 0; " + _last(run.stderr))
    # Loud only in one shape: every line before the last equals the
    # reference's output so far, and the last line is the explanation.
    got, want = out.splitlines(keepends=True), ref_out.splitlines(keepends=True)
    n = 0
    while n < len(got) and n < len(want) and got[n] == want[n] and got[n].endswith("\n"):
        n += 1
    if got and n == len(got) - 1 and got[-1].strip():
        return Cell("PANIC", got[-1].strip()[:200], msg=got[-1].strip()[:200])
    # some planes explain themselves on stderr (the C backend does)
    if run.stderr.strip() and ref_out.startswith(out) \
            and (not out or out.endswith("\n")):
        return Cell("PANIC", "stderr: " + _last(run.stderr), msg=_last(run.stderr))
    return Cell("DIFF", _diff(out, ref_out) + f"; exit {rc}", msg=how)


def _run_interp(path, stdin):
    return _run([PY, "-m", "silu", "interpret", path], RUN_TIMEOUT + 120,
                cwd=REPO, input=stdin)


def plane_interpret(path, wd, stdin, ref_rc, ref_out):
    run = _run_interp(path, stdin)
    if (run is not None and run.returncode != 0
            and not run.stdout.strip() and run.stderr.strip()):
        return Cell("REJECT", _last(run.stderr))
    return _executed(run, ref_rc, ref_out)


def _compiled(build, run_cmd, stdin, ref_rc, ref_out):
    """build() -> (status, detail): ok | REJECT | BADCODE."""
    status, detail = build()
    if status != "ok":
        return Cell(status, detail)
    return _executed(_run(run_cmd, RUN_TIMEOUT, input=stdin), ref_rc, ref_out)


def _refused(run):
    return run is None or run.returncode != 0


def _reject_detail(run):
    if run is None:
        return "compiler did not exit"
    return _last(run.stderr + "\n" + run.stdout)


def _via_llvm(ll_text, wd, stdin, ref_rc, ref_out):
    ll = os.path.join(wd, "p.ll")
    bin_ = os.path.join(wd, "p")

    def build():
        with open(ll, "w") as h:
            h.write(ll_text)
        c = _run(["clang", "-O1", ll, "-lm", "-o", bin_], 300)
        if _refused(c):
            return "BADCODE", "clang: " + _reject_detail(c)
        return "ok", ""

    return _compiled(build, [bin_], stdin, ref_rc, ref_out)


def plane_siluc(path, wd, stdin, ref_rc, ref_out):
    bin_ = os.path.join(wd, "p")

    def build():
        r = _run([os.path.join(REPO, "siluc"), path, "-o", bin_], 600, cwd=REPO)
        if _refused(r) or not os.path.exists(bin_):
            return "REJECT", _reject_detail(r)
        return "ok", ""

    return _compiled(build, [bin_], stdin, ref_rc, ref_out)


def plane_pybuild(path, wd, stdin, ref_rc, ref_out):
    bin_ = os.path.join(wd, "p")

    def build():
        r = _run([PY, "-m", "silu", "build", path, "-o", bin_], 600, cwd=REPO)
        if _refused(r) or not os.path.exists(bin_):
            return "REJECT", _reject_detail(r)
        return "ok", ""

    return _compiled(build, [bin_], stdin, ref_rc, ref_out)


def plane_siluc1(path, wd, stdin, ref_rc, ref_out):
    src = open(path).read()
    r = _run([os.path.join(REPO, "siluc1")], 600, input=src, cwd=REPO)
    if _refused(r):
        return Cell("REJECT", _reject_detail(r))
    # the .ll is kept on the cell: the parity check compares it with the
    # Rust converter's (the same text clang is about to compile)
    return _via_llvm(r.stdout, wd, stdin, ref_rc, ref_out)._replace(ll=r.stdout)


def plane_rust(path, wd, stdin, ref_rc, ref_out):
    r = _run([os.path.join(DEBUG, "silu-conv"), path], 600, cwd=REPO)
    if _refused(r):
        return Cell("REJECT", _reject_detail(r))
    return _via_llvm(r.stdout, wd, stdin, ref_rc, ref_out)._replace(ll=r.stdout)


IR2C_BIN = None


def plane_ir2c(path, wd, stdin, ref_rc, ref_out):
    ir_json = os.path.join(wd, "p.ir.json")
    c_file = os.path.join(wd, "p.c")
    bin_ = os.path.join(wd, "p")

    def build():
        gen = _run([PY, "-m", "silu", "ir", path, "--output", ir_json,
                    "--format", "json"], 600, cwd=REPO)
        if _refused(gen):
            return "REJECT", _reject_detail(gen)
        with open(ir_json) as h:
            to_c = _run([IR2C_BIN], 300, input=h.read())
        if _refused(to_c):
            return "REJECT", "ir2c: " + _reject_detail(to_c)
        with open(c_file, "w") as h:
            h.write(to_c.stdout)
        cc = _run(["clang", c_file, "-lm", "-o", bin_], 300)
        if _refused(cc) or not os.path.exists(bin_):
            return "BADCODE", "clang on ir2c output: " + _reject_detail(cc)
        return "ok", ""

    return _compiled(build, [bin_], stdin, ref_rc, ref_out)


PLANES = {
    "interpret": plane_interpret,
    "siluc": plane_siluc,
    "pybuild": plane_pybuild,
    "siluc1": plane_siluc1,
    "rust": plane_rust,
    "ir2c": plane_ir2c,
}


# ------------------------------------------------------ cross-plane checks

def _ll_canonical():
    """The ll gate's own definition of what is host noise in a .ll (the
    target triple and datalayout lines, the tail newline), loaded from
    reference/diff_harness.py rather than restated here: the battery's
    comparison and the gate's cannot drift apart."""
    path = os.path.join(REPO, "reference", "diff_harness.py")
    spec = importlib.util.spec_from_file_location("diff_harness", path)
    harness = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(harness)
    return harness._canonical_ll


_CANONICAL_LL = _ll_canonical()


def _at(lines, i):
    """The i-th line, or where the module ends before it."""
    return lines[i].decode("utf-8", "replace")[:150] if i < len(lines) \
        else "<end of module>"


def _where(lines, i):
    """The name of the function or global the i-th line of a .ll belongs to."""
    for line in reversed(lines[:i + 1]):
        if line.startswith((b"define", b"@")) and b'"' in line:
            return line.split(b'"')[1].decode()
    return "module header"


def ll_divergence(a, b):
    """None when two .ll texts build the same module, else where they stop
    doing so: the function or global it happens in and the first line each
    side has there.

    Nothing but the host lines is masked. Slot numbers (%".N"), block
    labels, local and global names are compared as written: the probes the
    two converters agree on are identical down to those, and so is the ll
    corpus, so a shifted slot number is a difference in the accounting,
    not a name that legitimately differs - renaming it would hide exactly
    what the byte gate is for.
    """
    if a == b:  # the common case: not even the host lines differ
        return None
    a, b = _CANONICAL_LL(a.encode()), _CANONICAL_LL(b.encode())
    if a == b:
        return None
    a, b = a.split(b"\n"), b.split(b"\n")
    i = next(k for k in range(max(len(a), len(b)))
             if a[k:k + 1] != b[k:k + 1])
    return f"@{_where(a, i)}: {_at(a, i)}  |  {_at(b, i)}"


# what differs between two reports of one failure without making it a
# different failure: the source line the .ll runtimes append, an address
# in a report, the probe's own file under the masked temporary directory,
# a line number inside a quoted location
_PANIC_NOISE = (
    (re.compile(r"\s*\(line \d+\)"), ""),
    (re.compile(r"\b0x[0-9a-fA-F]+"), "<addr>"),
    (re.compile(r"<tmp>/p\.\w+"), "<file>"),
    (re.compile(r"\bline \d+\b"), "line N"),
)


def _norm_panic(msg):
    for pattern, repl in _PANIC_NOISE:
        msg = pattern.sub(repl, msg)
    return msg.strip()


def cross_plane(cells, planes):
    """{check: (compared, detail)} - what the planes of one probe say about
    each other; `detail` is None when they agree. A check is made only
    when this run has the planes it needs (a subset of the planes cannot
    lose a baseline entry it was never shown): `parity` needs both
    converters to have compiled the probe, `panicmsg` every compiled
    plane that failed it - two at the least, or there is nothing to
    compare."""
    out = {}
    if set(CONVERTERS) <= set(planes):
        a, b = (cells[p].ll for p in CONVERTERS)
        if a is not None and b is not None:
            out["parity"] = (True, ll_divergence(a, b))
    if set(COMPILED) <= set(planes):
        said = {p: cells[p].msg for p in COMPILED if cells[p].msg}
        groups = {}
        for plane, msg in said.items():
            groups.setdefault(_norm_panic(msg), (msg, []))[1].append(plane)
        out["panicmsg"] = (len(said) > 1, None if len(groups) < 2 else " | ".join(
            f"[{' '.join(ps)}] {msg}" for msg, ps in groups.values()))
    return out


# ---------------------------------------------------------------- probes

def _probe(key, kind, src, stdin=None):
    return Probe(key, kind, textwrap.dedent(src).lstrip("\n"), stdin)


def _pinned():
    """The semantics gate's programs, verbatim."""
    path = os.path.join(REPO, "tests", "test_semantics_vs_cpython.py")
    spec = importlib.util.spec_from_file_location("semantics_gate", path)
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    # a program can be pinned twice (match AND interpreter) - the group is
    # part of the key so both cells exist
    return ([Probe(f"pin/match/{name}", "match", src, None)
             for name, src in gate.MATCH_CPYTHON]
            + [Probe(f"pin/panic/{name}", "panic", src, None)
               for name, src, _before, _text in gate.MUST_PANIC]
            + [Probe(f"pin/reject/{name}", "reject", src, None)
               for name, src, _text in gate.MUST_REJECT]
            + [Probe(f"pin/interp/{name}", "interp", src, None)
               for name, src in gate.MATCH_INTERPRETER])


EXPLORATORY = [
    # --- strings
    _probe("str/slice_and_index", "match", r'''
        s = "hello world"
        print(s[0], s[-1], s[0:5], s[6:], s[::-1], s[::2])
        print(len(s), s[4:4], s[-100:100])
    '''),
    _probe("str/multibyte_index_slice", "match", r'''
        s = "aé中"
        print(len(s), s[1], s[2], s[-1], s[0:2], s[::-1])
        for ch in s:
            print(ch)
    '''),
    _probe("str/strip_split_join", "match", r'''
        print("  hi  ".strip(), "xxhixx".strip("x"), "  a  ".lstrip(), "b  ".rstrip())
        print("a,b,c".split(","), "a b  c".split(), "a,b,,c".split(","), "".split(","))
        print("-".join(["x", "y", "z"]), "".join(["a", "b"]), ",".join([]))
    '''),
    _probe("str/case_methods", "match", r'''
        print("aBc".upper(), "aBc".lower(), "hello world".title(), "hello".capitalize())
        print("aB".swapcase(), "AbC".casefold())
    '''),
    _probe("str/predicates", "match", r'''
        print("abc".isalpha(), "123".isdigit(), "abc123".isalnum(), "  ".isspace())
        print("a b".islower(), "A".isupper(), "Abc".istitle(), "".isalpha(), "1.5".isdigit())
        print("abc".startswith("ab"), "abc".endswith("bc"), "abc".startswith("B"), "".startswith(""))
    '''),
    _probe("str/search_family", "match", r'''
        s = "abcabcabc"
        print(s.count("abc"), s.count("bc"), s.count("zz"), s.find("cab"), s.find("zz"))
        print(s.rfind("bc"), s.index("b", 2), s.find("b", 5), s.rfind("b", 0, 4))
        print(s.startswith("abc", 3), s.endswith("abc", 0, 6), s.find("", 3), s.rfind("", 3, 5))
    '''),
    _probe("str/replace", "match", r'''
        print("aaa".replace("a", "b"), "aaa".replace("a", "b", 2), "hello".replace("l", "L"))
        print("abc".replace("zz", "y"), "abc".replace("", "-"), "ab".replace("a", ""))
    '''),
    _probe("str/padding", "match", r'''
        print("7".zfill(3), "42".zfill(5), "-7".zfill(3), "hi".center(6, "*"))
        print("hi".ljust(5, "."), "hi".rjust(5, "."), "hi".ljust(2), "x".center(4))
    '''),
    _probe("str/split_more", "match", r'''
        print("a b c".rsplit(" ", 1), "a b c".split(" ", 1), "a,b,c".split(",", 1))
        print("a\nb\nc".splitlines(), "a=b".partition("="), "a=b".rpartition("="))
        print("a b".split(maxsplit=1), "aXbXc".split("X", -1))
    '''),
    _probe("str/removeprefix", "match", r'''
        print("pre_x".removeprefix("pre_"), "x_suf".removesuffix("_suf"), "abc".removeprefix("zz"))
    '''),
    _probe("str/expandtabs", "match", r'''
        print("a\tb".expandtabs(4), "a\tb".expandtabs(), "ab\tc".expandtabs(2))
    '''),
    _probe("str/comparison", "match", r'''
        print("a" < "b", "abc" < "abd", "Z" < "a", "abc" == "abc", "" < "a", "ab" < "b")
        print(max(["a", "b"]), min(["a", "b"]), "abc" <= "abc", "z" >= "a")
    '''),
    _probe("str/concat_repeat", "match", r'''
        print("-" * 3, "ab" * 2, 3 * "ab", len("" * 5), "" * 3 == "")
        s = "a" + "b" + "c"
        s += "d"
        s = s + "e"
        print(s, len(s))
    '''),
    _probe("str/escapes", "match", r'''
        print("a\tb", "a\nb", "q\"q", 'q\'q', "back\\slash", "cr\r")
        print(len("\n"), ord("\n"), "\x41\101", "\u00e9")
    '''),
    _probe("str/ord_chr", "match", r'''
        print(ord("a"), chr(98), ord("中"), chr(20013), chr(65) + "b")
    '''),
    _probe("str/format_method", "reject", r'''
        print("{}-{}".format(1, "a"), "{1}{0}".format("a", "b"), "{:>5}".format("x"))
    '''),
    _probe("str/percent_format", "reject", r'''
        print("%d %s" % (1, "a"), "%.2f" % 3.14159, "%05d" % 42)
    '''),
    _probe("str/fstring_basic", "match", r'''
        x = 3
        name = "ann"
        print(f"x={x} twice={x * 2} name={name} expr={'a' + 'b'} bool={x > 2}")
        print(f"nested {name.upper()} and {x + 1}")
    '''),
    _probe("str/fstring_repr_spec", "reject", r'''
        x = "a"
        print(f"{x!r}", f"{3.14159:.2f}", f"{x=}", f"{7:03d}")
    '''),
    _probe("str/in_and_iteration", "match", r'''
        s = "banana"
        print("an" in s, "zz" in s, "zz" not in s, "" in s)
        total = 0
        for ch in s:
            if ch == "a":
                total += 1
        print(total)
    '''),
    _probe("str/encode", "reject", r'''
        print("A".encode(), "é".encode("utf-8"), len("é".encode()))
    '''),
    _probe("str/maketrans", "reject", r'''
        print("abc".translate(str.maketrans("abc", "xyz")), "abc".translate({97: "1"}))
    '''),
    _probe("str/conversions", "match", r'''
        print(str(3), str(3.5), str(True), str(None), str(7) + str(8))
        print(int("42"), int("-7"), int("  12 "), float("2.5"), float("-1e3"), int("3") + 1)
    '''),
    _probe("str/of_containers", "match", r'''
        xs = [1, 2]
        t = (1,)
        d = {"a": 1}
        print(str(xs), str(t), str(d), len(str(d)), str(xs) == "[1, 2]")
        print(repr(xs), repr(t), repr(d), repr("a"), repr(1.5), repr(None))
    '''),
    _probe("str/unicode_case", "match", r'''
        print("é".isalpha(), "ß".lower(), "ß".upper(), "É".lower(), "中".isdigit(), "٣".isdigit())
    '''),
    # --- numbers
    _probe("int/arithmetic", "match", r'''
        print(7 + 3, 7 - 3, 7 * 3, 7 // 3, 7 % 3, 2 ** 10, 2 ** 0, 0 ** 0)
        print(-7 // 2, -7 % 2, 7 // -2, 7 % -2, -7 // -2, -7 % -2)
        print(abs(-9), divmod(7, 3), divmod(-7, 3), 10 - 4 - 3, 2 + 3 * 4, (2 + 3) * 4)
    '''),
    _probe("int/unary_and_pow_precedence", "match", r'''
        print(-2 ** 2, (-2) ** 2, 2 ** 3 ** 2, -3 // 2, -(3 // 2), 5 - -3, not 1 == 2)
        print(-(2 ** 2), - - -1, +7, 2 ** 62)
    '''),
    _probe("int/i64_edges", "match", r'''
        big = 9223372036854775807
        small = -9223372036854775808
        print(big, big - 1, small, big // 2, big % 7, 1 << 62)
    '''),
    _probe("int/bitwise", "match", r'''
        print(5 & 3, 5 | 3, 5 ^ 3, 1 << 10, 1024 >> 3, -1 >> 1, -8 >> 2, -1 & 0xFF)
        print(-1 >> 62, 1 << 7, 3 ^ 5 ^ 3, 0xFF & 0x0F, -5 & 3)
    '''),
    _probe("int/literals", "match", r'''
        print(0x1F, 0o17, 0b101, 1_000_000, 0xFF, 0X10, 0B11, 0O17, 1_2_3)
    '''),
    _probe("int/comparisons", "match", r'''
        x = 5
        print(1 < x < 10, 10 < x < 20, x == 5, x != 5, 3 <= 3, 4 >= 5, 1 == 1.0)
        print(0 == False, 1 == True, 2 > 1 > 0 > -1, "a" == "a" == "a")
    '''),
    _probe("int/bool_as_int", "match", r'''
        print(True + True, True * 3, False * 7, int(True), int(False), True - 1)
        print(True & True, True | False, True ^ True, bool(0), bool(1), bool(-1))
    '''),
    _probe("float/arithmetic", "match", r'''
        print(1.5 + 2.25, 1.5 * 2, 7 / 2, 7.0 // 2, 7.5 % 2, 2 ** 0.5, 1e3, 2.5e-2)
        print(1.0 / 3.0, 10.0 / 4, 3.0 ** 2, 8.0 ** (1.0 / 3), 0.0 / 5, 4.0 ** 0.5)
    '''),
    _probe("float/repr", "match", r'''
        print(0.1 + 0.2, 1 / 3, 100.0, 1e20, 1e-5, -0.0, 1.0, 2.0 ** 53, 0.1 * 3)
        print(1e16, 1e15, 123456789.123, 0.5, 2.5, 1 / 7, 1e308 * 10)
    '''),
    _probe("float/int_mix", "match", r'''
        print(1 + 2.0, 3 * 0.5, 7 / 2 == 3.5, 2.0 == 2, 1.5 // 1, int(2.9), int(-2.9))
        print(round(2.5), round(3.5), round(2.675, 2), round(7 / 2), round(2.5, 0), float(7))
    '''),
    _probe("float/comparison_and_bool", "match", r'''
        print(0.1 + 0.2 == 0.3, 1.0 <= 1, 2.5 > 2, 0.0 == -0.0, 1e-9 < 1e-8, 3.0 != 3)
        print(bool(0.0), bool(0.5), bool(""), bool([1]), bool([]), bool("a"), bool(None))
    '''),
    _probe("float/special_values", "match", r'''
        print(1.0 / 3 * 3, 1e-320, float("inf"), float("-inf"), 1e308 * 10, -1.0 / 3.0)
    '''),
    _probe("float/pow_overflow", "panic", r'''
        print("before")
        print(2.0 ** 1024)
    '''),
    # --- builtins
    _probe("builtins/min_max_abs", "match", r'''
        print(min(3, 1, 2), max(3, 1, 2), abs(-5), abs(5), abs(-2.5), min([4, 2, 9]))
        print(max([4, 2, 9]), min(2.5, 2), max("a", "b"), min(1, 2, 3, -4))
    '''),
    _probe("builtins/sum", "match", r'''
        print(sum([1, 2, 3]), sum([1, 2], 10), sum([]), sum((1, 2)), sum([1.5, 2.5]))
        print(sum(range(5)), sum([True, True, False]), sum([1], 2.5))
    '''),
    _probe("builtins/sorted", "match", r'''
        xs = [3, 1, 2]
        print(sorted(xs), sorted(xs, reverse=True), xs, sorted([]))
        print(sorted(["b", "a"]), sorted([2.5, 1]), sorted([3, 1, 2], reverse=True))
    '''),
    _probe("builtins/sorted_key", "reject", r'''
        ws = ["bb", "a", "ccc"]
        print(sorted(ws, key=len), sorted(ws, key=len, reverse=True))
    '''),
    _probe("builtins/enumerate", "match", r'''
        names = ["a", "b", "c"]
        for i, n in enumerate(names):
            print(i, n)
        for i, n in enumerate(names, 10):
            print(i, n)
        print(list(enumerate(names)))
    '''),
    _probe("builtins/zip", "match", r'''
        for a, b in zip([1, 2, 3], ["x", "y"]):
            print(a, b)
        print(list(zip([1, 2], "ab")))
    '''),
    _probe("builtins/map_filter", "reject", r'''
        def double(x):
            return x * 2
        print(list(map(double, [1, 2, 3])), list(filter(lambda x: x > 1, [1, 2, 3])))
    '''),
    _probe("builtins/reversed", "reject", r'''
        for x in reversed([1, 2, 3]):
            print(x)
    '''),
    _probe("builtins/range_family", "match", r'''
        print(list(range(5, 0, -1)), list(range(0, 10, 3)), list(range(-3, 3)), len(range(3)))
        print(list(range(3)), list(range(0)), list(range(7, 7)), sum(range(1, 101)))
    '''),
    _probe("builtins/type_check", "match", r'''
        print(isinstance(1, int), isinstance("a", str), isinstance([1], list), isinstance((1,), tuple))
        print(isinstance(1.5, float), isinstance(True, bool), isinstance(True, int))
        print(type(1) == int, type("a") == str, type([]) == list, type(()) == tuple)
    '''),
    _probe("builtins/any_all", "match", r'''
        print(any([0, 0, 1]), all([1, 1, 0]), any([]), all([]), any(""), all([True, 1]))
    '''),
    _probe("builtins/hex_oct_bin", "match", r'''
        print(hex(255), oct(8), bin(5), hex(-16), pow(2, 10), pow(2, 10, 100))
    '''),
    _probe("builtins/len_family", "match", r'''
        print(len("abc"), len([1, 2]), len((1,)), len({"a": 1}), len({1, 2}), len(""))
    '''),
    # --- lists
    _probe("list/basic", "match", r'''
        xs = [1, 2, 3]
        print(xs, len(xs), xs[0], xs[-1], xs[1] + xs[2], xs[-3])
        ys = []
        print(ys, len(ys), bool(ys))
        zs = [0] * 4
        print(zs)
    '''),
    _probe("list/methods", "match", r'''
        xs = [3, 1]
        xs.append(4)
        xs.insert(0, 9)
        xs.remove(1)
        xs.sort()
        print(xs, xs.index(4), xs.count(3))
        xs.reverse()
        print(xs, xs.index(9), xs.count(100))
        xs.extend([7, 8])
        print(xs)
    '''),
    _probe("list/pop_del_clear", "match", r'''
        xs = [1, 2, 3, 4]
        print(xs.pop(), xs.pop(0), xs)
        del xs[1]
        print(xs)
        xs.clear()
        print(xs, len(xs))
    '''),
    _probe("list/slices", "match", r'''
        xs = list(range(8))
        print(xs[1:4], xs[:3], xs[5:], xs[-3:], xs[::2], xs[::-1], xs[6:2:-1])
        print(xs[-2:-5:-1], xs[100:], xs[:100], xs[-100:2], xs[3:3])
    '''),
    _probe("list/slice_assignment", "match", r'''
        xs = [1, 2, 3, 4, 5]
        xs[1:3] = [9]
        print(xs)
        xs[:] = [7, 7]
        print(xs)
        xs[0:0] = [0]
        print(xs)
    '''),
    _probe("list/concat_repeat_extend", "match", r'''
        a = [1, 2]
        b = [3]
        c = a + b
        d = a * 2
        print(a, b, c, d, a + [], [0] + a)
        e = [1]
        e += [2, 3]
        print(e)
    '''),
    _probe("list/nested", "match", r'''
        m = [[1, 2], [3, 4]]
        print(m, m[1][0], len(m), len(m[0]), m[0][1] + m[1][1])
        m[1].append(5)
        print(m)
    '''),
    _probe("list/comprehension", "match", r'''
        xs = [x * x for x in range(5)]
        ys = [x for x in xs if x % 2 == 0]
        zs = [x + y for x in [1, 2] for y in [10, 20]]
        print(xs, ys, zs, [c for c in "abc"], [i for i in range(10) if i % 3 == 0])
    '''),
    _probe("list/unpack", "match", r'''
        a, b, c = [1, 2, 3]
        a, b = b, a
        print(a, b, c)
        (x, y) = (3, 4)
        p, q = "hi"
        print(x, y, p, q)
    '''),
    _probe("list/star_unpack", "reject", r'''
        a, *rest = [1, 2, 3]
        first, *middle, last = range(5)
        print(a, rest, first, middle, last)
    '''),
    _probe("list/membership", "match", r'''
        xs = [1, 2, 3]
        print(2 in xs, 5 in xs, 5 not in xs, [1] in [[1], 2], 1.0 in xs, True in xs)
    '''),
    _probe("list/comparison", "match", r'''
        print([1, 2] == [1, 2], [1, 2] < [1, 3], [1, 2] < [1, 2, 0], [2] > [1, 9])
        print([1, 2] != [1, 2], [] < [0], [1, 2] <= [1, 2], ["a"] < ["b"])
    '''),
    _probe("list/aliasing", "match", r'''
        a = [1, 2]
        b = a
        b.append(3)
        print(a, b)
        c = a[:]
        c.append(4)
        print(a, c)
        d = list(a)
        d.append(5)
        print(a, d, len(d))
    '''),
    _probe("list/typed_int", "match", r'''
        xs: list[int] = [3, 1, 2]
        xs.append(4)
        xs[0] = 9
        total = 0
        for x in xs:
            total += x
        print(xs, total, len(xs), xs[1:])
    '''),
    _probe("list/typed_str", "match", r'''
        names: list[str] = ["b", "a"]
        names.append("c")
        print(names, len(names), names[1], "a" in names)
        for n in names:
            print(n, len(n))
        print(",".join(names))
    '''),
    _probe("list/typed_float", "match", r'''
        xs: list[float] = [1.5, 2.5]
        xs.append(0.5)
        t = 0.0
        for x in xs:
            t += x
        print(xs, t)
    '''),
    # --- dicts
    _probe("dict/basic", "match", r'''
        d = {"a": 1, "b": 2}
        print(d["a"], d.get("b"), d.get("z"), len(d))
        d["c"] = 3
        d["a"] = 10
        print(d, d["a"], len(d), "b" in d, "z" in d, "z" not in d)
    '''),
    _probe("dict/iteration_order", "match", r'''
        d = {"b": 2, "a": 1, "c": 3}
        for k in d:
            print(k, d[k])
        d["a"] = 9
        for k in d:
            print(k, d[k])
        print(list(d), list(d.keys()))
    '''),
    _probe("dict/items_values", "match", r'''
        d = {"a": 1, "b": 2}
        for k, v in d.items():
            print(k, v)
        print(list(d.values()), sorted(d.keys()))
    '''),
    _probe("dict/int_keys", "match", r'''
        d = {1: "a", 2: "b"}
        d[3] = "c"
        print(d[1], d[2], d.get(4), 2 in d, 9 in d, d.get(2), len(d))
        print(list(d), d)
    '''),
    _probe("dict/nested", "match", r'''
        d = {"a": {"b": 1}}
        print(d["a"]["b"], len(d), len(d["a"]))
        d["a"]["c"] = 2
        print(d["a"])
    '''),
    _probe("dict/delete", "match", r'''
        d = {"a": 1, "b": 2}
        del d["a"]
        print(len(d), "a" in d, "b" in d, d)
        d = {}
        print(d, len(d), bool(d))
    '''),
    _probe("dict/methods", "match", r'''
        d = {"a": 1, "b": 2}
        print(d.pop("a"), d.pop("zz", 9), d.setdefault("c", 3), d.setdefault("b", 7))
        print(d)
        d.update({"d": 4, "e": 5})
        print(d, len(d))
        d.clear()
        print(d, len(d))
    '''),
    _probe("dict/comprehension", "match", r'''
        d = {k: k * k for k in range(4)}
        print(d, len(d), d[3])
    '''),
    _probe("dict/comprehension_unpack", "reject", r'''
        e = {v: k for k, v in {"a": 1, "b": 2}.items()}
        print(e)
    '''),
    _probe("dict/equality", "match", r'''
        print({"a": 1} == {"a": 1}, {"a": 1} == {"a": 2}, {} == {}, {"a": 1} == {"b": 1})
        print({"a": 1, "b": 2} == {"b": 2, "a": 1}, {"a": [1]} == {"a": [1]}, {"a": 1} == [1])
    '''),
    _probe("dict/list_values", "match", r'''
        d = {"a": [1, 2]}
        d["a"].append(3)
        print(d["a"], d)
        d["b"] = []
        d["b"].append(0)
        print(d)
    '''),
    _probe("dict/typed_str_int", "match", r'''
        d: dict[str, int] = {"a": 1}
        d["b"] = 2
        d["a"] += 10
        print(d["a"], d["b"], len(d), "a" in d)
        total = 0
        for k in d:
            total += d[k]
        print(total, d.get("a", 0), d.get("zz", 7))
    '''),
    _probe("dict/typed_int_str", "match", r'''
        d: dict[int, str] = {1: "a"}
        d[2] = "b"
        for k in d:
            print(k, d[k])
        print(d[1] + d[2], len(d), d.get(3, "none"))
    '''),
    _probe("dict/typed_get_one_arg", "match", r'''
        d: dict[str, int] = {"a": 1}
        print(d.get("a"), d.get("z"))
    '''),
    _probe("dict/delete_during_iteration", "panic", r'''
        d = {"a": 1, "b": 2, "c": 3}
        print("start")
        for k in d:
            del d[k]
    '''),
    _probe("dict/insert_during_iteration", "panic", r'''
        d = {"a": 1, "b": 2}
        print("start")
        for k in d:
            d[k + "x"] = 1
        print("done", len(d))
    '''),
    _probe("dict/tuple_key", "reject", r'''
        d = {(1, 2): "p"}
        d[(3, 4)] = "q"
        print(d[(1, 2)], d[(3, 4)], (1, 2) in d)
    '''),
    # --- sets
    _probe("set/basic", "match", r'''
        s = {3, 1, 2, 1}
        print(len(s), sorted(s), 1 in s, 9 in s, 9 not in s)
        t = set()
        t.add(5)
        t.add(5)
        print(len(t), sorted(t), bool(t), bool(set()))
    '''),
    _probe("set/operations", "match", r'''
        a = {1, 2, 3}
        b = {2, 3, 4}
        print(sorted(a | b), sorted(a & b), sorted(a - b), sorted(a ^ b), sorted(b - a))
        print(a == {3, 2, 1}, a == b, {1} < a, a <= a, {1, 5} > a)
    '''),
    _probe("set/methods", "match", r'''
        s = {1, 2}
        s.add(2)
        s.add(3)
        s.discard(9)
        s.remove(1)
        print(len(s), sorted(s))
        s.update([4, 5])
        print(sorted(s))
        s.clear()
        print(s, len(s))
    '''),
    _probe("set/strings", "match", r'''
        s = set("banana")
        print(sorted(s), len(s), "a" in s, "z" in s)
        print(sorted(set(["b", "a"]) | set(["c"])), sorted(set("abc") & set("bcd")))
    '''),
    _probe("set/repr", "match", r'''
        print({1, 2, 3}, {"a"}, set())
    '''),
    # --- tuples
    _probe("tuple/basic", "match", r'''
        t = (1, "a", 3.0)
        print(t, len(t), t[1], t[-1], t[0:2], t[::-1])
        print((), (1,), (1, 2) + (3,), (1,) * 3, 2 * (1, 2))
        print((1, 2) == (1, 2), (1,) == (1, 2), (1, 2) == [1, 2], (1,) < (2,))
    '''),
    _probe("tuple/packing_unpacking", "match", r'''
        a, b = 1, 2
        a, b = b, a
        print(a, b)
        t = 1, 2
        x, y = t
        print(t, x, y, (x, y) == (1, 2))
    '''),
    _probe("tuple/function_returns", "match", r'''
        def minmax(xs):
            lo = xs[0]
            hi = xs[0]
            for x in xs:
                if x < lo:
                    lo = x
                if x > hi:
                    hi = x
            return lo, hi
        lo, hi = minmax([4, 1, 9, 3])
        print(lo, hi, minmax([2]))
    '''),
    _probe("tuple/nested_containers", "match", r'''
        pairs = [(1, "a"), (2, "b")]
        print(pairs[0][1], pairs[1], len(pairs))
        for n, s in pairs:
            print(n, s)
    '''),
    # --- control flow
    _probe("flow/while_break_continue", "match", r'''
        i = 0
        while True:
            i += 1
            if i % 2 == 0:
                continue
            if i > 7:
                break
            print(i)
        print("after", i)
    '''),
    _probe("flow/for_else", "match", r'''
        for i in range(5):
            if i == 9:
                break
        else:
            print("no break")
        for i in range(5):
            if i == 2:
                print("break at", i)
                break
        else:
            print("unreachable")
        print("end")
    '''),
    _probe("flow/while_else", "match", r'''
        i = 0
        while i < 3:
            i += 1
        else:
            print("loop finished", i)
        while True:
            break
        else:
            print("unreachable")
    '''),
    _probe("flow/nested_loops_break", "match", r'''
        found = 0
        for i in range(4):
            for j in range(4):
                if i * j == 6:
                    found = i * 10 + j
                    break
            if found:
                break
        print(found)
    '''),
    _probe("flow/if_elif_else", "match", r'''
        for x in [-1, 0, 1, 5, 100]:
            if x < 0:
                print("neg", x)
            elif x == 0:
                print("zero")
            elif x < 10:
                if x % 2 == 0:
                    print("small even", x)
                else:
                    print("small odd", x)
            else:
                print("big", x)
    '''),
    _probe("flow/ternary", "match", r'''
        x = 5
        y = "big" if x > 3 else "small"
        z = 1 if x == 1 else 2 if x == 2 else 3
        print(y, z, "a" if [] else "b", 0 or 1 if True else 2)
    '''),
    _probe("flow/match_int", "match", r'''
        for x in [0, 1, 2, 9]:
            match x:
                case 0:
                    print("zero")
                case 1:
                    print("one")
                case 2:
                    print("two")
                case _:
                    print("many", x)
    '''),
    _probe("flow/match_or_pattern", "reject", r'''
        for x in [1, 2, 3]:
            match x:
                case 1 | 2:
                    print("small")
                case _:
                    print("big")
    '''),
    _probe("flow/pass_and_none_function", "match", r'''
        def nothing():
            pass
        x = 1
        if x == 2:
            pass
        else:
            print("else")
        print(nothing())
    '''),
    _probe("flow/raise_valueerror", "panic", r'''
        print("before")
        raise ValueError("boom")
    '''),
    _probe("flow/raise_systemexit", "panic", r'''
        print("bye")
        raise SystemExit(3)
    '''),
    _probe("flow/try_except", "reject", r'''
        try:
            x = 1 / 0
        except ZeroDivisionError:
            print("caught")
        finally:
            print("finally")
    '''),
    _probe("flow/assert", "reject", r'''
        assert 1 == 1, "math broke"
        print("ok")
    '''),
    _probe("flow/walrus", "reject", r'''
        n = 10
        while (m := n - 1) > 5:
            n = m
        print(n)
    '''),
    _probe("flow/global_stmt", "reject", r'''
        g = 1
        def bump():
            global g
            g += 1
        bump()
        print(g)
    '''),
    _probe("flow/nonlocal_stmt", "reject", r'''
        def outer():
            n = 0
            def inner():
                nonlocal n
                n += 1
            inner()
            return n
        print(outer())
    '''),
    _probe("flow/with_statement", "reject", r'''
        with open("/dev/null") as f:
            print("opened")
    '''),
    _probe("flow/import_statement", "reject", r'''
        import math
        print(math.sqrt(16.0), math.floor(2.7), math.pi)
    '''),
    _probe("flow/docstring", "reject", r'''
        """Module docstring."""
        def f():
            """Function docstring."""
            return 1
        print(f())
    '''),
    _probe("flow/semicolons", "reject", r'''
        a = 1; b = 2; print(a + b)
    '''),
    _probe("flow/chained_assignment", "match", r'''
        a = b = 7
        print(a, b)
    '''),
    _probe("flow/chained_unpack", "reject", r'''
        x, y = z = (1, 2)
        print(x, y, z)
    '''),
    _probe("flow/short_circuit_calls", "match", r'''
        def yes():
            print("yes")
            return True
        def no():
            print("no")
            return False
        print(yes() or no())
        print(no() and yes())
        print(no() or yes())
        print(yes() and no())
    '''),
    # --- functions
    _probe("func/default_args", "match", r'''
        def f(a, b=2, c=3):
            return a + b + c
        print(f(1), f(1, 9), f(1, c=9), f(1, 2, 3), f(c=1, a=1))
    '''),
    _probe("func/keyword_call", "match", r'''
        def sub(a, b):
            return a - b
        print(sub(5, 2), sub(b=2, a=5), sub(a=5, b=2))
    '''),
    _probe("func/varargs", "reject", r'''
        def f(*args, **kw):
            return len(args) + len(kw)
        print(f(1, 2, x=3))
    '''),
    _probe("func/lambda", "reject", r'''
        sq = lambda x: x * x
        print(sq(4), (lambda a, b=1: a + b)(2))
    '''),
    _probe("func/positional_only", "reject", r'''
        def f(a, /, b):
            return a - b
        print(f(5, b=2))
    '''),
    _probe("func/nested_no_capture", "match", r'''
        def outer(n):
            def double(x):
                return x * 2
            def triple(x):
                return x * 3
            return double(n) + triple(n)
        print(outer(4))
    '''),
    _probe("func/closure_capture", "reject", r'''
        def counter():
            n = 0
            def inc():
                return n + 1
            return inc()
        print(counter())
    '''),
    _probe("func/annotations", "match", r'''
        def f(a: int, b: int) -> int:
            return a + b
        def g(s: str, n: int) -> str:
            return s * n
        print(f(2, 3), g("ab", 2))
    '''),
    _probe("func/recursion", "match", r'''
        def fib(n):
            if n < 2:
                return n
            return fib(n - 1) + fib(n - 2)
        def is_even(n):
            if n == 0:
                return True
            return is_odd(n - 1)
        def is_odd(n):
            if n == 0:
                return False
            return is_even(n - 1)
        print(fib(15), is_even(10), is_odd(7))
    '''),
    _probe("func/generator", "reject", r'''
        def g():
            yield 1
            yield 2
        for x in g():
            print(x)
    '''),
    _probe("func/decorator", "reject", r'''
        def shout(fn):
            def w():
                return fn().upper()
            return w
        @shout
        def hi():
            return "hi"
        print(hi())
    '''),
    _probe("func/early_return", "match", r'''
        def classify(n):
            if n < 0:
                return "neg"
            if n == 0:
                return "zero"
            return "pos"
        def find(xs, target):
            for i in range(len(xs)):
                if xs[i] == target:
                    return i
            return -1
        print(classify(-5), classify(0), classify(9), find([1, 2, 3], 9))
    '''),
    _probe("func/function_as_value", "match", r'''
        def sq(x):
            return x * x
        def apply(fn, v):
            return fn(v)
        f = sq
        print(f(4), apply(sq, 5))
    '''),
    _probe("func/implicit_none", "match", r'''
        def maybe(x):
            if x:
                return 1
        print(maybe(1), maybe(0))
    '''),
    _probe("func/string_params", "match", r'''
        def shout(s):
            return s + "!"
        def twice(s):
            return s + s
        def greet(name):
            return "hi " + name
        print(shout("a"), twice("ab"), greet("bo"))
        print(shout(twice("x")), greet(shout("y")))
    '''),
    _probe("func/list_params", "match", r'''
        def total(xs):
            s = 0
            for x in xs:
                s += x
            return s
        def with_item(xs, v):
            ys = list(xs)
            ys.append(v)
            return ys
        a = [1, 2, 3]
        print(total(a), with_item(a, 4), a)
    '''),
    _probe("func/typed_container_params", "match", r'''
        def total(xs: list[int]) -> int:
            s = 0
            for x in xs:
                s += x
            return s
        def lookup(d: dict[str, int], k: str) -> int:
            return d[k]
        print(total([1, 2, 3]), total([]), lookup({"a": 1}, "a"))
    '''),
    _probe("func/recursive_local_containers", "match", r'''
        def depth(xs):
            d = 0
            for x in xs:
                if isinstance(x, list):
                    d = max(d, depth(x) + 1)
            return d
        print(depth([1, [2, [3, [4]]], 5]), depth([]))
    '''),
    # --- classes
    _probe("class/init_and_methods", "match", r'''
        class P:
            def __init__(self, x, name):
                self.x = x
                self.name = name
            def bump(self):
                self.x += 1
                return self.x
            def greet(self):
                return "hi " + self.name
        p = P(1, "a")
        print(p.x, p.name, p.bump(), p.greet())
        q = P(5, "b")
        print(q.bump(), p.x, q.x)
    '''),
    _probe("class/class_attrs", "match", r'''
        class C:
            kind = "c"
            count = 0
        print(C.kind, C.count, C().kind)
    '''),
    _probe("class/inheritance", "match", r'''
        class A:
            def __init__(self, x):
                self.x = x
            def name(self):
                return "A"
        class B(A):
            def name(self):
                return "B"
        b = B(1)
        print(b.x, b.name(), isinstance(b, A), isinstance(b, B))
    '''),
    _probe("class/staticmethod_classmethod", "match", r'''
        class M:
            @staticmethod
            def add(a, b):
                return a + b
            @classmethod
            def make(cls):
                return cls()
        print(M.add(2, 3), type(M.make()).__name__)
    '''),
    _probe("class/dunder", "match", r'''
        class V:
            def __init__(self, x):
                self.x = x
            def __add__(self, o):
                return V(self.x + o.x)
            def __repr__(self):
                return "V(" + str(self.x) + ")"
        print(V(1) + V(2), V(3))
    '''),
    _probe("class/record_typed_lists", "interp", r'''
        class Rec:
            name: str
            ret: str
        xs: list[Rec] = []
        xs.append(Rec("a", "x"))
        xs.append(Rec("b", "y"))
        for r in xs:
            print(r.name, r.ret)
        xs[0].name = "z"
        print(xs[0].name)
    '''),
    _probe("class/record_methods", "interp", r'''
        class C:
            x: int
            def get(self) -> int:
                return self.x * 2
        c = C(3)
        print(c.get(), c.x)
        c.x = 5
        print(c.get())
    '''),
    _probe("class/record_ctor_keywords", "interp", r'''
        class P:
            x: int = 0
            y: int = 0
        print(P(y=5).x, P(y=5).y, P(7).x, P(7).y)
    '''),
    # --- I/O
    _probe("io/print_sep_end", "match", r'''
        print("a", "b", sep="-")
        print("x", end="")
        print("y", end="!\n")
        print(1, 2.5, "s", [1], None, sep=" | ")
        print()
        print("empty line above")
    '''),
    _probe("io/print_reprs", "match", r'''
        print([1, "a", 2.5, True, None], {"k": [1, (2,)]}, [(1, 2), ("a",)])
        print("", "a b", 'q"q', "q'q", "b'th", "ta\tb", "nl\nnl", "back\\slash")
        print(-0.0, 1e100, 1.5e-7, 123456789012345678.0, 0.1 + 0.2, 3.0)
    '''),
    _probe("io/print_args_evaluated_first", "match", r'''
        xs = [1]
        print(xs, xs.append(2), xs)
        d = {}
        print(d, d.setdefault("a", 1), d)
    '''),
    _probe("io/input", "match", r'''
        name = input()
        n = int(input())
        print("hello", name, n * 2)
    ''', stdin="ann\n21\n"),
    _probe("io/input_split", "match", r'''
        line = input()
        parts = line.split()
        print(len(parts), parts[0], int(parts[1]) + 1)
    ''', stdin="a 41\n"),
    # --- misc
    _probe("num/parse_dynamic_values", "match", r'''
        parts = ["12", "  7 ", "1_000"]
        total = 0
        for p in parts:
            total += int(p)
        xs = ["1.5", "1_0.5", "2.5e1"]
        t = 0.0
        for x in xs:
            t += float(x)
        print(total, t, int(input()), float(input()))
    ''', stdin="42\n2.5\n"),
    _probe("misc/typed_locals", "match", r'''
        x: int = 5
        y: float = 2.5
        s: str = "a"
        xs: list[int] = [1]
        d: dict[str, int] = {"a": 1}
        print(x, y, s, xs, d)
        x += 1
        s += "b"
        xs.append(2)
        d["b"] = 2
        print(x, s, xs, d)
    '''),
    _probe("misc/global_read_from_function", "match", r'''
        g = 5
        def f():
            return g + 1
        print(f())
        g = 10
        print(f())
    '''),
    _probe("misc/reassign_types", "match", r'''
        x = 1
        x = "a"
        x = [1, 2]
        x = 3.5
        print(x)
        y = [1]
        y = "s"
        print(y, len(y))
    '''),
    _probe("misc/identity_is", "match", r'''
        a = [1]
        b = a
        n = 1
        m = 1
        o = 2
        print(a is b, a is [1], None is None, n is m, n is o)
    '''),
    _probe("flow/del_local_name", "match", r'''
        x = 1
        y = 2
        del x
        print(y)
    '''),
    _probe("flow/del_name_then_use", "panic", r'''
        x = 1
        del x
        print("before")
        print(x)
    '''),
    _probe("func/annotated_str_repeat", "match", r'''
        def rep(s: str, n: int) -> str:
            return s * n
        print(rep("ab", 3), rep("x", 2))
    '''),
    _probe("func/annotated_int_params", "match", r'''
        def add(a: int, b: int) -> int:
            return a + b
        print(add(2, 3), add(a=1, b=2))
    '''),
    _probe("misc/del_statement", "match", r'''
        x = 1
        y = 2
        del x
        print(y)
    '''),
    _probe("misc/name_error", "panic", r'''
        print("before")
        print(nope)
    '''),
    _probe("misc/zero_division_float", "panic", r'''
        a = 1
        b = 0
        print("before")
        print(a / b)
    '''),
    _probe("misc/zero_division_int", "panic", r'''
        a = 1
        b = 0
        print("before")
        print(a // b)
    '''),
    _probe("misc/index_error", "panic", r'''
        xs = [1]
        print("before")
        print(xs[5])
    '''),
    _probe("misc/type_error_concat", "panic", r'''
        print("before")
        print("a" + 1)
    '''),
    _probe("misc/key_error", "panic", r'''
        d = {"a": 1}
        print("before", d["a"])
        print(d["zz"])
    '''),
    # --- matrix expansion: string methods by receiver representation
    _probe("str/matrix_typed_methods", "match", r'''
        s: str = "  a,b,c  "
        u: str = "你好世界你好"
        dg: str = "123"
        al: str = "abc"
        sp: str = " \t"
        up: str = "AB"
        lo: str = "ab"
        print(s.strip(), s.strip().split(","), "  x  y\tz ".split())
        print("-".join(["a", "b", "c"]), u.replace("你", "我"), lo.replace("", "."))
        print("AbC".lower(), "AbC".upper())
        print(u.find("世"), u.find("你", 1), u.rfind("你"), u.rfind("你", 0, 4), u.index("界", 1, 5))
        print(u.startswith("你好"), u.startswith("世界", 2), u.endswith("你好"), u.endswith("世界", 0, 4))
        print(u.count("你"), dg.isdigit(), al.isalpha(), sp.isspace(), up.isupper(), lo.islower())
    '''),
    _probe("str/matrix_dynamic_methods", "match", r'''
        bag = ["  a,b,c  ", "你好世界你好", "AbC", "ab", 1]
        s = bag[0]
        u = bag[1]
        c = bag[2]
        ab = bag[3]
        print(s.strip(), s.strip().split(","), c.lower(), c.upper())
        print(u.replace("你", "我"), ab.replace("", "."))
        print(u.find("世"), u.find("你", 1), u.rfind("你"), u.rfind("你", 0, 4), u.index("界", 1, 5))
        print(u.startswith("你好"), u.startswith("世界", 2), u.endswith("你好"), u.endswith("世界", 0, 4))
        print(u.count("你"), c.isalpha(), ab.islower())
    '''),
    _probe("str/matrix_literal_methods", "match", r'''
        print("  hi  ".strip(), ",".join(["a", "b"]), "ab".replace("", "-"))
        print("你好世界".find("世", 1, 4), "你好世界".endswith("世界", 0, 4))
        print("a b  c".split(), "a,b,".split(","))
    '''),
    _probe("str/matrix_charview_ops", "match", r'''
        s: str = "héllo"
        print(s[1] + s[0], s[1] * 3, s[0].upper(), s[1] == "é", ord(s[1]))
    '''),
    # --- matrix expansion: builtins separated by family
    _probe("builtins/matrix_int_float_str_repr", "match", r'''
        print(int("42"), int("0x_10", 0), int(3.9), int(True))
        print(float("1_0.5"), float(".25"), float(7), float(False))
        print(str(42), str(1.5), str(True), str(None), str([1, 2]), str((1,)), str({"a": 1}), str(set()))
        print(repr("a'b"), repr("a'\"b"), repr("\x00\n"), repr("中"), repr([1, (2,)]), repr(set()))
    '''),
    _probe("builtins/matrix_len_ord_chr_sum", "match", r'''
        ts: str = "你好"
        tl: list[int] = [1, 2, 3]
        td: dict[str, int] = {"a": 1, "b": 2}
        print(len(ts), len(tl), len(td), len((1, 2)), len({1, 2, 3}))
        print(ord("A"), ord("你"), chr(65), chr(20320))
        print(sum([1, 2, 3, 4]), sum([]))
    '''),
    _probe("builtins/matrix_isinstance", "match", r'''
        xs = [1, 1.5, "a", True, [1], (1,), {"a": 1}, {1}]
        for x in xs:
            print(isinstance(x, int), isinstance(x, float), isinstance(x, str),
                  isinstance(x, bool), isinstance(x, list), isinstance(x, tuple),
                  isinstance(x, dict))
    '''),
    _probe("builtins/matrix_container_ctors", "match", r'''
        print(list(), list((1, 2)), dict(), dict(a=1, b=2), set(), len(set([1, 1, 2])))
    '''),
    # --- matrix expansion: typed containers
    _probe("dict/matrix_typed_dss_2arg", "match", r'''
        d: dict[str, str] = {"a": "alpha", "b": "beta"}
        print(d.get("a", "x"), d.get("z", "x"), "a" in d, "z" in d)
        print(d.setdefault("b", "new"), d.setdefault("c", "gamma"), d.pop("a", "none"), d.pop("z", "none"))
        d["b"] += "!"
        print(len(d), d["b"], d["c"])
        del d["c"]
        print(len(d))
        d.clear()
        print(len(d))
    '''),
    _probe("dict/matrix_typed_dsi_dsf_dii", "match", r'''
        dsi: dict[str, int] = {"a": 1}
        dsf: dict[str, float] = {"x": 1.5}
        dii: dict[int, int] = {10: 20}
        dsi["a"] += 4
        dsf["x"] += 0.5
        dii[10] += 5
        print(dsi.get("a"), dsi.get("z"), dsi.get("z", 9), dsi.pop("a", 0))
        print(dsf.get("x"), dsf.get("z"), dsf.get("z", 2.5))
        print(dii.get(10), dii.get(99), dii.get(99, -1), dii.pop(10, 0))
    '''),
    _probe("list/matrix_typed_int_float_str", "match", r'''
        li: list[int] = [10, 20, 30]
        lf: list[float] = [1.5, 2.5]
        ls: list[str] = ["a", "你"]
        li.append(40)
        lf.append(3.5)
        ls.append("好")
        print(len(li), li[-1], 20 in li, li.pop(), li[1:3])
        print(len(lf), lf[-1], 2.5 in lf, lf[0:2])
        print(len(ls), ls[-1], "你" in ls, ls.pop(), ls[0:2])
        del li[0]
        del ls[0]
        print(li, ls)
    '''),

    # --- dynamic-layer semantics (tests/test_dynamic_semantics.py pins
    # each shape by value on every plane that can run it). A program the
    # product planes refuse or stop with a panic is kind "reject" here:
    # the Rust oracle and the C backend refuse most of these shapes with
    # their own words, and a kind has to accept every plane's loud
    # answer. The shapes the C backend answers wrongly are not listed
    # (its cells would be DIFF): the bare INT64_MIN // -1, `x /= 4`,
    # `x: str = None` (a crash there), None reaching a str slot at run
    # time, an annotated function falling off the end.
    _probe("dyn/int64_min_floordiv_minus_one", "reject", r'''
        def d(x: int, y: int) -> int:
            return x // y

        def dm(a: object, b: object) -> object:
            return a // b

        xs: list[int] = [-9223372036854775807 - 1]
        ys: list[int] = [0 - 1]
        a = -9223372036854775807 - 1
        b = 0 - 1
        print("before")
        print(d(xs[0], ys[0]))
        print(dm(a, b))
    '''),
    _probe("dyn/int64_min_mod_minus_one", "reject", r'''
        a = -9223372036854775807 - 1
        b = 0 - 1
        print(a % b, a % b == 0)

        def m(x: int, y: int) -> int:
            return x % y

        print(m(a, b), m(7, -2), m(-7, 2), m(-7, -2), m(0, -1))

        def dm(x: object, y: object) -> object:
            return x % y

        print(dm(a, b), dm(a, -1), dm(7, -2))
        x = a
        x %= b
        print(x)
        print(-9223372036854775807 % -1, 5 % -3, -5 % 3, 0 % -1, -1 % -1)
    '''),
    _probe("dyn/attribute_of_none", "reject", r'''
        x = None
        print("before")
        print(x.foo)
    '''),
    _probe("dyn/attribute_of_int", "reject", r'''
        x = 5
        print(x.foo)
    '''),
    _probe("dyn/none_argument_for_a_str_parameter", "reject", r'''
        def g(s: str) -> str:
            return s + "!"

        print(g(None))
    '''),
    _probe("dyn/dict_display_unpacking", "reject", r'''
        a = {"x": 1, "y": 2}
        b = {**a}
        print(b, len(b))
    '''),
    _probe("dyn/dict_call_unpacking", "reject", r'''
        a = {"x": 1}
        b = dict(**a)
        print(b)
    '''),
    _probe("dyn/star_unpacking_in_a_list", "reject", r'''
        a = [1, 2]
        b = [*a, 3]
        print(b)
    '''),
    _probe("dyn/star_args_in_a_call", "reject", r'''
        def f(a, b):
            print(a, b)

        xs = [1, 2]
        f(*xs)
    '''),
    _probe("dyn/int_literal_out_of_i64_range", "reject", r'''
        print(9223372036854775808)
    '''),
    # --- call arity and receiver kind (tests/test_call_arity.py): one
    # gate for every builtin / method call's argument count, one runtime
    # gate for a method-map shim whose receiver has the wrong type
    _probe("call/get_no_args", "reject", r'''
        d = {"a": 1}
        print(d.get())
    '''),
    _probe("call/append_two_args", "reject", r'''
        xs = [1, 2]
        xs.append(2, 3)
    '''),
    _probe("call/join_two_args", "reject", r'''
        print("-".join(["x"], ["y"]))
    '''),
    _probe("call/setdefault_no_args", "reject", r'''
        d = {"a": 1}
        print(d.setdefault())
    '''),
    _probe("call/insert_one_arg", "reject", r'''
        xs = [1, 2]
        print(xs.insert(0))
    '''),
    _probe("call/set_add_two_args", "reject", r'''
        t = {1, 2}
        t.add(3, 4)
    '''),
    _probe("call/set_add_no_args", "reject", r'''
        t = set([1, 2])
        t.add()
    '''),
    _probe("call/set_discard_two_args", "reject", r'''
        t = {"a"}
        t.discard("a", "b")
    '''),
    _probe("call/len_two_args", "reject", r'''
        print(len(1, 2))
    '''),
    _probe("call/len_no_args", "reject", r'''
        print(len())
    '''),
    _probe("call/len_of_static_int", "reject", r'''
        n = 7
        print(len(n))
    '''),
    _probe("call/keyword_repeated", "reject", r'''
        print("a", sep="-", sep="+")
    '''),
    _probe("call/static_int_receiver", "reject", r'''
        def g():
            r = 3
            return r.upper()
        print(g())
    '''),
    # the receiver is dynamic, so these three are refused at run time
    # on the product planes and at compile time by the oracle and ir2c
    _probe("call/str_method_on_dynamic_list", "reject", r'''
        def f(xs):
            return xs.startswith("a")
        print(f([1, 2]))
    '''),
    _probe("call/str_method_on_dynamic_dict", "reject", r'''
        def f(d):
            return d.lower()
        print(f({"a": 1}))
    '''),
    _probe("call/list_method_on_dynamic_dict", "reject", r'''
        def f(d):
            d.append(1)
        print(f({"a": 1}))
    '''),
    _probe("call/dynamic_list_index_miss", "reject", r'''
        def f(xs):
            return xs.index(9)
        print(f([1, 2]))
    '''),
    # the valid forms next to everything above: one argument where one
    # is due, optional arguments left out or given
    _probe("call/valid_forms_near_the_boundary", "match", r'''
        xs = [1, 2]
        xs.append(3)
        d = {"a": 1}
        print(xs, "-".join(["a", "b"]), "abc".find("b", 1), "abc".startswith("b", 1))
    '''),
    # --- the arguments of a str search: the needle must be a str box,
    # start/end an integer or None (static kinds at compile time, dynamic
    # values at run time). Before: find(1) SIGSEGV, find("a", "b")
    # printed -1, startswith(None) printed True, the Rust oracle
    # dereferenced the None (SIGSEGV)
    _probe("call/find_int_needle", "reject", r'''
        s = "abc"
        print(s.find(1))
    '''),
    _probe("call/index_int_needle", "reject", r'''
        s = "abc"
        print(s.index(1))
    '''),
    _probe("call/startswith_none_needle", "reject", r'''
        print("abc".startswith(None))
    '''),
    # NOT probed here, the C backend still gets them wrong (its owner's
    # list): `s.find("a", "b")` -> clang error on the generated C
    # (BADCODE) and `s.find("a", 1.5)` -> prints -1 (SILENT); both are
    # compile-time refusals on the other planes (tests/test_call_arity.py)
    _probe("call/join_non_str_items", "reject", r'''
        print("-".join([1, 2]))
    '''),
    _probe("call/join_none_item", "reject", r'''
        print("-".join(["a", None]))
    '''),
    _probe("call/replace_int_new", "reject", r'''
        s = "abc"
        print(s.replace("a", 1))
    '''),
    # None is "no bound" in CPython (it was refused at run time); ir2c
    # and the oracle do not serve the start/end forms (they reject)
    _probe("call/find_none_bounds", "reject", r'''
        s = "abc"
        print(s.find("a", None), s.find("c", None, None), s.startswith("b", None, None))
    '''),
    # a dynamic receiver: the method is picked by the box's tag at run
    # time; None and a wrong kind stop with CPython's AttributeError
    _probe("call/dynamic_index_by_tag", "reject", r'''
        def f(v: object) -> int:
            return v.index(2)
        print(f([1, 2]))
    '''),
    _probe("call/dynamic_none_receiver", "reject", r'''
        def f(s: object) -> str:
            return s.upper()
        print(f(None))
    '''),
    _probe("call/module_list_index_miss", "reject", r'''
        li = [1, 2, 3]
        print(li.index(9))
    '''),
    # --- front ends (fe2): the three front ends and the interpreter
    # refuse the same programs, and a comparison chain is evaluated like
    # CPython does it. Refusals are "reject": a plane that answers the
    # same as CPython is fine, one that answers differently is not.
    _probe("fe2/chain_short_circuit", "match", r'''
        def f(x: int) -> int:
            print("f", x)
            return x

        print(5 < f(2) < f(3))
        print(5 < f(6) < f(7))
    '''),
    _probe("fe2/chain_each_operand_once", "match", r'''
        def f(x: int) -> int:
            print("f", x)
            return x

        print(f(1) < f(2) < f(3) < f(4) < f(5))
        print(1 < f(5) < f(4) < f(3))
    '''),
    _probe("fe2/chain_contexts", "match", r'''
        def f(x: int) -> int:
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
    '''),
    _probe("fe2/chain_kinds", "match", r'''
        x = 2.5
        print(1.0 < x < 3.0, 1.0 < x < 2.0)
        s = "m"
        print("a" < s < "z", "a" < s < "k")
        y = 3
        print(y == 3 == 3, y == 3 != 3, 1 <= y <= 3 <= 3, 3 >= y >= 3 >= 4)
        i = 0
        while not (2 < i < 5):
            i += 1
        print(i)
    '''),
    _probe("fe2/chain_skips_zero_division", "panic", r'''
        def bad() -> int:
            print("bad")
            return 1 // 0

        def one() -> int:
            print("one")
            return 1

        print(5 < one() < bad())
        print("skipped bad")
        print(0 < one() < bad())
        print("never")
    '''),
    _probe("fe2/chain_skips_index", "panic", r'''
        xs = [1, 2]

        def at(i: int) -> int:
            return xs[i]

        print(9 < at(0) < at(5))
        print("skipped at(5)")
        print(0 < at(0) < at(5))
        print("never")
    '''),
    _probe("fe2/for_subscript_target", "reject", r'''
        xs = [9, 9]
        for xs[0] in range(3):
            pass
        print(xs)
    '''),
    _probe("fe2/for_dict_subscript_target", "reject", r'''
        d = {"k": 0}
        for d["k"] in range(3):
            pass
        print(d)
    '''),
    _probe("fe2/for_attribute_target", "reject", r'''
        class P:
            n: int

        p = P(1)
        for p.n in [1, 2]:
            pass
        print(p.n)
    '''),
    _probe("fe2/for_list_target", "reject", r'''
        for [a, b] in [(1, 2)]:
            print(a, b)
    '''),
    _probe("fe2/for_empty_tuple_target", "reject", r'''
        for () in [()]:
            print("x")
    '''),
    _probe("fe2/for_nested_tuple_target", "reject", r'''
        for (a, b), c in [((1, 2), 3)]:
            print(a, b, c)
    '''),
    _probe("fe2/tuple_assign_subscript_elements", "reject", r'''
        xs = [1, 2]
        xs[0], xs[1] = 1, 2
        print(xs)
    '''),
    _probe("fe2/chain_in_link", "reject", r'''
        print(1 < 2 in [True])
    '''),
    _probe("fe2/chain_is_link", "reject", r'''
        print(1 < 2 is True)
    '''),
    _probe("fe2/tilde", "reject", r'''
        print(~5)
    '''),
    _probe("fe2/pow_aug", "reject", r'''
        x = 2
        x **= 3
        print(x)
    '''),
    _probe("fe2/one_line_if", "reject", r'''
        x = 1
        if x == 1: print(1)
    '''),
    _probe("fe2/one_line_else", "reject", r'''
        x = 1
        if x == 2:
            pass
        else: print(1)
    '''),
    _probe("fe2/one_line_elif", "reject", r'''
        x = 1
        if x == 2:
            pass
        elif x == 1: print(1)
    '''),
    _probe("fe2/one_line_def", "reject", r'''
        def f() -> int: return 1

        print(f())
    '''),
    _probe("fe2/one_line_for", "reject", r'''
        for i in [1]: print(i)
    '''),
    _probe("fe2/one_line_while", "reject", r'''
        while False: pass
        print("ok")
    '''),
    _probe("fe2/one_line_class", "reject", r'''
        class C: pass

        print("ok")
    '''),
    _probe("fe2/non_ascii_identifier", "reject", r'''
        é = 1
        print(é)
    '''),
    _probe("fe2/named_escape", "reject", r'''
        print(len("\N{LATIN SMALL LETTER A}"))
    '''),
    _probe("fe2/lone_surrogate_escape", "reject", r'''
        s = "\ud83d"
        print(len(s))
    '''),
    _probe("fe2/int_out_of_range", "reject", r'''
        x = 9223372036854775808
        print(x)
    '''),
    _probe("fe2/parenthesized_i64_min_literal", "reject", r'''
        x = -(9223372036854775808)
        print(x)
    '''),
    _probe("fe2/ellipsis", "reject", r'''
        print(...)
    '''),
    _probe("fe2/complex_literal", "reject", r'''
        print(1j)
    '''),
    _probe("fe2/for_else", "reject", r'''
        r = 0
        for i in [1, 2]:
            r += i
        else:
            r += 100
        print(r)
    '''),
    _probe("fe2/comprehension_two_fors", "reject", r'''
        print([q for row in [[1, 2], [3, 4]] for q in row])
    '''),
    _probe("fe2/genexp_two_ifs", "reject", r'''
        print(list(x for x in range(9) if x > 1 if x < 8))
    '''),
    _probe("fe2/comprehension_subscript_target", "reject", r'''
        print([xs[0] for xs[0] in [[1]]])
    '''),
    _probe("fe2/comprehension_nested_tuple_target", "reject", r'''
        print([a + b + c for (a, b), c in [((1, 2), 3)]])
    '''),
    # --- a dynamic (unannotated) list passed to a parameter typed as a
    # list: the Rust oracle loaded the name as a raw list and handed the
    # callee a box where a {len, cap, items} header belongs (`ys = [1,
    # 2]; print(f(ys))` answered 4 for 2); the Python plane unboxes it
    _probe("call/pylist_arg_module_int_list", "match", r'''
        def f(xs: list[int]) -> int:
            return len(xs)
        ys = [1, 2]
        print(f(ys))
    '''),
    _probe("call/pylist_arg_local_int_list", "match", r'''
        def f(xs: list[int]) -> int:
            return len(xs)
        def g():
            ys = []
            ys.append(1)
            ys.append(2)
            return f(ys)
        print(g())
    '''),
    _probe("call/pylist_arg_module_str_list", "match", r'''
        def f(ws: list[str]) -> int:
            return len(ws[0])
        ws = []
        ws.append("ab")
        ws.append("c")
        print(f(ws))
    '''),
    _probe("call/pylist_arg_after_append", "match", r'''
        def f(xs: list[int]) -> int:
            return xs[0] + xs[1]
        ys = [1, 2]
        print(f(ys), len(ys))
        ys.append(3)
        print(f(ys))
    '''),
    # --- unannotated / -> object functions returning a module variable or
    # local scalar: the Rust oracle emitted `ret i64 ...` inside a
    # `{i32, i8*}*`-returning function (clang rejected the .ll), freed
    # local rawstrs before boxing (or double-freed on bare return), and
    # inferred `int` for `z + 1` where the Python plane stays boxed
    _probe("func/return_module_int_after_def", "match", r'''
        def f():
            return z
        z = 5
        print(f())
    '''),
    _probe("func/return_module_int_after_print", "match", r'''
        def f():
            return z
        print("start")
        z = 5
        print(f())
    '''),
    _probe("func/return_local_shadowing_module_int", "match", r'''
        z = 1
        def f():
            z = 2
            return z
        print(f())
        z = 5
        print(f(), z)
    '''),
    _probe("func/return_module_int_as_object", "match", r'''
        z = 5
        def f() -> object:
            return z
        print(f())
    '''),
    _probe("func/return_module_float_and_str", "match", r'''
        a = 2.5
        b = "hi"
        def fa():
            return a
        def fb():
            return b
        print(fa(), fb())
    '''),
    _probe("func/return_module_int_with_local_str", "match", r'''
        z = 5
        def f():
            s = "hi"
            return z
        print(f())
    '''),
]


# ---------------------------------------------------------------- runner

def _ensure():
    """Never measure a stale plane: rebuild what is older than its sources."""
    sys.path.insert(0, os.path.join(REPO, "tools"))
    import selfhost_build as sb
    sb.ensure_siluc()
    env = dict(os.environ)
    cargo = os.path.expanduser("~/.cargo/bin")
    env["PATH"] = cargo + os.pathsep + env.get("PATH", "")
    r = subprocess.run(["cargo", "build", "-q"],
                       cwd=os.path.join(REPO, "reference", "rust"),
                       env=env, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit("probe battery: cargo build failed:\n" + r.stderr[-2000:])


def _build_ir2c(workdir):
    out = os.path.join(workdir, "ir2c")
    r = subprocess.run([PY, "-m", "silu", "build",
                        os.path.join(REPO, "selfhost", "ir2c.si"), "-o", out],
                       cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit("probe battery: cannot build ir2c:\n"
                         + (r.stderr + r.stdout)[-2000:])
    return out


def run_probe(probe, planes):
    """(probe, reference (rc, stdout) or None, {plane: Cell}). The reference
    is None for a probe that is not a valid program of its kind."""
    with tempfile.TemporaryDirectory() as td:
        py = os.path.join(td, "p.py")
        si = os.path.join(td, "p.si")
        for path in (py, si):
            with open(path, "w") as h:
                h.write(probe.src)
        stdin = probe.stdin or ""
        raw = (_run_interp(si, stdin) if probe.kind == "interp"
               else _run([PY, py], RUN_TIMEOUT, input=stdin))
        if raw is None or (raw.returncode != 0
                           and probe.kind in ("match", "interp")):
            return probe, None, {}
        cells = {name: PLANES[name](si, td, stdin, raw.returncode, raw.stdout)
                 for name in planes}
        # a compiler's refusal quotes the path it was given, and that
        # path holds this run's temporary directory: masked, so the same
        # refusal reads the same in the baseline on every run
        cells = {name: cell._replace(
            detail=cell.detail.replace(td, "<tmp>"),
            msg=cell.msg.replace(td, "<tmp>") if cell.msg else cell.msg)
            for name, cell in cells.items()}
        return probe, (raw.returncode, raw.stdout), cells


def judge(results, baseline, full):
    """Findings = cells outside their kind's contract that the baseline
    does not explain, and baseline entries that no longer apply - for the
    cross-plane checks as for the cells. Entries are only presumed gone
    when every probe ran on every plane (full)."""
    counters = {plane: Counter() for plane in PLANES}
    cross = {what: Counter() for what in CROSS}
    findings = []
    seen = {"cells": set(), **{what: set() for what in CROSS}}
    for probe, ref, cells in results:
        if ref is None:
            findings.append(("INVALID", probe.key, "",
                             "the reference does not run this probe cleanly", ""))
            continue
        for plane, cell in cells.items():
            counters[plane][cell.verdict] += 1
            key = f"{probe.key}/{plane}"
            seen["cells"].add(key)
            if cell.verdict in ACCEPTED[probe.kind]:
                if key in baseline["cells"]:
                    findings.append(("STALE", key, cell.verdict,
                                     "now acceptable, drop the entry", ""))
                continue
            entry = baseline["cells"].get(key)
            if entry is None:
                findings.append(("NEW", key, cell.verdict, "not in baseline", cell.detail))
            elif entry["verdict"] != cell.verdict:
                findings.append(("CHANGED", key, cell.verdict,
                                 f"baseline says {entry['verdict']}", cell.detail))
            elif not entry.get("why"):
                findings.append(("UNANNOTATED", key, cell.verdict,
                                 "baseline entry has no reason", cell.detail))
        for what, (compared, detail) in cross_plane(cells, list(cells)).items():
            if not compared:
                continue
            cross[what]["compared"] += 1
            key = f"{probe.key}/{what}"
            seen[what].add(key)
            if detail is None:
                cross[what]["agree"] += 1
                if key in baseline[what]:
                    findings.append(("STALE", key, "",
                                     "the planes now agree, drop the entry", ""))
                continue
            cross[what]["diverge"] += 1
            entry = baseline[what].get(key)
            if entry is None:
                findings.append(("NEW", key, what.upper(), "not in baseline", detail))
            elif not entry.get("why"):
                findings.append(("UNANNOTATED", key, what.upper(),
                                 "baseline entry has no reason", detail))
    if full:
        for section, keys in seen.items():
            for key in sorted(set(baseline[section]) - keys):
                findings.append(("STALE", key, "",
                                 "probe or plane no longer reports it", ""))
    return counters, cross, findings


def report(results, counters, cross, findings, planes, quiet):
    width = max(len(p) for p in planes)
    head = "plane".ljust(width) + "".join(v.rjust(9) for v in VERDICTS)
    print(head)
    for plane in planes:
        print(plane.ljust(width)
              + "".join(str(counters[plane][v]).rjust(9) for v in VERDICTS))
    if findings and not quiet:
        print()
        for what, key, verdict, why, detail in findings:
            line = f"{what:<12} {key}"
            if verdict:
                line += f"  {verdict}"
            print(line + f"  [{why}]")
            if detail:
                print(f"{'':<14}{detail}")
    # last, so that a gate printing the last line (tools/gates.sh) shows it
    line = (f"{len(results)} probes x {len(planes)} planes; "
            f"{sum(sum(c.values()) for c in counters.values())} cells; "
            f"{len(findings)} findings")
    for what, same, label in (("parity", "identical", "parity divergences"),
                              ("panicmsg", "same text", "PANICMSG divergences")):
        if not cross[what]["compared"]:
            continue
        n = cross[what]["diverge"]
        unlisted = sum(1 for finding in findings
                       if finding[1].endswith(f"/{what}") and finding[0] != "STALE")
        text = f"{n} {label}"
        if n:
            text += (f" ({n - unlisted} baselined, {unlisted} not)" if unlisted
                     else " (baselined)")
        line += (f"; {what}: {cross[what]['compared']} compared, "
                 f"{cross[what]['agree']} {same}, {text}")
    print(line)


def main():
    global IR2C_BIN
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("-k", "--grep", default="", help="probe key substring")
    ap.add_argument("-p", "--planes", default=",".join(PLANES),
                    help="comma separated subset of: " + ",".join(PLANES))
    ap.add_argument("-j", "--jobs", type=int, default=8)
    ap.add_argument("--no-ensure", action="store_true",
                    help="skip rebuilding the plane binaries")
    ap.add_argument("--update-baseline", action="store_true",
                    help="rewrite the baseline from this run")
    ap.add_argument("-q", "--quiet", action="store_true",
                    help="summary only (no per-finding detail)")
    args = ap.parse_args()

    planes = [p for p in args.planes.split(",") if p]
    unknown = [p for p in planes if p not in PLANES]
    if unknown:
        raise SystemExit(f"probe battery: unknown plane(s) {unknown}")
    probes = _pinned() + EXPLORATORY
    keys = Counter(p.key for p in probes)
    dupes = [k for k, n in keys.items() if n > 1]
    if dupes:
        raise SystemExit(f"probe battery: duplicate probe keys {dupes}")
    if args.grep:
        probes = [p for p in probes if args.grep in p.key]

    if not args.no_ensure:
        _ensure()
    with tempfile.TemporaryDirectory() as workdir:
        IR2C_BIN = _build_ir2c(workdir) if "ir2c" in planes else None
        try:
            with ThreadPoolExecutor(max_workers=args.jobs) as pool:
                results = list(pool.map(lambda p: run_probe(p, planes), probes))
        finally:
            IR2C_BIN = None

    baseline = load_baseline()
    full = not args.grep and set(planes) == set(PLANES)
    counters, cross, findings = judge(results, baseline, full)
    report(results, counters, cross, findings, planes, args.quiet)

    if args.update_baseline:
        new = updated(results, baseline)
        write_baseline(new)
        todo = sum(1 for section in new.values() for v in section.values()
                   if not v.get("why"))
        sizes = ", ".join(f"{len(new[s])} {s}" for s in ("cells", *CROSS))
        print(f"baseline rewritten: {sizes}; {todo} entries without a reason")
    return 1 if findings else 0


def updated(results, baseline):
    """The baseline as this run found it. A refusal explains itself (the
    compiler's message is the reason); every other entry keeps its reason
    only while the planes still report it, and has none otherwise - the
    gate stays red until one is written. Entries that a run on a subset
    of the planes could not observe stay as they are."""
    new = {section: {} for section in ("cells", *CROSS)}
    covered = {section: set() for section in new}
    for probe, _ref, cells in results:
        for plane, cell in cells.items():
            key = f"{probe.key}/{plane}"
            covered["cells"].add(key)
            if cell.verdict in ACCEPTED[probe.kind]:
                continue
            old = baseline["cells"].get(key)
            if cell.verdict == "REJECT":
                why = REJECT_REASON.get(plane, "loud: ") + cell.detail
            else:
                same = old is not None and old["verdict"] == cell.verdict
                why = old["why"] if same else ""
            new["cells"][key] = {"verdict": cell.verdict, "why": why}
        for what, (compared, detail) in cross_plane(cells, list(cells)).items():
            if not compared:
                continue
            key = f"{probe.key}/{what}"
            covered[what].add(key)
            if detail is not None:
                old = baseline[what].get(key)
                new[what][key] = {"why": old.get("why", "") if old else ""}
    for section in new:
        new[section].update({k: v for k, v in baseline[section].items()
                             if k not in covered[section]})
    return new


# how a recorded refusal reads: the compiler's own message, introduced
# per plane. The C backend refuses whole families of the language, so its
# entries say so rather than repeat "unsupported ..." hundreds of times.
REJECT_REASON = {
    "ir2c": "ir2c subset boundary (loud reject): ",
}

BASELINE_NOTE = (
    "Known, accepted non-MATCH cells of tools/probe_battery.py, one entry per "
    "(probe/plane) with the reason it is accepted. Two sections hold the "
    "checks that compare the planes of one probe with each other: `parity` "
    "the probes whose .ll the two converters (siluc1, silu-conv) emit "
    "differently, `panicmsg` the probes whose run-time failure the compiled "
    "planes describe differently. A gate run is clean when every cell is "
    "MATCH, is allowed by its probe's kind, or is listed here with the same "
    "verdict, and every parity or panicmsg divergence is listed with its "
    "reason - the lists may only shrink. Edit with --update-baseline, then "
    "annotate every entry that lost its reason."
)


def load_baseline():
    """The baseline file; a file from before a section existed reads as
    having an empty one."""
    doc = {}
    if os.path.exists(BASELINE):
        with open(BASELINE) as h:
            doc = json.load(h)
    for section in ("cells", *CROSS):
        doc.setdefault(section, {})
    return doc


def write_baseline(doc):
    sections = {name: dict(sorted(doc[name].items()))
                for name in ("cells", *CROSS)}
    with open(BASELINE, "w") as h:
        json.dump({**sections, "note": BASELINE_NOTE},
                  h, indent=2, ensure_ascii=False)
        h.write("\n")


if __name__ == "__main__":
    sys.exit(main())
