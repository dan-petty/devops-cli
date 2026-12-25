"""A refine round whose job fails makes no person wait (#3632).

A proposal that fails a form check, a question that no read tool answers and an investigation that
ends with no proposal are job failures: the record counts the tries, a later round tries again, and
at the limit the item waits on a body edit and the inbox lists it. A question marked `(a person
decides)` still makes a person wait. The model is a scripted client and a scripted pydantic-ai
model, and git runs on a temporary repository, so no test reaches a network.
"""

from __future__ import annotations

import json
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from pydantic_ai.exceptions import UnexpectedModelBehavior

from devops_cli.config.constants import CONST_ROADMAP_REFINE_MAX_TRIES
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.body_hash import extract_section_and_outside
from devops_cli.roadmap.refine.refine import (
    AcceptanceCriterion,
    JobCheck,
    NextStep,
    QuestionAnswer,
    RefinementProposal,
    RefinePlan,
    apply_refine,
    form_checks,
    plan_refine,
    refine_left_out,
    render_refine_plan,
)
from devops_cli.roadmap.stores.store import ItemField, RefineRecordKey
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.paths import REPO_ROOT
from tests.support.scripted_model import Script, call

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]

REPO = "example/roadmap"
_CRITERION = AcceptanceCriterion(
    name="A design",
    requirement="The item SHALL have a design.",
    scenario="A person reads the item",
    when="a person reads the item",
    then="the design is in the item",
)
_WHOLE = RefinementProposal(
    existing_tool="No open tool covers the need.",
    problem_statement="The item needs a design.",
    acceptance_criteria=[_CRITERION],
)
_NO_CRITERION = _WHOLE.model_copy(update={"acceptance_criteria": []})
_EMPTY_THEN = _WHOLE.model_copy(
    update={"acceptance_criteria": [_CRITERION.model_copy(update={"then": ""})]}
)
_OPEN_FACT = QuestionAnswer(question="Where is the sample function?", answer="?", kind="fact")
_UNSOURCED = _WHOLE.model_copy(update={"key_questions": [_OPEN_FACT]})
_SOURCED = _WHOLE.model_copy(
    update={
        "key_questions": [
            _OPEN_FACT.model_copy(
                update={"answer": "In src/sample.py.", "sources": ["src/sample.py:1"]}
            )
        ]
    }
)
_PERSON_QUESTION = QuestionAnswer(
    question="Which value does the owner type for the deploy key?",
    answer="A person picks it.",
    kind="person",
)
_PERSON_WAIT = _WHOLE.model_copy(update={"key_questions": [_PERSON_QUESTION]})
_PROPOSED_DECISION = QuestionAnswer(
    question="Which library parses it?", answer="Use the library.", kind="decision"
)


class _Client:
    """The proposal step's client: it answers each request from `proposals`, by the item's number,
    counts the requests and keeps each request document."""

    def __init__(self, proposals: dict[int, RefinementProposal]) -> None:
        self.proposals = proposals
        self.requests = 0
        self.prompts: list[str] = []

    def chat_structured(self, system: str, prompt: str, schema: type[Any], **_: Any) -> Any:
        self.requests += 1
        self.prompts.append(prompt)
        return self.proposals[json.loads(prompt)["number"]]


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


@pytest.fixture
def git_repo(tmp_path: Path) -> Path:
    """A checkout of `REPO` whose one commit holds `src/sample.py`."""
    repo = tmp_path / "repo"
    (repo / "src").mkdir(parents=True)
    _git(repo, "init", "-q", "-b", "main")
    for key, value in (("user.email", "ci@example.com"), ("user.name", "CI")):
        _git(repo, "config", key, value)
    _git(repo, "config", "commit.gpgsign", "false")
    _git(repo, "remote", "add", "origin", f"https://example.com/{REPO}.git")
    (repo / "src" / "sample.py").write_text(
        "def hello_world():\n    return 'hello'\n", encoding="utf-8"
    )
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "init")
    return repo


@pytest.fixture
def store() -> InMemoryRoadmapStore:
    """A private roadmap, so no web search runs."""
    return InMemoryRoadmapStore(repo=REPO, is_private=True)


def _seed(store: InMemoryRoadmapStore, title: str = "Item") -> int:
    return store.seed_issue(
        title, body="Body", fields={ItemField.STATUS: "New", ItemField.PRIORITY: "P1-High"}
    )


def _round(
    store: InMemoryRoadmapStore,
    git_repo: Path,
    proposals: dict[int, RefinementProposal],
    script: Script | None = None,
    *,
    client: _Client | None = None,
) -> RefinePlan:
    """One round of `devops roadmap refine --confirm`, planned and then applied."""
    from tests.support.roadmap_refine import ApprovingVerifier

    plan = plan_refine(
        store,
        repo=REPO,
        source=git_repo,
        model=client or _Client(proposals),
        investigator=script.model() if script is not None else None,
        verifier=ApprovingVerifier(),
    )
    apply_refine(store, plan)
    return plan


def _record(store: InMemoryRoadmapStore, number: int) -> dict[str, str | None]:
    """The refine keys of a job failure in the job record of issue `number`."""
    item = store.item(number)
    assert item is not None
    return {
        key.value: item.job_record.get(key)
        for key in (
            RefineRecordKey.NEXT_STEP,
            RefineRecordKey.TRIES,
            RefineRecordKey.FAILED_CHECK,
            RefineRecordKey.FAILURE,
        )
    }


def _failure_class(store: InMemoryRoadmapStore, number: int) -> str | None:
    """The class of the failed job in the job record of issue `number`."""
    item = store.item(number)
    assert item is not None
    return item.job_record.get(RefineRecordKey.FAILURE_CLASS)


def test_a_proposal_that_fails_a_form_check_makes_no_person_wait_and_counts_the_try(
    git_repo: Path, store: InMemoryRoadmapStore
) -> None:
    number = _seed(store)

    plan = _round(store, git_repo, {number: _EMPTY_THEN})

    refined = plan.refined_items[0]
    assert (
        refined.next_step,
        store.comments_on(number),
        store.read_issue_body(number),
        _record(store, number),
    ) == (
        NextStep.RETRY,
        [],
        "Body",
        {
            "refine.next_step": "retry",
            "refine.tries": "1",
            "refine.failed_check": "acceptance_criteria",
            "refine.failure": "The reply of the model failed the form check: "
            "acceptance_criteria[0].then.",
        },
    )


def test_a_form_check_failure_names_the_criterion_and_part(
    git_repo: Path, store: InMemoryRoadmapStore
) -> None:
    """A form check names the field that holds no text, and the index and the part of a criterion
    that does (#6327)."""
    number = _seed(store)

    plan = _round(store, git_repo, {number: _EMPTY_THEN})

    failure = _record(store, number)["refine.failure"]
    assert plan.refined_items[0].next_step == NextStep.RETRY
    assert failure is not None
    assert "acceptance_criteria[0].then" in failure
    # Imported here, so that this module imports on the base commit and the test fails there on an
    # assertion rather than at collection.
    from devops_cli.roadmap.refine.refine import form_check_details

    assert form_check_details(_EMPTY_THEN) == ("acceptance_criteria[0].then",)


def test_form_check_details_names_each_empty_field_and_no_criterion_of_a_split() -> None:
    """`form_check_details` names an empty problem statement and an empty existing tool, and a
    proposal that needs a split has no criterion to name (#6327)."""
    empty_fields = _EMPTY_THEN.model_copy(update={"problem_statement": "", "existing_tool": ""})
    split = _WHOLE.model_copy(update={"fits_one_pr": False, "split_offs": ["Part one."]})
    from devops_cli.roadmap.refine.refine import form_check_details

    assert (
        form_check_details(empty_fields),
        form_check_details(split),
    ) == (
        ("problem_statement", "existing_tool", "acceptance_criteria[0].then"),
        (),
    )


def test_an_empty_then_reaches_the_record_and_the_next_request(
    git_repo: Path, store: InMemoryRoadmapStore
) -> None:
    """The empty part of the criterion stays in the record, and the next request carries the whole
    failure of the earlier try (#6327)."""
    number = _seed(store)
    client = _Client({number: _EMPTY_THEN})

    _round(store, git_repo, {}, client=client)
    failure = _record(store, number)["refine.failure"]
    _round(store, git_repo, {}, client=client)

    assert failure is not None
    assert "acceptance_criteria[0].then" in failure
    assert json.loads(client.prompts[-1])["judge_findings"] == [failure]


def test_a_later_round_tries_the_item_again_and_the_limit_ends_the_tries(
    git_repo: Path, store: InMemoryRoadmapStore
) -> None:
    number = _seed(store)
    client = _Client({number: _NO_CRITERION})

    steps = [
        (_round(store, git_repo, {}, client=client).refined_items[0].next_step, client.requests)
        for _ in range(CONST_ROADMAP_REFINE_MAX_TRIES)
    ]
    after_limit = _round(store, git_repo, {}, client=client)

    assert (steps, _record(store, number)["refine.tries"]) == (
        [(NextStep.RETRY, 1), (NextStep.RETRY, 2), (NextStep.FAILED, 3)],
        str(CONST_ROADMAP_REFINE_MAX_TRIES),
    )
    assert (
        client.requests,
        after_limit.refined_items,
        [(w.item.number, w.step) for w in after_limit.waiting_items],
        _record(store, number)["refine.next_step"],
    ) == (3, [], [(number, NextStep.FAILED)], "failed")


def test_a_body_edit_starts_the_count_of_tries_again(
    git_repo: Path, store: InMemoryRoadmapStore
) -> None:
    number = _seed(store)
    client = _Client({number: _NO_CRITERION})
    for _ in range(CONST_ROADMAP_REFINE_MAX_TRIES):
        _round(store, git_repo, {}, client=client)

    store.as_actor("alice").write_issue_body(number, "Body, edited")
    plan = _round(store, git_repo, {}, client=client)

    assert (plan.refined_items[0].next_step, _record(store, number)["refine.tries"]) == (
        NextStep.RETRY,
        "1",
    )


def test_a_whole_proposal_after_a_failed_try_clears_the_job_failure(
    git_repo: Path, store: InMemoryRoadmapStore
) -> None:
    number = _seed(store)
    proposals = {number: _NO_CRITERION}
    client = _Client(proposals)
    _round(store, git_repo, {}, client=client)

    proposals[number] = _WHOLE
    plan = _round(store, git_repo, {}, client=client)

    assert (plan.refined_items[0].next_step, _record(store, number)) == (
        NextStep.READY,
        {
            "refine.next_step": "ready",
            "refine.tries": None,
            "refine.failed_check": None,
            "refine.failure": None,
        },
    )


def test_a_form_check_failure_records_its_class_in_the_job_record(
    git_repo: Path, store: InMemoryRoadmapStore
) -> None:
    """A job failure that holds a form check records the class `form_check`, the same value as its
    result line (#10219)."""
    number = _seed(store)

    _round(store, git_repo, {number: _EMPTY_THEN})

    assert _failure_class(store, number) == "form_check"


def test_a_job_failure_with_no_form_check_records_the_class_none(
    git_repo: Path, store: InMemoryRoadmapStore
) -> None:
    """A job failure whose checks hold no form check records the class `none` beside the name of
    the failed check (#10219)."""
    number = _seed(store)
    script = Script(call("search_code", text="no_such_symbol"), _UNSOURCED)

    _round(store, git_repo, {number: _UNSOURCED}, script)

    assert (_failure_class(store, number), _record(store, number)["refine.failed_check"]) == (
        "none",
        "missing_source",
    )


def test_a_later_round_that_refines_the_item_clears_the_failure_class(
    git_repo: Path, store: InMemoryRoadmapStore
) -> None:
    number = _seed(store)
    proposals = {number: _EMPTY_THEN}
    client = _Client(proposals)
    _round(store, git_repo, {}, client=client)
    recorded = _failure_class(store, number)

    proposals[number] = _WHOLE
    _round(store, git_repo, {}, client=client)

    assert (recorded, _failure_class(store, number)) == ("form_check", None)


def test_a_form_check_failure_after_a_timeout_clears_the_failed_call_and_records_its_class(
    git_repo: Path, store: InMemoryRoadmapStore
) -> None:
    """A round whose model call worked clears the time, the step and the class of the failed call,
    also when it ends in a job failure, and records the class of the failed job (#10219)."""
    number = _seed(store)
    item = store.item(number)
    assert item is not None
    store.set_marks(
        item,
        {
            RefineRecordKey.FAILED_AT: (datetime.now(UTC) - timedelta(hours=2)).isoformat(),
            RefineRecordKey.FAILED_STEP: "investigate",
            RefineRecordKey.FAILED_CLASS: "provider",
        },
    )

    _round(store, git_repo, {number: _EMPTY_THEN})

    held = store.item(number)
    assert held is not None
    record = held.job_record
    assert (
        record.get(RefineRecordKey.FAILED_AT),
        record.get(RefineRecordKey.FAILED_STEP),
        record.get(RefineRecordKey.FAILED_CLASS),
        record.get(RefineRecordKey.FAILURE_CLASS),
    ) == (None, None, None, "form_check")


def test_a_proposal_that_needs_a_split_has_no_criterion_to_check() -> None:
    split = _NO_CRITERION.model_copy(update={"fits_one_pr": False, "split_offs": ["Part one."]})

    assert (form_checks(_NO_CRITERION), form_checks(split)) == (
        [JobCheck.ACCEPTANCE_CRITERIA],
        [],
    )


def test_a_question_that_a_read_tool_answers_does_not_stop_the_item(
    git_repo: Path, store: InMemoryRoadmapStore
) -> None:
    number = _seed(store)
    script = Script(call("read_file", path="src/sample.py"), _SOURCED)

    plan = _round(store, git_repo, {number: _UNSOURCED}, script)

    assert (plan.refined_items[0].next_step, _record(store, number)["refine.failed_check"]) == (
        NextStep.READY,
        None,
    )


def test_a_question_that_no_read_tool_answers_is_a_job_failure_that_lists_the_searches(
    git_repo: Path, store: InMemoryRoadmapStore
) -> None:
    number = _seed(store)
    script = Script(call("search_code", text="no_such_symbol"), _UNSOURCED)

    plan = _round(store, git_repo, {number: _UNSOURCED}, script)

    record = _record(store, number)
    assert (plan.refined_items[0].next_step, store.comments_on(number)) == (NextStep.RETRY, [])
    assert (record["refine.failed_check"], record["refine.failure"]) == (
        "missing_source",
        "Open: Where is the sample function? (missing verified source) "
        "Searched: search_code 'no_such_symbol'",
    )


def test_a_long_open_question_does_not_cut_the_searches_from_the_failure(
    git_repo: Path, store: InMemoryRoadmapStore
) -> None:
    number = _seed(store)
    question = " ".join(["Where is the sample function?"] * 20)
    long_fact = _OPEN_FACT.model_copy(update={"question": question})
    long_proposal = _WHOLE.model_copy(update={"key_questions": [long_fact]})
    script = Script(call("search_code", text="no_such_symbol"), long_proposal)

    _round(store, git_repo, {number: long_proposal}, script)

    failure = _record(store, number)["refine.failure"]
    assert failure is not None
    assert question in failure
    assert failure.endswith("Searched: search_code 'no_such_symbol'")


def test_the_next_request_carries_a_failure_longer_than_2000_characters(
    git_repo: Path, store: InMemoryRoadmapStore
) -> None:
    """No character cap cuts the failure of an earlier try, so the next request carries the whole
    text once (#6327)."""
    number = _seed(store)
    question = " ".join(["Where is the sample function?"] * 100)
    long_fact = _OPEN_FACT.model_copy(update={"question": question})
    long_proposal = _WHOLE.model_copy(update={"key_questions": [long_fact]})
    script = Script(call("search_code", text="no_such_symbol"), long_proposal)
    client = _Client({number: long_proposal})

    _round(store, git_repo, {}, script, client=client)
    failure = _record(store, number)["refine.failure"]
    _round(store, git_repo, {}, script, client=client)

    assert failure is not None
    assert len(failure) > 2000
    assert json.loads(client.prompts[-1])["judge_findings"] == [failure]


def test_no_character_cap_cuts_a_refine_failure() -> None:
    """Neither cap of a refine failure stays in the code, so the whole failure of an earlier try
    reaches the record and the next request (#6327)."""
    sources = (
        REPO_ROOT / "src" / "devops_cli" / "config" / "constants.py",
        REPO_ROOT / "src" / "devops_cli" / "roadmap" / "refine" / "refine.py",
    )

    text = "\n".join(path.read_text(encoding="utf-8") for path in sources)

    assert "CONST_ROADMAP_REFINE_FAILURE_MAX_CHARS" not in text
    assert "CONST_ROADMAP_REFINE_JUDGE_FINDINGS_MAX_CHARS" not in text


def test_an_investigation_that_runs_out_of_output_retries_is_a_job_failure(
    git_repo: Path, store: InMemoryRoadmapStore
) -> None:
    number = _seed(store)
    script = Script(UnexpectedModelBehavior("Exceeded maximum output retries (2)"))

    plan = _round(store, git_repo, {number: _UNSOURCED}, script)

    record = _record(store, number)
    assert (plan.refined_items[0].next_step, store.comments_on(number), record) == (
        NextStep.RETRY,
        [],
        {
            "refine.next_step": "retry",
            "refine.tries": "1",
            "refine.failed_check": "investigation_stopped,missing_source",
            "refine.failure": "UnexpectedModelBehavior: Exceeded maximum output retries (2) "
            "Open: Where is the sample function? (missing verified source) Searched: nothing",
        },
    )


def test_a_stopped_investigation_with_nothing_else_open_keeps_the_first_proposal(
    git_repo: Path, store: InMemoryRoadmapStore
) -> None:
    number = _seed(store)
    proposed = _WHOLE.model_copy(update={"key_questions": [_PROPOSED_DECISION]})
    script = Script(UnexpectedModelBehavior("Exceeded maximum output retries (2)"))

    plan = _round(store, git_repo, {number: proposed}, script)

    assert (plan.refined_items[0].next_step, _record(store, number)["refine.failed_check"]) == (
        NextStep.READY,
        None,
    )


def test_a_question_marked_a_person_decides_still_makes_a_person_wait(
    git_repo: Path, store: InMemoryRoadmapStore
) -> None:
    """The section holds the question that a person decides, and the one frame names it (#6196)."""
    number = _seed(store)

    plan = _round(store, git_repo, {number: _PERSON_WAIT})

    asked = store.comments_on(number)
    _, section = extract_section_and_outside(store.read_issue_body(number))
    assert (
        plan.refined_items[0].next_step,
        len(asked),
        "(a person decides)" in (section or ""),
        "Open questions" in asked[0].body,
    ) == (NextStep.PERSON, 1, True, True)


def test_a_job_failure_comes_before_a_question_for_a_person(
    git_repo: Path, store: InMemoryRoadmapStore
) -> None:
    number = _seed(store)
    both = _WHOLE.model_copy(update={"key_questions": [_OPEN_FACT, _PERSON_QUESTION]})

    plan = _round(store, git_repo, {number: both}, Script(both))

    assert (plan.refined_items[0].next_step, store.comments_on(number)) == (NextStep.RETRY, [])


_DEPENDENCY_TITLE = "feat(roadmap): run each refine item in its own pod"


def _seed_with_dependencies(store: InMemoryRoadmapStore, section: str) -> int:
    """A New item whose body holds the Dependencies section `section`."""
    return store.seed_issue(
        "Item",
        body=f"Body\n\n### Dependencies\n\n{section}\n",
        fields={ItemField.STATUS: "New", ItemField.PRIORITY: "P1-High"},
    )


@pytest.mark.parametrize(
    "authors",
    [(), ("OWNER", "OWNER"), ("NONE",)],
    ids=["no-issue", "two-open-issues", "issue-of-an-outside-account"],
)
def test_a_dependency_title_that_names_no_single_issue_is_a_job_failure_that_asks_for_the_number(
    git_repo: Path, store: InMemoryRoadmapStore, authors: tuple[str, ...]
) -> None:
    """A quoted title in the Dependencies section that no issue has, that two open issues have, or
    that only an issue of an outside account has (#11483), fails the round with the check
    `dependencies`. The error asks for the issue as `#N`, and refine writes no comment (#4803)."""
    for author in authors:
        store.seed_issue(
            _DEPENDENCY_TITLE,
            body="Body",
            fields={ItemField.STATUS: "In Progress", ItemField.PRIORITY: "P1-High"},
            author_association=author,
            author_login="someone",
        )
    number = _seed_with_dependencies(store, f'- "{_DEPENDENCY_TITLE}".')

    plan = _round(store, git_repo, {number: _WHOLE})

    assert (plan.refined_items[0].next_step, store.comments_on(number), _record(store, number)) == (
        NextStep.RETRY,
        [],
        {
            "refine.next_step": "retry",
            "refine.tries": "1",
            "refine.failed_check": "dependencies",
            "refine.failure": MESSAGES.roadmap.refine_failure_dependency.format(
                title=_DEPENDENCY_TITLE
            ),
        },
    )


def test_quoted_text_that_is_no_title_and_an_item_with_a_number_ask_for_nothing(
    git_repo: Path, store: InMemoryRoadmapStore
) -> None:
    """Quoted text that is no Conventional Commit title names no dependency, and a list item that
    names its issue as `#N` names it by the number, so an old title beside it fails nothing
    (#4803)."""
    other = store.seed_issue(
        "feat(roadmap): the new title",
        body="Body",
        fields={ItemField.STATUS: "In Progress", ItemField.PRIORITY: "P1-High"},
    )
    number = _seed_with_dependencies(
        store, f'- The "kilo" CLI is on the path.\n- #{other} "{_DEPENDENCY_TITLE}".'
    )

    plan = _round(store, git_repo, {number: _WHOLE})

    assert (plan.refined_items[0].next_step, _record(store, number)["refine.failed_check"]) == (
        NextStep.READY,
        None,
    )


def test_explain_says_what_a_failed_job_waits_for(
    git_repo: Path, store: InMemoryRoadmapStore
) -> None:
    number = _seed(store)
    client = _Client({number: _NO_CRITERION})
    _round(store, git_repo, {}, client=client)
    after_retry = refine_left_out(store, _item(store, number))
    for _ in range(CONST_ROADMAP_REFINE_MAX_TRIES - 1):
        _round(store, git_repo, {}, client=client)

    after_limit = refine_left_out(store, _item(store, number))

    assert after_retry is None
    assert after_limit is not None
    assert "A body edit makes refine try again." in after_limit
    assert "acceptance_criteria: 3 of 3 tries." in after_limit


def _item(store: InMemoryRoadmapStore, number: int) -> Any:
    item = store.item(number)
    assert item is not None
    return item


def test_the_report_counts_the_items_that_go_on_without_a_person(
    git_repo: Path, store: InMemoryRoadmapStore
) -> None:
    ready = _seed(store, "Ready item")
    asks = _seed(store, "Person item")
    retry = _seed(store, "Retry item")
    from tests.support.roadmap_refine import ApprovingVerifier

    plan = plan_refine(
        store,
        repo=REPO,
        source=git_repo,
        model=_Client({ready: _WHOLE, asks: _PERSON_WAIT, retry: _NO_CRITERION}),
        verifier=ApprovingVerifier(),
    )

    report = render_refine_plan(plan).splitlines()

    assert report[2:5] == [
        "## 2 item(s) go on without a person",
        f"- #{ready} Ready item",
        f"- #{retry} Retry item",
    ]


def test_person_question_precedes_missing_acceptance_criteria(
    git_repo: Path, store: InMemoryRoadmapStore
) -> None:
    """An open `(a person decides)` question waits on a person even when `acceptance_criteria` is
    empty, with no `form_check` failure and no retry (#7266)."""
    number = _seed(store)
    proposal = _NO_CRITERION.model_copy(update={"key_questions": [_PERSON_QUESTION]})

    plan = _round(store, git_repo, {number: proposal})

    comments = store.comments_on(number)
    assert plan.refined_items[0].next_step is NextStep.PERSON
    assert len(comments) == 1
    assert "Open questions" in comments[0].body
    assert _record(store, number) == {
        "refine.next_step": "person",
        "refine.tries": None,
        "refine.failed_check": None,
        "refine.failure": None,
    }


def test_cannot_build_reply_posts_reason_and_evidence_and_waits_for_body_edit(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: Any
) -> None:
    """A cannot-build reply posts one comment with reason and evidence, writes no proposal, and
    makes no model call until the issue body changes (#7266)."""
    from devops_cli.roadmap.refine.refine import CannotBuild

    store.seed_visibility(is_private=True)
    number = _seed(store)
    model_fake.answer(
        CannotBuild(
            reason="The deploy script left this repository.",
            evidence="scripts/deploy.sh is absent in the checkout.",
        )
    )

    first = plan_refine(store, repo=REPO, source=git_repo)
    apply_refine(store, first)

    comments_after_first = store.comments_on(number)
    assert first.refined_items[0].next_step is NextStep.PERSON
    assert store.read_issue_body(number) == "Body"
    assert len(comments_after_first) == 1
    assert "The deploy script left this repository." in comments_after_first[0].body
    assert "scripts/deploy.sh is absent in the checkout." in comments_after_first[0].body
    assert _record(store, number)["refine.next_step"] == "person"
    assert _item(store, number).job_record.get(RefineRecordKey.CANNOT_BUILD) == "true"

    # Same body on a second round (after an untrusted comment): no model call and no second comment.
    store.seed_comment(
        number,
        "Can we reconsider without editing the body?",
        author_association="NONE",
        author_login="mallory",
    )
    second = plan_refine(store, repo=REPO, source=git_repo)
    apply_refine(store, second)

    assert len(model_fake.sent) == 2
    assert second.refined_items == []
    assert len(store.comments_on(number)) == 2
    assert [(w.item.number, w.step) for w in second.waiting_items] == [(number, NextStep.PERSON)]

    # Editing the body allows refine to run again and clears the cannot-build mark.
    store.as_actor("alice").write_issue_body(number, "Body edited for new target")
    model_fake.answer(_WHOLE)
    third = plan_refine(store, repo=REPO, source=git_repo)
    apply_refine(store, third)

    assert len(model_fake.sent) == 4
    assert third.refined_items[0].next_step is NextStep.READY
    assert _item(store, number).job_record.get(RefineRecordKey.CANNOT_BUILD) is None


def test_investigation_cannot_build_posts_reason_and_evidence(
    git_repo: Path, store: InMemoryRoadmapStore
) -> None:
    """When investigation returns `CannotBuild`, refine posts one comment with reason and
    evidence and writes no proposal (#7266)."""
    from devops_cli.roadmap.refine.refine import CannotBuild

    number = _seed(store)
    verdict = CannotBuild(
        reason="Target module was deleted.",
        evidence="src/sample.py has no matching function.",
    )
    script = Script(call("read_file", path="src/sample.py"), verdict)

    plan = _round(store, git_repo, {number: _UNSOURCED}, script)

    comments = store.comments_on(number)
    assert plan.refined_items[0].next_step is NextStep.PERSON
    assert store.read_issue_body(number) == "Body"
    assert len(comments) == 1
    assert "Target module was deleted." in comments[0].body
    assert "src/sample.py has no matching function." in comments[0].body


def test_cannot_build_with_agent_command_records_agent_next_step_and_command(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: Any
) -> None:
    """When ordered agent commands deliver the item, refine records `next_step=agent` and the
    commands in order (#8455, #8935)."""
    from devops_cli.roadmap.refine.refine import CannotBuild, agent_commands

    store.seed_visibility(is_private=True)
    number = _seed(store)
    cmds = [
        "uv run devops gh label sync --repo example/repo",
        "uv run devops roadmap inbox --kind agent",
    ]
    model_fake.answer(
        CannotBuild(
            reason="Two operational commands deliver the item.",
            evidence="docs/roadmap/inbox.md",
            agent_command=cmds,
        )
    )

    plan = plan_refine(store, repo=REPO, source=git_repo)
    apply_refine(store, plan)

    job_record = _item(store, number).job_record
    assert plan.refined_items[0].next_step is NextStep.AGENT
    assert job_record.get(RefineRecordKey.NEXT_STEP) == "agent"
    assert agent_commands(job_record) == tuple(cmds)
    assert job_record.get(RefineRecordKey.CANNOT_BUILD) is None
    comments = store.comments_on(number)
    assert len(comments) == 1
    body = comments[0].body
    assert cmds[0] in body
    assert cmds[1] in body
    assert body.index(cmds[0]) < body.index(cmds[1])
    assert "cannot be built as written" not in body

    calls_before = model_fake.call_count
    second = plan_refine(store, repo=REPO, source=git_repo)
    assert second.refined_items == []
    assert [
        (w.item.number, w.step, w.details) for w in second.waiting_items if w.item.number == number
    ] == [(number, NextStep.AGENT, tuple(cmds))]
    assert model_fake.call_count == calls_before


def test_a_cannot_build_reply_with_eleven_commands_fails_the_reply_check() -> None:
    """`CannotBuild` refuses more than 10 commands and accepts an empty list (#8935)."""
    from pydantic import ValidationError

    from devops_cli.roadmap.refine.refine import CannotBuild

    empty = CannotBuild(reason="No command.", evidence="docs/roadmap/inbox.md", agent_command=[])
    assert empty.agent_command == []

    with pytest.raises(ValidationError) as exc_info:
        CannotBuild(
            reason="Too many commands.",
            evidence="docs/roadmap/inbox.md",
            agent_command=[f"echo step-{i}" for i in range(11)],
        )
    assert "at most 10 items" in str(exc_info.value)


@pytest.mark.parametrize(
    "bad_commands",
    [
        pytest.param([""], id="empty"),
        pytest.param(["x"], id="placeholder"),
        pytest.param(["echo a\necho b"], id="newline"),
    ],
)
def test_a_cannot_build_reply_refuses_a_bad_command(bad_commands: list[str]) -> None:
    """`CannotBuild` refuses an empty command, a placeholder, or a multiline command (#8935)."""
    from pydantic import ValidationError

    from devops_cli.roadmap.refine.refine import CannotBuild

    with pytest.raises(ValidationError) as exc_info:
        CannotBuild(
            reason="Operational step.",
            evidence="docs/roadmap/inbox.md",
            agent_command=bad_commands,
        )
    assert exc_info.value.errors()


@pytest.mark.parametrize(
    "commands",
    [
        pytest.param([f"echo step-{i}" for i in range(11)], id="eleven-commands"),
        pytest.param(["echo a\necho b"], id="multiline-command"),
    ],
)
def test_a_refused_cannot_build_reply_writes_nothing(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: Any, commands: list[str]
) -> None:
    """A refused `cannot_build` reply writes no route marks and posts no route comment (#8935)."""
    store.seed_visibility(is_private=True)
    number = _seed(store)
    bad_json = json.dumps(
        {
            "proposal": None,
            "cannot_build": {
                "reason": "Operational commands.",
                "evidence": "docs/roadmap/inbox.md",
                "agent_command": commands,
            },
        }
    )
    model_fake.answer(bad_json)

    plan = plan_refine(store, repo=REPO, source=git_repo)
    apply_refine(store, plan)

    job_record = _item(store, number).job_record
    assert [r for r in plan.refined_items if r.item.number == number] == []
    assert job_record.get(RefineRecordKey.AGENT_COMMAND) is None
    assert job_record.get(RefineRecordKey.NEXT_STEP) != NextStep.AGENT.value
    assert job_record.get(RefineRecordKey.CANNOT_BUILD) is None
    assert all(
        "an agent runs these commands, in order" not in c.body for c in store.comments_on(number)
    )


def test_a_tempo_agent_command_starts_no_later_than_the_tempo_retention(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: Any
) -> None:
    """The latest start uses the shortest retention window across the command list (#8455, #8935)."""
    from devops_cli.roadmap.refine.refine import CannotBuild

    store.seed_visibility(is_private=True)
    number = _seed(store)
    model_fake.answer(
        CannotBuild(
            reason="Two operational commands deliver the check.",
            evidence="docs/roadmap/inbox.md",
            agent_command=[
                "uv run devops roadmap inbox --kind agent",
                "uv run devops telemetry profile --tempo",
            ],
        )
    )

    plan = plan_refine(store, repo=REPO, source=git_repo)
    apply_refine(store, plan)

    read_at = plan.refined_items[0].read_at
    expected = (read_at + timedelta(days=7)).date().isoformat()
    assert _item(store, number).job_record.get(RefineRecordKey.AGENT_LATEST_START) == expected
