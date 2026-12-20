"""The scoped update that a webhook delivery runs at once, and the poll that reconciles after it
(#1533). The scoped intake reads every issue through the listing snapshot (#3670), a pull
request, review or check suite delivery runs the watch row scoped to its pull requests (#4413),
a trusted comment runs the row that its text wakes, on the checkout of that row's lane
(#4415), and a published release delivery comments the closed issues of its release (#4416).
"""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

import httpx2
import pytest

from devops_cli.ai.client import LLMClient
from devops_cli.config.constants import (
    CONST_GITHUB_CLONE_URL,
    CONST_ROADMAP_IMPLEMENT_COMMENT_MARKER,
    CONST_ROADMAP_RELEASE_LEDGER_FILENAME,
    CONST_ROADMAP_WATCH_LEDGER_FILENAME,
)
from devops_cli.config.settings import AIConfig
from devops_cli.k8s.cluster_job import ITEM_LABEL
from devops_cli.models.webhooks import WebhookRelease
from devops_cli.roadmap.intake.intake_model import GatewayIntakeModel, ModelProposal
from devops_cli.roadmap.run import (
    SCOPED_UPDATES,
    JobOutcome,
    WebhookDelivery,
    lane_clone_dirname,
    lane_of_row,
    run_scoped_update,
    service_state_dir,
)
from devops_cli.roadmap.state_stores import read_intake_record
from devops_cli.roadmap.stores.github_store import GitHubRoadmapStore
from devops_cli.roadmap.stores.listing_snapshot import intake_listing
from devops_cli.roadmap.stores.store import (
    CloseReason,
    ImplementRecordKey,
    ItemField,
    StageRecordKey,
)
from tests.support.fakes.embeddings import FakeEmbedder
from tests.support.fakes.git import GitFake
from tests.support.fakes.github import API, GitHubApiFake, RunnerSession, github_json
from tests.support.fakes.http import WebFake
from tests.support.fakes.kubernetes import FakeCluster
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.process import ProcessAnswer, ProcessFake
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.gh_process import answer_gh
from tests.support.llm_stream_fakes import serve_llm
from tests.support.roadmap_intake import FINISHED, on_github
from tests.support.roadmap_run import (
    NOW,
    REPO,
    REPO_DIR,
    TWENTY_MINUTES_AGO,
    IntakeModel,
    bare_remote,
    intake_table,
    make_candidates,
    poll_round,
    read_schedule,
    serve_as,
    stamp_successes,
    webhook_delivery,
)

pytestmark = pytest.mark.usefixtures("keyring_store")

# The `pull_request` actions that change the state or the checks of a staged draft.
_PULL_ACTIONS = (
    "opened",
    "reopened",
    "synchronize",
    "closed",
    "labeled",
    "unlabeled",
    "ready_for_review",
)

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


def _delivery(event: str, action: str, *pulls: int) -> WebhookDelivery:
    """A delivery of `event` with `action` that names pull requests `pulls`."""
    return WebhookDelivery(repo=REPO, event=event, action=action, pull_numbers=pulls)


def _comment(text: str, number: int) -> WebhookDelivery:
    """A delivery of the comment `text` that a trusted person wrote on issue `number`."""
    return WebhookDelivery(
        repo=REPO, event="issue_comment", action="created", number=number, comment=text
    )


def _for_pull(requests: list[str], pull: int) -> list[str]:
    """Each request of `requests` that names pull request `pull`."""
    return [request for request in requests if f"/pulls/{pull}" in request]


def _blocked_with_retry(store: InMemoryRoadmapStore) -> int:
    """A Blocked item that a stop of the implement job left, its stop comment, and the retry
    comment of a person after it."""
    number = store.seed_issue("fix(cli): the job stopped", fields={ItemField.PRIORITY: "P1-High"})
    item = store.item(number)
    assert item is not None
    store.set_field(
        item,
        ItemField.STATUS,
        "Blocked",
        marks={
            ImplementRecordKey.STOPPED: "group 2",
            ImplementRecordKey.JOB: "devops-cli-runner-1",
            ImplementRecordKey.JOB_STATE: "failed",
        },
    )
    store.seed_comment(
        number,
        f"{CONST_ROADMAP_IMPLEMENT_COMMENT_MARKER}\nStopped at group 2.",
        author_association="NONE",
    )
    store.as_actor("owner").comment(number, "implement: retry")
    return number


def test_a_comment_delivery_runs_the_row_that_its_text_wakes(
    github_api: GitHubApiFake,
    child_argvs: list[list[str]],
    git_fake: GitFake,
    tmp_path: Path,
    cluster: FakeCluster,
) -> None:
    """Test first for #4415: a delivery of a comment runs the row that its text wakes, scoped to the
    issue it names. `implement: retry` runs the `implement` row on the checkout of its lane, and its
    own rule clears the stop of the item. Any other comment runs the `refine` row, which creates
    the `roadmap-refine` unit of the one item that the reply names, reads no clone and calls no
    model (#4568)."""
    from devops_cli.roadmap.run import scoped_update_of

    # The lane clones that the Service's rows read, and the origin they clone (#5553).
    git_fake.answer(
        lambda call: "remote get-url" in " ".join(call.argv),
        ProcessAnswer(stdout=f"https://github.com/{REPO}.git\n"),
    )
    serve_as(CONST_GITHUB_CLONE_URL.format(repo=REPO), bare_remote(tmp_path))
    store, _, _ = make_candidates(3)
    blocked = _blocked_with_retry(store)
    target = store.seed_issue(
        "needs a reply", fields={ItemField.PRIORITY: "P2-Medium", ItemField.STATUS: "New"}
    )

    rows = {
        text: scoped_update_of(_comment(text, blocked)) for text in ("implement: retry", "reply")
    }
    seeded = len(store.job_writes())
    reply = run_scoped_update(_comment("reply", target), store, data_dir=tmp_path, now=NOW)
    reply_writes = len(store.job_writes()) - seeded
    unnumbered = run_scoped_update(
        WebhookDelivery(repo=REPO, event="issue_comment", action="created", comment="reply"),
        store,
        data_dir=tmp_path,
        now=NOW,
    )
    retry = run_scoped_update(
        _comment("implement: retry", blocked), store, data_dir=tmp_path, now=NOW
    )
    item = store.item(blocked)
    assert item is not None

    created = [
        call[1]["body"]["metadata"]["labels"][ITEM_LABEL]
        for call in cluster.custom_objects.calls
        if call[0] == "create_namespaced_custom_object" and call[1]["plural"] == "workflows"
    ]
    assert (
        {text: (update.job, lane_of_row(update.job)) for text, update in rows.items()},
        created,
        reply,
        reply_writes,
        unnumbered,
        retry,
        (item.status, item.job_record.get(ImplementRecordKey.STOPPED)),
        {
            lane: any(lane_clone_dirname(lane) in " ".join(argv) for argv in child_argvs)
            for lane in ("refine", "implement")
        },
    ) == (
        {"implement: retry": ("implement", "implement"), "reply": ("refine", "refine")},
        [str(target)],
        JobOutcome(),
        0,
        JobOutcome(),
        JobOutcome(queue=0),
        ("Ready", None),
        {"refine": False, "implement": True},
    )


def test_the_issues_actions_run_a_scoped_intake_on_the_lane_of_intake() -> None:
    """`issues` opened, edited and reopened each run intake of one issue, on the lane of intake,
    each pull request, review and check suite action runs the watch row, on the lane of
    watch, and a published `release` delivery runs the `release_comments` row, on the lane of that
    row (#1534, #4413, #4416, #5553)."""
    assert {
        key: (update.job, lane_of_row(update.job)) for key, update in SCOPED_UPDATES.items()
    } == {
        **{("pull_request", action): ("watch", "watch") for action in _PULL_ACTIONS},
        ("pull_request_review", "submitted"): ("watch", "watch"),
        ("check_suite", "completed"): ("watch", "watch"),
        ("release", "published"): ("release_comments", "release_comments"),
    }
    assert {
        lane_of_row(update.job, {"status": ["watch"]})
        for key, update in SCOPED_UPDATES.items()
        if key[0] != "issues" and key[0] != "release"
    } == {"status"}


def test_a_release_delivery_comments_its_closed_issue_once(
    gh_edge: ProcessFake, tmp_path: Path
) -> None:
    """Test first for #4416: a published `release` delivery runs the `release_comments` row scoped
    to its release, on the lane of that row. It posts `Released in <tag>` once on each closed issue
    of the release, writes the flag in `release_comments.json`, and posts no `Live since` comment,
    which the round of the row keeps for the images of the release."""
    store, _, _ = make_candidates(123)
    answer_gh(
        gh_edge,
        "api",
        f"repos/{REPO}/issues/21",
        stdout=json.dumps(
            {
                "number": 21,
                "state": "closed",
                "body": "Closes #123",
                "pull_request": {"url": f"https://api.github.com/repos/{REPO}/pulls/21"},
            }
        ),
    )
    answer_gh(
        gh_edge,
        "api",
        f"repos/{REPO}/issues/123",
        stdout=json.dumps({"number": 123, "state": "closed", "body": "the item"}),
    )
    delivery = WebhookDelivery(
        repo=REPO,
        event="release",
        action="published",
        release=WebhookRelease(
            tag_name="v1.2.3",
            html_url="https://example.com/releases/tag/v1.2.3",
            body="* **a:** x ([#21](https://example.com/issues/21))\n",
            published_at=NOW,
        ),
    )

    first = run_scoped_update(delivery, store, data_dir=tmp_path, now=NOW)
    posted = [comment.body.split("\n")[0] for comment in store.comments_on(123)]
    second = run_scoped_update(delivery, store, data_dir=tmp_path, now=NOW)
    again = [comment.body.split("\n")[0] for comment in store.comments_on(123)]
    ledger = json.loads(
        (tmp_path / REPO_DIR / CONST_ROADMAP_RELEASE_LEDGER_FILENAME).read_text(encoding="utf-8")
    )
    update = SCOPED_UPDATES[("release", "published")]

    assert (
        first,
        second,
        (posted, again),
        [line for line in again if " live " in line],
        ledger["releases"]["v1.2.3"],
        (update.job, lane_of_row(update.job)),
    ) == (
        JobOutcome(),
        JobOutcome(),
        (["<!-- devops roadmap release v1.2.3 released -->"],) * 2,
        [],
        {"released": True, "live": False},
        ("release_comments", "release_comments"),
    )


@pytest.mark.usefixtures("cluster")
def test_a_pull_request_delivery_runs_the_scoped_watch_round(
    github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """A `pull_request` delivery reads only the pull request it names, a `check_suite` delivery
    reads each pull request of the suite, and a delivery that matches no staged draft sends no
    request (#4413)."""
    store, _, _ = make_candidates(0)
    _staged_draft(store, 42)
    _staged_draft(store, 43)
    _route_open_draft(github_api, 42)
    _route_open_draft(github_api, 43)
    start = len(github_api.requested)

    run_scoped_update(
        _delivery("pull_request", "synchronize", 42), store, data_dir=tmp_path, now=NOW
    )
    pull_round = github_api.requested[start:]
    start = len(github_api.requested)
    run_scoped_update(
        _delivery("check_suite", "completed", 42, 43), store, data_dir=tmp_path, now=NOW
    )
    suite_round = github_api.requested[start:]
    start = len(github_api.requested)
    unmatched = run_scoped_update(
        _delivery("pull_request", "synchronize", 99), store, data_dir=tmp_path, now=NOW
    )

    assert (
        bool(_for_pull(pull_round, 42)),
        _for_pull(pull_round, 43),
        bool(_for_pull(suite_round, 42)),
        bool(_for_pull(suite_round, 43)),
        _for_pull(github_api.requested[start:], 99),
        unmatched,
        (tmp_path / REPO_DIR / CONST_ROADMAP_WATCH_LEDGER_FILENAME).exists(),
        (tmp_path / REPO_DIR / "schedule.json").exists(),
    ) == (True, [], True, True, [], JobOutcome(), True, False)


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


def test_an_issues_delivery_that_names_no_issue_number_decides_nothing(tmp_path: Path) -> None:
    """An `issues` delivery is no longer in `SCOPED_UPDATES` (#4567), so `run_scoped_update`
    returns None and writes nothing."""
    store, _, _ = make_candidates(2)
    model = IntakeModel()

    outcome = run_scoped_update(
        WebhookDelivery(repo=REPO, event="issues", action="opened"),
        store,
        data_dir=tmp_path,
        now=NOW,
        model=model,
    )

    assert (
        outcome,
        model.asked,
        store.job_writes(),
        (tmp_path / REPO_DIR / "intake.json").exists(),
    ) == (None, [], [], False)


def test_an_edit_of_an_item_and_an_event_with_no_scoped_update_change_nothing(
    tmp_path: Path,
) -> None:
    """Scoped intake on an already-placed Item that holds its Status decides nothing and writes no
    record. An Item with no Status gets Status New from its label state, as in a batch pass
    (`test_intake_row_restores_status_new_on_reopened_item_with_no_model_call`). Events not in
    `SCOPED_UPDATES` return None from `run_scoped_update` (#4567)."""
    from devops_cli.roadmap.steps.intake import run_intake_step

    store, _, _ = make_candidates(0)
    placed = store.seed_issue(
        "placed", fields={ItemField.PRIORITY: "P2-Medium", ItemField.STATUS: "New"}
    )
    model = IntakeModel()

    def run(delivery: WebhookDelivery) -> JobOutcome | None:
        return run_scoped_update(delivery, store, data_dir=tmp_path, now=NOW, model=model)

    scoped_report = run_intake_step(
        store,
        repo=REPO,
        repo_dir=tmp_path / REPO_DIR,
        item_number=placed,
        now=NOW,
        model=model,
    )
    closed = run(webhook_delivery("closed", placed))
    requested = run(webhook_delivery("requested", placed, event="check_suite"))

    assert (
        scoped_report.placed,
        closed,
        requested,
        model.asked,
        store.job_writes(),
        (tmp_path / REPO_DIR / "intake.json").exists(),
    ) == (0, None, None, [], [], False)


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
    its state directory. With a snapshot of 250 items kept, the delivery of a new issue sends one
    listing request, of the issues changed since the watermark, and no read of the whole
    listing; the new issue is placed."""
    github, _ = on_github()
    for number in range(1, 251):
        changed = NOW - timedelta(days=2, minutes=number)
        github.seed_issue(number, f"feat: item {number}", labels=FINISHED, updated_at=changed)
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
            f"{API}/repos/{REPO}/issues?state=all&sort=updated&direction=desc"
            "&since=2026-10-02T11:58:00Z&per_page=100"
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

    run_scoped_update(
        _delivery("pull_request", "synchronize", 42), store, data_dir=tmp_path, now=NOW
    )

    assert otlp.points(ROADMAP_PERSON_CAUSE_INFLOW_TOTAL.name) == [
        ({"repo": REPO, "cause": "watch_cycles"}, 0.0)
    ]
