#!/usr/bin/env python3
"""Line coverage for the self-hosted .si sources - the compiler written
in Silu (front end, converter, C backend, wasm backend, WAT assembler,
IR interpreter, IR VM). coverage.py cannot see them, so the programs
count their own lines:

  * every statement start gets a probe line `<counters>[i] += 1`; the
    counters are a module-level list[int] the instrumenter adds to a
    STAGED copy of the source (nothing under selfhost/ is touched);
  * an atexit hook appended to the tool's .ll writes the counters to
    $SILU_SI_COV_OUT. An atexit hook, because every way a tool ends goes
    through libc exit() - the loud refusals too (a raise) - so the
    rejection arms are counted, not only the happy paths;
  * the instrumented tools are built with the ordinary Python plane
    (tools/selfhost_build.py's recipe) into the scratch directory and
    run over the repository's programs: selfhost/, examples/,
    benchmarks/, wasm/examples/, tools/irvm/probes and the probe
    battery's programs, each through the whole chain;
  * --check (the default) also runs a tool built from the same sources
    WITHOUT probes on the same input and compares exit code and stdout:
    the probes must not change what a tool answers.

  python tools/si_coverage.py              build + run + report
  python tools/si_coverage.py report       print the last run again
  python tools/si_coverage.py uncovered selfhost/silu_fe.si [--function NAME]
  python tools/si_coverage.py build | run  one stage on its own

What counts as an executable line: the first line of a statement,
except docstrings, imports, and the field / enum statements of a class
body (those are the class statement's own doing). Two kinds of line
cannot carry a probe - no statement may be inserted before them - and
are derived: an `elif` header (hit when its body or a later clause of
the chain ran; a last `elif` without `else` whose condition was false
leaves no trace, listed as undecided) and the `def` line of a method
(hit when its class was defined). Continuation lines, lambda bodies
and `else:` / `case:` headers are not counted.

Scratch directory /tmp/silu-si-cov (--workdir). Like every build here
it needs the py312 interpreter (llvmlite).
"""

import argparse
import ast
import collections
import glob
import itertools
import json
import os
import re
import shutil
import string
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SELFHOST = os.path.join(REPO, "selfhost")
PY = sys.executable
COV_ENV = "SILU_SI_COV_OUT"

# tool -> (entry source, the modules whose lines are measured, input)
TOOLS = {
    "fe": ("silu_fe_main.si", ("silu_fe.si",), "Silu source"),
    "conv": ("silu_conv_main.si", ("typed_codegen_flat.si", "llvmlite.si"),
             "IR JSON"),
    "ir2c": ("ir2c.si", ("ir2c.si",), "IR JSON"),
    "wasm": ("wasm_backend.si", ("wasm_backend.si",), "IR JSON"),
    "wat2wasm": ("wat2wasm.si", ("wat2wasm.si",), "WAT"),
    "interp": ("ir_interp.si", ("ir_interp.si",), "IR JSON"),
    "vm": ("ir_vm.si", ("ir_vm.si",), "IR JSON"),
}
# seconds one run may take. The interpreter and the VM execute the
# program; the wasm backend is super-linear on the largest self-hosted
# sources (its own source takes the PLAIN backend a quarter of an hour),
# and a run that is cut off simply leaves no lines counted.
TIMEOUT = {"fe": 300, "conv": 900, "ir2c": 900, "wasm": 240, "wat2wasm": 300,
           "interp": 120, "vm": 120}
# resident memory one run may hold. A limit cannot be handed to the child
# here (macOS refuses setrlimit on RLIMIT_AS), so the runner watches the
# process and kills it: the wasm backend on its own string-heavy source
# passes 14 GB within a minute.
MEMORY_MB = 6144
IR_READERS = ("conv", "ir2c", "wasm", "interp", "vm")
INPUT_GLOBS = ("selfhost/*.si", "examples/*.si", "benchmarks/*.si",
               "wasm/examples/*.si", "wasm/examples_compile_only/*.si",
               "tools/irvm/probes/*.si", "tools/*.si")
# a function smaller than this is one or two branches: not worth a line
LEAST_LINES = 12


# ---------------------------------------------------------------- instrumenter

# a clause header: no statement may be inserted before it. `case` is a
# soft keyword, so it counts only when a pattern follows (`case = 1` is
# an assignment to a name)
_CLAUSE = re.compile(r"^(else\b|elif\b|except\b|finally\b|case\s+[^\s=])")


def _is_docstring(stmt):
    return (isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant)
            and isinstance(stmt.value.value, str))


def _start(stmt):
    line = stmt.lineno
    decorators = getattr(stmt, "decorator_list", None)
    if decorators:
        line = min([line] + [d.lineno for d in decorators])
    return line


class Instrumenter:
    """One .si source: the probe points, the rewritten text, and what
    each probe and each derived line means."""

    def __init__(self, module, src):
        counters = "cov_hits_" + module
        if counters in src:
            raise SystemExit(f"si_coverage: {module} already mentions {counters}")
        self.module = os.path.join("selfhost", module + ".si")
        self.counters = counters
        self.lines = src.split("\n")
        self.probed = set()       # lines that get a probe
        self.owner = {}           # probed line -> the function it sits in
        self.elifs = {}           # elif header line -> (owner, evidence lines)
        self.methods = []         # (a method's def line, owner, class line)
        self.excluded = set()
        self.repeated = {}       # line of a repeated definition -> first copy's
        self.stack = []
        self.tree = ast.parse(src)

    def _scope(self):
        return ".".join(self.stack) or "<module>"

    def walk(self):
        self._block(self.tree.body, None)
        self._share_repeats()

    def _share_repeats(self):
        """The flattened converter repeats definitions node for node (its
        five _builtin_ helpers), and the Python front end lets a second
        definition through only while it is still the same tree
        (importer._flag_layout_in). A repeated definition therefore gets
        the first copy's probe indices instead of its own - the two stay
        the same tree - and is not counted as lines of its own."""
        first = {}
        for stmt in self.tree.body:
            if not isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef,
                                     ast.ClassDef)):
                continue
            if stmt.name not in first:
                first[stmt.name] = stmt
                continue
            if ast.dump(first[stmt.name]) != ast.dump(stmt):
                continue        # a different second definition: not this tool's problem
            lo, hi = stmt.lineno, stmt.end_lineno
            self.probed = {n for n in self.probed if not lo <= n <= hi}
            for header in [n for n in self.elifs if lo <= n <= hi]:
                del self.elifs[header]
            self.methods = [m for m in self.methods if not lo <= m[0] <= hi]
            for original, copy in zip(ast.walk(first[stmt.name]), ast.walk(stmt)):
                if getattr(original, "lineno", None) in self.probed:
                    self.repeated[copy.lineno] = original.lineno

    def _block(self, stmts, class_line):
        for i, stmt in enumerate(stmts):
            if i == 0 and _is_docstring(stmt):
                self.excluded.add(stmt.lineno)
            elif isinstance(stmt, (ast.Import, ast.ImportFrom)):
                self.excluded.add(stmt.lineno)
            elif class_line is not None:
                if isinstance(stmt, ast.FunctionDef):
                    self.methods.append(
                        (_start(stmt), self.owner[class_line], class_line))
                    self._function(stmt)
                else:
                    # a field annotation, an enum member: the class line says it
                    self.excluded.add(stmt.lineno)
            else:
                self._statement(stmt)

    def _statement(self, stmt):
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            self._probe(_start(stmt))
            self._function(stmt)
        elif isinstance(stmt, ast.ClassDef):
            self._probe(_start(stmt))
            self.stack.append(stmt.name)
            self._block(stmt.body, _start(stmt))
            self.stack.pop()
        elif isinstance(stmt, ast.If):
            self._probe(_start(stmt))
            self._block(stmt.body, None)
            self._orelse(stmt)
        elif isinstance(stmt, (ast.For, ast.AsyncFor, ast.While, ast.With)):
            self._probe(_start(stmt))
            self._block(stmt.body, None)
            self._block(getattr(stmt, "orelse", []), None)
        elif isinstance(stmt, ast.Try):
            self._probe(_start(stmt))
            self._block(stmt.body, None)
            for handler in stmt.handlers:
                self._block(handler.body, None)
            self._block(stmt.orelse, None)
            self._block(stmt.finalbody, None)
        elif isinstance(stmt, ast.Match):
            self._probe(_start(stmt))
            for case in stmt.cases:
                self._block(case.body, None)
        else:
            self._probe(_start(stmt))

    def _function(self, stmt):
        self.stack.append(stmt.name)
        self._block(stmt.body, None)
        self.stack.pop()

    def _probe(self, line):
        if line in self.probed:
            return          # a second statement on a probed line
        if _CLAUSE.match(self.lines[line - 1].lstrip()):
            # a clause header whose body sits on the same line
            self.excluded.add(line)
            return
        self.probed.add(line)
        self.owner[line] = self._scope()

    def _is_elif(self, node):
        return (isinstance(node, ast.If)
                and self.lines[node.lineno - 1].lstrip().startswith("elif"))

    def _orelse(self, node):
        """`elif` is a nested If in orelse; its header line can carry no
        probe, so it is answered by the lines that prove control got
        there: its body's first statements, then the rest of the chain."""
        orelse = node.orelse
        if len(orelse) == 1 and self._is_elif(orelse[0]):
            clause = orelse[0]
            self.elifs[_start(clause)] = (self._scope(), self._evidence(clause))
            self._block(clause.body, None)
            self._orelse(clause)
        else:
            self._block(orelse, None)

    def _evidence(self, clause):
        found = [_start(s) for s in clause.body[:2]]
        rest = clause.orelse
        if len(rest) == 1 and self._is_elif(rest[0]):
            found += self._evidence(rest[0])
        elif rest:
            found += [_start(s) for s in rest[:2]]
        return found

    def rewrite(self):
        """(instrumented source, the meta the report reads)."""
        probes = {line: i for i, line in enumerate(sorted(self.probed))}
        first = min(probes)
        if self.lines[first - 1][:1].isspace():
            raise SystemExit("si_coverage: the first probe is not at module level")
        out, source_lines = [], []   # instrumented line -> its original line
        for no, text in enumerate(self.lines, 1):
            if no == first:
                out.append(f"{self.counters}: list[int] = [0] * {len(probes)}")
                out.append("")
                source_lines += [0, 0]
            if no in probes or no in self.repeated:
                index = probes.get(no, probes.get(self.repeated.get(no)))
                indent = text[: len(text) - len(text.lstrip())]
                out.append(f"{indent}{self.counters}[{index}] += 1")
                source_lines.append(0)
            out.append(text)
            source_lines.append(no)
        self.source_lines = source_lines
        return "\n".join(out), self._meta(probes)

    def _meta(self, probes):
        elifs, undecided = [], []
        for line, (owner, evidence) in self.elifs.items():
            proof = [probes[n] for n in evidence if n in probes]
            if proof:
                elifs.append([line, owner, proof])
            else:
                undecided.append(line)
        methods = [[line, owner, probes[c]]
                   for line, owner, c in self.methods if c in probes]
        return {
            "module": self.module,
            "counters": self.counters,
            "probes": [{"line": n, "fn": self.owner[n]}
                       for n in sorted(probes, key=probes.get)],
            "elifs": elifs,
            "methods": methods,
            "undecided": sorted(undecided),
            "repeated": sorted(self.repeated),
            "source_lines": self.source_lines,
        }


# ---------------------------------------------------------------- .ll hook

def _ll_type(text):
    return f"[{len(text.encode()) + 1} x i8]"


def _ll_bytes(text):
    """The `[N x i8] c"..."` spelling of text + NUL."""
    out = []
    for b in text.encode() + b"\0":
        if chr(b) in '\\"':
            out.append("\\" + chr(b))
        elif 32 <= b < 127:
            out.append(chr(b))
        else:
            out.append(f"\\{b:02X}")
    return f'{_ll_type(text)} c"{"".join(out)}"'


# A module-level list[int] is a global i8* to {len, cap, items} (the
# rawlist of silu/silu_ir_to_llvm.py). The rows are `index count`, one
# file per process, appended to by each module's hook.
_DUMP_DECL = '''
declare i32 @"atexit"(void ()*)
declare i8* @"getenv"(i8*)
declare i8* @"fopen"(i8*, i8*)
declare i32 @"fclose"(i8*)
declare i32 @"fprintf"(i8*, i8*, ...)
'''
# ... and one dumper per module (Apple's clang refuses a repeated
# declaration, so the declares go in once)
_ROW = "%ld %ld\n"
_DUMP = string.Template(r'''
@"__silu_cov_env$S" = constant $ENV
@"__silu_cov_mode$S" = constant $MODE
@"__silu_cov_fmt$S" = constant $FMT
@"__silu_cov_head$S" = constant $HEAD
define void @"__silu_cov_atexit$S"()
{
entry:
  %cov.path$S = call i8* @"getenv"(i8* getelementptr ($NT, $NT* @"__silu_cov_env$S", i32 0, i32 0))
  %cov.nopath$S = icmp eq i8* %cov.path$S, null
  br i1 %cov.nopath$S, label %done$S, label %open$S

open$S:
  %cov.file$S = call i8* @"fopen"(i8* %cov.path$S, i8* getelementptr ($MN, $MN* @"__silu_cov_mode$S", i32 0, i32 0))
  %cov.nofile$S = icmp eq i8* %cov.file$S, null
  br i1 %cov.nofile$S, label %done$S, label %head$S

head$S:
  %cov.row$S = call i32 (i8*, i8*, ...) @"fprintf"(i8* %cov.file$S, i8* getelementptr ($HN, $HN* @"__silu_cov_head$S", i32 0, i32 0))
  br label %loop$S

loop$S:
  %cov.i$S = phi i64 [ 0, %head$S ], [ %cov.next$S, %step$S ]
  %cov.hdr$S = load i8*, i8** @"$C"
  %cov.list$S = bitcast i8* %cov.hdr$S to {i64, i64, i8*}*
  %cov.lenp$S = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %cov.list$S, i32 0, i32 0
  %cov.len$S = load i64, i64* %cov.lenp$S
  %cov.more$S = icmp slt i64 %cov.i$S, %cov.len$S
  br i1 %cov.more$S, label %body$S, label %close$S

body$S:
  %cov.itemsp$S = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %cov.list$S, i32 0, i32 2
  %cov.items$S = load i8*, i8** %cov.itemsp$S
  %cov.words$S = bitcast i8* %cov.items$S to i64*
  %cov.slot$S = getelementptr i64, i64* %cov.words$S, i64 %cov.i$S
  %cov.count$S = load i64, i64* %cov.slot$S
  %cov.zero$S = icmp eq i64 %cov.count$S, 0
  br i1 %cov.zero$S, label %step$S, label %emit$S

emit$S:
  %cov.out$S = call i32 (i8*, i8*, ...) @"fprintf"(i8* %cov.file$S, i8* getelementptr ($FT, $FT* @"__silu_cov_fmt$S", i32 0, i32 0), i64 %cov.i$S, i64 %cov.count$S)
  br label %step$S

step$S:
  %cov.next$S = add i64 %cov.i$S, 1
  br label %loop$S

close$S:
  %cov.closed$S = call i32 @"fclose"(i8* %cov.file$S)
  br label %done$S

done$S:
  ret void
}
''')

_MAIN_ENTRY = re.compile(r'(define i32 @"main"\(\)\n\{\nentry:\n)')


def inject_dump(full_text, metas):
    """The converter's full .ll with one dumper per measured module and
    its atexit registrations at the top of main."""
    text = full_text + _DUMP_DECL
    calls = []
    for i, meta in enumerate(metas):
        suffix = "" if i == 0 else f"_{i}"
        counter = meta["counters"]
        if text.count(f'@"{counter}" = global i8* null') != 1:
            raise SystemExit(f"si_coverage: {counter} is not one module-level "
                             "list in the .ll - the dumper cannot find it")
        head = f"# {counter} {len(meta['probes'])}\n"
        text += _DUMP.substitute(
            S=suffix, C=counter, HEAD=_ll_bytes(head), HN=_ll_type(head),
            ENV=_ll_bytes(COV_ENV), NT=_ll_type(COV_ENV),
            MODE=_ll_bytes("a"), MN=_ll_type("a"),
            FMT=_ll_bytes(_ROW), FT=_ll_type(_ROW))
        calls.append(f'  call i32 @"atexit"(void ()* @"__silu_cov_atexit{suffix}")\n')
    if len(_MAIN_ENTRY.findall(text)) != 1:
        raise SystemExit("si_coverage: main's entry block is not in the .ll once")
    return _MAIN_ENTRY.sub(lambda m: m.group(1) + "".join(calls), text)


# ---------------------------------------------------------------- build

def _clang(args):
    r = subprocess.run(["clang", *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"si_coverage: clang {args[0]} failed:\n{r.stderr[-3000:]}")


def _compile(source, out, extra=(), metas=None):
    """A tool's native build: the Python plane's fast path
    (cli._compile_to_binary with the runtime cache), spelled out here
    because the dumper has to go between the converter and the linker,
    and wat2wasm needs one object more than that path links."""
    sys.path.insert(0, REPO)
    from silu import runtime_cache
    from silu.importer import expand_imports_tree
    from silu.ir_generator import SiluIRGenerator
    from silu.typed_codegen import TypedCodegen

    with open(source, encoding="utf-8") as h:
        base = os.path.dirname(os.path.abspath(source))
        tree = expand_imports_tree(h.read(), base)
    full_text = TypedCodegen().convert(json.dumps(SiluIRGenerator().visit(tree)))
    if metas is not None:
        full_text = inject_dump(full_text, metas)
    runtime, user = runtime_cache.split(full_text)
    with tempfile.TemporaryDirectory() as td:
        user_ll, user_obj = os.path.join(td, "user.ll"), os.path.join(td, "user.o")
        with open(user_ll, "w", encoding="utf-8") as h:
            h.write(user)
        _clang(["-O2", "-c", user_ll, "-o", user_obj])
        strip = "-Wl,-dead_strip" if sys.platform == "darwin" else "-Wl,--gc-sections"
        _clang([user_obj, runtime_cache.runtime_object(runtime), *extra,
                "-o", out, "-lm", strip])


def build_one(tool, plain, workdir):
    """Build one tool from a staged copy of selfhost/: with probes and
    the dumper, or - `plain` - untouched, as the equivalence reference.
    Runs in its own process."""
    entry, modules, _ = TOOLS[tool]
    stage = os.path.join(workdir, "plain" if plain else "inst", tool)
    shutil.rmtree(stage, ignore_errors=True)
    os.makedirs(stage)
    for name in sorted(os.listdir(SELFHOST)):
        if name.endswith(".si"):
            shutil.copy(os.path.join(SELFHOST, name), stage)
    out = os.path.join(workdir, "bin", tool + (".plain" if plain else ""))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    extra = ()
    if tool == "wat2wasm":
        # `from c import shim_dec_bits`: the wasm build links this C
        # file, a native build has nobody to do it
        extra = (out.rsplit("/", 1)[0] + "/dec_bits.o",)
        _clang(["-O2", "-c", os.path.join(REPO, "wasm", "shim", "dec_bits.c"),
                "-o", extra[0]])
    if plain:
        _compile(os.path.join(stage, entry), out, extra)
        return out

    metas = []
    for mod in modules:
        path = os.path.join(stage, mod)
        with open(path, encoding="utf-8") as h:
            instrumenter = Instrumenter(mod[:-3], h.read())
        instrumenter.walk()
        text, meta = instrumenter.rewrite()
        with open(path, "w", encoding="utf-8") as h:
            h.write(text)
        metas.append(meta)
    os.makedirs(os.path.join(workdir, "meta"), exist_ok=True)
    with open(os.path.join(workdir, "meta", tool + ".json"), "w") as h:
        json.dump(metas, h)
    _compile(os.path.join(stage, entry), out, extra, metas)
    return out


def build(workdir, tools, jobs):
    """Every tool twice, each build in its own process."""
    specs = [(tool, plain) for tool in tools for plain in (True, False)]

    def one(spec):
        tool, plain = spec
        t0 = time.time()
        r = subprocess.run(
            [PY, os.path.abspath(__file__), "_build-one", "--tool", tool,
             "--workdir", workdir] + (["--plain"] if plain else []),
            cwd=REPO, capture_output=True, text=True)
        name = tool + (" plain" if plain else "")
        if r.returncode != 0:
            raise SystemExit(f"si_coverage: build of {name} failed:\n"
                             f"{(r.stderr + r.stdout)[-3000:]}")
        return f"{name}: {time.time() - t0:.0f}s"

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        for line in pool.map(one, specs):
            print("built " + line, flush=True)


# ---------------------------------------------------------------- workload

def collect_inputs(workdir):
    """(name, path) of every program the tools are run on."""
    inputs = []
    for pattern in INPUT_GLOBS:
        for path in sorted(glob.glob(os.path.join(REPO, pattern))):
            inputs.append((os.path.relpath(path, REPO), path))
    # the probe battery keeps its programs as Python strings
    sys.path.insert(0, os.path.join(REPO, "tools"))
    import probe_battery

    battery = os.path.join(workdir, "inputs", "battery")
    shutil.rmtree(battery, ignore_errors=True)
    os.makedirs(battery)
    for probe in list(probe_battery._pinned()) + probe_battery.EXPLORATORY:
        path = os.path.join(battery, probe.key.replace("/", "__") + ".si")
        with open(path, "w", encoding="utf-8") as h:
            h.write(probe.src)
        inputs.append((f"battery:{probe.key}", path))
    return inputs


def _absorb(path, hits):
    """Fold one tool run's rows into {counters name: probe indices}."""
    counters = None
    with open(path, encoding="utf-8", errors="replace") as h:
        for line in h:
            if line.startswith("#"):
                counters = line.split()[1]
                hits.setdefault(counters, set())
            elif line.strip():
                hits[counters].add(int(line.split()[0]))


def _rss_mb(pid):
    try:
        out = subprocess.run(["ps", "-o", "rss=", "-p", str(pid)],
                             capture_output=True, text=True).stdout
        return int(out.strip() or 0) // 1024
    except ValueError:
        return 0


def _run_bounded(cmd, data, cwd, env, seconds):
    """(return code, stdout, stderr, why it was killed or None): a child
    with a wall-clock bound and a memory bound, watched every half
    second. A killed child answers -9 and no coverage."""
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, cwd=cwd, env=env)
    box = {}

    def pump():
        try:
            box["io"] = proc.communicate(data)
        except OSError as exc:        # the pipes go away under a kill
            box["io"] = (b"", b"")
            box["error"] = exc

    reader = threading.Thread(target=pump, daemon=True)
    reader.start()
    t0, why = time.time(), None
    while proc.poll() is None:
        time.sleep(0.5)
        if time.time() - t0 > seconds:
            why = f"over {seconds}s"
        elif _rss_mb(proc.pid) > MEMORY_MB:
            why = f"over {MEMORY_MB} MB"
        if why:
            proc.kill()
            break
    proc.wait()
    reader.join()
    out, err = box.get("io", (b"", b""))
    return proc.returncode, out, err, why


_PANIC_LINE = re.compile(rb" \(line (\d+)\)")


def _same_answer(rc, out, rc2, out2, maps):
    """None when the two runs answered the same, else what differs.
    A panic text names the tool's own line - `(line N)` - and the
    inserted probes shift those numbers: they are taken out for the
    byte comparison and checked separately, each instrumented number
    having to be the instrumented spelling of the plain one in one of
    the tool's measured modules (maps: instrumented line -> line). The
    same number on both sides quotes the INPUT program - a refusal names
    the user's line - and is not the tool's own: no probe sits before the
    tool's first statement, so a line of its own is never spelled alike."""
    if rc != rc2:
        return f"exit {rc} against {rc2}"
    masked = b" (line #)"
    if _PANIC_LINE.sub(masked, out) != _PANIC_LINE.sub(masked, out2):
        return "output"
    mine = [int(m.group(1)) for m in _PANIC_LINE.finditer(out)]
    theirs = [int(m.group(1)) for m in _PANIC_LINE.finditer(out2)]
    if len(mine) != len(theirs):
        return "output"
    for a, b in zip(mine, theirs):
        if a != b and not any(m.get(a) == b for m in maps):
            return f"panic at instrumented line {a}, plain line {b}"
    return None


class Runner:
    def __init__(self, workdir, check, jobs):
        self.check = check
        # per tool, per measured module: the line spelling of the probes
        self.maps = {}
        for tool in TOOLS:
            path = os.path.join(workdir, "meta", tool + ".json")
            if os.path.exists(path):
                with open(path) as h:
                    self.maps[tool] = [{i + 1: n for i, n in enumerate(meta["source_lines"]) if n}
                                       for meta in json.load(h)]
        self.jobs = jobs
        self.hits = {}
        self.stats = collections.Counter()
        self.notes = []
        self.lock = threading.Lock()
        self.seq = itertools.count()
        self.covdir = os.path.join(workdir, "cov")
        shutil.rmtree(self.covdir, ignore_errors=True)
        os.makedirs(self.covdir)
        self.bins = {t: os.path.join(workdir, "bin", t) for t in TOOLS}
        self.plain = {t: os.path.join(workdir, "bin", t + ".plain") for t in TOOLS}

    def _count(self, key):
        with self.lock:
            self.stats[key] += 1

    def _note(self, text, name):
        with self.lock:
            if len(self.notes) < 40:
                self.notes.append(f"{text}: {name}")

    def invoke(self, tool, data, cwd, name):
        """The tool's stdout, or None when it did not answer."""
        cov = os.path.join(self.covdir, f"{next(self.seq)}.{tool}.cov")
        env = dict(os.environ, **{COV_ENV: cov})
        rc, out, _err, killed = _run_bounded(
            [self.bins[tool]], data, cwd, env, TIMEOUT[tool])
        got = os.path.exists(cov) and os.path.getsize(cov) > 0
        with self.lock:
            self.stats[f"{tool} runs"] += 1
            self.stats[f"{tool} nonzero exit"] += rc != 0
            self.stats[f"{tool} no profile"] += not got
            if got:
                _absorb(cov, self.hits)
        if got:
            os.remove(cov)
        elif killed:
            self._count(f"{tool} killed")
            self._count("not compared")
            self._note(f"{tool} killed ({killed}): no lines counted, not compared", name)
        else:
            # exit() never ran: the tool died of a signal of its own
            self._note(f"{tool} no profile (exit {rc})", name)
        if self.check and not killed:
            rc2, out2, _err2, killed2 = _run_bounded(
                [self.plain[tool]], data, cwd, dict(os.environ), TIMEOUT[tool])
            if killed2:
                self._count("not compared")
                self._note(f"{tool} plain run killed ({killed2}): not compared", name)
            else:
                self._count("compared")
                why = _same_answer(rc, out, rc2, out2, self.maps[tool])
                if why:
                    self._count("differ")
                    self._note(f"{tool} differs ({why})", name)
        return None if rc != 0 else out

    def program(self, item):
        name, path = item
        with open(path, "rb") as h:
            src = h.read()
        ir = self.invoke("fe", src, os.path.dirname(path), name)
        if ir is None:
            return
        for tool in IR_READERS:
            got = self.invoke(tool, ir, REPO, name)
            if tool == "wasm" and got is not None:
                self.invoke("wat2wasm", got, REPO, name)
            if tool == "vm":
                self.invoke("vm", b"@dump\n" + ir, REPO, name)   # dump mode


def run(workdir, check, jobs, only):
    runner = Runner(workdir, check, jobs)
    inputs = [i for i in collect_inputs(workdir) if only in i[0]]
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        list(pool.map(runner.program, inputs))
    hits = {k: sorted(v) for k, v in runner.hits.items()}
    stats = dict(runner.stats)
    stats.update(programs=len(inputs), seconds=round(time.time() - t0),
                 check=check, notes=runner.notes)
    with open(os.path.join(workdir, "hits.json"), "w") as h:
        json.dump(hits, h)
    with open(os.path.join(workdir, "stats.json"), "w") as h:
        json.dump(stats, h, indent=1)
    for note in runner.notes:
        print("NOTE " + note)
    print(f"ran {len(inputs)} programs in {stats['seconds']}s: "
          + ", ".join(f"{t} {stats.get(t + ' runs', 0)}" for t in TOOLS))


# ---------------------------------------------------------------- report

def _load_metas(workdir):
    metas = {}
    for tool in TOOLS:
        path = os.path.join(workdir, "meta", tool + ".json")
        if os.path.exists(path):
            with open(path) as h:
                for meta in json.load(h):
                    metas[meta["counters"]] = meta
    return metas


def measure(metas, hits):
    """counters name -> ({line: (function, hit)}, the undecided lines)."""
    measured = {}
    for counters, meta in metas.items():
        hit = set(hits.get(counters, []))
        table = {}
        for i, probe in enumerate(meta["probes"]):
            table[probe["line"]] = (probe["fn"], i in hit)
        for line, owner, proof in meta["elifs"]:
            table[line] = (owner, any(i in hit for i in proof))
        for line, owner, class_probe in meta["methods"]:
            table[line] = (owner, class_probe in hit)
        measured[counters] = (table, meta["undecided"])
    return measured


def _sum(stats, suffix):
    return sum(v for k, v in stats.items() if k.endswith(suffix))


def report(workdir, listing):
    metas = _load_metas(workdir)
    with open(os.path.join(workdir, "hits.json")) as h:
        hits = json.load(h)
    with open(os.path.join(workdir, "stats.json")) as h:
        stats = json.load(h)
    rows, functions = [], []
    for counters, meta in metas.items():
        table, undecided = measure(metas, hits)[counters]
        rows.append((meta["module"], len(table),
                     sum(1 for _, hit in table.values() if hit), undecided,
                     len(meta.get("repeated", []))))
        per = collections.defaultdict(lambda: [0, 0])
        for _, (owner, hit) in table.items():
            per[owner][0] += 1
            per[owner][1] += hit
        functions += [(meta["module"], owner, total, got)
                      for owner, (total, got) in per.items()
                      if total >= LEAST_LINES and got < total]
    total = sum(r[1] for r in rows)
    covered = sum(r[2] for r in rows)
    killed = _sum(stats, " killed")
    print(f"self-hosted .si line coverage - workload: {stats['programs']} programs, "
          f"{_sum(stats, ' runs')} tool runs ({stats['seconds']} s)")
    print(f"runs ending in a refusal or a panic (counted all the same): "
          f"{_sum(stats, ' nonzero exit')}; killed for time or memory: {killed}; "
          f"no profile otherwise: {_sum(stats, ' no profile') - killed}")
    if stats["check"]:
        print(f"equivalence with the uninstrumented tools: "
              f"{stats.get('compared', 0)} runs compared, "
              f"{stats.get('differ', 0)} differ, "
              f"{stats.get('not compared', 0)} not compared "
              f"(a run on one of the two sides was killed)")
    print()
    print(f"{'module':36s} {'exec lines':>10s} {'hit':>7s} {'cover':>7s} "
          f"{'undecided':>10s} {'repeated':>9s}")
    for module, lines, got, undecided, repeated in sorted(rows):
        print(f"{module:36s} {lines:10d} {got:7d} {100.0 * got / lines:6.1f}% "
              f"{len(undecided):10d} {repeated:9d}")
    print(f"{'TOTAL':36s} {total:10d} {covered:7d} {100.0 * covered / total:6.1f}% "
          f"{sum(len(r[3]) for r in rows):10d} {sum(r[4] for r in rows):9d}")
    functions.sort(key=lambda f: (f[3] - f[2], f[2]))
    print(f"\nnot fully covered functions of at least {LEAST_LINES} lines: "
          f"{len(functions)}; first {min(listing, len(functions))} by missed lines")
    for module, owner, lines, got in functions[:listing]:
        print(f"  {lines - got:4d} missed of {lines:4d}  {module}  {owner}")


def uncovered(workdir, path, function):
    target = os.path.relpath(os.path.abspath(path), REPO)
    metas = _load_metas(workdir)
    with open(os.path.join(workdir, "hits.json")) as h:
        hits = json.load(h)
    for counters, meta in metas.items():
        if meta["module"] != target:
            continue
        table = measure(metas, hits)[counters][0]
        with open(os.path.join(REPO, target), encoding="utf-8") as h:
            source = h.read().split("\n")
        for line in sorted(n for n, (owner, hit) in table.items()
                           if not hit and function in owner):
            print(f"{line:5d} {table[line][0]:44s} {source[line - 1].strip()[:80]}")
        return
    raise SystemExit(f"si_coverage: {target} is not a measured module")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("stage", nargs="?", default="all",
                    choices=["all", "build", "run", "report", "uncovered", "_build-one"])
    ap.add_argument("file", nargs="?", help="uncovered: a measured .si source")
    ap.add_argument("--workdir", default="/tmp/silu-si-cov")
    ap.add_argument("--jobs", type=int, default=4, help="parallel builds / programs")
    ap.add_argument("--no-check", action="store_true",
                    help="run: skip the comparison with the uninstrumented tools")
    ap.add_argument("--only", default="", help="run: programs whose name contains this")
    ap.add_argument("--tool", default="", help="build: one tool instead of all")
    ap.add_argument("--function", default="", help="uncovered: functions matching this")
    ap.add_argument("--list", type=int, default=25, help="report: functions to list")
    ap.add_argument("--plain", action="store_true", help="_build-one: without probes")
    args = ap.parse_args()
    if args.stage == "_build-one":
        print(build_one(args.tool, args.plain, args.workdir))
    elif args.stage == "uncovered":
        if not args.file:
            raise SystemExit("si_coverage: uncovered needs a .si source")
        uncovered(args.workdir, args.file, args.function)
    else:
        if args.stage in ("all", "build"):
            build(args.workdir, [t for t in TOOLS if not args.tool or t == args.tool],
                  args.jobs)
        if args.stage in ("all", "run"):
            run(args.workdir, not args.no_check, args.jobs, args.only)
        if args.stage in ("all", "report"):
            report(args.workdir, args.list)


if __name__ == "__main__":
    main()
