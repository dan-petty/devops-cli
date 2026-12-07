"""Unit tests for centralized project metadata loader."""

from __future__ import annotations

import importlib.metadata
import os
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

import pytest

from devops_cli import __version__
from devops_cli.config.defaults import default_python_image
from devops_cli.config.metadata import (
    ProjectMetadata,
    _default_metadata,
    get_project_python_version,
    get_python_floor,
    get_version,
    load_project_metadata,
    python_minor_of,
)
from tests.support.paths import REPO_ROOT

# A start reads the version, which `devops_cli.main` imports when it loads. The record is built
# without pydantic, so the probe finds no pydantic module (#3550).
_VERSION_START_PROBE = """\
import sys

import devops_cli.main

print(f"pydantic={'pydantic' in sys.modules}")
"""
_CHILD_TIMEOUT_SECONDS = 180


class _Interpreter(NamedTuple):
    """A stand-in for `sys.version_info`, which Python builds only for itself."""

    major: int
    minor: int
    micro: int


_VERSION_3_13 = _Interpreter(3, 13, 0)


def test_load_project_metadata_authoritative() -> None:
    """Project metadata must match pyproject.toml as authoritative source."""
    meta = load_project_metadata()
    assert isinstance(meta, ProjectMetadata)
    assert meta.name == "devops-cli"
    assert meta.version == __version__
    assert "DevOps CLI" in meta.description


def test_metadata_helper_functions() -> None:
    """Helper functions must return expected values directly."""
    assert get_version() == __version__
    assert __version__.count(".") == 2
    assert get_project_python_version() == load_project_metadata().python_version


def test_load_custom_pyproject(tmp_path: Path) -> None:
    """load_project_metadata must parse custom pyproject.toml paths properly."""
    custom_toml = tmp_path / "pyproject.toml"
    custom_toml.write_text(
        """[project]
name = "custom-tool"
version = "1.2.3"
description = "Custom Tool Description"
requires-python = ">=3.13"
""",
        encoding="utf-8",
    )

    meta = load_project_metadata(custom_toml)
    assert meta.name == "custom-tool"
    assert meta.version == "1.2.3"
    assert meta.description == "Custom Tool Description"
    assert meta.python_version == "3.13"
    assert meta.requires_python == ">=3.13"


@pytest.mark.parametrize(
    ("specifier", "minor"),
    [
        (">=3.13", "3.13"),
        ("~=3.13", "3.13"),
        ("<4,>=3.13", "3.13"),
        (">=3.13.1", "3.13"),
        (">=3.14.0", "3.14"),
        ("==3.13.*", "3.13"),
        ("3.14", "3.14"),
        ("", None),
        ("<4", None),
        ("not a specifier", None),
    ],
)
def test_the_python_minor_of_a_requires_python_specifier(specifier: str, minor: str | None) -> None:
    """The minor is the major and minor of the lowest bound, and a text with no lower bound names
    none (#6410)."""
    assert python_minor_of(specifier) == minor


def _project_file(tmp_path: Path, requires: str) -> Path:
    path = tmp_path / "pyproject.toml"
    path.write_text(f'[project]\nname = "demo"\nrequires-python = "{requires}"\n', encoding="utf-8")
    return path


@pytest.mark.parametrize("requires", [">=3.13", "~=3.13", "<4,>=3.13", ">=3.13.1"])
def test_a_reviewed_project_gives_its_python_minor(tmp_path: Path, requires: str) -> None:
    """The requires-python of the reviewed project comes first (#6410)."""
    project = _project_file(tmp_path, requires)

    assert (get_project_python_version(project), get_python_floor(project)) == ("3.13", "py313")


def test_a_project_with_no_usable_value_gives_the_distribution_minor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With no usable project value, the Requires-Python of the installed distribution gives the
    minor (#6410)."""
    project = _project_file(tmp_path, "<4")
    monkeypatch.setattr(
        importlib.metadata,
        "metadata",
        lambda name: {"Name": "devops-cli", "Requires-Python": ">=3.13"},
    )
    monkeypatch.setattr(importlib.metadata, "version", lambda name: "1.0.0")

    assert get_project_python_version(project) == "3.13"


def test_with_no_project_and_no_distribution_the_interpreter_gives_the_minor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The interpreter is read at call time, so a patched version shows (#6410)."""
    corrupt = tmp_path / "pyproject.toml"
    corrupt.write_text("invalid [ [ [ toml syntax", encoding="utf-8")

    def no_distribution(name: str) -> None:
        raise importlib.metadata.PackageNotFoundError(name)

    monkeypatch.setattr(importlib.metadata, "metadata", no_distribution)
    monkeypatch.setattr(sys, "version_info", _VERSION_3_13)

    assert (get_project_python_version(corrupt), get_python_floor(corrupt)) == ("3.13", "py313")


def test_the_default_image_follows_the_interpreter(monkeypatch: pytest.MonkeyPatch) -> None:
    """One function gives `python:<major>.<minor>-slim` from the interpreter (#6410)."""
    monkeypatch.setattr(sys, "version_info", _VERSION_3_13)

    assert default_python_image() == "python:3.13-slim"


def test_metadata_fallback_to_dist(tmp_path: Path) -> None:
    """Verify metadata falls back to importlib.metadata when pyproject.toml is invalid."""
    corrupt_toml = tmp_path / "pyproject.toml"
    corrupt_toml.write_text("invalid [ [ [ toml syntax", encoding="utf-8")

    meta = load_project_metadata(corrupt_toml)
    assert meta.name == "devops-cli"
    assert meta.version != ""


def test_metadata_fallback_to_defaults(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify metadata falls back to default constant when both toml and dist fail."""
    corrupt_toml = tmp_path / "pyproject.toml"
    corrupt_toml.write_text("invalid [ [ [ toml syntax", encoding="utf-8")

    def mock_metadata(name: str) -> None:
        raise importlib.metadata.PackageNotFoundError("devops-cli")

    monkeypatch.setattr(importlib.metadata, "metadata", mock_metadata)

    meta = load_project_metadata(corrupt_toml)
    assert meta == _default_metadata()


def test_metadata_rejects_non_toml_paths(tmp_path: Path) -> None:
    """Verify metadata loader rejects non-.toml files and safely falls back."""
    non_toml_file = tmp_path / "passwd.txt"
    non_toml_file.write_text("root:x:0:0:root:/root:/bin/bash\n", encoding="utf-8")

    meta = load_project_metadata(non_toml_file)
    assert meta.name == "devops-cli"


def test_metadata_rejects_directory_path(tmp_path: Path) -> None:
    """Verify metadata loader rejects directory paths."""
    meta = load_project_metadata(tmp_path)
    assert meta.name == "devops-cli"


@pytest.mark.live("python")
def test_a_start_that_reads_the_version_loads_no_pydantic() -> None:
    """A start reads the version record without pydantic: the record is a dataclass (#3550)."""
    child = subprocess.run(
        [sys.executable, "-P", "-c", _VERSION_START_PROBE],
        cwd=REPO_ROOT,
        env={**os.environ, "PYTHONPATH": str(REPO_ROOT / "src")},
        capture_output=True,
        text=True,
        timeout=_CHILD_TIMEOUT_SECONDS,
        check=False,
    )

    assert child.returncode == 0, child.stderr
    assert child.stdout.strip() == "pydantic=False"
