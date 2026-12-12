import os
import re

from setuptools import setup, find_packages


def package_version():
    """The one source of the version: silu/__init__.py (pyproject.toml
    reads the same attribute through [tool.setuptools.dynamic])."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "silu", "__init__.py")
    with open(path, encoding="utf-8") as handle:
        match = re.search(r'^__version__ = "([^"]+)"', handle.read(), re.M)
    if match is None:
        raise RuntimeError("silu/__init__.py has no __version__ literal")
    return match.group(1)


setup(
    name="silu",
    version=package_version(),
    packages=find_packages(),
    entry_points={
        "console_scripts": [
            "silu=silu.__main__:main",
        ],
    },
    install_requires=[
        # Add any dependencies here
    ],
    author="askender",
    author_email="askender43@gmail.com",
    description="A simple AI programming language",
    long_description=open("README.md", "r", encoding="utf-8").read(),
    long_description_content_type="text/markdown",
    url="https://github.com/askender/silu-lang",
    classifiers=[
        "Programming Language :: Python :: 3",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
    ],
    python_requires=">=3.6",
)
