"""Unit tests for centralized project metadata loader."""

from __future__ import annotations

import importlib.metadata
import os
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from devops_cli import __version__
from devops_cli.config.metadata import (
    _DEFAULT_METADATA,
    ProjectMetadata,
    get_project_python_target,
    get_project_python_version,
    get_version,
    load_project_metadata,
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
    assert re.fullmatch(r"3\.\d+", get_project_python_version())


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
    assert meta.requires_python == ">=3.13"
    assert (get_project_python_version(custom_toml), get_project_python_target(custom_toml)) == (
        "3.13",
        "py313",
    )


@pytest.mark.parametrize(
    ("requires_python", "version"),
    [(">=3.13.2", "3.13"), ("~=3.12", "3.12"), ("<4,>=3.11,>=3.12", "3.11")],
)
def test_the_python_version_is_the_lowest_bound_of_the_project(
    tmp_path: Path, requires_python: str, version: str
) -> None:
    project = tmp_path / "pyproject.toml"
    project.write_text(f'[project]\nrequires-python = "{requires_python}"\n', encoding="utf-8")

    assert get_project_python_version(project) == version


def _no_distribution(name: str) -> None:
    raise importlib.metadata.PackageNotFoundError(name)


@pytest.mark.parametrize("project_text", ["invalid [ [ [ toml syntax", "[project]\n", "x = 1\n"])
def test_a_project_with_no_floor_takes_that_of_the_installed_distribution(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, project_text: str
) -> None:
    project = tmp_path / "pyproject.toml"
    project.write_text(project_text, encoding="utf-8")
    monkeypatch.setattr(importlib.metadata, "metadata", lambda name: {"Requires-Python": ">=3.13"})

    assert get_project_python_version(project) == "3.13"


@pytest.mark.parametrize("requires_python", ["", "==3.15.*", "not a specifier"])
def test_with_no_floor_anywhere_the_python_version_is_that_of_the_interpreter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, requires_python: str
) -> None:
    project = tmp_path / "pyproject.toml"
    project.write_text(f'[project]\nrequires-python = "{requires_python}"\n', encoding="utf-8")
    monkeypatch.setattr(importlib.metadata, "metadata", _no_distribution)
    monkeypatch.setattr(sys, "version_info", SimpleNamespace(major=3, minor=13))

    assert get_project_python_version(project) == "3.13"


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
    assert meta == _DEFAULT_METADATA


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
