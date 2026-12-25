"""The roadmap step `ready`: draft readiness and the single wrapper to mark a pull request ready
(ADR 0049; #5021).

`mark_ready` asks `draft_readiness` before it sends `gh pr ready`, and sends nothing when the answer
is not ready, so no path marks a draft ready that the one decision refuses (#6123). A caller that
holds the draft that it judged gives it; else `mark_ready` reads the draft with `read_ready_draft`.
Only the `--force` of a person skips the decision.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, Any, Final

from devops_cli.config.constants import CONST_EXIT_TEMPFAIL, CONST_GH_CLI
from devops_cli.exceptions import (
    GitHubOperationError,
    GitHubRateLimitError,
    RoadmapImplementError,
)
from devops_cli.exceptions.roadmap import HeadMovedError
from devops_cli.github.check_verdict import CheckVerdictSummary, read_check_runs
from devops_cli.github.client import PullStatus
from devops_cli.github.error_classifier import gh_http_status, names_rate_limit
from devops_cli.github.rate_limiter import run_gh
from devops_cli.github.session import get_github_session
from devops_cli.lang import MESSAGES
from devops_cli.security.sanitizer import mask_secrets

if TYPE_CHECKING:
    from devops_cli.roadmap.implement.implement_pull import Draft
    from devops_cli.roadmap.stores.store import RoadmapStore

logger = logging.getLogger(__name__)


def draft_readiness(draft: Any, extra_checks: Sequence[Callable[[Any], Any]] = ()) -> Any:
    """One function decides when any draft pull request is ready for review (#2916, #5021)."""
    from devops_cli.roadmap.implement.implement_pull import draft_readiness as _draft_readiness

    return _draft_readiness(draft, extra_checks)


def read_ready_draft(
    repo: str,
    pull: int,
    *,
    store: RoadmapStore | None = None,
    status: PullStatus | None = None,
    checks: CheckVerdictSummary | None = None,
) -> Draft:
    """The draft of pull request `pull` of `repo` that `draft_readiness` judges: `read_draft` with
    the check runs of its head. It reads the pull request when `status` is None, and the check runs
    when `checks` is None."""
    from devops_cli.roadmap.implement.implement_pull import read_draft

    client = get_github_session().client
    if status is None:
        status = client.get_pull_status(repo, pull)
    if checks is None:
        owner, name = repo.split("/", 1)
        checks = read_check_runs(owner, name, status.head_sha)
    return read_draft(repo, pull, pull=status, checks=checks, store=store, client=client)


# What Go's `net/http` puts before the cause of a request that got no answer, such as a lost or a
# refused connection.
_NO_ANSWER: Final[re.Pattern[str]] = re.compile(r'\b(?:Get|Post) "https?://[^"]+": ')

# What a temporary failure says when it names no HTTP status: a wait that GitHub asks for, a
# network timeout, or the internal error of GitHub's GraphQL API.
_TEMPORARY_PHRASES: Final[tuple[str, ...]] = (
    "try again",
    "timeout",
    "timed out",
    "temporarily unavailable",
    "something went wrong while executing your query",
)


def _is_retryable_ready_error(output: str) -> bool:
    """Whether a second attempt can repair the failure that `output` names (#5505, #11316).

    A rate limit is temporary, whatever its status. Else the HTTP status decides when `output`
    names one, and a 5xx is temporary, as `run_gh` reads both. A request that got no answer is
    temporary too. gh writes `GraphQL: <message>` for a GraphQL error and drops its type, so the
    message decides there. The word GraphQL is no reason: gh writes it, or the URL of the GraphQL
    API, in each error that GitHub answers.
    """
    if names_rate_limit(output):
        return True
    status = gh_http_status(output)
    if status is not None:
        return 500 <= status <= 599
    said = output.lower()
    return _NO_ANSWER.search(output) is not None or any(
        phrase in said for phrase in _TEMPORARY_PHRASES
    )


def _check_head(repo: str, pull: int, expected_head: str | None) -> None:
    """Raise `HeadMovedError` when the remote head of `pull` is not `expected_head`, so a caller
    that read the head earlier in a round can skip the race (#9273). A failed read raises
    `RoadmapImplementError`."""
    if expected_head:
        client = get_github_session().client
        try:
            status = client.get_pull_status(repo, pull)
        except GitHubRateLimitError as exc:
            raise RoadmapImplementError(str(exc), exit_code=CONST_EXIT_TEMPFAIL) from exc
        except GitHubOperationError as exc:
            code = CONST_EXIT_TEMPFAIL if _is_retryable_ready_error(str(exc)) else None
            raise RoadmapImplementError(str(exc), exit_code=code) from exc
        if status.head_sha != expected_head:
            raise HeadMovedError(
                f"PR #{pull} head moved: current {status.head_sha[:12]} does not match "
                f"expected {expected_head[:12]}."
            )


def mark_ready(
    repo: str,
    pull: int,
    expected_head: str | None = None,
    *,
    draft: Draft | None = None,
    force: bool = False,
    extra_args: Sequence[str] = (),
) -> None:
    """Mark the draft pull request `pull` of `repo` ready for review with `gh pr ready`.

    `draft_readiness` judges `draft` first, or the draft that `read_ready_draft` reads when `draft`
    is None. An answer other than ready raises `RoadmapImplementError` with its reason, and sends
    no `gh pr ready` (#6123). Only the `--force` of a person sets `force`, which skips the decision.
    Then the remote head must equal `expected_head`. Raises `HeadMovedError` when the head moved,
    and `RoadmapImplementError` when `gh` fails.
    """
    if not force:
        from devops_cli.roadmap.implement.implement_pull import Answer

        judged = draft if draft is not None else read_ready_draft(repo, pull)
        readiness = draft_readiness(judged)
        if readiness.answer is not Answer.READY:
            raise RoadmapImplementError(
                MESSAGES.roadmap.draft_not_ready.format(
                    pull=pull, answer=readiness.answer.value, reason=readiness.reason
                )
            )
    _run_ready(repo, pull, expected_head, extra_args=extra_args)


def mark_draft(
    repo: str,
    pull: int,
    expected_head: str | None = None,
    *,
    extra_args: Sequence[str] = (),
) -> None:
    """Make the pull request `pull` of `repo` a draft again with `gh pr ready --undo`, so the fix
    rows take it and no person merges it (#5969). The head check and the errors are the ones of
    `mark_ready`."""
    _run_ready(repo, pull, expected_head, undo=True, extra_args=extra_args)


def _run_ready(
    repo: str,
    pull: int,
    expected_head: str | None,
    *,
    undo: bool = False,
    extra_args: Sequence[str] = (),
) -> None:
    _check_head(repo, pull, expected_head)
    flags = ["--undo"] if (undo and "--undo" not in extra_args) else []
    done = run_gh(
        [CONST_GH_CLI, "pr", "ready", str(pull), *flags, "--repo", repo, *extra_args],
        check=False,
    )
    if done.returncode != 0:
        raw_output = (done.stderr or done.stdout or "").strip()
        output = mask_secrets(raw_output)
        code = CONST_EXIT_TEMPFAIL if _is_retryable_ready_error(raw_output) else None
        err = RoadmapImplementError(
            MESSAGES.roadmap.implement_stop_ready_failed.format(output=output),
            exit_code=code,
        )
        setattr(err, "output", raw_output)
        raise err
