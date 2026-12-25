"""Tests for `devops roadmap resolve`: selection, extraction, classification, owner index, and
resumable writes (#4805)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

import devops_cli.roadmap.resolve as resolve_mod
import devops_cli.roadmap.resolve_answer as resolve_answer_mod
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
from devops_cli.roadmap.resolve_answer import AnswerReply, SpendCap
from devops_cli.roadmap.stores.comment_repeat import COMMENT_JOBS
from devops_cli.roadmap.stores.store import (
    Item,
    JudgeVerdict,
    RefineRecordKey,
    ResolveRecordKey,
    StageRecordKey,
    install_roadmap_store,
)
from tests.support.fakes.git import GitFake
from tests.support.fakes.github import GitHubApiFake
from tests.support.fakes.model import ModelFake
from tests.support.fakes.process import ProcessAnswer, ProcessCall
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


@pytest.mark.parametrize(("with_source", "cloned"), [(False, True), (True, False)])
def test_resolve_dry_run_sends_zero_requests(
    cli: Callable[..., Any], tmp_path: Path, with_source: bool, cloned: bool
) -> None:
    """The dry run opens no store. Its plan lists the shallow clone that a run without --source
    makes, and no clone with --source (#8884)."""
    calls: list[str] = []

    def fail_open(repo: str, **_: Any) -> Any:
        calls.append(repo)
        raise AssertionError("dry run must not open the store")

    install_roadmap_store(fail_open)
    source = ["--source", str(tmp_path)] if with_source else []
    result = cli("roadmap", "resolve", "--repo", REPO, *source, "--dry-run", "--limit", "1")

    clone = f"git clone --depth 1 -- https://github.com/{REPO}.git"
    assert (result.exit_code, calls, clone in result.output) == (0, [], cloned), result.output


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


_ONE = "acme/one"
_TWO = "acme/two"
_THREE = "acme/three"
_QUESTION_BODY = "### Key questions\n\n- Which storage backend should store blobs?\n"


def _repo_stores(*eligible: int) -> dict[str, InMemoryRoadmapStore]:
    """One store for each of `acme/one`, `acme/two` and `acme/three`, in that order, as many as
    `eligible` has values, with `eligible[i]` eligible items in the store at index `i`."""
    stores: dict[str, InMemoryRoadmapStore] = {}
    for repo, count in zip((_ONE, _TWO, _THREE)[: len(eligible)], eligible, strict=True):
        store = InMemoryRoadmapStore(clock=lambda: NOW - timedelta(days=3))
        for idx in range(count):
            _seed_trusted_item(
                store,
                f"fix(a): {repo} item {idx}",
                body=_QUESTION_BODY,
                marks={RefineRecordKey.NEXT_STEP: "person"},
            )
        stores[repo] = store
    return stores


def _install_repo_stores(stores: dict[str, InMemoryRoadmapStore]) -> list[str]:
    """Install `stores`, each for its repository, and return the repositories that the command
    opens a store for, in order."""
    opened: list[str] = []

    def open_store(repo: str, **_: Any) -> InMemoryRoadmapStore:
        opened.append(repo)
        return stores[repo]

    install_roadmap_store(open_store)
    return opened


def _fake_clones(git_fake: GitFake) -> dict[Path, str]:
    """Answer `git clone` with an empty checkout folder, and the origin of each clone with the
    repository that it cloned. Returns the folder of each clone and its repository."""
    clones: dict[Path, str] = {}

    def clone(call: ProcessCall) -> ProcessAnswer:
        dest = Path(call.argv[-1])
        (dest / ".git").mkdir()
        url = call.argv[-2]
        clones[dest.resolve()] = url.removeprefix("https://github.com/").removesuffix(".git")
        return ProcessAnswer()

    def is_clone_origin(call: ProcessCall) -> bool:
        return (
            call.argv[1:] == ("remote", "get-url", "origin")
            and call.cwd is not None
            and Path(call.cwd).resolve() in clones
        )

    git_fake.answer(["git", "clone"], clone)
    git_fake.answer(
        is_clone_origin,
        lambda call: ProcessAnswer(
            stdout=f"https://github.com/{clones[Path(str(call.cwd)).resolve()]}.git\n"
        ),
    )
    return clones


def _install_priced_answerer(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Install an answer run whose one model call costs 0.10 USD of the cap of the run. Returns
    the titles of the items that it answers, in order."""
    answered: list[str] = []

    class PricedAnswerer:
        """An answer run of one model call that costs 0.10 USD of the cap that the run gives."""

        def __init__(self, *, cap: SpendCap, **_: Any) -> None:
            self.cap = cap

        def answer(self, item: Item, questions: Any) -> AnswerReply | None:
            self.cap.check()
            self.cap.observe({"cost_usd": 0.10})
            answered.append(item.title)
            return AnswerReply()

        def refutes(self, answer: str, quotes: Any) -> bool:
            return False

    monkeypatch.setattr(resolve_answer_mod, "AgentAnswerer", PricedAnswerer)
    return answered


def _clone_calls(git_fake: GitFake) -> list[tuple[str, ...]]:
    return [call.argv for call in git_fake.calls if call.argv[:2] == ("git", "clone")]


def _item_lines(output: str) -> list[str]:
    return [line for line in output.splitlines() if line.startswith("#")]


def _set_the_clock_of_the_command(monkeypatch: pytest.MonkeyPatch, moment: datetime) -> None:
    """Make `datetime.now` of the resolve command return `moment`."""

    class _Clock(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> datetime:  # type: ignore[override]
            return moment

    monkeypatch.setattr("devops_cli.commands.roadmap_jobs.datetime", _Clock)


def _freeze_the_row_start(monkeypatch: pytest.MonkeyPatch, run: int) -> None:
    """Make the clock of the command show the `run`-th period of the schedule, so the run takes the
    start of the row that this period gives."""
    from devops_cli.config.constants import CONST_ROADMAP_RESOLVE_ROTATION_SECONDS

    _set_the_clock_of_the_command(
        monkeypatch, NOW + timedelta(seconds=CONST_ROADMAP_RESOLVE_ROTATION_SECONDS * run)
    )


@pytest.fixture(autouse=True)
def _the_row_starts_at_the_first_repository(monkeypatch: pytest.MonkeyPatch) -> None:
    """The start of the row comes from the clock (#9456). Move the clock back to the period whose
    number is a multiple of 60, so each row of 1 to 6 repositories starts at its first repository
    at any hour, and a test that names the order of the repositories does not depend on the hour."""
    from devops_cli.config.constants import CONST_ROADMAP_RESOLVE_ROTATION_SECONDS

    now = datetime.now(UTC)
    period = int(now.timestamp()) // CONST_ROADMAP_RESOLVE_ROTATION_SECONDS
    back = timedelta(seconds=period % 60 * CONST_ROADMAP_RESOLVE_ROTATION_SECONDS)
    _set_the_clock_of_the_command(monkeypatch, now - back)


def test_resolve_without_repo_reads_each_repo_of_service_repos_with_one_limit(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    git_repo: Path,  # noqa: F811
    git_fake: GitFake,
    known_hosts: Path,
    model_fake: ModelFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No `--repo` and no `--source` in a folder that is not a checkout: the run reads each
    repository of `service.repos` and takes at most `--limit` items over both (#8884)."""
    config(service={"repos": [_ONE, _TWO]})
    opened = _install_repo_stores(_repo_stores(1, 2))
    _fake_clones(git_fake)
    for _ in range(3):
        model_fake.answer(AnswerReply())
    monkeypatch.chdir(tmp_path)

    result = cli("roadmap", "resolve", "--plan", "--limit", "2")

    assert result.exit_code == 0, result.output
    assert opened == [_ONE, _TWO]
    assert len(_item_lines(result.output)) == 2
    assert f"Resolve for {_ONE}:" in result.output
    assert f"Resolve for {_TWO}:" in result.output


def test_resolve_without_source_clones_only_the_repo_that_has_an_eligible_item(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    git_repo: Path,  # noqa: F811
    git_fake: GitFake,
    known_hosts: Path,
    model_fake: ModelFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A shallow clone of the repository with the eligible item, which the run removes, and no
    clone of the repository without one (#8884)."""
    config(service={"repos": [_ONE, _TWO]})
    _install_repo_stores(_repo_stores(0, 1))
    clones = _fake_clones(git_fake)
    model_fake.answer(AnswerReply())
    monkeypatch.chdir(tmp_path)

    result = cli("roadmap", "resolve", "--plan", "--limit", "2")

    assert result.exit_code == 0, result.output
    calls = _clone_calls(git_fake)
    assert len(calls) == 1
    assert calls[0][2:4] == ("--depth", "1")
    assert calls[0][-2] == f"https://github.com/{_TWO}.git"
    assert list(clones.values()) == [_TWO]
    assert [folder for folder in clones if folder.exists()] == []


def test_resolve_measures_a_repo_that_has_no_eligible_item_without_a_clone(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    git_fake: GitFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A repository with no eligible item gets no clone, and a live run still marks its answered
    items whose 7 days ended, as the run of one repository did before #8884."""
    monkeypatch.setenv("DEVOPS_CLI_USER_DATA_ROOT", str(tmp_path / "data"))
    config(service={"repos": [_ONE]}, roadmap={"resolve": {"mode": "on"}})
    store = InMemoryRoadmapStore(clock=lambda: NOW - timedelta(days=3))
    answered = _seed_trusted_item(
        store,
        marks={ResolveRecordKey.ANSWERED_AT: (NOW - timedelta(days=10)).isoformat()},
    )
    _install_repo_stores({_ONE: store})
    monkeypatch.chdir(tmp_path)

    monkeypatch.setattr("devops_cli.roadmap.resolve_measure.live_run_problem", lambda: None)
    result = cli("roadmap", "resolve")

    assert result.exit_code == 0, result.output
    assert _clone_calls(git_fake) == []
    record = store.item(answered.number)
    assert record is not None
    assert record.job_record.get(ResolveRecordKey.USEFUL) is not None


def test_resolve_with_source_reads_the_checkout_and_clones_nothing(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    git_repo: Path,  # noqa: F811
    git_fake: GitFake,
    model_fake: ModelFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`--source` names the checkout of one repository: the run reads the origin of that checkout,
    not the origin of the working folder, and makes no clone (#8884)."""
    config(service={"repos": [_ONE, _TWO]})
    store = InMemoryRoadmapStore(clock=lambda: NOW - timedelta(days=3))
    _seed_trusted_item(store, body=_QUESTION_BODY, marks={RefineRecordKey.NEXT_STEP: "person"})
    opened: list[str] = []
    install_roadmap_store(lambda repo, **_: opened.append(repo) or store)
    model_fake.answer(AnswerReply())
    work = tmp_path / "work"
    (work / ".git").mkdir(parents=True)
    git_fake.answer(
        lambda call: (
            call.argv[1:] == ("remote", "get-url", "origin")
            and call.cwd is not None
            and Path(call.cwd).resolve() == work.resolve()
        ),
        ProcessAnswer(stdout=f"https://github.com/{_TWO}.git\n"),
    )
    monkeypatch.chdir(work)

    result = cli("roadmap", "resolve", "--plan", "--source", str(git_repo))

    assert result.exit_code == 0, result.output
    assert opened == [REFINE_REPO]
    assert _clone_calls(git_fake) == []


def test_resolve_item_reads_the_repo_of_the_working_folder_only(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    git_repo: Path,  # noqa: F811
    git_fake: GitFake,
    known_hosts: Path,
    model_fake: ModelFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An item number names an item of one repository: the origin of the working folder, never
    each repository of `service.repos` (#8884)."""
    config(service={"repos": [REFINE_REPO, _TWO]})
    store = InMemoryRoadmapStore(clock=lambda: NOW - timedelta(days=3))
    item = _seed_trusted_item(
        store, body=_QUESTION_BODY, marks={RefineRecordKey.NEXT_STEP: "person"}
    )
    opened: list[str] = []
    install_roadmap_store(lambda repo, **_: opened.append(repo) or store)
    _fake_clones(git_fake)
    model_fake.answer(AnswerReply())
    monkeypatch.chdir(git_repo)

    result = cli("roadmap", "resolve", "--plan", "--item", str(item.number))

    assert result.exit_code == 0, result.output
    assert opened == [REFINE_REPO]


def test_resolve_without_limit_takes_roadmap_resolve_limit_over_all_repos(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    git_repo: Path,  # noqa: F811
    git_fake: GitFake,
    known_hosts: Path,
    model_fake: ModelFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With no `--limit`, `roadmap.resolve.limit` bounds the items of the whole run (#8884)."""
    config(service={"repos": [_ONE, _TWO]}, roadmap={"resolve": {"limit": 1}})
    opened = _install_repo_stores(_repo_stores(1, 1))
    _fake_clones(git_fake)
    model_fake.answer(AnswerReply(), AnswerReply())
    monkeypatch.chdir(tmp_path)

    result = cli("roadmap", "resolve", "--plan")

    assert result.exit_code == 0, result.output
    assert len(_item_lines(result.output)) == 1
    assert opened == [_ONE]


def test_resolve_spend_cap_counts_the_spend_of_all_repos(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    git_repo: Path,  # noqa: F811
    git_fake: GitFake,
    known_hosts: Path,
    model_fake: ModelFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`roadmap.resolve.run_cap_usd` (0.10 USD) bounds the spend of the whole run. The answer in
    the first repository spends it. The run then stops before the next repository and names the
    stop. It does not list or clone the next repository (#8884)."""
    config(service={"repos": [_ONE, _TWO, _THREE]})
    opened = _install_repo_stores(_repo_stores(1, 1, 1))
    clones = _fake_clones(git_fake)
    answered = _install_priced_answerer(monkeypatch)
    monkeypatch.chdir(tmp_path)

    result = cli("roadmap", "resolve", "--plan", "--limit", "3")

    assert result.exit_code == 0, result.output
    assert answered == [f"fix(a): {_ONE} item 0"]
    assert opened == [_ONE]
    assert list(clones.values()) == [_ONE]
    assert "The run stopped before its last item: spend_cap." in result.output


@pytest.mark.parametrize(
    ("limit", "eligible", "repos"),
    [
        pytest.param("1", (1, 1), [_ONE], id="limit-taken-in-first-repo"),
        pytest.param("3", (0, 1), [_ONE, _TWO], id="cap-spent-in-last-repo"),
    ],
)
def test_resolve_spent_cap_with_no_next_work_names_no_stop(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    git_repo: Path,  # noqa: F811
    git_fake: GitFake,
    known_hosts: Path,
    model_fake: ModelFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    limit: str,
    eligible: tuple[int, ...],
    repos: list[str],
) -> None:
    """The answer of the last item spends the cap, but the run has no more items or no next
    repository. Thus the cap stops nothing, and the plan names no stop (#9392)."""
    config(service={"repos": [_ONE, _TWO]})
    opened = _install_repo_stores(_repo_stores(*eligible))
    clones = _fake_clones(git_fake)
    answered = _install_priced_answerer(monkeypatch)
    monkeypatch.chdir(tmp_path)

    result = cli("roadmap", "resolve", "--plan", "--limit", limit)

    assert result.exit_code == 0, result.output
    assert answered == [f"fix(a): {repos[-1]} item 0"]
    assert opened == repos
    assert list(clones.values()) == [repos[-1]]
    assert "The run stopped before its last item" not in result.output


def test_resolve_with_empty_service_repos_exits_0_and_sends_nothing(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    roadmap_store: InMemoryRoadmapStore,
    roadmap_store_repos: list[str],
    git_fake: GitFake,
    github_api: GitHubApiFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An empty `service.repos` gives a message and exit 0, with no store, clone or request."""
    config(service={"repos": []})
    monkeypatch.chdir(tmp_path)

    result = cli("roadmap", "resolve", "--plan")

    assert result.exit_code == 0, result.output
    assert "No repository in service.repos: nothing to resolve." in result.output
    assert roadmap_store_repos == []
    assert git_fake.calls == []
    assert github_api.sent == []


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
        "## Agent steps\n\n"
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
        run_resolve(
            store,
            candidates=select_resolve_candidates(store, item_number=item.number, now=NOW),
            now=NOW,
            **_NO_ANSWERS,
        )

    # Resume with write interruption cleared; should complete cleanly without duplicate comment.
    result = run_resolve(
        store,
        candidates=select_resolve_candidates(store, item_number=item.number, now=NOW),
        now=NOW,
        **_NO_ANSWERS,
    )
    second = run_resolve(
        store,
        candidates=select_resolve_candidates(store, item_number=item.number, now=NOW),
        now=NOW,
        **_NO_ANSWERS,
    )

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
        "## Agent steps\n\nAn agent does each project step (owner decision of 2026-12-03).\n",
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
            "## Agent steps\n\nLead rule.\n",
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


def test_a_share_of_the_limit_is_left_for_each_repository_that_the_run_has_not_read() -> None:
    """The share of a repository is its part of what remains, rounded up, so a repository with
    many eligible items cannot take the whole limit of the run (#9456)."""
    from devops_cli.roadmap.resolve import repo_share

    assert [repo_share(5, left) for left in (1, 2, 3, 9)] == [5, 3, 2, 1]
    assert repo_share(0, 3) == 0


def test_the_start_of_the_row_moves_by_one_repository_for_each_run_of_the_schedule() -> None:
    """The run reads the repositories from a start that moves one place for each period of the
    schedule, so any number of repositories is first in turn (#9456)."""
    from devops_cli.config.constants import CONST_ROADMAP_RESOLVE_ROTATION_SECONDS
    from devops_cli.roadmap.resolve import rotated_targets

    repos = ["a", "b", "c", "d"]
    base = datetime(2026, 12, 11, 4, 15, tzinfo=UTC)
    firsts = [
        rotated_targets(
            repos, base + timedelta(seconds=CONST_ROADMAP_RESOLVE_ROTATION_SECONDS * n)
        )[0]
        for n in range(4)
    ]
    assert sorted(firsts) == repos
    # Two runs in one period read in the same order, and no repository is lost or doubled.
    assert rotated_targets(repos, base) == rotated_targets(repos, base + timedelta(minutes=30))
    assert sorted(rotated_targets(repos, base)) == repos
    assert rotated_targets([], base) == []


def test_resolve_with_a_large_first_repo_still_reads_the_second_repo_in_one_run(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    git_repo: Path,  # noqa: F811
    git_fake: GitFake,
    known_hosts: Path,
    model_fake: ModelFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The first repository has 5 eligible items and the limit is 5: it takes a share, and the
    second repository takes the rest, in the same run (#9456)."""
    config(service={"repos": [_ONE, _TWO]})
    _freeze_the_row_start(monkeypatch, 0)
    opened = _install_repo_stores(_repo_stores(5, 5))
    _fake_clones(git_fake)
    for _ in range(5):
        model_fake.answer(AnswerReply())
    monkeypatch.chdir(tmp_path)

    result = cli("roadmap", "resolve", "--plan", "--limit", "5")

    assert result.exit_code == 0, result.output
    assert sorted(opened) == [_ONE, _TWO]
    lines = _item_lines(result.output)
    assert len(lines) == 5
    first, second = opened
    assert sum(first in line for line in lines) == 3
    assert sum(second in line for line in lines) == 2


def test_resolve_plan_runs_in_turn_reach_each_repository_of_the_service(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    git_repo: Path,  # noqa: F811
    git_fake: GitFake,
    known_hosts: Path,
    model_fake: ModelFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With 3 repositories, 3 eligible items each and a limit of 1, a plan run writes no mark, so
    the queue does not move. Over 3 runs of the schedule, each repository is still read (#9456)."""
    config(service={"repos": [_ONE, _TWO, _THREE]})
    _fake_clones(git_fake)
    for _ in range(3):
        model_fake.answer(AnswerReply())
    monkeypatch.chdir(tmp_path)
    read: list[str] = []
    for run in range(3):
        _freeze_the_row_start(monkeypatch, run)
        opened = _install_repo_stores(_repo_stores(3, 3, 3))
        assert cli("roadmap", "resolve", "--plan", "--limit", "1").exit_code == 0
        read.append(opened[0])

    assert sorted(read) == sorted([_ONE, _TWO, _THREE])


def test_two_plan_runs_over_an_unchanged_item_send_it_to_the_model_twice(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    git_repo: Path,  # noqa: F811
    git_fake: GitFake,
    known_hosts: Path,
    model_fake: ModelFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A plan run writes no mark, so a later run sends the same item to the model again. The spec
    says so, and the input hash of a live run stops it (#9456)."""
    config(service={"repos": [_ONE]})
    stores = _repo_stores(1)
    _install_repo_stores(stores)
    _fake_clones(git_fake)
    for _ in range(2):
        model_fake.answer(AnswerReply())
    monkeypatch.chdir(tmp_path)

    seeded = list(stores[_ONE].writes)

    for _ in range(2):
        assert cli("roadmap", "resolve", "--plan", "--limit", "1").exit_code == 0

    assert stores[_ONE].writes == seeded
    assert model_fake.call_count == 2
