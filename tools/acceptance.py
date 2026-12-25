#!/usr/bin/env python3
"""How much real Python the compiler takes.

The probe battery (tools/probe_battery.py) is made of boundary shapes:
it says whether the planes agree, not how many ordinary Python files
Silu can compile. This tool measures that, as a funnel every file goes
down. Four gates, in order, and a file's verdict is how many it passed:

    0  refused by the interpreter's parse-time table  (what `silu check` asks)
    1  passed that, refused by the compiler's tables  (`silu check --build`)
    2  passed both, no IR
    3  IR, but the typed converter refused it         (the LLVM plane of `silu build`)
    4  a `.ll`

For every corpus it prints how many files pass each gate, the first
refusal at each stop ranked by how many files it stops (one example
file each), and a census of the constructs the files use, from the AST:
a file counts once per construct it contains, whether or not that
construct is what stopped it - "if default parameter values were
supported, N files would have one blocker fewer".

Corpora: `stdlib` is the CPython the tool runs on (its pure-Python
modules, without the test suite, idlelib, tkinter and lib2to3); `repo`
is this repository's own Python; `--root DIR` measures any directory.

The verdict of every file is kept in tools/acceptance_baseline.json and
compared on the next run. A file that used to pass more gates and no
longer does is a regression (exit 1). A file that passes more gates
than recorded means the baseline is stale (exit 1 as well; refresh it
with --update). The stdlib corpus belongs to one Python version: on
another one there is nothing to compare (exit 2), which is not a pass.

    python3 tools/acceptance.py                 # measure, compare, report
    python3 tools/acceptance.py --top 40        # a longer ranking
    python3 tools/acceptance.py --corpus stdlib --limit 60   # a quick look
    python3 tools/acceptance.py --root ~/proj/src
    python3 tools/acceptance.py --update        # rewrite the baseline
"""

import argparse
import ast
import collections
import glob
import io
import json
import os
import re
import subprocess
import sys
import sysconfig
import time
import tokenize

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

BASELINE = os.path.join(REPO, "tools", "acceptance_baseline.json")
# the four gates; a verdict of k passed gates 0..k-1
GATES = ("the interpreter's table", "the compiler's tables", "IR",
         "the converter")
SHORT = ("interpreter's table", "compiler's tables", "IR", ".ll")
# the parts of the stdlib that are not ordinary library code
STDLIB_SKIP = ("site-packages", "test", "idlelib", "tkinter", "lib2to3",
               "__pycache__")
REPO_DIRS = ("silu", "tools", "tests", "reference", "wasm", "benchmarks")
CODEGEN_TIMEOUT = 120  # seconds, per file, out of process


# ---------------------------------------------------------------- corpora
def stdlib_files():
    root = sysconfig.get_paths()["stdlib"]
    out = []
    for path in sorted(glob.glob(os.path.join(root, "**", "*.py"),
                                 recursive=True)):
        rel = os.path.relpath(path, root)
        if not set(rel.split(os.sep)) & set(STDLIB_SKIP):
            out.append(rel)
    return root, out


def repo_files():
    out = []
    for d in REPO_DIRS:
        for path in glob.glob(os.path.join(REPO, d, "**", "*.py"),
                              recursive=True):
            rel = os.path.relpath(path, REPO)
            if "__pycache__" not in rel.split(os.sep):
                out.append(rel)
    return REPO, sorted(out)


def root_files(root):
    out = []
    for path in glob.glob(os.path.join(root, "**", "*.py"), recursive=True):
        rel = os.path.relpath(path, root)
        if not set(rel.split(os.sep)) & {"__pycache__", ".git"}:
            out.append(rel)
    return os.path.abspath(root), sorted(out)


# -------------------------------------------------------------- measuring
def _normalize(reason, masked):
    """One line, no line numbers; imports of unknown modules share one
    text; with `masked` the quoted names (functions, attributes) are
    replaced, so that one refusal ranks as one."""
    r = re.sub(r"\s+", " ", reason).strip()
    r = re.sub(r"\s*\(line \d+\)", "", r)
    if r.startswith("import of "):
        return ("import of a module that is neither a .si file beside "
                "the importer nor a Silu module")
    if masked:
        r = re.sub(r"'[^']*'", "'…'", r)
    return r[:150]


def _codegen_out_of_process(path):
    """Gates 3 and 4: `python -m silu.compile_check` in a child, so that
    a crash or a hang in the converter costs one file, not the run."""
    try:
        r = subprocess.run(
            [sys.executable, "-m", "silu.compile_check", path],
            capture_output=True, text=True, timeout=CODEGEN_TIMEOUT,
            cwd=REPO,
        )
    except subprocess.TimeoutExpired:
        return 3, f"timeout after {CODEGEN_TIMEOUT} s in the converter"
    line = r.stdout.strip().split("\n")[-1] if r.stdout.strip() else ""
    try:
        verdict = json.loads(line)
    except ValueError:
        tail = r.stderr.strip().split("\n") or ["no output"]
        return 3, "the compiler process died: " + tail[-1][:120]
    if verdict.get("ok"):
        return 4, ""
    if verdict.get("stage") == "codegen":
        return 3, verdict.get("reason", "")
    # a gate this process saw passed but the child did not
    return {"front end": 1, "IR": 2}.get(verdict.get("stage"), 1), \
        verdict.get("reason", "")


def measure(path):
    """(gates passed, the refusal that stopped it; '' when it is 4), or
    (None, why) for a file that cannot be read."""
    from silu.compile_check import front_end
    from silu.importer import expand_imports_tree

    try:
        with open(path, "r", encoding="utf-8") as handle:
            source = handle.read()
    except (OSError, UnicodeDecodeError, ValueError) as e:
        return None, f"unreadable ({type(e).__name__})"
    base = os.path.dirname(os.path.abspath(path))
    reason = front_end(source, base, compiler=False)
    if reason is not None:
        return 0, reason
    reason = front_end(source, base, compiler=True)
    if reason is not None:
        return 1, reason
    try:
        from silu.ir_generator import SiluIRGenerator
        from silu.ir_utils import ir_to_json

        tree = expand_imports_tree(source, base)
        ir_to_json(SiluIRGenerator().visit(tree))
    except Exception as e:  # a refusal is an exception with a message
        return 2, f"{type(e).__name__}: {e}"
    return _codegen_out_of_process(path)


def measure_corpus(root, names, log=None):
    """{"verdicts": {name: (gates passed, reason)}, "unreadable": [...],
    "seconds": float}."""
    verdicts = {}
    unreadable = []
    started = time.time()
    for i, name in enumerate(names, 1):
        passed, reason = measure(os.path.join(root, name))
        if passed is None:
            unreadable.append(name)
        else:
            verdicts[name] = (passed, reason)
        if log and i % 100 == 0:
            log(f"  {i} / {len(names)}")
    return {"verdicts": verdicts, "unreadable": unreadable,
            "seconds": round(time.time() - started, 1)}


def census(root, names):
    """{construct: number of files that contain it}, from the AST alone.
    A file that does not parse for this Python counts under 'does not
    parse here'."""
    import token

    counts = collections.Counter()
    for name in names:
        try:
            with open(os.path.join(root, name), "rb") as handle:
                raw = handle.read()
            tree = ast.parse(raw)
        except (SyntaxError, ValueError):
            counts["does not parse here"] += 1
            continue
        found = set()
        for node in ast.walk(tree):
            kind = type(node).__name__
            if kind in ("FunctionDef", "AsyncFunctionDef"):
                a = node.args
                if a.defaults or any(d is not None for d in a.kw_defaults):
                    found.add("default parameter values")
                if a.vararg or a.kwarg or a.kwonlyargs or a.posonlyargs:
                    found.add("*args / **kwargs / keyword-only parameters")
                if node.decorator_list:
                    found.add("decorators")
            elif kind in ("Try", "TryStar"):
                found.add("try/except")
            elif kind == "With":
                found.add("with")
            elif kind == "For" and node.orelse:
                found.add("for/else")
            elif kind == "While" and node.orelse:
                found.add("while/else")
            elif kind == "Global":
                found.add("global")
            elif kind == "Nonlocal":
                found.add("nonlocal")
            elif kind in ("AsyncFunctionDef", "Await", "AsyncFor", "AsyncWith"):
                found.add("async / await")
            elif kind in ("Yield", "YieldFrom"):
                found.add("yield")
            elif kind == "Starred" and isinstance(node.ctx, ast.Load):
                found.add("*args in a call")
            elif kind == "keyword" and node.arg is None:
                found.add("**kwargs in a call")
            elif kind == "FormattedValue" and (node.format_spec is not None
                                               or node.conversion != -1):
                found.add("f-string format spec / conversion")
            elif kind == "Delete":
                found.add("del statement")
            elif kind == "ImportFrom":
                found.add("import")
                if node.level > 0:
                    found.add("relative import")
                if any(a.asname for a in node.names):
                    found.add("from ... import ... as ...")
            elif kind == "Import":
                found.add("import")
            elif kind == "ClassDef" and node.bases:
                found.add("class with base classes")
            elif kind == "Lambda":
                found.add("lambda")
            elif kind in ("ListComp", "SetComp", "DictComp", "GeneratorExp"):
                if len(node.generators) > 1:
                    found.add("comprehension with several for clauses")
            elif kind == "Constant" and node.value is Ellipsis:
                found.add("`...`")
            elif kind == "Invert":
                found.add("the operator `~`")
            elif kind == "MatMult":
                found.add("the operator `@`")
            elif kind == "NamedExpr":
                found.add(":= (walrus)")
            elif kind == "Assert":
                found.add("assert")
            elif kind == "Raise" and node.cause is not None:
                found.add("raise ... from ...")
            elif kind == "Assign" and any(
                    isinstance(t, (ast.Tuple, ast.List))
                    and any(isinstance(e, ast.Starred) for e in t.elts)
                    for t in node.targets):
                found.add("starred assignment")
        try:
            text = raw.decode("utf-8")
            if any(t.type == token.OP and t.string == ";" for t in
                   tokenize.generate_tokens(io.StringIO(text).readline)):
                found.add("; statement separators")
        except (SyntaxError, ValueError, UnicodeDecodeError):
            pass
        counts.update(found)
    return counts


# ---------------------------------------------------------------- reports
def funnel(result):
    """(files measured, how many pass each gate)."""
    at = [0] * len(GATES)
    for passed, _ in result["verdicts"].values():
        for k in range(passed):
            at[k] += 1
    return len(result["verdicts"]), at


def first_refusals(result, gate, top, masked):
    """The files stopped at `gate` (they passed exactly `gate` gates),
    grouped by their normalized refusal: [(count, text, example)]."""
    counts = collections.Counter()
    example = {}
    for name, (passed, reason) in result["verdicts"].items():
        if passed != gate:
            continue
        key = _normalize(reason, masked)
        counts[key] += 1
        example.setdefault(key, name)
    return [(n, key, example[key]) for key, n in counts.most_common(top)]


def report(corpus, result, constructs, top, out):
    n, at = funnel(result)
    out(f"{corpus}: {n} files, {result['seconds']} s"
        + (f", {len(result['unreadable'])} unreadable"
           if result["unreadable"] else ""))
    out(f"{'passed':38s}{'files':>7}{'share':>8}")
    for k, label in enumerate(GATES):
        out(f"  {k + 1}. {label:35s}{at[k]:7d}{100.0 * at[k] / max(n, 1):7.1f}%")
    for gate in range(len(GATES)):
        rows = first_refusals(result, gate, top, masked=gate >= 2)
        if not rows:
            continue
        out(f"stopped at {GATES[gate]} - {sum(r[0] for r in rows)} files; "
            "the first refusal, ranked:")
        for count, key, name in rows:
            out(f"  {count:5d}  {key}    e.g. {name}")
    if constructs:
        out("constructs the files contain (from the AST; one count per file):")
        for construct, count in constructs.most_common():
            out(f"  {count:5d}{100.0 * count / max(n, 1):6.1f}%  {construct}")


# --------------------------------------------------------------- baseline
def load_baseline():
    if not os.path.exists(BASELINE):
        return {"note": "", "python": "", "corpora": {}}
    with open(BASELINE, encoding="utf-8") as handle:
        return json.load(handle)


def compare(result, recorded):
    """(regressed, improved, added, removed) by file name."""
    now = {k: v[0] for k, v in result["verdicts"].items()}
    regressed = sorted(f for f in now if f in recorded and now[f] < recorded[f])
    improved = sorted(f for f in now if f in recorded and now[f] > recorded[f])
    added = [f for f in now if f not in recorded]
    removed = [f for f in recorded if f not in now]
    return regressed, improved, added, removed


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--corpus", choices=("all", "stdlib", "repo"), default="all")
    ap.add_argument("--root",
                    help="measure this directory instead (any Python tree)")
    ap.add_argument("--limit", type=int, default=0,
                    help="only the first N files of each corpus: a quick "
                         "look, nothing is compared")
    ap.add_argument("--top", type=int, default=20,
                    help="how many refusals to rank (default 20)")
    ap.add_argument("--no-census", action="store_true", help="skip the AST census")
    ap.add_argument("--no-check", action="store_true",
                    help="do not compare with the baseline")
    ap.add_argument("--update", action="store_true",
                    help="write the measured corpora into the baseline")
    ap.add_argument("--quiet", action="store_true", help="only the summary line")
    args = ap.parse_args(argv)

    python = sys.version.split()[0]
    if args.root:
        corpora = [("root",) + root_files(args.root)]
    else:
        corpora = []
        if args.corpus in ("all", "stdlib"):
            corpora.append(("stdlib",) + stdlib_files())
        if args.corpus in ("all", "repo"):
            corpora.append(("repo",) + repo_files())
    if args.limit:
        corpora = [(name, root, names[:args.limit])
                   for name, root, names in corpora]

    lines = []
    out = lines.append
    results = {}
    for name, root, names in corpora:
        results[name] = measure_corpus(
            root, names, log=None if args.quiet else out)
        report(name, results[name],
               collections.Counter() if args.no_census
               else census(root, names), args.top, out)
        out("")

    # ---- the baseline (never for --limit or --root: those are looks)
    exit_code = 0
    note = []
    comparable = not args.limit and not args.root
    baseline = load_baseline()
    if args.update and comparable:
        for name, result in results.items():
            baseline["corpora"][name] = {
                "files": {k: v[0] for k, v in sorted(result["verdicts"].items())}}
        baseline["python"] = python
        baseline["note"] = (
            "How many of the four gates of tools/acceptance.py each file "
            "passed (0 the interpreter's table .. 4 the .ll). stdlib is "
            "the pure-Python part of one CPython; on another version the "
            "tool has nothing to compare. A file that passes more gates "
            "than recorded makes the baseline stale: rerun with --update.")
        with open(BASELINE, "w", encoding="utf-8") as handle:
            json.dump(baseline, handle, indent=1)
            handle.write("\n")
        note.append("baseline written to tools/acceptance_baseline.json")
    elif comparable and not args.no_check:
        for name, result in results.items():
            if name == "stdlib" and baseline["python"] not in ("", python):
                note.append(f"{name}: not compared - the baseline is for "
                            f"Python {baseline['python']}, this is {python}")
                exit_code = max(exit_code, 2)
                continue
            recorded = (baseline["corpora"].get(name) or {}).get("files")
            if not recorded:
                note.append(f"{name}: no baseline for it yet (run --update)")
                continue
            regressed, improved, added, removed = compare(result, recorded)
            if regressed:
                exit_code = 1
                note.append(
                    f"{name}: REGRESSION - {len(regressed)} file(s) pass fewer "
                    "gates than recorded: " + ", ".join(regressed[:8])
                    + (" ..." if len(regressed) > 8 else ""))
            if improved:
                exit_code = 1
                note.append(
                    f"{name}: {len(improved)} file(s) pass more gates than "
                    "recorded - the baseline is stale, rerun with --update: "
                    + ", ".join(improved[:8]))
            if not regressed and not improved:
                note.append(f"{name}: no file moved ({len(recorded)} recorded)")
            if added or removed:
                note.append(f"{name}: {len(added)} new, {len(removed)} gone "
                            "(not compared)")

    summary = "acceptance: " + {
        0: "PASS" if comparable and not args.no_check else "MEASURED",
        1: "FAIL", 2: "NOT COMPARED"}[exit_code]
    for name, result in results.items():
        n, at = funnel(result)
        summary += (f" - {name} {n} files: "
                    + ", ".join(f"{SHORT[k]} {at[k]}" for k in range(len(GATES))))
    if note:
        summary += " - " + "; ".join(note)
    if args.quiet:
        print(summary)
    else:
        print("\n".join(lines).rstrip())
        print()
        for line in note:
            print(line)
        print(summary)
    return exit_code


if __name__ == "__main__":
    # the planes recurse as deep as CPython's parser takes (silu.cli.main)
    own = sys.getrecursionlimit()
    sys.setrecursionlimit(max(own, 1_000_000))
    try:
        sys.exit(main())
    finally:
        sys.setrecursionlimit(own)
