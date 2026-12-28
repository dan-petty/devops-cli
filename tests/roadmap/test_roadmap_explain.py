"""`devops roadmap explain`: why each job takes an item or leaves it out (#2911). Git runs for real
on a clone with an `origin`, and GitHub is faked."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
import time_machine

from devops_cli.config import settings
from devops_cli.config.constants import (
    CONST_ROADMAP_IMPLEMENT_FILE_MAX_TOKENS,
    CONST_ROADMAP_REFINE_COMMENT_MARKER,
    CONST_ROADMAP_REFINE_END_MARKER,
    CONST_ROADMAP_REFINE_START_MARKER,
    CONST_ROADMAP_STAGE_COMMENT_MARKER,
)
from devops_cli.git import worktree_add
from devops_cli.lang import MESSAGES
from devops_cli.roadmap import planned
from devops_cli.roadmap.adr import read_adrs
from devops_cli.roadmap.alternatives import adr_hash_of
from devops_cli.roadmap.body_hash import body_hashes, hash_text
from devops_cli.roadmap.explain import (
    Explanation,
    JobVerdict,
    explain_item,
    render_explanation,
)
from devops_cli.roadmap.failure import FailureClass
from devops_cli.roadmap.implement.consecutive_failures import get_consecutive_failures
from devops_cli.roadmap.implement.implement import parse_implement_filters
from devops_cli.roadmap.stage.stage import parse_filters
from devops_cli.roadmap.stage.stage_rejected import RejectedPlan
from devops_cli.roadmap.stores.store import (
    AlternativesRecordKey,
    GitHubState,
    ImplementRecordKey,
    ItemField,
    RefineRecordKey,
    StageRecordKey,
)
from tests.support.roadmap_implement import (
    TITLE,
    JobWorld,
    branch_of,
    push_staged_branch,
    route_pull_status,
    seed_staged,
)
from tests.support.roadmap_stage import STAGE_REPO

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]

LOW = ("type/bug", "effort/low")
TEXTS = MESSAGES.roadmap


def _seed(
    world: JobWorld,
    *,
    labels: tuple[str, ...] = LOW,
    status: str = "Ready",
    priority: str = "P1-High",
    state: GitHubState = GitHubState.OPEN,
    title: str = "fix(roadmap): another job drops a label",
    sub_issues: int = 0,
) -> int:
    return world.store.seed_issue(
        title,
        body="The job drops a label.",
        labels=labels,
        fields={ItemField.STATUS: status, ItemField.PRIORITY: priority},
        author_association="OWNER",
        state=state,
        sub_issues=sub_issues,
    )


def _explain(
    world: JobWorld,
    number: int,
    *,
    stage: tuple[str, ...] = (),
    implement: tuple[str, ...] = (),
    stage_limit: int = 3,
    implement_limit: int = 1,
    planned_limit: int | None = None,
) -> Explanation:
    return explain_item(
        world.store,
        repo=STAGE_REPO,
        source=world.repo.clone,
        number=number,
        stage_filters=parse_filters(stage),
        implement_filters=parse_implement_filters(implement),
        stage_limit=stage_limit,
        implement_limit=implement_limit,
        planned_limit=planned_limit,
    )


def test_an_item_of_high_effort_names_the_filter_family_and_the_values_it_takes(
    job_world: JobWorld,
) -> None:
    number = _seed(job_world, labels=("type/bug", "effort/high"), status="Planned")

    explained = _explain(job_world, number)

    assert explained.implement == JobVerdict(
        False, "The filter takes effort low or medium. The item has effort high."
    )
    assert explained.stage == JobVerdict(
        False, "The filter takes status ready. The item has status planned."
    )


def test_explain_names_the_effort_set_and_whether_the_fallback_applies(
    job_world: JobWorld,
) -> None:
    job_world.store.add_label(job_world.number, "owner/agent")
    medium = seed_staged(job_world.store, labels=("type/bug", "effort/medium"), pull=6)
    push_staged_branch(job_world.repo, number=medium)
    route_pull_status(job_world.api, pull=6, branch=branch_of(medium))

    explained = _explain(job_world, medium)
    line = TEXTS.explain_effort_line.format(
        efforts="low,medium", state=TEXTS.explain_effort_applies
    )

    assert (explained.implement, explained.implement_effort) == (JobVerdict(True), line)
    lines = render_explanation(explained).splitlines()
    assert lines[-2] == line


def test_a_medium_effort_item_waits_for_the_low_effort_item_that_the_run_takes(
    job_world: JobWorld,
) -> None:
    medium = seed_staged(job_world.store, labels=("type/bug", "effort/medium"), pull=6)
    push_staged_branch(job_world.repo, number=medium)
    route_pull_status(job_world.api, pull=6, branch=branch_of(medium))

    explained = _explain(job_world, medium)

    assert (explained.implement, explained.implement_effort) == (
        JobVerdict(False, TEXTS.implement_job_effort_later.format(effort="low")),
        TEXTS.explain_effort_line.format(
            efforts="low,medium", state=TEXTS.explain_effort_not_applies
        ),
    )


def test_the_fallback_does_not_apply_to_a_medium_effort_item_when_no_pass_takes_an_item(
    job_world: JobWorld,
) -> None:
    job_world.store.add_label(job_world.number, "owner/agent")
    medium = _seed(job_world, labels=("type/bug", "effort/medium"))

    explained = _explain(job_world, medium)

    assert explained.implement_effort == TEXTS.explain_effort_line.format(
        efforts="low,medium", state=TEXTS.explain_effort_not_applies
    )


def test_the_effort_line_says_the_set_does_not_apply_when_the_filter_names_effort(
    job_world: JobWorld,
) -> None:
    explained = _explain(job_world, job_world.number, implement=("effort=low",))

    assert explained.implement_effort == TEXTS.explain_effort_explicit


def test_a_claimed_item_names_its_owner_for_both_jobs(job_world: JobWorld) -> None:
    number = _seed(job_world, labels=(*LOW, "owner/human"))

    explained = _explain(job_world, number)

    assert (explained.stage, explained.implement) == (
        JobVerdict(False, "It is claimed by human."),
        JobVerdict(False, "It is claimed by human."),
    )


def test_a_stopped_item_names_its_stop_for_the_implement_job(job_world: JobWorld) -> None:
    held = job_world.store.item(job_world.number)
    assert held is not None
    job_world.store.set_marks(
        held,
        {
            ImplementRecordKey.STOPPED: "group 2",
            ImplementRecordKey.FAILURE: "check_failed",
        },
    )

    explained = _explain(job_world, job_world.number)

    assert explained.implement == JobVerdict(
        False, TEXTS.implement_left_stopped.format(stopped="group 2")
    )
    stop = getattr(explained, "stop", None)
    assert stop is not None, "the explanation gives no stop of the item"
    assert (stop.step, stop.failure_class) == ("group 2", "check_failed")
    lines = render_explanation(explained).splitlines()
    assert "Stop: step group 2." in lines
    assert "Stop class: check_failed." in lines
    assert "Stop action left: none is recorded." in lines

    job_world.store.set_marks(held, {ImplementRecordKey.LEFT_ACTION: "wait"})

    acted = _explain(job_world, job_world.number)

    assert acted.stop is not None
    assert acted.stop.action_left == "wait"
    assert "Stop action left: `wait`." in render_explanation(acted).splitlines()

    bare = _seed(job_world)
    bare_item = job_world.store.item(bare)
    assert bare_item is not None
    job_world.store.set_marks(bare_item, {ImplementRecordKey.STOPPED: "group 3"})

    bare_lines = render_explanation(_explain(job_world, bare)).splitlines()

    assert "Stop: step group 3." in bare_lines
    assert "Stop class: none is recorded." in bare_lines
    assert "Stop action left: none is recorded." in bare_lines


def test_an_unplanned_item_is_taken_by_stage_and_left_out_by_implement(
    job_world: JobWorld,
) -> None:
    number = _seed(job_world)

    explained = _explain(job_world, number)

    assert explained.stage == JobVerdict(True)
    assert explained.implement == JobVerdict(
        False, TEXTS.implement_left_not_staged.format(branch="main")
    )


def test_a_recorded_group_over_the_budget_is_the_reason_of_the_stage_job(
    job_world: JobWorld,
) -> None:
    number = _seed(job_world)
    held = job_world.store.item(number)
    assert held is not None
    job_world.store.set_marks(
        held,
        {
            StageRecordKey.NEEDS_SPLIT: "The first group (9000 tokens)",
            StageRecordKey.FILE_CAP: str(CONST_ROADMAP_IMPLEMENT_FILE_MAX_TOKENS),
        },
    )

    explained = _explain(job_world, number)

    assert explained.stage == JobVerdict(
        False,
        TEXTS.stage_left_recorded_split.format(
            detail="The first group (9000 tokens)", number=number
        ),
    )


def test_a_rejected_plan_is_the_reason_of_the_stage_job_and_names_the_pull_request(
    job_world: JobWorld,
) -> None:
    number = _seed(job_world)
    held = job_world.store.item(number)
    assert held is not None
    rejected = RejectedPlan(
        pull=7,
        text_hash=body_hashes(held.body)[0],
        closed_at=datetime(2026, 11, 2, 20, 22, 45, tzinfo=UTC),
    )
    job_world.store.set_marks(held, {StageRecordKey.REJECTED: rejected.record})

    explained = _explain(job_world, number)

    assert explained.stage == JobVerdict(False, TEXTS.stage_left_rejected.format(pull=7))
    assert "#7" in explained.stage.reason


def test_a_repository_without_openspec_is_the_reason_of_the_stage_job(
    job_world: JobWorld,
) -> None:
    """The stage job holds each item of a repository whose default branch has no
    `openspec/config.yaml`, and explain prints that reason (#4629)."""
    job_world.repo.untrack("openspec/config.yaml")
    number = _seed(job_world)

    explained = _explain(job_world, number)

    assert explained.stage == JobVerdict(
        False, TEXTS.stage_left_no_openspec.format(path="openspec/config.yaml", branch="main")
    )


def test_explain_names_open_onboarding_issue_when_openspec_is_missing(
    job_world: JobWorld,
) -> None:
    """When `stage` holds an item due to missing OpenSpec config, `explain` names the open
    onboarding issue holding the onboarding marker (#4664)."""
    from devops_cli.config.constants import CONST_ROADMAP_ONBOARD_ISSUE_MARKER

    job_world.repo.untrack("openspec/config.yaml")
    number = _seed(job_world)
    onboarding = job_world.store.create_issue(
        "chore(repo): onboard repository dependencies",
        f"{CONST_ROADMAP_ONBOARD_ISSUE_MARKER}\n\nMissing: `openspec/config.yaml`.\n",
    )

    explained = _explain(job_world, number)
    rendered = render_explanation(explained)

    assert explained.onboarding_issue == onboarding.number
    assert f"#{onboarding.number}" in rendered


def test_explain_names_no_onboarding_issue_that_quotes_the_marker(job_world: JobWorld) -> None:
    """The finder applies the start-of-body test of the roadmap listing: an issue that holds the
    marker after other text is a work item that quotes it, not the onboarding issue of the
    repository (#8469)."""
    from devops_cli.config.constants import CONST_ROADMAP_ONBOARD_ISSUE_MARKER

    job_world.repo.untrack("openspec/config.yaml")
    number = _seed(job_world)
    quoting = job_world.store.create_issue(
        "chore(repo): onboard repository dependencies",
        f"The body.\n\n{CONST_ROADMAP_ONBOARD_ISSUE_MARKER}\n",
    )

    explained = _explain(job_world, number)
    rendered = render_explanation(explained)

    assert (explained.onboarding_issue, f"#{quoting.number}" in rendered) == (None, False)


def test_a_closed_issue_and_a_missing_issue_give_the_shared_reasons(job_world: JobWorld) -> None:
    closed = _seed(job_world, state=GitHubState.CLOSED)

    reasons = [
        (e.stage.reason, e.implement.reason)
        for e in (_explain(job_world, closed), _explain(job_world, 999))
    ]

    assert reasons == [
        (TEXTS.item_left_closed, TEXTS.item_left_closed),
        (TEXTS.item_left_missing, TEXTS.item_left_missing),
    ]


def test_an_onboarding_issue_names_the_onboarding_reason_and_its_title(
    job_world: JobWorld,
) -> None:
    """The onboarding issue is the status record of the Service, which no job takes, so the
    explanation names that reason and keeps the title of the issue (#8949)."""
    from devops_cli.config.constants import CONST_ROADMAP_ONBOARD_ISSUE_MARKER

    title = "chore(repo): onboard repository dependencies"
    number = job_world.store.seed_issue(
        title,
        body=f"{CONST_ROADMAP_ONBOARD_ISSUE_MARKER}\n\nMissing: `openspec/config.yaml`.\n",
        fields={ItemField.PRIORITY: "P2-Medium"},
        author_association="OWNER",
    )

    explained = _explain(job_world, number)

    onboarding = JobVerdict(False, TEXTS.item_left_onboarding)
    assert (explained.refine, explained.stage, explained.implement) == (
        onboarding,
        onboarding,
        onboarding,
    )
    assert explained.title == title
    assert f"# {STAGE_REPO} #{number}: {title}" in render_explanation(explained).splitlines()
    assert "onboarding status record of the Service" in TEXTS.item_left_onboarding
    assert "no row needs an action" in TEXTS.item_left_onboarding
    assert "no person step or agent step is open" in TEXTS.item_left_onboarding


def test_an_issue_of_a_skipped_author_names_the_bot_author_reason(
    job_world: JobWorld, config: Callable[..., Path]
) -> None:
    """A bot of `roadmap.skip_authors` owns its issue and writes it again each run, so no job
    takes it, and the explanation names that filter (#6038, #8949)."""
    config(roadmap={"skip_authors": ["another-tool[bot]"]})
    title = "Dependency Dashboard"
    number = job_world.store.seed_issue(
        title,
        body="The tool writes this issue again each run.",
        fields={ItemField.PRIORITY: "P2-Medium"},
        author_login="another-tool[bot]",
    )

    explained = _explain(job_world, number)

    skipped = JobVerdict(False, TEXTS.item_left_skipped_author)
    assert (explained.refine, explained.stage, explained.implement) == (skipped, skipped, skipped)
    assert explained.title == title


def test_an_issue_with_no_priority_names_the_missing_label(job_world: JobWorld) -> None:
    """The last filter of the listing is the Priority label, and the reason names it (#8949)."""
    number = job_world.store.seed_issue(
        "fix(roadmap): a candidate that no job takes",
        body="The body.",
        labels=("type/bug",),
        author_association="OWNER",
    )

    explained = _explain(job_world, number)

    missing = JobVerdict(False, TEXTS.item_left_no_priority)
    assert (explained.refine, explained.stage, explained.implement) == (missing, missing, missing)


def test_each_reason_has_its_message_and_the_docstrings_name_each_filter() -> None:
    """The one generic text is gone, and the docstrings of the two `item` reads and of
    `Explanation` name the onboarding issue and the skipped author (#8949)."""
    from devops_cli.roadmap.stores.github_store import GitHubRoadmapStore
    from devops_cli.roadmap.stores.store import RoadmapStore

    source = Path(__file__).resolve().parents[2] / "src" / "devops_cli"
    texts = "".join(path.read_text(encoding="utf-8") for path in sorted(source.rglob("*.py")))
    docstrings = (
        RoadmapStore.item.__doc__ or "",
        GitHubRoadmapStore.item.__doc__ or "",
        Explanation.__doc__ or "",
    )

    assert "item_left_not_item" not in texts
    assert [
        TEXTS.item_left_missing,
        TEXTS.item_left_skipped_author,
        TEXTS.item_left_no_priority,
    ] == [
        "It is not an item of the roadmap: the issue does not exist or is a pull request.",
        "It is not an item of the roadmap: its author is in `roadmap.skip_authors`.",
        "It is not an item of the roadmap: it has no Priority label.",
    ]
    assert "onboarding status record of the Service" in TEXTS.item_left_onboarding
    assert [("onboarding" in text, "skip_authors" in text) for text in docstrings] == [
        (True, True),
        (True, True),
        (True, True),
    ]


def test_an_item_behind_a_full_limit_names_the_limit(job_world: JobWorld) -> None:
    first = _seed(job_world, priority="P0-Critical")
    second = _seed(job_world, priority="P2-Medium", title="fix(roadmap): a third job drops it")

    taken = _explain(job_world, first, stage_limit=1)
    behind = _explain(job_world, second, stage_limit=1)

    assert (taken.stage, behind.stage) == (
        JobVerdict(True),
        JobVerdict(False, TEXTS.item_left_limit.format(limit=1)),
    )


def test_the_planned_limit_names_the_setting_and_the_count_for_the_stage_job(
    job_world: JobWorld,
) -> None:
    _seed(job_world, status="Planned", title="fix(roadmap): a first plan waits")
    _seed(job_world, status="Planned", title="fix(roadmap): a second plan waits")
    number = _seed(job_world, priority="P2-Medium")

    held = _explain(job_world, number, planned_limit=2)
    free = _explain(job_world, number, planned_limit=3)

    assert held.stage == JobVerdict(
        False,
        TEXTS.stage_left_planned_limit.format(
            count=2, limit=2, priorities="P0-Critical or P1-High"
        ),
    )
    assert "roadmap.stage.planned_limit" in held.stage.reason
    assert "The count of Planned items is 2" in held.stage.reason
    assert "P0-Critical or P1-High" in held.stage.reason
    assert free.stage == JobVerdict(True)


def test_a_p1_item_passes_the_planned_limit_for_the_stage_job(job_world: JobWorld) -> None:
    _seed(job_world, status="Planned", title="fix(roadmap): a first plan waits")
    number = _seed(job_world, priority="P1-High")

    assert _explain(job_world, number, planned_limit=1).stage == JobVerdict(True)


def test_the_planned_limit_is_the_setting_when_the_option_is_absent(
    job_world: JobWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_STAGE_PLANNED_LIMIT", "1")
    settings.reset_settings_cache()
    _seed(job_world, status="Planned", title="fix(roadmap): a first plan waits")
    number = _seed(job_world, priority="P2-Medium")

    explained = _explain(job_world, number)

    assert explained.stage.reason == TEXTS.stage_left_planned_limit.format(
        count=1, limit=1, priorities="P0-Critical or P1-High"
    )


def test_the_staged_item_is_taken_by_the_implement_job(job_world: JobWorld) -> None:
    explained = _explain(job_world, job_world.number)

    assert explained.implement == JobVerdict(True)


def test_explain_names_the_hold_of_the_implement_lane(job_world: JobWorld) -> None:
    """The line gives the cause and the start time; the verdict of the item does not change
    (#11389)."""
    number = seed_staged(job_world.store)
    free = _explain(job_world, number)
    for hour in (2, 2, 2, 3):
        get_consecutive_failures().failed(
            STAGE_REPO,
            FailureClass.JOB_START_FAILED.value,
            at=datetime(2026, 12, 14, hour, 0, tzinfo=UTC),
        )

    held = _explain(job_world, number)

    line = (
        "Implement lane of the repository: held since 2026-12-14T02:00:00Z, cause job_start_failed."
    )
    assert held.implement == free.implement
    assert [line in render_explanation(report).splitlines() for report in (free, held)] == [
        False,
        True,
    ]


def test_explain_calls_no_model_and_writes_nothing(
    job_world: JobWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_: object, **__: object) -> None:
        raise AssertionError("explain called a model")

    monkeypatch.setattr("devops_cli.ai.client.factory.get_llm_client", refuse)
    number = _seed(job_world)
    before = (job_world.store.job_writes, job_world.store.comments_on(number))

    _explain(job_world, number)
    _explain(job_world, job_world.number)

    assert (job_world.store.job_writes, job_world.store.comments_on(number)) == before


def test_explain_reads_the_branches_and_the_plans_once_for_both_jobs(
    job_world: JobWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The dry run lists each git read once, so a real run reads each once (#2911)."""
    reads: list[str] = []
    run, git = worktree_add.run_git_network, planned.git

    def counting_run(argv: list[str], **kwargs: Any) -> Any:
        reads.extend(arg for arg in argv if arg == "ls-remote")
        return run(argv, **kwargs)

    def counting_git(source: Path, *args: str, operation: str) -> str:
        reads.extend(arg for arg in args[:1] if arg in {"fetch", "ls-tree"})
        return git(source, *args, operation=operation)

    monkeypatch.setattr(worktree_add, "run_git_network", counting_run)
    monkeypatch.setattr(planned, "git", counting_git)

    _explain(job_world, _seed(job_world))

    assert sorted(reads) == ["fetch", "ls-remote", "ls-tree"]


def test_the_report_gives_yes_or_no_for_each_job_and_the_reason_of_a_no() -> None:
    explained = Explanation(
        STAGE_REPO,
        7,
        TITLE,
        JobVerdict(False, "The item waits on a person. Reply."),
        JobVerdict(False, "It is claimed by human."),
        JobVerdict(True),
    )

    assert render_explanation(explained).splitlines() == [
        f"# {STAGE_REPO} #7: {TITLE}",
        "Filters (process settings): stage none; implement none.",
        "",
        "Refine job: no. The item waits on a person. Reply.",
        "Stage job: no. It is claimed by human.",
        "Implement job: yes.",
        "Follow the run with `devops roadmap follow 7`.",
    ]


def test_the_output_names_the_follow_command() -> None:
    explained = Explanation(
        STAGE_REPO,
        7,
        TITLE,
        JobVerdict(True),
        JobVerdict(True),
        JobVerdict(True),
    )

    assert (
        "Follow the run with `devops roadmap follow 7`."
        in render_explanation(explained).splitlines()
    )


# ── The cause of a refine wait (#3483) ───────────────────────────────────────────────────


def _refine_wait(world: JobWorld, number: int, step: str, text: str) -> None:
    """Record a refine round that left the item waiting on `step`, with `text` in its comment."""
    held = world.store.item(number)
    assert held is not None
    world.store.set_marks(
        held,
        {RefineRecordKey.BODY_HASH: hash_text(held.body), RefineRecordKey.NEXT_STEP: step},
    )
    world.store.seed_comment(number, f"{CONST_ROADMAP_REFINE_COMMENT_MARKER}\n{text}")


def test_an_item_that_waits_on_a_person_names_the_wait_and_what_ends_it(
    job_world: JobWorld,
) -> None:
    number = _seed(job_world, status="New")
    _refine_wait(job_world, number, "person", "- Which store holds the record?")

    explained = _explain(job_world, number)

    assert explained.refine == JobVerdict(
        False,
        "The item waits on a person. " + TEXTS.refine_left_person_hint,
    )


def test_the_refine_verdict_reads_the_tree_of_the_default_branch(job_world: JobWorld) -> None:
    """A round of the Service reads the tree of the default branch, so explain reads it too: a file
    that `origin/main` holds and the `HEAD` of the clone does not is a path of the wait (#6444)."""
    watched = "src/watched.py"
    job_world.repo.track({watched: "VALUE = 1\n"})
    job_world.repo.git("reset", "-q", "--hard", "HEAD~1")
    number = _seed(job_world, status="New")
    held = job_world.store.item(number)
    assert held is not None
    section = (
        f"{CONST_ROADMAP_REFINE_START_MARKER}\n## Proposed design\n\n"
        f"### Open questions\n- Does `{watched}` give the value?\n"
        f"{CONST_ROADMAP_REFINE_END_MARKER}"
    )
    job_world.store.write_issue_body(number, f"{held.body}\n\n{section}")
    held = job_world.store.item(number)
    assert held is not None
    body_hash, section_hash = body_hashes(held.body)
    job_world.store.set_marks(
        held,
        {
            RefineRecordKey.BODY_HASH: body_hash,
            RefineRecordKey.SECTION_HASH: section_hash,
            RefineRecordKey.NEXT_STEP: "person",
        },
    )
    job_world.store.seed_comment(
        number, f"{CONST_ROADMAP_REFINE_COMMENT_MARKER}\nSee Open questions."
    )
    commented = job_world.store.comments_on(number)[-1].created_at
    job_world.store.seed_commit(watched, at=commented + timedelta(minutes=5))

    explained = _explain(job_world, number)

    assert explained.refine == JobVerdict(True)


def test_an_item_that_the_stage_job_returned_twice_names_the_cause(job_world: JobWorld) -> None:
    number = _seed(job_world, status="New")
    held = job_world.store.item(number)
    assert held is not None
    hashed = hash_text(held.body)
    job_world.store.set_marks(
        held,
        {
            RefineRecordKey.BODY_HASH: hashed,
            RefineRecordKey.NEXT_STEP: "ready",
            RefineRecordKey.RETURNED_BODY_HASH: hashed,
        },
    )
    job_world.store.seed_comment(number, f"{CONST_ROADMAP_REFINE_COMMENT_MARKER}\nReady.")
    job_world.store.seed_comment(number, f"{CONST_ROADMAP_STAGE_COMMENT_MARKER}\nReturned.")

    explained = _explain(job_world, number)

    assert explained.refine == JobVerdict(
        False, "The item waits on a person. " + TEXTS.refine_stage_returned_twice
    )


def test_a_new_item_with_no_round_is_taken_and_a_ready_item_is_not(job_world: JobWorld) -> None:
    new = _seed(job_world, status="New")
    ready = _seed(job_world, status="Ready")
    refined = job_world.store.item(ready)
    assert refined is not None
    job_world.store.set_marks(
        refined,
        {
            RefineRecordKey.SECTION_HASH: "section",
            RefineRecordKey.BODY_HASH: body_hashes(refined.body)[0],
        },
    )

    assert (_explain(job_world, new).refine, _explain(job_world, ready).refine) == (
        JobVerdict(True),
        JobVerdict(False, TEXTS.refine_left_ready),
    )


def test_explain_item_prints_phase_and_phase_age(job_world: JobWorld) -> None:
    """The explanation report prints the pipeline phase and phase age of the item (#5495)."""
    number = _seed(job_world)
    item = job_world.store.item(number)
    assert item is not None
    job_world.store.set_field(item, ItemField.STATUS, "Ready")

    explained = _explain(job_world, number)
    assert explained.phase == "ready"
    assert explained.phase_age >= 0.0

    rendered = render_explanation(explained)
    assert "Phase: ready. Phase age: " in rendered


@pytest.mark.parametrize(
    ("marks", "claim", "after", "line"),
    [
        (
            {
                AlternativesRecordKey.FAILED_ERROR: "AIClientError",
                AlternativesRecordKey.FAILED_CLASS: "provider",
            },
            (),
            timedelta(minutes=30),
            "Alternatives check: the last check failed (provider). The next try comes after "
            "2026-12-14 13:00 UTC.",
        ),
        (
            {AlternativesRecordKey.FAILED_ERROR: "RefusedReply"},
            (),
            timedelta(days=4),
            "Alternatives check: the last check failed (RefusedReply). The next try comes after "
            "2026-12-19 12:00 UTC.",
        ),
        (
            {AlternativesRecordKey.FAILED_ERROR: "RefusedReply"},
            ("owner/agent",),
            timedelta(days=4),
            None,
        ),
    ],
    ids=["infrastructure", "refused", "claimed"],
)
def test_explain_gives_the_time_of_the_next_alternatives_check(
    job_world: JobWorld,
    config: Callable[..., Path],
    marks: dict[AlternativesRecordKey, str],
    claim: tuple[str, ...],
    after: timedelta,
    line: str | None,
) -> None:
    """An item in the delay of a failed check: no round takes it before that time (#11686)."""
    config(roadmap={"alternatives": {"retry_days": 5}})
    failed = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
    number = _seed(job_world, status="New", labels=(*LOW, *claim))
    item = job_world.store.item(number)
    assert item is not None
    job_world.store.set_marks(item, {AlternativesRecordKey.FAILED_AT: failed.isoformat(), **marks})

    with time_machine.travel(failed + after, tick=False):
        explained = _explain(job_world, number)
    shown = [
        entry
        for entry in render_explanation(explained).splitlines()
        if entry.startswith("Alternatives check:")
    ]

    assert shown == ([line] if line else [])
    assert "alternatives" not in explained.due_jobs

    with time_machine.travel(failed + timedelta(days=5), tick=False):
        assert _explain(job_world, number).alternatives_retry == ""


@pytest.mark.parametrize(
    ("days", "options", "is_due"),
    [
        pytest.param(1, "Redis", False, id="current"),
        pytest.param(8, "Redis", True, id="old"),
        pytest.param(1, "Memcached", True, id="other-adrs"),
    ],
)
def test_explain_names_an_alternatives_check_that_is_due(
    job_world: JobWorld, config: Callable[..., Path], days: int, options: str, is_due: bool
) -> None:
    """The check read the ADR of the store. `explain` reads the ADRs of the default branch from the
    clone, so it sends no request for them (#11798). A file in a folder below, and a commit that
    `origin` does not have, change nothing."""
    config(roadmap={"alternatives": {"recheck_days": 7}})
    path = "docs/adr/0001-queue-state.md"
    text = (
        "---\nstatus: accepted\ndate: 2026-10-23\ndecision-makers: [owner]\nissue: 7\n---\n"
        "# Keep queue state in Valkey\n\n## Considered Options\n\n- {options}, rejected\n"
    )
    job_world.store.seed_file(path, text.format(options="Redis"))
    archived = "docs/adr/archive/0002-queue-state.md"
    job_world.repo.track(
        {path: text.format(options=options), archived: text.format(options="Kafka")}
    )
    (job_world.repo.clone / path).write_text(text.format(options="NATS"), encoding="utf-8")
    job_world.repo.git("commit", "-q", "-a", "-m", "local only")
    checked = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
    number = _seed(job_world, status="New", title="feat(roadmap): name each label")
    item = job_world.store.item(number)
    assert item is not None
    marks = {
        AlternativesRecordKey.CHECKED_AT: checked.isoformat(),
        AlternativesRecordKey.BODY_HASH: body_hashes(item.body)[0],
        AlternativesRecordKey.ADR_HASH: adr_hash_of(read_adrs(job_world.store)),
    }
    job_world.store.set_marks(item, marks)
    reads = list(job_world.store.listed)

    with time_machine.travel(checked + timedelta(days=days), tick=False):
        explained = _explain(job_world, number)

    assert ("alternatives" in explained.due_jobs) is is_due
    assert "docs/adr" not in job_world.store.listed[len(reads) :]


@pytest.mark.parametrize(("draft", "expected"), [(True, "in-review"), (False, "ready-for-review")])
def test_explain_reads_the_draft_state_of_a_drafted_delivery(
    job_world: JobWorld, draft: bool, expected: str
) -> None:
    """The record cannot say whether a drafted delivery is still a draft, so the explanation reads
    the pull request of `implement.pr` for the phase (#6559)."""
    number = _seed(job_world)
    item = job_world.store.item(number)
    assert item is not None
    job_world.store.set_field(
        item,
        ItemField.STATUS,
        "In Review",
        marks={ImplementRecordKey.PR: "77", ImplementRecordKey.RESULT: "drafted"},
    )
    route_pull_status(job_world.api, {"state": "open", "draft": draft, "merged": False}, pull=77)

    assert _explain(job_world, number).phase == expected


def test_a_new_tracker_gets_the_refine_tracker_text(job_world: JobWorld) -> None:
    number = _seed(job_world, status="New", sub_issues=2)
    before_writes = job_world.store.job_writes
    before_comments = list(job_world.store.comments_on(number))
    before_body = job_world.store.read_issue_body(number)
    before_item = job_world.store.item(number)

    explained = _explain(job_world, number)

    assert explained.refine == JobVerdict(False, TEXTS.refine_left_tracker)
    assert job_world.store.job_writes == before_writes
    assert job_world.store.comments_on(number) == before_comments
    assert job_world.store.read_issue_body(number) == before_body
    assert job_world.store.item(number) == before_item


def test_explain_lists_open_sub_issues_blockers_and_related_issues_of_a_tracker(
    job_world: JobWorld,
) -> None:
    """Explaining a tracker keeps refine/stage tracker verdicts while listing open sub-issues with
    blocker state and open related links."""
    ready_sub = _seed(job_world, status="Ready", title="fix(roadmap): ready child")
    blocked_sub = job_world.store.seed_issue(
        "fix(roadmap): blocked child",
        body=f"### Dependencies\n\n#{ready_sub}\n",
        labels=LOW,
        fields={ItemField.STATUS: "New", ItemField.PRIORITY: "P1-High"},
        author_association="OWNER",
    )
    done_sub = _seed(job_world, state=GitHubState.CLOSED, title="fix(roadmap): closed child")
    related_open = _seed(job_world, status="Ready", title="feat(roadmap): related item")
    tracker = job_world.store.seed_issue(
        "feat(roadmap): overarching tracker",
        body=f"Umbrella issue.\n\nRelated: #{related_open}\n",
        labels=("type/epic",),
        fields={ItemField.STATUS: "New", ItemField.PRIORITY: "P1-High"},
        author_association="OWNER",
    )
    job_world.store.add_sub_issue(tracker, ready_sub)
    job_world.store.add_sub_issue(tracker, blocked_sub)
    job_world.store.add_sub_issue(tracker, done_sub)

    explained = _explain(job_world, tracker)
    rendered = render_explanation(explained)

    assert explained.refine == JobVerdict(False, TEXTS.refine_left_tracker)
    assert f"#{ready_sub}" in rendered
    assert "unblocked" in rendered
    assert f"#{blocked_sub}" in rendered
    assert f"blocked by #{ready_sub}" in rendered
    assert f"#{related_open}" in rendered
    assert f"#{done_sub}" not in rendered


def test_explain_states_when_an_epic_tracker_has_no_open_sub_issues(job_world: JobWorld) -> None:
    epic = _seed(
        job_world, labels=("type/epic",), status="Ready", title="feat(roadmap): empty epic"
    )

    explained = _explain(job_world, epic)
    rendered = render_explanation(explained)

    assert explained.stage == JobVerdict(False, TEXTS.stage_left_tracker)
    assert "no open sub-issue" in rendered.lower()
    assert "file sub-issues" in rendered.lower()


def test_explain_names_the_edited_body_of_a_ready_item(job_world: JobWorld) -> None:
    number = _seed(job_world, status="Ready")
    ready = job_world.store.item(number)
    assert ready is not None
    job_world.store.set_marks(
        ready,
        {
            RefineRecordKey.SECTION_HASH: "section",
            RefineRecordKey.BODY_HASH: body_hashes(ready.body)[0],
        },
    )
    job_world.store.as_actor("alice").write_issue_body(
        number, f"{ready.body}\n\nNew requirement outside section."
    )

    explained = _explain(job_world, number)
    refine_line = next(
        line
        for line in render_explanation(explained).splitlines()
        if line.startswith("Refine job:")
    )

    assert explained.refine.takes is True
    assert "edit" in refine_line.lower()
    assert "body" in refine_line.lower()


def test_a_changed_section_item_is_taken_by_refine(job_world: JobWorld) -> None:
    """An open New item whose refine section does not hash as `refine.section_hash` gets a round,
    so the refine job is `yes` and the line names no wait for a body edit (#8478)."""
    number = _seed(job_world, status="New")
    seeded = job_world.store.item(number)
    assert seeded is not None
    body = (
        f"{seeded.body}\n\n{CONST_ROADMAP_REFINE_START_MARKER}\n## Proposed design\nOld.\n"
        f"{CONST_ROADMAP_REFINE_END_MARKER}"
    )
    job_world.store.set_marks(
        seeded,
        {
            RefineRecordKey.BODY_HASH: body_hashes(body)[0],
            RefineRecordKey.SECTION_HASH: body_hashes(body)[1],
        },
    )
    job_world.store.as_actor("alice").write_issue_body(number, body.replace("Old.", "New."))

    explained = _explain(job_world, number)
    refine_line = next(
        line
        for line in render_explanation(explained).splitlines()
        if line.startswith("Refine job:")
    )

    assert (
        explained.refine.takes,
        "edit" in refine_line.lower(),
        "body" in refine_line.lower(),
    ) == (
        True,
        False,
        False,
    )


def test_explain_names_the_new_comment_of_a_ready_item(job_world: JobWorld) -> None:
    number = _seed(job_world, status="Ready")
    ready = job_world.store.item(number)
    assert ready is not None
    job_world.store.set_marks(
        ready,
        {
            RefineRecordKey.SECTION_HASH: "section",
            RefineRecordKey.BODY_HASH: body_hashes(ready.body)[0],
        },
    )
    t0 = datetime(2026, 11, 20, 10, 0, tzinfo=UTC)
    with time_machine.travel(t0, tick=False) as clock:
        job_world.store.seed_comment(number, f"{CONST_ROADMAP_REFINE_COMMENT_MARKER}\nReady.")
        clock.shift(timedelta(minutes=5))
        job_world.store.seed_comment(
            number,
            "Depends on another open issue.",
            author_association="OWNER",
            author_login="alice",
        )

    explained = _explain(job_world, number)
    refine_line = next(
        line
        for line in render_explanation(explained).splitlines()
        if line.startswith("Refine job:")
    )

    assert explained.refine.takes is True
    assert "comment" in refine_line.lower()


def test_explain_names_text_change_for_marked_implement_item(job_world: JobWorld) -> None:
    """`devops roadmap explain` notes when `stage.text_hash` is older than the item text (#8959)."""
    item = job_world.store.item(job_world.number)
    assert item is not None
    job_world.store.set_marks(item, {StageRecordKey.TEXT_HASH: "stale-hash"})

    explained = _explain(job_world, job_world.number)
    implement_line = next(
        line
        for line in render_explanation(explained).splitlines()
        if line.startswith("Implement job:")
    )

    assert explained.implement.takes is True
    assert "text" in explained.implement.reason.lower()
    assert "text" in implement_line.lower()


def test_the_report_names_the_entries_and_the_origin_of_both_filters(
    job_world: JobWorld,
) -> None:
    number = _seed(job_world)

    explained = _explain(job_world, number)
    lines = render_explanation(explained).splitlines()

    assert lines[3] == (
        "Filters (process settings): stage status=ready; implement status=planned, status=ready."
    )
    assert lines[-2] == explained.implement_effort


def test_stage_filter_entries_keep_the_order_of_the_families() -> None:
    assert parse_filters(("status=ready", "type=bug")).entries() == ("status=ready", "type=bug")
    assert parse_filters(("status=ready", "status=planned")).entries() == (
        "status=planned",
        "status=ready",
    )


@pytest.mark.parametrize("is_item", [True, False], ids=["closed item", "no item"])
@pytest.mark.parametrize(
    ("from_option", "origin"), [(False, "process settings"), (True, "--filter")]
)
def test_the_report_of_an_issue_that_no_job_takes_names_the_filters(
    job_world: JobWorld, is_item: bool, from_option: bool, origin: str
) -> None:
    number = _seed(job_world, state=GitHubState.CLOSED) if is_item else 999

    explained = explain_item(
        job_world.store,
        repo=STAGE_REPO,
        source=job_world.repo.clone,
        number=number,
        stage_filters=parse_filters(("status=ready", "type=bug")),
        implement_filters=parse_implement_filters(("status=ready",)),
        filters_from_option=from_option,
    )

    line = f"Filters ({origin}): stage status=ready, type=bug; implement status=ready."
    assert line in render_explanation(explained).splitlines()


def test_the_report_names_the_filter_option_as_the_origin(job_world: JobWorld) -> None:
    number = _seed(job_world, labels=("type/chore", "effort/low"))

    explained = explain_item(
        job_world.store,
        repo=STAGE_REPO,
        source=job_world.repo.clone,
        number=number,
        stage_filters=parse_filters(("status=ready", "type=bug")),
        implement_filters=parse_implement_filters(("status=ready", "type=bug")),
        stage_limit=3,
        implement_limit=1,
        filters_from_option=True,
    )

    line = "Filters (--filter): stage status=ready, type=bug; implement status=ready, type=bug."
    assert (explained.stage_filter, explained.implement_filter) == (
        ("status=ready", "type=bug"),
        ("status=ready", "type=bug"),
    )
    assert line in render_explanation(explained).splitlines()
    assert explained.stage == JobVerdict(
        False, "The filter takes type bug. The item has type chore."
    )
