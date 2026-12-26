"""Tests that the review manuals of the knowledge base give current commands and settings."""

from __future__ import annotations

import re

import pytest

from devops_cli.ai.kb import get_knowledge_base_dir

TOOLS = "it_domains/tools"


@pytest.mark.parametrize(
    ("manual", "named", "absent"),
    [
        pytest.param(
            f"{TOOLS}/kustomize.md",
            ["\nlabels:\n", "`commonLabels` is deprecated", "`labels`"],
            [],
            id="kustomize-labels",
        ),
        pytest.param(
            f"{TOOLS}/helm.md",
            ["  --rollback-on-failure \\\n", "`--rollback-on-failure`", "| kube-linter lint -"],
            [],
            id="helm-rollback-and-kube-linter",
        ),
        pytest.param(
            f"{TOOLS}/kubelinter_polaris_pluto.md",
            ["\npluto detect-helm\n", "`-n <namespace>` limits the scan to one namespace"],
            [],
            id="pluto-detect-helm",
        ),
        pytest.param(
            f"{TOOLS}/opentofu_terraform.md",
            ["`use_lockfile = true`", "DynamoDB (`dynamodb_table`) still works"],
            ["S3 + DynamoDB"],
            id="opentofu-s3-state-lock",
        ),
        pytest.param(
            f"{TOOLS}/bandit.md",
            ["| **B301** | `pickle` |", "| **B302** | `marshal` |", "| **B303** | Weak hash |"],
            ["B301-B303"],
            id="bandit-rule-names",
        ),
        pytest.param(
            f"{TOOLS}/ruff_mypy_pytest.md",
            ["`[tool.ruff]`", "`[tool.ruff.lint]`", "`[tool.pytest.ini_options]`"],
            ["py314", "py315", "-n auto", "-n logical", "--dist loadscope", "--dist worksteal"],
            id="ruff-mypy-pytest-settings",
        ),
        pytest.param(
            f"{TOOLS}/uv.md",
            ["`requires-python` in `pyproject.toml`"],
            [">=3.14", ">=3.15"],
            id="uv-python-version",
        ),
        pytest.param(
            "devops_cli/libraries/pydantic.md",
            ["converts types by default", "`strict=True`"],
            ["trictly validates"],
            id="pydantic-strict-mode",
        ),
        pytest.param(
            "devops_cli/libraries/ruff_mypy_pytest.md",
            ["`[tool.ruff.lint]` in `pyproject.toml`", "`fail_under` in `pyproject.toml`"],
            ["Ruff selects", r"\ge 90\%"],
            id="ruff-mypy-pytest-library-settings",
        ),
        pytest.param(
            "it_domains/topics/modern_python_runtime_and_ecosystem.md",
            ["`requires-python` in `pyproject.toml`", "`[tool.ruff]` in `pyproject.toml`"],
            ["Python `>=3.14`", "100 character"],
            id="modern-python-settings",
        ),
    ],
)
def test_manual_gives_the_current_form(manual: str, named: list[str], absent: list[str]) -> None:
    """A manual names each current form, and holds none of the old forms or copied settings."""
    text = (get_knowledge_base_dir() / manual).read_text("utf-8")

    missing = [form for form in named if form not in text]
    old = [form for form in absent if form in text]
    assert (missing, old) == ([], [])


@pytest.mark.parametrize(
    "command",
    [
        pytest.param(r"^commonLabels:", id="kustomize-common-labels"),
        pytest.param(r"helm upgrade(?:[^`\n]|\\\n)*--atomic", id="helm-atomic"),
        pytest.param(r"\bkubelinter lint", id="kubelinter-program"),
        pytest.param(r"detect-helm -A", id="pluto-all-namespaces"),
    ],
)
def test_no_manual_gives_an_old_command(command: str) -> None:
    """No manual of the knowledge base gives a command or a field that its tool dropped."""
    root = get_knowledge_base_dir()

    hits = [
        f"{path.relative_to(root)}:{text.count('\n', 0, match.start()) + 1}"
        for path in sorted(root.rglob("*.md"))
        for text in [path.read_text("utf-8")]
        for match in re.finditer(command, text, re.MULTILINE)
    ]
    assert hits == []
