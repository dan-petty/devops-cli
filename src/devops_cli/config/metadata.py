"""Project metadata loader from pyproject.toml and standard packaging sources."""

from __future__ import annotations

import functools
import importlib.metadata
import logging
import re
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.version import InvalidVersion, Version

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
    python_version: str


# The operators of a `requires-python` specifier that name the lowest version of a project.
_LOWER_BOUND_OPERATORS = frozenset({">=", "~=", "==", "===", ">"})
# A bare version, such as `3.14`, which names no operator.
_BARE_VERSION = re.compile(r"\d+(?:\.\d+)*")


def _interpreter_minor() -> str:
    """The `major.minor` of the running interpreter, read at call time."""
    return f"{sys.version_info.major}.{sys.version_info.minor}"


def python_minor_of(requires_python: str | None) -> str | None:
    """The `major.minor` of the lowest Python that a `requires-python` specifier allows, or None
    when the text names no lower bound (#6410). `>=3.13.1` and `~=3.13` give `3.13`, and
    `<4,>=3.13` gives `3.13`."""
    text = (requires_python or "").strip()
    if not text:
        return None
    if _BARE_VERSION.fullmatch(text):
        text = f"=={text}"
    try:
        specifiers = SpecifierSet(text)
    except InvalidSpecifier:
        return None
    lowest: Version | None = None
    for spec in specifiers:
        if spec.operator not in _LOWER_BOUND_OPERATORS:
            continue
        try:
            version = Version(spec.version.removesuffix(".*"))
        except InvalidVersion:
            continue
        if lowest is None or version < lowest:
            lowest = version
    if lowest is None:
        return None
    return f"{lowest.major}.{lowest.minor}"


def _default_metadata() -> ProjectMetadata:
    """The metadata that a source with no value gives: the running interpreter's minor, read at
    call time, so no source file copies a Python minor (#6410)."""
    minor = _interpreter_minor()
    return ProjectMetadata(
        name="devops-cli",
        version="0.0.0",
        description="DevOps CLI for managing repos, SSH keys, Kubernetes, and more",
        requires_python=f">={minor}",
        python_version=minor,
    )


def _find_pyproject_path() -> Path | None:
    """Locate pyproject.toml by searching upward from the current module."""
    current = Path(__file__).resolve().parent
    for parent in [current, *current.parents]:
        pyproject = parent / "pyproject.toml"
        if pyproject.is_file():
            return pyproject
    return None


def _distribution_minor(default: ProjectMetadata) -> str:
    """The Python minor of the `Requires-Python` of the installed devops-cli distribution, else
    the minor of `default`."""
    try:
        requires = importlib.metadata.metadata("devops-cli").get("Requires-Python")
    except importlib.metadata.PackageNotFoundError:
        return default.python_version
    return python_minor_of(requires) or default.python_version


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
            default = _default_metadata()
            name = str(project.get("name") or default.name)
            version = str(project.get("version") or default.version)
            description = str(project.get("description") or default.description)
            requires_python = str(project.get("requires-python") or default.requires_python)
            python_version = python_minor_of(requires_python) or _distribution_minor(default)

            return ProjectMetadata(
                name=name,
                version=version,
                description=description,
                requires_python=requires_python,
                python_version=python_version,
            )
        except Exception as exc:  # noqa: BLE001
            logger.debug("Failed to parse project metadata from %s: %s", target_path, exc)

    # Fallback to standard packaging distribution metadata
    try:
        default = _default_metadata()
        dist_meta = importlib.metadata.metadata("devops-cli")
        name = dist_meta.get("Name") or default.name
        version = importlib.metadata.version("devops-cli")
        description = dist_meta.get("Summary") or default.description
        requires_python = dist_meta.get("Requires-Python") or default.requires_python
        python_version = python_minor_of(requires_python) or default.python_version

        return ProjectMetadata(
            name=name,
            version=version,
            description=description,
            requires_python=requires_python,
            python_version=python_version,
        )
    except importlib.metadata.PackageNotFoundError as exc:
        logger.debug("devops-cli distribution metadata not found: %s", exc)

    return _default_metadata()


def get_version(pyproject_path: Path | None = None) -> str:
    """Return project version."""
    return load_project_metadata(pyproject_path).version


def get_project_python_version(pyproject_path: Path | None = None) -> str:
    """The Python `major.minor` of the project (#6410): the `requires-python` of its
    `pyproject.toml`, else the `Requires-Python` of the installed devops-cli distribution, else
    the running interpreter, read at call time."""
    return load_project_metadata(pyproject_path).python_version


def get_python_floor(pyproject_path: Path | None = None) -> str:
    """The Ruff `--target-version` of the project, such as `py313` (#6410)."""
    return "py" + get_project_python_version(pyproject_path).replace(".", "")


def reset_project_metadata_cache() -> None:
    """Clear the cached project metadata."""
    load_project_metadata.cache_clear()
