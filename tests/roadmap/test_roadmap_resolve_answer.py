"""The answer step of `devops roadmap resolve` (#4808): answers with verified sources only."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from devops_cli.config.constants import CONST_ROADMAP_RESOLVE_COMMENT_MARKER
from devops_cli.config.defaults import DEFAULT_ROADMAP_RESOLVE_RUN_CAP_USD
from devops_cli.config.settings import RoadmapResolveConfig
from devops_cli.roadmap.owner_question import frame_hash
from devops_cli.roadmap.resolve import (
    ClassifiedQuestion,
    QuestionClass,
    run_resolve,
    select_resolve_candidates,
)
from devops_cli.roadmap.resolve_answer import (
    AgentAnswerer,
    AnswerClass,
    AnswerReply,
    AnswerResult,
    AnswerSource,
    ProposedAnswer,
    Refutation,
    SourceKind,
    SpendCap,
    SpendCapReachedError,
    answer_item,
    last_answers_hash,
    post_check,
    verify_source,
)
from devops_cli.roadmap.resolve_measure import (
    GoldScore,
    GoldScoreProvenance,
    answer_model_name,
    gold_gate_problem,
    live_run_problem,
    useful_share,
)
from devops_cli.roadmap.stores.store import (
    Item,
    RefineRecordKey,
    ResolveRecordKey,
    install_roadmap_store,
)
from devops_cli.telemetry.instruments import ROADMAP_RESOLVE_ANSWERS_TOTAL
from tests.support.fakes.model import ModelFake
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_refine import (
    REFINE_HEAD_SHA,
    git_repo,  # noqa: F401
)
from tests.support.roadmap_refine import REPO as REFINE_REPO

REPO = "example/roadmap"
NOW = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)
ABSENT_PATH = "src/devops_cli/roadmap/absent.py:12"


@dataclass
class _Reader:
    """The sources at the pinned commit, as plain texts: files, comment pages and tool answers."""

    files: dict[str, str] = field(default_factory=dict)
    comments: dict[str, str] = field(default_factory=dict)
    commands: dict[tuple[str, tuple[tuple[str, str], ...]], str] = field(default_factory=dict)

    def file(self, path: str) -> str | None:
        return self.files.get(path)

    def comment(self, url: str) -> str | None:
        return self.comments.get(url)

    def command(self, tool: str, arguments: Mapping[str, str]) -> str | None:
        return self.commands.get((tool, tuple(sorted(arguments.items()))))


@dataclass
class _Answerer:
    """An answerer that gives one fixed reply and refutes the texts it names."""

    reply: AnswerReply | None = None
    refuted: set[str] = field(default_factory=set)
    asked: list[tuple[int, ...]] = field(default_factory=list)
    challenged: list[str] = field(default_factory=list)

    def answer(self, item: Item, questions: Sequence[ClassifiedQuestion]) -> AnswerReply | None:
        self.asked.append(tuple(range(len(questions))))
        return self.reply

    def refutes(self, answer: str, quotes: Sequence[str]) -> bool:
        self.challenged.append(answer)
        return answer in self.refuted


def _item(number: int = 7) -> Item:
    return Item(number=number, title="feat: a question", url=f"https://example.com/{number}")


def _question(text: str, question_class: QuestionClass, **extra: Any) -> ClassifiedQuestion:
    return ClassifiedQuestion(
        source="key_questions", text=text, question_class=question_class, **extra
    )


def _path_answer(
    ref: str, quote: str, answer_class: AnswerClass = AnswerClass.K_DOC
) -> AnswerReply:
    source = AnswerSource(kind=SourceKind.PATH, ref=ref, quote=quote)
    return AnswerReply(
        answers=(
            ProposedAnswer(
                question=0, answer_class=answer_class, answer="Use 30 s.", sources=(source,)
            ),
        )
    )


def test_a_path_that_is_absent_at_the_sha_drops_the_answer_and_frames_the_item() -> None:
    answers = answer_item(
        _item(),
        (_question("Which timeout applies?", QuestionClass.ANSWERABLE),),
        answerer=_Answerer(_path_answer(ABSENT_PATH, "TIMEOUT = 30")),
        reader=_Reader(),
    )

    (entry,) = answers.entries
    assert entry.result is AnswerResult.NO_SOURCE
    assert entry.answer is None
    assert answers.frame is not None
    assert answers.frame.question == "Which timeout applies?"


def test_a_path_line_that_holds_the_quote_is_a_verified_source() -> None:
    reader = _Reader(files={"src/app.py": "import os\nTIMEOUT = 30\n"})
    source = AnswerSource(kind=SourceKind.PATH, ref="src/app.py:2", quote="TIMEOUT = 30")

    verified = verify_source(source, reader)

    assert verified is not None
    assert verified.ref == "src/app.py:2"
    assert len(verified.digest) == 64
    assert verify_source(source.model_copy(update={"ref": "src/app.py:1"}), reader) is None
    assert verify_source(source.model_copy(update={"ref": "src/app.py:9"}), reader) is None
    assert verify_source(source.model_copy(update={"ref": "src/app.py"}), reader) is None
    assert verify_source(source.model_copy(update={"ref": "../app.py:2"}), reader) is None


def test_a_comment_source_needs_a_quote_that_the_comment_holds() -> None:
    url = "https://github.com/example/roadmap/issues/3#issuecomment-9"
    reader = _Reader(comments={url: "Owner decision 2026-11-13: keep the scope."})
    source = AnswerSource(kind=SourceKind.COMMENT, ref=url, quote="keep the   scope")

    assert verify_source(source, reader) is not None
    assert verify_source(source.model_copy(update={"quote": "drop the scope"}), reader) is None


def test_a_command_source_runs_a_read_only_tool_again_and_keeps_its_digest() -> None:
    arguments = {"text": "TIMEOUT"}
    reader = _Reader(
        commands={("search_code", (("text", "TIMEOUT"),)): "src/app.py:2:TIMEOUT = 30"}
    )
    source = AnswerSource(
        kind=SourceKind.COMMAND, ref="search_code", quote="TIMEOUT = 30", arguments=arguments
    )

    verified = verify_source(source, reader)

    assert verified is not None
    assert verified.ref == "search_code text=TIMEOUT"
    assert verify_source(source.model_copy(update={"ref": "run_shell"}), reader) is None


def test_an_owner_question_gets_the_owner_frame_and_no_answer() -> None:
    reader = _Reader(files={"src/app.py": "CAP = 0.10\n"})
    reply = AnswerReply(
        answers=(
            ProposedAnswer(
                question=0,
                answer_class=AnswerClass.K_BP,
                answer="Keep the cap at 0.10 USD.",
                sources=(
                    AnswerSource(kind=SourceKind.PATH, ref="src/app.py:1", quote="CAP = 0.10"),
                ),
            ),
        )
    )
    question = _question("Which spend cap applies?", QuestionClass.OWNER, owner_class="spend caps")

    answers = answer_item(_item(), (question,), answerer=_Answerer(reply), reader=reader)

    (entry,) = answers.entries
    assert entry.result is AnswerResult.FRAMED
    assert entry.answer is None
    assert answers.frame is not None
    assert answers.frame.recommendation == "Keep the cap at 0.10 USD."


def test_a_person_step_becomes_one_criterion_that_names_a_person() -> None:
    question = _question(
        "Pending a person: merge the pull request after the review.", QuestionClass.P_STEP
    )

    answers = answer_item(_item(), (question,), answerer=_Answerer(), reader=_Reader())

    (entry,) = answers.entries
    assert entry.result is AnswerResult.CRITERION
    assert entry.answer is not None
    assert entry.answer.startswith("Pending a person after the merge:")
    assert post_check(entry.answer) is None
    assert answers.frame is None


def test_a_live_proof_step_becomes_a_pending_agent_criterion() -> None:
    question = _question(
        "Pending a person: run devops prometheus query after the release.",
        QuestionClass.P_STEP,
    )

    answers = answer_item(_item(), (question,), answerer=_Answerer(), reader=_Reader())

    (entry,) = answers.entries
    assert entry.result is AnswerResult.CRITERION
    assert entry.answer is not None
    assert entry.answer.startswith("Pending an agent after the release:")
    assert "Pending a person after the merge" not in entry.answer
    assert post_check(entry.answer) is None


def test_owner_only_p_step_becomes_a_pending_person_criterion() -> None:
    """Owner-only `P_STEP` text keeps `Pending a person after the merge:` despite the command (#8988)."""
    question = _question(
        "Pending a person after the merge: run `devops infra onboard example --agent-access full --confirm`.",
        QuestionClass.P_STEP,
    )

    answers = answer_item(_item(), (question,), answerer=_Answerer(), reader=_Reader())

    (entry,) = answers.entries
    assert entry.result is AnswerResult.CRITERION
    assert entry.answer is not None
    assert entry.answer.startswith("Pending a person after the merge:")


def test_the_post_check_refuses_a_text_that_tells_an_agent_to_merge() -> None:
    assert post_check("Merge the pull request after the checks pass.") == "merges"
    assert post_check("A person merges the pull request after the checks pass.") is None
    assert post_check("Run `devops tf converge` for the ruleset.") is None
    assert post_check("An agent changes openspec/config.yaml in a pull request.") is None


def test_a_refused_answer_is_dropped_and_the_item_gets_the_frame() -> None:
    reader = _Reader(files={"docs/a.md": "Merge the pull request when green.\n"})
    reply = _path_answer("docs/a.md:1", "Merge the pull request when green.")
    reply = AnswerReply(
        answers=(reply.answers[0].model_copy(update={"answer": "Merge the pull request."}),)
    )

    answers = answer_item(
        _item(),
        (_question("Who merges?", QuestionClass.ANSWERABLE),),
        answerer=_Answerer(reply),
        reader=reader,
    )

    assert answers.entries[0].result is AnswerResult.REFUSED
    assert answers.frame is not None


def test_a_refuted_best_practice_answer_is_dropped_and_the_item_gets_the_frame() -> None:
    reader = _Reader(files={"docs/a.md": "Retry twice.\n"})
    answerer = _Answerer(
        _path_answer("docs/a.md:1", "Retry twice.", AnswerClass.K_BP), {"Use 30 s."}
    )

    answers = answer_item(
        _item(),
        (_question("How many retries?", QuestionClass.ANSWERABLE),),
        answerer=answerer,
        reader=reader,
    )

    assert answerer.challenged == ["Use 30 s."]
    assert answers.entries[0].result is AnswerResult.REFUTED
    assert answers.frame is not None


def test_a_document_answer_is_not_challenged_and_is_kept() -> None:
    reader = _Reader(files={"docs/a.md": "The timeout is 30 s.\n"})
    answerer = _Answerer(_path_answer("docs/a.md:1", "The timeout is 30 s."))

    answers = answer_item(
        _item(),
        (_question("Which timeout?", QuestionClass.ANSWERABLE),),
        answerer=answerer,
        reader=reader,
    )

    assert answerer.challenged == []
    (entry,) = answers.entries
    assert entry.result is AnswerResult.ANSWERED
    assert entry.answer_class is AnswerClass.K_DOC
    assert [source.ref for source in entry.sources] == ["docs/a.md:1"]
    assert answers.frame is None


def test_the_cap_check_refuses_a_call_that_takes_the_run_above_the_cap() -> None:
    cap = SpendCap(limit_usd=0.10, spent_usd=0.09)

    assert cap.allows(0.02) is False
    assert cap.allows(0.01) is True
    assert cap.spent_usd == 0.09


def test_a_run_at_the_cap_makes_no_model_call(git_repo: Path, model_fake: ModelFake) -> None:  # noqa: F811
    cap = SpendCap(limit_usd=0.10, spent_usd=0.09, largest_call_usd=0.02)
    answerer = AgentAnswerer(model=model_fake, source=git_repo, sha=REFINE_HEAD_SHA, cap=cap)

    with pytest.raises(SpendCapReachedError, match=r"above its cap of 0\.10 USD"):
        answerer.answer(_item(), (_question("Which timeout?", QuestionClass.ANSWERABLE),))

    assert cap.stopped is True
    assert model_fake.call_count == 0
    assert cap.spent_usd == 0.09


def test_the_spend_of_each_recorded_call_counts_against_the_cap() -> None:
    cap = SpendCap(limit_usd=0.10)

    cap.observe({"cost_usd": 0.04, "cached": False})
    cap.observe({"cost_usd": 0.5, "cached": True})

    assert cap.spent_usd == pytest.approx(0.04)
    assert cap.allows(0.04) is True
    assert cap.allows() is True
    cap.observe({"cost_usd": 0.04, "cached": False})
    assert cap.allows() is False


def test_the_answer_step_gives_its_agent_only_the_read_only_tools(
    git_repo: Path,  # noqa: F811
    model_fake: ModelFake,
) -> None:
    answerer = AgentAnswerer(
        model=model_fake, source=git_repo, sha=REFINE_HEAD_SHA, cap=SpendCap(limit_usd=0.10)
    )

    assert {tool.name for tool in answerer.tools.tools()} == {
        "search_code",
        "list_files",
        "read_file",
    }
    assert answerer.tools.web is False
    assert answerer.tools.pages is None


def test_the_agent_answerer_returns_the_reply_of_the_model(
    git_repo: Path,  # noqa: F811
    model_fake: ModelFake,
) -> None:
    model_fake.answer(_path_answer("src/sample.py:1", "def hello_world():"))
    model_fake.answer(Refutation(refuted=True, reason="The line names no timeout."))
    answerer = AgentAnswerer(
        model=model_fake, source=git_repo, sha=REFINE_HEAD_SHA, cap=SpendCap(limit_usd=0.10)
    )

    reply = answerer.answer(_item(), (_question("Which timeout?", QuestionClass.ANSWERABLE),))
    refuted = answerer.refutes("Use 30 s.", ("def hello_world():",))

    assert reply is not None
    assert reply.answers[0].sources[0].ref == "src/sample.py:1"
    assert refuted is True
    assert "Which timeout?" in model_fake.calls[0].prompt


def test_an_item_gets_answers_for_at_most_the_questions_of_its_setting() -> None:
    reader = _Reader(files={"src/app.py": "import os\nTIMEOUT = 30\n"})

    answers = answer_item(
        _item(),
        (
            _question("Which timeout applies?", QuestionClass.ANSWERABLE),
            _question("Which retry count applies?", QuestionClass.ANSWERABLE),
        ),
        answerer=_Answerer(_path_answer("src/app.py:2", "TIMEOUT = 30")),
        reader=reader,
        max_questions=1,
    )

    assert [entry.question.text for entry in answers.entries] == ["Which timeout applies?"]


def test_an_answer_run_above_its_token_setting_stops_with_no_reply(
    git_repo: Path,  # noqa: F811
    model_fake: ModelFake,
) -> None:
    model_fake.answer(_path_answer("src/sample.py:1", "def hello_world():"))
    answerer = AgentAnswerer(
        model=model_fake,
        source=git_repo,
        sha=REFINE_HEAD_SHA,
        cap=SpendCap(limit_usd=0.10),
        max_tokens=1,
    )

    reply = answerer.answer(_item(), (_question("Which timeout?", QuestionClass.ANSWERABLE),))

    assert reply is None
    assert model_fake.call_count == 1


def test_the_settings_load_refuses_a_resolve_spend_cap_above_its_default() -> None:
    """A USD ceiling stays hard (ADR 0048): a higher cap is a pull request, not a setting."""
    with pytest.raises(ValidationError, match="run_cap_usd"):
        RoadmapResolveConfig(run_cap_usd=DEFAULT_ROADMAP_RESOLVE_RUN_CAP_USD * 2)


def test_the_checkout_reader_reads_a_file_and_a_comment_at_the_pin(
    git_repo: Path,  # noqa: F811
) -> None:
    from devops_cli.roadmap.resolve_answer import CheckoutSources

    store = InMemoryRoadmapStore(repo=REPO, clock=lambda: NOW)
    number = store.seed_issue("feat: a", body="")
    url = f"https://github.com/{REPO}/issues/{number}#issuecomment-1"
    store.seed_comment(number, "Owner decision 2026-11-13: keep it.", url=url)
    reader = CheckoutSources(source=git_repo, sha=REFINE_HEAD_SHA, store=store, repo=REPO)

    assert reader.file("src/sample.py") == "def hello_world():\n    return 'hello'\n"
    assert reader.file("src/absent.py") is None
    assert reader.comment(url) == "Owner decision 2026-11-13: keep it."
    assert reader.comment("https://github.com/other/repo/issues/1#issuecomment-1") is None


def test_one_kept_document_answer_adds_one_answered_count(otlp: FakeCollector) -> None:
    from devops_cli.roadmap.resolve_answer import emit_answer_counts

    reader = _Reader(files={"docs/a.md": "The timeout is 30 s.\n"})
    answers = answer_item(
        _item(),
        (_question("Which timeout?", QuestionClass.ANSWERABLE),),
        answerer=_Answerer(_path_answer("docs/a.md:1", "The timeout is 30 s.")),
        reader=reader,
    )

    emit_answer_counts(answers)

    points = otlp.points(ROADMAP_RESOLVE_ANSWERS_TOTAL.name)
    assert points == [({"class": "K_DOC", "result": "answered"}, 1.0)]


def _seed(store: InMemoryRoadmapStore, question: str = "Which timeout applies?") -> Item:
    number = store.seed_issue(
        "feat(roadmap): handle open question",
        body=f"### Key questions\n\n- {question}\n",
        labels=("status/new", "priority/p2-medium"),
        author_association="OWNER",
        author_login="owner",
        updated_at=NOW - timedelta(days=5),
    )
    item = store.item(number)
    assert item is not None
    store.set_marks(item, {RefineRecordKey.NEXT_STEP: "person"})
    updated = store.item(number)
    assert updated is not None
    return updated


def _resolve_comments(store: InMemoryRoadmapStore, number: int) -> list[str]:
    return [
        c.body for c in store.comments_on(number) if CONST_ROADMAP_RESOLVE_COMMENT_MARKER in c.body
    ]


def test_a_changed_answers_hash_posts_exactly_one_comment_with_the_hash() -> None:
    store = InMemoryRoadmapStore(repo=REPO, clock=lambda: NOW - timedelta(days=2))
    item = _seed(store)
    reader = _Reader(files={"docs/a.md": "The timeout is 30 s.\n"})
    answerer = _Answerer(_path_answer("docs/a.md:1", "The timeout is 30 s."))

    result = run_resolve(
        store,
        candidates=select_resolve_candidates(store, item_number=item.number, now=NOW),
        now=NOW,
        answerer=answerer,
        reader=reader,
    )

    (body,) = _resolve_comments(store, item.number)
    record = store.item(item.number)
    assert record is not None
    assert result.processed == 1
    assert "Use 30 s." in body
    assert "`docs/a.md:1`" in body
    assert last_answers_hash(store.comments_on(item.number)) == record.job_record.get(
        ResolveRecordKey.ANSWERS_HASH
    )
    (answer,) = json.loads(record.job_record.get(ResolveRecordKey.ANSWERS) or "[]")
    assert answer["result"] == "answered"
    assert answer["sources"][0]["ref"] == "docs/a.md:1"


def test_the_answers_hash_of_the_last_comment_posts_no_second_comment() -> None:
    store = InMemoryRoadmapStore(repo=REPO, clock=lambda: NOW - timedelta(days=2))
    item = _seed(store)
    reader = _Reader(files={"docs/a.md": "The timeout is 30 s.\n"})
    answerer = _Answerer(_path_answer("docs/a.md:1", "The timeout is 30 s."))
    run_resolve(
        store,
        candidates=select_resolve_candidates(store, item_number=item.number, now=NOW),
        now=NOW,
        answerer=answerer,
        reader=reader,
    )
    store.seed_comment(item.number, "The timeout stays as it is.", author_login="owner")

    later = NOW + timedelta(days=2)
    run_resolve(
        store,
        candidates=select_resolve_candidates(store, item_number=item.number, now=later),
        now=later,
        answerer=answerer,
        reader=reader,
    )

    assert len(_resolve_comments(store, item.number)) == 1


def test_a_stop_after_each_write_writes_nothing_new_on_the_second_run() -> None:
    class _StopAfterWrites(InMemoryRoadmapStore):
        stop = True

        def job_comment(self, target: Any, comment: Any) -> Any:
            posted = super().job_comment(target, comment)
            if self.stop:
                self.stop = False
                raise RuntimeError("stopped after the comment")
            return posted

    store = _StopAfterWrites(repo=REPO, clock=lambda: NOW - timedelta(days=2))
    item = _seed(store)
    reader = _Reader(files={"docs/a.md": "The timeout is 30 s.\n"})
    answerer = _Answerer(_path_answer("docs/a.md:1", "The timeout is 30 s."))

    with pytest.raises(RuntimeError, match="stopped after the comment"):
        run_resolve(
            store,
            candidates=select_resolve_candidates(store, item_number=item.number, now=NOW),
            now=NOW,
            answerer=answerer,
            reader=reader,
        )
    run_resolve(
        store,
        candidates=select_resolve_candidates(store, item_number=item.number, now=NOW),
        now=NOW,
        answerer=answerer,
        reader=reader,
    )
    store.writes.clear()
    run_resolve(
        store,
        candidates=select_resolve_candidates(store, item_number=item.number, now=NOW),
        now=NOW,
        answerer=answerer,
        reader=reader,
    )

    assert len(_resolve_comments(store, item.number)) == 1
    assert store.writes == []


def test_a_run_that_reaches_the_cap_stops_before_the_next_item() -> None:
    class _CapAnswerer(_Answerer):
        def answer(self, item: Item, questions: Sequence[ClassifiedQuestion]) -> AnswerReply | None:
            raise SpendCapReachedError(spent_usd=0.09, limit_usd=0.10)

    store = InMemoryRoadmapStore(repo=REPO, clock=lambda: NOW - timedelta(days=2))
    first = _seed(store)
    _seed(store, "Which retry count applies?")

    result = run_resolve(
        store,
        candidates=select_resolve_candidates(store, now=NOW),
        now=NOW,
        answerer=_CapAnswerer(),
        reader=_Reader(),
    )

    assert result.stopped == "spend_cap"
    assert result.processed == 0
    assert _resolve_comments(store, first.number) == []


def _live_score(matched: int = 58, **fields: Any) -> GoldScore:
    """A score at the bar of a live run of the configured model, with `fields` changed."""
    mark = {
        "mode": "live",
        "model": answer_model_name(),
        "version": "1.2.3",
        "time": NOW,
    }
    counts = {"p_step_matched": 19, "owner_answered": 0, "owner_failed": 0}
    return GoldScore(
        matched=matched,
        **{name: fields.get(name, value) for name, value in counts.items()},
        provenance=GoldScoreProvenance(
            **{name: fields.get(name, value) for name, value in mark.items()}
        ),
    )


def test_the_gold_gate_refuses_fifty_one_of_fifty_eight() -> None:
    problem = gold_gate_problem(_live_score(51))

    assert problem is not None
    assert "51 of 58" in problem


def test_the_gold_gate_starts_at_fifty_two_of_fifty_eight() -> None:
    assert gold_gate_problem(_live_score(52)) is None
    assert gold_gate_problem(_live_score(p_step_matched=18)) is not None
    assert gold_gate_problem(_live_score(owner_answered=1)) is not None
    assert gold_gate_problem(_live_score(owner_failed=1)) is not None


def test_the_gold_gate_refuses_a_replay_score_at_the_bar() -> None:
    problem = gold_gate_problem(_live_score(mode="replay", model=None))

    assert problem is not None
    assert "replay" in problem


def test_the_gold_gate_refuses_a_score_with_no_provenance() -> None:
    problem = gold_gate_problem(GoldScore(matched=58, p_step_matched=19, owner_answered=0))

    assert problem is not None
    assert "records no mode" in problem


def test_the_gold_gate_refuses_the_score_of_another_model(
    config: Callable[..., Path],
) -> None:
    configured = _live_score()
    assert gold_gate_problem(configured) is None

    problem = gold_gate_problem(_live_score(model="other/model"))
    assert problem is not None
    assert "other/model" in problem

    # A later change of the setting closes the gate again.
    config(ai={"tasks": {"refine": {"model": "new/model"}}})
    problem = gold_gate_problem(configured)
    assert problem is not None
    assert "new/model" in problem


@pytest.mark.parametrize("field", ["mode", "model", "version", "time"])
def test_a_score_file_that_lacks_a_mark_is_refused_with_its_name(
    tmp_path: Path, field: str
) -> None:
    raw = _live_score().model_dump(mode="json")
    del raw["provenance"][field]
    path = tmp_path / "gold_score.json"
    path.write_text(json.dumps(raw), encoding="utf-8")

    assert f"records no {field}" in (live_run_problem(path) or "")


def _run_live(
    cli: Callable[..., Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch, source: Path
) -> tuple[Any, list[str]]:
    """One run in mode `on` with an empty data directory, and the stores that it opened."""
    monkeypatch.setenv("DEVOPS_CLI_USER_DATA_ROOT", str(tmp_path / "data"))
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_RESOLVE_MODE", "on")
    opened: list[str] = []
    store = InMemoryRoadmapStore(repo=REFINE_REPO)

    def _open(repo: str, **_: Any) -> Any:
        opened.append(repo)
        return store

    install_roadmap_store(_open)
    return cli("roadmap", "resolve", "--repo", REFINE_REPO, "--source", str(source)), opened


def test_a_live_run_with_empty_data_dir_uses_a_packaged_live_score(
    cli: Callable[..., Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    git_repo: Path,  # noqa: F811
) -> None:
    pkg = tmp_path / "gold_score.json"
    pkg.write_text(_live_score().model_dump_json(), encoding="utf-8")
    monkeypatch.setattr("devops_cli.roadmap.resolve_measure._PACKAGED_GOLD_SCORE_PATH", pkg)

    result, opened = _run_live(cli, tmp_path, monkeypatch, git_repo)

    assert result.exit_code == 0, result.output
    assert opened == [REFINE_REPO]


def test_a_live_run_stops_on_the_packaged_replay_score(
    cli: Callable[..., Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    git_repo: Path,  # noqa: F811
) -> None:
    result, opened = _run_live(cli, tmp_path, monkeypatch, git_repo)

    assert result.exit_code == 1
    assert "replay" in result.output
    assert opened == []


def test_live_run_problem_refuses_when_neither_data_dir_nor_package_has_score(
    tmp_path: Path,
) -> None:
    problem = live_run_problem(
        tmp_path / "missing-data.json",
        packaged_path=tmp_path / "missing-package.json",
    )

    assert problem is not None
    assert "0 of 58" in problem


def test_live_run_problem_refuses_packaged_score_of_fifty_one_matches(tmp_path: Path) -> None:
    pkg = tmp_path / "gold_score.json"
    pkg.write_text(_live_score(51).model_dump_json(), encoding="utf-8")

    problem = live_run_problem(tmp_path / "missing-data.json", packaged_path=pkg)

    assert problem is not None
    assert "51 of 58" in problem


def test_live_run_problem_prefers_data_directory_score_over_packaged(tmp_path: Path) -> None:
    data = tmp_path / "data-gold-score.json"
    pkg = tmp_path / "pkg-gold-score.json"
    data.write_text(_live_score(51).model_dump_json(), encoding="utf-8")
    pkg.write_text(_live_score().model_dump_json(), encoding="utf-8")

    problem = live_run_problem(data, packaged_path=pkg)

    assert problem is not None
    assert "51 of 58" in problem


def test_the_useful_share_of_two_answered_items_with_one_change_is_one_half() -> None:
    assert useful_share((True, False)) == 0.5
    assert useful_share(()) is None


def test_an_answered_item_whose_status_changed_within_seven_days_is_useful() -> None:
    clock = {"now": NOW - timedelta(days=10)}
    store = InMemoryRoadmapStore(repo=REPO, clock=lambda: clock["now"])
    item = _seed(store)
    reader = _Reader(files={"docs/a.md": "The timeout is 30 s.\n"})
    answerer = _Answerer(_path_answer("docs/a.md:1", "The timeout is 30 s."))
    run_resolve(
        store,
        candidates=select_resolve_candidates(store, item_number=item.number, now=clock["now"]),
        now=clock["now"],
        answerer=answerer,
        reader=reader,
    )
    clock["now"] = NOW - timedelta(days=8)
    store.label_issue(item.number, "status/ready")
    clock["now"] = NOW

    result = run_resolve(
        store,
        candidates=select_resolve_candidates(store, limit=5, now=NOW),
        now=NOW,
        answerer=_Answerer(),
        reader=reader,
    )

    record = store.item(item.number)
    assert record is not None
    assert record.job_record.get(ResolveRecordKey.USEFUL) == "true"
    assert result.useful_share == 1.0


def test_an_item_with_only_a_frame_counts_in_no_useful_share() -> None:
    store = InMemoryRoadmapStore(repo=REPO, clock=lambda: NOW - timedelta(days=2))
    item = _seed(store)
    answerer = _Answerer(_path_answer(ABSENT_PATH, "TIMEOUT = 30"))

    run_resolve(
        store,
        candidates=select_resolve_candidates(store, item_number=item.number, now=NOW),
        now=NOW,
        answerer=answerer,
        reader=_Reader(),
    )

    record = store.item(item.number)
    assert record is not None
    assert record.job_record.get(ResolveRecordKey.ANSWERS_HASH) is not None
    assert record.job_record.get(ResolveRecordKey.ANSWERED_AT) is None
    (body,) = _resolve_comments(store, item.number)
    assert frame_hash(body) is not None


def test_the_resolve_record_holds_eight_keys() -> None:
    assert {key.value for key in ResolveRecordKey} == {
        "resolve.input_hash",
        "resolve.answers",
        "resolve.owner_asked",
        "resolve.commented_at",
        "resolve.failed_reason",
        "resolve.answers_hash",
        "resolve.answered_at",
        "resolve.useful",
    }
