"""`devops roadmap eval review`: compare the `review` model verdict with person verdicts (#10751).

The command reads closed pull requests labeled `human-verdict/mergeable` or `human-verdict/reject`,
skips `human-verdict/issue-changed` and unlabeled pull requests, builds a `ReviewCase` from each
closed pull request and its linked issue, asks `GatewayReviewJudge`, and prints the agreement ratio
and count. It writes nothing to GitHub.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Annotated, Any, Final, Protocol

import typer

from devops_cli.dry_run import PlannedRequest, dry_run_class, is_dry_run, render_request_plan
from devops_cli.output import write_stdout
from devops_cli.roadmap.pr_verdict import pull_kind
from devops_cli.roadmap.steps.review_facts import ReplyVerdict, ReviewCase, ReviewReply

HUMAN_VERDICT_MERGEABLE: Final[str] = "human-verdict/mergeable"
HUMAN_VERDICT_REJECT: Final[str] = "human-verdict/reject"
HUMAN_VERDICT_ISSUE_CHANGED: Final[str] = "human-verdict/issue-changed"

_CLOSES_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:closes|fixes|resolves)\s+#([1-9][0-9]*)\b", re.IGNORECASE
)


class ReviewEvalClient(Protocol):
    """Read-only GitHub client surface used by `devops roadmap eval review`."""

    def list_closed_pulls(self, repo: str) -> Sequence[Mapping[str, Any]]: ...

    def get_issue(self, repo: str, number: int) -> Any: ...

    def get_pull_files(self, repo: str, number: int) -> Sequence[Any]: ...


class ReviewJudge(Protocol):
    """Judge surface matching `GatewayReviewJudge`."""

    def judge(self, case: ReviewCase) -> ReviewReply: ...


@dataclass(frozen=True)
class ReviewEvalRow:
    """One judged closed pull request and whether the model agreed with the person verdict."""

    pull: int
    human_verdict: str
    model_verdict: ReplyVerdict
    agreed: bool


@dataclass(frozen=True)
class ReviewEvalReport:
    """Summary of one `devops roadmap eval review` run."""

    rows: tuple[ReviewEvalRow, ...]

    @property
    def count(self) -> int:
        return len(self.rows)

    @property
    def agreed(self) -> int:
        return sum(1 for row in self.rows if row.agreed)

    @property
    def agreement(self) -> float:
        return self.agreed / self.count if self.count else 0.0

    def render(self) -> str:
        return f"agreement={self.agreement:.2f} count={self.count}"


def _label_names(pull: Mapping[str, Any]) -> set[str]:
    raw_labels = pull.get("labels") or ()
    names: set[str] = set()
    for item in raw_labels:
        if isinstance(item, str):
            names.add(item)
        elif isinstance(item, Mapping) and item.get("name"):
            names.add(str(item["name"]))
    return names


def human_verdict_of(pull: Mapping[str, Any]) -> str | None:
    """Return `mergeable` or `reject` for a closed PR, or `None` when skipped."""
    labels = _label_names(pull)
    if HUMAN_VERDICT_ISSUE_CHANGED in labels:
        return None
    if HUMAN_VERDICT_MERGEABLE in labels:
        return "mergeable"
    if HUMAN_VERDICT_REJECT in labels:
        return "reject"
    return None


def linked_issue_number(body: str) -> int | None:
    """Return the first issue number referenced by `Closes`/`Fixes`/`Resolves #N` in `body`."""
    match = _CLOSES_RE.search(body)
    return int(match.group(1)) if match else None


def verdicts_agree(human_verdict: str, model_verdict: ReplyVerdict) -> bool:
    """Map binary person verdict to model `ReplyVerdict`."""
    if human_verdict == "mergeable":
        return model_verdict is ReplyVerdict.MERGEABLE
    if human_verdict == "reject":
        return model_verdict not in (ReplyVerdict.MERGEABLE, ReplyVerdict.ISSUE_CHANGED)
    return False


def _build_case(repo: str, pull: Mapping[str, Any], client: ReviewEvalClient) -> ReviewCase:
    number = int(pull["number"])
    title = str(pull.get("title") or "")
    body = str(pull.get("body") or "")
    issue_number = linked_issue_number(body)
    issue_text = ""
    if issue_number is not None:
        issue = client.get_issue(repo, issue_number)
        issue_text = str(getattr(issue, "body", "") or "")
    files_raw = client.get_pull_files(repo, number)
    file_names = tuple(str(getattr(item, "filename", "")) for item in files_raw)
    diff = "\n".join(
        str(getattr(item, "patch", "") or "") for item in files_raw if getattr(item, "patch", None)
    )
    return ReviewCase(
        kind=pull_kind(title),
        pull=number,
        title=title,
        issue=issue_text,
        plan="",
        diff=diff,
        files=file_names,
    )


def evaluate_review_pulls(
    repo: str,
    *,
    client: ReviewEvalClient,
    judge: ReviewJudge,
) -> ReviewEvalReport:
    """Evaluate closed pull requests with `human-verdict/*` labels using `judge`."""
    rows: list[ReviewEvalRow] = []
    for pull in client.list_closed_pulls(repo):
        human = human_verdict_of(pull)
        if human is None:
            continue
        case = _build_case(repo, pull, client)
        reply = judge.judge(case)
        rows.append(
            ReviewEvalRow(
                pull=case.pull,
                human_verdict=human,
                model_verdict=reply.verdict,
                agreed=verdicts_agree(human, reply.verdict),
            )
        )
    return ReviewEvalReport(rows=tuple(rows))


@dry_run_class("request-plan")
def review_cmd(
    repo: Annotated[
        str | None,
        typer.Option("--repo", help="Repository in OWNER/REPO format."),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help="Print planned requests without calling GitHub or a model."),
    ] = False,
) -> None:
    """Compare the `review` model verdict with `human-verdict/*` labels on closed pull requests."""
    from devops_cli.config.settings import load_settings
    from devops_cli.github.session import get_github_session
    from devops_cli.roadmap.steps.review_judge import GatewayReviewJudge

    target = repo or (load_settings().service.repos[0] if load_settings().service.repos else "")
    if not target:
        raise typer.BadParameter("Pass --repo OWNER/REPO or configure service.repos.")
    if dry_run or is_dry_run():
        render_request_plan(
            f"Would read closed pull requests for {target} and judge human-verdict/* cases.",
            [
                PlannedRequest(method="GET", target=f"/repos/{target}/pulls?state=closed"),
                PlannedRequest(method="GET", target=f"/repos/{target}/issues/<number>"),
                PlannedRequest(method="GET", target=f"/repos/{target}/pulls/<number>/files"),
            ],
        )
        return
    report = evaluate_review_pulls(
        target, client=get_github_session().client, judge=GatewayReviewJudge()
    )
    write_stdout(report.render())
