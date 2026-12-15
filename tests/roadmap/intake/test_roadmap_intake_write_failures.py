"""How a failed write, a rate limit or an unread quota ends an intake round (#1335)."""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from devops_cli.exceptions.git import (
    GitHubOperationError,
    GitHubRateLimitError,
    GitHubUnauthenticatedError,
    GitHubUnreadError,
)
from devops_cli.exceptions.roadmap import RoadmapIntakeError, RoadmapItemChangedError
from devops_cli.github.rate_limiter import run_gh
from devops_cli.roadmap.intake.intake import NewCandidate, intake_candidate
from devops_cli.roadmap.stores.github_store import GitHubRoadmapStore
from devops_cli.roadmap.stores.store import (
    install_roadmap_store,
)
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.process import ProcessAnswer, ProcessFake
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.gh_process import gh_argv
from tests.support.roadmap_github_store import issue_payload, labeled
from tests.support.roadmap_intake import REGRESSION, REPO, FakeModel, Roadmap, labels_of


class GhLabelStore(InMemoryRoadmapStore):
    """The in-memory roadmap whose label write goes through the real `run_gh`, as the GitHub
    store's does, so each write waits its turn on the identity's ledger."""

    def label_issue(self, number: int, label: str) -> None:
        run_gh(["api", "--method", "POST", f"repos/{REPO}/issues/{number}/labels"])


# ── Resume and idempotence ────────────────────────────────────────────────────


def test_a_run_that_stops_after_the_batched_write_is_finished_by_the_next_run(
    roadmap: Roadmap,
) -> None:
    """A run that wrote Status, Value and Effort in one request and stopped leaves a candidate:
    the next run decides it again, writes only the Priority, and leaves one reason comment for
    its P1-High."""
    number = roadmap.issue("feat: resumable")
    roadmap.store.fail_write(write="set_fields", applied=True)
    urgent = FakeModel(
        proposals={
            "feat: resumable": {
                "priority": "P1-High",
                "priority_facts": [{"criterion": "retries", "quote": "feat: resumable"}],
            }
        }
    )
    with pytest.raises(
        RoadmapIntakeError,
        match=f"#{number} \\(GitHubOperationError: HTTP 502 after the write applied\\)",
    ):
        roadmap.run(urgent)
    stopped = roadmap.fields(number)
    writes = roadmap.run(urgent)
    assert (
        stopped,
        roadmap.fields(number),
        len(roadmap.comments(number)),
        labels_of(roadmap, number),
        [(w.operation, w.key) for w in writes],
    ) == (
        ("New", None, "Medium", "Low", None),
        ("New", "P1-High", "Medium", "Low", None),
        1,
        ("type/feature",),
        [
            ("set_mark", "intake.job"),
            ("set_mark", "intake.job_at"),
            ("set_mark", "intake.job_deadline"),
            ("set_mark", "intake.attempts"),
            ("comment", None),
            ("set_field", "Priority"),
            ("set_mark", "intake.job_result"),
            ("set_mark", "intake.job"),
            ("set_mark", "intake.job_at"),
            ("set_mark", "intake.job_deadline"),
            ("set_mark", "intake.attempts"),
        ],
    )


def test_a_candidate_whose_write_fails_is_named_and_the_others_are_still_placed(
    roadmap: Roadmap,
) -> None:
    """GitHub refusing one issue's label write stops only that issue; the round reports it
    (#1443)."""
    first, refused, last = (roadmap.issue(f"feat: candidate {n}") for n in range(3))
    placed = ("New", "P2-Medium", "Medium", "Low", None)
    roadmap.store.fail_write(
        write="label_issue",
        item=refused,
        error=GitHubOperationError("HTTP 502: Bad Gateway", operation="roadmap.write"),
    )
    with pytest.raises(RoadmapIntakeError) as raised:
        roadmap.run(FakeModel())
    assert (
        raised.value.failed_items,
        f"#{refused} (GitHubOperationError: HTTP 502: Bad Gateway)" in str(raised.value),
        roadmap.fields(first),
        roadmap.fields(last),
        roadmap.store.item(refused),
    ) == ((refused,), True, placed, placed, None)


def test_a_new_candidate_that_cannot_be_filed_is_named_by_its_full_title(
    roadmap: Roadmap,
) -> None:
    """A new candidate whose create fails is named in the intake summary by the full title, not a
    title cut to 80 characters (#5269)."""
    title = "fix(roadmap): " + "x" * 90
    candidate = NewCandidate(title=title, body="Body.")
    roadmap.store.fail_write(
        write="create_issue",
        error=GitHubOperationError("HTTP 502: Bad Gateway", operation="roadmap.write"),
    )

    with pytest.raises(RoadmapIntakeError) as raised:
        intake_candidate(
            roadmap.store,
            candidate,
            repo=REPO,
            model=FakeModel(proposals={title: REGRESSION}),
            confirm=True,
        )

    assert title in str(raised.value)


@pytest.mark.parametrize(
    "refusal",
    [
        GitHubRateLimitError("rate limit exceeded", operation="roadmap.write"),
        GitHubUnauthenticatedError(
            "gh has no GitHub login that GitHub accepts", operation="refresh_quota"
        ),
    ],
    ids=["rate-limit", "token-refused"],
)
def test_a_rate_limit_or_a_refused_token_stops_the_round_with_no_further_writes(
    roadmap: Roadmap, refusal: GitHubOperationError
) -> None:
    """Every later write would be refused too, so the round stops at the first (#1400): a rate
    limit or a token GitHub refuses (#983)."""
    roadmap.issue("feat: candidate 0")
    second = roadmap.issue("feat: candidate 1")
    roadmap.store.fail_write(write="label_issue", error=refusal)
    with pytest.raises(type(refusal)) as raised:
        roadmap.run(FakeModel())
    assert raised.value is refusal
    assert (roadmap.store.writes, roadmap.store.item(second), labels_of(roadmap, second)) == (
        ["set_marks", "label_issue"],
        None,
        (),
    )


def test_a_quota_that_could_not_be_read_skips_the_candidate_and_writes_the_next(
    roadmap: Roadmap,
) -> None:
    """An unread quota may be an outage that passes before the next candidate, so it skips the
    candidate, names it, and writes the next (#983)."""
    first, second = (roadmap.issue(f"feat: candidate {n}") for n in range(2))
    roadmap.store.fail_write(
        write="label_issue",
        item=first,
        error=GitHubUnreadError(
            "Failed to refresh rate limits from GitHub API: HTTP 502: Bad Gateway",
            operation="refresh_quota",
        ),
    )
    with pytest.raises(RoadmapIntakeError) as raised:
        roadmap.run(FakeModel())
    assert (raised.value.failed_items, roadmap.store.item(second) is not None) == ((first,), True)


@pytest.mark.parametrize(
    ("refused", "error"),
    [
        pytest.param("gh: Bad credentials (HTTP 401)", GitHubUnauthenticatedError, id="401"),
        pytest.param(
            "gh: You have exceeded a secondary rate limit. (HTTP 403)",
            GitHubRateLimitError,
            id="rate-limited",
        ),
    ],
)
def test_a_quota_refresh_github_refuses_stops_the_round_after_one_refresh(
    process_fake: ProcessFake, clock: ClockFake, refused: str, error: type[GitHubOperationError]
) -> None:
    """Each write goes through the real `run_gh`, whose ledger has no quota yet, and `gh api
    rate_limit` is refused: a refused token or a rate limit stops the round at the first
    candidate, so the refresh runs once (#983)."""
    process_fake.answer(("gh", "api", "rate_limit"), ProcessAnswer(returncode=1, stderr=refused))
    gh_roadmap = Roadmap(GhLabelStore())
    gh_roadmap.issue("feat: candidate 0")
    second = gh_roadmap.issue("feat: candidate 1")
    with pytest.raises(GitHubOperationError) as raised:
        gh_roadmap.run(FakeModel())
    assert (
        type(raised.value),
        [list(call.argv) for call in process_fake.calls],
        gh_roadmap.store.item(second),
    ) == (error, [["gh", "api", "rate_limit"]], None)


def test_a_quota_refresh_that_times_out_ends_the_plan_with_its_error_and_no_traceback(
    fake_model: FakeModel, process_fake: ProcessFake, cli: Callable[..., Any]
) -> None:
    """2026-10-18: `gh api rate_limit` ran past its timeout while intake read GitHub, and
    `devops roadmap intake --plan` ended in a `TimeoutExpired` traceback. The read of every
    issue goes through the real ledger here, with gh faked: the plan names the timed-out
    refresh and exits 1 (#983)."""
    install_roadmap_store(lambda repo, **_: GitHubRoadmapStore(repo))
    timed_out = subprocess.TimeoutExpired(["gh", "api", "rate_limit"], 10.0)
    process_fake.answer(("gh", "api", "rate_limit"), ProcessAnswer(side_effect=timed_out))
    result = cli("roadmap", "intake", "--repo", REPO, "--plan")
    output = " ".join(result.output.split())
    assert (
        result.exit_code,
        type(result.exception),
        "Could not plan intake: Failed to refresh rate limits from GitHub API: gh api rate_limit "
        "timed out after 10 seconds" in output,
        "Traceback" in result.output,
        fake_model.requests,
    ) == (1, SystemExit, True, False, [])


def test_timed_out_create_issue_reconciles_matching_open_issue_with_one_read(
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    clock: ClockFake,
) -> None:
    """Exit 124 on `create_issue` reads newest issues once and matches title + source label (#4873)."""
    github_api, process_fake = github_api_and_gh
    title = "feat(roadmap): timed-out candidate"
    matched = labeled(issue_payload(4868, title=title), "source/agent", "type/feature")
    wrong_source = labeled(issue_payload(4869, title=title), "source/person")
    github_api.route(
        "GET",
        f"/repos/{REPO}/issues?state=all&sort=created&direction=desc&per_page=10",
        github_json([wrong_source, matched]),
    )
    process_fake.answer(
        ("gh", "api", "-X", "POST", f"repos/{REPO}/issues"),
        ProcessAnswer(returncode=124, stderr="GitHub API command timed out after 30.0 seconds"),
    )

    store = GitHubRoadmapStore(REPO)
    created = store.create_issue(title, "Body text.", labels=("source/agent", "type/feature"))

    assert created.number == 4868
    post_calls = [
        argv
        for argv in gh_argv(process_fake)
        if argv[:4] == ["api", "-X", "POST", f"repos/{REPO}/issues"][:4]
    ]
    assert len(post_calls) == 1
    assert len(github_api.sent) == 1


def test_timed_out_create_issue_without_match_raises_and_sends_one_create(
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    clock: ClockFake,
) -> None:
    """When newest issues hold no open match, timed-out `create_issue` fails with no retry (#4873)."""
    github_api, process_fake = github_api_and_gh
    title = "feat(roadmap): uncreated candidate"
    github_api.route(
        "GET",
        f"/repos/{REPO}/issues?state=all&sort=created&direction=desc&per_page=10",
        github_json([labeled(issue_payload(4870, title="Other issue"), "source/agent")]),
    )
    process_fake.answer(
        ("gh", "api", "-X", "POST", f"repos/{REPO}/issues"),
        ProcessAnswer(returncode=124, stderr="GitHub API command timed out after 30.0 seconds"),
    )

    store = GitHubRoadmapStore(REPO)
    with pytest.raises(GitHubOperationError, match="timed out"):
        store.create_issue(title, "Body text.", labels=("source/agent",))

    assert len(github_api.sent) == 1


def test_external_writer_placing_newly_filed_issue_still_reports_filed_and_placed(
    opened: Roadmap,
    fake_model: FakeModel,
    tmp_path: Path,
    run_intake: Callable[..., str],
) -> None:
    """If Service intake sets Priority before our `set_field` runs, `Filed #N.` and placement print and exit 0 (#4873)."""
    from devops_cli.roadmap.stores.store import ItemField, item_of

    class RaceServiceStore(InMemoryRoadmapStore):
        def create_issue(self, title: str, body: str, *, labels: Any = ()) -> Any:
            rec = super().create_issue(title, body, labels=labels)
            writer = self.as_actor("roadmap-service")
            writer.set_field(item_of(rec), ItemField.PRIORITY, "P1-High")
            return rec

    raced = Roadmap(RaceServiceStore())
    install_roadmap_store(lambda repo, **_: raced.store)
    body_file = tmp_path / "body.md"
    body_file.write_text("Candidate body.\n", encoding="utf-8")
    title = "feat(monitoring): externally placed"
    fake_model.proposals[title] = {"priority": "P2-Medium", "type": "type/feature"}

    output = run_intake("--title", title, "--body-file", str(body_file), "--confirm", exit_code=0)

    assert "Filed #1." in output
    assert "Intake placed 1 item(s)." in output
    assert raced.item(1).priority == "P1-High"


def test_post_create_read_timeout_reports_filed_number_and_omits_next_run_text(
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    fake_model: FakeModel,
    tmp_path: Path,
    run_intake: Callable[..., str],
    clock: ClockFake,
) -> None:
    """When create succeeds (#6443) and the follow-up read times out (exit 124), CLI prints `Filed #6443.` and omits `next run` (#4873)."""
    import json

    github_api, process_fake = github_api_and_gh
    title = "feat(roadmap): read times out after create"
    body_file = tmp_path / "body.md"
    body_file.write_text("Candidate body.\n", encoding="utf-8")
    fake_model.proposals[title] = {"priority": "P2-Medium", "type": "type/feature"}

    created = labeled(issue_payload(6443, title=title), "source/agent", "type/feature")
    process_fake.answer(
        ("gh", "api", "-H"),
        ProcessAnswer(returncode=0, stdout='- name: "type/feature"\n  color: "ededed"\n'),
    )
    process_fake.answer(
        ("gh", "api", "-X", "POST", f"repos/{REPO}/issues"),
        ProcessAnswer(returncode=0, stdout=json.dumps(created)),
    )
    process_fake.answer(
        ("gh", "api", f"repos/{REPO}/issues/6443"),
        ProcessAnswer(returncode=124, stderr="GitHub API command timed out after 30.0 seconds"),
    )
    github_api.route("GET", f"/repos/{REPO}/issues?state=all&per_page=100", github_json([]))
    github_api.route("GET", f"/repos/{REPO}/milestones?state=all&per_page=100", github_json([]))
    install_roadmap_store(lambda repo, **_: GitHubRoadmapStore(repo))

    output = run_intake("--title", title, "--body-file", str(body_file), "--confirm", exit_code=1)

    assert "Filed #6443." in output
    assert "roadmap.read" in output
    assert "the next run tries them again" not in output


def test_timed_out_create_issue_when_lookup_fails_raises_create_timeout(
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    clock: ClockFake,
) -> None:
    """When newest-issues reconciliation itself fails, timed-out `create_issue` raises timeout error (#4873)."""
    github_api, process_fake = github_api_and_gh
    title = "feat(roadmap): lookup fails after timeout"
    github_api.route(
        "GET",
        f"/repos/{REPO}/issues?state=all&sort=created&direction=desc&per_page=10",
        github_json({"message": "Bad Gateway"}, status=502),
    )
    process_fake.answer(
        ("gh", "api", "-X", "POST", f"repos/{REPO}/issues"),
        ProcessAnswer(returncode=124, stderr="GitHub API command timed out after 30.0 seconds"),
    )

    store = GitHubRoadmapStore(REPO)
    with pytest.raises(GitHubOperationError, match="timed out"):
        store.create_issue(title, "Body text.", labels=("source/agent",))


def test_external_change_without_priority_keeps_filed_number_and_counts_skipped(
    opened: Roadmap,
    fake_model: FakeModel,
) -> None:
    """If `RoadmapItemChangedError` hits on a newly filed issue with no `priority/*`, `filed` keeps `#1` and `placed` is 0 (#4873)."""
    from devops_cli.roadmap.intake.intake import apply_intake

    opened.store.fail_write(write="set_field", error=RoadmapItemChangedError("conflict"))
    title = "feat(monitoring): external edit without priority"
    fake_model.proposals[title] = {"priority": "P2-Medium", "type": "type/feature"}

    candidate = NewCandidate(title=title, body="Candidate body.\n")
    plan = intake_candidate(opened.store, candidate, repo=REPO, model=fake_model).plan
    assert plan is not None
    applied = apply_intake(opened.store, plan, repo=REPO)

    assert (applied.filed, applied.placed) == ((1,), 0)
