// test_backend.mjs - L2 gate: si -> fe -> wasm_backend -> wat2wasm ->
// execute under Node; program output must equal CPython's.
//
//   node wasm/test_backend.mjs [file.si ...]
//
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
    if (r.exitCode !== 0) throw new Error("program exit " + r.exitCode + " " + dec.decode(r.stderr).slice(0, 100));
    const out = dec.decode(r.stdout);
    // reference plane: bare CPython for the common subset; examples
    // with a <name>.interp sidecar use the silu reference interpreter
    // instead (record classes / match narrowing are silu semantics -
    // CPython has no auto-constructor and test_match_class.py pins
    // those constructs on the interpreter planes)
    let expected;
    if (existsSync(REPO + f.replace(/\.si$/, ".interp"))) {
      const PY = process.env.PY312 || "python3";
      expected = execFileSync(PY, ["-m", "silu", "interpret", REPO + f],
        { input: Buffer.from(stdinBytes), maxBuffer: 1 << 26, timeout: 300000 }).toString();
    } else {
      expected = execFileSync("python3", [REPO + f], { input: Buffer.from(stdinBytes), maxBuffer: 1 << 26, timeout: 120 }).toString();
    }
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

console.log(`--- L2 backend gate: ${pass}/${files.length} match CPython${trapList.length ? ` + ${trapPass}/${trapList.length} trap` : ""} ---`);
if (failures.length) {
  console.log("failures:", failures.join(", "));
  process.exit(1);
}
