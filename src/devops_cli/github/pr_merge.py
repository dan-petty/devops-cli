"""Policy-guarded pull request merge checks and execution helpers (#9564)."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal

from devops_cli.config.constants import CONST_GH_CLI
from devops_cli.dry_run import PlannedRequest
from devops_cli.exceptions.git import GitHubOperationError
from devops_cli.github.check_verdict import CheckBucket, read_pr_checks
from devops_cli.github.rate_limiter import run_gh
from devops_cli.github.session import GitHubSession
from devops_cli.roadmap.release_feed import closing_numbers

_REVIEW_URL_RE = re.compile(
    r"^https://github\.com/"
    r"(?P<owner>[A-Za-z0-9_.-]+)/(?P<repo>[A-Za-z0-9_.-]+)/"
    r"(?P<section>pull|issues)/(?P<item>\d+)"
    r"#(?P<fragment>issuecomment-\d+|pullrequestreview-\d+|discussion_r\d+)$"
)

CommentKind = Literal["issue_comment", "pr_review", "pr_review_comment"]


@dataclass(frozen=True)
class ReviewCommentRef:
    """Parsed GitHub comment URL pointing to review evidence."""

    repo: str
    item_number: int
    kind: CommentKind
    comment_id: int

    def api_path(self, pr_number: int) -> str:
        """GitHub REST API path for reading the referenced comment or review."""
        if self.kind == "issue_comment":
            return f"/repos/{self.repo}/issues/comments/{self.comment_id}"
        if self.kind == "pr_review":
            return f"/repos/{self.repo}/pulls/{pr_number}/reviews/{self.comment_id}"
        return f"/repos/{self.repo}/pulls/comments/{self.comment_id}"


def parse_review_comment_url(url: str, *, pr_number: int, repo: str) -> ReviewCommentRef:
    """Parse a GitHub review comment URL or raise `GitHubOperationError` naming the PR."""
    match = _REVIEW_URL_RE.match(url.strip())
    if not match:
        raise GitHubOperationError(
            f"Invalid --review comment URL for PR #{pr_number} ({repo}): {url!r}. "
            "Expected a GitHub issue comment, pull request review, or discussion comment URL."
        )
    fragment = match.group("fragment")
    if fragment.startswith("issuecomment-"):
        kind: CommentKind = "issue_comment"
        comment_id = int(fragment.removeprefix("issuecomment-"))
    elif fragment.startswith("pullrequestreview-"):
        kind = "pr_review"
        comment_id = int(fragment.removeprefix("pullrequestreview-"))
    else:
        kind = "pr_review_comment"
        comment_id = int(fragment.removeprefix("discussion_r"))
    return ReviewCommentRef(
        repo=f"{match.group('owner')}/{match.group('repo')}",
        item_number=int(match.group("item")),
        kind=kind,
        comment_id=comment_id,
    )


def _parse_iso_utc(raw: str | None, *, label: str) -> datetime:
    """Parse a GitHub ISO-8601 timestamp into an aware UTC datetime."""
    if not raw or not isinstance(raw, str):
        raise GitHubOperationError(f"GitHub response is missing timestamp for {label}.")
    normalized = raw[:-1] + "+00:00" if raw.endswith("Z") else raw
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise GitHubOperationError(f"Could not parse timestamp {raw!r} for {label}.") from exc
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def validate_merge_policy(
    repo: str,
    *,
    agent_caller: bool,
    allowed_repositories: Sequence[str],
) -> None:
    """Refuse an agent caller when `repo` is not listed in `pr.merge.agent_repositories`."""
    if not agent_caller:
        return
    allowed = {entry.strip().lower() for entry in allowed_repositories if entry.strip()}
    if repo.strip().lower() not in allowed:
        raise GitHubOperationError(
            f"Agent merge refused for {repo}: repository is not allowed by "
            "`pr.merge.agent_repositories`. Only the owner may allow a repository in config.yaml."
        )


def validate_merge_inputs(
    *,
    match_head_commit: str | None,
    review_url: str | None,
    agent_caller: bool,
) -> str:
    """Validate required merge options before any external call."""
    expected_head = (match_head_commit or "").strip()
    if not expected_head:
        raise GitHubOperationError(
            "Merge refused: `--match-head-commit <sha>` is required for every caller."
        )
    if agent_caller and not (review_url or "").strip():
        raise GitHubOperationError(
            "Agent merge refused: `--review <comment URL>` is required for an agent caller."
        )
    return expected_head


def pr_merge_args(
    number: int | str,
    repo: str,
    *,
    match_head_commit: str,
    auto: bool = False,
) -> list[str]:
    """Build the `gh pr merge` command argv."""
    cmd = [
        CONST_GH_CLI,
        "pr",
        "merge",
        str(number),
        "--repo",
        repo,
        "--squash",
        "--match-head-commit",
        match_head_commit,
    ]
    if auto:
        cmd.append("--auto")
    return cmd


def plan_pr_merge(
    number: int | str,
    repo: str,
    *,
    match_head_commit: str,
    review_url: str | None = None,
    auto: bool = False,
) -> list[PlannedRequest]:
    """Generate planned requests for `devops pr merge --dry-run`."""
    plans = [
        PlannedRequest(
            method="GET",
            target=f"repos/{repo}/pulls/{number}",
            argv=(),
        )
    ]
    if review_url:
        ref = parse_review_comment_url(review_url, pr_number=int(number), repo=repo)
        plans.append(PlannedRequest(method="GET", target=ref.api_path(int(number)).lstrip("/")))
        plans.append(
            PlannedRequest(method="GET", target=f"repos/{repo}/commits/{match_head_commit}")
        )
    if not auto:
        plans.append(
            PlannedRequest(
                method="GET",
                target=f"repos/{repo}/pulls/{number}/checks",
                argv=(
                    CONST_GH_CLI,
                    "pr",
                    "checks",
                    str(number),
                    "--json",
                    "name,state,bucket,workflow,link",
                    "--repo",
                    repo,
                ),
            )
        )
    plans.append(
        PlannedRequest(
            method="POST",
            target=f"repos/{repo}/pulls/{number}/merge",
            argv=tuple(pr_merge_args(number, repo, match_head_commit=match_head_commit, auto=auto)),
        )
    )
    return plans


def _comment_url_matches_allowed_items(
    raw_url: Any,
    *,
    repo: str,
    allowed_items: set[int],
) -> bool:
    """Confirm the API's issue_url/pull_request_url belongs to the PR or a closed issue."""
    if not isinstance(raw_url, str) or not raw_url:
        return True
    normalized = raw_url.rstrip("/").lower()
    repo_lower = repo.lower()
    return any(
        normalized.endswith(f"/repos/{repo_lower}/issues/{item}")
        or normalized.endswith(f"/repos/{repo_lower}/pulls/{item}")
        for item in allowed_items
    )


def _read_head_commit_time(
    session: GitHubSession,
    repo: str,
    number: int,
    actual_head: str,
) -> datetime:
    """Read and parse the head commit timestamp from GitHub REST API."""
    commit_raw = session.rest("GET", f"/repos/{repo}/commits/{actual_head}")
    if not isinstance(commit_raw, dict):
        raise GitHubOperationError(
            f"Merge refused for PR #{number} ({repo}): could not read head commit {actual_head}."
        )
    raw_commit = commit_raw.get("commit")
    commit_info: dict[str, Any] = raw_commit if isinstance(raw_commit, dict) else {}
    raw_committer = commit_info.get("committer")
    committer: dict[str, Any] = raw_committer if isinstance(raw_committer, dict) else {}
    raw_author = commit_info.get("author")
    author: dict[str, Any] = raw_author if isinstance(raw_author, dict) else {}
    return _parse_iso_utc(
        committer.get("date") or author.get("date"),
        label=f"head commit {actual_head}",
    )


def _verify_review_comment(
    session: GitHubSession,
    repo: str,
    number: int,
    *,
    actual_head: str,
    pr_body: str,
    review_url: str,
) -> None:
    """Verify `--review` points to the PR or a closed issue, is newer than head, and cites SHA."""
    ref = parse_review_comment_url(review_url, pr_number=number, repo=repo)
    allowed_items = {number, *closing_numbers(pr_body)}
    if ref.repo.lower() != repo.lower() or ref.item_number not in allowed_items:
        raise GitHubOperationError(
            f"Merge refused for PR #{number} ({repo}): review comment {review_url} "
            f"is not on PR #{number} or an issue closed by PR #{number}."
        )

    comment_raw = session.rest("GET", ref.api_path(number))
    if not isinstance(comment_raw, dict):
        raise GitHubOperationError(
            f"Merge refused for PR #{number} ({repo}): unexpected review comment response."
        )
    if ref.kind == "issue_comment" and not _comment_url_matches_allowed_items(
        comment_raw.get("issue_url"), repo=repo, allowed_items=allowed_items
    ):
        raise GitHubOperationError(
            f"Merge refused for PR #{number} ({repo}): review comment {review_url} "
            f"belongs to another item, not PR #{number} or an issue closed by it."
        )
    if ref.kind == "pr_review_comment" and not _comment_url_matches_allowed_items(
        comment_raw.get("pull_request_url"), repo=repo, allowed_items={number}
    ):
        raise GitHubOperationError(
            f"Merge refused for PR #{number} ({repo}): review comment {review_url} "
            f"does not belong to PR #{number}."
        )

    head_time = _read_head_commit_time(session, repo, number, actual_head)
    comment_time = _parse_iso_utc(
        comment_raw.get("updated_at")
        or comment_raw.get("created_at")
        or comment_raw.get("submitted_at"),
        label=f"review comment {review_url}",
    )
    if comment_time < head_time:
        raise GitHubOperationError(
            f"Merge refused for PR #{number} ({repo}): review comment is older than "
            f"head commit {actual_head}."
        )

    comment_body = str(comment_raw.get("body") or "")
    if actual_head.lower() not in comment_body.lower():
        raise GitHubOperationError(
            f"Merge refused for PR #{number} ({repo}): review comment does not contain "
            f"the full head SHA {actual_head}."
        )


def verify_pull_head_and_review(
    session: GitHubSession,
    repo: str,
    number: int,
    *,
    expected_head: str,
    review_url: str | None,
) -> str:
    """Verify PR head matches `expected_head` and, if given, validate the `--review` comment."""
    pull_raw = session.rest("GET", f"/repos/{repo}/pulls/{number}")
    if not isinstance(pull_raw, dict):
        raise GitHubOperationError(
            f"Merge refused for PR #{number} ({repo}): unexpected pull request response."
        )
    raw_head = pull_raw.get("head")
    head_obj: dict[str, Any] = raw_head if isinstance(raw_head, dict) else {}
    actual_head = str(head_obj.get("sha") or "").strip()
    if actual_head.lower() != expected_head.lower():
        raise GitHubOperationError(
            f"Merge refused for PR #{number} ({repo}): head moved. "
            f"Expected head {expected_head}, actual head {actual_head}."
        )
    if review_url and review_url.strip():
        _verify_review_comment(
            session,
            repo,
            number,
            actual_head=actual_head,
            pr_body=str(pull_raw.get("body") or ""),
            review_url=review_url,
        )
    return actual_head


def verify_merge_checks(number: int, repo: str, *, runner: Any = run_gh) -> None:
    """Gate non-auto merges on `devops pr checks <n>` exiting 0."""
    verdict = read_pr_checks(number, repo, runner=runner)
    if verdict.exit_code == 0:
        return
    if verdict.unread_reason:
        raise GitHubOperationError(
            f"Merge refused for PR #{number} ({repo}): checks could not be read "
            f"({verdict.unread_reason})."
        )
    blocking = [
        f"{item.name} ({item.bucket.value})"
        for item in verdict.items
        if item.bucket not in (CheckBucket.PASS, CheckBucket.SKIPPING)
    ]
    detail = ", ".join(blocking) if blocking else f"exit code {verdict.exit_code}"
    raise GitHubOperationError(
        f"Merge refused for PR #{number} ({repo}): checks did not pass: {detail}."
    )
