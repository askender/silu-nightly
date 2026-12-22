"""The self-hosted binaries are a function of their sources.

rattle's bootstrap ends with two builds that must match byte for byte.
Silu's own fixed point is one level up - the converter's `.ll`
(tests/test_selfhost_fixed_point.py) - and below it is clang, which
this file holds to the same bar: linking one source twice gives the
same executable.

It did not. `tools/selfhost_build.py` linked to `<name>.tmp<pid>` and
renamed; macOS signs an executable as it links it, taking the output's
basename for the signature's identifier, and the LC_UUID follows. Two
builds of one source therefore differed in 51 bytes and in nothing
else (2026-12-22). The link output now keeps its final name.

On Linux the executable carries nothing that depends on its file name,
so this held there either way; the macOS build was the one that was
not reproducible.
"""

import hashlib
import os
import sys

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))

import selfhost_build as sb  # noqa: E402


def _sha256(path):
    with open(path, "rb") as h:
        return hashlib.sha256(h.read()).hexdigest()


def _built_twice(out_name, build):
    """`build(path)` makes an executable; it is run twice, under the
    same file name in two directories, and the two sha256 are returned."""
    digests = []
    for room in ("first", "second"):
        out = os.path.join(os.path.dirname(out_name), room,
                           os.path.basename(out_name))
        os.makedirs(os.path.dirname(out), exist_ok=True)
        build(out)
        digests.append(_sha256(out))
    return digests


def test_the_front_end_builds_to_the_same_bytes_twice(tmp_path):
    first, second = _built_twice(
        os.path.join(str(tmp_path), "silu_fe"),
        lambda out: sb._build(sb.FE_MAIN, out, "silu_fe"))
    assert first == second


def test_the_driver_builds_to_the_same_bytes_twice(tmp_path):
    def build(out):
        sb._land(out, lambda tmp: sb.subprocess.run(
            ["clang", "-O2", sb.DRIVER_SRC, "-o", tmp],
            check=True, capture_output=True, cwd=sb.REPO))
    first, second = _built_twice(os.path.join(str(tmp_path), "siluc"), build)
    assert first == second


def test_a_failed_build_leaves_the_target_alone(tmp_path):
    """The staging directory is what a failed link writes to; the
    executable already in place stays, and nothing half lands."""
    out = os.path.join(str(tmp_path), "siluc")
    with open(out, "wb") as h:
        h.write(b"the build before")
    before = _sha256(out)

    def fails(tmp):
        raise RuntimeError("the link failed")
    with pytest.raises(RuntimeError):
        sb._land(out, fails)
    assert _sha256(out) == before
    assert os.path.isdir(out + ".tmp")     # kept: the next build reuses it
