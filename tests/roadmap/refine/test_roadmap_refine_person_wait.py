"""The wait on a person: what gives the item a new look, and the bounds of the check (#1335). A wait
that older rules set gets one new look (#4795)."""

from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from tests.support.fakes.model import ModelFake
import pytest
import time_machine

from devops_cli.config import constants
from devops_cli.roadmap.body_hash import hash_text
from devops_cli.roadmap.post_merge_step import PostMergeStepKind, post_merge_step_kind
from devops_cli.roadmap.refine.refine import (
    NextStep,
    QuestionAnswer,
    _wait_refs,
    apply_refine,
    check_ready,
    next_step_of,
    plan_refine,
    refine_left_out,
    select_candidates,
    text_paths,
    validate_proposal,
)
from devops_cli.roadmap.stores.store import (
    CloseReason,
    RefineRecordKey,
)
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_refine import (
    CITED_PATH,
    QUESTION,
    READY,
    REFINE_HEAD_SHA,
    REFINE_MARKER,
    REPO,
    BodyReadCountingStore,
    blocked_by_issue,
    refine_comment_at,
    refine_round,
    require_item,
    seed_item,
    seed_person_wait,
    seed_with_body,
    stage_returns,
)

pytestmark = pytest.mark.usefixtures("keyring_store")


def test_a_person_wait_whose_question_names_an_issue_that_closed_after_it_gets_a_new_look(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    store.seed_visibility(is_private=True)
    named = seed_item(store, "In Progress", "P1-High")
    number = seed_person_wait(store, f"Does the work of #{named} cover this item?")
    model_fake.answer(READY)
    waiting = plan_refine(store, repo=REPO, source=git_repo)
    store.as_actor("alice").close_by_hand(named, CloseReason.COMPLETED)

    again = plan_refine(store, repo=REPO, source=git_repo)

    assert (
        [w.item.number for w in waiting.waiting_items if w.item.number == number],
        [r.item.number for r in again.refined_items],
    ) == ([number], [number])


def test_a_person_wait_ends_when_an_issue_that_a_reply_the_round_read_names_closes(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """The questions of refine may name no issue, while the comment of a person that the round
    read does: the wait text holds both."""
    store.seed_visibility(is_private=True)
    named = seed_item(store, "In Progress", "P1-High")
    number = seed_item(store, "New", "P1-High")
    store.set_marks(
        require_item(store, number),
        {
            RefineRecordKey.BODY_HASH: hash_text(require_item(store, number).body),
            RefineRecordKey.NEXT_STEP: "person",
        },
    )
    store.as_actor("alice").comment(number, f"This waits for #{named}.")
    store.seed_comment(number, f"{REFINE_MARKER}\nA person answers these questions.")
    model_fake.answer(READY)
    waiting = plan_refine(store, repo=REPO, source=git_repo)
    store.as_actor("alice").close_by_hand(named, CloseReason.COMPLETED)

    again = plan_refine(store, repo=REPO, source=git_repo)

    assert (
        [w.item.number for w in waiting.waiting_items],
        [r.item.number for r in again.refined_items],
    ) == ([number], [number])


@pytest.mark.parametrize("closes_after", [False, True], ids=["closed-before", "other-repository"])
def test_a_person_wait_keeps_waiting_when_the_issue_it_names_is_no_new_cause(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake, closes_after: bool
) -> None:
    """An issue that closed before the wait began is no cause that ended, and the number of an
    issue of another repository names no issue of this one."""
    store.seed_visibility(is_private=True)
    named = seed_item(store, "In Progress", "P1-High")
    person = store.as_actor("alice")
    if not closes_after:
        person.close_by_hand(named, CloseReason.COMPLETED)
    reference = f"other/repo#{named}" if closes_after else f"#{named}"
    number = seed_person_wait(store, f"Does the work of {reference} cover this item?")
    if closes_after:
        person.close_by_hand(named, CloseReason.COMPLETED)
    calls = model_fake.call_count

    plan = plan_refine(store, repo=REPO, source=git_repo)

    assert (
        [w.item.number for w in plan.waiting_items],
        plan.refined_items,
        model_fake.call_count - calls,
    ) == ([number], [], 0)


def test_a_person_wait_whose_text_names_a_path_that_changed_gets_a_new_look_with_no_block_paths(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    store.seed_visibility(is_private=True)
    number = seed_person_wait(store, f"Should `{CITED_PATH}:2` return a name?", paths=None)
    model_fake.answer(READY)
    store.seed_commit("src/other.py", at=datetime.now(UTC) + timedelta(minutes=5))
    unchanged = plan_refine(store, repo=REPO, source=git_repo)
    store.seed_commit(CITED_PATH, at=datetime.now(UTC) + timedelta(minutes=5))

    again = plan_refine(store, repo=REPO, source=git_repo)

    assert (
        [w.item.number for w in unchanged.waiting_items],
        [r.item.number for r in again.refined_items],
    ) == ([number], [number])


def test_a_round_gives_no_more_new_looks_than_its_limit(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """Four items that the stage job returned, and a limit of two: the round refines two and
    makes two model calls. The others wait for a later round."""
    store.seed_visibility(is_private=True)
    for _ in range(4):
        seed_item(store, "New", "P1-High")
    model_fake.answer(READY)
    apply_refine(store, plan_refine(store, repo=REPO, source=git_repo, limit=10))
    for item in store.open_items():
        stage_returns(store, item.number)
    calls = model_fake.call_count

    limited = plan_refine(store, repo=REPO, source=git_repo, limit=2)

    assert (len(limited.refined_items), model_fake.call_count - calls) == (2, 2)


def test_the_check_of_a_wait_text_reads_at_most_the_bound_of_issues_and_of_paths(
    git_repo: Path, store: InMemoryRoadmapStore
) -> None:
    """A wait text that names twelve issues and twelve paths costs the bound of reads for each."""
    store.seed_visibility(is_private=True)
    named = [seed_item(store, "In Progress", "P1-High") for _ in range(12)]
    paths = [f"src/gone_{index}.py" for index in range(12)]
    text = " ".join([*(f"#{number}" for number in named), *(f"`{path}`" for path in paths)])
    number = seed_person_wait(store, text)
    store.reads.clear()

    _, waiting = select_candidates(store, limit=3)

    bound = constants.CONST_ROADMAP_REFINE_MAX_WAIT_CHECKS
    assert (
        [w.item.number for w in waiting if w.item.number == number],
        dict(Counter(store.reads)),
    ) == (
        [number],
        {"item": bound, "path_changed_at": bound},
    )


# ── A wait records only the paths that the tree holds (#6444) ──────────────────────────────


class _PathReads(InMemoryRoadmapStore):
    """The roadmap that keeps each path whose commits a wait check reads."""

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.path_reads: list[str] = []

    def path_changed_at(self, path: str) -> datetime | None:
        """The time of the last commit that changed `path`, kept for the test."""
        self.path_reads.append(path)
        return super().path_changed_at(path)


def test_a_wait_text_keeps_only_the_paths_of_the_tree(
    git_repo: Path, store: InMemoryRoadmapStore
) -> None:
    """A decimal, a version, a dotted setting and a domain use the characters of a file name, and
    take no slot of the five: the two files that the text names are watched (#6444)."""
    store.seed_visibility(is_private=True)
    number = seed_person_wait(
        store,
        "0.202 and v1.37.2 and ai.portkey_url and deps.dev are named before CONTEXT.md and "
        "src/sample.py",
    )

    refine_round(store, git_repo)

    assert require_item(store, number).job_record.get(RefineRecordKey.WAIT_REFS) == (
        "CONTEXT.md,src/sample.py"
    )


def test_a_wait_text_keeps_the_first_five_paths_of_the_tree() -> None:
    """The cap counts the paths that the tree holds, so the first five real paths take its
    slots."""
    paths = [f"src/file_{index}.py" for index in range(6)]

    assert (
        text_paths(" ".join(f"`{path}`" for path in paths), tracked_paths=frozenset(paths))
        == paths[:5]
    )


def test_a_path_that_a_period_or_a_comma_follows_is_a_path() -> None:
    """A file that ends a sentence, or a clause, is a path of the wait."""
    tree = frozenset({"src/devops_cli/commands/ai.py", "AGENTS.md"})

    assert (
        text_paths("Read src/devops_cli/commands/ai.py.", tracked_paths=tree),
        text_paths("See AGENTS.md,", tracked_paths=tree),
    ) == (["src/devops_cli/commands/ai.py"], ["AGENTS.md"])


def test_a_run_of_paths_keeps_each_path() -> None:
    """The space after one path starts the next one, so each path of a run is a path (#6444)."""
    assert text_paths("Read a.py b.py c.py d.py") == ["a.py", "b.py", "c.py", "d.py"]


def test_a_directory_of_the_tree_is_a_path() -> None:
    """The tree holds a directory through the paths under it."""
    assert text_paths("foo.bar holds the record", tracked_paths=frozenset({"foo.bar/x.py"})) == [
        "foo.bar"
    ]


def test_text_paths_accepts_no_extension_files_only_in_code_spans_or_with_directory() -> None:
    """Files with no extension count when cited in backticks or with a slash, and still obey the
    tracked-tree filter; bare single words do not count (#8985)."""
    text = "See `Dockerfile`, `Makefile`, and `.devcontainer/Dockerfile`."
    full_tree = frozenset({"Dockerfile", "Makefile", ".devcontainer/Dockerfile"})

    assert text_paths(text, tracked_paths=full_tree) == [
        "Dockerfile",
        "Makefile",
        ".devcontainer/Dockerfile",
    ]
    assert text_paths(
        text, tracked_paths=frozenset({"Dockerfile", ".devcontainer/Dockerfile"})
    ) == ["Dockerfile", ".devcontainer/Dockerfile"]
    assert text_paths("the Makefile target", tracked_paths=frozenset({"Makefile"})) == []
    assert text_paths("see docs/roadmap", tracked_paths=frozenset({"docs/roadmap/refine.md"})) == [
        "docs/roadmap"
    ]


def test_a_false_path_of_a_wait_text_reads_no_commits(git_repo: Path) -> None:
    """A value that the tree does not hold never reaches the read of the commits of a path."""
    store = _PathReads(repo=REPO)
    store.seed_visibility(is_private=True)
    seed_person_wait(store, "0.202 and src/sample.py are named")

    plan_refine(store, repo=REPO, source=git_repo)

    assert store.path_reads == ["src/sample.py"]


def test_the_explain_verdict_reads_the_tree_for_the_paths_of_the_wait(
    git_repo: Path, store: InMemoryRoadmapStore
) -> None:
    """`devops roadmap explain` gives the answer of a round: a commit that changed the file that
    the wait names ends the wait, and a tree that does not hold the file keeps it."""
    store.seed_visibility(is_private=True)
    number = seed_person_wait(store, f"Should `{CITED_PATH}:2` return a name?")
    store.seed_commit(CITED_PATH, at=refine_comment_at(store, number) + timedelta(minutes=5))

    held = refine_left_out(store, require_item(store, number), tracked_paths=frozenset())
    ended = refine_left_out(
        store, require_item(store, number), tracked_paths=frozenset({CITED_PATH})
    )

    assert (held is not None, ended) == (True, None)


# ── A wait that older rules set gets one new look (#4795) ─────────────────────────────────

_DAY_BEFORE = timedelta(days=-1)
_HOUR_AFTER = timedelta(hours=1)


def _wait_set_at(commented: timedelta, rules: timedelta | None) -> tuple[InMemoryRoadmapStore, int]:
    """A New item that waits on a person since refine's comment at `commented` from the time of the
    current rules, whose job record holds the rules of `rules` from that time as the version of the
    rules of that round, or no version, as a round wrote it before rounds recorded one. The clock
    of the roadmap then reads now."""
    current = constants.CONST_ROADMAP_REFINE_RULES_SINCE
    clock = [current + commented]
    store = BodyReadCountingStore(repo=REPO, clock=lambda: clock[0])
    store.seed_visibility(is_private=True)
    number = seed_person_wait(store, "Which store holds the record?")
    if rules is not None:
        version = (current + rules).isoformat()
        store.set_marks(require_item(store, number), {RefineRecordKey.RULES: version})
    clock[0] = datetime.now(UTC)
    return store, number


@pytest.mark.parametrize(
    ("commented", "rules"),
    [(_DAY_BEFORE, None), (_HOUR_AFTER, _DAY_BEFORE)],
    ids=["comment-before-the-rules", "older-recorded-rules"],
)
def test_a_person_wait_that_older_rules_set_gets_one_new_look_on_an_unchanged_body(
    git_repo: Path, model_fake: ModelFake, commented: timedelta, rules: timedelta | None
) -> None:
    """A rule that changed since the round that left the wait could set another step. The next
    round refines the item once and records the current rules. When the new proposal asks a
    person again, a round after it leaves the item in its wait with no model call."""
    store, number = _wait_set_at(commented, rules)
    model_fake.answer(QUESTION)
    first = refine_round(store, git_repo)
    calls = model_fake.call_count

    again = plan_refine(store, repo=REPO, source=git_repo)

    assert (
        [r.item.number for r in first.refined_items],
        require_item(store, number).job_record.get(RefineRecordKey.RULES),
        [(w.item.number, w.step.value) for w in again.waiting_items],
        model_fake.call_count - calls,
    ) == (
        [number],
        constants.CONST_ROADMAP_REFINE_RULES_SINCE.isoformat(),
        [(number, "person")],
        0,
    )


@pytest.mark.parametrize(
    ("commented", "rules"),
    [(_HOUR_AFTER, None), (_DAY_BEFORE, timedelta(0))],
    ids=["comment-after-the-rules", "current-recorded-rules"],
)
def test_a_person_wait_that_the_current_rules_set_gets_no_new_look(
    git_repo: Path, model_fake: ModelFake, commented: timedelta, rules: timedelta | None
) -> None:
    """The version that the job record holds counts before the time of refine's comment."""
    store, number = _wait_set_at(commented, rules)
    calls = model_fake.call_count

    plan = plan_refine(store, repo=REPO, source=git_repo)

    assert (
        [(w.item.number, w.step.value) for w in plan.waiting_items],
        plan.refined_items,
        model_fake.call_count - calls,
    ) == ([(number, "person")], [], 0)


@pytest.mark.parametrize("no_zone", [False, True], ids=["no-time", "no-zone"])
def test_a_recorded_version_that_is_no_time_counts_as_none_and_one_with_no_zone_as_utc(
    git_repo: Path, model_fake: ModelFake, caplog: pytest.LogCaptureFixture, no_zone: bool
) -> None:
    """A hand edit of the job record can write a version that is no time, which gives way to the
    time of refine's comment with a warning, or a time with no zone, which is a UTC time. Both
    waits here are older than the rules."""
    older = constants.CONST_ROADMAP_REFINE_RULES_SINCE + _DAY_BEFORE
    store, number = _wait_set_at(_HOUR_AFTER if no_zone else _DAY_BEFORE, None)
    version = older.replace(tzinfo=None).isoformat() if no_zone else "not a time"
    store.set_marks(require_item(store, number), {RefineRecordKey.RULES: version})
    model_fake.answer(READY)

    plan = plan_refine(store, repo=REPO, source=git_repo)

    warned = f"The rules version recorded on #{number} is not a time."
    assert (
        [r.item.number for r in plan.refined_items],
        [r.getMessage() for r in caplog.records if r.getMessage() == warned],
    ) == ([number], [] if no_zone else [warned])


def _blocked_wait_set_at(
    source: Path,
    model_fake: ModelFake,
    commented: timedelta,
    rules: timedelta | None,
    *,
    body: str | None = None,
    blocker_title: str | None = None,
) -> tuple[InMemoryRoadmapStore, int, int]:
    """A New item that waits on an open In Progress blocker since refine's comment at `commented`
    from the current rules, with `refine.rules` set to `rules` from the current rules (or cleared)."""
    current = constants.CONST_ROADMAP_REFINE_RULES_SINCE
    clock = [current + commented]
    store = BodyReadCountingStore(repo=REPO, clock=lambda: clock[0])
    store.seed_visibility(is_private=True)
    blocker = seed_item(store, "In Progress", "P1-High", title=blocker_title)
    if body is None:
        number = seed_item(store, "New", "P1-High")
    else:
        number = seed_with_body(store, body.format(blocker=blocker))
    model_fake.answer(blocked_by_issue(blocker))
    with time_machine.travel(current + commented, tick=False):
        refine_round(store, source)
    store.set_marks(
        require_item(store, number),
        {RefineRecordKey.RULES: None if rules is None else (current + rules).isoformat()},
    )
    clock[0] = datetime.now(UTC)
    return store, number, blocker


@pytest.mark.parametrize(
    ("commented", "rules"),
    [(_DAY_BEFORE, None), (_HOUR_AFTER, _DAY_BEFORE)],
    ids=["comment-before-the-rules", "older-recorded-rules"],
)
def test_a_blocked_wait_that_older_rules_set_gets_one_new_look_on_an_unchanged_body(
    git_repo: Path, model_fake: ModelFake, commented: timedelta, rules: timedelta | None
) -> None:
    """A blocked wait recorded by older rules gets one new look in the next refine round (#6523)."""
    store, number, _ = _blocked_wait_set_at(git_repo, model_fake, commented, rules)
    model_fake.answer(READY)

    first = refine_round(store, git_repo)

    assert (
        [r.item.number for r in first.refined_items],
        require_item(store, number).job_record.get(RefineRecordKey.RULES),
    ) == ([number], constants.CONST_ROADMAP_REFINE_RULES_SINCE.isoformat())


@pytest.mark.parametrize(
    ("commented", "rules"),
    [(_HOUR_AFTER, None), (_DAY_BEFORE, timedelta(0))],
    ids=["comment-after-the-rules", "current-recorded-rules"],
)
def test_a_blocked_wait_that_the_current_rules_set_keeps_waiting(
    git_repo: Path, model_fake: ModelFake, commented: timedelta, rules: timedelta | None
) -> None:
    """A blocked wait recorded under current rules keeps waiting on its open blocker (#6523)."""
    store, number, _ = _blocked_wait_set_at(git_repo, model_fake, commented, rules)
    calls = model_fake.call_count

    plan = plan_refine(store, repo=REPO, source=git_repo)

    assert (
        [(w.item.number, w.step.value) for w in plan.waiting_items],
        plan.refined_items,
        model_fake.call_count - calls,
    ) == ([(number, "blocked")], [], 0)


def test_a_blocked_wait_of_older_rules_keeps_blocked_when_body_names_open_blocker(
    git_repo: Path, model_fake: ModelFake
) -> None:
    """When older rules end a blocked wait, the new look keeps the item blocked if its Dependencies
    section still names an open blocker under the current rule (#6523)."""
    blocker_title = "fix(core): open dependency"
    store, number, blocker = _blocked_wait_set_at(
        git_repo,
        model_fake,
        _HOUR_AFTER,
        _DAY_BEFORE,
        body=f'Problem body.\n\n## Dependencies\n- "{blocker_title}"\n',
        blocker_title=blocker_title,
    )
    model_fake.answer(READY)
    first = refine_round(store, git_repo)
    calls = model_fake.call_count
    again = plan_refine(store, repo=REPO, source=git_repo)

    record = require_item(store, number).job_record
    assert (
        [r.item.number for r in first.refined_items],
        record.get(RefineRecordKey.BLOCKED_BY),
        record.get(RefineRecordKey.RULES),
        [(w.item.number, w.step.value) for w in again.waiting_items],
        model_fake.call_count - calls,
    ) == (
        [number],
        str(blocker),
        constants.CONST_ROADMAP_REFINE_RULES_SINCE.isoformat(),
        [(number, "blocked")],
        0,
    )


@pytest.mark.parametrize(
    "question_text",
    [
        "Who merges the pull request?",
        "When does the pull request merge?",
        "Who accepts and merges the ADR?",
        "Who approves and merges the new record?",
    ],
    ids=[
        "who-merges-pr",
        "when-pr-merges",
        "who-accepts-merges-adr",
        "who-approves-merges-record",
    ],
)
def test_a_post_merge_person_question_becomes_a_pending_person_criterion(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake, question_text: str
) -> None:
    """Merge questions convert to Pending a person after the merge (#6445, #8455)."""
    store.seed_visibility(is_private=True)
    number = seed_item(store, "New", "P1-High")
    item = require_item(store, number)
    qa = QuestionAnswer(
        question=question_text,
        answer="A person completes this after delivery.",
        kind="person",
        sources=[],
        options=[],
    )
    proposal = READY.model_copy(update={"key_questions": [qa]})
    validated, open_questions = validate_proposal(
        proposal, item.body, set(), git_repo, REFINE_HEAD_SHA, store
    )
    ready_ok = check_ready(validated, open_questions, (), cycle=None)
    step, _, _ = next_step_of(validated, open_questions, (), is_ready=ready_ok)

    model_fake.answer(proposal)
    plan = refine_round(store, git_repo)
    body = store.read_issue_body(number)

    assert (
        open_questions,
        [c.name for c in validated.acceptance_criteria].count("Pending a person after the merge"),
        "Pending an agent after the release" in [c.name for c in validated.acceptance_criteria],
        ready_ok,
        step,
        [r.item.number for r in plan.refined_items],
        require_item(store, number).status,
        "### Requirement: Pending a person after the merge" in body,
    ) == ([], 1, False, True, NextStep.READY, [number], "Ready", True)


@pytest.mark.parametrize(
    ("question_text", "answer_text", "expected_cmd", "expected_days"),
    [
        (
            "Who confirms the live proof after the merge and the release?",
            "Run `devops k8s logs` after the release.",
            "devops k8s logs",
            30,
        ),
        (
            "Who proves the live keys after the merge and the release?",
            "Run `devops telemetry profile` after the release.",
            "devops telemetry profile",
            7,
        ),
        (
            "Who runs the live proof after the release?",
            "Run `devops prometheus query` after the release.",
            "devops prometheus query",
            30,
        ),
    ],
    ids=[
        "live-proof-after-merge-and-release",
        "live-keys-after-merge-and-release",
        "live-proof-after-release",
    ],
)
def test_a_live_proof_person_question_becomes_a_pending_agent_criterion(
    git_repo: Path,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    question_text: str,
    answer_text: str,
    expected_cmd: str,
    expected_days: int,
) -> None:
    """Post-release live-proof questions convert to Pending an agent after the release (#8455)."""
    store.seed_visibility(is_private=True)
    number = seed_item(store, "New", "P1-High")
    item = require_item(store, number)
    qa = QuestionAnswer(
        question=question_text,
        answer=answer_text,
        kind="person",
        sources=[],
        options=[],
    )
    proposal = READY.model_copy(update={"key_questions": [qa]})
    validated, open_questions = validate_proposal(
        proposal, item.body, set(), git_repo, REFINE_HEAD_SHA, store
    )
    ready_ok = check_ready(validated, open_questions, (), cycle=None)
    step, _, _ = next_step_of(validated, open_questions, (), is_ready=ready_ok)

    model_fake.answer(proposal)
    plan = refine_round(store, git_repo)
    body = store.read_issue_body(number)
    agent_criteria = [
        c for c in validated.acceptance_criteria if c.name == "Pending an agent after the release"
    ]

    assert len(agent_criteria) == 1
    assert "a person MUST complete" not in agent_criteria[0].requirement
    assert expected_cmd in agent_criteria[0].requirement
    assert f"{expected_days} days" in agent_criteria[0].requirement
    assert "earliest start" in agent_criteria[0].requirement.lower()
    assert "latest start" in agent_criteria[0].requirement.lower()
    assert "Pending a person after the merge" not in [c.name for c in validated.acceptance_criteria]
    assert (
        open_questions,
        ready_ok,
        step,
        [r.item.number for r in plan.refined_items],
        require_item(store, number).status,
        "### Requirement: Pending an agent after the release" in body,
    ) == ([], True, NextStep.READY, [number], "Ready", True)


def test_pre_build_person_questions_still_wait_also_when_they_name_a_merge(
    git_repo: Path, store: InMemoryRoadmapStore
) -> None:
    """A secret value, hardware and an edit of `config.yaml` stay with a person (`SECURITY.md`
    Agent Steps): their `person` questions wait, also when they name a merge (#6445, #8248)."""
    store.seed_visibility(is_private=True)
    number = seed_item(store, "New", "P1-High")
    item = require_item(store, number)
    questions = [
        QuestionAnswer(
            question=text,
            answer="A person decides.",
            kind="person",
            sources=[],
            options=[],
        )
        for text in (
            "Which value does the owner type for the deploy key?",
            "Which config.yaml setting enables the merge?",
            "Which disk does the owner put in the node before the deploy?",
        )
    ]
    proposal = READY.model_copy(update={"key_questions": questions})

    validated, open_questions = validate_proposal(
        proposal, item.body, set(), git_repo, REFINE_HEAD_SHA, store
    )
    ready_ok = check_ready(validated, open_questions, (), cycle=None)
    step, _, _ = next_step_of(validated, open_questions, (), is_ready=ready_ok)

    assert (
        len(open_questions),
        "Pending a person after the merge" in [c.name for c in validated.acceptance_criteria],
        ready_ok,
        step,
    ) == (3, False, False, NextStep.PERSON)


def test_refine_rules_since_is_later_than_2026_11_21() -> None:
    """Moving CONST_ROADMAP_REFINE_RULES_SINCE re-evaluates older person waits (#6445)."""
    assert constants.CONST_ROADMAP_REFINE_RULES_SINCE > datetime(2026, 11, 21, 13, 2, 6, tzinfo=UTC)


def test_refine_rules_since_is_later_than_2026_12_09() -> None:
    """A suspected block that names an open issue of another `service.repos` repository records a
    blocker, so each item that waits under the older rules gets one new round (#9123)."""
    assert constants.CONST_ROADMAP_REFINE_RULES_SINCE > datetime(2026, 12, 9, 13, 0, tzinfo=UTC)


def test_refine_rules_since_is_later_than_2026_12_15() -> None:
    """Refine checks the secret mask before the Ready mark, so each item under the older rules
    gets one new round (#11860)."""
    assert constants.CONST_ROADMAP_REFINE_RULES_SINCE > datetime(2026, 12, 15, 0, 0, tzinfo=UTC)


def test_wait_refs_ignores_cross_repo_pr_link_and_resolves_qualified_repo_refs() -> None:
    """Cross-repo PR/issue/discussion links and foreign `owner/name#n` do not watch the own repo (#7379)."""
    cross_pr = _wait_refs(
        "an ansible-lint release with the fix of PR #5240 (https://github.com/ansible/ansible-lint/pull/5240)",
        61,
        repo="dan-petty/homelab",
    )
    bare_own = _wait_refs("waits for #12", 61, repo="dan-petty/homelab")
    foreign_qualified = _wait_refs(
        "blocked by ansible/ansible-lint#5240", 61, repo="dan-petty/homelab"
    )
    own_qualified = _wait_refs("needs dan-petty/homelab#61", 10, repo="dan-petty/homelab")
    repo_root_only = _wait_refs(
        "see https://github.com/ansible/ansible-lint and #12", 10, repo="dan-petty/homelab"
    )
    assert (
        cross_pr,
        bare_own,
        foreign_qualified,
        own_qualified,
        repo_root_only,
    ) == (
        "",
        "#12",
        "",
        "#61",
        "#12",
    )


def test_prompts_and_docs_match_agent_live_proof_rules() -> None:
    reply_prompt = Path("src/devops_cli/ai/tasks/roadmap_refine_reply.md").read_text(
        encoding="utf-8"
    )
    proposal_prompt = Path("src/devops_cli/ai/tasks/roadmap_refine_proposal.md").read_text(
        encoding="utf-8"
    )
    refine_doc = Path("docs/roadmap/refine.md").read_text(encoding="utf-8")
    inbox_doc = Path("docs/roadmap/inbox.md").read_text(encoding="utf-8")

    assert "Pending an agent after the release" in reply_prompt
    assert "changes no file" in reply_prompt
    assert "no proposal" in reply_prompt
    assert "agent_command" in proposal_prompt
    assert "changes no file" in proposal_prompt
    assert "no proposal" in proposal_prompt
    assert "Pending an agent after the release" in refine_doc
    assert "`agent`" in refine_doc
    assert "agent_command" in refine_doc
    assert constants.CONST_ROADMAP_REFINE_RULES_SINCE.isoformat() in refine_doc
    assert constants.CONST_ROADMAP_REFINE_RULES_SINCE > datetime(2026, 12, 3, 18, 0, tzinfo=UTC)
    assert "`agent`" in inbox_doc
    assert "<!-- devops-roadmap-agent-result -->" in inbox_doc


def test_person_wait_ignores_cross_repo_pr_link_and_wakes_on_own_qualified_ref(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """End-to-end: `PR #5240` with an external link records no `#5240`, while own `repo#N` wakes on close (#7379)."""
    store.seed_visibility(is_private=True)
    own_target = seed_item(store, "In Progress", "P1-High")
    pr_waiting = seed_person_wait(
        store,
        "Waiting for an ansible-lint release with the fix of PR #5240 "
        "(https://github.com/ansible/ansible-lint/pull/5240).",
    )
    qualified_waiting = seed_person_wait(store, f"Needs {REPO}#{own_target} before work starts.")

    refine_round(store, git_repo)
    assert require_item(store, pr_waiting).job_record.get(RefineRecordKey.WAIT_REFS) is None
    assert require_item(store, qualified_waiting).job_record.get(RefineRecordKey.WAIT_REFS) == (
        f"#{own_target}"
    )

    store.as_actor("alice").close_by_hand(own_target, CloseReason.COMPLETED)
    model_fake.answer(READY)
    resumed = plan_refine(store, repo=REPO, source=git_repo)
    assert [r.item.number for r in resumed.refined_items] == [qualified_waiting]


def test_cross_repo_service_issue_close_wakes_person_wait_and_unconfigured_repo_sends_no_request(
    git_repo: Path,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Qualified `owner/name#<n>` in `service.repos` is stored in `refine.wait_refs` and wakes
    when that issue closes after `refine.read_at`; repositories outside `service.repos` end no
    wait and receive zero store requests (#8448)."""
    from devops_cli.roadmap.stores.store import install_roadmap_store, reset_roadmap_store

    service_other = "dan-petty/homelab"
    outside_repo = "other/external"
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", f'["{REPO}", "{service_other}"]')
    other_store = InMemoryRoadmapStore(repo=service_other)
    other_store.seed_visibility(is_private=True)
    other_issue = seed_item(other_store, "In Progress", "P1-High")
    outside_opened: list[str] = []

    def fake_store(repo_name: str, **_kwargs: Any) -> Any:
        if repo_name == service_other:
            return other_store
        outside_opened.append(repo_name)
        raise AssertionError(f"unexpected store access for {repo_name}")

    store.seed_visibility(is_private=True)
    waiting_service = seed_person_wait(
        store,
        f"Blocked on {service_other}#{other_issue} and PR #5240 "
        f"(https://github.com/ansible/ansible-lint/pull/5240).",
    )
    waiting_outside = seed_person_wait(store, f"Blocked on {outside_repo}#99 before continuing.")

    install_roadmap_store(fake_store)
    try:
        refine_round(store, git_repo)
        assert require_item(store, waiting_service).job_record.get(RefineRecordKey.WAIT_REFS) == (
            f"{service_other}#{other_issue}"
        )
        assert (
            require_item(store, waiting_outside).job_record.get(RefineRecordKey.WAIT_REFS) is None
        )

        still_waiting = plan_refine(store, repo=REPO, source=git_repo)
        assert (still_waiting.refined_items, outside_opened) == ([], [])

        other_store.as_actor("alice").close_by_hand(other_issue, CloseReason.COMPLETED)
        model_fake.answer(READY)
        resumed = plan_refine(store, repo=REPO, source=git_repo)
        assert ([r.item.number for r in resumed.refined_items], outside_opened) == (
            [waiting_service],
            [],
        )
    finally:
        reset_roadmap_store()


def test_wait_refs_caps_own_and_cross_repo_issues_together(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`CONST_ROADMAP_REFINE_MAX_WAIT_CHECKS` counts own and `service.repos` issues together
    while still skipping bare numbers matching a cross-repository link (#7379, #8448)."""
    service_other = "dan-petty/homelab"
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", f'["{REPO}", "{service_other}"]')
    refs = _wait_refs(
        f"Wait for #1, {service_other}#2, #3, {service_other}#4, #5, {service_other}#6, "
        f"and PR #99 (https://github.com/{service_other}/pull/99).",
        999,
        repo=REPO,
    )
    assert refs == f"#1,{service_other}#2,#3,{service_other}#4,#5"


@pytest.mark.parametrize(
    "question",
    [
        "Who decides whether the check should run in CI?",
        "Who verifies the proof of the new retry limit?",
        "When should the check be run, nightly or weekly?",
        "Who decides whether `devops docs check` should run in CI?",
    ],
)
def test_a_pre_build_decision_is_not_a_post_release_agent_step(question: str) -> None:
    """A plan decision with no post-merge or post-release timing stays a person question (#8455)."""
    assert post_merge_step_kind(question) is None


def test_a_post_release_live_proof_with_timing_is_an_agent_step() -> None:
    kind = post_merge_step_kind("Who runs the live proof after the release?")

    assert kind is PostMergeStepKind.AGENT


@pytest.mark.parametrize(
    ("question", "answer"),
    [
        (
            "Pending a person after the merge: run `devops infra onboard example --agent-access full --confirm`.",
            "",
        ),
        (
            "Pending a person after the merge: create the GitHub release with `devops gh release create`.",
            "",
        ),
        (
            "Pending a person after the merge: accept the risk past the 14-day limit with `devops gh issue comment 1`.",
            "",
        ),
        (
            "Who publishes the GitHub release?",
            "The owner runs `devops gh release create` after the merge.",
        ),
    ],
    ids=["infra-onboard-confirm", "gh-release-create", "risk-past-14-day-limit", "release-qa"],
)
def test_owner_only_post_merge_steps_stay_with_a_person(question: str, answer: str) -> None:
    """Owner-only steps remain `PERSON` even when they name a `devops` command (#8988)."""
    assert post_merge_step_kind(question, answer) is PostMergeStepKind.PERSON


@pytest.mark.parametrize(
    ("question", "answer", "expected"),
    [
        (
            "Who checks live logs?",
            "Run `devops k8s logs` after the release.",
            PostMergeStepKind.AGENT,
        ),
        (
            "Who checks traces?",
            "Run `devops telemetry profile` after the release.",
            PostMergeStepKind.AGENT,
        ),
        (
            "Who checks metrics?",
            "Run `devops prometheus query` after the release.",
            PostMergeStepKind.AGENT,
        ),
        ("Should we lower the coverage threshold to 80 percent?", "", None),
        ("Do you approve the spend cap of 50 USD per run?", "", None),
    ],
    ids=["live-logs", "live-profile", "live-prometheus", "prebuild-threshold", "prebuild-spend"],
)
def test_live_proofs_and_prebuild_questions_keep_existing_post_merge_kind(
    question: str, answer: str, expected: PostMergeStepKind | None
) -> None:
    """Live proofs keep `AGENT` and pre-build questions keep `None` (#8988)."""
    assert post_merge_step_kind(question, answer) is expected


def test_owner_only_key_question_adds_person_criterion_and_no_agent_criterion(
    git_repo: Path,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
) -> None:
    """An owner-only `person` key question naming a `devops` command gets `Pending a person` (#8988)."""
    store.seed_visibility(is_private=True)
    number = seed_item(store, "New", "P1-High")
    item = require_item(store, number)
    qa = QuestionAnswer(
        question="Who runs `devops infra onboard example --agent-access full --confirm` after the merge?",
        answer="The owner runs `devops infra onboard example --agent-access full --confirm` after the merge.",
        kind="person",
        sources=[],
        options=[],
    )
    proposal = READY.model_copy(update={"key_questions": [qa]})
    validated, open_questions = validate_proposal(
        proposal, item.body, set(), git_repo, REFINE_HEAD_SHA, store
    )
    model_fake.answer(proposal)
    refine_round(store, git_repo)
    body = store.read_issue_body(number)

    assert open_questions == []
    assert "### Requirement: Pending a person after the merge" in body
    assert "### Requirement: Pending an agent after the release" not in body
    assert "Pending an agent after the release" not in [
        c.name for c in validated.acceptance_criteria
    ]


def test_cannot_build_wait_with_older_rules_gets_one_new_round(
    git_repo: Path,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
) -> None:
    """A `cannot_build` person wait with older or absent `refine.rules` gets one new round, while
    a wait recorded by the present rules stays waiting (#8935)."""
    from devops_cli.roadmap.refine.refine import CannotBuild
    from devops_cli.roadmap.stage.stage_verify import Verification

    store.seed_visibility(is_private=True)
    verdict = CannotBuild(
        reason="The script left the tree.",
        evidence="src/sample.py has no script.",
    )
    approved = Verification(findings=[])
    older = seed_item(store, "New", "P1-High")
    absent = seed_item(store, "New", "P1-High")
    current = seed_item(store, "New", "P1-High")
    for _ in range(3):
        model_fake.answer(verdict)
        model_fake.answer(approved)
    refine_round(store, git_repo)

    store.set_marks(
        require_item(store, older), {RefineRecordKey.RULES: "2026-12-03T18:00:00+00:00"}
    )
    store.set_marks(require_item(store, absent), {RefineRecordKey.RULES: None})
    store.set_marks(
        require_item(store, current),
        {RefineRecordKey.RULES: constants.CONST_ROADMAP_REFINE_RULES_SINCE.isoformat()},
    )

    for _ in range(2):
        model_fake.answer(verdict)
        model_fake.answer(approved)
    plan = plan_refine(store, repo=REPO, source=git_repo)
    apply_refine(store, plan)

    assert [r.item.number for r in plan.refined_items] == [older, absent]
    assert [(w.item.number, w.step) for w in plan.waiting_items] == [(current, NextStep.PERSON)]
    expected_rules = constants.CONST_ROADMAP_REFINE_RULES_SINCE.isoformat()
    assert require_item(store, older).job_record.get(RefineRecordKey.RULES) == expected_rules
    assert require_item(store, absent).job_record.get(RefineRecordKey.RULES) == expected_rules


def test_cannot_build_wait_ends_on_a_trusted_reply(
    git_repo: Path,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
) -> None:
    """A reply by the owner after the `cannot_build` comment ends the wait (#8935)."""
    from devops_cli.roadmap.refine.refine import CannotBuild

    store.seed_visibility(is_private=True)
    number = seed_item(store, "New", "P1-High")
    verdict = CannotBuild(
        reason="The script left the tree.",
        evidence="src/sample.py has no script.",
    )
    model_fake.answer(verdict)
    refine_round(store, git_repo)

    store.seed_comment(
        number, "Here is the answer.", author_association="OWNER", author_login="alice"
    )
    model_fake.answer(verdict)
    plan = plan_refine(store, repo=REPO, source=git_repo)

    assert [r.item.number for r in plan.refined_items] == [number]


def test_cannot_build_wait_keeps_a_reply_of_an_unknown_account_and_a_bot(
    git_repo: Path,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
) -> None:
    """Comments from an unknown account or a bot do not end a `cannot_build` wait (#8935)."""
    from devops_cli.lang import MESSAGES
    from devops_cli.roadmap.refine.refine import CannotBuild

    store.seed_visibility(is_private=True)
    number = seed_item(store, "New", "P1-High")
    model_fake.answer(
        CannotBuild(
            reason="The script left the tree.",
            evidence="src/sample.py has no script.",
        )
    )
    refine_round(store, git_repo)

    store.seed_comment(number, "Try again", author_association="NONE", author_login="mallory")
    store.seed_comment(
        number, "Automated bump", author_association="OWNER", author_login="dependabot[bot]"
    )
    calls_before = model_fake.call_count
    plan = plan_refine(store, repo=REPO, source=git_repo)

    assert plan.refined_items == []
    assert [(w.item.number, w.step, w.details) for w in plan.waiting_items] == [
        (number, NextStep.PERSON, (MESSAGES.roadmap.refine_cannot_build_wait,))
    ]
    assert model_fake.call_count == calls_before


def test_cannot_build_wait_reads_no_comment_while_the_count_holds(
    git_repo: Path,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
) -> None:
    """A `cannot_build` wait records `refine.comments_seen` after checking comments once, reads no
    comment while the count holds, and reads again only when the count moves (#8935)."""
    from devops_cli.roadmap.refine.refine import CannotBuild

    store.seed_visibility(is_private=True)
    number = seed_item(store, "New", "P1-High")
    model_fake.answer(
        CannotBuild(
            reason="The script left the tree.",
            evidence="src/sample.py has no script.",
        )
    )
    refine_round(store, git_repo)

    reads: list[int] = []
    orig_comments_on = store.comments_on

    def _counting_comments_on(item_number: int) -> Any:
        reads.append(item_number)
        return orig_comments_on(item_number)

    store.comments_on = _counting_comments_on  # type: ignore[method-assign]

    first = plan_refine(store, repo=REPO, source=git_repo)
    apply_refine(store, first)
    assert reads == [number]
    assert require_item(store, number).job_record.get(RefineRecordKey.COMMENTS_SEEN) == str(
        require_item(store, number).comments
    )

    reads.clear()
    second = plan_refine(store, repo=REPO, source=git_repo)
    apply_refine(store, second)
    assert reads == []
    assert require_item(store, number).job_record.get(RefineRecordKey.COMMENTS_SEEN) == str(
        require_item(store, number).comments
    )

    store.seed_comment(
        number, "Untrusted comment", author_association="NONE", author_login="mallory"
    )
    reads.clear()
    third = plan_refine(store, repo=REPO, source=git_repo)
    apply_refine(store, third)
    assert reads == [number]
    assert require_item(store, number).job_record.get(RefineRecordKey.COMMENTS_SEEN) == str(
        require_item(store, number).comments
    )
