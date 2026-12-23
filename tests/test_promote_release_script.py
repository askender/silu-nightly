"""tools/promote_release.sh publishes a release run's archives under a
tag. Before it downloads anything it must know two things about the
run: that it is the successful release run of that tag's NAME, and that
it built the commit the tag points at NOW - a tag moved after a green
run would otherwise publish the old commit's binaries under the new
name (the second check is new, 2026-12-24).

`gh` is a stand-in here: it answers the two queries from files and
refuses every other command, so a test can neither download nor
publish anything. Getting as far as the download (the stand-in's
refusal names it) is how a test says "the checks passed".
"""

import os
import subprocess

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(REPO, "tools", "promote_release.sh")

GH = """#!/bin/sh
case "$*" in
  *"--json name,status,conclusion,headBranch"*) cat "$SCRATCH/run.txt" ;;
  *"--json headSha"*) cat "$SCRATCH/sha.txt" ;;
  *) echo "stand-in gh: refusing: $*" >&2; exit 99 ;;
esac
"""


def _scratch(tmp_path, run):
    """A stand-in gh answering `run`, in a scratch repository whose tag
    v9.9.9 sits one commit behind HEAD. Returns both commits."""
    (tmp_path / "gh").write_text(GH)
    (tmp_path / "gh").chmod(0o755)
    (tmp_path / "run.txt").write_text(run)
    git = ["git", "-C", str(tmp_path)]
    ident = ["-c", "user.name=t", "-c", "user.email=t@t"]
    subprocess.run(git + ["init", "-q"], check=True)
    for message in ("a", "b"):
        subprocess.run(git + ident + ["commit", "-q", "--allow-empty",
                                      "-m", message], check=True)
    subprocess.run(git + ["tag", "v9.9.9", "HEAD~1"], check=True)

    def rev(spec):
        return subprocess.run(git + ["rev-parse", spec], capture_output=True,
                              text=True, check=True).stdout.strip()

    return rev("HEAD"), rev("v9.9.9^{commit}")


def _promote(tmp_path, tag):
    env = dict(os.environ,
               PATH=str(tmp_path) + os.pathsep + os.environ["PATH"],
               SCRATCH=str(tmp_path))
    return subprocess.run([SCRIPT, tag, "424242"], cwd=tmp_path, env=env,
                          capture_output=True, text=True, timeout=60)


def test_a_run_of_the_tag_name_that_built_another_commit_is_refused(tmp_path):
    built, tagged = _scratch(tmp_path, "release completed success v9.9.9\n")
    (tmp_path / "sha.txt").write_text(built + "\n")
    r = _promote(tmp_path, "v9.9.9")
    assert r.returncode == 1, (r.stdout, r.stderr)
    assert r.stdout == (
        f"run 424242 built {built}, but tag v9.9.9 points at {tagged}\n"), r.stdout
    assert r.stderr == "", r.stderr        # nothing else was asked of gh


def test_a_run_that_built_the_tag_s_commit_gets_to_the_download(tmp_path):
    _, tagged = _scratch(tmp_path, "release completed success v9.9.9\n")
    (tmp_path / "sha.txt").write_text(tagged + "\n")
    r = _promote(tmp_path, "v9.9.9")
    assert r.returncode == 99, (r.stdout, r.stderr)
    assert "stand-in gh: refusing: run download 424242" in r.stderr, r.stderr


def test_the_run_of_another_tag_is_refused_before_the_commit_is_looked_at(tmp_path):
    _scratch(tmp_path, "release completed success v1.0.0\n")
    (tmp_path / "sha.txt").write_text("whatever\n")
    r = _promote(tmp_path, "v9.9.9")
    assert r.returncode == 1
    assert r.stdout == (
        "not a successful release run for v9.9.9: release completed success v1.0.0\n"
    ), r.stdout


def test_a_tag_unknown_here_is_refused(tmp_path):
    _scratch(tmp_path, "release completed success v8.8.8\n")
    (tmp_path / "sha.txt").write_text("0" * 40 + "\n")
    r = _promote(tmp_path, "v8.8.8")
    assert r.returncode == 1
    assert r.stdout == "tag v8.8.8 is not in this repository\n", r.stdout
