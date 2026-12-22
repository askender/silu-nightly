"""The siluc C driver under a REAL AddressSanitizer, and the daemon
contracts that used to fail without a word.

tools/siluc_main.c is the one command between the user and the
compilers (`siluc file.si -o prog`). Its output is byte-compared with
the other planes everywhere else; nothing looked at what the driver
does with its own memory. Every case below was wrong at least once
(2026-12-04: reproduced under ASan first, fixed second):

  try_forward    the reply buffer was exactly `cap` bytes and the
                 terminator went to resp[got] with got == cap - one
                 byte past an 8MB allocation - and the verdict of a
                 build that had SUCCEEDED was cut off with the 8MB
  header_decls   64KB and 256KB stack arrays, appended to with strcat
  decls          and no bound
  read_all       ftell() == -1 (a pipe) became malloc(0) plus
                 fread(buf, 1, (size_t)-1, f): a heap overflow of
                 whatever the writer sent
  serve loop     select() failing with EINTR was taken for the idle
                 timeout: the daemon tore itself down on a signal
  sockaddr_un    a socket path longer than sun_path was cut to fit:
                 the daemon bound - and never unlinked - another name
  build key      a hash of the main source alone: an imported module
                 or a replaced siluc1 left the daemon answering
                 CACHED with a binary the direct path no longer made

A script standing in for siluc1 is how a case reaches a shape today's
compiler does not emit (it puts its declares at the END of the module
and its runtime has ~28KB of symbols): the driver's bounds must not
rest on what the compiler happens to produce.

The daemon tests drive a private `siluc --serve` on a cache home under
/tmp: the socket path has to fit sockaddr_un, and pytest's tmp_path is
already too deep for that on macOS.
"""

import glob
import os
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace

import pytest

from tests import REPO

sys.path.insert(0, os.path.join(REPO, "tools"))

import asan_run  # noqa: E402

DRIVER_SRC = os.path.join(REPO, "tools", "siluc_main.c")
SILUC1 = os.path.join(REPO, "siluc1")
PY = sys.executable
ASAN_BUILD = ("clang", "-O1", "-g", "-fsanitize=address", "-fno-omit-frame-pointer")

# the old cut-off in try_forward: a reply had to pass it to reach the
# out-of-bounds terminator (8 << 20 bytes)
OLD_REPLY_CAP = 8 << 20
# 206 bytes a line; one cold request runs the compiler twice (runtime
# probe, then the build), so a reply carries 2 x DIAG_LINES lines
DIAG_LINE = "d" * 200
DIAG_LINES = 50_000

CONTROL_C = """\
#include <stdio.h>
#include <stdlib.h>
int main(void) { char *p = malloc(2); printf("%d\\n", (unsigned char)p[2]); return 0; }
"""

# The driver splits a module at `\ndefine i32 @"main"()`: everything
# before it is the runtime part, whose `declare` lines are copied into
# header_decls (64KB). main has to be spelled the way the driver looks
# for it - unquoted, the whole module passes for the runtime, the body
# is empty and the case exercises nothing.
STUB_DECLARES = """\
import sys
sys.stdin.read()
print("; ModuleID = 'stub'")
for i in range(2500):
    print('declare void @\\"ext_fn_%05d\\"(i64)' % i)
print('define i32 @\\"main\\"() {')
print('entry:')
print('  ret i32 7')
print('}')
"""

# runtime symbols whose synthesized declarations outgrow decls (1000 x
# ~420 bytes): long signatures, all referenced by the body (main)
STUB_SYMBOLS = """\
import sys
sys.stdin.read()
PARAMS = ", ".join("i64 %%p%d" % j for j in range(40))
ARGS = ", ".join("i64 0" for j in range(40))
print("; ModuleID = 'stub'")
for i in range(1000):
    print('define void @"rt_fn_%04d"(%s) {' % (i, PARAMS))
    print('entry:')
    print('  ret void')
    print('}')
print('define i32 @\\"main\\"() {')
print('entry:')
for i in range(1000):
    print('  call void @"rt_fn_%04d"(%s)' % (i, ARGS))
print('  ret i32 9')
print('}')
"""

# the real compiler, plus a diagnostics stream no fixed buffer holds
NOISY_STUB = """\
import subprocess
import sys
r = subprocess.run([%r], stdin=sys.stdin, stdout=sys.stdout)
sys.stderr.write(%r * %d)
sys.exit(r.returncode)
"""

# a compiler that dies on a signal instead of refusing. SIGKILL is the
# OOM killer's signal, and one macOS writes no crash report for (an
# abort or a segmentation fault would leave one per run)
KILLED_STUB = """\
import os
import signal
import sys
sys.stdin.read()
os.kill(os.getpid(), signal.SIGKILL)
"""

TALKATIVE_KILLED_STUB = """\
import os
import signal
import sys
sys.stdin.read()
print("TypeError: boom")
sys.stdout.flush()
os.kill(os.getpid(), signal.SIGKILL)
"""

# answers the version probe, dies on every real invocation
KILLED_CLANG = """\
#!/bin/sh
case "$1" in --version) echo "Apple clang (a stand-in)"; exit 0;; esac
kill -9 $$
"""

# siluc's own daemon loop (main -> serve_mode) under a caught signal.
# exit 42: alive after the interrupt and still serving; the client's
# verdict reaches the loop through a non-blocking pipe.
EINTR_HARNESS = r"""
#define main siluc_program_main
#include "siluc_main.c"
#undef main
#include <fcntl.h>
#include <signal.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <sys/un.h>
#include <unistd.h>

static volatile sig_atomic_t g_ticks;
static int g_report_rd = -1;

static void on_tick(int sig) {
    (void)sig;
    g_ticks++;
    if (g_ticks < 2) return; /* tick 1 is the interrupt under test */
    char v = 'N';
    ssize_t n = read(g_report_rd, &v, 1); /* O_NONBLOCK: EAGAIN till the client is done */
    if (n == 1) _exit(v == 'Y' ? 42 : 43);
    if (n == 0 || g_ticks > 30) _exit(44);
}

static int run_client(const char *sock, int report_fd) {
    sleep(2); /* after tick 1 */
    struct sockaddr_un addr;
    int fd = socket(AF_UNIX, SOCK_STREAM, 0), ok = 0;
    char buf[64];
    ssize_t n;
    memset(&addr, 0, sizeof addr);
    addr.sun_family = AF_UNIX;
    strcpy(addr.sun_path, sock);
    if (fd >= 0 && connect(fd, (struct sockaddr *)&addr, sizeof addr) == 0
            && write(fd, "PING\n", 5) == 5
            && (n = read(fd, buf, sizeof buf)) > 0
            && strncmp(buf, "ERR", 3) == 0)
        ok = 1; /* "ERR bad request": a live daemon answered */
    if (fd >= 0) close(fd);
    char v = ok ? 'Y' : 'N';
    write(report_fd, &v, 1);
    _exit(ok ? 0 : 1);
}

int main(int argc, char **argv) {
    int p[2];
    struct sigaction sa;
    struct itimerval it = {{1, 0}, {1, 0}}; /* SIGALRM every second */
    if (argc != 2 || pipe(p) != 0) return 2;
    if (fork() == 0) { close(p[0]); return run_client(argv[1], p[1]); }
    close(p[1]);
    fcntl(p[0], F_SETFL, O_NONBLOCK);
    g_report_rd = p[0];
    memset(&sa, 0, sizeof sa);
    sa.sa_handler = on_tick; /* no SA_RESTART: select() must return EINTR */
    sigaction(SIGALRM, &sa, NULL);
    setitimer(ITIMER_REAL, &it, NULL);
    char *av[] = {(char *)"siluc", (char *)"--serve", NULL};
    siluc_program_main(2, av); /* the daemon loop never returns */
    return 3;
}
"""

LEGAL = """\
def add(a: int, b: int) -> int:
    return a + b

xs: list[int] = []
total: int = 0
for i in range(10):
    xs.append(i * i)
    total += add(i, total)
print(total, len(xs), xs[-1], xs[2:5])
d: dict[str, int] = {}
d["a"] = 1
d["b"] = 2
print(d["a"] + d["b"], "a" in d, len(d))
s: str = "Hello, Silu"
up: str = s.upper()
low: str = s.lower()
replaced: str = low.replace("silu", "world")
print(up, replaced, len(s), s[7:], s.find("Silu"))
x: float = 1.5
print(x * 2.0, 7 / 2, 7 // 2, 7 % 3)
print(2 ** 10, True, not True, 1 < 2 and 2 < 3)
"""


def _short_dir(prefix):
    """A private directory under /tmp (see the module docstring)."""
    return tempfile.mkdtemp(prefix="siluc-drv-" + prefix + "-", dir="/tmp")


_KEYS = {}


def _slot_key(driver):
    """The name of the runtime slot a driver computes for its own
    toolchain - the same FNV-1a as compute_slot_dir() in
    tools/siluc_main.c: the siluc1 binary's bytes, then the clang
    version line. A mirror on purpose: if the driver's key changes,
    every test that finds a socket or a cache file through it fails."""
    siluc1 = os.path.join(os.path.dirname(driver), "siluc1")
    try:
        st = os.stat(siluc1)
        stamp = (st.st_mtime_ns, st.st_size)
    except OSError:
        stamp = None
    hit = _KEYS.get((driver, stamp))
    if hit:
        return hit
    h = 1469598103934665603

    def mix(data):
        nonlocal h
        for b in data:
            h = ((h ^ b) * 1099511628211) & 0xFFFFFFFFFFFFFFFF

    if stamp is None:
        mix(b"no siluc1")
    else:
        with open(siluc1, "rb") as fh:
            mix(fh.read())
    ver = subprocess.run(["clang", "--version"], capture_output=True,
                         text=True, timeout=60)
    if ver.returncode == 0 and ver.stdout:
        mix(ver.stdout.split("\n", 1)[0].encode())
    else:
        mix(b"no clang")
    key = "%016x" % h
    _KEYS[(driver, stamp)] = key
    return key


def _slot(cache, driver):
    """The runtime slot of this driver's toolchain under `cache`:
    rt.ll / rt.o / builds.log / the daemon socket live in it."""
    return os.path.join(cache, "silu-runtime", "driver",
                        "rt-" + _slot_key(driver))


def _sock(cache, driver):
    return os.path.join(_slot(cache, driver), "silucd.sock")


def _env(cache, **extra):
    """The environment of every driver run here: a private cache home,
    the sanitizer quiet about the leaks a one-shot driver is allowed,
    and nothing inherited that would select the daemon path."""
    env = dict(os.environ, XDG_CACHE_HOME=cache,
               ASAN_OPTIONS=asan_run.ASAN_OPTIONS)
    for name in ("SILUC_DAEMON", "SILUC_DEBUG"):
        env.pop(name, None)
    env.update(extra)
    return env


def _compile(src, out, *extra):
    r = subprocess.run([*ASAN_BUILD, *extra, src, "-o", out],
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-2000:]
    return out


def _clean(r):
    """A run the sanitizer did not comment on (both report shapes:
    AddressSanitizer aborts on macOS, exits 1 on Linux)."""
    assert "Sanitizer:" not in r.stderr, r.stderr[-3000:]


def _drive(toolchain, src, out, cache, timeout=600, **extra):
    r = subprocess.run([toolchain.driver, str(src), "-o", str(out)],
                       cwd=REPO, env=_env(cache, **extra),
                       capture_output=True, text=True, timeout=timeout)
    _clean(r)
    return r


def _run(binary):
    return subprocess.run([binary], capture_output=True, text=True,
                          timeout=120)


def _cpython(src):
    """The expected output: the same source run by CPython, the only
    authority for expected values in this repo. Without a bytecode
    cache: the app's imported module is rewritten with the SAME size a
    moment later, and a __pycache__ entry from the first run whose
    recorded (second, size) still matches is imported stale - the
    oracle then answered 10 for a module that says 20 (CI, 4c66b14)."""
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([PY, os.path.basename(src)],
                       cwd=os.path.dirname(src), capture_output=True,
                       text=True, timeout=60, env=env)
    assert r.returncode == 0, r.stderr
    return r.stdout


def _install_stub(bin_dir, body):
    """A script standing in for siluc1 beside the driver: the source on
    stdin, the module on stdout. The driver's `pass` probe - it asks
    for the runtime prefix - runs the same script."""
    script = os.path.join(bin_dir, "_siluc1_stub.py")
    with open(script, "w", encoding="utf-8") as h:
        h.write(body)
    stub = os.path.join(bin_dir, "siluc1")
    with open(stub, "w", encoding="utf-8") as h:
        h.write("#!/bin/sh\nexec '%s' '%s'\n" % (PY, script))
    os.chmod(stub, 0o755)


def _stub_toolchain(toolchain, name, body):
    """The instrumented driver beside a stub compiler, on a cold cache."""
    bin_dir = os.path.join(toolchain.root, name)
    os.mkdir(bin_dir)
    shutil.copy2(toolchain.driver, os.path.join(bin_dir, "siluc"))
    _install_stub(bin_dir, body)
    cache = os.path.join(toolchain.root, name + "-cache")
    return SimpleNamespace(driver=os.path.join(bin_dir, "siluc"), cache=cache)


def _socket_files(directory):
    return [n for n in os.listdir(directory)
            if stat.S_ISSOCK(os.stat(os.path.join(directory, n)).st_mode)]


class Daemon:
    """`siluc --serve` on a private cache home; clients reach it with
    SILUC_DAEMON=1."""

    def __init__(self, driver, cache):
        self.driver, self.cache = driver, cache
        self.sock = _sock(cache, driver)
        self.log = open(cache + ".log", "w", encoding="utf-8")
        self.proc = subprocess.Popen([driver, "--serve"], env=_env(cache),
                                     stdout=subprocess.DEVNULL,
                                     stderr=self.log)
        deadline = time.time() + 60
        while True:
            probe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                probe.connect(self.sock)
                return
            except OSError:
                if self.proc.poll() is not None or time.time() > deadline:
                    self.stop()
                    with open(self.log.name, encoding="utf-8") as h:
                        raise AssertionError("daemon did not start:\n" + h.read())
                time.sleep(0.02)
            finally:
                probe.close()

    def client(self, src, out):
        r = subprocess.run([self.driver, str(src), "-o", str(out)],
                           cwd=REPO, env=_env(self.cache, SILUC_DAEMON="1"),
                           capture_output=True, text=True, timeout=600)
        _clean(r)
        return r

    def stop(self):
        self.proc.terminate()
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        self.log.close()


@pytest.fixture(scope="module")
def toolchain():
    """The instrumented driver beside the repository's siluc1, in a
    private short-lived home."""
    import tools.selfhost_build as shb

    shb.ensure_siluc()
    root = _short_dir("home")
    bin_dir = os.path.join(root, "bin")
    os.mkdir(bin_dir)
    driver = _compile(DRIVER_SRC, os.path.join(bin_dir, "siluc"))
    os.symlink(SILUC1, os.path.join(bin_dir, "siluc1"))
    yield SimpleNamespace(root=root, bin=bin_dir, driver=driver)
    shutil.rmtree(root, ignore_errors=True)


@pytest.fixture(scope="module")
def real_cache(toolchain):
    """One cold cache home for the direct-path tests with the real
    compiler (the first build compiles the runtime object)."""
    cache = os.path.join(toolchain.root, "real-cache")
    return cache


@pytest.fixture(scope="module")
def daemon(toolchain):
    d = Daemon(toolchain.driver, os.path.join(toolchain.root, "daemon-cache"))
    yield d
    d.stop()


def test_known_overread_is_reported(tmp_path):
    """The control: one byte read past malloc(2), built with the flags
    this module builds the driver with (a plain store would be
    optimized away before the sanitizer sees it). Anything but
    heap-buffer-overflow means the sanitizer is not really watching."""
    src = tmp_path / "control.c"
    src.write_text(CONTROL_C)
    binary = _compile(str(src), str(tmp_path / "control"))
    r = subprocess.run([binary], capture_output=True, text=True,
                       timeout=60, env=_env(str(tmp_path)))
    assert "heap-buffer-overflow" in r.stderr, r.stderr


def test_legal_program_compiles_and_runs(toolchain, real_cache, tmp_path):
    """The driver itself, instrumented end to end: a program over the
    plain typed shapes builds and prints what CPython prints."""
    src = tmp_path / "legal.si"
    src.write_text(LEGAL)
    out = str(tmp_path / "legal")
    r = _drive(toolchain, src, out, real_cache)
    assert r.returncode == 0, r.stderr
    got = _run(out)
    assert (got.stdout, got.returncode) == (_cpython(str(src)), 0)


def test_header_declares_beyond_64k(toolchain, tmp_path):
    """header_decls held 64KB of `declare` lines: more than that was
    written past the array on the stack."""
    # the precondition, in bytes: 2500 x 43 = 107,500
    assert 2500 * len('declare void @"ext_fn_00000"(i64)\n') > 65536
    stub = _stub_toolchain(toolchain, "declares", STUB_DECLARES)
    src = tmp_path / "t.si"
    src.write_text("pass\n")
    out = str(tmp_path / "prog")
    r = _drive(stub, src, out, stub.cache)
    assert r.returncode == 0, r.stderr
    assert _run(out).returncode == 7


def test_synthesized_declares_beyond_256k(toolchain, tmp_path):
    """decls held 256KB of synthesized runtime declarations."""
    # the precondition: one declaration is the return type, the name
    # and the define line's parameter list
    params = ", ".join("i64 %%p%d" % j for j in range(40))
    one = 'declare void @"rt_fn_0000"(%s)\n' % params
    assert 1000 * len(one) > 262144  # 419,000
    stub = _stub_toolchain(toolchain, "symbols", STUB_SYMBOLS)
    src = tmp_path / "t.si"
    src.write_text("pass\n")
    out = str(tmp_path / "prog")
    r = _drive(stub, src, out, stub.cache)
    assert r.returncode == 0, r.stderr
    assert _run(out).returncode == 9


def test_cached_runtime_that_is_a_fifo_is_rebuilt(toolchain, real_cache,
                                                  tmp_path):
    """read_all sizes its buffer with ftell(). On a pipe ftell answers
    -1: that became malloc(0) and fread(buf, 1, (size_t)-1, f), a heap
    overflow of whatever the writer sent. A cache entry that is not a
    seekable file is now simply absent: the runtime is rebuilt over
    it."""
    src = tmp_path / "t.si"
    src.write_text("print(6 * 7)\n")
    out = str(tmp_path / "prog")
    assert _drive(toolchain, src, out, real_cache).returncode == 0

    rt_ll = os.path.join(_slot(real_cache, toolchain.driver), "rt.ll")
    rt_o = rt_ll[:-3] + ".o"
    os.remove(rt_ll)
    os.mkfifo(rt_ll)
    # the cache counts as present when rt.o is at least as new as rt.ll
    st = os.stat(rt_o)
    os.utime(rt_o, ns=(st.st_atime_ns, st.st_mtime_ns + 10 ** 10))

    def feed():
        try:
            with open(rt_ll, "wb") as h:  # blocks until the driver opens
                h.write(b"x" * 4096)
        except OSError:
            pass

    threading.Thread(target=feed, daemon=True).start()
    r = _drive(toolchain, src, out, real_cache)
    assert r.returncode == 0, r.stderr
    assert stat.S_ISREG(os.stat(rt_ll).st_mode), "rt.ll is still the pipe"
    got = _run(out)
    assert (got.stdout, got.returncode) == (_cpython(str(src)), 0)


def test_daemon_survives_a_signal_that_interrupts_select(toolchain):
    """select() answers EINTR when a caught signal lands (or, on
    Linux, after SIGSTOP/SIGCONT). The loop read every `r <= 0` as the
    idle timeout and exited - socket unlinked - so any such signal
    killed the daemon."""
    cache = os.path.join(toolchain.root, "eintr-cache")
    src = os.path.join(toolchain.root, "eintr.c")
    with open(src, "w", encoding="utf-8") as h:
        h.write(EINTR_HARNESS)
    harness = _compile(src, os.path.join(toolchain.root, "eintr"),
                       # the driver source under test, then the repo copy
                       "-I", os.path.dirname(DRIVER_SRC),
                       "-I", os.path.join(REPO, "tools"))
    # the harness IS the daemon (it runs the driver's serve loop), so
    # its slot is keyed by the siluc1 next to the harness: there is none
    run = subprocess.run(
        [harness, _sock(cache, os.path.join(toolchain.root, "eintr"))],
        env=_env(cache), capture_output=True, text=True, timeout=120)
    _clean(run)
    assert run.returncode == 42, run.stderr[-2000:]


def test_serve_refuses_a_socket_path_that_does_not_fit(toolchain, tmp_path):
    """sun_path is 104 bytes on macOS, 108 on Linux. A longer path was
    cut to fit: the daemon bound another name than the one it logged
    and unlinked at teardown."""
    xdg = os.path.join(toolchain.root, "x" * 120)
    sock = _sock(xdg, toolchain.driver)
    assert len(sock) > 108
    proc = subprocess.Popen([toolchain.driver, "--serve"], env=_env(xdg),
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.PIPE, text=True)
    try:
        _, err = proc.communicate(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.communicate()
        pytest.fail("daemon is serving on a truncated socket path")
    assert proc.returncode != 0
    assert "sockaddr_un" in err and sock in err, err
    assert _socket_files(os.path.dirname(sock)) == []


def test_client_does_not_forward_to_a_truncated_socket_path(toolchain,
                                                            tmp_path):
    """The client side of the same cut: it would connect - and
    auto-start a daemon - on the cut-down name. It now says why and
    compiles directly."""
    xdg = os.path.join(toolchain.root, "x" * 120)
    sock = _sock(xdg, toolchain.driver)
    src = tmp_path / "t.si"
    src.write_text('print("Hello")\n')
    out = str(tmp_path / "prog")
    r = _drive(toolchain, src, out, xdg, SILUC_DAEMON="1")
    assert r.returncode == 0, r.stderr
    assert "sockaddr_un" in r.stderr and sock in r.stderr, r.stderr
    got = _run(out)
    assert (got.stdout, got.returncode) == (_cpython(str(src)), 0)
    assert _socket_files(os.path.dirname(sock)) == []


def test_daemon_reply_past_8mib_is_read_to_its_verdict(toolchain, tmp_path):
    """The reply buffer held exactly `cap` bytes; full, the loop
    stopped at 8MB and wrote the terminator at resp[cap] - one byte
    past the allocation - then reported a failure for a build that had
    succeeded (its verdict was behind the cut)."""
    stub = _stub_toolchain(
        toolchain, "noisy",
        NOISY_STUB % (SILUC1, "diag " + DIAG_LINE + "\n", DIAG_LINES))
    assert 2 * DIAG_LINES * (len(DIAG_LINE) + 6) > OLD_REPLY_CAP
    src = tmp_path / "t.si"
    src.write_text("print(1)\n")
    out = str(tmp_path / "prog")
    d = Daemon(stub.driver, stub.cache)
    try:
        r = d.client(src, out)
    finally:
        d.stop()
    assert r.returncode == 0, r.stderr[-2000:]
    assert r.stdout.startswith("silucd: OK "), r.stdout
    assert "CACHED" not in r.stdout
    # every diagnostic line delivered (cold cache: probe + build)
    assert r.stderr.count("silucd: diag ") == 2 * DIAG_LINES
    got = _run(out)
    assert (got.stdout, got.returncode) == (_cpython(str(src)), 0)


def test_daemon_reply_without_a_verdict_fails_loudly(toolchain, tmp_path):
    """A daemon that closes the connection before the verdict line (it
    was killed, or the receive timeout expired) is not a compile-error
    report: the client says what happened and fails."""
    cache = os.path.join(toolchain.root, "mute-cache")
    os.makedirs(os.path.dirname(_sock(cache, toolchain.driver)))
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(_sock(cache, toolchain.driver))
    srv.listen(1)

    def fake_daemon():
        conn, _ = srv.accept()
        conn.recv(4096)
        conn.sendall(b"some diagnostic\n")
        conn.close()
        srv.close()

    threading.Thread(target=fake_daemon, daemon=True).start()
    src = tmp_path / "t.si"
    src.write_text("print(1)\n")
    out = str(tmp_path / "prog")
    r = _drive(toolchain, src, out, cache, SILUC_DAEMON="1")
    assert r.returncode != 0
    assert "silucd: some diagnostic" in r.stderr
    assert "without a verdict" in r.stderr, r.stderr
    assert not os.path.exists(out)


def test_a_compiler_that_dies_on_a_signal_is_reported_with_the_signal(
        toolchain, tmp_path):
    """run_capture answered 1 for a child that did not exit, and the
    message came out as "siluc1 failed on the input: " with nothing
    after the colon: a compiler that was killed looked like a compile
    that was refused. It says the signal now, and the first line of
    what the compiler printed when it printed anything."""
    src = tmp_path / "t.si"
    src.write_text("print(1)\n")
    silent = _stub_toolchain(toolchain, "killed-silent", KILLED_STUB)
    out = str(tmp_path / "p1")
    r = _drive(silent, src, out, silent.cache)
    assert r.returncode != 0
    assert r.stderr.strip().endswith(
        "siluc: siluc1 was killed by signal 9 (Killed)"), r.stderr
    assert not os.path.exists(out)

    talkative = _stub_toolchain(toolchain, "killed-talkative",
                                TALKATIVE_KILLED_STUB)
    out = str(tmp_path / "p2")
    r = _drive(talkative, src, out, talkative.cache)
    assert r.returncode != 0
    assert ("siluc: siluc1 was killed by signal 9 (Killed); first line of "
            "its output: TypeError: boom") in r.stderr, r.stderr
    assert not os.path.exists(out)


def test_a_clang_step_that_dies_on_a_signal_is_reported_with_the_signal(
        toolchain, tmp_path):
    """run_quiet printed "clang step failed (rc=1)" for a clang that was
    killed - the words of a step that refused."""
    fake_bin = os.path.join(toolchain.root, "killed-clang")
    os.mkdir(fake_bin)
    with open(os.path.join(fake_bin, "clang"), "w", encoding="utf-8") as h:
        h.write(KILLED_CLANG)
    os.chmod(os.path.join(fake_bin, "clang"), 0o755)
    src = tmp_path / "t.si"
    src.write_text("print(1)\n")
    # a cold cache: the runtime object is the first thing clang builds
    cache = os.path.join(toolchain.root, "killed-clang-cache")
    r = _drive(toolchain, src, str(tmp_path / "p"), cache,
               PATH=fake_bin + os.pathsep + os.environ["PATH"])
    assert r.returncode != 0
    assert "siluc: clang step was killed by signal 9 (Killed): " in r.stderr, \
        r.stderr
    assert "siluc: clang failed on the runtime" in r.stderr, r.stderr


def _slots(cache):
    return sorted(glob.glob(os.path.join(cache, "silu-runtime", "driver",
                                         "rt-*")))


def test_runtime_slots_are_one_per_compiler(toolchain, tmp_path):
    """One runtime slot served every worktree and every compiler on the
    machine. A build from a tree with another runtime rebuilt it under
    the first one's feet - a probe battery that ran next to it reported
    `siluc: link failed` on a compiler that was fine. The slot is named
    by what holds it: two compilers on one cache home get a slot each,
    and a build with one leaves the other's runtime object alone."""
    one = _stub_toolchain(toolchain, "slot-one", STUB_SYMBOLS)
    two = _stub_toolchain(toolchain, "slot-two",
                          STUB_SYMBOLS + "\n# another compiler\n")
    cache = os.path.join(toolchain.root, "shared-cache")
    src = tmp_path / "t.si"
    src.write_text("pass\n")
    r = _drive(one, src, str(tmp_path / "p1"), cache)
    assert r.returncode == 0, r.stderr
    assert _slots(cache) == [_slot(cache, one.driver)], _slots(cache)
    rt_o = os.path.join(_slot(cache, one.driver), "rt.o")
    before = os.stat(rt_o).st_mtime_ns

    r = _drive(two, src, str(tmp_path / "p2"), cache)
    assert r.returncode == 0, r.stderr
    assert _slots(cache) == sorted([_slot(cache, one.driver),
                                    _slot(cache, two.driver)])
    assert os.stat(rt_o).st_mtime_ns == before, \
        "the first compiler's runtime object was rebuilt by the second"
    # the single-slot files of the old layout are not written any more
    assert not glob.glob(os.path.join(cache, "silu-runtime", "driver",
                                      "rt.*"))

    # and the first toolchain still finds its own, untouched
    r = _drive(one, src, str(tmp_path / "p3"), cache)
    assert r.returncode == 0, r.stderr
    assert os.stat(rt_o).st_mtime_ns == before


def test_a_daemon_serves_only_its_own_toolchain(toolchain, tmp_path):
    """The daemon socket sat in the shared slot: a client of another
    worktree reached whatever daemon was listening and was built with
    that worktree's compiler. The socket is in the toolchain's slot, so
    two toolchains can serve side by side on one cache home - each
    client reaches the daemon that builds with its own compiler."""
    one = _stub_toolchain(toolchain, "daemon-one", STUB_SYMBOLS)
    two = _stub_toolchain(toolchain, "daemon-two",
                          STUB_SYMBOLS + "\n# another compiler\n")
    cache = os.path.join(toolchain.root, "shared-daemon-cache")
    src = tmp_path / "t.si"
    src.write_text("pass\n")
    d1 = Daemon(one.driver, cache)
    d2 = None
    try:
        d2 = Daemon(two.driver, cache)
        assert d1.sock != d2.sock
        r1 = d1.client(src, str(tmp_path / "p1"))
        r2 = d2.client(src, str(tmp_path / "p2"))
        assert r1.returncode == 0 and "built" in r1.stdout, r1.stderr
        assert r2.returncode == 0 and "built" in r2.stdout, r2.stderr
    finally:
        d1.stop()
        if d2 is not None:
            d2.stop()


def _write_module(app, stem, text):
    """A module the way Silu reads it (.si) and the way CPython imports
    it (.py, for the oracle)."""
    (app / (stem + ".si")).write_text(text)
    (app / (stem + ".py")).write_text(text)


def test_daemon_cache_sees_an_imported_module_change(daemon, tmp_path):
    """The build key was a hash of the main source. `import helper`
    reads helper.si, and a change there left the daemon answering
    CACHED with the binary built from the old module."""
    app = tmp_path / "app"
    app.mkdir()
    main = app / "main.si"
    _write_module(app, "main", "import helper\nprint(helper.VAL)\n")
    _write_module(app, "helper", "VAL = 10\n")
    out = str(tmp_path / "prog")

    first = daemon.client(main, out)
    assert first.returncode == 0, first.stderr
    assert "built" in first.stdout
    assert _run(out).stdout == _cpython(str(main))
    # the cache is what the next assertion mean something
    assert "CACHED" in daemon.client(main, out).stdout

    _write_module(app, "helper", "VAL = 20\n")
    third = daemon.client(main, out)
    assert third.returncode == 0, third.stderr
    assert "CACHED" not in third.stdout
    assert _run(out).stdout == _cpython(str(main))

    # a module that DISAPPEARS changes the program too
    for ext in (".si", ".py"):
        os.remove(app / ("helper" + ext))
    fourth = daemon.client(main, out)
    assert fourth.returncode != 0
    assert "CACHED" not in fourth.stdout


def test_daemon_cache_sees_a_replaced_compiler(daemon, toolchain, tmp_path):
    """The compiler's identity was compared when the daemon STARTED.
    siluc1 replaced under a live daemon: every request still answered
    CACHED, with binaries from the previous compiler, until the daemon
    happened to exit."""
    src = tmp_path / "t.si"
    src.write_text("print(6 * 7)\n")
    out = str(tmp_path / "prog")
    assert "built" in daemon.client(src, out).stdout
    assert "CACHED" in daemon.client(src, out).stdout

    link = os.path.join(toolchain.bin, "siluc1")
    real = os.readlink(link)
    # same bytes plus padding: a different (mtime, size), still a
    # working compiler
    os.remove(link)
    try:
        shutil.copyfile(real, link)
        with open(link, "ab") as h:
            h.write(b"another compiler")
        os.chmod(link, 0o755)
        third = daemon.client(src, out)
        assert third.returncode == 0, third.stderr
        assert "CACHED" not in third.stdout
        assert "built" in third.stdout
    finally:
        os.remove(link)
        os.symlink(real, link)
