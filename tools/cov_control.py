#!/usr/bin/env python3
"""The control of tools/rust_coverage.sh.

A merged coverage profile cannot say whether all of the run reached it.
Three runs once reported 60-79% lines where the whole workload gives
88%: a merge kept only the last chunk of the profiles, and nothing in
the report looked wrong.

So the measurement ends with a question the percentages cannot answer
by themselves - did every region of the workload land in the profile? -
put to functions instead. Each entry of MUST_EXECUTE is a function of
the oracle that one known part of the workload executes and, when the
table was measured (2026-12-22), no other part does. The merged profile
must show every one of them executed.

    tools/cov_control.py check PROFILE --llvm-bin DIR --fe BIN --conv BIN
    tools/cov_control.py both MERGED TRUNCATED --llvm-bin DIR --fe \
        --conv BIN

check:   exit 0  every entry was executed
         exit 1  some were not: the profile is incomplete, or the part
                 named in the entry no longer reaches the function
                 (then fix the table)
         exit 2  the profile could not be read
both:    exit 0  `MERGED` (every profile of the run) passes the check
                 and `TRUNCATED` (the last few parts alone) fails it
         exit 1  otherwise; a check that passes on the truncated profile
                 has no teeth and is reported as such
         exit 2  a profile could not be read

tools/rust_coverage.sh ends a measurement with `both`.

Function names are matched in the mangled symbols as `<length><name>`
not preceded by another digit - right for the oracle's functions, which
all sit at the crate root. Every name of the table names one `fn` of
its source and no other `fn` of that source matches the same pattern
(tests/test_rust_coverage_tool.py).
"""

import argparse
import json
import os
import re
import subprocess
import sys

FE = "src/main.rs"
CONV = "src/bin/silu-conv.rs"

# (source, function, the part of the workload that reaches it)
MUST_EXECUTE = [
    (FE, "hoist_insert_self", "harness ir fe rustfe"),
    (CONV, "typed_field_name", "harness ll conv rustconv"),
    (CONV, "eval_ordered_bool", "harness ll conv rustconv"),
    (CONV, "alias_is_builtin_receiver", "harness ll conv rustconv"),
    (CONV, "load_fn_json", "harness ll conv rustconv"),
    (CONV, "ctor_arg", "harness ll conv rustconv"),
    (CONV, "empty_pystr", "tests/test_call_arity.py"),
    (FE, "string_literal", "tests/test_frontend_agreement.py"),
    (CONV, "is_json_subscript", "tests/test_rust_oracle_ir_validity.py"),
    (CONV, "emit_float_membership", "tests/test_wave4_eval_order.py"),
    (CONV, "emit_obj_int_membership", "tests/test_wave4_eval_order.py"),
    (CONV, "alias_module_kind", "tests/test_wave7_alias_call.py"),
    (CONV, "alias_two_objects", "tests/test_wave7_alias_call.py"),
    (CONV, "alias_may_alias", "tests/test_wave7_alias_call.py"),
    (CONV, "read_only_stmt", "tests/test_wave8_alias_assign.py"),
    (CONV, "function_body_reads_only", "tests/test_wave8_alias_assign.py"),
    (CONV, "detach_bail", "tests/test_wave8_alias_assign.py"),
    (CONV, "local_type_name", "tests/test_wave9_names.py"),
    (CONV, "module_value_type_name", "tests/test_wave9_names.py"),
    (CONV, "source_name", "tests/test_wave9_names.py"),
    (CONV, "libm_anno_proves_other", "tests/test_wave10_cnames.py"),
    (CONV, "dyn_unbox_is_fresh", "tests/test_wave11_pydict_unbox.py"),
    (CONV, "dyn_answers", "tests/test_wave11_pydict_unbox.py"),
]

_PATTERNS = [(source, re.compile(r"(?<!\d)" + str(len(function)) + function),
              function, part)
             for source, function, part in MUST_EXECUTE]


def executed(profile, llvm_bin, objects):
    """The (source, function) pairs of the table that `profile` shows
    executed at least once."""
    cmd = [os.path.join(llvm_bin, "llvm-cov"), "export",
           "--instr-profile=" + profile]
    for obj in objects:
        cmd += ["--object", obj]
    run = subprocess.run(cmd, capture_output=True)
    if run.returncode != 0:
        raise RuntimeError(run.stderr.decode("utf-8", "replace")[-400:])
    done = set()
    for func in json.loads(run.stdout)["data"][0]["functions"]:
        if func["count"] == 0:
            continue
        path = func["filenames"][0]
        for source, pattern, function, _part in _PATTERNS:
            if (source, function) not in done and path.endswith(source) \
                    and pattern.search(func["name"]):
                done.add((source, function))
    return done


def missing(profile, llvm_bin, fe, conv):
    """The table's entries that `profile` does not show executed."""
    done = executed(profile, llvm_bin, [fe, conv])
    return [entry for entry in MUST_EXECUTE if entry[:2] not in done]


def report(lost):
    """Print what the entries that were not executed mean; the exit code."""
    if not lost:
        print(f"control: all {len(MUST_EXECUTE)} functions of the table "
              "were executed")
        return 0
    print(f"CONTROL FAILED: {len(lost)} of {len(MUST_EXECUTE)} functions "
          "of the table were not executed - the profile is incomplete, "
          "or the part named below no longer reaches the function:")
    for source, function, part in lost:
        print(f"    {os.path.basename(source)}: {function}  (reached by {part})")
    return 1


def check(profile, llvm_bin, fe, conv):
    try:
        lost = missing(profile, llvm_bin, fe, conv)
    except (RuntimeError, OSError, ValueError, KeyError, IndexError) as error:
        print(f"control: could not read {profile}: {error}")
        return 2
    return report(lost)


def both(merged, truncated, llvm_bin, fe, conv):
    """The control as a measurement ends with it: `merged` holds every
    profile of the run and must pass; `truncated` holds the last few
    parts alone and must not - a check that passes there has no teeth."""
    try:
        code = report(missing(merged, llvm_bin, fe, conv))
        part = missing(truncated, llvm_bin, fe, conv)
    except (RuntimeError, OSError, ValueError, KeyError, IndexError) as error:
        print(f"control: could not read a profile: {error}")
        return 2
    if part:
        print(f"the same check on a truncated profile: red, as it must "
              f"({len(part)} of {len(MUST_EXECUTE)} not executed)")
    else:
        print("CONTROL HAS NO TEETH: the check passed on a truncated "
              "profile (the last few parts alone)")
    if code:
        return 1
    return 0 if part else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name, help_text, profiles in (
            ("check", "every function of the table executed?", ("profile",)),
            ("both", "merged passes and truncated fails?",
             ("merged", "truncated"))):
        run = sub.add_parser(name, help=help_text)
        for profile in profiles:
            run.add_argument(profile)
        run.add_argument("--llvm-bin", required=True,
                         help="where rustc's own llvm-cov lives")
        run.add_argument("--fe", required=True, help="the instrumented silu-fe")
        run.add_argument("--conv", required=True, help="the instrumented silu-conv")
    args = parser.parse_args()
    profiles = [getattr(args, name) for name in ("profile", "merged", "truncated")
                if hasattr(args, name)]
    sys.exit((check if args.command == "check" else both)(*profiles, args.llvm_bin,
                                                         args.fe, args.conv))


if __name__ == "__main__":
    main()
