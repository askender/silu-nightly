"""The control of the Rust coverage measurement has teeth.

tools/rust_coverage.sh ends with tools/cov_control.py: functions that
one known part of the workload executes must appear executed in the
merged profile. Three runs once reported 60-79% where the whole
workload gives 88% - a merge had kept only the last chunk of the
profiles - and nothing in the report looked wrong.

The control is checked here against a stand-in for llvm-cov, since
the instrumented oracle only exists while a measurement runs: a
profile that executed every function of the table passes, one that
lost a part of the workload is red, one that cannot be read is red
too. And the table is held to its two assumptions - each function
names exactly one `fn` of its source, and the match on the mangled
name cannot be fooled by another function of that source.

The shell function that ends a measurement hands the control two
profiles (the merged one, and one of the last parts alone); it is run
here too, with stand-ins for what it calls.
"""

import json
import os
import re
import subprocess
import sys

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))

import cov_control  # noqa: E402

SCRIPT = os.path.join(REPO, "tools", "rust_coverage.sh")
RUST = os.path.join(REPO, "reference", "rust")

# the shape of the real symbols of the instrumented oracle (v0 names:
# the crate name, then the function's length and name)
PREFIX = "_RNCNCNvCsbfyBoiV7U5p_"
SUFFIX = "s1T_00B5_"
CRATE = {cov_control.FE: "7silu_fe", cov_control.CONV: "9silu_conv"}

# llvm-cov as the control uses it: `export --instr-profile=P --object=B...`,
# JSON on stdout. FAKE_COV_FUNCTIONS is the profile - [source, name, count]
# per function - or "unreadable".
STAND_IN = '''
import json, os, sys
profiles = json.loads(os.environ["FAKE_COV_FUNCTIONS"])
path = [a for a in sys.argv if a.startswith("--instr-profile=")][0][16:]
if profiles[path] == "unreadable":
    sys.stderr.write("error: Could not read profile: bad magic\\n")
    sys.exit(1)
functions = []
for source, name, count in profiles[path]:
    functions.append({
        "name": %(prefix)r + %(crate)r[source] + str(len(name)) + name + %(suffix)r,
        "count": count,
        "filenames": [os.path.join(%(rust)r, source)],
    })
json.dump({"data": [{"functions": functions}]}, sys.stdout)
'''


class StandIn:
    """An `llvm-cov` that answers with the profile a test hands it:
    {profile path: [source, name, count] triples}, count 0 = a function
    in the binary that was not executed; or "unreadable" per path."""

    def __init__(self, bin_dir):
        self.bin = str(bin_dir)
        self.profiles = {}

    def control(self, command, *profiles):
        os.environ["FAKE_COV_FUNCTIONS"] = json.dumps(self.profiles)
        return cov_control.__dict__[command](
            *profiles, self.bin, "fe", "conv")

    def profile(self, functions):
        """What the control says about one profile (see the class)."""
        self.profiles = {"a.profdata": functions}
        return self.control("check", "a.profdata")

    def both(self, merged, truncated):
        """What the control says at the end of a measurement."""
        self.profiles = {"merged.profdata": merged, "trunc.profdata": truncated}
        return self.control("both", "merged.profdata", "trunc.profdata")


@pytest.fixture
def stand_in(tmp_path, monkeypatch):
    tools = tmp_path / "llvm"
    tools.mkdir()
    fake = tmp_path / "stand_in.py"
    fake.write_text(STAND_IN % {"prefix": PREFIX, "suffix": SUFFIX,
                                "crate": CRATE, "rust": RUST})
    llvm_cov = tools / "llvm-cov"
    llvm_cov.write_text('#!/bin/sh\nexec "%s" "%s" "$@"\n'
                        % (sys.executable, fake))
    llvm_cov.chmod(0o755)
    monkeypatch.setenv("FAKE_COV_FUNCTIONS", "{}")
    return StandIn(tools)


def _table(not_executed):
    """The functions of the table as a profile; `not_executed(i)` says
    of the i-th entry that the profile does not show it executed."""
    return [[source, name, 0 if not_executed(index) else 1]
            for index, (source, name, _part)
            in enumerate(cov_control.MUST_EXECUTE)]


COMPLETE = _table(lambda i: False)
TRUNCATED = _table(lambda i: i % 2 == 0)


def test_a_profile_that_executed_the_whole_table_passes(stand_in):
    assert stand_in.profile(COMPLETE) == 0


def test_a_profile_that_lost_half_the_workload_is_red(stand_in):
    assert stand_in.profile(TRUNCATED) == 1


def test_one_function_of_the_table_not_executed_is_enough(stand_in):
    assert stand_in.profile(_table(lambda i: i == len(COMPLETE) - 1)) == 1


def test_the_end_of_a_measurement_passes_when_the_workload_is_whole(stand_in):
    assert stand_in.both(COMPLETE, TRUNCATED) == 0


def test_the_end_of_a_measurement_is_red_when_the_workload_is_not(stand_in):
    assert stand_in.both(TRUNCATED, TRUNCATED) == 1


def test_a_control_that_passes_on_a_truncated_profile_has_no_teeth(stand_in, capsys):
    assert stand_in.both(COMPLETE, COMPLETE) == 1
    assert "CONTROL HAS NO TEETH" in capsys.readouterr().out


def test_a_truncated_profile_that_cannot_be_read_proves_nothing(stand_in):
    assert stand_in.both(COMPLETE, "unreadable") == 2


def test_a_profile_that_cannot_be_read_is_red(stand_in):
    assert stand_in.profile("unreadable") == 2


def test_the_message_names_what_was_not_executed(stand_in, capsys):
    stand_in.profile(_table(lambda i: i == 0))
    lines = capsys.readouterr().out.split("\n")
    source, function, part = cov_control.MUST_EXECUTE[0]
    assert lines[0].startswith("CONTROL FAILED: 1 of")
    assert function in lines[1] and part in lines[1]


def test_a_table_entry_is_only_matched_in_its_own_source(stand_in, capsys):
    """The paths matter: a function of the same name, in the other
    file of the oracle, is another function."""
    entry = next(e for e in cov_control.MUST_EXECUTE if e[0] == cov_control.CONV)
    other = cov_control.FE
    assert entry[1] not in _fn_names(other)
    assert stand_in.profile([[other, entry[1], 1]]) == 1
    listed = [line for line in capsys.readouterr().out.split("\n")
              if entry[1] in line]
    assert listed == ["    silu-conv.rs: " + entry[1] + "  (reached by " + entry[2] + ")"]


def _fn_names(source):
    with open(os.path.join(RUST, source)) as h:
        return re.findall(r"\bfn\s+([A-Za-z_][A-Za-z0-9_]*)", h.read())


def test_every_function_of_the_table_names_one_fn_of_its_source():
    for source, function, _part in cov_control.MUST_EXECUTE:
        names = _fn_names(source)
        assert names.count(function) == 1, (source, function)


def test_no_other_fn_of_the_source_matches_a_table_entry():
    """Names are matched in the mangled symbols as <length><name>; a
    second function whose mangled name contains that of a table entry
    would let the entry pass on its execution alone."""
    for source in CRATE:
        names = set(_fn_names(source))
        for entry_source, function, _part in cov_control.MUST_EXECUTE:
            if entry_source != source:
                continue
            pattern = re.compile(r"(?<!\d)" + str(len(function)) + function)
            hits = [other for other in names
                    if pattern.search(str(len(other)) + other)]
            assert hits == [function], (source, function, hits)


def _listed_tests():
    with open(SCRIPT) as h:
        script = h.read()
    block = re.search(r'^ORACLE_TESTS="\n(.*?)^"$', script, re.S | re.M)
    assert block, "ORACLE_TESTS not found in tools/rust_coverage.sh"
    return [line for line in block.group(1).split("\n") if line.strip()]


def test_every_listed_test_file_exists():
    listed = _listed_tests()
    # a file known to run the oracle stays listed
    assert "tests/test_deep_nesting.py" in listed
    for name in listed:
        assert os.path.isfile(os.path.join(REPO, name)), name


def test_the_table_names_parts_of_the_workload():
    parts = set(_listed_tests()) | {"harness ir fe rustfe",
                                    "harness ll conv rustconv"}
    for _source, _function, part in cov_control.MUST_EXECUTE:
        assert part in parts, part


def test_the_script_parses():
    assert subprocess.run(["sh", "-n", SCRIPT], capture_output=True).returncode == 0


def _code_lines():
    with open(SCRIPT) as h:
        return [line.rstrip("\n") for line in h
            if line.strip() and not line.startswith("#")]


def test_the_exit_status_of_a_measurement_includes_the_control():
    lines = _code_lines()
    assert lines[-2] == "control_of_the_run || bad=1"
    assert lines[-1] == '[ "$red" -eq 0 ] && [ "${bad:-0}" -eq 0 ]'


CONTROL_FUNCTION = re.compile(r"^control_of_the_run\(\) \{\n(.*?)^\}",
                              re.S | re.M)


def test_the_control_ends_the_measurement_with_both_profiles(tmp_path):
    """`control_of_the_run` is the shell's part of the control: it
    merges the last parts into a truncated profile, hands that and the
    merged profile to the control, and its exit status is the control's.
    Run here with stand-ins for $PY and llvm-profdata."""
    match = CONTROL_FUNCTION.search(open(SCRIPT).read())
    assert match, "control_of_the_run not found in tools/rust_coverage.sh"
    calls = tmp_path / "calls.log"
    fake_py = tmp_path / "python"
    fake_py.write_text('#!/bin/sh\necho "python $*" >> "%s"\n'
                       'echo "words of the control"\nexit "${FAKE_CONTROL_RC:-0}"\n'
                       % calls)
    fake_profdata = tmp_path / "llvm-profdata"
    fake_profdata.write_text(
        '#!/bin/sh\necho "profdata $*" >> "%s"\n'
        'while [ "$1" != "-o" ]; do shift; done\necho part > "$2"\n' % calls)
    for fake in (fake_py, fake_profdata):
        fake.chmod(0o755)
    work = tmp_path / "work"
    (work / "parts").mkdir(parents=True)
    for name in "abcdefgh":
        (work / "parts" / (name + ".profdata")).write_text("x")
    summary = tmp_path / "summary.txt"
    summary.write_text("")
    script = match.group(0) + (
        '\nW="$1"\nPY="$2"\nLLVM_BIN="$3"\nSUMMARY="$4"\ncontrol_of_the_run\n')

    def run(code):
        calls.write_text("")
        proc = subprocess.run(
            ["sh", "-c", script, "sh", str(work), str(fake_py), str(tmp_path),
             str(summary)], env=dict(os.environ, FAKE_CONTROL_RC=str(code)),
            capture_output=True, text=True)
        return proc.returncode, calls.read_text(), summary.read_text()

    code, log, lines = run(0)
    assert code == 0
    assert log.splitlines() == [
        "profdata merge -sparse -o %s/truncated.profdata %s" % (
            work, " ".join("%s/parts/%s.profdata" % (work, name)
                           for name in "cdefgh")),
        "python tools/cov_control.py both %s/cov.profdata %s/truncated.profdata "
        "--llvm-bin %s --fe %s/inst/silu-fe --conv %s/inst/silu-conv"
        % (work, work, tmp_path, work, work),
    ]
    assert "words of the control" in lines

    code, _log, _lines = run(1)
    assert code == 1


def test_cases_without_a_measurement_is_not_a_pass(tmp_path):
    """`--cases` has nothing to check under an empty directory; it
    says so and exits non-zero instead of reporting a pass."""
    if subprocess.run(["sh", SCRIPT, "--missing"], capture_output=True).returncode:
        pytest.skip("cargo / rustc / llvm-tools are not installed")
    env = dict(os.environ, SILU_RUST_COV_DIR=str(tmp_path / "none"))
    run = subprocess.run(["sh", SCRIPT, "--cases"], env=env,
                         capture_output=True, text=True)
    assert run.returncode == 2
    assert "needs a measurement" in run.stderr
