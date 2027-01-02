"""Who must approve a change to a file."""

from __future__ import annotations

import pytest

from devops_cli.security.agent_access.approval import (
    Approval,
    MergeRules,
    owners_of,
    parse_codeowners,
    rules_from_protection,
    rules_from_rulesets,
    strictest,
)
from tests.security.agent_access.sample_repositories import pull_request_rule


@pytest.mark.parametrize(
    ("line", "path", "owned"),
    [
        ("*", "AGENTS.md", True),
        ("*.md", "docs/AGENTS.md", True),
        ("/AGENTS.md", "docs/AGENTS.md", False),
        ("/.claude/", ".claude/skills/a/SKILL.md", True),
        ("apps/", "services/apps/AGENTS.md", True),
        ("docs/*", "docs/AGENTS.md", True),
        ("docs/*", "docs/agents/AGENTS.md", False),
        ("**/agents", "docs/agents/AGENTS.md", True),
        ("agents.md", "AGENTS.md", False),
        ("!AGENTS.md", "AGENTS.md", False),
        ("[A]GENTS.md", "AGENTS.md", False),
    ],
)
def test_a_codeowners_pattern_names_the_paths_that_github_names(
    line: str, path: str, owned: bool
) -> None:
    assert owners_of(path, parse_codeowners(f"{line} @a")) == (("@a",) if owned else ())


def test_the_last_line_that_matches_gives_the_owners() -> None:
    lines = parse_codeowners("* @a\n/.claude/ @b @c # the agents team\n/.claude/skills/\n")

    assert owners_of("README.md", lines) == ("@a",)
    assert owners_of(".claude/settings.json", lines) == ("@b", "@c")
    assert owners_of(".claude/skills/x/SKILL.md", lines) == ()


def test_a_pattern_can_hold_an_escaped_space() -> None:
    (line,) = parse_codeowners("my\\ docs/ @a")

    assert line.owners == ("@a",)
    assert line.matches("my docs/AGENTS.md")


@pytest.mark.parametrize(
    ("rules", "approval"),
    [
        ([], Approval.DIRECT_PUSH),
        ([{"type": "deletion"}], Approval.DIRECT_PUSH),
        ([pull_request_rule()], Approval.NOBODY),
        ([pull_request_rule(1)], Approval.ANYONE),
        ([pull_request_rule(code_owners=True)], Approval.OWNER),
        ([pull_request_rule(), pull_request_rule(2)], Approval.ANYONE),
    ],
)
def test_the_strictest_rule_gives_the_approval_of_an_owned_file(
    rules: list[dict[str, object]], approval: Approval
) -> None:
    owners = parse_codeowners("* @a")

    assert rules_from_rulesets(rules).approval_of("AGENTS.md", owners) is approval


def test_a_code_owner_rule_does_not_protect_a_file_with_no_owner() -> None:
    rules = rules_from_rulesets([pull_request_rule(code_owners=True)])

    assert rules.approval_of("AGENTS.md", parse_codeowners("/src/ @a")) is Approval.NOBODY


def test_a_named_reviewer_rule_protects_only_the_files_of_its_patterns() -> None:
    reviewers = [{"file_patterns": ["*.md", "!README.md"], "minimum_approvals": 1}]
    rules = rules_from_rulesets([pull_request_rule(required_reviewers=reviewers)])

    assert rules.approval_of("AGENTS.md", ()) is Approval.OWNER
    assert rules.approval_of("README.md", ()) is Approval.NOBODY
    assert rules.approval_of(".mcp.json", ()) is Approval.NOBODY


def test_classic_protection_counts_with_the_rulesets() -> None:
    classic = rules_from_protection(
        {
            "required_pull_request_reviews": {
                "required_approving_review_count": 1,
                "require_code_owner_reviews": True,
            }
        }
    )
    both = strictest(rules_from_rulesets([pull_request_rule()]), classic)

    assert both.approval_of("AGENTS.md", parse_codeowners("* @a")) is Approval.OWNER
    looser = rules_from_protection({"required_pull_request_reviews": {}})
    both = strictest(rules_from_rulesets([pull_request_rule(1)]), looser)
    assert both.approval_of("AGENTS.md", ()) is Approval.ANYONE
    assert rules_from_protection({}) == MergeRules()


def test_rules_that_github_hides_make_the_answer_unknown() -> None:
    hidden = MergeRules(unread=("classic protection",))

    assert hidden.approval_of("AGENTS.md", ()) is Approval.UNKNOWN
    assert strictest(hidden, MergeRules(approvals=1)).approval_of("AGENTS.md", ()) is (
        Approval.ANYONE
    )
