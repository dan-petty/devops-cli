"""The refine unit on its five phases (#10265): `agent` and `judge` hold the model key and reach no
GitHub, and `prepare`, `read` and `publish` hold the App key and ask no model. Each test runs the
command of a phase, as its container does."""

from __future__ import annotations

import inspect
import json
import re
from collections.abc import Callable, Sequence
from itertools import count
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from devops_cli.ai.client.models import AIClientError, AICredentialsError
from devops_cli.config.constants import (
    CONST_GITHUB_AGENT_REFUSED_ENV,
    CONST_ROADMAP_PHASE_JSON_MAX_BYTES,
    CONST_ROADMAP_STATUS_READY,
)
from devops_cli.config.settings import Settings
from devops_cli.exceptions.git import GitHubNotAnIssueError, GitHubOperationError
from devops_cli.exceptions.roadmap import PhaseOutputError
from devops_cli.roadmap.intake.intake_model import ModelProposal
from devops_cli.roadmap.phases.names import RefinePhase
from devops_cli.roadmap.refine import refine, refine_phases, unit_writes
from devops_cli.roadmap.refine.refine import DeferredPart
from devops_cli.roadmap.refine.unit_writes import REFUSED_WRITES, UNIT_WRITE_CAPS, UnitWrites
from devops_cli.roadmap.stage.stage_eval_cases import DefectType, Severity
from devops_cli.roadmap.stage.stage_verify import Finding, Locator, PlanPart, Verification
from devops_cli.roadmap.stores.comment_registry import CommentJob, CommentTarget
from devops_cli.roadmap.stores.store import (
    ItemField,
    JobComment,
    RefineRecordKey,
    RoadmapStore,
    install_roadmap_store,
)
from tests.support.fakes.model import ModelAnswer
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_job_result import stderr_result_fields
from tests.support.roadmap_refine import (
    PLACED,
    QUESTION,
    READY,
    REPO,
    SPLIT,
    proposal_calls,
    require_item,
    seed_item,
)

if TYPE_CHECKING:
    from tests.support.fakes.model import ModelFake

pytestmark = pytest.mark.usefixtures("keyring_store")

TARGET = "example/infra"
PREPARE, AGENT, READ, JUDGE, PUBLISH = RefinePhase
DRAFT = Path("out/draft.json")
VERDICT = Path("verdict/review.json")
_PART = DeferredPart(
    title="feat(roadmap): decide the storage",
    problem="The storage backend is undecided.",
    why_deferred="The storage needs a decision of the owner.",
    acceptance_criteria=["The storage backend is named."],
)
DEFERRED = READY.model_copy(update={"deferred": [_PART]})
GAP = Verification(
    findings=[
        Finding(
            type=DefectType.FALSE_PREMISE,
            severity=Severity.MAJOR,
            where=Locator(part=PlanPart.PROPOSAL, section="problem_statement"),
            problem="The item has a design.",
            quote="The item needs a design.",
        )
    ]
)


@pytest.fixture(autouse=True)
def _rounds_exchange_files() -> None:
    """Keep the engine as it is, for the conftest of this folder replaces it. These tests run the
    phases themselves, so no write goes through a capped store that the tests made."""


class _Unit:
    """The unit of one item: `run` runs the command of a phase on the run folder of the unit."""

    def __init__(self, cli: Callable[..., Any], source: Path, folder: Path, item: int) -> None:
        self._cli, self._source, self.folder, self.item = cli, source, folder, item

    def command(self, *extra: str) -> list[str]:
        argv = ["roadmap", "refine", "--repo", REPO, "--source", str(self._source)]
        return [*argv, "--job-item", str(self.item), "--confirm", *extra]

    def run(self, phase: RefinePhase) -> Any:
        return self._cli(self.command("--phase", phase, "--work", str(self.folder)))

    def run_all(self, phases: Sequence[RefinePhase] = tuple(RefinePhase)) -> list[int]:
        return [self.run(phase).exit_code for phase in phases]


@pytest.fixture
def unit_of(cli: Callable[..., Any], git_repo: Path, tmp_path: Path) -> Callable[[int], _Unit]:
    """Each unit has a run folder of its own, as each pod has."""
    folders = (tmp_path / f"run-{number}" for number in count(1))
    return lambda item: _Unit(cli, git_repo, next(folders), item)


@pytest.fixture
def item(store: InMemoryRoadmapStore) -> int:
    store.seed_visibility(is_private=True)
    return seed_item(store, "New", "P1-High")


class _IntakeModel:
    """An intake model that places each candidate, and counts its calls."""

    def __init__(self) -> None:
        self.calls = 0

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [[1.0, float(index)] for index, _ in enumerate(texts)]

    def propose(self, request: Any) -> ModelProposal:
        self.calls += 1
        return ModelProposal(
            type="type/feature",
            type_reason="it adds a capability.",
            priority="P2-Medium",
            priority_reason="useful, not urgent.",
            value="Medium",
            value_reason="it helps maintainers.",
            effort="Low",
            effort_reason="one module.",
        )


@pytest.fixture
def intake_model(monkeypatch: pytest.MonkeyPatch, store: InMemoryRoadmapStore) -> _IntakeModel:
    model = _IntakeModel()
    labels = Path(".github/labels.yml").read_text(encoding="utf-8")
    store.seed_file(".github/labels.yml", labels)
    monkeypatch.setattr(refine, "build_intake_model", lambda *_a, **_k: model)
    monkeypatch.setattr(refine_phases, "build_intake_model", lambda *_a, **_k: model)
    return model


def _review(model_fake: ModelFake, answer: Any) -> None:
    """Give the review call `answer`, as the review prompt holds the plan and the body."""
    model_fake.route(lambda prompt: '"plan"' in prompt and "judge_findings" not in prompt, answer)


# ── The containers with the model key ─────────────────────────────────────────────────────


@pytest.mark.parametrize("name", CONST_GITHUB_AGENT_REFUSED_ENV)
@pytest.mark.parametrize("phase", [AGENT, JUDGE])
def test_a_model_phase_stops_before_its_model_call_when_it_holds_a_github_credential(
    item: int,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    unit_of: Callable[[int], _Unit],
    monkeypatch: pytest.MonkeyPatch,
    phase: RefinePhase,
    name: str,
) -> None:
    unit = unit_of(item)
    model_fake.answer(READY)
    before = list(RefinePhase)[: list(RefinePhase).index(phase)]
    assert unit.run_all(before) == [0] * len(before)
    calls = len(model_fake.calls)
    monkeypatch.setenv(name, "a-credential")

    result = unit.run(phase)

    output = unit.folder / (DRAFT if phase is AGENT else VERDICT)
    assert (result.exit_code, len(model_fake.calls) - calls, output.exists()) == (1, 0, False)
    assert name in result.output


def test_only_the_model_phases_ask_a_model_and_only_the_other_phases_open_github(
    item: int,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    intake_model: _IntakeModel,
    unit_of: Callable[[int], _Unit],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A round with a proposal, a review and a deferred part: its model calls are all in `agent`
    and `judge`, and these open no roadmap and no GitHub session."""
    opened: list[str] = []

    def open_store(repo: str, **_: Any) -> InMemoryRoadmapStore:
        opened.append(repo)
        return store

    monkeypatch.setattr("devops_cli.roadmap.stores.store.get_roadmap_store", open_store)

    def no_session(*_a: Any, **_k: Any) -> Any:
        raise AssertionError("A phase of this test opened a GitHub session")

    monkeypatch.setattr("devops_cli.github.session.get_github_session", no_session)
    model_fake.answer(DEFERRED)
    unit, seen = unit_of(item), {}
    for phase in RefinePhase:
        opened.clear()
        before = len(model_fake.calls) + intake_model.calls
        result = unit.run(phase)
        asked = len(model_fake.calls) + intake_model.calls - before
        seen[phase.value] = (result.exit_code, asked, bool(opened))

    assert seen == {
        "prepare": (0, 0, True),
        "agent": (0, 1, False),
        "read": (0, 0, True),
        "judge": (0, 2, False),
        "publish": (0, 0, True),
    }
    assert require_item(store, item).status == CONST_ROADMAP_STATUS_READY


def test_the_phases_after_prepare_do_nothing_for_an_item_that_the_rules_make_wait(
    store: InMemoryRoadmapStore, model_fake: ModelFake, unit_of: Callable[[int], _Unit]
) -> None:
    store.seed_visibility(is_private=True)
    outside = store.seed_issue(
        "Outside",
        body="Body outside",
        fields={ItemField.PRIORITY: "P1-High", ItemField.STATUS: "New"},
        author_association="NONE",
    )
    unit = unit_of(outside)

    assert unit.run_all() == [0] * 5
    assert (len(model_fake.calls), len(store.comments_on(outside))) == (0, 1)
    assert not (unit.folder / "out").exists()
    assert not (unit.folder / "verdict").exists()


@pytest.mark.parametrize("stage", ["read_round", "decide_round", "finish_round"])
def test_an_issue_that_is_gone_during_the_unit_ends_it_with_no_write(
    item: int,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    unit_of: Callable[[int], _Unit],
    monkeypatch: pytest.MonkeyPatch,
    stage: str,
) -> None:
    """A person can move or delete the issue while the unit runs. A round leaves such an item, and
    the unit exits 0 in each phase after it (#7337)."""

    def gone(*_a: Any, **_k: Any) -> Any:
        raise GitHubNotAnIssueError(REPO, item, operation="roadmap.item")

    monkeypatch.setattr(refine, stage, gone)
    model_fake.answer(READY)

    assert unit_of(item).run_all() == [0] * 5
    assert require_item(store, item).status == "New"
    assert store.read_issue_body(item) == "Body P1-High"
    assert store.comments_on(item) == []


# ── The same result as one process ────────────────────────────────────────────────────────


def _outside_times(text: Any) -> str:
    """`text` without its times and without the name of the unit, which each run makes new."""
    timed = re.sub(r"\d{4}-\d\d-\d\dT[\d:.]+(\+00:00|Z)?", "<time>", str(text))
    return re.sub(r"(devops-cli-refine-roadmap-\d+)-[0-9a-f]{10}", r"\1-<run>", timed)


def _left(store: InMemoryRoadmapStore) -> dict[str, Any]:
    """Each job write in its order, and each issue as the round left it, without the times."""
    return {
        "writes": [_outside_times(write) for write in store.job_writes()],
        "issues": {
            issue.number: (
                issue.title,
                _outside_times(store.read_issue_body(issue.number)),
                sorted(issue.labels),
                [_outside_times(comment.body) for comment in store.comments_on(issue.number)],
            )
            for issue in store.issues()
        },
    }


@pytest.mark.parametrize(
    ("proposal", "review", "exit_code"),
    [
        pytest.param(READY, None, 0, id="ready"),
        pytest.param(READY, GAP, 0, id="review-finds-a-gap"),
        pytest.param(DEFERRED, None, 0, id="deferred-part"),
        pytest.param(QUESTION, None, 0, id="person-question"),
        pytest.param(SPLIT, None, 0, id="too-big"),
        pytest.param(AIClientError("the gateway timed out"), None, 1, id="draft-fails"),
        pytest.param(AICredentialsError("HTTP 401"), None, 10, id="draft-key-refused"),
        pytest.param(READY, AIClientError("the gateway timed out"), 1, id="review-fails"),
        pytest.param(READY, AICredentialsError("HTTP 401"), 10, id="review-key-refused"),
    ],
)
def test_the_phases_leave_the_roadmap_as_one_process_leaves_it(
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    intake_model: _IntakeModel,
    unit_of: Callable[[int], _Unit],
    cli: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    proposal: Any,
    review: Any,
    exit_code: int,
) -> None:
    """Two units for two equal repositories: the first in one process, the second on the phases.
    The prompts, the writes in their order and the result of each issue are equal."""
    other = InMemoryRoadmapStore(repo=REPO)
    other.seed_file(".github/labels.yml", Path(".github/labels.yml").read_text(encoding="utf-8"))
    for milestone in store.milestones():
        other.seed_milestone(milestone.title, due_on=milestone.due_on, state=milestone.state)
    left, prompts, exits = [], [], []
    for roadmap, on_phases in ((store, False), (other, True)):
        monkeypatch.setattr(
            "devops_cli.roadmap.stores.store.get_roadmap_store",
            lambda *_a, _roadmap=roadmap, **_k: _roadmap,
        )
        roadmap.seed_visibility(is_private=True)
        unit = unit_of(seed_item(roadmap, "New", "P1-High"))
        model_fake.reset()
        model_fake.route(lambda prompt: "judge_findings" in prompt, proposal)
        _review(model_fake, review or Verification(findings=[]))
        if on_phases:
            exits.append(max(unit.run_all()))
        else:
            exits.append(cli(unit.command()).exit_code)
        left.append(_left(roadmap))
        prompts.append([(call.system, _outside_times(call.prompt)) for call in model_fake.calls])

    assert exits == [exit_code, exit_code]
    assert prompts[1] == prompts[0]
    assert left[1] == left[0]


@pytest.mark.parametrize("name", ["state.json", "decision.json"])
def test_publish_refuses_the_state_of_another_item(
    item: int,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    unit_of: Callable[[int], _Unit],
    name: str,
) -> None:
    unit = unit_of(item)
    model_fake.answer(READY)
    assert unit.run_all(tuple(RefinePhase)[:-1]) == [0] * 4
    _changed(item=99)(unit.folder / "state" / name)

    assert unit.run(PUBLISH).exit_code == 1
    assert require_item(store, item).status == "New"


def test_the_result_line_of_publish_holds_the_spend_of_the_model_phases(
    item: int,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    unit_of: Callable[[int], _Unit],
) -> None:
    model_fake.answer(
        ModelAnswer(content=READY.model_dump_json(), input_tokens=100, output_tokens=23)
    )
    unit = unit_of(item)
    assert unit.run_all(tuple(RefinePhase)[:-1]) == [0] * 4

    result = unit.run(PUBLISH)

    (line,) = [line for line in stderr_result_fields(result.stderr) if line["job"] == "refine"]
    assert (result.exit_code, line["tokens"], line["result"]) == (0, "123", "ready")


# ── The outputs of the model phases are data ──────────────────────────────────────────────


def _changed(**fields: Any) -> Callable[[Path], None]:
    def change(path: Path) -> None:
        path.write_text(json.dumps(json.loads(path.read_text()) | fields), encoding="utf-8")

    return change


def _no_answer(path: Path) -> None:
    given = json.loads(path.read_text())
    _changed(**{key: None for key in ("draft", "review") if key in given})(path)


def _linked(path: Path) -> None:
    kept = path.with_suffix(".kept")
    path.rename(kept)
    path.symlink_to(kept)


def _too_long(path: Path) -> None:
    path.write_text(path.read_text() + " " * CONST_ROADMAP_PHASE_JSON_MAX_BYTES, encoding="utf-8")


@pytest.mark.parametrize(
    "change",
    [
        pytest.param(_changed(item=99), id="another-item"),
        pytest.param(_changed(writes=[{"kind": "close", "item": 1}]), id="an-undeclared-kind"),
        pytest.param(_no_answer, id="no-answer"),
        pytest.param(_linked, id="a-link"),
        pytest.param(_too_long, id="too-long"),
        pytest.param(Path.unlink, id="no-file"),
    ],
)
@pytest.mark.parametrize("output", [DRAFT, VERDICT])
def test_an_output_that_is_not_the_answer_for_the_item_makes_no_write(
    item: int,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    unit_of: Callable[[int], _Unit],
    output: Path,
    change: Callable[[Path], None],
) -> None:
    """`read` checks the draft and `publish` checks the review. A file that the model phase could
    write in another form ends the unit, and the item keeps its text and its Status."""
    unit = unit_of(item)
    model_fake.answer(READY)
    until = 2 if output == DRAFT else 4
    assert unit.run_all(tuple(RefinePhase)[:until]) == [0] * until
    written = len(store.job_writes())
    change(unit.folder / output)

    result = unit.run(tuple(RefinePhase)[until])

    assert (result.exit_code, len(store.job_writes()) - written) == (1, 0), result.output
    assert require_item(store, item).status == "New"


@pytest.mark.parametrize(
    ("verdict", "findings"),
    [
        pytest.param("approved", ["The item has a design."], id="approved-with-a-finding"),
        pytest.param("refused", [], id="refused-with-no-finding"),
        pytest.param(None, [], id="no-verdict"),
    ],
)
def test_publish_refuses_a_verdict_that_does_not_agree_with_its_findings(
    item: int,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    unit_of: Callable[[int], _Unit],
    verdict: str | None,
    findings: list[str],
) -> None:
    """The judge approves a proposal only with no open finding. A review that says both would make
    the item Ready with the next step `retry`."""
    unit = unit_of(item)
    model_fake.answer(READY)
    assert unit.run_all(tuple(RefinePhase)[:-1]) == [0] * 4
    written = len(store.job_writes())
    _changed(review={"verdict": verdict, "findings": findings})(unit.folder / VERDICT)

    result = unit.run(PUBLISH)

    assert (result.exit_code, len(store.job_writes()) - written) == (1, 0), result.output
    assert require_item(store, item).status == "New"


# ── The writes of the unit ────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("phase", "stage"), [(READ, "decide_round"), (PUBLISH, "finish_round")], ids=["read", "publish"]
)
def test_a_phase_with_the_app_key_refuses_a_write_of_its_stage_to_another_item(
    item: int,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    unit_of: Callable[[int], _Unit],
    monkeypatch: pytest.MonkeyPatch,
    phase: RefinePhase,
    stage: str,
) -> None:
    """The phase gives its stage the capped store of the unit, so a stage that a draft or a review
    leads to another item writes nothing there."""
    other = store.seed_issue("Other", body="", fields={**PLACED, ItemField.STATUS: "New"})

    def strays(given: RoadmapStore, *_a: Any, **_k: Any) -> Any:
        given.set_field(require_item(store, other), ItemField.STATUS, "Ready")

    unit = unit_of(item)
    model_fake.answer(READY)
    before = tuple(RefinePhase)[: list(RefinePhase).index(phase)]
    assert unit.run_all(before) == [0] * len(before)
    monkeypatch.setattr(refine, stage, strays)

    assert unit.run(phase).exit_code == 1
    assert [require_item(store, number).status for number in (other, item)] == ["New", "New"]


@pytest.mark.parametrize(("phase", "kind"), [(READ, "set_marks"), (PUBLISH, "set_field")])
def test_a_phase_with_the_app_key_refuses_a_kind_of_write_above_its_cap(
    item: int,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    unit_of: Callable[[int], _Unit],
    monkeypatch: pytest.MonkeyPatch,
    phase: RefinePhase,
    kind: str,
) -> None:
    """The writer of the phase writes through the capped store too: `read` checks the item out in
    its marks, and `publish` sets its Status."""
    unit = unit_of(item)
    model_fake.answer(READY)
    before = tuple(RefinePhase)[: list(RefinePhase).index(phase)]
    assert unit.run_all(before) == [0] * len(before)
    written = len(store.job_writes())
    monkeypatch.setattr(unit_writes, "UNIT_WRITE_CAPS", dict(UNIT_WRITE_CAPS) | {kind: 0})

    assert unit.run(phase).exit_code == 1
    assert (len(store.job_writes()) - written, require_item(store, item).status) == (0, "New")


@pytest.mark.parametrize(
    ("cap", "result"),
    [
        pytest.param(2, (0, 1, 1, CONST_ROADMAP_STATUS_READY), id="in-the-cap"),
        pytest.param(1, (1, 1, 0, "New"), id="above-the-cap"),
    ],
)
def test_the_parts_of_each_repository_share_the_caps_of_the_unit(
    item: int,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    intake_model: _IntakeModel,
    unit_of: Callable[[int], _Unit],
    monkeypatch: pytest.MonkeyPatch,
    cap: int,
    result: tuple[int, int, int, str],
) -> None:
    """The item defers one part to its own repository and one to another repository. `publish`
    files both, and it files the second one in no repository when the cap allows one new issue."""
    infra = InMemoryRoadmapStore(repo=TARGET, is_private=True)
    infra.seed_file(".github/labels.yml", Path(".github/labels.yml").read_text(encoding="utf-8"))
    stores = {REPO: store, TARGET: infra}
    install_roadmap_store(lambda repo, **_: stores[repo])
    settings = Settings(service={"repos": [REPO, TARGET]})
    monkeypatch.setattr(refine, "load_settings", lambda: settings)
    foreign = _PART.model_copy(
        update={"title": "feat(infra): make the volume", "repository": TARGET}
    )
    monkeypatch.setattr(
        unit_writes, "UNIT_WRITE_CAPS", dict(UNIT_WRITE_CAPS) | {"create_issue": cap}
    )
    model_fake.answer(READY.model_copy(update={"deferred": [_PART, foreign]}))
    unit, before = unit_of(item), len(store.issues())
    assert unit.run_all(tuple(RefinePhase)[:-1]) == [0] * 4

    exit_code = unit.run(PUBLISH).exit_code

    filed = len(store.issues()) - before
    status = require_item(store, item).status
    assert (exit_code, filed, len(infra.issues()), status) == result


def test_the_next_unit_writes_to_the_issue_that_a_stopped_unit_filed(
    item: int,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    intake_model: _IntakeModel,
    unit_of: Callable[[int], _Unit],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A unit stops after GitHub made the issue of its deferred part and before the item records
    it. The next unit finds the issue by its title and body, places it, files no second one and
    makes the item Ready (#2218)."""
    create = store.create_issue

    def stops_after(*args: Any, **kwargs: Any) -> Any:
        create(*args, **kwargs)
        raise GitHubOperationError("GitHub answered 502.", operation="roadmap.create_issue")

    model_fake.answer(DEFERRED, DEFERRED)
    before = {issue.number for issue in store.issues()}
    with monkeypatch.context() as stopping:
        stopping.setattr(store, "create_issue", stops_after)
        assert unit_of(item).run_all() == [0, 0, 0, 0, 1]
    (filed,) = [issue for issue in store.issues() if issue.number not in before]
    record = require_item(store, item).job_record
    assert (filed.title, record.get(RefineRecordKey.DEFERRED)) == (_PART.title, None)

    assert unit_of(item).run_all() == [0] * 5

    after = require_item(store, item)
    assert {issue.number for issue in store.issues()} == before | {filed.number}
    assert (after.status, after.job_record.get(RefineRecordKey.DEFERRED)) == (
        CONST_ROADMAP_STATUS_READY,
        str(filed.number),
    )


_WRITE_ARGS: dict[str, tuple[Any, ...]] = {
    "set_marks": ({RefineRecordKey.BODY_HASH: "x"},),
    "set_field": (ItemField.STATUS, "Ready"),
    "set_fields": ({ItemField.STATUS: "Ready"},),
}


def test_the_unit_refuses_a_write_to_another_item(store: InMemoryRoadmapStore) -> None:
    own = store.seed_issue("Own", body="", fields=PLACED)
    other = store.seed_issue("Other", body="", fields=PLACED)
    unit = UnitWrites.of(store, own)
    before = len(store.job_writes())

    for kind, args in _WRITE_ARGS.items():
        with pytest.raises(PhaseOutputError, match=f"#{other} is not the item"):
            getattr(unit, kind)(require_item(store, other), *args)
    for call in (
        lambda: unit.set_title(other, "New title"),
        lambda: unit.label_issue(other, "bug"),
        lambda: unit.job_comment(CommentTarget.issue(other), JobComment(CommentJob.REFINE, "k")),
    ):
        with pytest.raises(PhaseOutputError, match=f"#{other} is not the item"):
            call()
    assert len(store.job_writes()) == before

    unit.set_field(require_item(store, own), ItemField.STATUS, "Ready")
    assert require_item(store, own).status == "Ready"


@pytest.mark.parametrize("kind", sorted(REFUSED_WRITES))
def test_the_unit_refuses_a_kind_of_write_that_it_does_not_declare(
    store: InMemoryRoadmapStore, kind: str
) -> None:
    own = store.seed_issue("Own", body="", fields=PLACED)
    with pytest.raises(PhaseOutputError, match="does not declare"):
        getattr(UnitWrites.of(store, own), kind)(own)


def test_the_unit_writes_to_an_issue_that_it_filed_and_stops_at_each_cap(
    store: InMemoryRoadmapStore,
) -> None:
    own = store.seed_issue("Own", body="", fields=PLACED)
    unit = UnitWrites.of(store, own)
    filed = [unit.create_issue(f"Part {n}", "text").number for n in range(3)]
    unit.set_title(filed[0], "A part")

    with pytest.raises(PhaseOutputError, match="made 3 of them already"):
        unit.create_issue("Part 4", "text")
    assert "A part" in [issue.title for issue in store.issues()]


def test_each_write_of_the_store_is_declared_or_refused() -> None:
    """A new write of `RoadmapStore` must get a decision here, or the unit would pass it on as a
    read. The names of the reads are the ones that change nothing on GitHub."""
    verbs = "add|close|comment|create|delete|edit|job|label|lock|move|person|post|remove|reopen"
    write = re.compile(rf"^({verbs}|set|transfer|unlabel|update|write)(_|$)")
    named = {name for name, _ in inspect.getmembers(RoadmapStore, callable) if write.match(name)}
    assert named - {"label_changes"} == set(UNIT_WRITE_CAPS) | REFUSED_WRITES
    assert not set(UNIT_WRITE_CAPS) & REFUSED_WRITES


# ── The options of the command ────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "options",
    [
        ["--job-item", "1", "--confirm", "--phase", "agent"],
        ["--job-item", "1", "--confirm", "--work", "run"],
        ["--job-item", "1", "--phase", "agent", "--work", "run"],
        ["--item", "1", "--confirm", "--phase", "agent", "--work", "run"],
    ],
)
def test_a_phase_needs_its_run_folder_the_job_item_and_confirm(
    cli: Callable[..., Any], model_fake: ModelFake, options: list[str]
) -> None:
    result = cli(["roadmap", "refine", "--repo", REPO, *options])

    assert (result.exit_code, len(model_fake.calls)) == (1, 0)
    assert "--phase" in result.output


def test_prepare_gives_the_other_phases_the_same_proposal_input(
    item: int,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    unit_of: Callable[[int], _Unit],
) -> None:
    """A change of the item after `prepare` does not change the prompt of `agent`."""
    unit = unit_of(item)
    model_fake.answer(READY)
    assert unit.run(PREPARE).exit_code == 0
    store.as_actor("alice").write_issue_body(item, "Body P1-High, edited")
    assert unit.run(AGENT).exit_code == 0

    (call,) = proposal_calls(model_fake)
    assert "edited" not in call.prompt
