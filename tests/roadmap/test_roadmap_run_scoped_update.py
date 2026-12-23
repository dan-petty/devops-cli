"""The scoped intake of one issue, the watch round of named pull requests, and the poll that
reconciles after a lost delivery (#1533). The scoped intake reads every issue through the listing
snapshot (#3670). A watch round with pull request numbers reads those pull requests only (#4413).
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import httpx2
import pytest

from devops_cli.ai.client import LLMClient
from devops_cli.config.constants import (
    CONST_ROADMAP_WATCH_LEDGER_FILENAME,
)
from devops_cli.config.settings import AIConfig
from devops_cli.roadmap.intake.intake_model import GatewayIntakeModel, ModelProposal
from devops_cli.roadmap.run import service_state_dir
from devops_cli.roadmap.state_stores import read_intake_record
from devops_cli.roadmap.stores.github_store import GitHubRoadmapStore
from devops_cli.roadmap.stores.listing_snapshot import intake_listing
from devops_cli.roadmap.stores.store import CloseReason, ItemField, StageRecordKey
from devops_cli.roadmap.watch_row import watch_round
from tests.support.fakes.embeddings import FakeEmbedder
from tests.support.fakes.github import API, GitHubApiFake, RunnerSession, github_json
from tests.support.fakes.http import WebFake
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.process import ProcessFake
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.llm_stream_fakes import serve_llm
from tests.support.roadmap_intake import FINISHED, on_github
from tests.support.roadmap_run import (
    NOW,
    REPO,
    REPO_DIR,
    TWENTY_MINUTES_AGO,
    IntakeModel,
    intake_table,
    make_candidates,
    poll_round,
    read_schedule,
    stamp_successes,
)

pytestmark = pytest.mark.usefixtures("keyring_store")

_HEAD = "4" * 40

_INFRA_CHECK = "Semantic PR title"


@pytest.fixture
def github_api(github_api_and_gh: tuple[GitHubApiFake, ProcessFake]) -> GitHubApiFake:
    """GitHub's API faked for every GitHub session."""
    api, _process = github_api_and_gh
    return api


def _plan_branch(pull: int) -> str:
    """The branch of the plan draft `pull`. The tests stage the draft 42 for issue #1 and the
    draft 43 for issue #2, and the branch of a plan names its issue."""
    return f"feat/{pull - 41}-plan"


def _staged_draft(store: InMemoryRoadmapStore, pull: int) -> int:
    """An open Item of `store` whose record names the staged draft `pull`."""
    issue = store.seed_issue(f"Plan {pull}", fields={ItemField.PRIORITY: "P1-High"})
    item = store.item(issue)
    assert item is not None
    store.set_marks(item, {StageRecordKey.PR: str(pull), StageRecordKey.BRANCH: _plan_branch(pull)})
    return issue


def _route_open_draft(api: GitHubApiFake, pull: int) -> None:
    """Answer the reads of the open plan draft `pull`, whose infra check fails, so that the round
    reads it and takes no ready path."""
    api.route(
        "GET",
        f"/repos/{REPO}/pulls/{pull}",
        github_json(
            {
                "number": pull,
                "state": "open",
                "merged": False,
                "draft": True,
                "body": f"The plan of pull {pull}.",
                "head": {"sha": _HEAD, "ref": _plan_branch(pull)},
                "base": {"ref": "main", "repo": {"default_branch": "main"}},
            }
        ),
    )
    api.route(
        "GET",
        f"/repos/{REPO}/commits/{_HEAD}/check-runs",
        github_json(
            {"check_runs": [{"name": _INFRA_CHECK, "status": "completed", "conclusion": "failure"}]}
        ),
    )


def _watch(store: InMemoryRoadmapStore, tmp_path: Path, *pulls: int) -> None:
    """Run a watch round of the pull requests `pulls`, and of no other."""
    repo_dir = tmp_path / REPO_DIR
    repo_dir.mkdir(parents=True, exist_ok=True)
    watch_round(
        store,
        repo=REPO,
        ledger_path=repo_dir / CONST_ROADMAP_WATCH_LEDGER_FILENAME,
        repo_dir=repo_dir,
        now=NOW,
        pull_numbers=pulls,
    )


def _for_pull(requests: list[str], pull: int) -> list[str]:
    """Each request of `requests` that names pull request `pull`."""
    return [request for request in requests if f"/pulls/{pull}" in request]


@pytest.mark.usefixtures("cluster")
def test_a_watch_round_of_named_pull_requests_reads_no_other_pull_request(
    github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """A round of one number reads that pull request only, a round of two numbers reads the two, and
    a number that matches no staged draft sends no request (#4413)."""
    store, _, _ = make_candidates(0)
    _staged_draft(store, 42)
    _staged_draft(store, 43)
    _route_open_draft(github_api, 42)
    _route_open_draft(github_api, 43)
    start = len(github_api.requested)

    _watch(store, tmp_path, 42)
    pull_round = github_api.requested[start:]
    start = len(github_api.requested)
    _watch(store, tmp_path, 42, 43)
    suite_round = github_api.requested[start:]
    start = len(github_api.requested)
    _watch(store, tmp_path, 99)

    assert (
        bool(_for_pull(pull_round, 42)),
        _for_pull(pull_round, 43),
        bool(_for_pull(suite_round, 42)),
        bool(_for_pull(suite_round, 43)),
        _for_pull(github_api.requested[start:], 99),
        (tmp_path / REPO_DIR / CONST_ROADMAP_WATCH_LEDGER_FILENAME).exists(),
        (tmp_path / REPO_DIR / "schedule.json").exists(),
    ) == (True, [], True, True, [], True, False)


@pytest.mark.parametrize("action", ["opened", "edited", "reopened"])
def test_an_issues_delivery_intakes_only_its_issue_and_writes_no_last_success(
    action: str, tmp_path: Path
) -> None:
    """Scoped intake (`run_intake_step(..., item_number=2)`) decides and places only the issue it
    names: the model judges it alone, only it gets labels, and `schedule.json` keeps each job's
    last success as it was (ADR 0077, #4567)."""
    from devops_cli.roadmap.steps.intake import run_intake_step

    store, _, _ = make_candidates(3)
    stamp_successes(tmp_path, intake=TWENTY_MINUTES_AGO)
    model = IntakeModel()

    report = run_intake_step(
        store,
        repo=REPO,
        repo_dir=tmp_path / REPO_DIR,
        item_number=2,
        now=NOW,
        model=model,
    )

    assert (
        report.item,
        model.asked,
        sorted({write.number for write in store.job_writes()}),
        [store.item(number) is not None for number in (1, 2, 3)],
        read_schedule(tmp_path),
    ) == (
        2,
        ["candidate 2"],
        [2],
        [False, True, False],
        {"intake": TWENTY_MINUTES_AGO.isoformat()},
    )


@pytest.mark.parametrize("lost", ["opened", "reopened"])
def test_a_poll_after_a_scoped_update_decides_the_lost_delivery_and_not_the_handled_one(
    lost: str, tmp_path: Path
) -> None:
    """Test first for #2009: scoped intake of issue 2 runs, and the delivery of issue 1 is lost.
    The next poll comes before intake's interval and decides issue 1 without deciding issue 2
    again (#4567)."""
    from devops_cli.roadmap.steps.intake import run_intake_step

    store, clock, _ = make_candidates(1)
    if lost == "reopened":
        store.close_by_hand(1, CloseReason.NOT_PLANNED)
        clock.now = NOW - timedelta(minutes=5)
        store.reopen_issue(1)
    delivered = store.seed_issue("candidate 2")
    stamp_successes(tmp_path, intake=TWENTY_MINUTES_AGO)
    model = IntakeModel()
    ran: list[str] = []

    run_intake_step(
        store,
        repo=REPO,
        repo_dir=tmp_path / REPO_DIR,
        item_number=delivered,
        now=NOW,
        model=model,
    )
    after_update = read_schedule(tmp_path)
    jobs = poll_round(
        store, tmp_path, now=NOW + timedelta(minutes=5), table=intake_table(model, ran)
    )

    assert (
        after_update,
        jobs,
        model.asked,
        store.item(1) is not None,
        store.item(delivered) is not None,
    ) == (
        {"intake": TWENTY_MINUTES_AGO.isoformat()},
        ("intake",),
        ["candidate 2", "candidate 1"],
        True,
        True,
    )


def test_a_new_issue_whose_delivery_was_lost_makes_intake_due_at_the_next_poll(
    tmp_path: Path,
) -> None:
    """Test first for #4540: intake decides candidate 1, then candidate 2 opens and no scoped
    update runs for it. The next poll comes before intake's interval and runs intake, which
    decides candidate 2. A new pull request after it makes intake due at no poll."""
    store, _, _ = make_candidates(1)
    model = IntakeModel()
    table = intake_table(model, [])
    poll_round(store, tmp_path, table=table)
    store.seed_issue("candidate 2")

    lost = poll_round(store, tmp_path, now=NOW + timedelta(minutes=5), table=table)
    store.seed_pull("a pull request", head_ref="feat/1-a-change")
    after_pull = poll_round(store, tmp_path, now=NOW + timedelta(minutes=10), table=table)

    assert (lost, after_pull, model.asked) == (
        ("intake",),
        (),
        ["candidate 1", "candidate 2"],
    )


def test_a_new_issue_that_its_scoped_update_decided_costs_the_next_intake_no_model_request(
    tmp_path: Path,
) -> None:
    """Test first for #4540: the scoped update of new candidate 2 decides it. The scoped update
    does not mark the issue as seen, so the next poll runs intake. That intake finds nothing to
    decide and sends no model request, and the poll after it runs no intake."""
    from devops_cli.roadmap.steps.intake import run_intake_step

    store, _, _ = make_candidates(1)
    model = IntakeModel()
    table = intake_table(model, [])
    poll_round(store, tmp_path, table=table)
    opened = store.seed_issue("candidate 2")
    run_intake_step(
        store,
        repo=REPO,
        repo_dir=tmp_path / REPO_DIR,
        item_number=opened,
        now=NOW + timedelta(minutes=1),
        model=model,
    )
    asked = list(model.asked)

    jobs = (
        poll_round(store, tmp_path, now=NOW + timedelta(minutes=5), table=table),
        poll_round(store, tmp_path, now=NOW + timedelta(minutes=10), table=table),
    )

    assert (asked, jobs, model.asked) == (
        ["candidate 1", "candidate 2"],
        (("intake",), ()),
        ["candidate 1", "candidate 2"],
    )


def test_a_scoped_update_keeps_the_entries_and_the_pending_flag_a_capped_round_left(
    tmp_path: Path,
) -> None:
    """A capped round decides five of seven candidates and leaves a fresh one. A scoped update of
    candidate 6 adds its entry, keeps the five others and keeps intake due. The next poll decides
    candidate 7 alone."""
    from devops_cli.roadmap.steps.intake import run_intake_step

    store, _, titles = make_candidates(7)
    model = IntakeModel()
    table = intake_table(model, [])
    poll_round(store, tmp_path, table=table)

    run_intake_step(
        store,
        repo=REPO,
        repo_dir=tmp_path / REPO_DIR,
        item_number=6,
        now=NOW + timedelta(minutes=1),
        model=model,
    )
    record = read_intake_record(tmp_path / REPO_DIR / "intake.json")
    asked = len(model.asked)
    poll_round(store, tmp_path, now=NOW + timedelta(minutes=5), table=table)

    assert (record.pending, sorted(record.waiting), model.asked[asked:]) == (
        True,
        [1, 2, 3, 4, 5, 6],
        [titles[6]],
    )


_AI_SERIES = (
    "devops_cli_ai_requests_total",
    "devops_cli_ai_tokens_total",
    "devops_cli_ai_spend_usd_total",
)


def test_the_model_requests_of_a_scoped_intake_carry_the_intake_row(
    tmp_path: Path, web: WebFake, embedder: FakeEmbedder, otlp: FakeCollector
) -> None:
    """Test first for #4522: the model request of the scoped intake of an `issues.opened`
    delivery names the row `intake` on its request, token and spend series, as the job counter
    of the same update does, and not `other`."""
    store, _, _ = make_candidates(1)
    proposal = ModelProposal(
        type="type/feature",
        type_reason="it adds a capability.",
        priority="P2-Medium",
        priority_reason="useful, not urgent.",
        value="Medium",
        value_reason="it helps maintainers.",
        effort="Low",
        effort_reason="one module.",
    )
    reply = {
        "id": "cmpl-test",
        "object": "chat.completion",
        "model": "gpt-4o",
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": proposal.model_dump_json()},
                "finish_reason": "stop",
            }
        ],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
    }
    serve_llm(web, lambda _request: httpx2.Response(200, json=reply))
    client = LLMClient(
        AIConfig(provider="openai", model="gpt-4o", api_base_url="https://example.com/v1"),
        api_key="sk-test",
        cache_enabled=False,
    )
    model = GatewayIntakeModel(AIConfig(), embedder=embedder, client=client)

    from devops_cli.roadmap.steps.intake import run_intake_step

    run_intake_step(
        store,
        repo=REPO,
        repo_dir=tmp_path / REPO_DIR,
        item_number=1,
        now=NOW,
        model=model,
    )

    assert {
        name: sorted({attributes["row"] for attributes, _ in otlp.points(name)})
        for name in _AI_SERIES
    } == {name: ["intake"] for name in _AI_SERIES}


def test_a_scoped_intake_with_a_kept_snapshot_reads_only_the_issues_changed_since_it(
    tmp_path: Path,
) -> None:
    """Test first for #3670: the intake of the Service reads every issue through the snapshot in
    its state directory. With a snapshot of 250 items kept, one of them open, the delivery of a new
    issue sends one listing request of the open issues and one of the issues changed since the
    watermark, and no read of the whole listing; the new issue is placed."""
    github, _ = on_github()
    for number in range(1, 251):
        changed = NOW - timedelta(days=2, minutes=number)
        github.seed_issue(number, f"feat: item {number}", labels=FINISHED, updated_at=changed)
        if number > 1:
            github.issues[number]["state"] = "closed"
    listing = intake_listing(service_state_dir(tmp_path))

    def store() -> GitHubRoadmapStore:
        return GitHubRoadmapStore(
            REPO, runner=github, session=RunnerSession(github), listing=listing
        )

    store().issues()
    github.seed_issue(251, "feat: new idea", updated_at=NOW)
    start = len(github.calls)

    from devops_cli.roadmap.steps.intake import run_intake_step

    run_intake_step(
        store(),
        repo=REPO,
        repo_dir=tmp_path / REPO_DIR,
        item_number=251,
        now=NOW,
        model=IntakeModel(),
    )

    listings = [
        args[0]
        for args in github.calls[start:]
        if args[0].startswith(f"{API}/repos/{REPO}/issues?")
    ]
    assert (listings, [label for label in github.labels(251) if "priority" in label]) == (
        [
            f"{API}/repos/{REPO}/issues?state=open&per_page=100",
            f"{API}/repos/{REPO}/issues?state=all&sort=updated&direction=desc"
            "&since=2026-10-02T11:58:00Z&per_page=100",
        ],
        ["priority/p2-medium"],
    )


@pytest.mark.usefixtures("cluster")
def test_a_watch_round_starts_its_inflow_series(
    github_api: GitHubApiFake, tmp_path: Path, otlp: FakeCollector
) -> None:
    """Test first for #9153: the watch round starts a zero person cause inflow series for its
    repository and the cause `watch_cycles` before the first item."""
    from devops_cli.telemetry.instruments import ROADMAP_PERSON_CAUSE_INFLOW_TOTAL

    store, _, _ = make_candidates(0)
    _staged_draft(store, 42)
    _route_open_draft(github_api, 42)

    _watch(store, tmp_path, 42)

    assert otlp.points(ROADMAP_PERSON_CAUSE_INFLOW_TOTAL.name) == [
        ({"repo": REPO, "cause": "watch_cycles"}, 0.0)
    ]
