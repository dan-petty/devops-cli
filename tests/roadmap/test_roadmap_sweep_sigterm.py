"""A SIGTERM while a sweep holds the lock releases the lock and ends the sweep with status 143
(#11404).

The tests raise a real SIGTERM in the test process only after they see the handler of
`sigterm_raises`, so a defect fails the test and does not end the worker.
"""

from __future__ import annotations

import json
import signal
from collections.abc import Sequence
from datetime import timedelta
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from devops_cli.config.constants import CONST_ROADMAP_WATCH_LEDGER_FILENAME
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.k8s.cluster_job import RUNNER_TEMPLATE, UNIT_KEY_ANNOTATION
from devops_cli.roadmap import watch_row
from devops_cli.roadmap.attempt_kill import AttemptKilled
from devops_cli.roadmap.fix_checks_row import FixChecksRound
from devops_cli.roadmap.review_row import ReviewRound
from devops_cli.roadmap.stores.store import ImplementRecordKey, ImplementResult, ItemField
from devops_cli.roadmap.sweep import acquire_sweep_lock
from devops_cli.roadmap.watch_row import WatchLedger, WatchLedgerEntry, watch_round
from tests.support.fakes.github import (
    GitHubApiFake,
    github_json,
    route_compare_files,
    route_file,
)
from tests.support.fakes.kubernetes import FakeCluster, api_exception
from tests.support.fakes.process import ProcessAnswer, ProcessFake
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.job_templates import cronjob_template
from tests.support.paths import REPO_ROOT
from tests.support.roadmap_run import NOW, REPO

pytestmark = pytest.mark.usefixtures("keyring_store", "cluster")

HEAD_FAIL = "1" * 40
HEAD_PASS = "3" * 40
_PRE_MERGE_PATH = "openspec/changes/8585-hold-a-merge-until-its-pre/tasks.md"
_PRE_MERGE_STEP = "Run the live move"
_PRE_MERGE_TASKS = (
    "# Tasks\n\n"
    "## 1. The code\n\n- [x] 1.1 Write the code\n\n"
    f"## 2. Agent step before the merge\n\n- [ ] {_PRE_MERGE_STEP}\n"
)


def test_a_sigterm_while_the_lock_is_held_releases_the_lock() -> None:
    lock = MagicMock()
    lock.acquire.return_value = True
    client = MagicMock()
    client.lock.return_value = lock
    before = signal.getsignal(signal.SIGTERM)

    with (
        pytest.raises(AttemptKilled) as killed,
        acquire_sweep_lock("example/app", client=client) as acquired,
    ):
        assert acquired is True
        assert signal.getsignal(signal.SIGTERM) not in (before, signal.SIG_DFL, None)
        signal.raise_signal(signal.SIGTERM)

    assert (killed.value.exit_status, lock.release.call_count) == (143, 1)


def test_the_lock_is_released_on_a_normal_exit_and_on_another_error() -> None:
    lock = MagicMock()
    lock.acquire.return_value = True
    client = MagicMock()
    client.lock.return_value = lock

    with acquire_sweep_lock("example/app", client=client) as acquired:
        assert acquired is True
    assert lock.release.call_count == 1

    lock.release.reset_mock()
    with (
        pytest.raises(RuntimeError, match="a fault of the row"),
        acquire_sweep_lock("example/app", client=client) as acquired,
    ):
        assert acquired is True
        raise RuntimeError("a fault of the row")
    assert lock.release.call_count == 1


def test_the_sweep_uses_sigterm_raises_and_no_other_handler() -> None:
    sweep_source = (REPO_ROOT / "src" / "devops_cli" / "roadmap" / "sweep.py").read_text(
        encoding="utf-8"
    )
    jobs_source = (REPO_ROOT / "src" / "devops_cli" / "commands" / "roadmap_jobs.py").read_text(
        encoding="utf-8"
    )

    assert "from devops_cli.roadmap.attempt_kill import" in sweep_source
    assert "sigterm_raises" in sweep_source
    assert "signal.signal" not in sweep_source
    assert "signal.signal" not in jobs_source


def _graphql_pr_node(
    number: int,
    head: str,
    *,
    is_draft: bool = False,
    body: str = "",
    check_state: str = "SUCCESS",
    check_conclusion: str = "SUCCESS",
    head_ref: str | None = None,
    author: str = "devops-cli-service[bot]",
) -> dict[str, Any]:
    return {
        "number": number,
        "title": "feat: test",
        "body": body,
        "isDraft": is_draft,
        "labels": {"nodes": []},
        "mergeable": "MERGEABLE",
        "headRefOid": head,
        "headRefName": head_ref,
        "baseRefName": "main",
        "author": {"login": author},
        "commits": {
            "nodes": [
                {
                    "commit": {
                        "oid": head,
                        "message": "feat: test",
                        "statusCheckRollup": {
                            "state": check_state,
                            "contexts": {
                                "nodes": [
                                    {
                                        "__typename": "CheckRun",
                                        "name": "Tests & Coverage",
                                        "status": "COMPLETED",
                                        "conclusion": check_conclusion,
                                    }
                                ]
                            },
                        },
                    }
                }
            ]
        },
    }


def _route_graphql(api: GitHubApiFake, nodes: list[dict[str, Any]]) -> None:
    api.route(
        "POST",
        "/graphql",
        github_json(
            {
                "data": {
                    "repository": {
                        "pullRequests": {
                            "nodes": nodes,
                            "pageInfo": {"hasNextPage": False, "endCursor": None},
                        }
                    }
                }
            }
        ),
    )


def _route_open_pull(
    api: GitHubApiFake,
    pull: int,
    head_ref: str,
    head: str,
    *,
    draft: bool = False,
    state: str = "open",
) -> None:
    api.route(
        "GET",
        f"/repos/{REPO}/pulls/{pull}",
        github_json(
            {
                "number": pull,
                "state": state,
                "draft": draft,
                "merged": False,
                "head": {"sha": head, "ref": head_ref},
                "base": {"ref": "main"},
            }
        ),
    )


def _route_comments(api: GitHubApiFake, pull: int) -> None:
    api.route("GET", f"/repos/{REPO}/issues/{pull}/comments?per_page=100", github_json([]))
    api.route("POST", f"/repos/{REPO}/issues/{pull}/comments", github_json({"id": 9}, status=201))


def _comment_bodies(api: GitHubApiFake, pull: int) -> list[str]:
    return [
        json.loads(sent.content)["body"]
        for sent in api.sent
        if sent.method == "POST" and sent.url.path == f"/repos/{REPO}/issues/{pull}/comments"
    ]


def _write_prior_entry(ledger_path: Path, pull: int, entry: WatchLedgerEntry) -> None:
    WatchLedger(pulls={pull: entry}).write(ledger_path)


def test_a_watch_round_stopped_in_mark_draft_restores_the_ledger_entry(
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """A SIGTERM during `mark_draft` keeps the prior ledger entry, so the next round drafts the
    pull request (#11500)."""
    api, process = github_api_and_gh
    process.answer("gh pr ready", ProcessAnswer(stdout="", returncode=0))
    store = InMemoryRoadmapStore(repo=REPO)
    issue = store.seed_issue("Broken ready PR", fields={ItemField.PRIORITY: "P1-High"})
    branch = f"feat/{issue}-broken"
    pull = store.seed_pull("feat: delivery", head_ref=branch, draft=False)
    prior = WatchLedgerEntry(head="4" * 40, verdict="ready", base="main", ready_head="4" * 40)
    ledger_path = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME
    _write_prior_entry(ledger_path, pull, prior)
    _route_graphql(
        api,
        [
            _graphql_pr_node(
                number=pull,
                head=HEAD_FAIL,
                head_ref=branch,
                body=f"Closes #{issue}",
                check_state="FAILURE",
                check_conclusion="FAILURE",
            )
        ],
    )
    _route_open_pull(api, pull, branch, HEAD_FAIL)
    route_compare_files(api, REPO, "main", HEAD_FAIL, merge_base="c" * 40)

    from devops_cli.roadmap.steps import ready as ready_steps

    calls: list[tuple[str, int, str | None]] = []

    def stopped_check(repo: str, number: int, expected: str | None) -> None:
        calls.append((repo, number, expected))
        if len(calls) == 1:
            raise AttemptKilled()

    monkeypatch.setattr(ready_steps, "_check_head", stopped_check)

    with pytest.raises(AttemptKilled) as killed:
        watch_round(store, repo=REPO, ledger_path=ledger_path, now=NOW)

    assert killed.value.exit_status == 143
    assert WatchLedger.read(ledger_path).pulls[pull] == prior

    result = watch_round(store, repo=REPO, ledger_path=ledger_path, now=NOW)

    assert len(calls) == 2
    assert pull in result.marked_draft


def test_a_watch_round_stopped_in_the_pre_merge_comment_restores_the_ledger_entry(
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """A SIGTERM during the pre-merge hold comment keeps the prior ledger entry, so the next
    round writes the comment (#11500)."""
    api, _process = github_api_and_gh
    store = InMemoryRoadmapStore(repo=REPO)
    issue = store.seed_issue("Issue 1", fields={ItemField.PRIORITY: "P1-High"})
    branch = f"feat/{issue}-deliv"
    pull = store.seed_pull("feat: delivery PR", head_ref=branch)
    prior = WatchLedgerEntry(
        head=HEAD_PASS,
        verdict="ready",
        base="main",
        pre_merge_head="4" * 40,
    )
    ledger_path = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME
    _write_prior_entry(ledger_path, pull, prior)
    _route_graphql(
        api,
        [
            _graphql_pr_node(
                number=pull,
                head=HEAD_PASS,
                head_ref=branch,
                body=f"Closes #{issue}",
            )
        ],
    )
    _route_comments(api, pull)
    route_compare_files(
        api,
        REPO,
        "main",
        HEAD_PASS,
        {"filename": _PRE_MERGE_PATH, "status": "added"},
        merge_base="c" * 40,
    )
    route_file(api, REPO, _PRE_MERGE_PATH, HEAD_PASS, _PRE_MERGE_TASKS)

    real_post = watch_row.post_client_job_comment
    calls: list[int] = []

    def stopped_post(*args: Any, **kwargs: Any) -> bool:
        calls.append(1)
        if len(calls) == 1:
            raise AttemptKilled()
        return real_post(*args, **kwargs)

    monkeypatch.setattr(watch_row, "post_client_job_comment", stopped_post)

    with pytest.raises(AttemptKilled) as killed:
        watch_round(store, repo=REPO, ledger_path=ledger_path, now=NOW)

    assert killed.value.exit_status == 143
    assert WatchLedger.read(ledger_path).pulls[pull] == prior

    result = watch_round(store, repo=REPO, ledger_path=ledger_path, now=NOW)

    comments = _comment_bodies(api, pull)
    assert (len(calls), result.held_pre_merge, len(comments)) == (2, (pull,), 1)
    assert _PRE_MERGE_STEP in comments[0]


def test_a_watch_round_restores_the_ledger_entry_on_a_devopscli_error(
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """A `DevOpsCLIError` in `_apply_due_steps` still rolls back the ledger entry (#11500)."""
    api, _process = github_api_and_gh
    store = InMemoryRoadmapStore(repo=REPO)
    issue = store.seed_issue("Issue 1", fields={ItemField.PRIORITY: "P1-High"})
    branch = f"feat/{issue}-deliv"
    pull = store.seed_pull("feat: delivery PR", head_ref=branch)
    prior = WatchLedgerEntry(head="4" * 40, verdict="ready", base="main")
    ledger_path = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME
    _write_prior_entry(ledger_path, pull, prior)
    _route_graphql(
        api,
        [
            _graphql_pr_node(
                number=pull,
                head=HEAD_PASS,
                head_ref=branch,
                body=f"Closes #{issue}",
            )
        ],
    )
    route_compare_files(api, REPO, "main", HEAD_PASS, merge_base="c" * 40)

    def failed_steps(*_args: Any, **_kwargs: Any) -> None:
        raise DevOpsCLIError("a fault of the step")

    monkeypatch.setattr(watch_row, "_apply_due_steps", failed_steps)

    with pytest.raises(DevOpsCLIError) as failed:
        watch_round(store, repo=REPO, ledger_path=ledger_path, now=NOW)

    assert "a fault of the step" in str(failed.value)
    assert WatchLedger.read(ledger_path).pulls[pull] == prior


def _delivery_draft(store: InMemoryRoadmapStore, title: str, *, drafted: bool) -> tuple[int, int]:
    """Seed an item In Review and its open delivery draft. With `drafted`, the record holds
    `implement.result` drafted and `implement.pr`, so a failed check of the draft gets a due
    `fix_checks` step; with no draft, the ready path takes no step."""
    issue = store.seed_issue(title, fields={ItemField.PRIORITY: "P1-High"})
    pull = store.seed_pull("feat: delivery PR", head_ref=f"feat/{issue}-deliv", draft=True)
    held = store.item(issue)
    assert held is not None
    store.set_field(
        held,
        ItemField.STATUS,
        "In Review",
        marks={
            ImplementRecordKey.JOB: f"devops-cli-implement-project-{issue}-abc123",
            ImplementRecordKey.JOB_STATE: "succeeded",
            ImplementRecordKey.PR: str(pull),
            ImplementRecordKey.RESULT: (
                ImplementResult.DRAFTED.value if drafted else ImplementResult.SKIPPED.value
            ),
        },
    )
    return issue, pull


def _draft_node(pull: int, issue: int, head: str, *, passed: bool) -> dict[str, Any]:
    """The GraphQL node of the delivery draft `pull` with a passed or a failed check."""
    return _graphql_pr_node(
        number=pull,
        head=head,
        is_draft=True,
        body=f"Closes #{issue}",
        head_ref=f"feat/{issue}-deliv",
        check_state="SUCCESS" if passed else "FAILURE",
        check_conclusion="SUCCESS" if passed else "FAILURE",
    )


def _stop_compare_read(monkeypatch: pytest.MonkeyPatch, head: str) -> None:
    """Raise `AttemptKilled` on the first comparison read of `head`, and call the real read
    after that."""
    real = watch_row.read_changed_files

    def stopped(owner: str, name: str, base_ref: str, head_sha: str, **kwargs: Any) -> Any:
        if head_sha == head:
            monkeypatch.setattr(watch_row, "read_changed_files", real)
            raise AttemptKilled()
        return real(owner, name, base_ref, head_sha, **kwargs)

    monkeypatch.setattr(watch_row, "read_changed_files", stopped)


def _fix_jobs(cluster: FakeCluster) -> list[dict[str, Any]]:
    return cluster.custom_objects.objects.get(("batch", "v1", "jobs"), [])


def _two_draft_case(
    api: GitHubApiFake,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    *,
    stop: bool,
) -> tuple[InMemoryRoadmapStore, Path, int, int, int, int, WatchLedgerEntry]:
    """Two open drafts: A closes a drafted delivery with a failed check and a prior ledger entry,
    B closes an item that the ready path does not take. With `stop`, the compare read of B raises
    `AttemptKilled`."""
    store = InMemoryRoadmapStore(repo=REPO)
    issue_a, pull_a = _delivery_draft(store, "Issue A", drafted=True)
    issue_b, pull_b = _delivery_draft(store, "Issue B", drafted=False)
    prior = WatchLedgerEntry(
        head="4" * 40,
        verdict="ready",
        base="main",
        next_read_at=(NOW - timedelta(minutes=5)).isoformat(),
        ready_head="4" * 40,
    )
    ledger_path = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME
    _write_prior_entry(ledger_path, pull_a, prior)
    _route_graphql(
        api,
        [
            _draft_node(pull_a, issue_a, HEAD_FAIL, passed=False),
            _draft_node(pull_b, issue_b, HEAD_PASS, passed=True),
        ],
    )
    _route_comments(api, pull_b)
    route_compare_files(api, REPO, "main", HEAD_FAIL, merge_base="c" * 40)
    route_compare_files(api, REPO, "main", HEAD_PASS, merge_base="c" * 40)
    if stop:
        _stop_compare_read(monkeypatch, HEAD_PASS)
    return store, ledger_path, issue_a, pull_a, issue_b, pull_b, prior


def test_a_watch_round_stopped_in_the_poll_restores_the_due_fix_ledger_entry(
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    config: Any,
    cluster: FakeCluster,
) -> None:
    """A stop signal while the row evaluates a later pull request keeps the prior ledger entry of
    each pull request with a due `fix_checks` step: no new `next_read_at`, verdict or step mark
    (#11633)."""
    api, _process = github_api_and_gh
    config(roadmap={"fix_checks": {"mode": "on"}})
    store, ledger_path, _issue_a, pull_a, _issue_b, _pull_b, prior = _two_draft_case(
        api, monkeypatch, tmp_path, stop=True
    )

    with pytest.raises(AttemptKilled) as killed:
        watch_round(store, repo=REPO, ledger_path=ledger_path, now=NOW)

    assert killed.value.exit_status == 143
    assert WatchLedger.read(ledger_path).pulls[pull_a] == prior
    assert _fix_jobs(cluster) == []


def test_the_round_after_a_stopped_poll_starts_the_fix_checks_job(
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    config: Any,
    cluster: FakeCluster,
) -> None:
    """After a stopped poll restores the due fix-check ledger entry, the next round starts the
    `fix_checks` Job of that pull request (#11633)."""
    api, _process = github_api_and_gh
    config(roadmap={"fix_checks": {"mode": "on"}})
    monkeypatch.setattr(watch_row, "run_review_round", lambda *args, **kwargs: ReviewRound())
    cluster.custom_objects.objects[("batch", "v1", "cronjobs")] = [
        cronjob_template(RUNNER_TEMPLATE)
    ]
    store, ledger_path, issue_a, pull_a, _issue_b, _pull_b, prior = _two_draft_case(
        api, monkeypatch, tmp_path, stop=True
    )

    with pytest.raises(AttemptKilled) as killed:
        watch_round(store, repo=REPO, ledger_path=ledger_path, now=NOW)
    assert killed.value.exit_status == 143
    assert WatchLedger.read(ledger_path).pulls[pull_a] == prior
    assert _fix_jobs(cluster) == []

    _route_open_pull(api, pull_a, f"feat/{issue_a}-deliv", HEAD_FAIL, draft=True)
    result = watch_round(store, repo=REPO, ledger_path=ledger_path, now=NOW)

    (job,) = _fix_jobs(cluster)
    assert result.fix_checks.created == (job["metadata"]["name"],)
    assert job["metadata"]["annotations"][UNIT_KEY_ANNOTATION] == (
        f"{pull_a}:{HEAD_FAIL}:Tests & Coverage"
    )


def test_an_uninterrupted_watch_round_writes_the_failed_and_ready_ledger_entries(
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    config: Any,
) -> None:
    """A poll with no stop signal keeps the ledger that it wrote before (#11633): the failed draft
    holds the 30-minute backoff, and the passed draft holds no `next_read_at`."""
    api, _process = github_api_and_gh
    config(roadmap={"fix_checks": {"mode": "on"}})

    def fix_round(
        repo: str, due: Sequence[Any], *, settled: set[int], **kwargs: Any
    ) -> FixChecksRound:
        settled.update(one.pull for one in due)
        return FixChecksRound()

    monkeypatch.setattr(watch_row, "run_fix_checks_round", fix_round)
    monkeypatch.setattr(watch_row, "run_review_round", lambda *args, **kwargs: ReviewRound())
    store, ledger_path, _issue_a, pull_a, _issue_b, pull_b, _prior = _two_draft_case(
        api, monkeypatch, tmp_path, stop=False
    )

    watch_round(store, repo=REPO, ledger_path=ledger_path, now=NOW)

    pulls = WatchLedger.read(ledger_path).pulls
    assert (pulls[pull_a].verdict, pulls[pull_a].next_read_at) == (
        "failed",
        (NOW + timedelta(minutes=30)).isoformat(),
    )
    assert (pulls[pull_b].verdict, pulls[pull_b].next_read_at) == ("ready", None)


def _failed_drafts(
    api: GitHubApiFake, cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch, *titles: str
) -> tuple[InMemoryRoadmapStore, list[int]]:
    """The store and the numbers of delivery drafts whose required check failed, one for each of
    `titles`, on a cluster that can start their fix Jobs."""
    monkeypatch.setattr(watch_row, "run_review_round", lambda *args, **kwargs: ReviewRound())
    cluster.custom_objects.objects[("batch", "v1", "cronjobs")] = [
        cronjob_template(RUNNER_TEMPLATE)
    ]
    store = InMemoryRoadmapStore(repo=REPO)
    drafts = [_delivery_draft(store, title, drafted=True) for title in titles]
    _route_graphql(
        api, [_draft_node(pull, issue, HEAD_FAIL, passed=False) for issue, pull in drafts]
    )
    route_compare_files(api, REPO, "main", HEAD_FAIL, merge_base="c" * 40)
    for issue, pull in drafts:
        _route_open_pull(api, pull, f"feat/{issue}-deliv", HEAD_FAIL, draft=True)
    return store, [pull for _issue, pull in drafts]


def _end_a_job_start(
    monkeypatch: pytest.MonkeyPatch,
    cluster: FakeCluster,
    start: int,
    error: BaseException,
    *,
    made: bool,
) -> None:
    """End the create of Job number `start` with `error`, one time. With `made`, the API server made
    the Job before that."""
    create = cluster.custom_objects.create_namespaced_custom_object
    calls: list[str] = []

    def ended(*args: Any, **kwargs: Any) -> Any:
        calls.append("create")
        if len(calls) != start:
            return create(*args, **kwargs)
        if made:
            create(*args, **kwargs)
        raise error

    monkeypatch.setattr(cluster.custom_objects, "create_namespaced_custom_object", ended)


@pytest.mark.parametrize(
    ("start", "error", "made", "jobs", "in_backoff"),
    [
        pytest.param(1, api_exception(500, "Refused"), False, 0, 0, id="first-start-refused"),
        pytest.param(2, api_exception(500, "Refused"), False, 1, 1, id="second-start-refused"),
        pytest.param(1, AttemptKilled(), False, 0, 0, id="stop-at-the-first-start"),
        pytest.param(2, AttemptKilled(), False, 1, 1, id="stop-between-two-starts"),
        pytest.param(2, AttemptKilled(), True, 2, 1, id="stop-after-the-second-job"),
    ],
)
def test_a_due_check_fix_with_no_job_starts_in_the_next_round(
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    config: Any,
    cluster: FakeCluster,
    start: int,
    error: BaseException,
    made: bool,
    jobs: int,
    in_backoff: int,
) -> None:
    """A fix-checks round that a refused start or a stop signal ends keeps the failed-head backoff
    only for a pull request whose Job it started. The next round starts each other Job, and no
    second Job of a pull request (#11665)."""
    api, _process = github_api_and_gh
    config(roadmap={"fix_checks": {"mode": "on"}})
    store, pulls = _failed_drafts(api, cluster, monkeypatch, "Issue A", "Issue B")
    ledger_path = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME
    _end_a_job_start(monkeypatch, cluster, start, error, made=made)

    if isinstance(error, AttemptKilled):
        with pytest.raises(AttemptKilled) as killed:
            watch_round(store, repo=REPO, ledger_path=ledger_path, now=NOW)
        assert killed.value.exit_status == 143
    else:
        watch_round(store, repo=REPO, ledger_path=ledger_path, now=NOW)

    backoff = (NOW + timedelta(minutes=30)).isoformat()
    entries = WatchLedger.read(ledger_path).pulls
    assert (len(_fix_jobs(cluster)), [entries[pull].next_read_at for pull in pulls]) == (
        jobs,
        [backoff if place < in_backoff else None for place in range(len(pulls))],
    )
    # The poll was complete, so the entry keeps the marks of the steps that the poll made.
    assert {(entries[pull].verdict, entries[pull].pre_merge_head) for pull in pulls} == {
        ("failed", HEAD_FAIL)
    }

    watch_round(store, repo=REPO, ledger_path=ledger_path, now=NOW + timedelta(minutes=5))

    assert sorted(
        job["metadata"]["annotations"][UNIT_KEY_ANNOTATION] for job in _fix_jobs(cluster)
    ) == sorted(f"{pull}:{HEAD_FAIL}:Tests & Coverage" for pull in pulls)


@pytest.mark.parametrize(
    ("status", "state", "head", "in_backoff", "jobs"),
    [
        pytest.param(502, "open", HEAD_FAIL, False, 1, id="unread"),
        pytest.param(200, "closed", HEAD_FAIL, True, 0, id="closed"),
        pytest.param(200, "open", HEAD_PASS, True, 0, id="moved"),
    ],
)
def test_a_due_check_fix_whose_head_is_unread_starts_in_the_next_round(
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    config: Any,
    cluster: FakeCluster,
    status: int,
    state: str,
    head: str,
    in_backoff: bool,
    jobs: int,
) -> None:
    """A pull request whose head GitHub does not give before the start of its fix Job keeps no
    failed-head backoff, so the next round starts the Job (#11681). A pull request that is closed
    or that has another head gets no Job and keeps its backoff."""
    api, _process = github_api_and_gh
    config(roadmap={"fix_checks": {"mode": "on"}})
    store, (pull,) = _failed_drafts(api, cluster, monkeypatch, "Issue A")
    ledger_path = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME
    _route_open_pull(api, pull, "feat/deliv", head, draft=True, state=state)
    if status != 200:
        api.route("GET", f"/repos/{REPO}/pulls/{pull}", github_json({}, status=status))

    watch_round(store, repo=REPO, ledger_path=ledger_path, now=NOW)

    backoff = (NOW + timedelta(minutes=30)).isoformat()
    assert (_fix_jobs(cluster), WatchLedger.read(ledger_path).pulls[pull].next_read_at) == (
        [],
        backoff if in_backoff else None,
    )
    _route_open_pull(api, pull, "feat/deliv", HEAD_FAIL, draft=True)

    watch_round(store, repo=REPO, ledger_path=ledger_path, now=NOW + timedelta(minutes=5))

    assert len(_fix_jobs(cluster)) == jobs
