"""Tests that environment Secret rows are removed from code (#6685)."""

from __future__ import annotations

import re

import pytest

from tests.support.paths import REPO_ROOT

_CLUSTER_SECRETS = "src/devops_cli/k8s/cluster_secrets.py"


def test_no_moved_stack_rows_remain() -> None:
    """The module cluster_secrets.py MUST contain no environment Secret rows after the change."""
    moved = re.compile(r'stack=(BASE_STACK|"(chat|gitea|infra)")')
    sources = [
        path
        for path in (REPO_ROOT / "src").rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    ]
    rows = [
        f"{path.relative_to(REPO_ROOT)}:{number}:{line}"
        for path in sources
        for number, line in enumerate(
            path.read_text(encoding="utf-8", errors="replace").splitlines(), start=1
        )
        if moved.search(line)
    ]
    assert REPO_ROOT / _CLUSTER_SECRETS in sources
    assert rows == [], "Found moved stack rows in src/"


# Counts rows of a source file, which mutmut writes one time for each mutant in mutants/.
@pytest.mark.mutation_skip
def test_only_product_valkey_rows_remain() -> None:
    """The only Valkey rows in cluster_secrets.py are the rows of the product: valkey-devops-auth
    of namespace llm and valkey-roadmap-auth of the product base (#7294, #8999)."""
    text = (REPO_ROOT / _CLUSTER_SECRETS).read_text(encoding="utf-8")
    lines = [line for line in text.splitlines() if 'name="valkey-' in line]
    assert len(lines) == 2, f"Expected 2 valkey rows, got: {lines}"
    assert any('name="valkey-devops-auth"' in line for line in lines)
    assert any('name="valkey-roadmap-auth"' in line for line in lines)
