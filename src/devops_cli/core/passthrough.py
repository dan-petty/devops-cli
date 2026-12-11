"""Declarative registry for CLI commands that mirror and forward underlying tool options."""

from __future__ import annotations

import contextlib
import contextvars
import json
import os
import subprocess
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, Literal
from urllib.parse import urlsplit

import typer

from devops_cli.config.constants import CONST_ROADMAP_CONSOLIDATE_MAX_LIMIT
from devops_cli.config.defaults import (
    DEFAULT_GH_REST_PER_PAGE,
    DEFAULT_GH_RUN_LOG_TIMEOUT_SECONDS,
    DEFAULT_GH_SUBPROCESS_TIMEOUT_SECONDS,
    DEFAULT_OPENSPEC_COMMAND_TIMEOUT_SECONDS,
)
from devops_cli.core.caller import is_agent_caller
from devops_cli.exceptions.git import GitHubOperationError
from devops_cli.exceptions.validation import ValidationError
from devops_cli.github.rate_limiter import run_gh
from devops_cli.github.repo_ref import is_repository_name
from devops_cli.lang import ERRORS
from devops_cli.openspec.tool import OpenSpecTool

ToolMode = Literal["read", "write"]
PassthroughRunner = Callable[..., subprocess.CompletedProcess[str]]


@dataclass(frozen=True)
class OwnedOption:
    """One tool option that the devops wrapper parses, validates, or exposes."""

    flags: tuple[str, ...]
    description: str


@dataclass(frozen=True)
class McpOptionRule:
    """Arity and value/length bounds enforced for one MCP-exposed tool option."""

    arity: int
    max_value: int | None = None
    max_length: int | None = None
    description: str = ""

    @property
    def cap(self) -> int | None:
        """Numeric ceiling or string-length cap for this option."""
        return self.max_value if self.max_value is not None else self.max_length


@dataclass(frozen=True)
class PageRule:
    """Paging and rate-limit cost rule mapped to a list command's limit flag."""

    flags: tuple[str, ...]
    default_limit: int
    max_limit: int
    items_per_unit: int


@dataclass(frozen=True)
class PassthroughEntry:
    """Registry contract describing one pass-through CLI command."""

    devops_paths: tuple[str, ...]
    runner: PassthroughRunner
    mode: ToolMode
    owned_options: Mapping[str, OwnedOption]
    refused_options: Mapping[str, str]
    mcp_allowlist: Mapping[str, McpOptionRule]
    run_cost: int
    page_rule: PageRule
    timeout: float


# Verbs of `gh` that devops-cli never wraps or exposes through pass-through commands.
NEVER_WRAPPED: Final[frozenset[str]] = frozenset(
    {
        "pr merge",
        "auth",
        "secret set",
        "repo delete",
        "release",
    }
)

_GH_RUN_LIST_OWNED: Final[dict[str, OwnedOption]] = {
    "--repo": OwnedOption(
        flags=("-R", "--repo"),
        description="Target GitHub repository in OWNER/REPO format.",
    ),
    "--limit": OwnedOption(
        flags=("-L", "--limit"),
        description="Maximum number of workflow runs to fetch.",
    ),
    "--branch": OwnedOption(
        flags=("-b", "--branch"),
        description="Filter workflow runs by branch name.",
    ),
    "--workflow": OwnedOption(
        flags=("-w", "--workflow"),
        description="Filter workflow runs by workflow file or name.",
    ),
    "--status": OwnedOption(
        flags=("-s", "--status"),
        description="Filter workflow runs by execution status.",
    ),
    "--json": OwnedOption(
        flags=("--json",),
        description="Output JSON with selected gh workflow run fields.",
    ),
    "--jq": OwnedOption(
        flags=("-q", "--jq"),
        description="Filter JSON output using a jq expression.",
    ),
}

_GH_RUN_LIST_MCP_ALLOWLIST: Final[dict[str, McpOptionRule]] = {
    "--repo": McpOptionRule(arity=1, max_length=200, description="Validated OWNER/REPO."),
    "--limit": McpOptionRule(arity=1, max_value=100, description="Max workflow runs returned."),
    "--branch": McpOptionRule(arity=1, max_length=200, description="Git branch filter."),
    "--workflow": McpOptionRule(arity=1, max_length=200, description="Workflow identifier filter."),
    "--status": McpOptionRule(arity=1, max_length=64, description="Workflow run status filter."),
    "--json": McpOptionRule(arity=1, max_length=512, description="Comma-separated JSON fields."),
    "--jq": McpOptionRule(arity=1, max_length=512, description="jq filter expression."),
}

_GH_RUN_VIEW_OWNED: Final[dict[str, OwnedOption]] = {
    "--repo": OwnedOption(
        flags=("-R", "--repo"),
        description="Target GitHub repository in OWNER/REPO format.",
    ),
    "--log": OwnedOption(flags=("--log",), description="View full log for every step."),
    "--log-failed": OwnedOption(flags=("--log-failed",), description="View log for failed steps."),
    "--job": OwnedOption(flags=("-j", "--job"), description="View a specific job ID log."),
    "--json": OwnedOption(flags=("--json",), description="Output JSON with the specified fields."),
    "--jq": OwnedOption(
        flags=("-q", "--jq"), description="Filter JSON output using a jq expression."
    ),
    "--attempt": OwnedOption(
        flags=("-a", "--attempt"),
        description="The attempt number of the workflow run.",
    ),
    "--exit-status": OwnedOption(
        flags=("--exit-status",),
        description="Exit with non-zero status if run failed.",
    ),
}

_GH_RUN_VIEW_MCP_ALLOWLIST: Final[dict[str, McpOptionRule]] = {
    "--repo": McpOptionRule(arity=1, max_length=200, description="Validated OWNER/REPO."),
    "--log": McpOptionRule(arity=0, max_value=1, description="View full execution log."),
    "--log-failed": McpOptionRule(arity=0, max_value=1, description="View failed steps log."),
    "--job": McpOptionRule(arity=1, max_length=200, description="Job ID filter."),
    "--json": McpOptionRule(arity=1, max_length=512, description="Comma-separated JSON fields."),
    "--jq": McpOptionRule(arity=1, max_length=512, description="jq filter expression."),
    "--attempt": McpOptionRule(arity=1, max_value=100, description="Workflow run attempt number."),
    "--exit-status": McpOptionRule(
        arity=0, max_value=1, description="Propagate workflow failure as non-zero exit status."
    ),
}

_GH_RUN_DOWNLOAD_OWNED: Final[dict[str, OwnedOption]] = {
    "--repo": OwnedOption(
        flags=("-R", "--repo"),
        description="Target GitHub repository in OWNER/REPO format.",
    ),
    "--name": OwnedOption(
        flags=("-n", "--name"),
        description="Download artifacts that match a given name.",
    ),
    "--pattern": OwnedOption(
        flags=("-p", "--pattern"),
        description="Download artifacts that match a glob pattern.",
    ),
    "--dir": OwnedOption(
        flags=("-D", "--dir"),
        description="The directory to download artifacts into.",
    ),
}

_WRITE_REFUSED_OPTIONS: Final[dict[str, str]] = {
    "--hostname": "Custom GitHub Enterprise hosts are refused to prevent unintended egress.",
    "--web": "Interactive browser launches are refused in automated and wrapper execution.",
    "-e": "Interactive editors are refused in automated execution.",
    "--editor": "Interactive editors are refused in automated execution.",
    "--recover": "Interactive recovery state is omitted from pass-through writes.",
}

_GH_ISSUE_CREATE_OWNED: Final[dict[str, OwnedOption]] = {
    "--title": OwnedOption(flags=("-t", "--title"), description="Issue title."),
    "--body": OwnedOption(flags=("-b", "--body"), description="Issue body text."),
    "--body-file": OwnedOption(flags=("-F", "--body-file"), description="Read body from file."),
    "--assignee": OwnedOption(flags=("-a", "--assignee"), description="Assignees by login."),
    "--label": OwnedOption(flags=("-l", "--label"), description="Taxonomy labels."),
    "--milestone": OwnedOption(flags=("-m", "--milestone"), description="Milestone title or name."),
    "--project": OwnedOption(flags=("-p", "--project"), description="Linked project titles."),
    "--repo": OwnedOption(flags=("-R", "--repo"), description="Target OWNER/REPO repository."),
}

_GH_ISSUE_CREATE_MCP_ALLOWLIST: Final[dict[str, McpOptionRule]] = {
    "--title": McpOptionRule(arity=1, max_length=256, description="Issue title."),
    "--body": McpOptionRule(arity=1, max_length=65536, description="Issue body text."),
    "--assignee": McpOptionRule(arity=1, max_length=200, description="Assignee login."),
    "--label": McpOptionRule(arity=1, max_length=200, description="Taxonomy label."),
    "--milestone": McpOptionRule(arity=1, max_length=200, description="Milestone name."),
    "--repo": McpOptionRule(arity=1, max_length=200, description="Target OWNER/REPO."),
}

_GH_ISSUE_EDIT_OWNED: Final[dict[str, OwnedOption]] = {
    "--title": OwnedOption(flags=("-t", "--title"), description="Updated issue title."),
    "--body": OwnedOption(flags=("-b", "--body"), description="Updated issue body."),
    "--body-file": OwnedOption(flags=("-F", "--body-file"), description="Read body from file."),
    "--milestone": OwnedOption(flags=("-m", "--milestone"), description="Milestone title or name."),
    "--remove-milestone": OwnedOption(
        flags=("--remove-milestone",), description="Remove milestone linkage."
    ),
    "--add-label": OwnedOption(flags=("--add-label",), description="Add labels by name."),
    "--remove-label": OwnedOption(flags=("--remove-label",), description="Remove labels by name."),
    "--add-assignee": OwnedOption(flags=("--add-assignee",), description="Add assignee logins."),
    "--remove-assignee": OwnedOption(
        flags=("--remove-assignee",), description="Remove assignee logins."
    ),
    "--repo": OwnedOption(flags=("-R", "--repo"), description="Target OWNER/REPO repository."),
}

_GH_ISSUE_EDIT_MCP_ALLOWLIST: Final[dict[str, McpOptionRule]] = {
    "--title": McpOptionRule(arity=1, max_length=256, description="Updated issue title."),
    "--body": McpOptionRule(arity=1, max_length=65536, description="Updated issue body."),
    "--milestone": McpOptionRule(arity=1, max_length=200, description="Milestone name."),
    "--remove-milestone": McpOptionRule(
        arity=0, max_value=1, description="Remove linked milestone."
    ),
    "--add-label": McpOptionRule(arity=1, max_length=200, description="Add label."),
    "--remove-label": McpOptionRule(arity=1, max_length=200, description="Remove label."),
    "--add-assignee": McpOptionRule(arity=1, max_length=200, description="Add assignee."),
    "--remove-assignee": McpOptionRule(arity=1, max_length=200, description="Remove assignee."),
    "--repo": McpOptionRule(arity=1, max_length=200, description="Target OWNER/REPO."),
}

_GH_ISSUE_CLOSE_OWNED: Final[dict[str, OwnedOption]] = {
    "--reason": OwnedOption(
        flags=("-r", "--reason"),
        description="Close reason ('completed', 'not planned', or 'duplicate').",
    ),
    "--duplicate-of": OwnedOption(
        flags=("--duplicate-of",),
        description="Duplicate target issue number in the same repository.",
    ),
    "--comment": OwnedOption(flags=("-c", "--comment"), description="Closing comment text."),
    "--confirm": OwnedOption(
        flags=("--confirm",),
        description="Confirm a duplicate close write to GitHub.",
    ),
    "--repo": OwnedOption(flags=("-R", "--repo"), description="Target OWNER/REPO repository."),
}

_GH_ISSUE_CLOSE_MCP_ALLOWLIST: Final[dict[str, McpOptionRule]] = {
    "--reason": McpOptionRule(arity=1, max_length=32, description="Close reason."),
    "--duplicate-of": McpOptionRule(
        arity=1, max_length=200, description="Duplicate target issue number."
    ),
    "--comment": McpOptionRule(arity=1, max_length=65536, description="Closing comment."),
    "--confirm": McpOptionRule(arity=0, max_value=1, description="Confirm duplicate close."),
    "--repo": McpOptionRule(arity=1, max_length=200, description="Target OWNER/REPO."),
}

_GH_ISSUE_REOPEN_OWNED: Final[dict[str, OwnedOption]] = {
    "--comment": OwnedOption(flags=("-c", "--comment"), description="Reopening comment text."),
    "--repo": OwnedOption(flags=("-R", "--repo"), description="Target OWNER/REPO repository."),
}

_GH_ISSUE_REOPEN_MCP_ALLOWLIST: Final[dict[str, McpOptionRule]] = {
    "--comment": McpOptionRule(arity=1, max_length=65536, description="Reopening comment."),
    "--repo": McpOptionRule(arity=1, max_length=200, description="Target OWNER/REPO."),
}

_GH_ISSUE_TRANSFER_OWNED: Final[dict[str, OwnedOption]] = {
    "--repo": OwnedOption(flags=("-R", "--repo"), description="Target OWNER/REPO repository."),
}

_GH_ISSUE_TRANSFER_MCP_ALLOWLIST: Final[dict[str, McpOptionRule]] = {
    "--repo": McpOptionRule(arity=1, max_length=200, description="Target OWNER/REPO."),
}

_GH_STATUS_OWNED: Final[dict[str, OwnedOption]] = {
    "--org": OwnedOption(
        flags=("-o", "--org"), description="Report status within an organization."
    ),
    "--exclude": OwnedOption(
        flags=("-e", "--exclude"),
        description="Repositories to exclude in owner/name format.",
    ),
    "--json": OwnedOption(
        flags=("--json",),
        description="Output JSON with the specified fields.",
    ),
    "--jq": OwnedOption(
        flags=("-q", "--jq"),
        description="Filter JSON output using a jq expression.",
    ),
    "--template": OwnedOption(
        flags=("-t", "--template"),
        description="Format JSON output using a Go template.",
    ),
}

_GH_STATUS_MCP_ALLOWLIST: Final[dict[str, McpOptionRule]] = {
    "--org": McpOptionRule(arity=1, max_length=200, description="GitHub organization login."),
    "--exclude": McpOptionRule(
        arity=1,
        max_length=512,
        description="Comma-separated or repeated owner/name repositories to exclude.",
    ),
    "--json": McpOptionRule(arity=1, max_length=512, description="Comma-separated JSON fields."),
    "--jq": McpOptionRule(arity=1, max_length=512, description="jq filter expression."),
    "--template": McpOptionRule(arity=1, max_length=512, description="Go template expression."),
}

_GH_LABEL_LIST_OWNED: Final[dict[str, OwnedOption]] = {
    "--repo": OwnedOption(flags=("-R", "--repo"), description="Target OWNER/REPO repository."),
    "--search": OwnedOption(
        flags=("-S", "--search"),
        description="Search label names and descriptions.",
    ),
    "--sort": OwnedOption(flags=("--sort",), description="Sort labels by created or name."),
    "--order": OwnedOption(flags=("--order",), description="Order labels asc or desc."),
    "--limit": OwnedOption(
        flags=("-L", "--limit"),
        description="Maximum number of labels to fetch.",
    ),
    "--json": OwnedOption(
        flags=("--json",),
        description="Output JSON with the specified fields.",
    ),
    "--jq": OwnedOption(
        flags=("-q", "--jq"),
        description="Filter JSON output using a jq expression.",
    ),
    "--template": OwnedOption(
        flags=("-t", "--template"),
        description="Format JSON output using a Go template.",
    ),
}

_GH_LABEL_LIST_MCP_ALLOWLIST: Final[dict[str, McpOptionRule]] = {
    "--repo": McpOptionRule(arity=1, max_length=200, description="Validated OWNER/REPO."),
    "--search": McpOptionRule(arity=1, max_length=256, description="Search query string."),
    "--sort": McpOptionRule(arity=1, max_length=32, description="Sort field: created or name."),
    "--order": McpOptionRule(arity=1, max_length=16, description="Sort direction: asc or desc."),
    "--limit": McpOptionRule(
        arity=1, max_value=DEFAULT_GH_REST_PER_PAGE, description="Maximum number of labels."
    ),
    "--json": McpOptionRule(arity=1, max_length=512, description="Comma-separated JSON fields."),
    "--jq": McpOptionRule(arity=1, max_length=512, description="jq filter expression."),
    "--template": McpOptionRule(arity=1, max_length=512, description="Go template expression."),
}

_GH_SECRET_LIST_OWNED: Final[dict[str, OwnedOption]] = {
    "--repo": OwnedOption(flags=("-R", "--repo"), description="Target OWNER/REPO repository."),
    "--env": OwnedOption(
        flags=("-e", "--env"),
        description="List secrets for an environment.",
    ),
    "--org": OwnedOption(
        flags=("-o", "--org"),
        description="List secrets for an organization.",
    ),
    "--app": OwnedOption(
        flags=("-a", "--app"),
        description="List secrets for an application: actions, agents, codespaces, dependabot.",
    ),
    "--json": OwnedOption(
        flags=("--json",),
        description="Output JSON with the specified fields.",
    ),
    "--jq": OwnedOption(
        flags=("-q", "--jq"),
        description="Filter JSON output using a jq expression.",
    ),
    "--template": OwnedOption(
        flags=("-t", "--template"),
        description="Format JSON output using a Go template.",
    ),
}

_GH_SECRET_LIST_MCP_ALLOWLIST: Final[dict[str, McpOptionRule]] = {
    "--repo": McpOptionRule(arity=1, max_length=200, description="Validated OWNER/REPO."),
    "--env": McpOptionRule(arity=1, max_length=200, description="Deployment environment name."),
    "--org": McpOptionRule(arity=1, max_length=200, description="GitHub organization login."),
    "--app": McpOptionRule(arity=1, max_length=64, description="Target GitHub secret app scope."),
    "--json": McpOptionRule(arity=1, max_length=512, description="Comma-separated JSON fields."),
    "--jq": McpOptionRule(arity=1, max_length=512, description="jq filter expression."),
    "--template": McpOptionRule(arity=1, max_length=512, description="Go template expression."),
}

_WRITE_PAGE_RULE: Final[PageRule] = PageRule(
    flags=(), default_limit=1, max_limit=1, items_per_unit=1
)
_LIMIT_PAGE_RULE: Final[PageRule] = PageRule(
    flags=("-L", "--limit"),
    default_limit=30,
    max_limit=DEFAULT_GH_REST_PER_PAGE,
    items_per_unit=DEFAULT_GH_REST_PER_PAGE,
)
_READ_REFUSED_OPTIONS: Final[dict[str, str]] = {
    "--hostname": "Custom GitHub Enterprise hosts are refused to prevent unintended egress.",
    "--web": "Interactive browser launches are refused in automated and wrapper execution.",
}
_OUTPUT_OWNED: Final[dict[str, OwnedOption]] = {
    "--json": OwnedOption(flags=("--json",), description="Output JSON with selected fields."),
    "--jq": OwnedOption(
        flags=("-q", "--jq"), description="Filter JSON output using a jq expression."
    ),
    "--template": OwnedOption(
        flags=("-t", "--template"), description="Format JSON output using a Go template."
    ),
}
_OUTPUT_MCP: Final[dict[str, McpOptionRule]] = {
    "--json": McpOptionRule(arity=1, max_length=512, description="Comma-separated JSON fields."),
    "--jq": McpOptionRule(arity=1, max_length=512, description="jq filter expression."),
    "--template": McpOptionRule(arity=1, max_length=512, description="Go template expression."),
}
_REPO_OWNED: Final[dict[str, OwnedOption]] = {
    "--repo": OwnedOption(flags=("-R", "--repo"), description="Target OWNER/REPO repository."),
}
_REPO_MCP: Final[dict[str, McpOptionRule]] = {
    "--repo": McpOptionRule(arity=1, max_length=200, description="Validated OWNER/REPO."),
}


def _gh_entry(
    devops_path: str,
    *,
    mode: ToolMode,
    owned_options: Mapping[str, OwnedOption],
    mcp_allowlist: Mapping[str, McpOptionRule],
    page_rule: PageRule = _WRITE_PAGE_RULE,
    refused_options: Mapping[str, str] | None = None,
) -> PassthroughEntry:
    default_refused = _WRITE_REFUSED_OPTIONS if mode == "write" else _READ_REFUSED_OPTIONS
    return PassthroughEntry(
        devops_paths=(devops_path,),
        runner=run_gh,
        mode=mode,
        owned_options=owned_options,
        refused_options=refused_options if refused_options is not None else default_refused,
        mcp_allowlist=mcp_allowlist,
        run_cost=1,
        page_rule=page_rule,
        timeout=DEFAULT_GH_SUBPROCESS_TIMEOUT_SECONDS,
    )


_GH_REPO_EDIT_OWNED: Final[dict[str, OwnedOption]] = {
    "--accept-visibility-change-consequences": OwnedOption(
        flags=("--accept-visibility-change-consequences",),
        description="Accept visibility change consequences.",
    ),
    "--add-topic": OwnedOption(flags=("--add-topic",), description="Add repository topic."),
    "--allow-forking": OwnedOption(
        flags=("--allow-forking",), description="Allow repository forking."
    ),
    "--allow-update-branch": OwnedOption(
        flags=("--allow-update-branch",), description="Allow updating pull request head branches."
    ),
    "--default-branch": OwnedOption(
        flags=("--default-branch",), description="Set repository default branch."
    ),
    "--delete-branch-on-merge": OwnedOption(
        flags=("--delete-branch-on-merge",), description="Delete head branches after merge."
    ),
    "--description": OwnedOption(
        flags=("-d", "--description"), description="Repository description."
    ),
    "--enable-advanced-security": OwnedOption(
        flags=("--enable-advanced-security",), description="Toggle GitHub Advanced Security."
    ),
    "--enable-auto-merge": OwnedOption(
        flags=("--enable-auto-merge",), description="Toggle repository auto-merge."
    ),
    "--enable-discussions": OwnedOption(
        flags=("--enable-discussions",), description="Toggle repository Discussions."
    ),
    "--enable-issues": OwnedOption(
        flags=("--enable-issues",), description="Toggle repository Issues."
    ),
    "--enable-merge-commit": OwnedOption(
        flags=("--enable-merge-commit",), description="Toggle merge commits."
    ),
    "--enable-projects": OwnedOption(
        flags=("--enable-projects",), description="Toggle repository Projects."
    ),
    "--enable-rebase-merge": OwnedOption(
        flags=("--enable-rebase-merge",), description="Toggle rebase merging."
    ),
    "--enable-secret-scanning": OwnedOption(
        flags=("--enable-secret-scanning",), description="Toggle secret scanning."
    ),
    "--enable-secret-scanning-push-protection": OwnedOption(
        flags=("--enable-secret-scanning-push-protection",),
        description="Toggle secret scanning push protection.",
    ),
    "--enable-squash-merge": OwnedOption(
        flags=("--enable-squash-merge",), description="Toggle squash merging."
    ),
    "--enable-wiki": OwnedOption(flags=("--enable-wiki",), description="Toggle repository Wiki."),
    "--homepage": OwnedOption(flags=("--homepage",), description="Repository homepage URL."),
    "--remove-topic": OwnedOption(
        flags=("--remove-topic",), description="Remove repository topic."
    ),
    "--squash-merge-commit-message": OwnedOption(
        flags=("--squash-merge-commit-message",), description="Default squash merge commit message."
    ),
    "--template": OwnedOption(flags=("--template",), description="Mark repository as a template."),
    "--visibility": OwnedOption(flags=("--visibility",), description="Set repository visibility."),
}

# Command groups without full per-verb REGISTRY entries, mapped to the external
# executable they mirror so usage-error ranking can propose pass-through entries (#7622).
GROUP_TOOLS: Final[dict[str, str]] = {
    "k8s": "kubectl",
    "kustomize": "kustomize",
    "tf": "tofu",
    "uv": "uv",
    "test": "pytest",
    "pipeline": "dagger",
    "docker sign": "cosign",
    "docker verify": "cosign",
}

REGISTRY: Final[dict[str, PassthroughEntry]] = {
    "gh status": PassthroughEntry(
        devops_paths=("devops gh status",),
        runner=run_gh,
        mode="read",
        owned_options=_GH_STATUS_OWNED,
        refused_options={
            "--hostname": "Custom GitHub Enterprise hosts are refused to prevent unintended egress.",
            "--web": "Interactive browser launches are refused in automated and wrapper execution.",
        },
        mcp_allowlist=_GH_STATUS_MCP_ALLOWLIST,
        run_cost=1,
        page_rule=PageRule(flags=(), default_limit=1, max_limit=1, items_per_unit=1),
        timeout=DEFAULT_GH_SUBPROCESS_TIMEOUT_SECONDS,
    ),
    "gh label list": PassthroughEntry(
        devops_paths=("devops gh label list",),
        runner=run_gh,
        mode="read",
        owned_options=_GH_LABEL_LIST_OWNED,
        refused_options={
            "--hostname": "Custom GitHub Enterprise hosts are refused to prevent unintended egress.",
            "--web": "Interactive browser launches are refused in automated and wrapper execution.",
        },
        mcp_allowlist=_GH_LABEL_LIST_MCP_ALLOWLIST,
        run_cost=1,
        page_rule=PageRule(
            flags=("-L", "--limit"),
            default_limit=DEFAULT_GH_REST_PER_PAGE,
            max_limit=DEFAULT_GH_REST_PER_PAGE,
            items_per_unit=DEFAULT_GH_REST_PER_PAGE,
        ),
        timeout=DEFAULT_GH_SUBPROCESS_TIMEOUT_SECONDS,
    ),
    "gh secret list": PassthroughEntry(
        devops_paths=("devops gh secret list",),
        runner=run_gh,
        mode="read",
        owned_options=_GH_SECRET_LIST_OWNED,
        refused_options={
            "--hostname": "Custom GitHub Enterprise hosts are refused to prevent unintended egress.",
            "--user": "Personal user Codespaces secrets are omitted from repository automation.",
        },
        mcp_allowlist=_GH_SECRET_LIST_MCP_ALLOWLIST,
        run_cost=1,
        page_rule=PageRule(flags=(), default_limit=1, max_limit=1, items_per_unit=1),
        timeout=DEFAULT_GH_SUBPROCESS_TIMEOUT_SECONDS,
    ),
    "gh run list": PassthroughEntry(
        devops_paths=("devops gh run list",),
        runner=run_gh,
        mode="read",
        owned_options=_GH_RUN_LIST_OWNED,
        refused_options=_READ_REFUSED_OPTIONS,
        mcp_allowlist=_GH_RUN_LIST_MCP_ALLOWLIST,
        run_cost=1,
        page_rule=PageRule(
            flags=("-L", "--limit"),
            default_limit=20,
            max_limit=100,
            items_per_unit=100,
        ),
        timeout=DEFAULT_GH_SUBPROCESS_TIMEOUT_SECONDS,
    ),
    "gh run view": PassthroughEntry(
        devops_paths=("devops gh run view",),
        runner=run_gh,
        mode="read",
        owned_options=_GH_RUN_VIEW_OWNED,
        refused_options=_READ_REFUSED_OPTIONS,
        mcp_allowlist=_GH_RUN_VIEW_MCP_ALLOWLIST,
        run_cost=1,
        page_rule=PageRule(flags=(), default_limit=1, max_limit=1, items_per_unit=1),
        timeout=DEFAULT_GH_RUN_LOG_TIMEOUT_SECONDS,
    ),
    "gh run download": PassthroughEntry(
        devops_paths=("devops gh run download",),
        runner=run_gh,
        mode="read",
        owned_options=_GH_RUN_DOWNLOAD_OWNED,
        refused_options=_READ_REFUSED_OPTIONS,
        mcp_allowlist={},
        run_cost=1,
        page_rule=PageRule(flags=(), default_limit=1, max_limit=1, items_per_unit=1),
        timeout=DEFAULT_GH_RUN_LOG_TIMEOUT_SECONDS,
    ),
    "gh issue create": PassthroughEntry(
        devops_paths=("devops gh issue create",),
        runner=run_gh,
        mode="write",
        owned_options=_GH_ISSUE_CREATE_OWNED,
        refused_options=_WRITE_REFUSED_OPTIONS,
        mcp_allowlist=_GH_ISSUE_CREATE_MCP_ALLOWLIST,
        run_cost=1,
        page_rule=_WRITE_PAGE_RULE,
        timeout=DEFAULT_GH_SUBPROCESS_TIMEOUT_SECONDS,
    ),
    "gh issue edit": PassthroughEntry(
        devops_paths=("devops gh issue edit",),
        runner=run_gh,
        mode="write",
        owned_options=_GH_ISSUE_EDIT_OWNED,
        refused_options=_WRITE_REFUSED_OPTIONS,
        mcp_allowlist=_GH_ISSUE_EDIT_MCP_ALLOWLIST,
        run_cost=1,
        page_rule=_WRITE_PAGE_RULE,
        timeout=DEFAULT_GH_SUBPROCESS_TIMEOUT_SECONDS,
    ),
    "gh issue close": PassthroughEntry(
        devops_paths=("devops gh issue close",),
        runner=run_gh,
        mode="write",
        owned_options=_GH_ISSUE_CLOSE_OWNED,
        refused_options={**_WRITE_REFUSED_OPTIONS},
        mcp_allowlist=_GH_ISSUE_CLOSE_MCP_ALLOWLIST,
        run_cost=1,
        page_rule=_WRITE_PAGE_RULE,
        timeout=DEFAULT_GH_SUBPROCESS_TIMEOUT_SECONDS,
    ),
    "gh issue reopen": PassthroughEntry(
        devops_paths=("devops gh issue reopen",),
        runner=run_gh,
        mode="write",
        owned_options=_GH_ISSUE_REOPEN_OWNED,
        refused_options=_WRITE_REFUSED_OPTIONS,
        mcp_allowlist=_GH_ISSUE_REOPEN_MCP_ALLOWLIST,
        run_cost=1,
        page_rule=_WRITE_PAGE_RULE,
        timeout=DEFAULT_GH_SUBPROCESS_TIMEOUT_SECONDS,
    ),
    "gh issue transfer": PassthroughEntry(
        devops_paths=("devops gh issue transfer",),
        runner=run_gh,
        mode="write",
        owned_options=_GH_ISSUE_TRANSFER_OWNED,
        refused_options=_WRITE_REFUSED_OPTIONS,
        mcp_allowlist=_GH_ISSUE_TRANSFER_MCP_ALLOWLIST,
        run_cost=1,
        page_rule=_WRITE_PAGE_RULE,
        timeout=DEFAULT_GH_SUBPROCESS_TIMEOUT_SECONDS,
    ),
    "openspec validate": PassthroughEntry(
        devops_paths=("devops openspec validate",),
        runner=OpenSpecTool.run,
        mode="read",
        owned_options={
            "--all": OwnedOption(flags=("--all",), description="Validate all changes and specs."),
            "--changes": OwnedOption(flags=("--changes",), description="Validate all changes."),
            "--specs": OwnedOption(flags=("--specs",), description="Validate all specs."),
            "--archived": OwnedOption(
                flags=("--archived",), description="Validate archived changes have all tasks done."
            ),
            "--report": OwnedOption(
                flags=("--report",), description="Select bulk report content: full or findings."
            ),
            "--type": OwnedOption(
                flags=("--type",), description="Specify item type: change or spec."
            ),
            "--strict": OwnedOption(
                flags=("--strict",), description="Enable strict validation mode."
            ),
            "--json": OwnedOption(
                flags=("--json",), description="Output validation results as JSON."
            ),
            "--concurrency": OwnedOption(
                flags=("--concurrency",), description="Max concurrent validations."
            ),
            "--no-interactive": OwnedOption(
                flags=("--no-interactive",), description="Disable interactive prompts."
            ),
            "--store": OwnedOption(
                flags=("--store",), description="Store id to use as the OpenSpec root."
            ),
        },
        refused_options={},
        mcp_allowlist={
            "--all": McpOptionRule(arity=0, max_value=1, description="Validate all items."),
            "--changes": McpOptionRule(arity=0, max_value=1, description="Validate all changes."),
            "--specs": McpOptionRule(arity=0, max_value=1, description="Validate all specs."),
            "--archived": McpOptionRule(
                arity=0, max_value=1, description="Validate archived changes."
            ),
            "--report": McpOptionRule(
                arity=1, max_length=32, description="Bulk report mode: full or findings."
            ),
            "--type": McpOptionRule(
                arity=1, max_length=32, description="Item type: change or spec."
            ),
            "--strict": McpOptionRule(arity=0, max_value=1, description="Strict mode."),
            "--json": McpOptionRule(arity=0, max_value=1, description="Output JSON."),
            "--concurrency": McpOptionRule(
                arity=1, max_value=64, description="Max concurrent validations."
            ),
            "--no-interactive": McpOptionRule(
                arity=0, max_value=1, description="Disable interactive prompts."
            ),
        },
        run_cost=1,
        page_rule=PageRule(flags=(), default_limit=1, max_limit=1, items_per_unit=1),
        timeout=float(DEFAULT_OPENSPEC_COMMAND_TIMEOUT_SECONDS),
    ),
    "openspec list": PassthroughEntry(
        devops_paths=("devops openspec list",),
        runner=OpenSpecTool.run,
        mode="read",
        owned_options={
            "--specs": OwnedOption(
                flags=("--specs",), description="List specs instead of changes."
            ),
            "--changes": OwnedOption(flags=("--changes",), description="List changes explicitly."),
            "--archived": OwnedOption(
                flags=("--archived",), description="Show only archived changes."
            ),
            "--all": OwnedOption(
                flags=("--all",), description="Show both active and archived changes."
            ),
            "--sort": OwnedOption(flags=("--sort",), description="Sort order: recent or name."),
            "--json": OwnedOption(flags=("--json",), description="Output as JSON."),
            "--store": OwnedOption(
                flags=("--store",), description="Store id to use as the OpenSpec root."
            ),
        },
        refused_options={},
        mcp_allowlist={
            "--specs": McpOptionRule(arity=0, max_value=1, description="List specs."),
            "--changes": McpOptionRule(arity=0, max_value=1, description="List changes."),
            "--archived": McpOptionRule(arity=0, max_value=1, description="Only archived."),
            "--all": McpOptionRule(arity=0, max_value=1, description="Active and archived."),
            "--sort": McpOptionRule(arity=1, max_length=32, description="Sort order."),
            "--json": McpOptionRule(arity=0, max_value=1, description="Output JSON."),
        },
        run_cost=1,
        page_rule=PageRule(flags=(), default_limit=1, max_limit=1, items_per_unit=1),
        timeout=float(DEFAULT_OPENSPEC_COMMAND_TIMEOUT_SECONDS),
    ),
    "openspec show": PassthroughEntry(
        devops_paths=("devops openspec show",),
        runner=OpenSpecTool.run,
        mode="read",
        owned_options={
            "--json": OwnedOption(flags=("--json",), description="Output as JSON."),
            "--type": OwnedOption(
                flags=("--type",), description="Specify item type: change or spec."
            ),
            "--no-interactive": OwnedOption(
                flags=("--no-interactive",), description="Disable interactive prompts."
            ),
            "--deltas-only": OwnedOption(
                flags=("--deltas-only",), description="Show only deltas (JSON only)."
            ),
            "--requirements-only": OwnedOption(
                flags=("--requirements-only",), description="Alias for --deltas-only."
            ),
            "--diff": OwnedOption(
                flags=("--diff",), description="Show per-requirement diffs for delta specs."
            ),
            "--requirements": OwnedOption(
                flags=("--requirements",), description="JSON only: show only requirements."
            ),
            "--no-scenarios": OwnedOption(
                flags=("--no-scenarios",), description="JSON only: exclude scenario content."
            ),
            "--requirement": OwnedOption(
                flags=("-r", "--requirement"), description="JSON only: specific requirement ID."
            ),
            "--store": OwnedOption(
                flags=("--store",), description="Store id to use as the OpenSpec root."
            ),
        },
        refused_options={},
        mcp_allowlist={},
        run_cost=1,
        page_rule=PageRule(flags=(), default_limit=1, max_limit=1, items_per_unit=1),
        timeout=float(DEFAULT_OPENSPEC_COMMAND_TIMEOUT_SECONDS),
    ),
    "openspec status": PassthroughEntry(
        devops_paths=("devops openspec status",),
        runner=OpenSpecTool.run,
        mode="read",
        owned_options={
            "--change": OwnedOption(
                flags=("--change",), description="Change name to show status for."
            ),
            "--all": OwnedOption(
                flags=("--all",), description="Show status for all active changes."
            ),
            "--schema": OwnedOption(flags=("--schema",), description="Schema override."),
            "--json": OwnedOption(flags=("--json",), description="Output as JSON."),
            "--store": OwnedOption(
                flags=("--store",), description="Store id to use as the OpenSpec root."
            ),
        },
        refused_options={},
        mcp_allowlist={},
        run_cost=1,
        page_rule=PageRule(flags=(), default_limit=1, max_limit=1, items_per_unit=1),
        timeout=float(DEFAULT_OPENSPEC_COMMAND_TIMEOUT_SECONDS),
    ),
    "openspec instructions": PassthroughEntry(
        devops_paths=("devops openspec instructions",),
        runner=OpenSpecTool.run,
        mode="read",
        owned_options={
            "--change": OwnedOption(flags=("--change",), description="Change name."),
            "--schema": OwnedOption(flags=("--schema",), description="Schema override."),
            "--json": OwnedOption(flags=("--json",), description="Output as JSON."),
            "--store": OwnedOption(
                flags=("--store",), description="Store id to use as the OpenSpec root."
            ),
        },
        refused_options={},
        mcp_allowlist={},
        run_cost=1,
        page_rule=PageRule(flags=(), default_limit=1, max_limit=1, items_per_unit=1),
        timeout=float(DEFAULT_OPENSPEC_COMMAND_TIMEOUT_SECONDS),
    ),
    "gh repo view": _gh_entry(
        "devops gh repo view",
        mode="read",
        owned_options={
            "--branch": OwnedOption(
                flags=("-b", "--branch"), description="View a specific branch of the repository."
            ),
            **_OUTPUT_OWNED,
        },
        mcp_allowlist={
            "--branch": McpOptionRule(arity=1, max_length=200, description="Git branch name."),
            **_OUTPUT_MCP,
        },
    ),
    "gh repo list": _gh_entry(
        "devops gh repo list",
        mode="read",
        owned_options={
            "--archived": OwnedOption(
                flags=("--archived",), description="Show only archived repositories."
            ),
            "--fork": OwnedOption(flags=("--fork",), description="Show only forks."),
            "--language": OwnedOption(
                flags=("-l", "--language"), description="Filter by primary coding language."
            ),
            "--limit": OwnedOption(
                flags=("-L", "--limit"), description="Maximum number of repositories to list."
            ),
            "--no-archived": OwnedOption(
                flags=("--no-archived",), description="Omit archived repositories."
            ),
            "--source": OwnedOption(
                flags=("--source",), description="Show only non-fork repositories."
            ),
            "--topic": OwnedOption(flags=("--topic",), description="Filter by repository topic."),
            "--visibility": OwnedOption(
                flags=("--visibility",), description="Filter by repository visibility."
            ),
            **_OUTPUT_OWNED,
        },
        mcp_allowlist={
            "--archived": McpOptionRule(arity=0, max_value=1, description="Archived filter."),
            "--fork": McpOptionRule(arity=0, max_value=1, description="Fork filter."),
            "--language": McpOptionRule(arity=1, max_length=64, description="Language filter."),
            "--limit": McpOptionRule(
                arity=1, max_value=DEFAULT_GH_REST_PER_PAGE, description="Max repositories."
            ),
            "--no-archived": McpOptionRule(arity=0, max_value=1, description="Exclude archived."),
            "--source": McpOptionRule(arity=0, max_value=1, description="Non-forks only."),
            "--topic": McpOptionRule(arity=1, max_length=128, description="Topic filter."),
            "--visibility": McpOptionRule(arity=1, max_length=32, description="Visibility filter."),
            **_OUTPUT_MCP,
        },
        page_rule=_LIMIT_PAGE_RULE,
    ),
    "gh repo edit": _gh_entry(
        "devops gh repo edit",
        mode="write",
        owned_options=_GH_REPO_EDIT_OWNED,
        mcp_allowlist={
            "--description": McpOptionRule(
                arity=1, max_length=512, description="Repository description."
            ),
            "--homepage": McpOptionRule(
                arity=1, max_length=512, description="Repository homepage URL."
            ),
            "--default-branch": McpOptionRule(
                arity=1, max_length=200, description="Default branch name."
            ),
        },
    ),
    "gh repo archive": _gh_entry(
        "devops gh repo archive",
        mode="write",
        owned_options={
            "--yes": OwnedOption(flags=("-y", "--yes"), description="Skip confirmation prompt."),
        },
        mcp_allowlist={
            "--yes": McpOptionRule(arity=0, max_value=1, description="Skip confirmation prompt."),
        },
    ),
    "gh repo unarchive": _gh_entry(
        "devops gh repo unarchive",
        mode="write",
        owned_options={
            "--yes": OwnedOption(flags=("-y", "--yes"), description="Skip confirmation prompt."),
        },
        mcp_allowlist={
            "--yes": McpOptionRule(arity=0, max_value=1, description="Skip confirmation prompt."),
        },
    ),
    "gh repo rename": _gh_entry(
        "devops gh repo rename",
        mode="write",
        owned_options={
            **_REPO_OWNED,
            "--yes": OwnedOption(flags=("-y", "--yes"), description="Skip confirmation prompt."),
        },
        mcp_allowlist={
            **_REPO_MCP,
            "--yes": McpOptionRule(arity=0, max_value=1, description="Skip confirmation prompt."),
        },
    ),
    "gh repo autolink list": _gh_entry(
        "devops gh repo autolink list",
        mode="read",
        owned_options={**_REPO_OWNED, **_OUTPUT_OWNED},
        mcp_allowlist={**_REPO_MCP, **_OUTPUT_MCP},
    ),
    "gh repo autolink view": _gh_entry(
        "devops gh repo autolink view",
        mode="read",
        owned_options={**_REPO_OWNED, **_OUTPUT_OWNED},
        mcp_allowlist={**_REPO_MCP, **_OUTPUT_MCP},
    ),
    "gh repo autolink create": _gh_entry(
        "devops gh repo autolink create",
        mode="write",
        owned_options={
            **_REPO_OWNED,
            "--numeric": OwnedOption(
                flags=("-n", "--numeric"), description="Mark autolink reference as numeric."
            ),
        },
        mcp_allowlist={
            **_REPO_MCP,
            "--numeric": McpOptionRule(arity=0, max_value=1, description="Numeric autolink."),
        },
    ),
    "gh repo autolink delete": _gh_entry(
        "devops gh repo autolink delete",
        mode="write",
        owned_options={
            **_REPO_OWNED,
            "--yes": OwnedOption(flags=("--yes",), description="Confirm deletion without prompt."),
        },
        mcp_allowlist={
            **_REPO_MCP,
            "--yes": McpOptionRule(arity=0, max_value=1, description="Confirm deletion."),
        },
    ),
    "gh repo deploy-key list": _gh_entry(
        "devops gh repo deploy-key list",
        mode="read",
        owned_options={**_REPO_OWNED, **_OUTPUT_OWNED},
        mcp_allowlist={**_REPO_MCP, **_OUTPUT_MCP},
    ),
    "gh repo deploy-key add": _gh_entry(
        "devops gh repo deploy-key add",
        mode="write",
        owned_options={
            **_REPO_OWNED,
            "--allow-write": OwnedOption(
                flags=("-w", "--allow-write"), description="Allow write access for deploy key."
            ),
            "--title": OwnedOption(flags=("-t", "--title"), description="Title of the deploy key."),
        },
        mcp_allowlist={
            **_REPO_MCP,
            "--allow-write": McpOptionRule(arity=0, max_value=1, description="Allow write."),
            "--title": McpOptionRule(arity=1, max_length=200, description="Deploy key title."),
        },
    ),
    "gh repo deploy-key delete": _gh_entry(
        "devops gh repo deploy-key delete",
        mode="write",
        owned_options=_REPO_OWNED,
        mcp_allowlist=_REPO_MCP,
    ),
    "gh ruleset list": _gh_entry(
        "devops gh ruleset list",
        mode="read",
        owned_options={
            **_REPO_OWNED,
            "--limit": OwnedOption(
                flags=("-L", "--limit"), description="Maximum number of rulesets to list."
            ),
            "--org": OwnedOption(
                flags=("-o", "--org"), description="List organization-wide rulesets."
            ),
            "--parents": OwnedOption(
                flags=("-p", "--parents"), description="Include inherited higher-level rulesets."
            ),
        },
        mcp_allowlist={
            **_REPO_MCP,
            "--limit": McpOptionRule(
                arity=1, max_value=DEFAULT_GH_REST_PER_PAGE, description="Max rulesets."
            ),
            "--org": McpOptionRule(arity=1, max_length=200, description="GitHub org login."),
            "--parents": McpOptionRule(
                arity=0, max_value=1, description="Include inherited rulesets."
            ),
        },
        page_rule=_LIMIT_PAGE_RULE,
    ),
    "gh ruleset view": _gh_entry(
        "devops gh ruleset view",
        mode="read",
        owned_options={
            **_REPO_OWNED,
            "--org": OwnedOption(
                flags=("-o", "--org"), description="Organization name for org-level ruleset."
            ),
            "--parents": OwnedOption(
                flags=("-p", "--parents"), description="Include inherited higher-level rulesets."
            ),
        },
        mcp_allowlist={
            **_REPO_MCP,
            "--org": McpOptionRule(arity=1, max_length=200, description="GitHub org login."),
            "--parents": McpOptionRule(
                arity=0, max_value=1, description="Include inherited rulesets."
            ),
        },
    ),
    "gh ruleset check": _gh_entry(
        "devops gh ruleset check",
        mode="read",
        owned_options={
            **_REPO_OWNED,
            "--default": OwnedOption(
                flags=("--default",), description="Check rules on default branch."
            ),
        },
        mcp_allowlist={
            **_REPO_MCP,
            "--default": McpOptionRule(arity=0, max_value=1, description="Default branch check."),
        },
    ),
    "gh variable list": _gh_entry(
        "devops gh variable list",
        mode="read",
        owned_options={
            **_REPO_OWNED,
            "--env": OwnedOption(
                flags=("-e", "--env"), description="List variables for an environment."
            ),
            "--org": OwnedOption(
                flags=("-o", "--org"), description="List variables for an organization."
            ),
            **_OUTPUT_OWNED,
        },
        mcp_allowlist={
            **_REPO_MCP,
            "--env": McpOptionRule(arity=1, max_length=200, description="Environment name."),
            "--org": McpOptionRule(arity=1, max_length=200, description="GitHub org login."),
            **_OUTPUT_MCP,
        },
    ),
    "gh variable get": _gh_entry(
        "devops gh variable get",
        mode="read",
        owned_options={
            **_REPO_OWNED,
            "--env": OwnedOption(
                flags=("-e", "--env"), description="Get variable for an environment."
            ),
            "--org": OwnedOption(
                flags=("-o", "--org"), description="Get variable for an organization."
            ),
            **_OUTPUT_OWNED,
        },
        mcp_allowlist={
            **_REPO_MCP,
            "--env": McpOptionRule(arity=1, max_length=200, description="Environment name."),
            "--org": McpOptionRule(arity=1, max_length=200, description="GitHub org login."),
            **_OUTPUT_MCP,
        },
    ),
    "gh variable set": _gh_entry(
        "devops gh variable set",
        mode="write",
        owned_options={
            **_REPO_OWNED,
            "--body": OwnedOption(flags=("-b", "--body"), description="Value for the variable."),
            "--env": OwnedOption(
                flags=("-e", "--env"), description="Set deployment environment variable."
            ),
            "--env-file": OwnedOption(
                flags=("-f", "--env-file"), description="Load variables from a dotenv file."
            ),
            "--org": OwnedOption(flags=("-o", "--org"), description="Set organization variable."),
            "--repos": OwnedOption(
                flags=("-r", "--repos"),
                description="Repositories allowed access to an organization variable.",
            ),
            "--visibility": OwnedOption(
                flags=("-v", "--visibility"),
                description="Organization variable visibility: all, private, or selected.",
            ),
        },
        mcp_allowlist={
            **_REPO_MCP,
            "--env": McpOptionRule(arity=1, max_length=200, description="Environment name."),
            "--org": McpOptionRule(arity=1, max_length=200, description="GitHub org login."),
            "--visibility": McpOptionRule(
                arity=1, max_length=32, description="Organization visibility."
            ),
        },
    ),
    "gh variable delete": _gh_entry(
        "devops gh variable delete",
        mode="write",
        owned_options={
            **_REPO_OWNED,
            "--env": OwnedOption(
                flags=("-e", "--env"), description="Delete variable from an environment."
            ),
            "--org": OwnedOption(
                flags=("-o", "--org"), description="Delete variable from an organization."
            ),
        },
        mcp_allowlist={
            **_REPO_MCP,
            "--env": McpOptionRule(arity=1, max_length=200, description="Environment name."),
            "--org": McpOptionRule(arity=1, max_length=200, description="GitHub org login."),
        },
    ),
    "gh org list": _gh_entry(
        "devops gh org list",
        mode="read",
        owned_options={
            "--limit": OwnedOption(
                flags=("-L", "--limit"), description="Maximum number of organizations to list."
            ),
        },
        mcp_allowlist={
            "--limit": McpOptionRule(
                arity=1, max_value=DEFAULT_GH_REST_PER_PAGE, description="Max organizations."
            ),
        },
        page_rule=_LIMIT_PAGE_RULE,
    ),
    "gh pr list": _gh_entry(
        "devops gh pr list",
        mode="read",
        owned_options={
            "--state": OwnedOption(flags=("-s", "--state"), description="Filter by PR state."),
            "--limit": OwnedOption(flags=("-L", "--limit"), description="Maximum PRs to list."),
            "--author": OwnedOption(flags=("-A", "--author"), description="Filter by author."),
            "--assignee": OwnedOption(
                flags=("-a", "--assignee"), description="Filter by assignee."
            ),
            "--label": OwnedOption(flags=("-l", "--label"), description="Filter by label."),
            "--draft": OwnedOption(flags=("-d", "--draft"), description="Filter by draft state."),
            "--app": OwnedOption(flags=("--app",), description="Filter by GitHub App author."),
            "--search": OwnedOption(flags=("-S", "--search"), description="Search query."),
            "--head": OwnedOption(flags=("-H", "--head"), description="Filter by head branch."),
            "--base": OwnedOption(flags=("-B", "--base"), description="Filter by base branch."),
            **_OUTPUT_OWNED,
            **_REPO_OWNED,
        },
        mcp_allowlist={
            "--state": McpOptionRule(arity=1, max_length=32, description="PR state."),
            "--limit": McpOptionRule(
                arity=1, max_value=DEFAULT_GH_REST_PER_PAGE, description="Max pull requests."
            ),
            "--author": McpOptionRule(arity=1, max_length=200, description="PR author login."),
            "--assignee": McpOptionRule(arity=1, max_length=200, description="PR assignee login."),
            "--label": McpOptionRule(arity=1, max_length=200, description="Label filter."),
            "--draft": McpOptionRule(arity=0, max_value=1, description="Draft filter."),
            "--app": McpOptionRule(arity=1, max_length=200, description="GitHub App slug."),
            "--search": McpOptionRule(arity=1, max_length=512, description="Search query."),
            "--head": McpOptionRule(arity=1, max_length=200, description="Head branch name."),
            "--base": McpOptionRule(arity=1, max_length=200, description="Base branch name."),
            **_OUTPUT_MCP,
            **_REPO_MCP,
        },
        page_rule=_LIMIT_PAGE_RULE,
    ),
    "gh pr diff": _gh_entry(
        "devops gh pr diff",
        mode="read",
        owned_options={
            "--color": OwnedOption(flags=("--color",), description="Use color in diff output."),
            "--name-only": OwnedOption(
                flags=("--name-only",), description="Display only names of changed files."
            ),
            "--patch": OwnedOption(flags=("--patch",), description="Display diff in patch format."),
            "--exclude": OwnedOption(
                flags=("-e", "--exclude"), description="Exclude files matching glob patterns."
            ),
            **_REPO_OWNED,
        },
        refused_options={
            **_READ_REFUSED_OPTIONS,
            "--allow-escape-sequences": (
                "Terminal escape sequences are refused in agent diff output."
            ),
        },
        mcp_allowlist={
            "--color": McpOptionRule(arity=1, max_length=32, description="Color mode."),
            "--name-only": McpOptionRule(arity=0, max_value=1, description="Names only."),
            "--patch": McpOptionRule(arity=0, max_value=1, description="Patch format."),
            "--exclude": McpOptionRule(
                arity=1, max_length=200, description="Exclude glob pattern."
            ),
            **_REPO_MCP,
        },
    ),
    "gh pr checks": _gh_entry(
        "devops gh pr checks",
        mode="read",
        owned_options={
            "--required": OwnedOption(
                flags=("--required",), description="Only show checks that are required."
            ),
            **_OUTPUT_OWNED,
            **_REPO_OWNED,
        },
        refused_options={
            **_READ_REFUSED_OPTIONS,
            "--watch": "Use `devops pr monitor <number>` to wait for checks to finish.",
            "--fail-fast": "Use `devops pr monitor <number>` to wait for checks to finish.",
            "--interval": "Use `devops pr monitor <number>` to wait for checks to finish.",
        },
        mcp_allowlist={
            "--required": McpOptionRule(arity=0, max_value=1, description="Only required checks."),
            **_OUTPUT_MCP,
            **_REPO_MCP,
        },
    ),
    "gh issue list": _gh_entry(
        "devops gh issue list",
        mode="read",
        owned_options={
            "--state": OwnedOption(flags=("-s", "--state"), description="Filter by issue state."),
            "--author": OwnedOption(flags=("-A", "--author"), description="Filter by author."),
            "--assignee": OwnedOption(
                flags=("-a", "--assignee"), description="Filter by assignee."
            ),
            "--mention": OwnedOption(flags=("--mention",), description="Filter by mentioned user."),
            "--app": OwnedOption(flags=("--app",), description="Filter by GitHub App author."),
            "--type": OwnedOption(flags=("--type",), description="Filter by issue type."),
            "--milestone": OwnedOption(
                flags=("-m", "--milestone"), description="Filter by milestone."
            ),
            "--label": OwnedOption(flags=("-l", "--label"), description="Filter by label."),
            "--search": OwnedOption(flags=("-S", "--search"), description="Search query."),
            "--limit": OwnedOption(flags=("-L", "--limit"), description="Maximum issues to list."),
            **_OUTPUT_OWNED,
            **_REPO_OWNED,
        },
        mcp_allowlist={
            "--state": McpOptionRule(arity=1, max_length=32, description="Issue state."),
            "--author": McpOptionRule(arity=1, max_length=200, description="Issue author login."),
            "--assignee": McpOptionRule(
                arity=1, max_length=200, description="Issue assignee login."
            ),
            "--mention": McpOptionRule(arity=1, max_length=200, description="Mentioned login."),
            "--app": McpOptionRule(arity=1, max_length=200, description="GitHub App slug."),
            "--type": McpOptionRule(arity=1, max_length=200, description="Issue type."),
            "--milestone": McpOptionRule(arity=1, max_length=200, description="Milestone name."),
            "--label": McpOptionRule(arity=1, max_length=200, description="Label filter."),
            "--search": McpOptionRule(arity=1, max_length=512, description="Search query."),
            "--limit": McpOptionRule(
                arity=1, max_value=DEFAULT_GH_REST_PER_PAGE, description="Max issues."
            ),
            **_OUTPUT_MCP,
            **_REPO_MCP,
        },
        page_rule=_LIMIT_PAGE_RULE,
    ),
}


def gh_output_flags(
    *,
    json_fields: str | None = None,
    jq_expr: str | None = None,
    template: str | None = None,
) -> list[str]:
    """Assemble common `gh` `--json`, `--jq`, and `--template` output formatting flags."""
    flags: list[str] = []
    if json_fields:
        flags.extend(["--json", json_fields])
    if jq_expr:
        flags.extend(["--jq", jq_expr])
    if template:
        flags.extend(["--template", template])
    return flags


def validate_owner_repo(value: str) -> str:
    """Validate that `value` is `OWNER/REPO` with no scheme or host (#8891)."""
    owner = value.partition("/")[0]
    if not is_repository_name(value) or "." in owner:
        raise ValidationError(
            "Target repository must be in OWNER/REPO format (no host or URL scheme).",
            field="repo",
        )
    return value


def owner_repo_option_callback(
    _ctx: typer.Context | None,
    _param: Any,
    value: str | None,
) -> str | None:
    """Typer callback refusing host-qualified or URL `-R/--repo` values with exit 2 (#8891)."""
    if value is None:
        return None
    try:
        return validate_owner_repo(value)
    except ValidationError as exc:
        raise typer.BadParameter(str(exc), param_hint="'--repo' / '-R'") from exc


def _refuse_other_api_host(arg: str, *, host_only: bool) -> None:
    """Raise `typer.BadParameter` for a URL in `arg` whose scheme is not https or whose host is not
    `api.github.com` (#8891). With `host_only`, `arg` is a URL only when it names a host, so that a
    header value such as `Accept: application/json`, which `urlsplit` reads as the scheme
    `accept`, passes (#9205)."""
    split = urlsplit(arg.strip())
    if not (split.netloc if host_only else split.scheme or split.netloc):
        return
    if split.scheme.lower() != "https" or (split.hostname or "").lower() != "api.github.com":
        raise typer.BadParameter(
            "Only api.github.com endpoints are allowed.",
            param_hint="'endpoint'",
        )


def validate_gh_api_request(endpoint: str, extra_args: tuple[str, ...] | list[str]) -> None:
    """Refuse `gh api --hostname` or URL endpoints targeting any host except `api.github.com` (#8891).

    The endpoint gets the full URL check. An extra argument gets it only when it names a host
    (`http://host`, `https://host` or `//host`), so a header value passes (#9205)."""
    for arg in (endpoint, *extra_args):
        if arg == "--hostname" or arg.startswith("--hostname="):
            raise typer.BadParameter(
                "Custom GitHub hosts via --hostname are refused.",
                param_hint="'--hostname'",
            )
    _refuse_other_api_host(endpoint, host_only=False)
    for arg in extra_args:
        _refuse_other_api_host(arg, host_only=True)


def get_passthrough_entry(tool_path: str) -> PassthroughEntry:
    """Return the registered entry for `tool_path`."""
    return REGISTRY[tool_path]


_INTAKE_RUN: Final[contextvars.ContextVar[bool]] = contextvars.ContextVar(
    "devops_cli_intake_run", default=False
)


def _duplicate_run_state_path() -> Path:
    """Path holding per-run duplicate close count and intake-flagged issues (#8345)."""
    cache_home = Path(os.environ.get("XDG_CACHE_HOME") or (Path.home() / ".cache"))
    run_id = os.environ.get("DEVOPS_AGENT_RUN_ID") or f"ppid-{os.getppid()}"
    safe_id = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in run_id)
    return cache_home / "devops-cli" / "passthrough-runs" / f"{safe_id}.json"


def _load_duplicate_run_state(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"duplicate_closes": 0, "intake_flagged": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return {"duplicate_closes": 0, "intake_flagged": []}
    closes = data.get("duplicate_closes", 0)
    flagged = data.get("intake_flagged", [])
    return {
        "duplicate_closes": closes if isinstance(closes, int) else 0,
        "intake_flagged": [n for n in flagged if isinstance(n, int)]
        if isinstance(flagged, list)
        else [],
    }


def _save_duplicate_run_state(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state), encoding="utf-8")


@contextlib.contextmanager
def intake_run_context() -> Iterator[None]:
    """Mark commands inside this context as running during intake (#8345)."""
    token = _INTAKE_RUN.set(True)
    try:
        yield
    finally:
        _INTAKE_RUN.reset(token)


def record_intake_flagged_issue(number: int) -> None:
    """Record `number` as flagged by intake during this run so it cannot close (#8345)."""
    path = _duplicate_run_state_path()
    state = _load_duplicate_run_state(path)
    flagged = state["intake_flagged"]
    if number not in flagged:
        flagged.append(number)
        _save_duplicate_run_state(path, state)


def require_duplicate_close_slot(number: int) -> None:
    """Ensure `number` was not flagged in this intake run and run count is under 20 (#8345)."""
    if _INTAKE_RUN.get():
        raise ValidationError(
            "Cannot close a duplicate during the intake run that flagged it (#2223).",
            field="reason",
        )
    state = _load_duplicate_run_state(_duplicate_run_state_path())
    if number in state["intake_flagged"]:
        raise ValidationError(
            f"Issue #{number} was flagged by intake in this run; close in a later step (#2223).",
            field="number",
        )
    closes = state["duplicate_closes"]
    if closes >= CONST_ROADMAP_CONSOLIDATE_MAX_LIMIT:
        raise ValidationError(
            f"Duplicate close run limit ({CONST_ROADMAP_CONSOLIDATE_MAX_LIMIT}) reached (#8345).",
            field="reason",
        )


def record_duplicate_close() -> int:
    """Record one completed duplicate close in this run and return the updated count (#8345)."""
    path = _duplicate_run_state_path()
    state = _load_duplicate_run_state(path)
    state["duplicate_closes"] = state["duplicate_closes"] + 1
    _save_duplicate_run_state(path, state)
    return int(state["duplicate_closes"])


def require_passthrough_write_access(tool_path: str) -> None:
    """Refuse an agent caller on registered write pass-through commands before building requests (#5323)."""
    entry = get_passthrough_entry(tool_path)
    if entry.mode != "write" or not is_agent_caller():
        return
    raise GitHubOperationError(
        ERRORS.git.gh_passthrough_agent_refused.format(
            tool_path=tool_path,
            devops_path=entry.devops_paths[0],
        ),
        operation="passthrough_write_guard",
        details={"tool_path": tool_path, "mode": entry.mode},
    )


__all__ = [
    "GROUP_TOOLS",
    "NEVER_WRAPPED",
    "REGISTRY",
    "McpOptionRule",
    "OwnedOption",
    "PageRule",
    "PassthroughEntry",
    "PassthroughRunner",
    "ToolMode",
    "get_passthrough_entry",
    "gh_output_flags",
    "intake_run_context",
    "owner_repo_option_callback",
    "record_duplicate_close",
    "record_intake_flagged_issue",
    "require_duplicate_close_slot",
    "require_passthrough_write_access",
    "validate_gh_api_request",
    "validate_owner_repo",
]
