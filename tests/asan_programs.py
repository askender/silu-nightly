"""The programs the ASan gates compile, and how a program becomes
binaries.

Compiled Silu runs under a real AddressSanitizer in four gates
(tests/test_asan_runtime.py, test_asan_reachers.py,
test_asan_panics.py, test_asan_battery.py; the C backend has its own in
test_asan_ir2c.py), and tests/test_runtime_reachability.py holds the
invariant that every runtime function is reachable from at least one of
their programs. They share this module so that:

- "the module text of plane P for this source" and "the uninstrumented
  build it is compared against" have one definition - no gate can end up
  comparing against something slightly different;
- the reachability invariant is computed over exactly the (program,
  plane) cells the gates build (each gate's `gate_programs()`), so it
  can neither miss a program the sanitizer runs nor count one it does
  not. A module text is not kept after it is built; only the set of
  runtime functions it can reach is remembered, so the invariant costs
  nothing extra in a session that ran the gates first.

A cell is `(pid, source bytes, stdin bytes, planes)`; a plane is
"conv" (the self-hosted converter that ships inside `siluc1`) or "pyll"
(the Python converter behind `silu build`). The uninstrumented reference
is the SAME module through `clang -O1` - the flags the probe battery
compiles the siluc1 plane with - so the sanitizer is the only variable.
"""

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SILUC1 = os.path.join(REPO, "siluc1")
PY = sys.executable
WORKERS = min(8, (os.cpu_count() or 2) * 3)

sys.path.insert(0, os.path.join(REPO, "tools"))

import asan_run  # noqa: E402
import runtime_reach as rr  # noqa: E402

PLANE_NAMES = ("conv", "pyll")


class PlaneRefused(RuntimeError):
    """The plane produced no module: it refused the program."""


def ensure_siluc1():
    """`siluc1`, rebuilt from source when older than its sources."""
    from tests import test_semantics_vs_cpython as sem
    sem._ensure_siluc1()


def selfhosted_ll(src_bytes, cwd=None):
    # a fresh checkout has no siluc1 (CI's fast job meets this module
    # first): build it from source when missing or older - an mtime
    # check once the binary is current
    ensure_siluc1()
    r = subprocess.run([SILUC1], input=src_bytes, capture_output=True,
                       cwd=cwd or REPO, timeout=1800)
    if r.returncode != 0 or not r.stdout:
        raise PlaneRefused(
            (r.stdout + r.stderr).decode("utf-8", "replace").strip()[-300:])
    return r.stdout.decode("utf-8", "replace")


def python_ll(src_bytes, cwd=None):
    """The Python converter's module: IR JSON, then real llvmlite."""
    with tempfile.TemporaryDirectory() as td:
        si = os.path.join(td, "p.si")
        js = os.path.join(td, "p.json")
        with open(si, "wb") as h:
            h.write(src_bytes)
        a = subprocess.run([PY, "-m", "silu", "ir", si, "-o", js],
                           capture_output=True, cwd=cwd or REPO, timeout=600)
        # the IR JSON went to `js`: a refusal explains itself, a
        # success prints nothing
        if a.returncode != 0 or not os.path.exists(js):
            raise PlaneRefused(
                (a.stderr + a.stdout).decode("utf-8", "replace")[-300:])
        b = subprocess.run([PY, "-m", "silu", "llvm", js],
                           capture_output=True, cwd=cwd or REPO, timeout=1800)
        if b.returncode != 0 or not b.stdout:
            raise PlaneRefused(
                (b.stderr + b.stdout).decode("utf-8", "replace")[-300:])
        return b.stdout.decode("utf-8", "replace")


_PLANES = {"conv": selfhosted_ll, "pyll": python_ll}

# (plane, digest of the source) -> the runtime functions the module can
# reach. Filled by plane_ll; read by reached().
_REACHED = {}


def plane_ll(plane, src_bytes, cwd=None):
    """The module text one plane emits for a source (PlaneRefused)."""
    ll = _PLANES[plane](src_bytes, cwd)
    key = (plane, hashlib.sha1(src_bytes).hexdigest())
    _REACHED.setdefault(key, frozenset(rr.reachable(ll)) & rr.runtime_functions())
    return ll


def reached(plane, src_bytes, cwd=None):
    """The runtime functions the (program, plane) module can reach from
    `main`. Free when plane_ll already ran for it in this process."""
    key = (plane, hashlib.sha1(src_bytes).hexdigest())
    if key not in _REACHED:
        plane_ll(plane, src_bytes, cwd)
    return _REACHED[key]


def compile_cells(cells, cwd=None):
    """{pid: {plane: module text}} for [(pid, src bytes, stdin, planes)],
    in parallel; a plane that refuses a program raises PlaneRefused from
    the whole call (the gates decide what a refusal means to them).

    Ids must be unique: builds are keyed by id, and two programs under
    one id would silently replace each other (one id used to be pinned
    with two different sources, and only the second ever ran)."""
    ids = [pid for pid, _src, _stdin, _planes in cells]
    assert len(set(ids)) == len(ids), "duplicate program ids: %s" % sorted(
        {i for i in ids if ids.count(i) > 1})
    jobs = [(pid, plane, src) for pid, src, _stdin, planes in cells
            for plane in planes]
    out = {}
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        for (pid, plane, _src), ll in zip(
                jobs, ex.map(lambda j: plane_ll(j[1], j[2], cwd), jobs)):
            out.setdefault(pid, {})[plane] = ll
    return out


def compile_accepted(cells, cwd=None):
    """(modules, refused) over [(pid, src bytes, stdin, planes)]: like
    compile_cells, but a plane that produces no module for a program is
    reported - refused[(pid, plane)] is its last words - instead of
    raising. For the programs that are allowed to end at compile time
    (a refusal is a loud failure): there the gate skips those cells and
    shows the message, and says so if ever too many of them appear."""
    ids = [pid for pid, _src, _stdin, _planes in cells]
    assert len(set(ids)) == len(ids), "duplicate program ids: %s" % sorted(
        {i for i in ids if ids.count(i) > 1})

    def one(job):
        pid, plane, src = job
        try:
            return pid, plane, plane_ll(plane, src, cwd), None
        except PlaneRefused as exc:
            return pid, plane, None, str(exc)

    jobs = [(pid, plane, src) for pid, src, _stdin, planes in cells
            for plane in planes]
    modules, refused = {}, {}
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        for pid, plane, ll, why in ex.map(one, jobs):
            if ll is None:
                refused[(pid, plane)] = why
            else:
                modules.setdefault(pid, {})[plane] = ll
    return modules, refused


def build_plain(ll_text, workdir):
    """The uninstrumented build of the same module, the way the probe
    battery's siluc1 plane links it."""
    ll_path = os.path.join(workdir, "p.plain.ll")
    binary = os.path.join(workdir, "p.plain")
    with open(ll_path, "w", encoding="utf-8") as h:
        h.write(ll_text)
    r = subprocess.run(["clang", "-O1", ll_path, "-lm", "-o", binary],
                       capture_output=True, text=True, timeout=1800)
    if r.returncode != 0 or not os.path.exists(binary):
        raise asan_run.AsanSetupError(
            "clang -O1 failed: " + (r.stderr.strip().split("\n") or [""])[-1][:300])
    return binary


def build_pair(ll_text, workdir):
    """(asan binary, plain binary) of one module."""
    return asan_run.build(ll_text, workdir), build_plain(ll_text, workdir)


def build_modules(modules):
    """{(pid, plane): (workdir, asan binary, plain binary)} - every
    module of {pid: {plane: text}}, both builds made, in parallel.
    AsanSetupError propagates; on any failure every build product made
    so far is removed."""
    jobs = [((pid, plane), ll) for pid, planes in modules.items()
            for plane, ll in planes.items()]
    made = []

    def build(job):
        key, ll = job
        workdir = tempfile.mkdtemp(prefix="silu_asan_")
        made.append(workdir)
        try:
            return (key,) + (workdir,) + build_pair(ll, workdir)
        except BaseException:
            remove_quietly(workdir)
            raise

    ex = ThreadPoolExecutor(max_workers=WORKERS)
    try:
        return {key: tuple(builds) for key, *builds in ex.map(build, jobs)}
    except BaseException:
        ex.shutdown(wait=True, cancel_futures=True)
        for workdir in made:
            remove_quietly(workdir)
        raise
    finally:
        ex.shutdown(wait=False)


def build_cells(cells):
    """{(pid, plane): (workdir, asan binary, plain binary)} - every cell
    of every program, compiled and both builds made, in parallel.
    PlaneRefused / AsanSetupError propagate (a gate that can refuse a
    program compiles it one at a time first, with plane_ll; one that
    expects refusals starts with compile_accepted)."""
    return build_modules(compile_cells(cells))


def discard(built):
    """Remove every build product of build_cells' result."""
    for workdir, _asan, _plain in built.values():
        remove_quietly(workdir)


def run_plain(binary, stdin=b""):
    """(rc, stdout) of the uninstrumented binary."""
    try:
        r = subprocess.run([binary], input=stdin, capture_output=True,
                           timeout=300)
    except subprocess.TimeoutExpired:
        return None, b""
    return r.returncode, r.stdout


def verdict(asan_binary, plain_binary, stdin=b""):
    """(AsanResult of the instrumented run, (rc, stdout) of the plain
    run) - the two halves of every comparison the gates make."""
    return asan_run.run(asan_binary, stdin), run_plain(plain_binary, stdin)


def remove_quietly(*paths):
    """Delete files or directories (recursively), tolerating absence."""
    for path in paths:
        if os.path.isdir(path):
            shutil.rmtree(path, ignore_errors=True)
        elif os.path.exists(path):
            try:
                os.remove(path)
            except OSError:
                pass
