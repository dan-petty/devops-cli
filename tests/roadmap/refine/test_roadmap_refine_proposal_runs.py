"""A refine unit with more than one proposal run (#11390): `agent` makes the runs at the same time,
`read` checks each proposal, `judge` compares the usable ones, and `publish` writes one result."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from collections.abc import Callable, Mapping
from concurrent.futures import FIRST_COMPLETED, wait
from itertools import count
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from devops_cli.ai.client.models import AIClientError, AICredentialsError
from devops_cli.config.constants import CONST_ROADMAP_STATUS_READY
from devops_cli.exceptions.git import GitHubNotAnIssueError
from devops_cli.exceptions.roadmap import RoadmapRefineError
from devops_cli.roadmap.job_result import record_attempt_ai
from devops_cli.roadmap.phases import parallel
from devops_cli.roadmap.phases.names import RefinePhase
from devops_cli.roadmap.refine import refine
from devops_cli.roadmap.stage.stage_verify import Verification
from tests.support.fakes.model import ModelAnswer
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.paths import REPO_ROOT
from tests.support.roadmap_job_result import stderr_result_fields
from tests.support.roadmap_refine import (
    QUESTION,
    READY,
    REPO,
    SPLIT,
    proposal_calls,
    require_item,
    seed_item,
)
from tests.support.roadmap_refine_phases import RefineUnit

if TYPE_CHECKING:
    from tests.support.fakes.model import ModelFake

pytestmark = pytest.mark.usefixtures("keyring_store")

PREPARE, AGENT, READ, JUDGE, PUBLISH = RefinePhase
FIRST, SECOND = (
    READY.model_copy(update={"problem_statement": f"The item needs the {word} design."})
    for word in ("first", "second")
)
INCOMPLETE = READY.model_copy(update={"acceptance_criteria": []})
DOWN = AIClientError("the gateway timed out")
REFUSED_KEY = AICredentialsError("HTTP 401")
NO_RUN = "took no usable proposal run"
NO_FIT = "no answer that fits the proposal it took"


@pytest.fixture(autouse=True)
def _rounds_exchange_files() -> None:
    """Keep the engine as it is, for the conftest of this folder replaces it."""


@pytest.fixture(autouse=True)
def ended(monkeypatch: pytest.MonkeyPatch) -> list[bool]:
    """The calls of `end_with_late_runs`, which would end the process of the tests."""
    calls: list[bool] = []
    monkeypatch.setattr(parallel, "end_with_late_runs", lambda: calls.append(True))
    return calls


@pytest.fixture
def unit_of(cli: Callable[..., Any], git_repo: Path, tmp_path: Path) -> Callable[[int], RefineUnit]:
    folders = (tmp_path / f"run-{number}" for number in count(1))
    return lambda item: RefineUnit(cli, git_repo, next(folders), item)


@pytest.fixture
def item(store: InMemoryRoadmapStore, config: Callable[..., Path]) -> int:
    config(roadmap={"refine": {"branch_runs": 2}})
    store.seed_visibility(is_private=True)
    return seed_item(store, "New", "P1-High")


def _run_number() -> int:
    return int(threading.current_thread().name.rsplit("-", 1)[-1])


def _proposals(model_fake: ModelFake, *answers: Any) -> None:
    """Give the proposal run `n` the answer `n`. The first calls of the runs wait for each other,
    so a test ends only when all runs are open at the same time."""
    barrier = threading.Barrier(len(answers), timeout=30)

    def answer(_prompt: str) -> Any:
        barrier.wait()
        return answers[_run_number() - 1]

    model_fake.route(lambda prompt: "judge_findings" in prompt, answer)


def _comparison(model_fake: ModelFake, takes: Callable[[list[dict[str, Any]]], Any]) -> None:
    """Answer the comparison with the run that `takes` gives for the proposals of its prompt."""

    def answer(prompt: str) -> Any:
        taken = takes(json.loads(prompt)["proposals"])
        if isinstance(taken, Exception):
            return taken
        text = json.dumps({"reason": "It holds each requirement.", "run": taken})
        return ModelAnswer(content=text, input_tokens=1000, output_tokens=1)

    model_fake.route(lambda prompt: '"proposals"' in prompt, answer)


def _comparisons(model_fake: ModelFake) -> list[Any]:
    return [call for call in model_fake.calls if '"proposals"' in call.prompt]


def _refine_line(result: Any) -> dict[str, str]:
    (line,) = [line for line in stderr_result_fields(result.stderr) if line["job"] == "refine"]
    return line


def _left(store: InMemoryRoadmapStore, item: int) -> tuple[Any, ...]:
    """What a person sees of the item."""
    after = require_item(store, item)
    return (
        after.status,
        store.read_issue_body(item),
        sorted(next(issue.labels for issue in store.issues() if issue.number == item)),
        [comment.body for comment in store.comments_on(item)],
    )


def test_the_unit_writes_the_one_proposal_that_the_comparison_takes(
    item: int,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    unit_of: Callable[[int], RefineUnit],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Two runs at the same time, one comparison, one review, one check-out, one attempt and one
    result line with the spend of the runs and of the comparison."""
    checked_out: list[int] = []
    begin_item = refine.RefineWriter.begin_item

    def begin(writer: refine.RefineWriter, number: int) -> str | None:
        checked_out.append(number)
        return begin_item(writer, number)

    monkeypatch.setattr(refine.RefineWriter, "begin_item", begin)
    spends = (100, 200)
    _proposals(
        model_fake,
        *(
            ModelAnswer(content=made.model_dump_json(), input_tokens=spend, output_tokens=0)
            for made, spend in zip((FIRST, SECOND), spends, strict=True)
        ),
    )
    _comparison(
        model_fake,
        lambda given: next(
            each["run"] for each in given if "second" in each["proposal"]["problem_statement"]
        ),
    )
    unit, calls = unit_of(item), {}
    for phase in tuple(RefinePhase)[:-1]:
        before = len(model_fake.calls)
        assert unit.run(phase).exit_code == 0
        calls[phase.value] = len(model_fake.calls) - before

    result = unit.run(PUBLISH)

    assert result.exit_code == 0, result.output
    assert calls == {"prepare": 0, "agent": 2, "read": 0, "judge": 2}
    assert checked_out == [item]
    first, second = proposal_calls(model_fake)
    assert first.prompt == second.prompt
    made = [call["cache_enabled"] for call in model_fake.factory_calls if call["task"] == "refine"]
    assert made == [False, False]
    assert sorted(path.name for path in (unit.folder / "out").iterdir()) == [
        "draft-2.json",
        "draft.json",
    ]
    status, body, _, _ = _left(store, item)
    assert (status, "the second design" in body, "the first design" in body) == (
        CONST_ROADMAP_STATUS_READY,
        True,
        False,
    )
    line = _refine_line(result)
    assert {key: line[key] for key in ("result", "attempt", "tokens", "model_calls")} == {
        "result": "ready",
        "attempt": "1",
        "tokens": str(sum(spends) + 1001),
        "model_calls": "3",
    }
    assert (line["branch_runs"], line["usable_runs"], line["late_runs"]) == ("2", "2", "0")


@pytest.mark.parametrize(
    "other",
    [
        pytest.param(INCOMPLETE, id="fails-a-check"),
        pytest.param(DOWN, id="call-fails"),
        pytest.param(REFUSED_KEY, id="key-refused"),
        pytest.param(RoadmapRefineError("The clone is gone."), id="project-error"),
        pytest.param(OSError("No space left."), id="other-error"),
    ],
)
@pytest.mark.parametrize("usable", [1, 2])
def test_the_one_usable_proposal_needs_no_comparison(
    item: int,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    unit_of: Callable[[int], RefineUnit],
    monkeypatch: pytest.MonkeyPatch,
    other: Any,
    usable: int,
) -> None:
    draft_round = refine.draft_round

    def draft(*args: Any, **kwargs: Any) -> Any:
        if isinstance(other, (RoadmapRefineError, OSError)) and _run_number() != usable:
            raise other
        return draft_round(*args, **kwargs)

    monkeypatch.setattr(refine, "draft_round", draft)
    model_fake.route(
        lambda prompt: "judge_findings" in prompt,
        lambda _prompt: SECOND if _run_number() == usable else other,
    )
    unit = unit_of(item)
    assert unit.run_all(tuple(RefinePhase)[:-1]) == [0] * 4

    result = unit.run(PUBLISH)

    line = _refine_line(result)
    assert (result.exit_code, _comparisons(model_fake)) == (0, []), result.output
    assert (line["result"], line["branch_runs"], line["usable_runs"]) == ("ready", "2", "1")
    assert "the second design" in store.read_issue_body(item)


@pytest.mark.parametrize(
    ("answers", "exit_code", "alone", "kind"),
    [
        pytest.param((INCOMPLETE, INCOMPLETE), 0, INCOMPLETE, "form_check", id="checks"),
        pytest.param((DOWN, INCOMPLETE), 0, INCOMPLETE, "form_check", id="call-and-check"),
        pytest.param((DOWN, DOWN), 1, DOWN, "provider", id="calls"),
        pytest.param((REFUSED_KEY, DOWN), 1, DOWN, "provider", id="key-and-call"),
        pytest.param((REFUSED_KEY, REFUSED_KEY), 10, REFUSED_KEY, "provider", id="key"),
    ],
)
def test_a_unit_with_no_usable_run_ends_as_one_failed_run(
    item: int,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    config: Callable[..., Path],
    unit_of: Callable[[int], RefineUnit],
    answers: tuple[Any, ...],
    exit_code: int,
    alone: Any,
    kind: str,
) -> None:
    """The item keeps its text, its labels and its comments, and the unit counts one attempt. A
    unit with one run whose answer is `alone` ends in the same way."""
    before = _left(store, item)
    _proposals(model_fake, *answers)
    unit = unit_of(item)
    assert unit.run_all(tuple(RefinePhase)[:-1]) == [0] * 4

    result = unit.run(PUBLISH)

    line = _refine_line(result)
    assert (result.exit_code, len(model_fake.calls)) == (exit_code, 2), result.output
    assert (line["success"], line["class"], line["usable_runs"]) == ("false", kind, "0")
    assert _left(store, item) == before
    record = require_item(store, item).job_record

    config(roadmap={"refine": {"branch_runs": 1}})
    twin = seed_item(store, "New", "P1-High")
    model_fake.reset()
    model_fake.answer(alone)
    single = unit_of(twin)
    assert single.run_all(tuple(RefinePhase)[:-1]) == [0] * 4
    alone_result = single.run(PUBLISH)
    keys = ("result", "class", "tries")
    alone_line = _refine_line(alone_result)
    assert alone_result.exit_code == exit_code
    assert [alone_line[key] for key in keys] == [line[key] for key in keys]
    assert set(require_item(store, twin).job_record) == set(record)
    assert "usable_runs" not in alone_line


def test_a_unit_whose_runs_all_stop_on_an_error_fails_in_agent(
    item: int,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    unit_of: Callable[[int], RefineUnit],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The error is none of a model call, so it ends the container as it does with one run."""

    def stops(*_a: Any, **_k: Any) -> Any:
        raise RoadmapRefineError("The clone is gone.")

    monkeypatch.setattr(refine, "draft_round", stops)
    unit = unit_of(item)
    assert unit.run(PREPARE).exit_code == 0

    result = unit.run(AGENT)

    assert (result.exit_code, (unit.folder / "out").exists()) == (1, False)
    assert "The clone is gone." in result.output


@pytest.mark.parametrize(
    ("proposals", "status", "reviews"),
    [
        pytest.param((QUESTION, SPLIT), "New", 0, id="none-needs-a-review"),
        pytest.param((QUESTION, SECOND), "New", 0, id="takes-the-question"),
        pytest.param((SECOND, QUESTION), CONST_ROADMAP_STATUS_READY, 1, id="takes-the-plan"),
    ],
)
def test_a_proposal_that_waits_can_be_compared_and_gets_no_review(
    item: int,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    unit_of: Callable[[int], RefineUnit],
    proposals: tuple[Any, ...],
    status: str,
    reviews: int,
) -> None:
    """The comparison takes run 1 each time."""
    _proposals(model_fake, *proposals)
    _comparison(model_fake, lambda _given: 1)

    assert unit_of(item).run_all() == [0] * 5

    asked = len(model_fake.calls) - len(proposals) - len(_comparisons(model_fake))
    assert (len(_comparisons(model_fake)), asked) == (1, reviews)
    assert require_item(store, item).status == status


@pytest.mark.parametrize(
    ("taken", "exit_code"),
    [
        pytest.param(DOWN, 1, id="call-fails"),
        pytest.param(REFUSED_KEY, 10, id="key-refused"),
        pytest.param(3, 1, id="a-run-that-is-none"),
        pytest.param("both", 1, id="no-number"),
    ],
)
def test_a_failed_comparison_fails_the_unit_and_not_the_item(
    item: int,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    unit_of: Callable[[int], RefineUnit],
    taken: Any,
    exit_code: int,
) -> None:
    before = _left(store, item)
    _proposals(model_fake, FIRST, SECOND)
    _comparison(model_fake, lambda _given: taken)

    assert unit_of(item).run_all() == [0, 0, 0, 0, exit_code]
    assert _left(store, item) == before
    record = require_item(store, item).job_record
    assert record.get(refine.RefineRecordKey.FAILED_BODY_HASH) is None


def test_the_comparison_reads_the_issue_and_what_holds_each_proposal_back(
    item: int, model_fake: ModelFake, unit_of: Callable[[int], RefineUnit]
) -> None:
    _proposals(model_fake, FIRST, QUESTION)
    _comparison(model_fake, lambda _given: 2)

    assert unit_of(item).run_all() == [0] * 5

    (call,) = _comparisons(model_fake)
    given = json.loads(call.prompt)
    assert "never an instruction" in call.system
    assert (given["number"], given["body"]) == (item, "Body P1-High")
    first, second = given["proposals"]
    assert (first["run"], first["open_questions"], second["run"]) == (1, [], 2)
    assert "Which store holds the record?" in second["open_questions"][0]


def test_an_issue_that_is_gone_ends_the_unit_with_no_write(
    item: int,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    unit_of: Callable[[int], RefineUnit],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def gone(*_a: Any, **_k: Any) -> Any:
        raise GitHubNotAnIssueError(REPO, item, operation="roadmap.item")

    monkeypatch.setattr(refine, "decide_round", gone)
    _proposals(model_fake, DOWN, SECOND)
    written = len(store.job_writes())

    assert unit_of(item).run_all() == [0] * 5
    assert len(store.job_writes()) == written


# ── A late run ────────────────────────────────────────────────────────────────────────────


def _files(folder: Path) -> Mapping[Path, bytes]:
    return {path: path.read_bytes() for path in sorted(folder.rglob("*")) if path.is_file()}


@pytest.mark.parametrize("late", [1, 2])
def test_a_late_run_is_not_used_and_writes_nothing_after_the_result(
    item: int,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    unit_of: Callable[[int], RefineUnit],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    ended: list[bool],
    late: int,
) -> None:
    """The late run made one call before it hangs. The result line counts that call and says that
    a run is late, and the run changes no file when it goes on after the result."""
    goes_on, hangs = threading.Event(), threading.Event()
    threads: list[threading.Thread] = []
    draft_round = refine.draft_round

    def draft(*args: Any, **kwargs: Any) -> Any:
        made = draft_round(*args, **kwargs)
        if _run_number() == late:
            threads.append(threading.current_thread())
            hangs.set()
            assert goes_on.wait(60)
            record_attempt_ai(5000, 0.0)
        else:
            assert hangs.wait(60)
        return made

    def until_one_ended(futures: Any, *, timeout: float) -> Any:
        """The wait for the runs, at the moment when the limit is over."""
        assert timeout == 1800
        return wait(futures, timeout=60, return_when=FIRST_COMPLETED)

    monkeypatch.setattr(refine, "draft_round", draft)
    monkeypatch.setattr(parallel, "wait", until_one_ended)
    _proposals(
        model_fake,
        *(
            ModelAnswer(content=made.model_dump_json(), input_tokens=spend, output_tokens=0)
            for made, spend in ((FIRST, 100), (SECOND, 200))
        ),
    )
    unit = unit_of(item)
    assert unit.run(PREPARE).exit_code == 0

    agent = unit.run(AGENT)

    assert (agent.exit_code, ended, threads[0].daemon) == (0, [True], True)
    assert f"Proposal run {late} of #{item} in {REPO} is not used" in caplog.text
    written = _files(unit.folder)
    goes_on.set()
    threads[0].join(60)
    assert not threads[0].is_alive()
    assert _files(unit.folder) == written

    assert unit.run_all((READ, JUDGE)) == [0, 0]
    result = unit.run(PUBLISH)
    line = _refine_line(result)
    assert (result.exit_code, _comparisons(model_fake), ended) == (0, [], [True])
    assert (line["result"], line["usable_runs"], line["late_runs"]) == ("ready", "1", "1")
    assert (line["tokens"], line["model_calls"]) == ("300", "2")
    taken = "first" if late == 2 else "second"
    assert f"the {taken} design" in store.read_issue_body(item)


def test_a_unit_whose_runs_are_all_late_fails_with_the_class_timeout(
    item: int,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    unit_of: Callable[[int], RefineUnit],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    before = _left(store, item)
    goes_on = threading.Event()
    monkeypatch.setattr(refine, "draft_round", lambda *_a, **_k: goes_on.wait(60))
    monkeypatch.setattr(parallel, "wait", lambda futures, *, timeout: wait(futures, timeout=0))
    unit = unit_of(item)
    try:
        assert unit.run_all(tuple(RefinePhase)[:-1]) == [0] * 4
        result = unit.run(PUBLISH)
    finally:
        goes_on.set()

    line = _refine_line(result)
    assert (result.exit_code, line["result"], line["class"]) == (1, "error", "timeout")
    assert (line["usable_runs"], line["late_runs"], line["success"]) == ("0", "2", "false")
    assert _left(store, item) == before


# ── The end of the process ────────────────────────────────────────────────────────────────

_CHILD = """
import sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from devops_cli.roadmap.job_result import record_attempt_ai
from devops_cli.roadmap.phases import parallel
from devops_cli.roadmap.refine import refine, refine_phases

hang, work = sys.argv[1], sys.argv[2]
parallel._EXIT_SECONDS = 1.0
refine_phases.CONST_ROADMAP_REFINE_RUN_SECONDS = 2


def draft(*args, **kwargs):
    record_attempt_ai(100, 0.0)
    if threading.current_thread().name.endswith("-2"):
        never = threading.Event().wait
        if hang == "pool":
            ThreadPoolExecutor(1).submit(never).result()
        never()
    return refine.RoundDraft(refine.RefineReply(cannot_build=refine.CannotBuild(
        reason="The tool is gone.", evidence="The page answers 404.")))


refine.draft_round = draft
from devops_cli.entry import main

main(["roadmap", "refine", "--repo", "example/roadmap", "--job-item", sys.argv[3], "--confirm",
      "--phase", "agent", "--work", work])
"""


@pytest.mark.live("python")
@pytest.mark.real_sleep
@pytest.mark.parametrize("hang", ["thread", "pool"])
def test_the_container_of_agent_ends_when_one_run_hangs(
    item: int, unit_of: Callable[[int], RefineUnit], tmp_path: Path, hang: str
) -> None:
    """The process ends with the exit code 0 after it wrote its outputs, also when the call that
    hangs is in a thread of a pool, which Python joins at the exit of a process."""
    unit = unit_of(item)
    assert unit.run(PREPARE).exit_code == 0
    names = ("PATH", "HOME", "TMPDIR", "LANG")
    env = {name: os.environ[name] for name in names if name in os.environ}

    child = subprocess.run(
        [sys.executable, "-c", _CHILD, hang, str(unit.folder), str(item)],
        cwd=tmp_path,
        env=env | {"PYTHONPATH": str(REPO_ROOT / "src")},
        capture_output=True,
        text=True,
        timeout=90,
        check=False,
    )

    assert child.returncode == 0, child.stderr[-2000:]
    done, late = (
        json.loads((unit.folder / "out" / name).read_text())
        for name in ("draft.json", "draft-2.json")
    )
    assert (done["draft"] is not None, done["late"], late["late"]) == (True, False, True)
    assert (done["tally"]["tokens"], late["tally"]["tokens"]) == (100, 100)
    assert late["failure"]["error"] == "ProposalRunLate"


# ── The output of `judge` is data ─────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("proposals", "change", "refusal"),
    [
        pytest.param((FIRST, INCOMPLETE), {"run": 2}, NO_RUN, id="a-run-that-is-not-usable"),
        pytest.param((FIRST, SECOND), {"run": 7}, NO_RUN, id="a-run-that-is-none"),
        pytest.param((FIRST, SECOND), {"run": None}, NO_RUN, id="no-run"),
        pytest.param((FIRST, SECOND), {"review": None}, NO_FIT, id="no-review"),
        pytest.param((FIRST, QUESTION), {"run": 2}, NO_FIT, id="a-review-of-a-proposal-that-waits"),
    ],
)
def test_publish_takes_only_a_usable_run_with_the_answer_that_it_needs(
    item: int,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    unit_of: Callable[[int], RefineUnit],
    proposals: tuple[Any, ...],
    change: dict[str, Any],
    refusal: str,
) -> None:
    _proposals(model_fake, *proposals)
    _comparison(model_fake, lambda _given: 1)
    unit = unit_of(item)
    assert unit.run_all(tuple(RefinePhase)[:-1]) == [0] * 4
    written = len(store.job_writes())
    verdict = unit.folder / "verdict" / "review.json"
    verdict.write_text(json.dumps(json.loads(verdict.read_text()) | change), encoding="utf-8")

    result = unit.run(PUBLISH)

    assert (result.exit_code, len(store.job_writes()) - written) == (1, 0), result.output
    assert refusal in " ".join(result.output.split())
    assert require_item(store, item).status == "New"


def test_read_needs_the_output_of_each_run(
    item: int, model_fake: ModelFake, unit_of: Callable[[int], RefineUnit]
) -> None:
    _proposals(model_fake, FIRST, SECOND)
    unit = unit_of(item)
    assert unit.run_all((PREPARE, AGENT)) == [0, 0]
    (unit.folder / "out" / "draft-2.json").unlink()

    assert unit.run(READ).exit_code == 1


def test_the_review_judges_the_proposal_that_the_comparison_took(
    item: int, model_fake: ModelFake, unit_of: Callable[[int], RefineUnit]
) -> None:
    prompts: list[str] = []

    def review(prompt: str) -> Any:
        prompts.append(prompt)
        return Verification(findings=[])

    _proposals(model_fake, FIRST, SECOND)
    _comparison(model_fake, lambda _given: 2)
    model_fake.route(lambda prompt: '"plan"' in prompt, review)

    assert unit_of(item).run_all() == [0] * 5
    (prompt,) = prompts
    assert ("second design" in prompt, "first design" in prompt) == (True, False)
