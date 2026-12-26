"""Tests that a tool manual names the file that holds a setting and copies no value of it."""

from __future__ import annotations

import re

import pytest

from devops_cli.ai.kb import get_knowledge_base_dir

PYTHON_VERSION = r"3\.\d{2}\b"


@pytest.mark.parametrize(
    ("manual", "source", "copied"),
    [
        pytest.param(
            "docker.md",
            "`.python-version` names the Python version",
            PYTHON_VERSION,
            id="docker-python",
        ),
        pytest.param(
            "docker.md",
            "give each external base image a version tag and a digest. Do not use the tag `latest`",
            r"FROM \S+:latest",
            id="docker-base-image",
        ),
        pytest.param(
            "ruff_mypy_pytest.md",
            "(`requires-python` in `pyproject.toml` names the lowest version)",
            PYTHON_VERSION,
            id="ruff-python",
        ),
        pytest.param(
            "bandit.md",
            "the version that `requires-python` in `pyproject.toml` names",
            PYTHON_VERSION,
            id="bandit-python",
        ),
        pytest.param(
            "bandit.md",
            "`bandit -r --ini .bandit` take the targets and the skipped rules from `[bandit]`",
            r"\[tool\.bandit\]",
            id="bandit-settings",
        ),
        pytest.param(
            "actionlint.md",
            "(`requires-python` in `pyproject.toml` names the lowest one)",
            PYTHON_VERSION,
            id="actionlint-python",
        ),
        pytest.param(
            "fastapi_uvicorn.md",
            "`pyproject.toml` pins FastAPI, Uvicorn and Pydantic",
            r"[>=~]=\s*\d",
            id="fastapi-pins",
        ),
    ],
)
def test_a_tool_manual_names_the_source_of_a_setting(manual: str, source: str, copied: str) -> None:
    """The value changes in the source only, so a copy in a manual gets old (#11517)."""
    text = (get_knowledge_base_dir() / "it_domains" / "tools" / manual).read_text("utf-8")

    assert source in text
    assert re.findall(copied, text) == []


def test_the_kustomize_manual_names_the_program_kube_linter() -> None:
    """The program is `kube-linter`; `kubelinter` starts nothing."""
    text = (get_knowledge_base_dir() / "it_domains" / "tools" / "kustomize.md").read_text("utf-8")

    assert "| kube-linter lint -" in text
    assert "kubelinter" not in text
