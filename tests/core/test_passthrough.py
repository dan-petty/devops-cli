"""Tests for the tool pass-through registry and its ADR contract (#6597)."""

from __future__ import annotations

from typing import Any

from devops_cli.core.command_resolver import resolve_devops_argv
from devops_cli.core.passthrough import (
    NEVER_WRAPPED,
    REGISTRY,
    PassthroughEntry,
    get_passthrough_entry,
    require_passthrough_write_access,
)
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.github.rate_limiter import run_gh


def test_gh_run_list_entry_fields_and_runner() -> None:
    """`REGISTRY['gh run list']` defines the complete pass-through contract using `run_gh`."""
    entry = REGISTRY["gh run list"]

    assert get_passthrough_entry("gh run list") is entry
    assert isinstance(entry, PassthroughEntry)
    assert "devops gh run list" in entry.devops_paths
    assert entry.runner is run_gh
    assert entry.mode == "read"
    assert entry.owned_options
    assert entry.refused_options


def test_never_wrapped_verbs_and_registry_exclusion() -> None:
    """`NEVER_WRAPPED` lists the five forbidden verbs and no entry uses any of them."""
    expected = {"pr merge", "auth", "secret set", "repo delete", "release"}
    assert NEVER_WRAPPED == expected

    for key in REGISTRY:
        normalized = key.removeprefix("gh ")
        for candidate in (key, normalized):
            assert not any(
                candidate == verb or candidate.startswith(f"{verb} ") for verb in NEVER_WRAPPED
            ), f"Registry key {key!r} matches never-wrapped verb"


def test_every_entry_devops_path_resolves_to_registered_command() -> None:
    """Every `devops_paths` command string in `REGISTRY` resolves in the CLI command tree."""
    for key, entry in REGISTRY.items():
        assert entry.devops_paths, f"{key!r} has empty devops_paths"
        for devops_path in entry.devops_paths:
            words = devops_path.split()
            assert words[0] == "devops"
            assert resolve_devops_argv(words[1:]) is None, (
                f"{key!r} devops path {devops_path!r} failed to resolve"
            )


def test_gh_run_list_cost_page_rule_and_timeout() -> None:
    """`gh run list` exposes positive run cost, `-L/--limit` page rule, and positive timeout."""
    entry = REGISTRY["gh run list"]

    assert entry.run_cost > 0
    assert entry.timeout > 0
    assert "-L" in entry.page_rule.flags
    assert "--limit" in entry.page_rule.flags
    assert entry.page_rule.default_limit > 0
    assert entry.page_rule.max_limit >= entry.page_rule.default_limit


def test_gh_run_list_mcp_allowlist_has_arity_caps_and_owned_subset() -> None:
    """Every option in `mcp_allowlist` defines `arity` and `cap` and belongs to `owned_options`."""
    entry = REGISTRY["gh run list"]

    assert entry.mcp_allowlist
    for option, rule in entry.mcp_allowlist.items():
        assert option in entry.owned_options
        assert rule.arity >= 0
        assert rule.cap is not None
        assert rule.cap > 0


def test_gh_issue_write_entries_and_graphql_porcelain() -> None:
    """All five `gh issue` write commands are registered as `write` with GraphQL porcelain (#5226, #8465)."""
    from devops_cli.config.constants import CONST_GH_GRAPHQL_PORCELAIN_COMMANDS

    for verb in ("create", "edit", "close", "reopen", "transfer"):
        key = f"gh issue {verb}"
        assert key in REGISTRY
        entry = REGISTRY[key]
        assert entry.mode == "write"
        assert entry.runner is run_gh
        assert f"devops gh issue {verb}" in entry.devops_paths
        assert entry.run_cost > 0
        assert entry.timeout > 0
        for option, rule in entry.mcp_allowlist.items():
            assert option in entry.owned_options
            assert rule.arity >= 0
            assert rule.cap is not None
            assert rule.cap > 0
        assert ("issue", verb) in CONST_GH_GRAPHQL_PORCELAIN_COMMANDS


def test_gh_issue_close_declares_duplicate_of_and_enforces_20_close_run_limit(
    cli: Any, gh_edge: Any
) -> None:
    import json

    from devops_cli.github.issues import issue_close_args
    from tests.support.fakes.process import ProcessAnswer
    from tests.support.gh_process import gh_argv

    entry = get_passthrough_entry("gh issue close")
    assert "--duplicate-of" in entry.owned_options
    assert "--duplicate-of" in entry.mcp_allowlist
    assert "--duplicate-of" not in entry.refused_options

    args = issue_close_args(42, reason="duplicate", duplicate_of="41")
    assert "issue close 42 --reason duplicate" in " ".join(args)
    assert "#41" in " ".join(args)

    for idx in range(20):
        gh_edge.answer(
            ["gh", "api", f"repos/example/repo/issues/{100 + idx}"],
            ProcessAnswer(
                stdout=json.dumps(
                    {
                        "number": 100 + idx,
                        "state": "open",
                        "sub_issues_summary": {"total": 0, "completed": 0},
                    }
                )
            ),
        )
        gh_edge.answer(
            ["gh", "api", "repos/example/repo/pulls?state=open&per_page=100"],
            ProcessAnswer(stdout="[]"),
        )
        gh_edge.answer(
            ["gh", "api", "repos/example/repo/issues/41"],
            ProcessAnswer(stdout=json.dumps({"number": 41, "state": "open"})),
        )
        gh_edge.answer(["gh", "issue", "close"], ProcessAnswer(stdout="Closed\n"))
        ok = cli(
            "gh",
            "issue",
            "close",
            str(100 + idx),
            "--reason",
            "duplicate",
            "--duplicate-of",
            "41",
            "--confirm",
            "-R",
            "example/repo",
        )
        assert ok.exit_code == 0, ok.output

    gh_edge.calls.clear()
    over = cli(
        "gh",
        "issue",
        "close",
        "120",
        "--reason",
        "duplicate",
        "--duplicate-of",
        "41",
        "--confirm",
        "-R",
        "example/repo",
    )
    assert over.exit_code == 1
    assert gh_edge.calls == []
    assert not any(argv[:2] == ["issue", "close"] for argv in gh_argv(gh_edge))


_NEW_GROUP_ENTRY_MODES: dict[str, str] = {
    "gh repo view": "read",
    "gh repo list": "read",
    "gh repo edit": "write",
    "gh repo archive": "write",
    "gh repo unarchive": "write",
    "gh repo rename": "write",
    "gh repo autolink list": "read",
    "gh repo autolink view": "read",
    "gh repo autolink create": "write",
    "gh repo autolink delete": "write",
    "gh repo deploy-key list": "read",
    "gh repo deploy-key add": "write",
    "gh repo deploy-key delete": "write",
    "gh ruleset list": "read",
    "gh ruleset view": "read",
    "gh ruleset check": "read",
    "gh variable list": "read",
    "gh variable get": "read",
    "gh variable set": "write",
    "gh variable delete": "write",
    "gh org list": "read",
}


def test_gh_repo_ruleset_variable_org_registry_entries() -> None:
    """All 21 approved `gh repo`, `gh ruleset`, `gh variable`, and `gh org` entries exist with valid contracts (#5323)."""
    import pytest

    if set(_NEW_GROUP_ENTRY_MODES) - set(REGISTRY):
        pytest.fail(
            f"Missing REGISTRY entries: {sorted(set(_NEW_GROUP_ENTRY_MODES) - set(REGISTRY))}"
        )

    for key, expected_mode in _NEW_GROUP_ENTRY_MODES.items():
        entry = get_passthrough_entry(key)
        assert entry.runner is run_gh
        assert entry.mode == expected_mode
        assert f"devops {key}" in entry.devops_paths
        assert entry.run_cost > 0
        assert entry.timeout > 0
        assert entry.owned_options
        assert entry.refused_options
        for option, rule in entry.mcp_allowlist.items():
            assert option in entry.owned_options
            assert rule.arity >= 0
            assert rule.cap is not None
            assert rule.cap > 0

    assert not any(key == "gh repo delete" or key.startswith("gh repo delete ") for key in REGISTRY)


def test_require_passthrough_write_access_blocks_agent_writes(
    agent_caller: None,
) -> None:
    """`require_passthrough_write_access` refuses agent callers on write verbs and allows reads (#5323)."""
    import pytest

    assert require_passthrough_write_access("gh repo view") is None
    assert require_passthrough_write_access("gh ruleset list") is None
    for key, mode in _NEW_GROUP_ENTRY_MODES.items():
        if mode != "write":
            continue
        with pytest.raises(DevOpsCLIError) as caught:
            require_passthrough_write_access(key)
        assert key in caught.value.message


def test_require_passthrough_write_access_allows_person_writes(person_caller: None) -> None:
    """`require_passthrough_write_access` permits person callers on all write verbs (#5323)."""
    for key, mode in _NEW_GROUP_ENTRY_MODES.items():
        if mode == "write":
            assert require_passthrough_write_access(key) is None
