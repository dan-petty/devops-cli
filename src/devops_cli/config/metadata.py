"""Project metadata loader from pyproject.toml and standard packaging sources."""

from __future__ import annotations

import functools
import importlib.metadata
import logging
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ProjectMetadata:
    """Consolidated project metadata sourced from pyproject.toml or package distribution.

    A plain record: a start reads the version, so it loads no pydantic (#3550).
    """

    name: str
    version: str
    description: str
    requires_python: str


_DEFAULT_METADATA = ProjectMetadata(
    name="devops-cli",
    version="0.0.0",
    description="DevOps CLI for managing repos, SSH keys, Kubernetes, and more",
    requires_python="",
)


def _find_pyproject_path() -> Path | None:
    """Locate pyproject.toml by searching upward from the current module."""
    current = Path(__file__).resolve().parent
    for parent in [current, *current.parents]:
        pyproject = parent / "pyproject.toml"
        if pyproject.is_file():
            return pyproject
    return None


def running_python_version() -> str:
    """The `major.minor` of the running interpreter."""
    return f"{sys.version_info.major}.{sys.version_info.minor}"


def _lowest_python_version(requires_python: str) -> str | None:
    """The `major.minor` of the lowest `>=` or `~=` bound of a `requires-python` specifier, or
    None when it holds no such bound."""
    # A start reads the version record, and it needs no `packaging`.
    from packaging.specifiers import InvalidSpecifier, SpecifierSet
    from packaging.version import Version

    try:
        specifiers = SpecifierSet(requires_python)
    except InvalidSpecifier as exc:
        logger.debug("Not a requires-python specifier: %s", exc)
        return None
    bounds = [Version(spec.version) for spec in specifiers if spec.operator in (">=", "~=")]
    if not bounds:
        return None
    lowest = min(bounds)
    return f"{lowest.major}.{lowest.minor}"


def _installed_requires_python() -> str:
    """The `Requires-Python` of the installed devops-cli distribution, empty when it has none."""
    try:
        return importlib.metadata.metadata("devops-cli").get("Requires-Python") or ""
    except importlib.metadata.PackageNotFoundError as exc:
        logger.debug("devops-cli distribution metadata not found: %s", exc)
        return ""


@functools.lru_cache(maxsize=4)
def load_project_metadata(pyproject_path: Path | None = None) -> ProjectMetadata:
    """Load project metadata with pyproject.toml as authoritative source.

    Falls back to standard importlib.metadata distribution info.
    """
    target_path = pyproject_path or _find_pyproject_path()

    if target_path and target_path.is_file() and target_path.suffix == ".toml":
        try:
            with target_path.open("rb") as f:
                data = tomllib.load(f)
            project = data.get("project", {})
            name = str(project.get("name") or _DEFAULT_METADATA.name)
            version = str(project.get("version") or _DEFAULT_METADATA.version)
            description = str(project.get("description") or _DEFAULT_METADATA.description)
            requires_python = str(project.get("requires-python") or "")

            return ProjectMetadata(
                name=name,
                version=version,
                description=description,
                requires_python=requires_python,
            )
        except Exception as exc:
            logger.debug("Failed to parse project metadata from %s: %s", target_path, exc)

    # Fallback to standard packaging distribution metadata
    try:
        dist_meta = importlib.metadata.metadata("devops-cli")
        name = dist_meta.get("Name") or _DEFAULT_METADATA.name
        version = importlib.metadata.version("devops-cli")
        description = dist_meta.get("Summary") or _DEFAULT_METADATA.description
        requires_python = dist_meta.get("Requires-Python") or ""

        return ProjectMetadata(
            name=name,
            version=version,
            description=description,
            requires_python=requires_python,
        )
    except importlib.metadata.PackageNotFoundError as exc:
        logger.debug("devops-cli distribution metadata not found: %s", exc)

    return _DEFAULT_METADATA


def get_version(pyproject_path: Path | None = None) -> str:
    """Return project version."""
    return load_project_metadata(pyproject_path).version


def get_project_python_version(pyproject_path: Path | None = None) -> str:
    """The Python `major.minor` of a project: the lowest version that the `requires-python` of
    the project at `pyproject_path` allows, else that of the installed devops-cli, else the
    running interpreter's."""
    return (
        _lowest_python_version(load_project_metadata(pyproject_path).requires_python)
        or _lowest_python_version(_installed_requires_python())
        or running_python_version()
    )


def get_project_python_target(pyproject_path: Path | None = None) -> str:
    """`get_project_python_version` as a Ruff target version, `py<major><minor>`."""
    return f"py{get_project_python_version(pyproject_path).replace('.', '')}"


def reset_project_metadata_cache() -> None:
    """Clear the cached project metadata."""
    load_project_metadata.cache_clear()
