"""Tests for `devops roadmap resolve`: selection, extraction, classification, owner index, and
resumable writes (#4805)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

import devops_cli.roadmap.resolve as resolve_mod
from devops_cli.config.constants import (
    CONST_ROADMAP_JOB_COMMENT_MARKERS,
    CONST_ROADMAP_RESOLVE_COMMENT_MARKER,
)
from devops_cli.github.repo_ref import ServiceRow
from devops_cli.roadmap.adr import AdrStatus, adr_of
from devops_cli.roadmap.consolidate_apply import CONSOLIDATE_SECTION_START
from devops_cli.roadmap.resolve import (
    ALLOWED_OWNER_CLASS_SOURCES,
    OWNER_ONLY_CLASSES,
    OwnerOnlyClass,
    QuestionClass,
    _is_eligible_item,
    classify_question,
    extract_questions,
    owner_class_of,
    read_owner_decisions,
    resolve_input_hash,
    run_resolve,
    select_resolve_candidates,
)
from devops_cli.roadmap.resolve_answer import AnswerReply
from devops_cli.roadmap.stores.comment_repeat import COMMENT_JOBS
from devops_cli.roadmap.stores.store import (
    Item,
    JudgeVerdict,
    RefineRecordKey,
    ResolveRecordKey,
    StageRecordKey,
    install_roadmap_store,
)
from tests.support.fakes.model import ModelFake
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.paths import REPO_ROOT
from tests.support.roadmap_refine import REPO as REFINE_REPO
from tests.support.roadmap_refine import git_repo  # noqa: F401

REPO = "example/repo"
NOW = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)


class _NoAnswers:
    """An answerer whose run gives no answer, and a challenger that refutes nothing."""

    def answer(self, item: Item, questions: Any) -> AnswerReply | None:
        return AnswerReply()

    def refutes(self, answer: str, quotes: Any) -> bool:
        return False


class _NoSources:
    """A reader that finds no source."""

    def file(self, path: str) -> str | None:
        return None

    def comment(self, url: str) -> str | None:
        return None

    def command(self, tool: str, arguments: Any) -> str | None:
        return None


_NO_ANSWERS: dict[str, Any] = {"answerer": _NoAnswers(), "reader": _NoSources()}


def _seed_trusted_item(
    store: InMemoryRoadmapStore,
    title: str = "feat(roadmap): handle open question",
    *,
    body: str = "",
    labels: tuple[str, ...] = ("status/new", "priority/p2-medium"),
    marks: dict[Any, str | None] | None = None,
    updated_at: datetime | None = None,
    author_association: str = "OWNER",
    author_login: str = "owner",
    sub_issues: int = 0,
) -> Item:
    full_labels = (
        tuple(labels)
        if any(label.startswith("priority/") for label in labels)
        else (*labels, "priority/p2-medium")
    )
    number = store.seed_issue(
        title,
        body=body,
        labels=full_labels,
        author_association=author_association,
        author_login=author_login,
        sub_issues=sub_issues,
        updated_at=updated_at or (NOW - timedelta(days=5)),
    )
    item = store.item(number)
    assert item is not None
    if marks:
        store.set_marks(item, marks)
        updated = store.item(number)
        assert updated is not None
        return updated
    return item


def test_resolve_cli_help_lists_options(cli: Callable[..., Any]) -> None:
    result = cli("roadmap", "resolve", "--help")

    assert result.exit_code == 0
    for token in ("--item", "--limit", "--plan", "--dry-run", "roadmap.resolve.limit", "packaged"):
        assert token in result.output


def test_resolve_cli_reads_roadmap_resolve_limit_when_flag_omitted(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    git_repo: Path,  # noqa: F811
    model_fake: ModelFake,
) -> None:
    config(roadmap={"resolve": {"limit": 2}})
    store = InMemoryRoadmapStore(clock=lambda: NOW - timedelta(days=3))
    for idx in range(5):
        _seed_trusted_item(
            store,
            f"fix(a): item {idx}",
            body="### Key questions\n\n- Which storage backend should store blobs?\n",
            marks={RefineRecordKey.NEXT_STEP: "person"},
        )
        model_fake.answer(AnswerReply())
    install_roadmap_store(lambda *_, **__: store)

    result = cli(
        "roadmap",
        "resolve",
        "--repo",
        REFINE_REPO,
        "--source",
        str(git_repo),
        "--plan",
    )

    assert result.exit_code == 0
    selected_headers = [line for line in result.output.splitlines() if line.startswith("#")]
    assert len(selected_headers) == 2


def test_resolve_dry_run_sends_zero_requests(
    cli: Callable[..., Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []

    def fail_open(repo: str, **_: Any) -> Any:
        calls.append(repo)
        raise AssertionError("dry run must not open the store")

    install_roadmap_store(fail_open)
    result = cli("roadmap", "resolve", "--repo", REPO, "--dry-run", "--limit", "1")

    assert result.exit_code == 0
    assert calls == []


def test_resolve_plan_mode_writes_nothing(
    cli: Callable[..., Any],
    git_repo: Path,  # noqa: F811
    model_fake: ModelFake,
) -> None:
    store = InMemoryRoadmapStore(clock=lambda: NOW - timedelta(days=3))
    item = _seed_trusted_item(
        store,
        body="### Key questions\n\n- Which storage backend should store blobs?\n",
        marks={RefineRecordKey.NEXT_STEP: "person"},
    )
    install_roadmap_store(lambda *_, **__: store)
    store.writes.clear()
    model_fake.answer(AnswerReply())

    result = cli(
        "roadmap",
        "resolve",
        "--repo",
        REFINE_REPO,
        "--source",
        str(git_repo),
        "--plan",
        "--item",
        str(item.number),
    )

    assert result.exit_code == 0
    assert store.writes == []
    assert f"#{item.number}" in result.output
    assert QuestionClass.ANSWERABLE.value in result.output


def test_selection_filters_skip_all_excluded_items() -> None:
    store = InMemoryRoadmapStore(clock=lambda: NOW - timedelta(days=5))
    cause_marks = {RefineRecordKey.NEXT_STEP: "person"}
    cause_body = "### Key questions\n\n- Which port should this listen on?\n"
    cause_body_pending = (
        f"{cause_body}\n### Acceptance Criteria\n"
        "- [ ] Pending a person after the merge: confirm metrics.\n"
    )

    # Excluded items:
    _seed_trusted_item(
        store, "fix(a): blocked", body=cause_body, labels=("status/blocked",), marks=cause_marks
    )
    _seed_trusted_item(
        store,
        "fix(a): started",
        body=cause_body,
        labels=("status/in-progress",),
        marks=cause_marks,
    )
    _seed_trusted_item(
        store,
        "fix(a): claimed",
        body=cause_body,
        labels=("status/new", "owner/agent"),
        marks=cause_marks,
    )
    _seed_trusted_item(
        store,
        "fix(a): untrusted",
        body=cause_body,
        author_association="NONE",
        author_login="stranger",
        marks=cause_marks,
    )
    _seed_trusted_item(
        store,
        "feat(a): tracker",
        body=cause_body,
        labels=("status/new", "type/epic"),
        marks=cause_marks,
    )
    _seed_trusted_item(
        store,
        "fix(a): group member",
        body=f"{cause_body}\n{CONSOLIDATE_SECTION_START}\n<!-- devops-roadmap-consolidate:end -->\n",
        marks=cause_marks,
    )
    _seed_trusted_item(
        store,
        "fix(a): person edit 1h ago",
        body=cause_body_pending,
        updated_at=NOW - timedelta(hours=1),
    )
    _seed_trusted_item(
        store,
        "fix(a): resolve answered 2h ago",
        body=cause_body,
        marks={
            **cause_marks,
            ResolveRecordKey.COMMENTED_AT: (NOW - timedelta(hours=2)).isoformat(),
        },
    )
    _seed_trusted_item(
        store,
        "fix(a): refine read 5m ago",
        body=cause_body,
        marks={**cause_marks, RefineRecordKey.READ_AT: (NOW - timedelta(minutes=5)).isoformat()},
    )
    unchanged = _seed_trusted_item(store, "fix(a): unchanged", body=cause_body, marks=cause_marks)
    store.set_marks(
        unchanged,
        {ResolveRecordKey.INPUT_HASH: resolve_input_hash(unchanged, ())},
    )

    eligible_a = _seed_trusted_item(
        store, "fix(a): eligible one", body=cause_body, marks=cause_marks
    )
    eligible_b = _seed_trusted_item(
        store, "fix(a): eligible two", body=cause_body, marks=cause_marks
    )

    selected = select_resolve_candidates(store, now=NOW)

    assert {item.number for item in selected} == {eligible_a.number, eligible_b.number}


def test_is_eligible_item_skips_human_and_agent_claims_and_keeps_service() -> None:
    """`resolve._is_eligible_item` returns False for `owner/human` and `owner/agent` claims and
    True for free or `owner/service` items (#8961)."""
    store = InMemoryRoadmapStore(clock=lambda: NOW - timedelta(days=5))
    marks = {RefineRecordKey.NEXT_STEP: "person"}
    body = "### Key questions\n\n- Which timeout applies?\n"

    free = _seed_trusted_item(store, "fix(a): free", body=body, marks=marks)
    service = _seed_trusted_item(
        store, "fix(a): service", body=body, labels=("status/new", "owner/service"), marks=marks
    )
    human = _seed_trusted_item(
        store, "fix(a): human", body=body, labels=("status/new", "owner/human"), marks=marks
    )
    agent = _seed_trusted_item(
        store, "fix(a): agent", body=body, labels=("status/new", "owner/agent"), marks=marks
    )

    assert _is_eligible_item(free, (), NOW) is True
    assert _is_eligible_item(service, (), NOW) is True
    assert _is_eligible_item(human, (), NOW) is False
    assert _is_eligible_item(agent, (), NOW) is False


def test_selection_orders_by_priority_then_blocked_count_then_wait_age() -> None:
    store = InMemoryRoadmapStore(clock=lambda: NOW - timedelta(days=5))
    marks = {RefineRecordKey.NEXT_STEP: "person"}
    body = "### Key questions\n\n- Which timeout applies?\n"

    older_p2 = _seed_trusted_item(
        store,
        "fix(a): older p2",
        body=body,
        labels=("status/new", "priority/p2-medium"),
        marks=marks,
        updated_at=NOW - timedelta(days=10),
    )
    newer_blocker_p2 = _seed_trusted_item(
        store,
        "fix(a): blocker p2",
        body=body,
        labels=("status/new", "priority/p2-medium"),
        marks=marks,
        updated_at=NOW - timedelta(days=2),
    )
    highest_p1 = _seed_trusted_item(
        store,
        "fix(a): p1 item",
        body=body,
        labels=("status/new", "priority/p1-high"),
        marks=marks,
        updated_at=NOW - timedelta(days=1),
    )
    # Two dependents declare they are blocked by newer_blocker_p2:
    dep1 = _seed_trusted_item(store, "fix(a): dependent one")
    dep2 = _seed_trusted_item(store, "fix(a): dependent two")
    store.add_blocked_by(dep1.number, newer_blocker_p2.number)
    store.add_blocked_by(dep2.number, newer_blocker_p2.number)

    selected = select_resolve_candidates(store, now=NOW)

    assert [item.number for item in selected] == [
        highest_p1.number,
        newer_blocker_p2.number,
        older_p2.number,
    ]


def test_selection_captures_all_seven_record_causes() -> None:
    store = InMemoryRoadmapStore(clock=lambda: NOW - timedelta(days=3))

    premise = _seed_trusted_item(
        store,
        "fix(a): premise doubt",
        body="Premise doubt: the endpoint may already exist.",
        marks={RefineRecordKey.NEXT_STEP: "premise"},
    )
    poor_fit = _seed_trusted_item(
        store,
        "fix(a): poor fit",
        body="<!-- devops-roadmap-refine:start -->\n### Fit\nDoes not fit in one PR.\n<!-- devops-roadmap-refine:end -->",
        marks={RefineRecordKey.NEEDS_SPLIT: "true"},
    )
    person_step = _seed_trusted_item(
        store, "fix(a): person step", marks={RefineRecordKey.NEXT_STEP: "person"}
    )
    refused_judge = _seed_trusted_item(
        store,
        "fix(a): refused judge",
        marks={RefineRecordKey.JUDGE: JudgeVerdict.REFUSED.value},
    )
    pending_person = _seed_trusted_item(
        store,
        "fix(a): pending criterion",
        body="### Acceptance Criteria\n- [ ] Pending a person after the merge: confirm metrics.",
    )
    stage_pending = _seed_trusted_item(
        store,
        "fix(a): stage pending",
        marks={StageRecordKey.PENDING: '{"branch":"stage/1","at":"2026-11-20T00:00:00+00:00"}'},
    )
    comment_item = _seed_trusted_item(store, "fix(a): trusted comment question")
    store.seed_comment(
        comment_item.number,
        "Should we also emit a gauge here?",
        author_association="COLLABORATOR",
        author_login="maintainer",
    )
    no_cause = _seed_trusted_item(
        store, "fix(a): plain item", body="Clear description without questions."
    )

    selected = select_resolve_candidates(store, now=NOW)
    ids = {item.number for item in selected}

    assert ids == {
        premise.number,
        poor_fit.number,
        person_step.number,
        refused_judge.number,
        pending_person.number,
        stage_pending.number,
        comment_item.number,
    }
    assert no_cause.number not in ids


def test_deterministic_extraction_reads_five_sources_and_skips_untrusted() -> None:
    store = InMemoryRoadmapStore(clock=lambda: NOW - timedelta(days=2))
    body = (
        "### Key questions\n\n"
        "- Which cache backend should store entries?\n\n"
        "### Acceptance Criteria\n\n"
        "- [ ] Pending a person after the merge: verify the pod logs.\n"
    )
    item = _seed_trusted_item(
        store,
        body=body,
        marks={
            RefineRecordKey.JUDGE_FINDINGS: "Missing source citation on rule 2.",
            StageRecordKey.PENDING: '{"branch":"feat/1-stage","at":"2026-11-25T00:00:00+00:00"}',
        },
    )
    store.seed_comment(
        item.number,
        "Can we reuse the Valkey helper from cache.py?",
        author_association="OWNER",
        author_login="alice",
    )
    store.seed_comment(
        item.number,
        "Why not rewrite everything in Go?",
        author_association="NONE",
        author_login="stranger",
    )

    questions = extract_questions(item, store.comments_on(item.number))
    sources = {q.source for q in questions}
    texts = [q.text for q in questions]

    assert len(questions) == 5
    assert sources == {
        "key_questions",
        "pending_person",
        "judge_findings",
        "stage_pending",
        "comment",
    }
    assert all("rewrite everything in Go" not in text for text in texts)


def test_rule_chain_classes_in_order_with_wake_at_and_answerable_examples() -> None:
    q_form = classify_question(
        "See Open questions in the section Proposed design of the body.", source="key_questions"
    )
    q_wait = classify_question(
        "Wait after #4809 merges before enabling the schedule (2026-12-01).", source="key_questions"
    )
    q_pstep = classify_question(
        "Pending a person after the merge: confirm the live proof.", source="pending_person"
    )
    q_owner = classify_question(
        "May we lower the branch coverage threshold from 80%?", source="key_questions"
    )
    q_hosts = classify_question(
        "Which web hosts and API endpoints should release watch poll (#3907)?",
        source="key_questions",
    )
    q_velero = classify_question(
        "How should Velero backup schedules be configured (#2144)?", source="key_questions"
    )

    assert q_form.question_class is QuestionClass.FORM
    assert q_wait.question_class is QuestionClass.WAIT
    assert q_wait.wake_at is not None
    assert q_pstep.question_class is QuestionClass.P_STEP
    assert q_owner.question_class is QuestionClass.OWNER
    assert q_hosts.question_class is QuestionClass.ANSWERABLE
    assert q_velero.question_class is QuestionClass.ANSWERABLE


def test_each_owner_only_class_names_an_allowed_source_and_a_quote() -> None:
    assert OWNER_ONLY_CLASSES
    assert all(entry.source_path in ALLOWED_OWNER_CLASS_SOURCES for entry in OWNER_ONLY_CLASSES)
    assert all(entry.quote.strip() for entry in OWNER_ONLY_CLASSES)


@pytest.mark.parametrize("entry", OWNER_ONLY_CLASSES, ids=lambda entry: entry.kind)
def test_each_owner_only_class_quotes_a_source_in_force(entry: OwnerOnlyClass) -> None:
    """The quote is in its source, on the line that the source names when it names one, so an
    edit of the source that moves or drops the quote fails here (#8241)."""
    name, _, line = entry.source_path.partition(":")
    path = REPO_ROOT / name
    text = path.read_text(encoding="utf-8")
    record = adr_of(path.name, text)
    cited = text.splitlines()[int(line) - 1] if line else text

    assert entry.quote in cited
    assert record is None or record.front_matter.status is not AdrStatus.SUPERSEDED


@pytest.mark.parametrize(
    "question",
    [
        "Who rotates the webhook secret with `devops config set --generate --rotate`?",
        "May an agent rotate the API key when the command prints 0 characters of it?",
        "Should the ruleset of main move the coverage rule, applied by `devops tf converge`?",
        "Which repository settings does the root of `tf/github` change?",
        "Which SSH host of the inventory restarts first with `devops infra node`?",
    ],
)
def test_an_agent_step_of_the_owner_decision_of_2026_12_03_is_no_owner_question(
    question: str,
) -> None:
    """`SECURITY.md` (Agent Steps) gives an agent the rotation of a credential whose value stays
    hidden, a repository setting through `devops tf converge` and a homelab node through
    `devops infra`, so resolve classifies none of them as `OWNER` (#8241)."""
    assert classify_question(question, source="key_questions").question_class is not (
        QuestionClass.OWNER
    )


@pytest.mark.parametrize(
    ("question", "kind"),
    [
        ("Who types the secret value of the release App key?", "secret values"),
        ("The token was printed in a log: who replaces the exposed token?", "secret values"),
        ("Who buys the GPU node for the cluster?", "hardware"),
        ("Who adds the new setting to config.yaml?", "config edits"),
    ],
)
def test_a_step_that_stays_with_a_person_is_an_owner_question(question: str, kind: str) -> None:
    classified = classify_question(question, source="key_questions")

    assert (classified.question_class, classified.owner_class) == (QuestionClass.OWNER, kind)


def test_owner_class_of_matches_release_and_risk_acceptance_not_live_proofs() -> None:
    """`owner_class_of` matches release creation and risk acceptance past 14 days, not live proofs (#8988)."""
    assert owner_class_of("create the GitHub release with `devops gh release create`") == "releases"
    assert owner_class_of("accept the risk past the 14-day limit") == "risk acceptance"
    assert owner_class_of("Run `devops k8s logs` after the release.") is None
    assert owner_class_of("Which GitHub release of trivy do we pin?") is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Edit openspec/config.yaml in a pull request.", None),
        ("Change k8s/app/config.yaml in a pull request.", None),
        ("Who adds the new setting to config.yaml?", "config edits"),
        ("Set a key in ~/.config/devops-cli/config.yaml.", "config edits"),
    ],
)
def test_config_edits_owner_class_matches_only_user_config_file(
    text: str, expected: str | None
) -> None:
    """`owner_class_of` matches bare `config.yaml` and `~/.config/devops-cli/config.yaml` and
    ignores committed paths like `openspec/config.yaml` (#8968)."""
    assert owner_class_of(text) == expected


def test_the_resolve_marker_is_a_job_comment_marker_of_the_resolve_row() -> None:
    assert CONST_ROADMAP_RESOLVE_COMMENT_MARKER in CONST_ROADMAP_JOB_COMMENT_MARKERS
    assert (CONST_ROADMAP_RESOLVE_COMMENT_MARKER, ServiceRow.RESOLVE.value) in COMMENT_JOBS


def test_owner_decision_index_reads_security_agents_then_dated_comments_ignoring_bare_owner(
    tmp_path: Path,
) -> None:
    security = tmp_path / "SECURITY.md"
    security.write_text(
        "## Agent Steps\n\n"
        "An agent does each project step that a command can do (owner decision of 2026-12-03).\n\n"
        "- **Review.** A second agent checks the result.\n"
        "- **Project management.** An agent sets labels and claims.\n",
        encoding="utf-8",
    )
    agents = tmp_path / "AGENTS.md"
    agents.write_text(
        "## Rules for every task\n\n"
        "**Only a person** merges a pull request outside homelab and edits `config.yaml`.\n",
        encoding="utf-8",
    )
    store = InMemoryRoadmapStore(clock=lambda: NOW)
    num = store.seed_issue("owner decisions")
    store.seed_comment(
        num,
        'Owner decision 2026-11-10: "Use the single queue for resolve."',
        author_association="OWNER",
        author_login="owner",
    )
    store.seed_comment(
        num,
        "Looks good to me, let us discuss tomorrow.",
        author_association="OWNER",
        author_login="owner",
    )
    store.comment(
        num,
        f'{CONST_ROADMAP_RESOLVE_COMMENT_MARKER}\nOwner decision 2026-11-11: "Ignored job quote."',
    )

    decisions = read_owner_decisions(
        comments=store.comments_on(num), security_path=security, agents_path=agents
    )

    assert [(d.source, d.date) for d in decisions] == [
        ("SECURITY.md#agent-steps", "2026-12-03"),
        ("SECURITY.md#agent-steps", "2026-12-03"),
        ("SECURITY.md#agent-steps", "2026-12-03"),
        ("AGENTS.md#rules-for-every-task", ""),
        ("comment", "2026-11-10"),
    ]
    assert decisions[0].quote.startswith("An agent does each project step")
    assert "Review." in decisions[1].quote
    assert "Project management." in decisions[2].quote
    assert decisions[3].quote.startswith("Only a person")
    assert decisions[4].quote == "Use the single queue for resolve."
    quotes = [d.quote for d in decisions]
    assert not any("Looks good to me" in q for q in quotes)
    assert not any("Ignored job quote." in q for q in quotes)


def test_resolve_stop_after_each_write_resumes_cleanly() -> None:
    class _StopAfterEachWriteStore(InMemoryRoadmapStore):
        def __init__(self) -> None:
            super().__init__(clock=lambda: NOW - timedelta(days=2))
            self.fail_on_next_write = False

        def set_marks(self, item: Item, marks: dict[Any, str | None], **kwargs: Any) -> Item:
            result = super().set_marks(item, marks, **kwargs)
            if self.fail_on_next_write:
                self.fail_on_next_write = False
                raise RuntimeError("simulated stop after mark write")
            return result

    store = _StopAfterEachWriteStore()
    item = _seed_trusted_item(
        store,
        body="### Key questions\n\n- Which timeout applies?\n",
        marks={RefineRecordKey.NEXT_STEP: "person"},
    )
    store.fail_on_next_write = True

    with pytest.raises(RuntimeError, match="simulated stop after mark write"):
        run_resolve(store, repo=REPO, item_number=item.number, now=NOW, **_NO_ANSWERS)

    # Resume with write interruption cleared; should complete cleanly without duplicate comment.
    result = run_resolve(store, repo=REPO, item_number=item.number, now=NOW, **_NO_ANSWERS)
    second = run_resolve(store, repo=REPO, item_number=item.number, now=NOW, **_NO_ANSWERS)

    resolve_comments = [
        c for c in store.comments_on(item.number) if CONST_ROADMAP_RESOLVE_COMMENT_MARKER in c.body
    ]
    assert result.processed == 1
    assert second.processed == 0
    assert len(resolve_comments) == 1


def test_read_owner_decisions_uses_repo_root_when_installed_outside_src_tree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Service-container installs put `resolve.py` under site-packages outside the checkout;
    `read_owner_decisions` still resolves `SECURITY.md` and `AGENTS.md` from `find_repo_root()`
    (#6408, #8545)."""
    (tmp_path / "SECURITY.md").write_text(
        "## Agent Steps\n\nAn agent does each project step (owner decision of 2026-12-03).\n",
        encoding="utf-8",
    )
    (tmp_path / "AGENTS.md").write_text(
        "## Rules for every task\n\n**Only a person** merges a pull request.\n",
        encoding="utf-8",
    )
    missing_package_root = tmp_path / "venv" / "lib" / "python3.14"
    monkeypatch.setattr(resolve_mod, "_PACKAGE_ROOT", missing_package_root)
    monkeypatch.setattr(resolve_mod, "find_repo_root", lambda: tmp_path)

    decisions = read_owner_decisions()

    assert [(d.source, d.date, d.quote) for d in decisions] == [
        (
            "SECURITY.md#agent-steps",
            "2026-12-03",
            "An agent does each project step (owner decision of 2026-12-03).",
        ),
        (
            "AGENTS.md#rules-for-every-task",
            "",
            "Only a person merges a pull request.",
        ),
    ]

    empty_root = tmp_path / "no-docs"
    empty_root.mkdir()
    monkeypatch.setattr(resolve_mod, "find_repo_root", lambda: empty_root)
    monkeypatch.setattr(resolve_mod, "_PACKAGE_ROOT", tmp_path)
    assert read_owner_decisions() == decisions


@pytest.mark.parametrize(
    ("security_text", "agents_text"),
    [
        (None, None),
        ("## Other\n\nNo agent steps here.\n", "## Other\n\nNo rules here.\n"),
        (
            "## Agent Steps\n\nLead rule.\n",
            "## Rules for every task\n\n1. One issue, one pull request.\n",
        ),
    ],
    ids=["files-missing", "headings-missing", "no-only-a-person-paragraph"],
)
def test_read_owner_decisions_returns_no_source_decision_for_a_missing_source(
    tmp_path: Path, security_text: str | None, agents_text: str | None
) -> None:
    """A missing file, a missing heading or a missing `Only a person` paragraph adds no decision
    from that source (#8545)."""
    security_path = tmp_path / "SECURITY.md"
    agents_path = tmp_path / "AGENTS.md"
    if security_text is not None:
        security_path.write_text(security_text, encoding="utf-8")
    if agents_text is not None:
        agents_path.write_text(agents_text, encoding="utf-8")

    decisions = read_owner_decisions(security_path=security_path, agents_path=agents_path)

    assert not any(d.source.startswith("AGENTS.md") for d in decisions)
    expected_security = ["Lead rule."] if security_text and "Lead rule." in security_text else []
    assert [d.quote for d in decisions] == expected_security


def test_read_owner_decisions_reads_repository_security_and_agents() -> None:
    """Default `read_owner_decisions()` indexes the repository's SECURITY.md and AGENTS.md (#8545)."""
    decisions = read_owner_decisions()

    assert any(d.source == "SECURITY.md#agent-steps" and d.date == "2026-12-03" for d in decisions)
    assert any(
        d.source == "AGENTS.md#rules-for-every-task" and d.quote.startswith("Only a person")
        for d in decisions
    )
    assert not any("0038" in d.source for d in decisions)


@pytest.mark.parametrize(
    "question",
    [
        "Who approves the model spend and runs the live eval commands?",
        "Does the owner approve the cloud spend for the baseline runs?",
        "Does the first paid comparison run need a person?",
        "Who lifts the park or accepts the spend of the baseline run of #3566?",
        "What is the maximum allowed cost rise?",
    ],
)
def test_spend_approvals_paid_runs_and_cost_rises_classify_as_owner(question: str) -> None:
    """Approvals of spend, paid runs, and cost rises classify as OWNER under spend caps (#8283)."""
    classified = classify_question(question, source="key_questions")

    assert (classified.question_class, classified.owner_class) == (
        QuestionClass.OWNER,
        "spend caps",
    )
