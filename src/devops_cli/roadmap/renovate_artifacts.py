"""Intake failed Renovate `uv.lock` pull requests into `fix(deps)` roadmap items (#8847).

Scans open pull requests authored by `dan-petty-renovate[bot]` whose `renovate/artifacts`
check run failed with a `uv.lock` conflict, skips pull requests already stamped with the
hidden comment marker, reuses an existing open issue covering the same conflicting package
pair, or files one `fix(deps)` candidate through `devops roadmap intake` and comments the
linked issue URL on the pull request.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Final, Protocol

from devops_cli.github.gh_api_session import GhApiSession
from devops_cli.github.repo_ref import RepoRef
from devops_cli.github.session import GitHubSession
from devops_cli.roadmap.intake.intake import (
    CandidateOutcome,
    NewCandidate,
    intake_candidate,
)
from devops_cli.roadmap.intake.intake_model import IntakeModel, build_intake_model
from devops_cli.roadmap.stores.store import RoadmapStore, get_roadmap_store

RENOVATE_BOT_LOGIN: Final = "dan-petty-renovate[bot]"
RENOVATE_ARTIFACTS_CHECK_NAME: Final = "renovate/artifacts"
RENOVATE_ARTIFACTS_MARKER: Final = "<!-- devops-roadmap-renovate-artifacts -->"
_FAILING_CONCLUSIONS: Final = frozenset({"failure", "timed_out", "action_required"})
_MAX_SUMMARY_CHARS: Final = 60
_MAX_ERROR_CHARS: Final = 4000

# Matches `Because package-a 2.0.0 depends on package-b 3.0.0` or `Because pkg-a==2.0 depends on pkg-b>=3.0`
_BECAUSE_DEPENDS_RE: Final = re.compile(
    r"Because\s+([A-Za-z0-9][A-Za-z0-9._-]*)(?:\s*==\s*|\s+)"
    r"([A-Za-z0-9._+*!~<>=,-]+)\s+depends on\s+"
    r"([A-Za-z0-9][A-Za-z0-9._-]*)(?:\s*==\s*|\s+)?([A-Za-z0-9._+*!~<>=,-]+)?",
    re.IGNORECASE,
)
_FALLBACK_PKG_VER_RE: Final = re.compile(
    r"\b([A-Za-z][A-Za-z0-9._-]{1,60})(?:\s*==\s*|\s+)([0-9][A-Za-z0-9._+-]*)\b"
)
_PEP503_RE: Final = re.compile(r"[-_.]+")


@dataclass(frozen=True)
class PullRequestSummary:
    """Minimal open pull request record needed for Renovate artifact inspection."""

    number: int
    title: str
    url: str
    author_login: str
    head_sha: str


@dataclass(frozen=True)
class CheckRunSummary:
    """Minimal GitHub check-run record for `renovate/artifacts` inspection."""

    name: str
    conclusion: str | None
    output_text: str


@dataclass(frozen=True)
class OpenIssueSummary:
    """Minimal open issue record used to deduplicate conflicting package pairs."""

    number: int
    title: str
    body: str
    url: str


@dataclass(frozen=True)
class ConflictInfo:
    """Extracted conflicting package pair, requested versions, and `uv lock` error text."""

    package_a: str
    version_a: str
    package_b: str
    version_b: str
    error_text: str

    @property
    def packages(self) -> tuple[str, str]:
        return (self.package_a, self.package_b)


@dataclass(frozen=True)
class PullRequestAction:
    """Planned or applied outcome for one failing Renovate pull request."""

    pr_number: int
    pr_url: str
    action: str  # "filed" | "reused" | "skipped_marker" | "dry_run_file" | "dry_run_reuse"
    conflict: ConflictInfo | None = None
    issue_url: str | None = None


@dataclass(frozen=True)
class RenovateArtifactsReport:
    """Result of one `devops roadmap renovate-artifacts` scan."""

    repo: str
    dry_run: bool
    selected: int
    filed: int
    reused: int
    skipped: int
    actions: tuple[PullRequestAction, ...]


class RenovateArtifactsClient(Protocol):
    """GitHub read/write operations needed by `run_renovate_artifacts`."""

    def list_open_pulls(self, repo: str) -> Sequence[PullRequestSummary]: ...

    def list_check_runs(self, repo: str, head_sha: str) -> Sequence[CheckRunSummary]: ...

    def list_issue_comments(self, repo: str, pr_number: int) -> Sequence[str]: ...

    def list_open_issues(self, repo: str) -> Sequence[OpenIssueSummary]: ...

    def comment_on_pr(self, repo: str, pr_number: int, body: str) -> None: ...


class GitHubRenovateArtifactsClient:
    """Live GitHub REST adapter backed by `gh api` by default (#11148) or a given session."""

    def __init__(self, session: GitHubSession | GhApiSession | None = None) -> None:
        self._session: GitHubSession | GhApiSession = session or GhApiSession()

    def list_open_pulls(self, repo: str) -> list[PullRequestSummary]:
        ref = RepoRef(repo)
        raw = self._session.paginate(f"/repos/{ref.owner}/{ref.name}/pulls?state=open&per_page=100")
        pulls: list[PullRequestSummary] = []
        for item in raw:
            if not isinstance(item, Mapping):
                continue
            user = item.get("user")
            head = item.get("head")
            login = str(user.get("login") or "") if isinstance(user, Mapping) else ""
            sha = str(head.get("sha") or "") if isinstance(head, Mapping) else ""
            number = int(item.get("number") or 0)
            if number <= 0 or not sha:
                continue
            pulls.append(
                PullRequestSummary(
                    number=number,
                    title=str(item.get("title") or ""),
                    url=str(item.get("html_url") or ""),
                    author_login=login,
                    head_sha=sha,
                )
            )
        return pulls

    def list_check_runs(self, repo: str, head_sha: str) -> list[CheckRunSummary]:
        ref = RepoRef(repo)
        raw = self._session.paginate(
            f"/repos/{ref.owner}/{ref.name}/commits/{head_sha}/check-runs?per_page=100",
            iterable_key="check_runs",
        )
        runs: list[CheckRunSummary] = []
        for item in raw:
            if not isinstance(item, Mapping):
                continue
            output = item.get("output")
            parts: list[str] = []
            if isinstance(output, Mapping):
                for key in ("title", "summary", "text"):
                    val = output.get(key)
                    if val:
                        parts.append(str(val))
            conclusion = item.get("conclusion")
            runs.append(
                CheckRunSummary(
                    name=str(item.get("name") or ""),
                    conclusion=str(conclusion) if conclusion is not None else None,
                    output_text="\n".join(parts),
                )
            )
        return runs

    def list_issue_comments(self, repo: str, pr_number: int) -> list[str]:
        ref = RepoRef(repo)
        raw = self._session.paginate(
            f"/repos/{ref.owner}/{ref.name}/issues/{pr_number}/comments?per_page=100"
        )
        return [str(item.get("body") or "") for item in raw if isinstance(item, Mapping)]

    def list_open_issues(self, repo: str) -> list[OpenIssueSummary]:
        ref = RepoRef(repo)
        raw = self._session.paginate(
            f"/repos/{ref.owner}/{ref.name}/issues?state=open&per_page=100"
        )
        issues: list[OpenIssueSummary] = []
        for item in raw:
            if not isinstance(item, Mapping) or "pull_request" in item:
                continue
            number = int(item.get("number") or 0)
            if number <= 0:
                continue
            issues.append(
                OpenIssueSummary(
                    number=number,
                    title=str(item.get("title") or ""),
                    body=str(item.get("body") or ""),
                    url=str(item.get("html_url") or ""),
                )
            )
        return issues

    def comment_on_pr(self, repo: str, pr_number: int, body: str) -> None:
        ref = RepoRef(repo)
        self._session.rest(
            "POST",
            f"/repos/{ref.owner}/{ref.name}/issues/{pr_number}/comments",
            body={"body": body},
        )


def normalize_package_name(name: str) -> str:
    """Normalize a Python package name per PEP 503."""
    return _PEP503_RE.sub("-", name.strip()).lower()


def extract_uv_lock_conflict(output_text: str) -> ConflictInfo:
    """Extract the conflicting package pair, requested versions, and `uv lock` error excerpt."""
    trimmed = output_text.strip()
    if len(trimmed) > _MAX_ERROR_CHARS:
        trimmed = trimmed[:_MAX_ERROR_CHARS]

    match = _BECAUSE_DEPENDS_RE.search(trimmed)
    if match is not None:
        pkg_a = match.group(1)
        ver_a = match.group(2)
        pkg_b = match.group(3)
        ver_b = match.group(4) or "unknown"
        return ConflictInfo(
            package_a=pkg_a,
            version_a=ver_a,
            package_b=pkg_b,
            version_b=ver_b,
            error_text=trimmed,
        )

    pairs: list[tuple[str, str]] = []
    seen: set[str] = set()
    for pkg, ver in _FALLBACK_PKG_VER_RE.findall(trimmed):
        norm = normalize_package_name(pkg)
        if norm in ("uv", "python") or norm in seen:
            continue
        seen.add(norm)
        pairs.append((pkg, ver))
        if len(pairs) == 2:
            break
    if len(pairs) >= 2:
        return ConflictInfo(
            package_a=pairs[0][0],
            version_a=pairs[0][1],
            package_b=pairs[1][0],
            version_b=pairs[1][1],
            error_text=trimmed,
        )
    if len(pairs) == 1:
        return ConflictInfo(
            package_a=pairs[0][0],
            version_a=pairs[0][1],
            package_b="uv.lock",
            version_b="unknown",
            error_text=trimmed,
        )
    return ConflictInfo(
        package_a="uv.lock",
        version_a="unknown",
        package_b="dependencies",
        version_b="unknown",
        error_text=trimmed,
    )


def _find_failing_uv_lock_check(runs: Sequence[CheckRunSummary]) -> CheckRunSummary | None:
    for run in runs:
        if run.name != RENOVATE_ARTIFACTS_CHECK_NAME:
            continue
        if (run.conclusion or "").lower() not in _FAILING_CONCLUSIONS:
            continue
        if "uv.lock" in run.output_text.lower():
            return run
    return None


def _text_mentions_package(text: str, package_name: str) -> bool:
    norm_pkg = normalize_package_name(package_name)
    if not norm_pkg:
        return False
    norm_text = _PEP503_RE.sub("-", text.lower())
    pattern = rf"(?<![a-z0-9-]){re.escape(norm_pkg)}(?![a-z0-9-])"
    return re.search(pattern, norm_text) is not None


def find_matching_open_issue(
    issues: Sequence[OpenIssueSummary],
    conflict: ConflictInfo,
) -> OpenIssueSummary | None:
    """Return the first open issue whose title and body mention both conflicting packages."""
    for issue in issues:
        combined = f"{issue.title}\n{issue.body}"
        if _text_mentions_package(combined, conflict.package_a) and _text_mentions_package(
            combined, conflict.package_b
        ):
            return issue
    return None


def build_candidate_title(conflict: ConflictInfo) -> str:
    """Build a Conventional Commit `fix(deps)` title with a summary of at most 60 chars."""
    summary = f"resolve uv.lock conflict between {conflict.package_a} and {conflict.package_b}"
    if len(summary) > _MAX_SUMMARY_CHARS:
        summary = f"resolve {conflict.package_a} and {conflict.package_b} uv.lock conflict"
    if len(summary) > _MAX_SUMMARY_CHARS:
        summary = summary[:_MAX_SUMMARY_CHARS].rstrip(" -")
    return f"fix(deps): {summary}"


def build_candidate_body(pr: PullRequestSummary, conflict: ConflictInfo) -> str:
    """Build the `fix(deps)` candidate body with packages, requested versions, and lock error."""
    return (
        "### Problem or Motivation\n\n"
        f"Renovate pull request #{pr.number} ({pr.url}) failed `{RENOVATE_ARTIFACTS_CHECK_NAME}` "
        "because `uv lock` found a dependency conflict.\n\n"
        f"- Package A: `{conflict.package_a}` (`{conflict.version_a}`)\n"
        f"- Package B: `{conflict.package_b}` (`{conflict.version_b}`)\n\n"
        "```text\n"
        f"{conflict.error_text}\n"
        "```\n\n"
        "### Proposed Solution & Architectural Design\n\n"
        "Update `.github/renovate.json` (grouping, `allowedVersions`, or `ignoreUnstable`) "
        "or dependency constraints in `pyproject.toml` so `uv lock` resolves cleanly.\n\n"
        "### Target Subsystem\n\n"
        "Dependencies and Renovate configuration (`.github/renovate.json`, `pyproject.toml`).\n"
    )


def _format_pr_comment(issue_url: str, *, reused: bool) -> str:
    prefix = (
        f"Tracked by existing issue: {issue_url}"
        if reused
        else f"Filed dependency conflict item: {issue_url}"
    )
    return f"{RENOVATE_ARTIFACTS_MARKER}\n{prefix}\n"


def _default_file_candidate(
    repo: str,
    candidate: NewCandidate,
    *,
    store: RoadmapStore | None,
    model: IntakeModel | None,
) -> str:
    actual_store = store or get_roadmap_store(repo)
    actual_model = model or build_intake_model()
    outcome: CandidateOutcome = intake_candidate(
        actual_store, candidate, repo=repo, model=actual_model, confirm=True
    )
    if outcome.number is not None:
        return f"https://github.com/{repo}/issues/{outcome.number}"
    return f"https://github.com/{repo}/issues"


def run_renovate_artifacts(
    repo: str,
    *,
    client: RenovateArtifactsClient | None = None,
    dry_run: bool = False,
    intake_filer: Callable[[NewCandidate], str] | None = None,
    store: RoadmapStore | None = None,
    model: IntakeModel | None = None,
) -> RenovateArtifactsReport:
    """Inspect open Renovate PRs with failed `uv.lock` checks and file or link `fix(deps)` items."""
    gh = client or GitHubRenovateArtifactsClient()
    pulls = gh.list_open_pulls(repo)

    bot_pulls = [pr for pr in pulls if pr.author_login == RENOVATE_BOT_LOGIN]
    failing_pairs: list[tuple[PullRequestSummary, CheckRunSummary]] = []
    for pr in bot_pulls:
        failed_check = _find_failing_uv_lock_check(gh.list_check_runs(repo, pr.head_sha))
        if failed_check is not None:
            failing_pairs.append((pr, failed_check))

    open_issues: Sequence[OpenIssueSummary] | None = None
    actions: list[PullRequestAction] = []
    filed = 0
    reused = 0
    skipped = 0

    for pr, failed_check in failing_pairs:
        comments = gh.list_issue_comments(repo, pr.number)
        if any(RENOVATE_ARTIFACTS_MARKER in body for body in comments):
            skipped += 1
            actions.append(
                PullRequestAction(pr_number=pr.number, pr_url=pr.url, action="skipped_marker")
            )
            continue

        conflict = extract_uv_lock_conflict(failed_check.output_text)
        if open_issues is None:
            open_issues = gh.list_open_issues(repo)
        existing = find_matching_open_issue(open_issues, conflict)

        if existing is not None:
            if dry_run:
                actions.append(
                    PullRequestAction(
                        pr_number=pr.number,
                        pr_url=pr.url,
                        action="dry_run_reuse",
                        conflict=conflict,
                        issue_url=existing.url,
                    )
                )
            else:
                gh.comment_on_pr(repo, pr.number, _format_pr_comment(existing.url, reused=True))
                reused += 1
                actions.append(
                    PullRequestAction(
                        pr_number=pr.number,
                        pr_url=pr.url,
                        action="reused",
                        conflict=conflict,
                        issue_url=existing.url,
                    )
                )
            continue

        candidate = NewCandidate(
            title=build_candidate_title(conflict),
            body=build_candidate_body(pr, conflict),
        )
        if dry_run:
            actions.append(
                PullRequestAction(
                    pr_number=pr.number,
                    pr_url=pr.url,
                    action="dry_run_file",
                    conflict=conflict,
                )
            )
            continue

        issue_url = (
            intake_filer(candidate)
            if intake_filer is not None
            else _default_file_candidate(repo, candidate, store=store, model=model)
        )
        gh.comment_on_pr(repo, pr.number, _format_pr_comment(issue_url, reused=False))
        filed += 1
        actions.append(
            PullRequestAction(
                pr_number=pr.number,
                pr_url=pr.url,
                action="filed",
                conflict=conflict,
                issue_url=issue_url,
            )
        )

    return RenovateArtifactsReport(
        repo=repo,
        dry_run=dry_run,
        selected=len(failing_pairs),
        filed=filed,
        reused=reused,
        skipped=skipped,
        actions=tuple(actions),
    )


def render_renovate_artifacts_report(report: RenovateArtifactsReport) -> str:
    """Render per-PR details and the single summary result line."""
    lines: list[str] = []
    for item in report.actions:
        if item.conflict is not None:
            pkg_pair = f"{item.conflict.package_a} ({item.conflict.version_a}) vs {item.conflict.package_b} ({item.conflict.version_b})"
        else:
            pkg_pair = "already marked"
        suffix = f" -> {item.issue_url}" if item.issue_url else ""
        lines.append(f"PR #{item.pr_number} ({item.action}): {pkg_pair}{suffix}")
    lines.append(
        f"renovate-artifacts ({report.repo}): selected={report.selected} "
        f"filed={report.filed} reused={report.reused} skipped={report.skipped}"
    )
    return "\n".join(lines) + "\n"


__all__ = [
    "RENOVATE_ARTIFACTS_CHECK_NAME",
    "RENOVATE_ARTIFACTS_MARKER",
    "RENOVATE_BOT_LOGIN",
    "CheckRunSummary",
    "ConflictInfo",
    "GitHubRenovateArtifactsClient",
    "OpenIssueSummary",
    "PullRequestAction",
    "PullRequestSummary",
    "RenovateArtifactsClient",
    "RenovateArtifactsReport",
    "build_candidate_body",
    "build_candidate_title",
    "extract_uv_lock_conflict",
    "find_matching_open_issue",
    "normalize_package_name",
    "render_renovate_artifacts_report",
    "run_renovate_artifacts",
]
