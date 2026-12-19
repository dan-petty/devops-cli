"""The outcome of each intake candidate and the seconds of the implement steps (#4067).

Intake. `apply_intake` adds 1 to `devops_cli_roadmap_intake_candidates_total` for each candidate,
under `repo` and `result`: `placed`, `duplicate`, `skipped` or `failed`. The row sends 0 for the
four results of its repository before the first candidate.

Implement. The job sends one sample of `devops_cli_roadmap_step_seconds` with the row `implement`
for each call of the scoped checks, of the publish step and of the watch of the pull request
checks, with the steps `checks`, `publish` and `watch`. The label scheme is the one of the stage
row (#4066).

The intake rounds run over `Roadmap`, the in-memory store, and the implement runs over `job_world`,
where git runs for real and the project's commands and GitHub are faked at their edges. A command
moves the fake clock by a set number of seconds, so a sample holds a value that the test knows. The
collector is the fake of the OTLP fixture. The instruments are read inside the tests that need
them: the fail-to-pass replay loads this module against a base tree that does not declare them.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest

from devops_cli.exceptions import RoadmapIntakeError
from devops_cli.exceptions.git import GitHubOperationError, GitHubRateLimitError
from devops_cli.exceptions.roadmap import RoadmapItemChangedError
from devops_cli.roadmap.intake.intake import apply_intake, raise_for_failed_placements
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.paths import REPO_ROOT
from tests.support.roadmap_implement import JobWorld
from tests.support.roadmap_intake import FakeModel, Roadmap
from tests.support.roadmap_run import (
    NOW,
    PLANNED,
    REPO,
    REPO_DIR,
    Clock,
    IntakeModel,
    run_intake_adapter,
)
from tests.support.roadmap_stage import STAGE_REPO

if TYPE_CHECKING:
    from pathlib import Path

    from tests.support.fakes.otlp import FakeCollector

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]

INTAKE_CANDIDATES = "devops_cli_roadmap_intake_candidates_total"
STEP_SECONDS = "devops_cli_roadmap_step_seconds"
INTAKE_RESULTS = {"placed", "duplicate", "skipped", "failed"}
Sample = tuple[dict[str, Any], int, float]


# ── Intake ────────────────────────────────────────────────────────────────────


def _outcomes(otlp: FakeCollector) -> dict[str, float]:
    """The sum of the counter for each `result` that has a point, after a check that every point
    holds the labels `repo` and `result` and no other, and that the repository is the one of the
    round. A call of `apply_intake` sends the results it counts; the zeros come from the round."""
    points = otlp.points(INTAKE_CANDIDATES)
    assert {tuple(sorted(attrs)) for attrs, _ in points} <= {("repo", "result")}
    assert {attrs["repo"] for attrs, _ in points} <= {REPO}
    found: dict[str, float] = {}
    for attrs, value in points:
        found[attrs["result"]] = found.get(attrs["result"], 0.0) + value
    return found


def _four_candidates(roadmap: Roadmap) -> tuple[FakeModel, int]:
    """One candidate for each result. `placed` is placed. `duplicate` is placed too, with the
    model naming `placed` as its possible original. `skipped` has a proposal off the lists. The
    write of `failed` fails. The model and the number of the candidate whose write fails."""
    roadmap.issue("Cache embeddings")
    roadmap.issue("Keep embeddings cached")
    roadmap.issue("Odd proposal")
    failing = roadmap.issue("Write refused")
    model = FakeModel(
        duplicates={"Keep embeddings cached": "Cache embeddings"},
        proposals={"Odd proposal": {"value": "Enormous"}},
    )
    return model, failing


def test_intake_outcome_each_candidate_counts_once_under_its_result(
    roadmap: Roadmap, otlp: FakeCollector
) -> None:
    """Four candidates give the four results, and the counter holds 1 for each, under the
    repository of the round."""
    model, failing = _four_candidates(roadmap)
    roadmap.store.fail_write(write="set_field", item=failing)
    plan = roadmap.plan(model)

    applied = apply_intake(roadmap.store, plan, repo=REPO)

    assert (len(applied.failed), _outcomes(otlp)) == (
        1,
        {"placed": 1.0, "duplicate": 1.0, "skipped": 1.0, "failed": 1.0},
    )


def test_intake_outcome_a_possible_duplicate_is_placed_and_counts_once_as_duplicate(
    roadmap: Roadmap, otlp: FakeCollector
) -> None:
    """The verdict of the model only flags the candidate (the owner rule of 2026-10-25): intake
    still places it, and the candidate counts under `duplicate` and not under `placed`."""
    original = roadmap.finished("Cache embeddings")
    copy = roadmap.issue("Keep embeddings cached")
    plan = roadmap.plan(FakeModel(duplicates={"Keep embeddings cached": "Cache embeddings"}))

    apply_intake(roadmap.store, plan, repo=REPO)

    (decision,) = plan.decisions
    assert (decision.possible_duplicate, roadmap.fields(copy)[0], original != copy) == (
        original,
        "New",
        True,
    )
    assert _outcomes(otlp) == {"duplicate": 1.0}


def test_intake_outcome_an_item_a_person_changed_counts_as_skipped_and_not_as_failed(
    roadmap: Roadmap, otlp: FakeCollector
) -> None:
    """The write refuses before it changes anything, and the next plan decides the candidate
    again: it is skipped and not failed (#4042)."""
    first = roadmap.issue("feat: first")
    changed = roadmap.issue("feat: changed")
    roadmap.store.fail_write(
        write="set_field",
        item=changed,
        error=RoadmapItemChangedError(f"#{changed}'s Status changed since the plan."),
    )
    plan = roadmap.plan(FakeModel())

    applied = apply_intake(roadmap.store, plan, repo=REPO)

    assert (applied.placed, applied.failed, roadmap.fields(first)[0]) == (1, (), "New")
    assert _outcomes(otlp) == {"placed": 1.0, "skipped": 1.0}


def test_intake_outcome_a_rate_limit_ends_the_round_and_counts_the_candidates_that_were_written(
    roadmap: Roadmap, otlp: FakeCollector
) -> None:
    """Every later write would be refused too (#983), so the error goes on and the candidates
    after it count nothing."""
    for n in range(3):
        roadmap.issue(f"feat: candidate {n}")
    plan = roadmap.plan(FakeModel())
    refused = plan.decisions[1].subject.number
    roadmap.store.fail_write(
        write="set_field", item=refused, error=GitHubRateLimitError("No requests are left.")
    )

    with pytest.raises(GitHubRateLimitError, match="No requests are left"):
        apply_intake(roadmap.store, plan, repo=REPO)

    assert _outcomes(otlp) == {"placed": 1.0}


def test_intake_outcome_the_failed_count_matches_the_failed_placements_of_the_error(
    roadmap: Roadmap, otlp: FakeCollector
) -> None:
    """The counter and the error that names the failed candidates agree."""
    roadmap.issue("feat: fine")
    failing = roadmap.issue("feat: refused")
    roadmap.store.fail_write(write="set_field", item=failing, error=GitHubOperationError("422"))
    plan = roadmap.plan(FakeModel())

    applied = apply_intake(roadmap.store, plan, repo=REPO)
    with pytest.raises(RoadmapIntakeError) as raised:
        raise_for_failed_placements(applied)

    assert list(raised.value.failed_items) == [failing]
    assert _outcomes(otlp)["failed"] == float(len(applied.failed))


def _round(store: InMemoryRoadmapStore, tmp_path: Path) -> None:
    """Run the intake row of the Service over `store`."""
    repo_dir = tmp_path / REPO_DIR
    repo_dir.mkdir(parents=True)
    run_intake_adapter(store=store, repo=REPO, repo_dir=repo_dir, now=NOW, model=IntakeModel())


def _store(*candidates: str) -> InMemoryRoadmapStore:
    store = InMemoryRoadmapStore(clock=Clock())
    store.seed_file(".github/labels.yml", '- name: "type/feature"\n  color: "a2eeef"\n')
    store.seed_milestone(PLANNED)
    for title in candidates:
        store.seed_issue(title)
    return store


def test_intake_outcome_a_round_with_no_candidate_sends_zero_for_the_four_results(
    tmp_path: Path, otlp: FakeCollector
) -> None:
    """The series of a repository exist before its first candidate, so a rate or an increase
    query finds them. A round that decides nothing sends the four zeros."""
    _round(_store(), tmp_path)

    assert _outcomes(otlp) == {"placed": 0.0, "duplicate": 0.0, "skipped": 0.0, "failed": 0.0}


def test_intake_outcome_a_round_that_places_one_candidate_holds_zero_for_the_other_results(
    tmp_path: Path, otlp: FakeCollector
) -> None:
    _round(_store("feat: one candidate"), tmp_path)

    assert _outcomes(otlp) == {"placed": 1.0, "duplicate": 0.0, "skipped": 0.0, "failed": 0.0}


def test_intake_outcome_the_instrument_is_a_counter_with_its_series_count_and_documented() -> None:
    from devops_cli.telemetry.instruments import INSTRUMENTS, InstrumentKind

    declared = {instrument.name: instrument for instrument in INSTRUMENTS}
    documented = (REPO_ROOT / "docs" / "TELEMETRY.md").read_text(encoding="utf-8")

    assert INTAKE_CANDIDATES in declared, "the instrument is not declared"
    instrument = declared[INTAKE_CANDIDATES]
    assert (instrument.kind, instrument.unit, INTAKE_CANDIDATES in documented) == (
        InstrumentKind.COUNTER,
        "1",
        True,
    )
    for word in ("repo", "result", *sorted(INTAKE_RESULTS)):
        assert word in instrument.description
    assert "4 series" in instrument.description
    assert "4 series" in documented


# ── Implement ─────────────────────────────────────────────────────────────────


def _steps(otlp: FakeCollector) -> list[Sample]:
    """Each point of the step seconds histogram, as (attributes, count, sum), in a stable order."""
    found: list[Sample] = []
    for metric in otlp.metrics:
        if metric["name"] != STEP_SECONDS:
            continue
        for point in metric["exponentialHistogram"]["dataPoints"]:
            attrs = {a["key"]: next(iter(a["value"].values())) for a in point["attributes"]}
            found.append((attrs, int(point["count"]), point["sum"]))
    return sorted(found, key=lambda sample: sorted(sample[0].items()))


@pytest.mark.parametrize("world", ["job_world", "planned_world"], ids=["staged", "planned"])
def test_implement_step_a_run_emits_one_sample_for_the_publish(
    request: pytest.FixtureRequest, otlp: FakeCollector, world: str
) -> None:
    """The push of the branch and the draft are the one timed step of the implement row, for a
    Staged item and for a Planned item with no branch yet (#4067)."""
    job: JobWorld = request.getfixturevalue(world)

    applied = job.run(job.delivers())

    [(attrs, count, _)] = _steps(otlp)
    assert applied.drafted == (1,)
    assert (attrs, count) == (
        {"repo": STAGE_REPO, "row": "implement", "step": "publish", "result": "ok"},
        1,
    )
