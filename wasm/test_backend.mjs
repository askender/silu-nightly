// test_backend.mjs - L2 gate: si -> fe -> wasm_backend -> wat2wasm ->
// execute under Node; program output must equal CPython's.
//
//   node wasm/test_backend.mjs [file.si ...]
//
// An example with a <name>.interp sidecar is compared with the silu
// reference interpreter instead, on its exit code as well as its
// output (record classes; the implicit main() call, whose int answer
// is the process exit code). Inline probe lists at the bottom: must-
// trap, must-refuse, loud-trap and entry probes.
// Prereqs: wasm/artifacts/{fe.wasm}, /tmp/wasm_backend_native (built
// via `silu build selfhost/wasm_backend.si`), wat2wasm on PATH.

import { readFileSync, readdirSync, writeFileSync, existsSync } from "node:fs";
import { execFileSync, spawnSync } from "node:child_process";
import { runWasm } from "./shim/host.mjs";

// the native backend under test: WASM_BACKEND=<path> points the gate at
// another build (a worktree's) without clobbering the shared binary
const BACKEND = process.env.WASM_BACKEND || "/tmp/wasm_backend_native";

const REPO = new URL("..", import.meta.url).pathname;
const dec = new TextDecoder();
const enc = new TextEncoder();

// the silu reference interpreter on one .si file: its stdout and its
// exit code (there, as on the native planes and on wasm, main()'s int
// answer after the module code is the process exit code)
function interpreterRef(path, stdinBytes) {
  const PY = process.env.PY312 || "python3";
  const ref = spawnSync(PY, ["-m", "silu", "interpret", path],
    { input: Buffer.from(stdinBytes), maxBuffer: 1 << 26, timeout: 300000 });
  if (ref.error || ref.status === null) {
    throw new Error("the reference interpreter did not run: " + (ref.error ? ref.error.message : ref.signal));
  }
  return { out: ref.stdout.toString(), code: ref.status };
}

// one inline source through fe -> backend -> wat2wasm -> the host
async function wasmRun(src, stdinBytes = new Uint8Array()) {
  const json = execFileSync(REPO + "silu_fe", { input: src, maxBuffer: 1 << 26 });
  const wat = execFileSync(BACKEND, { input: json, maxBuffer: 1 << 26 });
  const watPath = "/tmp/l2_prog.wat";
  const wasmPath = "/tmp/l2_prog.wasm";
  writeFileSync(watPath, wat);
  execFileSync("wat2wasm", [watPath, "-o", wasmPath]);
  const { done } = await runWasm({ wasmBytes: new Uint8Array(readFileSync(wasmPath)), stdin: stdinBytes });
  return done;
}

const argv = process.argv.slice(2);
const files = argv.length
  ? argv
  : readdirSync(REPO + "wasm/examples")
      .filter((f) => f.endsWith(".si"))
      .map((f) => "wasm/examples/" + f)
      .sort();

let pass = 0;
const failures = [];
for (const f of files) {
  const src = readFileSync(REPO + f);
  try {
    // stdin sidecar: examples/<name>.stdin (if present) feeds BOTH the
    // wasm program and CPython - the input() pipeline under test
    const sidecar = REPO + f.replace(/\.si$/, ".stdin");
    const stdinBytes = existsSync(sidecar) ? new Uint8Array(readFileSync(sidecar)) : new Uint8Array();
    // front end: si -> IR JSON
    const json = execFileSync(REPO + "silu_fe", { input: src, maxBuffer: 1 << 26 });
    // backend: IR JSON -> WAT
    const wat = execFileSync(BACKEND, { input: json, maxBuffer: 1 << 26 });
    // wat -> wasm (memory64 is on by default in wabt >= 1.0.38)
    const watPath = "/tmp/l2_prog.wat";
    const wasmPath = "/tmp/l2_prog.wasm";
    writeFileSync(watPath, wat);
    execFileSync("wat2wasm", [watPath, "-o", wasmPath]);
    // execute
    const { done } = await runWasm({ wasmBytes: new Uint8Array(readFileSync(wasmPath)), stdin: stdinBytes });
    const r = await done;
    const out = dec.decode(r.stdout);
    // reference plane: bare CPython for the common subset; examples
    // with a <name>.interp sidecar use the silu reference interpreter
    // instead (record classes / match narrowing are silu semantics -
    // CPython has no auto-constructor and test_match_class.py pins
    // those constructs on the interpreter planes; and CPython never
    // calls main() after the module code). Such an example is compared
    // on its EXIT CODE too; every other example must exit 0.
    let expected;
    let expectedCode = 0;
    if (existsSync(REPO + f.replace(/\.si$/, ".interp"))) {
      ({ out: expected, code: expectedCode } = interpreterRef(REPO + f, stdinBytes));
    } else {
      expected = execFileSync("python3", [REPO + f], { input: Buffer.from(stdinBytes), maxBuffer: 1 << 26, timeout: 120 }).toString();
    }
    if (r.exitCode !== expectedCode) throw new Error("exit code: wasm " + r.exitCode + ", reference " + expectedCode + " " + dec.decode(r.stderr).slice(0, 100));
    if (out === expected) {
      pass++;
      console.log(`PASS ${f} (${JSON.stringify(out.slice(0, 40))})`);
    } else {
      failures.push(f);
      console.log(`FAIL ${f}: wasm=${JSON.stringify(out.slice(0, 60))} cpython=${JSON.stringify(expected.slice(0, 60))}`);
    }
  } catch (e) {
    failures.push(f);
    console.log(`FAIL ${f}: ${String(e.message).slice(0, 140)}`);
  }
}
// artifact-level smoke: the PUBLISHED playground backend (web copy)
// must also compile a program byte-equal to CPython - guards against
// the web copies going stale while the native-path gate stays green
const webBackend = REPO + "wasm/web/backend.wasm";
if (existsSync(webBackend)) {
  try {
    // the published backend must produce the SAME WAT as the native
    // backend for the same IR JSON (the program pipeline needs wabt in
    // Node - not available - so the WAT byte-compare IS the smoke)
    const json = execFileSync(REPO + "silu_fe", {
      input: readFileSync(REPO + "wasm/examples/dicts.si"), maxBuffer: 1 << 26,
    });
    const nativeWat = execFileSync(BACKEND, { input: json, maxBuffer: 1 << 26 });
    const { done } = await runWasm({ wasmBytes: new Uint8Array(readFileSync(webBackend)), stdin: json });
    const r = await done;
    if (r.exitCode !== 0) {
      throw new Error("web backend exited " + r.exitCode + " - stderr: " + new TextDecoder().decode(r.stderr).slice(0, 100));
    }
    const webWat = r.stdout;
    if (Buffer.compare(webWat, nativeWat) === 0) {
      console.log(`PASS web/backend.wasm artifact smoke (WAT byte-identical to native, ${webWat.length} bytes)`);
    } else {
      throw new Error(`WAT differs: web ${webWat.length}B vs native ${nativeWat.length}B`);
    }
  } catch (e) {
    failures.push("web/backend.wasm artifact smoke");
    console.log(`FAIL web/backend.wasm artifact smoke: ${String(e.message).slice(0, 120)}`);
  }
}
// Must-trap probes (run on default gate invocations): CPython raises
// (exit != 0) and wasm must trap too (exit != 0, matching stdout prefix)
// instead of silently reading a zero global/local.
const TRAP_PROBES = [
  ["p750_late_global_int", "def f():\n    return z\nprint(f())\nz = 5\n"],
  ["p760_late_global_expr", "def f():\n    return w + 1\nprint(f())\nw = 1\n"],
  ["p761_late_global_list", "def f():\n    return len(xs)\nprint(f())\nxs = [1]\n"],
  ["cond_global_fn_false", "def f():\n    return t\nc = 0\nif c:\n    t = 2\nprint(f())\n"],
  ["local_shadow_not_global", "def f():\n    return z\ndef g():\n    z = 99\n    return z\nprint(g())\nprint(f())\nz = 5\n"],
  ["self_assign_global", "z = z + 1\nprint(z)\n"],
  ["self_assign_local", "def f():\n    z = z + 1\n    return z\nprint(f())\n"],
  ["str_window_global_unbound", 's: str = s + "a"\nprint(s)\n'],
  ["str_window_global_cond_false", 'c = 0\nif c:\n    s = "hi"\ns = s + "!"\nprint(s)\n'],
  ["list_aug_global_unbound", "xs += [1]\nxs = [2]\nprint(xs)\n"],
  ["list_aug_global_cond_false", "c = 0\nif c:\n    xs = [1]\nxs += [2]\nprint(xs)\n"],
  ["list_aug_local_unbound", "def f():\n    xs += [1]\n    xs = [2]\n    return xs\nprint(f())\n"],
  ["for_self_unbound", "for x in x:\n    print(x)\n"],
  ["nonlist_append", "q = 5\nq.append(1)\nprint(q)\n"],
];

// Must-refuse probes: backend must exit 3 with a named compile-time
// refusal (no WAT emitted) rather than binding an annotated slot or
// module global under a stale/mismatched kind.
const REFUSE_PROBES = [
  ["fn_typed_list_for", "def f():\n    q: list[int] = [1]\n    for q in [1, 2]:\n        pass\n    return q\nprint(f())\n", "for-loop target 'q' is an annotated list[int] slot"],
  ["mod_typed_list_for", "q: list[int] = [1]\nfor q in [1, 2]:\n    pass\nprint(q)\n", "for-loop target 'q' is an annotated list[int] slot"],
  ["fn_typed_dict_for", 'def f():\n    q: dict[str, int] = {"a": 1}\n    for q in [1, 2]:\n        pass\n    return q\nprint(f())\n', "for-loop target 'q' is an annotated dict[str, int] slot"],
  ["fn_typed_str_for", 'def f():\n    q: str = "a"\n    for q in [1, 2]:\n        pass\n    return q\nprint(f())\n', "for-loop target 'q' is an annotated str slot"],
  ["fn_typed_float_for", "def f():\n    q: float = 1.5\n    for q in [1, 2]:\n        pass\n    return q\nprint(f())\n", "for-loop target 'q' is an annotated float slot"],
  ["fn_typed_int_for_f", "def f():\n    q: int = 1\n    for q in [1.5, 2.5]:\n        pass\n    return q\nprint(f())\n", "for-loop target 'q' is an annotated int slot"],
  ["fn_typed_list_bool_for", "def f():\n    q: list[bool] = [True]\n    for q in [1, 2]:\n        pass\n    return q\nprint(f())\n", "for-loop target 'q' is an annotated list[bool] slot"],
  ["fn_ann_param_for", "def f(q: list[int]):\n    for q in [1, 2]:\n        pass\n    return q\nprint(f([1]))\n", "for-loop target 'q' is an annotated list[int] slot"],
  ["mod_reann_str", 'a = 1\na: str = "x"\nprint(a)\n', "module variable 'a' is annotated str here and already has kind int"],
  ["mod_reann_float", "a = 1\na: float = 2\nprint(a)\n", "module variable 'a' is annotated float here and already has kind int"],
  // the entry: a main() the backend cannot call exactly
  ["main_takes_args", "def main(n):\n    print(n)\n    return 0\n", "main() takes 1 argument(s); the program entry calls it with none"],
  ["main_annotated_arg", "def main(n: int) -> int:\n    return n\n", "main() takes 1 argument(s); the program entry calls it with none"],
  ["main_rebound", "def main():\n    print(1)\n    return 0\n\nmain = 5\n", "the name main is bound again at module level"],
  ["main_in_if", "c = 1\nif c:\n    def main():\n        return 0\n", "main is defined inside a control-flow statement at module level"],
  ["main_answers_record", "class Rec:\n    x: int\n\ndef main():\n    return Rec(1)\n", "cannot tell from a record pointer"],
];

// Loud-trap probes for unsupported dynamic shapes: CPython succeeds, but
// wasm has no boxed container or mixed numeric slot, so it must trap
// loudly (exit != 0) rather than silently coercing and printing the wrong
// value.
const LOUD_TRAP_PROBES = [
  ["float_list_store_int", "xf = [0.0, 0.0]\nxf[0] = 2\nprint(xf)\n"],
  ["float_list_append_int", "xf = [0.0]\nxf.append(2)\nprint(xf)\n"],
  ["float_list_lit_mixed", "xf = [1.5, 2]\nprint(xf)\n"],
  ["float_list_aug_int", "xf = [0.0]\nxf += [2]\nprint(xf)\n"],
  ["float_dict_lit_mixed", 'd = {"a": 1.5, "b": 2}\nprint(d)\n'],
  ["float_dict_store_int", 'd = {"a": 1.5}\nd["b"] = 2\nprint(d)\n'],
  ["int_list_store_float", "xi = [1, 2]\nxi[0] = 2.5\nprint(xi)\n"],
  ["int_list_store_bool", "xi = [1, 2]\nxi[0] = True\nprint(xi)\n"],
  ["float_slot_bool", "q: float = 1.5\nq = True\nprint(q)\n"],
  ["unann_param_bool_int", "def p(x):\n    print(x)\np(True)\np(1)\n"],
  ["ann_param_bool_to_int", "def f(n: int):\n    print(n)\nf(True)\n"],
  ["ann_ret_int_from_bool", "def f() -> bool:\n    return 2\nprint(f())\n"],
  ["dict_int_get_bool_default", 'd = {"a": 1}\nprint(d.get("b", True))\n'],
];

let trapPass = 0;
const trapList = argv.length ? [] : TRAP_PROBES;
for (const [name, src] of trapList) {
  try {
    const json = execFileSync(REPO + "silu_fe", { input: src, maxBuffer: 1 << 26 });
    const wat = execFileSync(BACKEND, { input: json, maxBuffer: 1 << 26 });
    const watPath = "/tmp/l2_prog.wat";
    const wasmPath = "/tmp/l2_prog.wasm";
    writeFileSync(watPath, wat);
    execFileSync("wat2wasm", [watPath, "-o", wasmPath]);
    const { done } = await runWasm({ wasmBytes: new Uint8Array(readFileSync(wasmPath)), stdin: new Uint8Array() });
    const r = await done;
    const out = dec.decode(r.stdout);
    const cp = spawnSync("python3", ["-c", src], { maxBuffer: 1 << 26, timeout: 5000 });
    const expected = cp.stdout.toString();
    if (cp.status === 0) throw new Error("CPython unexpectedly exited 0");
    if (r.exitCode === 0) throw new Error("expected trap, wasm exited 0 with " + JSON.stringify(out.slice(0, 60)));
    if (out !== expected) throw new Error(`pre-trap stdout differs: wasm=${JSON.stringify(out.slice(0, 60))} cpython=${JSON.stringify(expected.slice(0, 60))}`);
    trapPass++;
    console.log(`TRAP ${name} (exit ${r.exitCode}, pre-trap=${JSON.stringify(out.slice(0, 40))})`);
  } catch (e) {
    failures.push("trap:" + name);
    console.log(`FAIL trap:${name}: ${String(e.message).slice(0, 140)}`);
  }
}

let refusePass = 0;
const refuseList = argv.length ? [] : REFUSE_PROBES;
for (const [name, src, want] of refuseList) {
  try {
    const json = execFileSync(REPO + "silu_fe", { input: src, maxBuffer: 1 << 26 });
    const res = spawnSync(BACKEND, { input: json, maxBuffer: 1 << 26 });
    const msg = (res.stdout.toString() + res.stderr.toString()).trim();
    if (res.status !== 3) throw new Error(`expected exit 3, got ${res.status} (${msg.slice(0, 80)})`);
    if (!msg.includes("wasm_backend refuse:") || !msg.includes(want)) {
      throw new Error(`refusal text mismatch: want ${JSON.stringify(want)}, got ${JSON.stringify(msg.slice(0, 100))}`);
    }
    refusePass++;
    console.log(`REFUSE ${name} (${msg.slice(0, 80)})`);
  } catch (e) {
    failures.push("refuse:" + name);
    console.log(`FAIL refuse:${name}: ${String(e.message).slice(0, 140)}`);
  }
}

let loudPass = 0;
const loudList = argv.length ? [] : LOUD_TRAP_PROBES;
for (const [name, src] of loudList) {
  try {
    const json = execFileSync(REPO + "silu_fe", { input: src, maxBuffer: 1 << 26 });
    const wat = execFileSync(BACKEND, { input: json, maxBuffer: 1 << 26 });
    const watPath = "/tmp/l2_prog.wat";
    const wasmPath = "/tmp/l2_prog.wasm";
    writeFileSync(watPath, wat);
    execFileSync("wat2wasm", [watPath, "-o", wasmPath]);
    const { done } = await runWasm({ wasmBytes: new Uint8Array(readFileSync(wasmPath)), stdin: new Uint8Array() });
    const r = await done;
    const out = dec.decode(r.stdout);
    if (r.exitCode === 0) throw new Error("expected loud trap, wasm exited 0 with " + JSON.stringify(out.slice(0, 60)));
    loudPass++;
    console.log(`LOUD-TRAP ${name} (exit ${r.exitCode})`);
  } catch (e) {
    failures.push("loud:" + name);
    console.log(`FAIL loud:${name}: ${String(e.message).slice(0, 140)}`);
  }
}

// Entry probes: after the module code main() runs with no arguments and
// its int answer is the exit code - the low 8 bits the OS reports
// (`return -1` is 255, `return 256` is 0); anything else it answers
// exits 0, and a module that calls main() itself runs it twice. The
// reference is the silu interpreter on the same source: stdout and exit
// code must both match (the backend used to print nothing of main()
// and exit 0).
const ENTRY_PROBES = [
  ["main_only", "def main():\n    print(1)\n    return 3\n"],
  ["main_after_module_code", 'print("a")\n\ndef main():\n    print("b")\n    return 0\n'],
  ["main_called_twice", "def main():\n    print(1)\n    return 0\n\nmain()\n"],
  ["main_no_return", "def main():\n    print(1)\n"],
  ["main_returns_minus_one", "def main():\n    return -1\n"],
  ["main_returns_256", "def main():\n    return 256\n"],
  ["main_answers_str", 'def main():\n    print("s")\n    return "x"\n'],
  ["main_answers_float", "def main():\n    print(1.5)\n    return 1.5\n"],
  ["main_answers_none", "def main():\n    print(None)\n    return None\n"],
  // a bool answer is the exit code on every plane: True is 1, False 0
  ["main_answers_bool", "def main():\n    return True\n"],
  ["main_answers_false", "def main():\n    return False\n"],
  ["main_answers_comparison", "def main():\n    return 1 < 2\n"],
  ["main_answers_annotated_bool", "def main() -> bool:\n    print(1)\n    return True\n"],
  ["main_answers_a_bool_variable", "def main():\n    flag = 3 > 2\n    return flag\n"],
];

let entryPass = 0;
const entryList = argv.length ? [] : ENTRY_PROBES;
for (const [name, src] of entryList) {
  try {
    const path = "/tmp/l2_entry_" + name + ".si";
    writeFileSync(path, src);
    const ref = interpreterRef(path, new Uint8Array());
    const r = await wasmRun(src);
    const out = dec.decode(r.stdout);
    if (r.exitCode !== ref.code || out !== ref.out) {
      throw new Error(`wasm ${JSON.stringify(out.slice(0, 40))} exit ${r.exitCode} - interpreter ${JSON.stringify(ref.out.slice(0, 40))} exit ${ref.code}`);
    }
    entryPass++;
    console.log(`ENTRY ${name} (exit ${r.exitCode}, out=${JSON.stringify(out.slice(0, 30))})`);
  } catch (e) {
    failures.push("entry:" + name);
    console.log(`FAIL entry:${name}: ${String(e.message).slice(0, 140)}`);
  }
}

console.log(`--- L2 gate: ${pass}/${files.length} match${trapList.length ? ` + ${trapPass}/${trapList.length} trap + ${refusePass}/${refuseList.length} refuse + ${loudPass}/${loudList.length} loud + ${entryPass}/${entryList.length} entry` : ""} ---`);
if (failures.length) {
  console.log("failures:", failures.join(", "));
  process.exit(1);
}
