"""SLOW LAYER. The C backend's output under a real AddressSanitizer.

selfhost/ir2c.si compiles Silu IR to C with a runtime of its own (about
150 hand-written static helpers): a second implementation of the
semantics the .ll runtime implements, and historically the plane that
crashed most. No sanitizer had ever run on it - although for C it is
zero-config: clang's own front end instruments a .c file (the attribute
step in tools/asan_run.py exists only because a `.ll` input has none).

The pipeline is the m5 gate's (tests/test_selfhost_m4.py,
test_m5_benchmarks_match_cpython): front end -> ir2c -> C -> clang, for
every benchmarks/*.si and for the lead programs below. m5 compares the
benchmark answers with CPython; this gate builds the same C twice,
instrumented and plain, and asks the memory-safety half: no report,
same exit status and stdout.

The leads are the small programs on which the C backend was seen to
answer wrongly or crash (reference/STATUS.md, 2026-12-05). Under the
sanitizer they split three ways, and the split is the point: three are
merely wrong (same bytes instrumented or not - a wrong answer the
sanitizer cannot see), two make a REAL report and two emit C the
compiler rejects. The last four are pinned strict; a benchmark or lead
ir2c refuses outright is skipped with its message (the C backend covers
a subset of the language and says so).

The control first proves that this clang really reports a one-byte
over-read in a .c file built with these flags.
"""

import glob
import os
import subprocess
import sys
import tempfile

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))

import asan_run  # noqa: E402
from tests import asan_programs as ap  # noqa: E402

PY = sys.executable
IR2C_SRC = os.path.join(REPO, "selfhost", "ir2c.si")
SANITIZE = ("-fsanitize=address", "-fno-omit-frame-pointer")

# malloc(2), then print the third byte: the shape of the over-reads
# every ASan gate in this directory exists for
CONTROL_C = ("#include <stdio.h>\n#include <stdlib.h>\n"
             "int main(void) { char *p = malloc(2); p[0] = 1; p[1] = 2;\n"
             "  printf(\"%d\\n\", (unsigned char)p[2]); return 0; }\n")

RUN_TIMEOUT = 900

# (id, source). Memory-safe today unless listed in OPEN_C.
LEADS = [
    ("fn_local_str_elem_copy",
     "words = [\"a\", \"bb\", \"ccc\"]\n"
     "def first_len() -> int:\n"
     "    w = words[1]\n"
     "    return len(w)\n"
     "print(first_len())\n"),
    ("loop_var_after_range_for",
     "def f() -> int:\n"
     "    for i in range(3):\n"
     "        pass\n"
     "    return i\n"
     "print(f())\n"),
    ("aug_index_evaluated_twice",
     "def key(log: list) -> int:\n"
     "    log.append(1)\n"
     "    return 0\n\n"
     "def val(log: list) -> int:\n"
     "    log.append(2)\n"
     "    return 5\n\n"
     "xs = [10, 20]\n"
     "log = []\n"
     "xs[key(log)] += val(log)\n"
     "print(xs[0], xs[1], len(log), log[0], log[1])\n"),
    ("str_list_elem_aug",
     "words = [\"a\", \"b\"]\n"
     "words[1] += \"c\"\n"
     "print(words[1])\n"),
    ("list_elem_into_str_slot_aug",
     "s = \"abc\"\n"
     "t = [s[1], s[2]]\n"
     "print(t, \"b\", \"c\", s[1], s[2])\n"
     "u: str = t[0]\n"
     "u += \"!\"\n"
     "print(u, \"b\", t[0])\n"),
    ("dict_literal_str_global_subscript",
     "s = \"h\u00e9llo\"\n"
     "c: str = s[1]\n"
     "c += \"x\"\n"
     "print(c, \"\u00e9\", s[1], s[0])\n"
     "d = {\"k\": s[2]}\n"
     "v: str = s[3]\n"
     "v += \"q\"\n"
     "print(v, \"l\", s[3], d[\"k\"])\n"),
    ("local_list_aug_and_elem_return",
     "def f(n: int) -> int:\n"
     "    xs = []\n"
     "    i = 0\n"
     "    while i < n:\n"
     "        xs.append(i)\n"
     "        i += 1\n"
     "    xs[n - 1] *= 3\n"
     "    return xs[n - 1]\n"
     "print(f(4))\n"),
]

# C-backend programs that do not pass today, and what the sanitizer or
# the compiler says (first frames symbolised with atos). The backend is
# being rewritten elsewhere; pinned, not fixed. Strict: the fix turns
# the pin red (XPASS) until it is dropped.
OPEN_C = {
    "lead/str_list_elem_aug":
        "ASan: SEGV on a wild address, read, in main. ir2c emits "
        "`list_set(words, 1, list_get(words, 1) + (int64_t)LIT(2))` - "
        "pointer arithmetic on a Str*: a str aug-assign on a list[str] "
        "element emitted as int addition (plain build prints an empty "
        "line; CPython: bc)",
    "lead/list_elem_into_str_slot_aug":
        "ASan: SEGV on a wild address, read: str_add + 652 <- "
        "main + 1540. ir2c emits `v_u = pget(v_t, 0); v_u = "
        "str_add(v_u, LIT(3))` - pget hands str_add something that is "
        "not a Str* (plain build prints the garbage bytes "
        "\\x01\\x00\\x00\\x00! and runs on; CPython: b!)",
    "lead/dict_literal_str_global_subscript":
        "ir2c's C does not compile: `dict_set(d, LIT(3), (int64_t)"
        "(intptr_t)str_at(v_s, 2))` uses a module-level str global "
        "that is never declared (clang: use of undeclared identifier "
        "'v_s')",
    "lead/local_list_aug_and_elem_return":
        "ir2c's C does not compile: `return pget(v_xs, (v_n - 1))` "
        "returns PObj* from an int64_t function (clang: incompatible "
        "pointer to integer conversion)",
}


def benchmarks():
    return sorted(glob.glob(os.path.join(REPO, "benchmarks", "*.si")))


def cases():
    out = [os.path.basename(path) for path in benchmarks()]
    out += ["lead/" + pid for pid, _src in LEADS]
    return out


def _clang_c(c_path, binary, *extra):
    """`clang -O1 -g` of a C file, plus `extra` (SANITIZE) -> binary;
    AsanSetupError with the compiler's first line when it refuses."""
    r = subprocess.run(["clang", "-O1", "-g", *extra, c_path, "-o", binary,
                        "-lm"], capture_output=True, text=True, timeout=1800)
    if r.returncode != 0 or not os.path.exists(binary):
        first = next((line for line in r.stderr.split("\n")
                      if "error:" in line), r.stderr.strip().split("\n")[-1])
        raise asan_run.AsanSetupError(
            "clang on ir2c output failed: " + first[:300])
    return binary


def _to_c(ir2c_bin, source_path, out_c):
    """None, or why the front end / ir2c refused the program."""
    ir = subprocess.run([PY, "-m", "silu", "ir", source_path,
                         "--format", "json"],
                        capture_output=True, text=True, cwd=REPO, timeout=600)
    if ir.returncode != 0 or not ir.stdout:
        return "front end: " + ir.stderr.strip().split("\n")[-1][:200]
    c = subprocess.run([ir2c_bin], input=ir.stdout, capture_output=True,
                       text=True, timeout=300)
    if c.returncode != 0:
        return "ir2c: " + (c.stdout + c.stderr).strip().split("\n")[-1][:200]
    with open(out_c, "w", encoding="utf-8") as h:
        h.write(c.stdout)
    return None


@pytest.fixture(scope="module")
def built():
    """{case: (asan binary, plain binary) | ("refused", why) |
    ("badcode", why)}."""
    work = tempfile.mkdtemp(prefix="silu_ir2c_asan_")
    ir2c_bin = os.path.join(work, "ir2c")
    r = subprocess.run([PY, "-m", "silu", "build", IR2C_SRC, "-o", ir2c_bin],
                       capture_output=True, text=True, cwd=REPO, timeout=1800)
    assert r.returncode == 0, "cannot build ir2c: %s" % (r.stderr + r.stdout)[-600:]
    out = {}
    sources = [(os.path.basename(path), path) for path in benchmarks()]
    for pid, src in LEADS:
        path = os.path.join(work, pid + ".si")
        with open(path, "w", encoding="utf-8") as h:
            h.write(src)
        sources.append(("lead/" + pid, path))
    for n, (case, path) in enumerate(sources):
        # one set of files per program: they are all built before any
        # of them runs, so a shared name would make every cell the last
        # binary built
        stem = "p%d" % n
        c_path = os.path.join(work, stem + ".c")
        why = _to_c(ir2c_bin, path, c_path)
        if why is not None:
            out[case] = ("refused", why)
            continue
        try:
            out[case] = (
                _clang_c(c_path, os.path.join(work, stem + ".asan"), *SANITIZE),
                _clang_c(c_path, os.path.join(work, stem + ".plain")))
        except asan_run.AsanSetupError as exc:
            out[case] = ("badcode", str(exc))
    yield out
    ap.remove_quietly(work)


def test_known_overread_in_c_is_reported(tmp_path):
    """The control: this clang instruments a .c file built with the
    gate's flags and reports a one-byte over-read."""
    c_path = tmp_path / "control.c"
    c_path.write_text(CONTROL_C, encoding="utf-8")
    binary = _clang_c(str(c_path), str(tmp_path / "control"), *SANITIZE)
    assert asan_run.run(binary).kind == "heap-buffer-overflow"


def _case(case):
    marks = [pytest.mark.xfail(strict=True, raises=AssertionError,
                              reason=OPEN_C[case])] if case in OPEN_C else []
    return pytest.param(case, id=case, marks=marks)


@pytest.mark.parametrize("case", [_case(c) for c in cases()])
def test_c_backend_output_is_memory_safe(built, case):
    status = built[case]
    if status[0] == "refused":
        pytest.skip("ir2c refuses it: " + status[1])
    assert status[0] != "badcode", status[1]  # C the compiler rejects
    asan_binary, plain_binary = status
    result = asan_run.run(asan_binary, timeout=RUN_TIMEOUT)
    assert result.kind is None, "%s: %s\n%s" % (
        case, result.summary, result.stderr[-4000:])
    plain_rc, plain_out = ap.run_plain(plain_binary)
    assert plain_rc is not None, "%s: the plain build did not exit" % case
    assert (result.returncode, result.stdout) == (plain_rc, plain_out), (
        "%s: instrumented run %r, plain %r" % (
            case, (result.returncode, result.stdout[:200]),
            (plain_rc, plain_out[:200])))
