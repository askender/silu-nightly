"""The wheel installs one top-level name: `silu`.

Until 2026-12-26 the wheel installed `tools` and `selfhost` as
top-level packages beside `silu`, so `import tools` picked up the build
scripts from every program in an environment pysilu was installed in
(the development checkout's editable install did the same). The wheel
now keeps them at silu/_tools and silu/_selfhost, and `silu bootstrap`
finds its inputs there: tools/selfhost_build.py tells the installed
layout from a source checkout by the name of its own directory.

The wheel is built here from a scratch copy of what the package is made
of (a build in the checkout would write build/ into it) and extracted
the way pip lays a pure-Python wheel out - a directory on PYTHONPATH.
"""

import os
import shutil
import subprocess
import sys
import zipfile

import pytest

from tests import REPO

PY = sys.executable
_SOURCES = ("silu", "tools", "selfhost")
_ROOT_FILES = ("pyproject.toml", "setup.py", "README.md", "LICENSE")
# what `silu bootstrap` reads besides the package's own modules
# (tools/bootstrap.py: _TOOL_FILES, _WRAPPERS, _SELFHOST_SOURCES)
_INSIDE = (
    "silu/_tools/__init__.py",
    "silu/_tools/bootstrap.py",
    "silu/_tools/selfhost_build.py",
    "silu/_tools/flatten_codegen.py",
    "silu/_tools/flatten_si_tail.si",
    "silu/_tools/siluc_main.c",
    "silu/_selfhost/silu_fe_main.si",
    "silu/_selfhost/silu_conv_main.si",
    "silu/_selfhost/siluc.si",
    "silu/_selfhost/silu_fe.si",
    "silu/_selfhost/llvmlite.si",
)


def _build_wheel(tmp_path):
    """(the wheel's member names, the directory it is extracted to)."""
    src = tmp_path / "src"
    src.mkdir()
    for name in _SOURCES:
        shutil.copytree(os.path.join(REPO, name), os.path.join(src, name),
                        ignore=shutil.ignore_patterns("__pycache__"))
    for name in _ROOT_FILES:
        shutil.copyfile(os.path.join(REPO, name), os.path.join(src, name))
    out = tmp_path / "out"
    out.mkdir()
    built = subprocess.run(
        [PY, "-c",
         "import setuptools.build_meta as b, sys; "
         "print(b.build_wheel(sys.argv[1]))", str(out)],
        cwd=src, capture_output=True, text=True,
    )
    assert built.returncode == 0, built.stderr[-3000:]
    site = tmp_path / "site-packages"
    with zipfile.ZipFile(out / built.stdout.strip().splitlines()[-1]) as z:
        names = z.namelist()
        z.extractall(site)
    return names, site


@pytest.fixture(scope="module")
def wheel(tmp_path_factory):
    return _build_wheel(tmp_path_factory.mktemp("wheel"))


def _in_wheel(site, *code, no_site=False):
    """A Python that sees the installed package (and, with `no_site`,
    nothing else: no site-packages, so no editable install of a
    checkout can answer for it)."""
    env = {"PATH": os.environ.get("PATH", ""),
           "HOME": os.environ.get("HOME", ""),
           "PYTHONPATH": str(site)}
    cmd = [PY] + (["-S"] if no_site else []) + ["-c", *code]
    return subprocess.run(cmd, cwd=str(site.parent), env=env,
                          capture_output=True, text=True)


def test_the_wheel_installs_one_top_level_name(wheel):
    names, _ = wheel
    top = {name.split("/")[0] for name in names}
    assert all(t == "silu" or t.endswith(".dist-info") for t in top), top
    missing = [m for m in _INSIDE if m not in names]
    assert not missing, missing
    # every module of the package ships
    checkout = sorted(n for n in os.listdir(os.path.join(REPO, "silu"))
                      if n.endswith(".py"))
    assert [f"silu/{n}" for n in checkout] == sorted(
        n for n in names if n.startswith("silu/") and n.count("/") == 1
        and n.endswith(".py"))


def test_nothing_named_tools_is_importable_from_it(wheel):
    """With the wheel alone on the path, `import tools` and `import
    selfhost` fail, and the package finds its tools inside itself."""
    _, site = wheel
    for name in ("tools", "selfhost"):
        r = _in_wheel(site, f"import {name}", no_site=True)
        assert r.returncode != 0 and f"No module named '{name}'" in r.stderr
    r = _in_wheel(site, "import silu._tools.bootstrap as b; "
                 "print(b.TOOLS_DIR); print(b.SELFHOST_DIR); "
                 "print(b.PACKAGE_DIR)", no_site=True)
    assert r.returncode == 0, r.stderr[-2000:]
    tools_dir, selfhost_dir, package_dir = r.stdout.split("\n")[:3]
    assert tools_dir == os.path.join(str(site), "silu", "_tools")
    assert selfhost_dir == os.path.join(str(site), "silu", "_selfhost")
    assert package_dir == os.path.join(str(site), "silu")


def test_bootstrap_builds_the_toolchain_from_the_installed_package(
        tmp_path, wheel):
    """`silu bootstrap` from the installed wheel, end to end: it reads
    the sources inside the package, writes only under the cache, and the
    compiler it prints compiles and runs a program. Nothing tested the
    installed layout before; the wheel was last built at 1.16.1."""
    _, site = wheel
    cache = tmp_path / "cache"
    env = dict(os.environ, XDG_CACHE_HOME=str(cache), PYTHONPATH=str(site))
    r = subprocess.run([PY, "-m", "silu", "bootstrap"], cwd=str(tmp_path),
                       env=env, capture_output=True, text=True, timeout=900)
    assert r.returncode == 0, r.stderr[-3000:] + r.stdout[-1000:]
    # the line "  /cache/.../siluc   # file-in binary-out, zero Python ..."
    siluc = next(line.split()[0] for line in r.stdout.splitlines()
                 if line.split() and line.split()[0].endswith("/siluc"))
    assert siluc.startswith(str(cache)) and os.path.isfile(siluc)

    hello = os.path.join(REPO, "examples", "hello.si")
    binary = tmp_path / "hello"
    built = subprocess.run([siluc, hello, "-o", str(binary)],
                           capture_output=True, text=True, timeout=300)
    assert built.returncode == 0, built.stderr[-2000:]
    ran = subprocess.run([str(binary)], capture_output=True, text=True,
                         timeout=60)
    expected = subprocess.run([PY, hello], capture_output=True, text=True,
                              timeout=60)
    assert (ran.returncode, ran.stdout) == (0, expected.stdout)
