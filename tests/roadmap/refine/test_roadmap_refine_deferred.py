"""Tests for the deferred parts of refine (#2423): a part of an item that cannot be built as
written, or that waits on a person, moves to a new issue through intake, and the rest of the item
reaches Ready.

The roadmap is the in-memory store. The proposal step and intake's two model calls are answered
by test doubles, and git runs on a temporary repository.
"""

from __future__ import annotations

import json
import logging
import subprocess
from collections.abc import Callable, Iterator, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx2
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from pydantic import ValidationError

from devops_cli.ai.rag.embedding_disk_cache import EmbeddingDiskCache
from devops_cli.config.constants import CONST_GITHUB_APP_PRIVATE_KEY_ENV
from devops_cli.config.settings import Settings
from devops_cli.core.process import github_token
from devops_cli.exceptions.git import (
    GitHubOperationError,
    GitHubRateLimitError,
    GitHubScopeError,
)
from devops_cli.exceptions.roadmap import RoadmapRefineError
from devops_cli.github.session import reset_github_session
from devops_cli.roadmap.body_hash import body_hashes
from devops_cli.roadmap.checkout import CheckoutResult
from devops_cli.roadmap.dependencies import DependencyGraph, open_dependency
from devops_cli.roadmap.intake import intake_replay
from devops_cli.roadmap.intake.intake_model import (
    GatewayIntakeModel,
    ModelProposal,
    ProposalRequest,
    UnusableProposalError,
)
from devops_cli.roadmap.refine import refine as refine_module
from devops_cli.roadmap.refine.refine import (
    AcceptanceCriterion,
    DeferredPart,
    NextStep,
    QuestionAnswer,
    RefinementProposal,
    RefineWriter,
    apply_refine,
    body_dependencies,
    plan_refine,
)
from devops_cli.roadmap.stores.store import (
    CloseReason,
    CommentTarget,
    GitHubState,
    IssueRecord,
    Item,
    ItemField,
    JobComment,
    RefineRecordKey,
    install_roadmap_store,
    reset_roadmap_store,
)
from tests.support.embedding_replies import gateway_config, gateway_engine, gateway_reply, serve
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.http import WebFake
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_job_result import result_fields

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]

REPO = "example/roadmap"
LABELS_YML = Path(".github/labels.yml").read_text(encoding="utf-8")
_CRITERION = AcceptanceCriterion(
    name="A design",
    requirement="The item SHALL have a design.",
    scenario="A person reads the item",
    when="a person reads the item",
    then="the design is in the item",
)
_STORAGE = DeferredPart(
    title="feat(roadmap): decide the storage",
    problem="The storage backend is undecided.",
    why_deferred="The storage needs a decision of the owner.",
    acceptance_criteria=["The storage backend is named.", "Each option lists its cost."],
)
_EXPORT = DeferredPart(
    title="feat(roadmap): export the report",
    problem="The export format depends on an upstream API.",
    why_deferred="The export waits on an upstream release. Ping @someone when it ships.",
    acceptance_criteria=["Export writes the report."],
)
_PROPOSAL = RefinementProposal(
    problem_statement="The item needs a design.",
    acceptance_criteria=[_CRITERION],
    existing_tool="No open tool covers the need.",
    deferred=[_STORAGE, _EXPORT],
)
_PROPOSAL_FIELDS: dict[str, Any] = {
    "type": "type/feature",
    "type_reason": "it adds a capability.",
    "priority": "P2-Medium",
    "priority_reason": "useful, not urgent.",
    "value": "Medium",
    "value_reason": "it helps maintainers.",
    "effort": "Low",
    "effort_reason": "one module.",
}


def _git(cwd: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)
    return done.stdout.strip()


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
    (repo / "src" / "sample.py").write_text("def hello():\n    return 'hi'\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "init")
    return repo


class _Store(InMemoryRoadmapStore):
    """The in-memory roadmap, keeping the order of the issues it creates and the bodies it
    writes (a body goes with the Status or the marks of its item, in one write), and refusing the creation of an issue whose number is in `refuse_creation`."""

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.order: list[str] = []
        self.refuse_creation: set[int] = set()
        self.created = 0

    def create_issue(self, title: str, body: str, *, labels: Sequence[str] = ()) -> IssueRecord:
        self.created += 1
        if self.created in self.refuse_creation:
            raise GitHubOperationError("GitHub answered 502.", operation="roadmap.create_issue")
        self.order.append(f"create {title}")
        return super().create_issue(title, body, labels=labels)

    def set_field(self, item: Item, field: ItemField, value: str | None, **options: Any) -> None:
        if options.get("body") is not None:
            self.order.append(f"body #{item.number}")
        super().set_field(item, field, value, **options)

    def set_marks(
        self,
        item: Item,
        marks: Mapping[Any, str | None],
        *,
        body: str | None = None,
        **options: Any,
    ) -> None:
        if body is not None:
            self.order.append(f"body #{item.number}")
        super().set_marks(item, marks, body=body, **options)


@pytest.fixture
def store() -> _Store:
    """A private roadmap with `.github/labels.yml` and one New P1 backlog item, number 1."""
    roadmap = _Store(repo=REPO, is_private=True)
    roadmap.seed_file(".github/labels.yml", LABELS_YML)
    roadmap.seed_issue(
        "feat(roadmap): a report",
        body="Make a report.",
        fields={ItemField.STATUS: "New", ItemField.PRIORITY: "P1-High"},
    )
    return roadmap


class _Proposer:
    """The proposal step's client: it answers each request with `proposal`, and keeps each
    request document."""

    def __init__(self, proposal: RefinementProposal) -> None:
        self.proposal = proposal
        self.prompts: list[str] = []

    def chat_structured(self, system: str, prompt: str, schema: type[Any], **_: Any) -> Any:
        self.prompts.append(prompt)
        return self.proposal


class _Intake:
    """Intake's two model calls: one vector for each text, and the same proposal for each
    candidate, with `changes` made, or no usable proposal for a title in `unusable`."""

    def __init__(self, unusable: Sequence[str] = (), **changes: str) -> None:
        self.unusable = set(unusable)
        self.fields = {**_PROPOSAL_FIELDS, **changes}
        self.titles: list[str] = []
        self.shortlists: list[list[int]] = []

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [[1.0] for _ in texts]

    def propose(self, request: ProposalRequest) -> ModelProposal:
        self.titles.append(request.title)
        self.shortlists.append([n.number for n in request.shortlist])
        if request.title in self.unusable:
            raise UnusableProposalError("no usable proposal")
        return ModelProposal.model_validate(self.fields)


class _ProposalClient:
    """The proposal call of `GatewayIntakeModel`: the same proposal for each candidate."""

    def chat_structured(self, system: str, prompt: str, schema: type[Any], **_: Any) -> Any:
        from tests.support.roadmap_intake import DEFAULT_PROPOSAL

        return schema.model_validate(DEFAULT_PROPOSAL)


class _RecordingEmbedder:
    """The embeddings engine, with the count of the texts and vectors of each `embed_texts` call."""

    def __init__(self, engine: Any) -> None:
        self._engine = engine
        self.calls: list[tuple[int, int]] = []

    def embed_texts(self, texts: Sequence[str], *, is_query: bool = False) -> list[list[float]]:
        vectors = self._engine.embed_texts(list(texts), is_query=is_query)
        self.calls.append((len(texts), len(vectors)))
        return vectors


def _plan(
    store: InMemoryRoadmapStore,
    git_repo: Path,
    proposal: RefinementProposal = _PROPOSAL,
    intake: _Intake | None = None,
) -> Any:
    from tests.support.roadmap_refine import ApprovingVerifier

    return plan_refine(
        store,
        repo=REPO,
        source=git_repo,
        item_number=1,
        model=_Proposer(proposal),
        intake_model=intake or _Intake(),
        verifier=ApprovingVerifier(),
    )


def _record(store: InMemoryRoadmapStore, number: int, key: RefineRecordKey) -> str | None:
    item = store.item(number)
    assert item is not None
    return item.job_record.get(key)


def _status(store: InMemoryRoadmapStore, number: int) -> str | None:
    item = store.item(number)
    assert item is not None
    return item.status


# ── The reply ─────────────────────────────────────────────────────────────────


def test_deferred_a_reply_with_two_parts_validates_in_order() -> None:
    reply = RefinementProposal.model_validate(
        {
            "problem_statement": "p",
            "existing_tool": "t",
            "deferred": [_STORAGE.model_dump(), _EXPORT.model_dump()],
        }
    )

    assert (
        [part.title for part in reply.deferred],
        RefinementProposal(problem_statement="p", existing_tool="t").deferred,
    ) == ([_STORAGE.title, _EXPORT.title], [])


@pytest.mark.parametrize(
    ("parts", "error_type"),
    [
        pytest.param([_STORAGE.model_dump()] * 4, "too_long", id="four-parts"),
        pytest.param(
            [
                {
                    "title": "",
                    "problem": "p",
                    "why_deferred": "w",
                    "acceptance_criteria": ["c"],
                }
            ],
            "string_too_short",
            id="empty-title",
        ),
        pytest.param(
            [
                {
                    "title": "t",
                    "problem": "",
                    "why_deferred": "w",
                    "acceptance_criteria": ["c"],
                }
            ],
            "string_too_short",
            id="empty-problem",
        ),
        pytest.param(
            [
                {
                    "title": "t",
                    "problem": "p",
                    "why_deferred": "",
                    "acceptance_criteria": ["c"],
                }
            ],
            "string_too_short",
            id="empty-why",
        ),
        pytest.param(
            [
                {
                    "title": "t",
                    "problem": "p",
                    "why_deferred": "w",
                    "acceptance_criteria": [],
                }
            ],
            "too_short",
            id="empty-criteria",
        ),
        pytest.param([{"title": "t", "body": "b"}], "extra_forbidden", id="old-body-key"),
        pytest.param(
            [
                {
                    "title": "t",
                    "problem": "p",
                    "why_deferred": "w",
                    "acceptance_criteria": ["c"],
                    "extra": 1,
                }
            ],
            "extra_forbidden",
            id="other-key",
        ),
    ],
)
def test_deferred_a_reply_with_a_bad_part_fails_validation(
    parts: list[dict[str, Any]], error_type: str
) -> None:
    with pytest.raises(ValidationError) as raised:
        RefinementProposal.model_validate(
            {"problem_statement": "p", "existing_tool": "t", "deferred": parts}
        )

    assert error_type in [error["type"] for error in raised.value.errors()]


def test_deferred_reply_refuses_legacy_body_key_at_deferred_0_body() -> None:
    """Refuse `body` on a deferred part as `extra_forbidden` at `deferred.0.body` (#8475)."""
    with pytest.raises(ValidationError) as raised:
        RefinementProposal.model_validate(
            {
                "problem_statement": "p",
                "existing_tool": "t",
                "deferred": [{"title": "t", "body": "b"}],
            }
        )

    assert [
        (err["type"], err["loc"])
        for err in raised.value.errors()
        if err["type"] == "extra_forbidden"
    ] == [("extra_forbidden", ("deferred", 0, "body"))]


def test_deferred_candidate_body_has_headings_on_own_lines_with_blank_lines(
    store: _Store, git_repo: Path
) -> None:
    """Each split body starts with `Split from #<n>.` and has headings separated by blank lines (#8475)."""
    proposal = _PROPOSAL.model_copy(update={"deferred": [_STORAGE]})
    intake = _Intake()

    plan = _plan(store, git_repo, proposal, intake)

    (refined,) = plan.refined_items
    body = refined.deferred[0].plan.decisions[0].subject.body
    lines = body.splitlines()
    assert lines == [
        "Split from #1.",
        "",
        "## Problem",
        _STORAGE.problem,
        "",
        "## Why deferred",
        _STORAGE.why_deferred,
        "",
        "## Acceptance criteria",
        f"- {_STORAGE.acceptance_criteria[0]}",
        f"- {_STORAGE.acceptance_criteria[1]}",
    ]


_TASK_PART = DeferredPart(
    title="task(eval): check the score",
    problem="The score needs a live run.",
    why_deferred="The live run needs the code of #1.",
    acceptance_criteria=["The score is recorded."],
)


def test_deferred_task_part_body_names_its_source_issue_under_dependencies(
    store: _Store, git_repo: Path
) -> None:
    """A deferred `task` part waits for its source issue through a `## Dependencies` section
    (#11481)."""
    proposal = _PROPOSAL.model_copy(update={"deferred": [_TASK_PART]})
    intake = _Intake()

    plan = _plan(store, git_repo, proposal, intake)

    (refined,) = plan.refined_items
    body = refined.deferred[0].plan.decisions[0].subject.body
    assert body.splitlines() == [
        "Split from #1.",
        "",
        "## Dependencies",
        "",
        "- #1",
        "",
        "## Problem",
        _TASK_PART.problem,
        "",
        "## Why deferred",
        _TASK_PART.why_deferred,
        "",
        "## Acceptance criteria",
        f"- {_TASK_PART.acceptance_criteria[0]}",
    ]
    assert body_dependencies(body) == [1]


def test_deferred_task_part_waits_until_its_source_issue_closes(
    store: _Store, git_repo: Path
) -> None:
    """`open_dependency` gives a reason while the source issue is open, and gives none when it
    closes with no change to the task body (#11481)."""
    proposal = _PROPOSAL.model_copy(update={"deferred": [_TASK_PART]})
    plan = _plan(store, git_repo, proposal, _Intake())
    body = plan.refined_items[0].deferred[0].plan.decisions[0].subject.body
    number = store.seed_issue(
        _TASK_PART.title,
        body=body,
        fields={ItemField.STATUS: "New", ItemField.PRIORITY: "P1-High"},
    )
    item = store.item(number)
    assert item is not None

    def _reason() -> str | None:
        items = store.open_items()
        current = store.item(number)
        assert current is not None
        return open_dependency(current, store, items, graph=lambda: DependencyGraph.of(items))

    assert _reason() is not None
    store.close(1, CloseReason.COMPLETED)
    assert _reason() is None
    assert store.item(number) is not None
    assert store.item(number).body == body  # type: ignore[union-attr]


def test_deferred_task_part_in_another_repo_names_the_source_repo(
    store: _Store, git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A deferred `task` part in another repository names its source as
    `<owner>/<name>#<n>` (#11481)."""
    target_repo = "dan-petty/homelab"
    target_store = _Store(repo=target_repo, is_private=True)
    target_store.seed_file(".github/labels.yml", LABELS_YML)
    monkeypatch.setattr(
        refine_module,
        "load_settings",
        lambda: Settings(service={"repos": [REPO, target_repo]}),
    )
    install_roadmap_store(
        lambda requested_repo, **_: target_store if requested_repo == target_repo else store
    )
    try:
        cross_part = DeferredPart(
            title="task(eval): check the homelab score",
            problem="The score needs a live run in homelab.",
            why_deferred="The live run needs the code of the source issue.",
            acceptance_criteria=["The score is recorded."],
            repository=target_repo,
        )
        proposal = _PROPOSAL.model_copy(update={"deferred": [cross_part]})
        plan = _plan(store, git_repo, proposal=proposal)
        apply_refine(store, plan)

        (filed,) = target_store.issues()
        body = filed.body
        assert body.startswith(f"Split from {REPO}#1.\n\n")
        assert "## Dependencies\n\n- example/roadmap#1\n" in body
        assert body_dependencies(body, service_repos=(REPO,)) == ["example/roadmap#1"]
    finally:
        reset_roadmap_store()


def test_deferred_fix_part_body_has_no_dependencies_section(store: _Store, git_repo: Path) -> None:
    """A deferred part that is no task keeps its body with no `## Dependencies` section
    (#11481)."""
    fix_part = DeferredPart(
        title="fix(roadmap): correct the report",
        problem="The report has a wrong total.",
        why_deferred="The fix waits on a person decision.",
        acceptance_criteria=["The total is right."],
    )
    proposal = _PROPOSAL.model_copy(update={"deferred": [fix_part]})
    intake = _Intake()

    plan = _plan(store, git_repo, proposal, intake)

    body = plan.refined_items[0].deferred[0].plan.decisions[0].subject.body
    assert "## Dependencies" not in body.splitlines()
    assert body.splitlines()[:4] == ["Split from #1.", "", "## Problem", fix_part.problem]


def test_deferred_prompt_and_guide_name_split_body_fields_and_headings() -> None:
    """Reply prompt names the three new fields and spec/guide name the headings (#8475)."""
    reply = Path("src/devops_cli/ai/tasks/roadmap_refine_reply.md").read_text(encoding="utf-8")
    deferred_bullet = next(line for line in reply.splitlines() if line.startswith("- `deferred`"))
    guide = Path("docs/roadmap/refine.md").read_text(encoding="utf-8")
    assert all(
        f"`{name}`" in deferred_bullet
        for name in ("problem", "why_deferred", "acceptance_criteria")
    )
    assert all(
        heading in guide for heading in ("## Problem", "## Why deferred", "## Acceptance criteria")
    )


# ── The plan ──────────────────────────────────────────────────────────────────


def test_deferred_a_complete_proposal_plans_one_new_issue_for_each_part(
    store: _Store, git_repo: Path
) -> None:
    intake = _Intake()

    plan = _plan(store, git_repo, intake=intake)

    (refined,) = plan.refined_items
    subjects = [deferral.plan.decisions[0].subject for deferral in refined.deferred]
    assert (
        refined.is_ready,
        refined.next_step,
        [subject.title for subject in subjects],
        [subject.body.splitlines()[0] for subject in subjects],
        "`@someone`" in subjects[1].body,
        intake.titles,
        store.order,
    ) == (
        True,
        NextStep.READY,
        [_STORAGE.title, _EXPORT.title],
        ["Split from #1.", "Split from #1."],
        True,
        [_STORAGE.title, _EXPORT.title],
        [],
    )


def test_deferred_an_item_with_an_open_question_plans_no_new_issue(
    store: _Store, git_repo: Path
) -> None:
    open_question = QuestionAnswer(question="Which store?", answer="Ask the owner.", kind="person")
    proposal = _PROPOSAL.model_copy(update={"key_questions": [open_question]})
    intake = _Intake()

    plan = _plan(store, git_repo, proposal, intake)

    (refined,) = plan.refined_items
    assert (refined.is_ready, refined.next_step, refined.deferred, intake.titles) == (
        False,
        NextStep.PERSON,
        (),
        [],
    )


def test_deferred_a_part_that_intake_cannot_place_keeps_the_item_waiting_on_a_person(
    store: _Store, git_repo: Path
) -> None:
    plan = _plan(store, git_repo, intake=_Intake(unusable=[_EXPORT.title]))
    apply_refine(store, plan)

    (refined,) = plan.refined_items
    assert (
        refined.is_ready,
        refined.next_step,
        refined.deferred,
        any(_EXPORT.title in detail for detail in refined.step_details),
        store.order,
        _status(store, 1),
    ) == (False, NextStep.PERSON, (), True, ["body #1"], "New")


def test_deferred_a_part_whose_text_looks_like_a_secret_keeps_the_item_waiting(
    store: _Store, git_repo: Path
) -> None:
    secret = DeferredPart(
        title="feat(roadmap): rotate the key",
        problem="The key must rotate.",
        why_deferred="The key ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8 must rotate.",
        acceptance_criteria=["The key is rotated."],
    )
    proposal = _PROPOSAL.model_copy(update={"deferred": [secret]})

    plan = _plan(store, git_repo, proposal)

    (refined,) = plan.refined_items
    assert (refined.is_ready, refined.next_step, refined.deferred) == (False, NextStep.PERSON, ())
    assert any(secret.title in detail for detail in refined.step_details)


def test_deferred_a_proposal_that_is_too_big_still_waits_for_a_split(
    store: _Store, git_repo: Path
) -> None:
    proposal = _PROPOSAL.model_copy(update={"fits_one_pr": False, "split_offs": ["a", "b"]})
    intake = _Intake()

    plan = _plan(store, git_repo, proposal, intake)

    (refined,) = plan.refined_items
    assert (refined.next_step, refined.is_ready, intake.titles) == (NextStep.SPLIT, False, [])


def test_deferred_a_proposal_with_no_part_makes_no_intake_call(
    store: _Store, git_repo: Path
) -> None:
    intake = _Intake()

    plan = _plan(store, git_repo, _PROPOSAL.model_copy(update={"deferred": []}), intake)

    (refined,) = plan.refined_items
    assert (refined.is_ready, refined.deferred, intake.titles) == (True, (), [])


def test_deferred_a_plan_that_is_not_applied_files_no_issue(store: _Store, git_repo: Path) -> None:
    issues_before = len(store.issues())

    plan = _plan(store, git_repo)

    assert (len(plan.refined_items[0].deferred), len(store.issues()), store.order) == (
        2,
        issues_before,
        [],
    )


# ── The writes ────────────────────────────────────────────────────────────────


def test_deferred_apply_files_the_parts_first_then_sets_the_item_ready_and_links_them(
    store: _Store, git_repo: Path
) -> None:
    plan = _plan(store, git_repo)

    applied = apply_refine(store, plan)

    new = [issue for issue in store.issues() if issue.number != 1]
    numbers = [issue.number for issue in new]
    refine_comments = [c.body for c in store.comments_on(1)]
    item = store.item(1)
    assert item is not None
    moved = f"### Moved to new items\n#{numbers[0]}, #{numbers[1]}\n"
    assert (
        applied.readied_count,
        _status(store, 1),
        [issue.title for issue in new],
        [issue.body.splitlines()[0] for issue in new],
        store.order,
        _record(store, 1, RefineRecordKey.DEFERRED),
        len(refine_comments),
        moved in store.read_issue_body(1),
        f"#{numbers[0]}" in refine_comments[0],
        _record(store, 1, RefineRecordKey.SECTION_HASH) == body_hashes(store.read_issue_body(1))[1],
        item.sub_issues,
        [issue.parent for issue in new],
    ) == (
        1,
        "Ready",
        [_STORAGE.title, _EXPORT.title],
        ["Split from #1.", "Split from #1."],
        [f"create {_STORAGE.title}", f"create {_EXPORT.title}", "body #1"],
        f"{numbers[0]},{numbers[1]}",
        1,
        True,
        False,
        True,
        0,
        [None, None],
    )


def test_deferred_a_failed_second_filing_records_the_first_and_leaves_the_item(
    store: _Store, git_repo: Path, caplog: pytest.LogCaptureFixture
) -> None:
    store.refuse_creation = {2}
    plan = _plan(store, git_repo)

    with caplog.at_level(logging.WARNING, logger="devops_cli.roadmap.refine.refine"):
        applied = apply_refine(store, plan)

    (first,) = [issue for issue in store.issues() if issue.number != 1]
    assert (
        applied.readied_count,
        _record(store, 1, RefineRecordKey.DEFERRED),
        store.order,
        store.read_issue_body(1),
        _status(store, 1),
        store.comments_on(1),
        any("deferred parts of #1" in r.getMessage() for r in caplog.records),
    ) == (0, str(first.number), [f"create {_STORAGE.title}"], "Make a report.", "New", [], True)


def test_deferred_a_later_round_files_only_the_parts_that_no_round_filed(
    store: _Store, git_repo: Path
) -> None:
    unrelated = store.seed_issue(
        "fix(cli): unrelated finished issue",
        body="Another area.",
        fields={ItemField.STATUS: "Ready", ItemField.PRIORITY: "P3-Low"},
    )
    store.refuse_creation = {2}
    apply_refine(store, _plan(store, git_repo))
    (first,) = [issue for issue in store.issues() if issue.number not in {1, unrelated}]
    store.refuse_creation = set()
    proposer_intake = _Intake()
    proposer = _Proposer(_PROPOSAL)

    from tests.support.roadmap_refine import ApprovingVerifier

    plan = plan_refine(
        store,
        repo=REPO,
        source=git_repo,
        item_number=1,
        model=proposer,
        intake_model=proposer_intake,
        verifier=ApprovingVerifier(),
    )
    apply_refine(store, plan)

    second = [issue for issue in store.issues() if issue.number not in {1, first.number, unrelated}]
    assert (
        '"deferred_issues": [\n  {\n   "number": ' + str(first.number) in proposer.prompts[0],
        proposer_intake.titles,
        proposer_intake.shortlists,
        [issue.title for issue in second],
        _record(store, 1, RefineRecordKey.DEFERRED),
        _status(store, 1),
    ) == (
        True,
        [_EXPORT.title],
        [[unrelated]],
        [_EXPORT.title],
        f"{first.number},{second[0].number}",
        "Ready",
    )


def test_deferred_reply_accepts_optional_repository_and_reply_form_documents_it() -> None:
    part = DeferredPart(
        title="feat(infra): update ingress",
        problem="Wait for another repo change.",
        why_deferred="Depends on homelab ingress update.",
        acceptance_criteria=["Ingress routes traffic cleanly."],
        repository="dan-petty/homelab",
    )
    reply_form = Path("src/devops_cli/ai/tasks/roadmap_refine_reply.md").read_text(encoding="utf-8")

    assert part.repository == "dan-petty/homelab"
    assert _STORAGE.repository == ""
    with pytest.raises(ValidationError) as raised:
        DeferredPart(
            title="feat(infra): bad repo",
            problem="Details.",
            why_deferred="Blocked on external repo.",
            acceptance_criteria=["Target repo is valid."],
            repository="not-a-repo",
        )
    assert raised.value.errors()[0]["loc"] == ("repository",)
    assert "`repository`" in reply_form
    assert "`<owner>/<name>`" in reply_form


def test_deferred_part_in_configured_target_repo_files_there_and_reads_back(
    store: _Store,
    git_repo: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target_repo = "dan-petty/homelab"
    target_store = _Store(repo=target_repo, is_private=True)
    target_store.seed_file(".github/labels.yml", LABELS_YML)
    monkeypatch.setattr(
        refine_module,
        "load_settings",
        lambda: Settings(service={"repos": [REPO, target_repo]}),
    )
    install_roadmap_store(
        lambda requested_repo, **_: target_store if requested_repo == target_repo else store
    )
    try:
        cross_part = DeferredPart(
            title="feat(infra): deploy DNS rule",
            problem="Requires homelab deployment.",
            why_deferred="Owned by homelab repository.",
            acceptance_criteria=["DNS rule is deployed."],
            repository=target_repo,
        )
        proposal = _PROPOSAL.model_copy(update={"deferred": [cross_part]})
        planned_repos: list[str] = []
        applied_repos: list[str] = []
        orig_plan = intake_replay.plan_intake
        orig_apply = refine_module.apply_intake

        def _spy_plan(target: Any, *, repo: str, **kwargs: Any) -> Any:
            planned_repos.append(repo)
            return orig_plan(target, repo=repo, **kwargs)

        def _spy_apply(target: Any, intake_plan: Any, *, repo: str, **kwargs: Any) -> Any:
            applied_repos.append(repo)
            return orig_apply(target, intake_plan, repo=repo, **kwargs)

        monkeypatch.setattr(intake_replay, "plan_intake", _spy_plan)
        monkeypatch.setattr(refine_module, "apply_intake", _spy_apply)

        plan = _plan(store, git_repo, proposal=proposal)
        applied = apply_refine(store, plan)

        filed = target_store.issues()
        assert len(filed) == 1
        token = f"{target_repo}#{filed[0].number}"
        item = store.item(1)
        assert item is not None
        assert (
            applied.readied_count,
            planned_repos,
            applied_repos,
            store.order,
            [issue.title for issue in filed],
            filed[0].body.splitlines()[0],
            _record(store, 1, RefineRecordKey.DEFERRED),
            f"### Moved to new items\n{token}\n" in store.read_issue_body(1),
        ) == (
            1,
            # The reads of the plan, its model calls and the plan that the unit writes.
            [target_repo] * 3,
            [target_repo],
            ["body #1"],
            [cross_part.title],
            f"Split from {REPO}#1.",
            token,
            True,
        )

        # Later round reads `<owner>/<name>#<n>` from the target store without filing again.
        recorded_list = refine_module._recorded_deferrals(store, item, repo=REPO)
        second_intake = _Intake()
        second_proposer = _Proposer(proposal)
        from tests.support.roadmap_refine import ApprovingVerifier

        second_plan = plan_refine(
            store,
            repo=REPO,
            source=git_repo,
            item_number=1,
            model=second_proposer,
            intake_model=second_intake,
            verifier=ApprovingVerifier(),
        )
        assert (
            len(recorded_list),
            recorded_list[0][1],
            second_intake.titles,
            second_plan.refined_items[0].deferred,
            cross_part.title in second_proposer.prompts[0],
            len(target_store.issues()),
        ) == (1, cross_part.title, [], (), True, 1)
    finally:
        reset_roadmap_store()


def test_deferred_part_in_unconfigured_target_repo_waits_with_refused_detail(
    store: _Store,
    git_repo: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target_repo = "dan-petty/homelab"
    monkeypatch.setattr(
        refine_module,
        "load_settings",
        lambda: Settings(service={"repos": [REPO]}),
    )
    intake_calls: list[str] = []
    monkeypatch.setattr(
        refine_module,
        "plan_intake",
        lambda *args, **kwargs: intake_calls.append(kwargs.get("repo", "")),
    )
    unconfigured = DeferredPart(
        title="feat(infra): update homelab",
        problem="Needs homelab change.",
        why_deferred="Owned by homelab repository.",
        acceptance_criteria=["Homelab is updated."],
        repository=target_repo,
    )
    proposal = _PROPOSAL.model_copy(update={"deferred": [unconfigured]})
    intake = _Intake()

    plan = _plan(store, git_repo, proposal=proposal, intake=intake)

    (refined,) = plan.refined_items
    assert (
        refined.is_ready,
        refined.next_step,
        refined.deferred,
        intake.titles,
        intake_calls,
        any(target_repo in d and unconfigured.title in d for d in refined.step_details),
    ) == (False, NextStep.PERSON, (), [], [], True)


def test_deferred_docs_state_target_repository_rule() -> None:
    refine_doc = Path("docs/roadmap/refine.md").read_text(encoding="utf-8")
    spec_doc = Path("openspec/specs/roadmap-refine/deferred-parts/spec.md").read_text(
        encoding="utf-8"
    )
    assert "repository" in refine_doc
    assert "Split from" in refine_doc
    assert "target repository" in refine_doc.lower() or "service.repos" in refine_doc
    assert "target repository" in spec_doc.lower()
    assert "service.repos" in spec_doc


def test_deferred_part_rejects_placeholder_repository_and_treats_own_repo_as_local(
    store: _Store,
    git_repo: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with pytest.raises(ValidationError) as raised:
        DeferredPart(
            title="feat(infra): placeholder repo",
            problem="Details.",
            why_deferred="Blocked on external repo.",
            acceptance_criteria=["Target repo is valid."],
            repository="TBD",
        )
    assert raised.value.errors()[0]["loc"] == ("repository",)

    monkeypatch.setattr(refine_module, "load_settings", lambda: Settings(service={"repos": []}))
    own_part = DeferredPart(
        title="feat(roadmap): own repo part",
        problem="Needs follow-up in own repo.",
        why_deferred="Separate scope.",
        acceptance_criteria=["Follow-up lands."],
        repository="Example/Roadmap",
    )
    proposal = _PROPOSAL.model_copy(update={"deferred": [own_part]})

    plan = _plan(store, git_repo, proposal=proposal)
    applied = apply_refine(store, plan)

    filed = [issue for issue in store.issues() if issue.number != 1]
    assert (
        applied.readied_count,
        len(filed),
        filed[0].body.splitlines()[0],
        _record(store, 1, RefineRecordKey.DEFERRED),
        f"### Moved to new items\n#{filed[0].number}\n" in store.read_issue_body(1),
    ) == (1, 1, "Split from #1.", str(filed[0].number), True)


def test_deferred_mixed_batch_with_unconfigured_repo_files_nothing(
    store: _Store,
    git_repo: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configured_repo = "Dan-Petty/Homelab"
    unconfigured_repo = "dan-petty/other"
    monkeypatch.setattr(
        refine_module,
        "load_settings",
        lambda: Settings(service={"repos": [REPO, configured_repo]}),
    )
    intake_calls: list[str] = []
    monkeypatch.setattr(
        refine_module,
        "plan_intake",
        lambda *args, **kwargs: intake_calls.append(kwargs.get("repo", "")),
    )
    first = DeferredPart(
        title="feat(infra): configured part",
        problem="Needs homelab change.",
        why_deferred="Owned by homelab.",
        acceptance_criteria=["Homelab updated."],
        repository="dan-petty/homelab",
    )
    second = DeferredPart(
        title="feat(infra): unconfigured part",
        problem="Needs other change.",
        why_deferred="Owned by other repo.",
        acceptance_criteria=["Other updated."],
        repository=unconfigured_repo,
    )
    proposal = _PROPOSAL.model_copy(update={"deferred": [first, second]})
    intake = _Intake()

    plan = _plan(store, git_repo, proposal=proposal, intake=intake)

    (refined,) = plan.refined_items
    assert (
        refined.is_ready,
        refined.next_step,
        refined.deferred,
        intake.titles,
        intake_calls,
        any(unconfigured_repo in d and second.title in d for d in refined.step_details),
    ) == (False, NextStep.PERSON, (), [], [], True)


def test_deferred_a_large_comparison_set_with_a_gateway_rate_limit_files_the_part(
    store: _Store, git_repo: Path, tmp_path: Path, web: WebFake, clock: ClockFake
) -> None:
    """A refine job files its deferred part over more than 10,000 comparison texts when the
    gateway permits 120 requests each minute: a gateway 429 waits one rate-limit window (#11229).
    """
    for index in range(10_500):
        store.seed_issue(
            f"fix(cli): closed item {index}",
            body=f"A closed comparison text {index}.",
            state=GitHubState.CLOSED,
            state_reason=CloseReason.NOT_PLANNED,
        )
    window = [clock.monotonic(), 0]

    def gateway(request: httpx2.Request) -> httpx2.Response:
        now = clock.monotonic()
        if now - window[0] >= 60.0:
            window[0], window[1] = now, 0
        window[1] += 1
        if window[1] > 120:
            return httpx2.Response(429, text="Rate limit exceeded: Limit type: requests")
        return gateway_reply(request)

    serve(web, gateway)
    config = gateway_config()
    config.gateway_concurrency = {"embedding": 1}
    recorder = _RecordingEmbedder(
        gateway_engine(
            config,
            disk_cache=EmbeddingDiskCache(tmp_path / "embeddings.db"),
            wait_for_rate_limit=True,
        )
    )
    intake = GatewayIntakeModel(config, embedder=recorder, client=_ProposalClient())
    proposal = _PROPOSAL.model_copy(update={"deferred": [_STORAGE]})
    from tests.support.roadmap_refine import ApprovingVerifier

    plan = plan_refine(
        store,
        repo=REPO,
        source=git_repo,
        item_number=1,
        model=_Proposer(proposal),
        intake_model=intake,
        verifier=ApprovingVerifier(),
    )
    applied = apply_refine(store, plan)

    filed = [issue for issue in store.issues() if issue.number > 10_501]
    assert (
        applied.readied_count,
        [issue.title for issue in filed],
        recorder.calls,
        clock.waits,
        f"### Moved to new items\n#{filed[0].number}\n" in store.read_issue_body(1),
    ) == (1, [_STORAGE.title], [(10_502, 10_502)], [60.0, 60.0], True)


# ── A part of another repository, with the token of a refine pod (#11230) ─────

TARGET = "example/infra"
_FOREIGN = DeferredPart(
    title="feat(infra): deploy the DNS rule",
    problem="The report needs a DNS rule.",
    why_deferred="The infra repository owns the rule.",
    acceptance_criteria=["The DNS rule is deployed."],
    repository=TARGET,
)


class _ScopedStore(_Store):
    """A roadmap whose writes to an issue that exists need a token that names its repository, as
    GitHub answers for a public repository: any installation token reads it and opens an issue
    there (#11230). `comment_error` fails each comment."""

    def __init__(self, repo: str, *, is_private: bool) -> None:
        super().__init__(repo=repo, is_private=is_private)
        self.repo = repo
        self.comment_error: Exception | None = None

    def _require_scope(self, action: str, number: int) -> None:
        if github_token() != f"ghs_{self.repo.partition('/')[2]}":
            raise GitHubScopeError(
                f"The GitHub token lacks `issues: write` to {action} #{number} in {self.repo} "
                "(gh: Resource not accessible by integration (HTTP 403)).",
                operation="roadmap.write",
            )

    def job_comment(self, target: CommentTarget, comment: JobComment) -> Any:
        self._require_scope("comment on", target.number)
        if self.comment_error is not None:
            raise self.comment_error
        return super().job_comment(target, comment)

    def set_field(self, item: Item, field: ItemField, value: str | None, **options: Any) -> None:
        self._require_scope("edit", item.number)
        super().set_field(item, field, value, **options)

    def set_marks(
        self,
        item: Item,
        marks: Mapping[Any, str | None],
        *,
        body: str | None = None,
        **options: Any,
    ) -> None:
        self._require_scope("edit", item.number)
        super().set_marks(item, marks, body=body, **options)


@pytest.fixture
def pod_stores(
    github_api: GitHubApiFake,
    config: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[_ScopedStore, _ScopedStore]]:
    """The stores of `REPO`, with one New item, and of `TARGET`, in a process with the settings of
    a refine pod for `REPO`: it holds the App's key, and `token_repository` names `REPO`. GitHub
    gives each exchange a token named after the one repository that the request names."""

    def mint(request: httpx2.Request) -> httpx2.Response | None:
        if not request.url.path.endswith("/access_tokens"):
            return None
        (name,) = json.loads(request.content)["repositories"]
        expires_at = (datetime.now(UTC) + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        return github_json({"token": f"ghs_{name}", "expires_at": expires_at}, status=201)

    github_api.serve(mint)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    config(
        service={
            "repos": [REPO, TARGET],
            "github_app": {
                "app_id": 1001,
                "installation_ids": {"example": 42},
                "slug": "devops-roadmap",
                "token_repository": REPO,
            },
        }
    )
    monkeypatch.setenv(CONST_GITHUB_APP_PRIVATE_KEY_ENV, pem)
    reset_github_session()
    item_store = _ScopedStore(REPO, is_private=True)
    target_store = _ScopedStore(TARGET, is_private=False)
    for each in (item_store, target_store):
        each.seed_file(".github/labels.yml", LABELS_YML)
    item_store.seed_issue(
        "feat(roadmap): a report",
        body="Make a report.",
        fields={ItemField.STATUS: "New", ItemField.PRIORITY: "P1-High"},
    )
    stores = {REPO: item_store, TARGET: target_store}
    install_roadmap_store(lambda requested, **_: stores[requested])
    yield item_store, target_store
    reset_roadmap_store()


def _run_unit(
    store: InMemoryRoadmapStore, git_repo: Path, *parts: DeferredPart
) -> tuple[RefineWriter, str]:
    """Refine item 1 as a refine pod does: `RefineWriter` writes the result of the item. The
    proposal defers `parts`, and intake writes a comment on each new issue, because its Priority
    is not P2-Medium. Return the writer and the request to the proposal model."""
    from tests.support.roadmap_refine import ApprovingVerifier

    writer = RefineWriter(store, REPO)
    proposer = _Proposer(_PROPOSAL.model_copy(update={"deferred": list(parts)}))
    plan_refine(
        store,
        repo=REPO,
        source=git_repo,
        item_number=1,
        model=proposer,
        intake_model=_Intake(priority="P3-Low"),
        verifier=ApprovingVerifier(),
        writer=writer,
    )
    return writer, proposer.prompts[0]


def test_deferred_a_foreign_part_gets_each_write_with_a_token_of_its_repository(
    pod_stores: tuple[_ScopedStore, _ScopedStore],
    git_repo: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    store, target_store = pod_stores

    with caplog.at_level(logging.INFO):
        writer, _ = _run_unit(store, git_repo, _FOREIGN)
    writer.raise_for_failures()

    (filed,) = target_store.issues()
    placed = target_store.item(filed.number)
    assert placed is not None
    (line,) = [each for each in result_fields(caplog) if each["job"] == "refine"]
    assert (
        placed.priority,
        len(target_store.comments_on(filed.number)),
        _record(store, 1, RefineRecordKey.DEFERRED),
        _status(store, 1),
        (line["result"], line["success"]),
    ) == ("P3-Low", 1, f"{TARGET}#{filed.number}", "Ready", ("ready", "true"))


@pytest.mark.parametrize("outside", ["example/private", "other-org/web"])
def test_deferred_a_recorded_issue_outside_service_repos_gets_no_token_of_its_repository(
    pod_stores: tuple[_ScopedStore, _ScopedStore], git_repo: Path, outside: str
) -> None:
    """A collaborator can write any reference in the record. The read of an issue outside
    `service.repos` keeps the token of the item, so GitHub hides a private issue, and an owner with
    no installation ends no round (#11230)."""
    store, target_store = pod_stores
    tokens: list[str] = []

    class _OutsideStore(_ScopedStore):
        def issue(self, number: int, *, fresh: bool = False) -> None:
            tokens.append(github_token())

    stores = {REPO: store, TARGET: target_store, outside: _OutsideStore(outside, is_private=True)}
    install_roadmap_store(lambda requested, **_: stores[requested])
    item = store.item(1)
    assert item is not None
    store.set_marks(item, {RefineRecordKey.DEFERRED: f"{outside}#7"})

    writer, _ = _run_unit(store, git_repo)
    writer.raise_for_failures()

    assert (set(tokens), _status(store, 1)) == ({f"ghs_{REPO.partition('/')[2]}"}, "Ready")


def test_deferred_a_refused_comment_records_the_new_issue_and_fails_the_unit(
    pod_stores: tuple[_ScopedStore, _ScopedStore],
    git_repo: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """GitHub refuses the comment on the new issue. The item records the issue and the unit fails.
    The next unit names the issue to the model, files no second one and sets the item Ready."""
    store, target_store = pod_stores
    target_store.comment_error = GitHubScopeError(
        "The GitHub token lacks `issues: write` (HTTP 403).", operation="roadmap.write"
    )

    with caplog.at_level(logging.INFO):
        writer, _ = _run_unit(store, git_repo, _FOREIGN)

    with pytest.raises(RoadmapRefineError) as raised:
        writer.raise_for_failures()
    (filed,) = target_store.issues()
    (line,) = [each for each in result_fields(caplog) if each["job"] == "refine"]
    checked_in = CheckoutResult.model_validate_json(
        _record(store, 1, RefineRecordKey.JOB_RESULT) or ""
    )
    assert (
        raised.value.failed_items,
        (line["result"], line["success"], line["class"]),
        checked_in.result,
        _record(store, 1, RefineRecordKey.JOB),
        _record(store, 1, RefineRecordKey.DEFERRED),
        store.read_issue_body(1),
        _status(store, 1),
    ) == (
        (1,),
        ("error", "false", "ci_infra"),
        "error",
        None,
        f"{TARGET}#{filed.number}",
        "Make a report.",
        "New",
    )

    retry, request = _run_unit(store, git_repo, _FOREIGN)
    retry.raise_for_failures()

    assert (
        f'"repository": "{TARGET}",\n   "title": "{_FOREIGN.title}"' in request,
        [issue.number for issue in target_store.issues()],
        _record(store, 1, RefineRecordKey.DEFERRED),
        _status(store, 1),
    ) == (True, [filed.number], f"{TARGET}#{filed.number}", "Ready")


def test_deferred_the_record_names_the_new_issue_when_a_rate_limit_ends_the_filing(
    pod_stores: tuple[_ScopedStore, _ScopedStore], git_repo: Path
) -> None:
    """A rate limit ends the filing at once, so only a record that refine writes before the later
    writes of the issue names it."""
    store, target_store = pod_stores
    target_store.comment_error = GitHubRateLimitError(
        "API rate limit exceeded", operation="roadmap.write"
    )

    writer, _ = _run_unit(store, git_repo, _STORAGE, _FOREIGN)

    with pytest.raises(RoadmapRefineError) as raised:
        writer.raise_for_failures()
    (own,) = [issue for issue in store.issues() if issue.number != 1]
    (filed,) = target_store.issues()
    assert (
        raised.value.failed_items,
        _record(store, 1, RefineRecordKey.DEFERRED),
        _status(store, 1),
    ) == ((1,), f"{own.number},{TARGET}#{filed.number}", "New")


def test_deferred_a_round_writes_the_next_item_after_an_item_with_an_unfiled_part(
    store: _Store, git_repo: Path
) -> None:
    """`devops roadmap refine --confirm` leaves the item whose part it did not file, writes the
    other items of the round, and then names the item that it left."""
    from tests.support.roadmap_refine import ApprovingVerifier

    second = store.seed_issue(
        "feat(roadmap): a second report",
        body="Make a second report.",
        fields={ItemField.STATUS: "New", ItemField.PRIORITY: "P2-Medium"},
    )
    plan = plan_refine(
        store,
        repo=REPO,
        source=git_repo,
        limit=2,
        model=_Proposer(_PROPOSAL.model_copy(update={"deferred": [_STORAGE]})),
        intake_model=_Intake(),
        verifier=ApprovingVerifier(),
    )
    store.refuse_creation = {1}

    applied = apply_refine(store, plan)

    assert (
        applied.unwritten,
        applied.readied_count,
        _status(store, 1),
        _status(store, second),
    ) == (
        (1,),
        1,
        "New",
        "Ready",
    )
