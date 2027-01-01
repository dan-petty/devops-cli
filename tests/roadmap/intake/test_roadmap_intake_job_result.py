"""Intake logs one result line for each candidate that it writes (#4845)."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import pytest

from devops_cli.exceptions.roadmap import RoadmapItemChangedError
from devops_cli.roadmap.intake.intake import apply_intake
from devops_cli.roadmap.intake.intake_jev import JevIntakeModel
from devops_cli.roadmap.job_grade import GradeWindow
from devops_cli.roadmap.job_grade_report import grade_report
from devops_cli.server.json_logs import JsonLogFormatter
from tests.support.fakes.http import WebFake
from tests.support.fakes.loki import LokiFake
from tests.support.roadmap_intake import REPO, FakeModel, Roadmap
from tests.support.roadmap_job_grades import LOKI_URL, SERVICE_STREAM
from tests.support.roadmap_job_result import result_fields

if TYPE_CHECKING:
    from tests.support.fakes.jev import JevFake

pytestmark = pytest.mark.usefixtures("keyring_store")


def test_each_candidate_logs_one_line_with_its_result_and_the_class_of_a_failed_write(
    roadmap: Roadmap, caplog: pytest.LogCaptureFixture
) -> None:
    """A placed candidate, a possible duplicate that intake places too, a proposal off the lists
    and a candidate whose write fails give one line each, in the order of the plan."""
    placed = roadmap.issue("Cache embeddings")
    duplicate = roadmap.issue("Keep embeddings cached")
    skipped = roadmap.issue("Odd proposal")
    failing = roadmap.issue("Write refused")
    model = FakeModel(
        duplicates={"Keep embeddings cached": "Cache embeddings"},
        proposals={"Odd proposal": {"value": "Enormous"}},
    )
    roadmap.store.fail_write(write="set_field", item=failing)
    plan = roadmap.plan(model)

    with caplog.at_level(logging.INFO):
        apply_intake(roadmap.store, plan, repo=REPO)

    assert result_fields(caplog) == [
        {
            "job": "intake",
            "repo": REPO,
            "item": f"#{number}",
            "result": result,
            "success": success,
            "class": failure,
            "infra": infra,
            "first_pass": first_pass,
            **extra,
            "fallbacks": "0",
            "tokens": "0",
            "pipeline": "1",
            "unit": "-",
        }
        for number, result, success, failure, infra, first_pass, extra in (
            (placed, "placed", "true", "none", "false", "true", {"attempt": "1"}),
            (duplicate, "duplicate", "true", "none", "false", "true", {"attempt": "1"}),
            (skipped, "skipped", "false", "none", "false", "false", {}),
            (failing, "failed", "false", "ci_infra", "true", "false", {"attempt": "1"}),
        )
    ]


def test_a_candidate_that_another_writer_changed_logs_no_line(
    roadmap: Roadmap, caplog: pytest.LogCaptureFixture
) -> None:
    """Another writer placed candidate 2 of 3 between the plan and the write, so its write raises
    `RoadmapItemChangedError`. That is no failure of intake, and the next plan decides the
    candidate again (#4042). So it logs no result line, and the two others log one each (#5166)."""
    first, changed, last = (roadmap.issue(f"feat: candidate {n}") for n in range(3))
    roadmap.store.fail_write(
        write="set_field",
        item=changed,
        error=RoadmapItemChangedError(f"#{changed}'s Status changed since the plan."),
    )
    plan = roadmap.plan(FakeModel())

    with caplog.at_level(logging.INFO):
        apply_intake(roadmap.store, plan, repo=REPO)

    assert [(line["item"], line["result"], line["class"]) for line in result_fields(caplog)] == [
        (f"#{first}", "placed", "none"),
        (f"#{last}", "placed", "none"),
    ]


def test_single_candidate_logs_triage_tokens_and_feeds_eval_grades(
    roadmap: Roadmap, caplog: pytest.LogCaptureFixture, web: WebFake
) -> None:
    """One candidate's decision and result line carry the triage model tokens, giving `eval
    grades` a non-null efficiency row for intake (#7150)."""
    roadmap.issue("feat: log intake tokens")
    plan = roadmap.plan(FakeModel(propose_tokens=123))

    assert plan.decisions[0].tokens == 123

    caplog.clear()
    with caplog.at_level(logging.INFO):
        apply_intake(roadmap.store, plan, repo=REPO)

    fields = result_fields(caplog)
    assert [row["tokens"] for row in fields] == ["123"]

    intake_records = [r for r in caplog.records if "job=intake" in r.getMessage()]
    loki = LokiFake()
    loki.push(SERVICE_STREAM, JsonLogFormatter().format(intake_records[0]))
    loki.serve(web)
    grades = grade_report(GradeWindow.D7, None, LOKI_URL)
    row = next(w for w in grades.workflows if w.job == "intake" and w.repo == REPO)
    assert row.efficiency is not None
    assert row.efficiency.tokens_p50 == 123.0


def test_shared_embedding_batch_splits_tokens_across_candidates(
    roadmap: Roadmap, caplog: pytest.LogCaptureFixture
) -> None:
    """Embedding batch tokens split evenly across the checked candidates served by the batch, with
    any remainder on the first checked candidate so the sum equals the batch total (#7150)."""
    roadmap.issue("feat: candidate alpha")
    roadmap.issue("feat: candidate beta")
    plan = roadmap.plan(FakeModel(embed_tokens=100))

    assert [d.tokens for d in plan.decisions] == [50, 50]

    caplog.clear()
    with caplog.at_level(logging.INFO):
        apply_intake(roadmap.store, plan, repo=REPO)

    assert [row["tokens"] for row in result_fields(caplog)] == ["50", "50"]

    roadmap.issue("feat: candidate gamma")
    roadmap.issue("feat: candidate delta")
    odd_plan = roadmap.plan(FakeModel(embed_tokens=101))
    assert [d.tokens for d in odd_plan.decisions] == [51, 50]
    assert sum(d.tokens for d in odd_plan.decisions) == 101


def test_each_result_line_counts_only_the_fallbacks_of_its_candidate(
    roadmap: Roadmap, jev: JevFake, caplog: pytest.LogCaptureFixture
) -> None:
    """Two candidates that Jev refuses log one fallback each, and the candidate that Jev
    answers after them logs none and a first pass (#12260)."""
    first = roadmap.issue("feat: candidate one")
    second = roadmap.issue("feat: candidate two")
    answered = roadmap.issue("feat: candidate three")
    jev.fail(503, times=2)
    plan = roadmap.plan(JevIntakeModel(FakeModel(), jev.model))

    with caplog.at_level(logging.INFO):
        apply_intake(roadmap.store, plan, repo=REPO)

    assert [
        (row["item"], row["fallbacks"], row["first_pass"]) for row in result_fields(caplog)
    ] == [
        (f"#{first}", "1", "false"),
        (f"#{second}", "1", "false"),
        (f"#{answered}", "0", "true"),
    ]


def test_a_failed_write_after_a_jev_fallback_logs_one_fallback(
    roadmap: Roadmap, jev: JevFake, caplog: pytest.LogCaptureFixture
) -> None:
    failing = roadmap.issue("feat: write refused")
    jev.fail(503, times=1)
    roadmap.store.fail_write(write="set_field", item=failing)
    plan = roadmap.plan(JevIntakeModel(FakeModel(), jev.model))

    with caplog.at_level(logging.INFO):
        apply_intake(roadmap.store, plan, repo=REPO)

    assert [
        (row["item"], row["fallbacks"], row["first_pass"]) for row in result_fields(caplog)
    ] == [(f"#{failing}", "1", "false")]
