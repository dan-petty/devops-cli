"""Sample repositories for the agent access report: one for each risk, and a safe one.

`SampleGitHub` answers the reads of the report as the REST API of GitHub does, from these samples.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import unquote, urlsplit

from devops_cli.exceptions.git import GitHubNotFoundError, GitHubOperationError

READ_ONLY_CI = """
on: [pull_request]
permissions:
  contents: read
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - run: make test
"""

AGENT_ON_COMMENTS = """
on:
  issue_comment:
    types: [created]
jobs:
  answer:
    runs-on: ubuntu-latest
    permissions:
      contents: write
      pull-requests: write
    steps:
      - uses: anthropics/claude-code-action@v1
        with:
          allowed_non_write_users: "*"
"""

LABEL_ON_OUTSIDE_PULL_REQUEST = """
on: pull_request_target
permissions:
  pull-requests: write
jobs:
  label:
    runs-on: ubuntu-latest
    steps:
      - run: gh pr edit --add-label triage
"""


def pull_request_rule(
    approvals: int = 0, *, code_owners: bool = False, **more: Any
) -> dict[str, Any]:
    """One `pull_request` rule as GitHub lists it for a branch."""
    return {
        "type": "pull_request",
        "ruleset_id": 1,
        "parameters": {
            "required_approving_review_count": approvals,
            "require_code_owner_review": code_owners,
            **more,
        },
    }


@dataclass
class SampleRepository:
    """What GitHub holds of one sample. A None for `bypass` or `protection` means that GitHub
    hides it from this account."""

    files: dict[str, str]
    rules: list[dict[str, Any]] = field(default_factory=list)
    links: tuple[str, ...] = ()
    bypass: list[dict[str, Any]] | None = field(default_factory=list)
    classic: bool = False
    protection: dict[str, Any] | None = None
    owner_type: str = "Organization"
    truncated: bool = False


class SampleGitHub:
    """The REST reads of the report, answered from samples. It refuses every other method."""

    def __init__(self, **samples: SampleRepository) -> None:
        self.samples = {f"example/{name}": sample for name, sample in samples.items()}
        self.reads: list[str] = []

    def rest(self, method: str, path: str) -> Any:
        assert method == "GET", f"the report sent {method} {path}"
        self.reads.append(path)
        parts = unquote(urlsplit(path).path).strip("/").split("/")
        name, tail = "/".join(parts[1:3]), parts[3:]
        sample = self.samples.get(name)
        if sample is None:
            raise GitHubNotFoundError("HTTP 404", operation="rest")
        match tail:
            case []:
                return _facts(name, sample)
            case ["git", "trees", "main"]:
                return _tree(sample)
            case ["contents", *rest]:
                return _contents(sample, "/".join(rest))
            case ["rules", "branches", "main"]:
                return sample.rules
            case ["rulesets", _]:
                return {} if sample.bypass is None else {"bypass_actors": sample.bypass}
            case ["branches", "main"]:
                return {"protection": {"enabled": sample.classic}}
            case ["branches", "main", "protection"] if sample.protection is not None:
                return sample.protection
        raise GitHubOperationError("HTTP 403", operation="rest")


def _facts(name: str, sample: SampleRepository) -> dict[str, Any]:
    return {
        "full_name": name,
        "default_branch": "main",
        "owner": {"login": "example", "type": sample.owner_type},
    }


def _tree(sample: SampleRepository) -> dict[str, Any]:
    entries = [{"path": p, "type": "blob", "mode": "100644"} for p in sample.files]
    entries += [{"path": p, "type": "blob", "mode": "120000"} for p in sample.links]
    return {"truncated": sample.truncated, "tree": entries}


def _contents(sample: SampleRepository, path: str) -> dict[str, Any]:
    encoded = base64.b64encode(sample.files[path].encode()).decode()
    return {"type": "file", "encoding": "base64", "content": encoded}


def safe_repository() -> SampleRepository:
    """Agent files with an owner whose review is required, and workflows that only read."""
    return SampleRepository(
        files={
            "AGENTS.md": "Run the tests before you push.\n",
            ".mcp.json": "{}",
            ".github/CODEOWNERS": "* @example/platform\n",
            ".github/workflows/ci.yml": READ_ONLY_CI,
        },
        links=("CLAUDE.md",),
        rules=[pull_request_rule(1, code_owners=True)],
    )
