"""Tests for the review Job launcher and watch-row integration (#7426)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml

from devops_cli.config.constants import (
    CONST_GITHUB_APP_TOKEN_REPOSITORY_SETTING,
    CONST_ROADMAP_WATCH_LEDGER_FILENAME,
    CONST_RUNNER_PHASE_RUN_DIR,
)
from devops_cli.config.env import setting_variables
from devops_cli.config.settings import reset_settings_cache
from devops_cli.k8s.cluster_job import RUNNER_FIX_CONFLICT_TEMPLATE
from devops_cli.k8s.cluster_job_api import ClusterJobs
from devops_cli.roadmap.job_launcher import runner_job
from devops_cli.roadmap.review_row import (
    ReviewDue,
    review_job_name,
    review_unit,
    run_review_round,
)
from devops_cli.roadmap.stores.store import ItemField
from devops_cli.roadmap.watch_row import watch_round
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.kubernetes import FakeCluster
from tests.support.fakes.process import ProcessAnswer, ProcessFake
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.job_templates import parsed_phases, phase_cronjob_template

pytestmark = pytest.mark.usefixtures("keyring_store", "cluster")

REPO = "example/project"
HEAD_A = "a" * 40
HEAD_B = "b" * 40
NOW = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
CRONJOBS = ("batch", "v1", "cronjobs")
JOBS = ("batch", "v1", "jobs")
RUNNER_CRONJOB_MANIFEST = (
    Path(__file__).parents[2] / "k8s" / "devops" / "runner-sizes" / "base" / "cronjob-runner.yaml"
)


@pytest.fixture
def store() -> InMemoryRoadmapStore:
    return InMemoryRoadmapStore(repo=REPO)


@pytest.fixture
def github_api(github_api_and_gh: tuple[GitHubApiFake, ProcessFake]) -> GitHubApiFake:
    api, process = github_api_and_gh
    process.answer("gh pr ready", ProcessAnswer(stdout="", returncode=0))
    return api


@pytest.fixture
def runner_cluster(cluster: FakeCluster) -> FakeCluster:
    cluster.custom_objects.objects[CRONJOBS] = [
        phase_cronjob_template(RUNNER_FIX_CONFLICT_TEMPLATE)
    ]
    return cluster


@pytest.fixture
def reset_mode(monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    def _set(mode: str) -> None:
        monkeypatch.setenv("DEVOPS_CLI_ROADMAP_REVIEW_MODE", mode)
        reset_settings_cache()

    yield _set
    reset_settings_cache()


def _graphql_green_bot_pr(number: int, issue: int, head: str) -> dict[str, Any]:
    return {
        "number": number,
        "title": f"feat: deliver #{issue}",
        "body": f"Closes #{issue}",
        "isDraft": False,
        "mergeable": "MERGEABLE",
        "id": f"PR_{number}",
        "autoMergeRequest": None,
        "headRefOid": head,
        "headRefName": f"feat/{issue}-delivery",
        "baseRefName": "main",
        "author": {"login": "devops-cli-service[bot]"},
        "labels": {"nodes": []},
        "commits": {
            "nodes": [
                {
                    "commit": {
                        "oid": head,
                        "message": f"feat: deliver #{issue}",
                        "statusCheckRollup": {
                            "state": "SUCCESS",
                            "contexts": {
                                "nodes": [
                                    {
                                        "__typename": "CheckRun",
                                        "name": "Tests & Coverage",
                                        "status": "COMPLETED",
                                        "conclusion": "SUCCESS",
                                    }
                                ]
                            },
                        },
                    }
                }
            ]
        },
    }


def _route_open_pulls(github_api: GitHubApiFake, nodes: list[dict[str, Any]]) -> None:
    github_api.route(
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


def _created_review_jobs(cluster: FakeCluster) -> list[dict[str, Any]]:
    return [
        kwargs["body"]
        for method, kwargs in cluster.custom_objects.calls
        if method == "create_namespaced_custom_object"
        and kwargs["plural"] == "jobs"
        and kwargs["body"]["metadata"]["labels"].get("app.kubernetes.io/component")
        == "roadmap-review"
    ]


def test_review_job_args_end_with_phase_and_run_folder() -> None:
    """Scenario: Each container ends with its phase and the run folder."""
    due = ReviewDue(pull=12, head=HEAD_A, item=7)
    unit = review_unit(REPO, due, confirm=True, now=NOW)
    job = runner_job(phase_cronjob_template(RUNNER_FIX_CONFLICT_TEMPLATE), unit)

    pod_spec = job["spec"]["template"]["spec"]
    containers = [*pod_spec["initContainers"], *pod_spec["containers"]]
    assert [c["name"] for c in containers] == ["prepare", "agent", "publish"]
    for container in containers:
        args = container["args"]
        assert args[-4:] == ["--phase", container["name"], "--work", CONST_RUNNER_PHASE_RUN_DIR]
        assert sum(1 for a in args if a == "--phase" or a.startswith("--phase=")) == 1
        assert sum(1 for a in args if a == "--work" or a.startswith("--work=")) == 1
    assert parsed_phases(job) == {"prepare": "prepare", "agent": "agent", "publish": "publish"}


def test_review_job_isolates_credentials_and_repository_scope() -> None:
    """Scenario: The Job gets one repository clone and credential."""
    cronjob = yaml.safe_load(RUNNER_CRONJOB_MANIFEST.read_text(encoding="utf-8"))
    due = ReviewDue(pull=12, head=HEAD_A, item=7)
    unit = review_unit(REPO, due, confirm=True, now=NOW)
    job = runner_job(cronjob, unit)

    pod_spec = job["spec"]["template"]["spec"]
    by_name = {c["name"]: c for c in [*pod_spec["initContainers"], *pod_spec["containers"]]}
    token_repo_var = setting_variables()[CONST_GITHUB_APP_TOKEN_REPOSITORY_SETTING]

    for name in ("prepare", "agent", "publish"):
        env = {e["name"]: e for e in by_name[name]["env"]}
        assert env[token_repo_var]["value"] == REPO

    prepare_env = {e["name"] for e in by_name["prepare"]["env"]}
    agent_env = {e["name"] for e in by_name["agent"]["env"]}
    publish_env = {e["name"] for e in by_name["publish"]["env"]}

    assert "DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY" in prepare_env
    assert "DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY" in publish_env
    assert "DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY" not in agent_env
    assert "DEVOPS_CLI_AI_API_KEY" in agent_env
    assert "DEVOPS_CLI_AI_API_KEY" not in prepare_env
    assert "DEVOPS_CLI_AI_API_KEY" not in publish_env


def test_watch_round_starts_one_review_job_for_each_due_review(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    runner_cluster: FakeCluster,
    reset_mode: Any,
    tmp_path: Path,
) -> None:
    """Scenario: A due review starts one review Job."""
    reset_mode("on")
    issue = store.seed_issue("Delivery Issue", fields={ItemField.PRIORITY: "P2-Medium"})
    pull = store.seed_pull("feat: deliver", head_ref=f"feat/{issue}-delivery", draft=False)
    _route_open_pulls(github_api, [_graphql_green_bot_pr(pull, issue, HEAD_A)])

    result = watch_round(
        store,
        repo=REPO,
        ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME,
        now=NOW,
    )

    assert result.review_due == (pull,)
    created = _created_review_jobs(runner_cluster)
    assert len(created) == 1
    prepare_args = created[0]["spec"]["template"]["spec"]["initContainers"][0]["args"]
    assert prepare_args[:3] == ["roadmap", "step", "review"]
    assert ["--pull", str(pull)] == prepare_args[
        prepare_args.index("--pull") : prepare_args.index("--pull") + 2
    ]
    assert ["--head", HEAD_A] == prepare_args[
        prepare_args.index("--head") : prepare_args.index("--head") + 2
    ]


def test_review_mode_sets_confirm_and_job_creation(
    runner_cluster: FakeCluster,
    reset_mode: Any,
) -> None:
    """Scenario: The review mode sets the confirm flag and the Job."""
    due = [ReviewDue(pull=12, head=HEAD_A, item=7)]

    reset_mode("on")
    run_review_round(REPO, due, now=NOW, jobs=ClusterJobs())
    on_job = _created_review_jobs(runner_cluster)[-1]
    on_args = on_job["spec"]["template"]["spec"]["initContainers"][0]["args"]
    assert "--confirm" in on_args

    runner_cluster.custom_objects.objects[JOBS] = []
    reset_mode("plan")
    run_review_round(REPO, due, now=NOW, jobs=ClusterJobs())
    plan_job = _created_review_jobs(runner_cluster)[-1]
    plan_args = plan_job["spec"]["template"]["spec"]["initContainers"][0]["args"]
    assert "--confirm" not in plan_args

    before_off = len(_created_review_jobs(runner_cluster))
    runner_cluster.custom_objects.objects[JOBS] = []
    reset_mode("off")
    off_round = run_review_round(REPO, due, now=NOW, jobs=ClusterJobs())
    assert len(_created_review_jobs(runner_cluster)) == before_off
    assert off_round.created == ()
    assert off_round.started == ()


def test_repeated_create_for_same_head_treats_conflict_as_started(
    runner_cluster: FakeCluster,
    reset_mode: Any,
) -> None:
    """Scenario: A repeated create for the same head gets a conflict."""
    reset_mode("on")
    due = [ReviewDue(pull=12, head=HEAD_A, item=7)]
    expected_name = review_job_name(12, HEAD_A)

    assert "12" in expected_name
    assert HEAD_A in expected_name
    assert len(expected_name) <= 63

    first = run_review_round(REPO, due, now=NOW, jobs=ClusterJobs())
    second = run_review_round(REPO, due, now=NOW, jobs=ClusterJobs())

    assert first.created == (expected_name,)
    assert first.started == (expected_name,)
    assert second.created == ()
    assert second.existed == (expected_name,)
    assert second.started == (expected_name,)


def test_plan_mode_ledger_guard_starts_one_job_per_head(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    runner_cluster: FakeCluster,
    reset_mode: Any,
    tmp_path: Path,
) -> None:
    """Scenario: A judged head starts one review in plan mode."""
    reset_mode("plan")
    issue = store.seed_issue("Delivery Issue", fields={ItemField.PRIORITY: "P2-Medium"})
    pull = store.seed_pull("feat: deliver", head_ref=f"feat/{issue}-delivery", draft=False)
    ledger = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME

    _route_open_pulls(github_api, [_graphql_green_bot_pr(pull, issue, HEAD_A)])
    watch_round(store, repo=REPO, ledger_path=ledger, now=NOW)
    assert len(_created_review_jobs(runner_cluster)) == 1

    # Simulate Job TTL deleting the first Job between rounds on the same head.
    runner_cluster.custom_objects.objects[JOBS] = []
    watch_round(store, repo=REPO, ledger_path=ledger, now=NOW)
    assert len(_created_review_jobs(runner_cluster)) == 1

    # A new head starts a second Job.
    _route_open_pulls(github_api, [_graphql_green_bot_pr(pull, issue, HEAD_B)])
    watch_round(store, repo=REPO, ledger_path=ledger, now=NOW)
    assert len(_created_review_jobs(runner_cluster)) == 2


def test_review_job_name_truncates_names_longer_than_63_chars() -> None:
    """`review_job_name` truncates overlong names to <= 63 chars with no trailing hyphen."""
    long_name = review_job_name(12345678901234567890, HEAD_A)
    assert len(long_name) <= 63
    assert not long_name.endswith("-")


def test_review_launcher_starts_one_job_for_closed_discard_pr_and_deduplicates(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    runner_cluster: FakeCluster,
    reset_mode: Any,
    tmp_path: Path,
) -> None:
    """The review launcher creates one runner Job for a closed pull request with a `review.discard`
    mark and creates no second Job for the same pull number and head on repeated rounds (#9129)."""
    from devops_cli.roadmap.stores.store import ReviewRecordKey

    reset_mode("plan")
    issue = store.seed_issue("Discard Issue", fields={ItemField.PRIORITY: "P2-Medium"})
    closed_pr = 512
    store.set_marks(
        store.item(issue),  # type: ignore[arg-type]
        {ReviewRecordKey.DISCARD: f"{closed_pr}:{HEAD_A}"},
    )
    ledger = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME

    _route_open_pulls(github_api, [])
    github_api.route(
        "GET",
        f"/repos/{REPO}/pulls/{closed_pr}",
        github_json(
            {
                "number": closed_pr,
                "state": "closed",
                "merged": False,
                "draft": False,
                "body": f"Closes #{issue}",
                "head": {"sha": HEAD_A, "ref": f"feat/{issue}-discarded"},
                "base": {"ref": "main", "repo": {"default_branch": "main"}},
            }
        ),
    )

    first = watch_round(store, repo=REPO, ledger_path=ledger, now=NOW)
    assert closed_pr in first.review_due
    created_jobs = _created_review_jobs(runner_cluster)
    assert len(created_jobs) == 1
    assert created_jobs[0]["metadata"]["name"] == review_job_name(closed_pr, HEAD_A)

    # Even after the first Job leaves the cluster (TTL), a repeated watch round starts no duplicate.
    runner_cluster.custom_objects.objects[JOBS] = []
    second = watch_round(store, repo=REPO, ledger_path=ledger, now=NOW)
    assert second.reviews.created == ()
    assert closed_pr in second.reviews.skipped
    assert len(_created_review_jobs(runner_cluster)) == 1


def test_review_launcher_direct_deduplicates_closed_discard_pr_in_on_mode(
    runner_cluster: FakeCluster,
    reset_mode: Any,
) -> None:
    """In mode `on`, calling `run_review_round` twice with the same closed-PR `ReviewDue` creates
    one Job and treats the second as `existed` via 409 (#9129)."""
    reset_mode("on")
    due = (ReviewDue(pull=513, head=HEAD_A, item=99),)

    first = run_review_round(REPO, due, now=NOW, jobs=ClusterJobs())
    second = run_review_round(REPO, due, now=NOW, jobs=ClusterJobs())

    assert first.created == (review_job_name(513, HEAD_A),)
    assert second.created == ()
    assert second.existed == (review_job_name(513, HEAD_A),)
    assert len(runner_cluster.custom_objects.objects[JOBS]) == 1


def test_review_job_deadline_stays_below_kube_container_waiting_window() -> None:
    """The review Job `activeDeadlineSeconds` stays strictly below the 3600-second
    `KubeContainerWaiting` window (#10935)."""
    from devops_cli.roadmap.steps.review_state import REVIEW_JOB_DEADLINE_SECONDS

    template = yaml.safe_load(RUNNER_CRONJOB_MANIFEST.read_text(encoding="utf-8"))
    job = runner_job(
        template,
        review_unit(REPO, ReviewDue(pull=42, head=HEAD_A, item=1), confirm=True, now=NOW),
    )

    assert job["spec"]["activeDeadlineSeconds"] == REVIEW_JOB_DEADLINE_SECONDS
    assert 0 < REVIEW_JOB_DEADLINE_SECONDS <= 3300


def test_review_job_keeps_completion_ttl_from_runner_template() -> None:
    """The review Job preserves `ttlSecondsAfterFinished: 86400` from the runner CronJob
    template (#10935)."""
    template = yaml.safe_load(RUNNER_CRONJOB_MANIFEST.read_text(encoding="utf-8"))
    job = runner_job(
        template,
        review_unit(REPO, ReviewDue(pull=42, head=HEAD_A, item=1), confirm=True, now=NOW),
    )

    assert template["spec"]["jobTemplate"]["spec"]["ttlSecondsAfterFinished"] == 86400
    assert job["spec"]["ttlSecondsAfterFinished"] == 86400
