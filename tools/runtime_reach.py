#!/usr/bin/env python3
"""Static reachability of the runtime prefix: which runtime functions
can a set of programs actually run?

The .ll module the converter emits is `runtime prefix + user functions`
(and, for a Json program, the tagged layer in between). Every byte gate
pins the prefix and the Rust oracle carries a verbatim snapshot of it -
but a runtime function that no gate program can reach from `main` has
never run under the sanitizer. On 2026-12-05 that was 77 of 237
functions for the sanitizer gates then existing, among them the whole
Json/tagged layer and the family of boxed bit operations that a commit
two days earlier had rewritten.

For each function defined in a module this answers whether `main` can
reach it. Static reachability over-approximates: a cold branch counts,
and it says nothing about which branch inside a function ran. What it
states exactly is the opposite - a function no gate program can reach
has never executed anywhere in the gate.

    call_graph(ll)          {function: {functions its body references}}
    reachable(ll)           the functions reachable from `main`
    runtime_functions()     the prefix's function names (the snapshots
                            the Rust oracle embeds)
    live_runtime()          the same, from a fresh siluc1 on two tiny
                            programs; the two must agree
    family(name)            the emitter family a function belongs to

    python3 tools/runtime_reach.py [gate ...]
                            the table for the ASan gates' programs
                            (default: every gate of the invariant)

Nothing here runs a program or judges one: tests/test_runtime_reachability.py
turns the table into an invariant with an explicit, shrinking allowlist.
"""

import functools
import os
import re
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SILUC1 = os.path.join(REPO, "siluc1")
SNAPSHOTS = ("reference/rust/const_prefix.ll", "reference/rust/tagged_prefix.ll")

# `define i64 @"f"(i64 %".1")` ... `define internal i64 @"g"(...) alwaysinline`
DEFINE = re.compile(r'^define\s+(?:internal\s+)?[^@\n]*?@"([^"]+)"\s*\(', re.M)
# every reference to a module-level symbol: functions and globals alike
# (locals and blocks are `%"..."`), so the caller filters by defined names
REF = re.compile(r'@"([^"\n]+)"')

# the smallest programs that make the converter emit each layer
PLAIN_PROBE = "x: int = 1\nprint(x)\n"
TAGGED_PROBE = ("n: int = 3\nv: Json = json_int(n * 2)\n"
                "print(json_tag(v), n)\n")

FAMILIES = ("rawlist_str_", "rawdict_str_", "rawdict_to_", "rawlist_to_",
            "pylist_to_", "rawutf8_", "rawlist_", "rawdict_", "rawstr_",
            "pyobj_", "create_", "float_", "pystr_", "pylist_", "json_",
            "tagged_", "unbox_", "cpoff_", "silu_", "list_", "dict_",
            "str_", "view_")


def family(name):
    for prefix in FAMILIES:
        if name.startswith(prefix):
            return prefix
    return "(other)"


def call_graph(ll_text):
    """{defined function: {defined functions its body references}}.

    A reference counts wherever it appears in the body - a call, or a
    function handed around as a value (fnref thunks): both can run it.
    """
    defined = set(DEFINE.findall(ll_text))
    graph = {}
    for m in DEFINE.finditer(ll_text):
        end = ll_text.find("\n}\n", m.end())
        if end < 0:
            raise ValueError("function %r has no closing brace" % m.group(1))
        graph[m.group(1)] = {r for r in REF.findall(ll_text[m.end():end])
                             if r in defined} - {m.group(1)}
    return graph


def reachable(ll_text, root="main"):
    """The functions `root` can reach. A module without `root` reaches
    nothing."""
    graph = call_graph(ll_text)
    seen, stack = set(), [root]
    while stack:
        name = stack.pop()
        if name in seen or name not in graph:
            continue
        seen.add(name)
        stack.extend(graph[name])
    return seen


def _defines(text):
    return set(DEFINE.findall(text))


@functools.lru_cache(maxsize=1)
def runtime_functions():
    """The function names of the runtime prefix, as the Rust oracle
    snapshots it (kept current by `tools/regen_rust_prefix.py --check`)."""
    names = set()
    for rel in SNAPSHOTS:
        with open(os.path.join(REPO, rel), encoding="utf-8") as h:
            names |= _defines(h.read())
    return frozenset(names)


def _compile(src, cwd):
    r = subprocess.run([SILUC1], input=src.encode("utf-8"),
                       capture_output=True, cwd=cwd or REPO, timeout=600)
    if r.returncode != 0 or not r.stdout:
        raise RuntimeError("siluc1 refused the reachability probe: %s"
                           % (r.stdout + r.stderr).decode("utf-8", "replace")[-300:])
    return r.stdout.decode("utf-8", "replace")


def live_runtime(cwd=None):
    """The prefix as the toolchain emits it right now: everything two
    tiny programs define except `main`. The programs have no user
    function, so every other define belongs to the prefix."""
    names = set()
    for src in (PLAIN_PROBE, TAGGED_PROBE):
        names |= _defines(_compile(src, cwd))
    return frozenset(names - {"main"})


def table(cells, reach):
    """(reached {function: pid}, unreached names) over [(pid, source
    bytes, planes)]. `reach(plane, source bytes)` answers the runtime
    functions that module can reach (None when the plane refuses the
    program: it contributes nothing)."""
    reached_by = {}
    for pid, src, planes in cells:
        for plane in planes:
            for name in reach(plane, src) or ():
                reached_by.setdefault(name, pid)
    missing = runtime_functions() - set(reached_by)
    return reached_by, sorted(missing, key=lambda f: (family(f), f))


def main():
    """python3 tools/runtime_reach.py [gate ...]  - the table for the ASan
    gates' programs. A gate is a tests/test_asan_* module named without
    the prefix (asan_runtime, asan_reachers, asan_panics,
    asan_battery); with no argument, all of them - the invariant's set."""
    import importlib
    sys.path.insert(0, REPO)
    from tests import asan_programs
    from tests import test_runtime_reachability as inv

    def reach(plane, src):
        try:
            return asan_programs.reached(plane, src)
        except asan_programs.PlaneRefused:
            return None

    asan_programs.ensure_siluc1()
    gates = [importlib.import_module("tests.test_" + name)
             for name in sys.argv[1:]] or list(inv.GATES)
    cells = [(pid, src, planes) for gate in gates
             for pid, src, _stdin, planes in gate.gate_programs()]
    reached_by, missing = table(cells, reach)
    rt = runtime_functions()
    print("runtime functions: %d; programs: %d; reachable: %d; unreached: %d"
          % (len(rt), len(cells), len(reached_by), len(missing)))
    fams = {}
    for f in sorted(rt):
        fams.setdefault(family(f), [0, 0])
        fams[family(f)][0] += 1
        fams[family(f)][1] += f in reached_by
    for fam, (total, hit) in sorted(fams.items(), key=lambda kv: -kv[1][0]):
        print("  %-14s %3d / %3d" % (fam, hit, total))
    for f in missing:
        print("  UNREACHED %-30s %s" % (f, inv.UNREACHED.get(f, "NOT IN THE ALLOWLIST")))
    return 0 if all(f in inv.UNREACHED for f in missing) else 1


if __name__ == "__main__":
    sys.exit(main())
