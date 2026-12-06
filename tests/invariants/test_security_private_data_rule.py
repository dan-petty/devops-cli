"""Contract tests for the Private-data guard CI job and SECURITY.md rule 8 (#8549)."""

from __future__ import annotations

import yaml

from tests.support.paths import REPO_ROOT


def test_security_rule_8_names_private_data_guard() -> None:
    """`SECURITY.md` rule 8 names `Private-data guard / Scan` and drops the stale #8041 claim."""
    text = (REPO_ROOT / "SECURITY.md").read_text(encoding="utf-8")
    rule_8 = text.split("8. **Repository Hygiene**:", 1)[1].split("\n9. ", 1)[0]

    assert "Private-data guard / Scan" in rule_8
    assert "No check holds this rule for the domain of the cluster since #8041" not in rule_8


def test_ci_workflow_calls_private_data_guard() -> None:
    """`.github/workflows/ci.yml` defines job `private-data` pinned at the `workflows` SHA."""
    ci = yaml.safe_load(
        (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    )
    jobs = ci["jobs"]
    guard = jobs["private-data"]
    workflows_sha = jobs["workflows"]["uses"].split("@", 1)[1]

    assert (
        guard["name"],
        guard["permissions"],
        guard["uses"],
        guard["secrets"],
    ) == (
        "Private-data guard",
        {"contents": "read"},
        f"dan-petty/github-workflows/.github/workflows/private-data.yml@{workflows_sha}",
        {"PRIVATE_DOMAINS": "${{ secrets.PRIVATE_DOMAINS }}"},
    )
