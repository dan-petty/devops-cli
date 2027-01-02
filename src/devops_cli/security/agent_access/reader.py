"""Reads a repository through the GitHub API. It sends only GET requests, clones nothing and runs
nothing that the repository holds."""

from __future__ import annotations

import base64
import binascii
import tempfile
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any, Final, Protocol
from urllib.parse import quote

from devops_cli.exceptions.git import GitHubNotFoundError, GitHubOperationError
from devops_cli.exceptions.tools import ToolExecutionError
from devops_cli.security.agent_access.agent_files import agent_files
from devops_cli.security.agent_access.approval import (
    CODEOWNERS_PATHS,
    MergeRules,
    OwnerLine,
    parse_codeowners,
    rules_from_protection,
    rules_from_rulesets,
    strictest,
)
from devops_cli.security.agent_access.findings import RepositoryAccess, ScanHit
from devops_cli.security.agent_access.workflow_reach import WorkflowReach, read_workflow

_WORKFLOW_FOLDER: Final[str] = ".github/workflows/"
_WORKFLOW_SUFFIXES: Final[tuple[str, ...]] = (".yml", ".yaml")
_BLOB: Final[str] = "blob"
_LINK_MODE: Final[str] = "120000"
# A repository with more agent files than this gets a line that says how many were not scanned.
_MAX_SCANNED_FILES: Final[int] = 200

type TextScan = Callable[[str, str], Sequence[ScanHit]]
type WorkflowScan = Callable[[Path], Sequence[ScanHit]]


class GitHubReads(Protocol):
    """The one call that the reader makes to GitHub."""

    def rest(self, method: str, path: str) -> Any: ...


class RepositoryReader:
    """Reads what the report needs of a repository. The two scans are those of devops-cli."""

    def __init__(
        self, session: GitHubReads, *, scan_text: TextScan, scan_workflows: WorkflowScan
    ) -> None:
        self._session = session
        self._scan_text = scan_text
        self._scan_workflows = scan_workflows

    def read(self, repository: str) -> RepositoryAccess:
        """The access facts of `repository` on its default branch."""
        facts = self._get(f"/repos/{quote(repository, safe='/')}")
        name, branch = str(facts["full_name"]), str(facts["default_branch"])
        unread: list[str] = []
        tree = self._tree(name, branch, unread)
        files = agent_files(tree)
        workflows = self._workflows(name, branch, tree)
        owners = self._owners(name, branch, tree)
        return RepositoryAccess(
            name=name,
            branch=branch,
            files=files,
            owners=owners,
            rules=self._rules(name, branch, unread),
            workflows=_reaches(workflows, unread),
            hidden_text=self._hidden_text(name, branch, [p for p in files if tree[p]], unread),
            workflow_scan=self._scan_of(workflows, unread),
            one_owner=_has_one_owner(facts, owners),
            unread=tuple(unread),
        )

    def _get(self, path: str) -> Any:
        return self._session.rest("GET", path)

    def _tree(self, name: str, branch: str, unread: list[str]) -> dict[str, bool]:
        """Each file of the branch, and whether it is a real file and not a link to one."""
        answer = self._get(f"/repos/{name}/git/trees/{quote(branch, safe='')}?recursive=1")
        if answer.get("truncated"):
            unread.append("GitHub cut the list of files, so an agent file can be missing.")
        return {
            str(entry["path"]): entry.get("mode") != _LINK_MODE
            for entry in answer["tree"]
            if entry.get("type") == _BLOB
        }

    def _text(self, name: str, branch: str, path: str) -> str | None:
        """The text of a file, or None when it is no text that GitHub sends whole."""
        answer = self._get(
            f"/repos/{name}/contents/{quote(path, safe='/')}?ref={quote(branch, safe='')}"
        )
        if not isinstance(answer, Mapping) or answer.get("encoding") != "base64":
            return None
        try:
            return base64.b64decode(str(answer.get("content", ""))).decode("utf-8")
        except binascii.Error, UnicodeDecodeError:
            return None

    def _owners(self, name: str, branch: str, tree: Mapping[str, bool]) -> tuple[OwnerLine, ...]:
        path = next((candidate for candidate in CODEOWNERS_PATHS if candidate in tree), None)
        text = self._text(name, branch, path) if path else None
        return parse_codeowners(text) if text else ()

    def _rules(self, name: str, branch: str, unread: list[str]) -> MergeRules:
        """The rulesets that apply to the branch and its classic protection, together."""
        escaped = quote(branch, safe="")
        rulesets = self._get(f"/repos/{name}/rules/branches/{escaped}?per_page=100")
        rules = rules_from_rulesets(rulesets)
        self._note_bypass(name, rulesets, unread)
        classic = self._get(f"/repos/{name}/branches/{escaped}").get("protection") or {}
        if not classic.get("enabled"):
            return rules
        try:
            settings = self._get(f"/repos/{name}/branches/{escaped}/protection")
        except GitHubOperationError:
            reason = "The branch has classic protection, which only an administrator can read."
            unread.append(reason)
            return strictest(rules, MergeRules(unread=(reason,)))
        return strictest(rules, rules_from_protection(settings))

    def _note_bypass(
        self, name: str, rulesets: Sequence[Mapping[str, Any]], unread: list[str]
    ) -> None:
        """Say when GitHub hides who can skip a ruleset, or shows that somebody can."""
        for number in sorted(
            {int(rule["ruleset_id"]) for rule in rulesets if "ruleset_id" in rule}
        ):
            try:
                actors = self._get(f"/repos/{name}/rulesets/{number}").get("bypass_actors")
            except GitHubOperationError:
                actors = None
            if actors is None:
                unread.append("GitHub does not show who can skip the merge rules.")
                return
            if actors:
                unread.append(f"{len(actors)} bypass entries can skip a merge rule.")

    def _workflows(self, name: str, branch: str, tree: Mapping[str, bool]) -> dict[str, str]:
        paths = [
            path
            for path in tree
            if path.startswith(_WORKFLOW_FOLDER)
            and path.endswith(_WORKFLOW_SUFFIXES)
            and "/" not in path.removeprefix(_WORKFLOW_FOLDER)
        ]
        texts = {path: self._text(name, branch, path) for path in sorted(paths)}
        return {path: text or "" for path, text in texts.items()}

    def _hidden_text(
        self, name: str, branch: str, paths: Sequence[str], unread: list[str]
    ) -> tuple[ScanHit, ...]:
        if len(paths) > _MAX_SCANNED_FILES:
            unread.append(f"{len(paths) - _MAX_SCANNED_FILES} agent files were not scanned.")
        hits: list[ScanHit] = []
        for path in paths[:_MAX_SCANNED_FILES]:
            text = self._text(name, branch, path)
            if text is None:
                unread.append(f"{path} is not text, so the scan did not read it.")
            else:
                hits.extend(self._scan_text(text, path))
        return tuple(hits)

    def _scan_of(self, workflows: Mapping[str, str], unread: list[str]) -> tuple[ScanHit, ...]:
        """The findings of the workflow scan, on a copy of the workflow files alone."""
        if not workflows:
            return ()
        with tempfile.TemporaryDirectory(prefix="devops-agent-access-") as folder:
            for path, text in workflows.items():
                copy = Path(folder) / path
                copy.parent.mkdir(parents=True, exist_ok=True)
                copy.write_text(text, encoding="utf-8")
            try:
                hits = self._scan_workflows(Path(folder))
            except ToolExecutionError as exc:
                unread.append(f"The workflow scan did not run: {exc.message}")
                return ()
            prefix = f"{folder}/"
            return tuple(
                ScanHit(hit.severity, hit.location.removeprefix(prefix), hit.title) for hit in hits
            )


def _reaches(workflows: Mapping[str, str], unread: list[str]) -> tuple[WorkflowReach, ...]:
    reaches: list[WorkflowReach] = []
    for path, text in workflows.items():
        reach = read_workflow(path, text)
        if reach is None:
            unread.append(f"{path} is no workflow that the report can read.")
        else:
            reaches.append(reach)
    return tuple(reaches)


def _has_one_owner(facts: Mapping[str, Any], owners: Sequence[OwnerLine]) -> bool:
    """Whether a personal account holds the repository and CODEOWNERS names nobody else."""
    holder = facts.get("owner") or {}
    names = {owner.lower() for line in owners for owner in line.owners}
    return holder.get("type") == "User" and names <= {f"@{holder.get('login', '')}".lower()}


def read_all(
    reader: RepositoryReader, repositories: Sequence[str]
) -> tuple[tuple[RepositoryAccess, ...], tuple[tuple[str, str], ...]]:
    """Every repository that GitHub lets this account read, and the reason for each other one."""
    read: list[RepositoryAccess] = []
    failed: list[tuple[str, str]] = []
    for repository in dict.fromkeys(repositories):
        try:
            read.append(reader.read(repository))
        except GitHubNotFoundError:
            failed.append((repository, "GitHub shows no such repository to this account."))
        except GitHubOperationError as exc:
            failed.append((repository, exc.message))
    return tuple(read), tuple(failed)
