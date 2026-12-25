"""A SIGTERM while a sweep holds the lock releases the lock and ends the sweep with status 143
(#11404).

The tests raise a real SIGTERM in the test process only after they see the handler of
`sigterm_raises`, so a defect fails the test and does not end the worker.
"""

from __future__ import annotations

import json
import signal
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from devops_cli.config.constants import CONST_ROADMAP_WATCH_LEDGER_FILENAME
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.roadmap import watch_row
from devops_cli.roadmap.attempt_kill import AttemptKilled
from devops_cli.roadmap.stores.store import ItemField
from devops_cli.roadmap.sweep import acquire_sweep_lock
from devops_cli.roadmap.watch_row import WatchLedger, WatchLedgerEntry, watch_round
from tests.support.fakes.github import (
    GitHubApiFake,
    github_json,
    route_compare_files,
    route_file,
)
from tests.support.fakes.process import ProcessAnswer, ProcessFake
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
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


def _route_open_pull(api: GitHubApiFake, pull: int, head_ref: str, head: str) -> None:
    api.route(
        "GET",
        f"/repos/{REPO}/pulls/{pull}",
        github_json(
            {
                "number": pull,
                "state": "open",
                "draft": False,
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
