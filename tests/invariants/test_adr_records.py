"""The decision records of `docs/adr/` keep the rules of `docs/adr/README.md` (#5225).

Each record has the front matter of MADR 4 with a status, a date and the roles that decided it. A
supersession or an amendment links both records, each to the other. A record with
`status: proposed` names an issue with an active change folder, so no record outlives the change
that writes it. An accepted record keeps the hash of its body, so an edit of the body in place
fails here. A record after ADR 0025 keeps the limits of length. A record with `kind: tool` has the
section `Leaving the Tool`. The index of the README is the one that `devops docs generate` writes.
"""

from __future__ import annotations

from devops_cli.docs.adr_records import (
    active_change_issues,
    read_record_texts,
    record_problems,
    sync_index,
)
from tests.support.paths import REPO_ROOT

ADR_DIRECTORY = REPO_ROOT / "docs" / "adr"
README = ADR_DIRECTORY / "README.md"


def test_each_record_keeps_the_rules_of_the_decision_records() -> None:
    texts = read_record_texts(ADR_DIRECTORY)

    assert record_problems(texts, active_issues=active_change_issues(REPO_ROOT)) == []


def test_the_index_of_the_readme_is_the_generated_index() -> None:
    page = README.read_text(encoding="utf-8")

    assert sync_index(page, read_record_texts(ADR_DIRECTORY)) == page


def test_readme_names_adr_path_history_at_status_history_rule() -> None:
    page = README.read_text(encoding="utf-8")
    _, _, tail = page.partition("## Status history\n")
    paragraph = next(part for part in tail.split("\n\n") if part.strip())
    assert "adr-path-history" in paragraph


def test_census_records_note_moved_or_removed_paths() -> None:
    texts = read_record_texts(ADR_DIRECTORY)
    expected = {
        "0007": "tests/core/test_process_contract.py",
        "0009": "tests/test_k8s_roadmap_service.py",
        "0023": "openspec/specs/roadmap-stage/spec.md",
        "0028": "3877-investigate-a-web-research-agent-with/",
        "0042": "clear-status.yml",
    }
    by_num = {name[:4]: text for name, text in texts.items()}
    for num, token in expected.items():
        _, _, history = by_num[num].partition("## Status History")
        assert token in history, f"ADR {num} Status History lacks {token!r}"


def test_the_readme_lists_the_kind_key_and_the_three_facts_of_a_tool_record() -> None:
    page = README.read_text(encoding="utf-8")

    assert "| `kind` |" in page
    assert "## Leaving the Tool" in page
    assert all(label in page for label in ("Interface:", "Revisit when:", "Exit cost:"))


def test_adr_0059_keeps_all_token_sets_guards_and_restated_rules() -> None:
    """ADR 0059 supersedes record 0015 and states every active token set, write guard, webhook/key
    rule, and restated rule/option (#8235)."""
    adr_0059 = (ADR_DIRECTORY / "0059-github-app-token-sets-and-write-guards.md").read_text(
        encoding="utf-8"
    )
    adr_0015 = (
        ADR_DIRECTORY / "0015-roadmap-jobs-act-as-a-github-app-on-the-personal-account.md"
    ).read_text(encoding="utf-8")

    assert "status: superseded" in adr_0015
    assert 'superseded-by: ["0059"]' in adr_0015
    assert adr_0015.rstrip().endswith("2026-12-06: Superseded by ADR 0059.")
    for expected in (
        "CONST_GITHUB_APP_TOKEN_PERMISSIONS",
        "CONST_GITHUB_APP_METRICS_TOKEN_PERMISSIONS",
        "CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS",
        "CONST_GITHUB_APP_ONBOARD_TOKEN_PERMISSIONS",
        "CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS",
        "CONST_GITHUB_APP_PUBLISH_TOKEN_PERMISSIONS",
        "CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS",
        "bypass_actors",
        "Code Quality",
        "RouteWriter",
        "--confirm",
        "--plan",
        "service.github_app.webhook_secret",
        "GitHub Actions secret",
        "devops/devops-cli",
        "DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY",
        "gidgethub",
        "GH_TOKEN",
        "organization",
        "classic token",
        "Fine-grained personal access token",
        "settings alone",
    ):
        assert expected in adr_0059, expected
    assert "has no webhook" not in adr_0059.lower()
    assert "no user authorization" not in adr_0059.lower()
