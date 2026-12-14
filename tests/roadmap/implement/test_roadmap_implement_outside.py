"""`devops roadmap implement --item <n> --confirm` outside a runner (#2913): the command starts the
runner Job through the code of `devops k8s run-job`, and refuses what cannot succeed. The cluster
is the fake Kubernetes API of `tests/support/fakes/cluster_jobs.py`, the roadmap is in memory, and
the step itself is tested in `test_roadmap_implement_job.py`."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import pytest

from devops_cli.roadmap.stores.store import GitHubState, ItemField
from tests.support.fakes.cluster_jobs import JobCluster, job_pod, listed_job
from tests.support.fakes.kubernetes import FAKE_CONTEXT
from tests.support.fakes.process import ProcessAnswer, ProcessFake
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

REPO = "example/roadmap"
REPO_ENV = "DEVOPS_CLI_SERVICE_GITHUB_APP_TOKEN_REPOSITORY"
# A runner Job runs one item: a phase other than `all` needs `--item` (#3700, #6743).
RUN_JOB = (
    f"devops k8s run-job --template runner --repo {REPO} -- roadmap implement --repo {REPO} "
    "--item <number>"
)


def _label(repo: str) -> str:
    """The value of the label `implement-repo` for `repo`, as the Service computes it."""
    from devops_cli.k8s.cluster_job import repository_label

    return repository_label(repo)


def _item(
    store: InMemoryRoadmapStore,
    status: str = "Ready",
    *labels: str,
    state: GitHubState = GitHubState.OPEN,
) -> int:
    return store.seed_issue(
        "Make the sample shout",
        labels=labels,
        state=state,
        fields={ItemField.STATUS: status, ItemField.PRIORITY: "P1-High"},
    )


def _implement(
    cli: Callable[..., Any],
    number: int | None,
    *flags: str,
    repo: bool = True,
    env: Mapping[str, str] | None = None,
) -> Any:
    item = ["--item", str(number)] if number is not None else []
    base = ["--repo", REPO] if repo else []
    kwargs: dict[str, Any] = {"env": env} if env is not None else {}
    return cli("roadmap", "implement", *base, *item, "--context", FAKE_CONTEXT, *flags, **kwargs)


def _output(result: Any) -> str:
    return " ".join(result.output.split())


# ── The start ─────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("status", ["Ready", "Planned"])
def test_confirm_starts_the_runner_job_with_the_args_and_the_repository(
    cli: Callable[..., Any],
    roadmap_store: InMemoryRoadmapStore,
    roadmap_store_repos: list[str],
    cluster_jobs: JobCluster,
    status: str,
) -> None:
    number = _item(roadmap_store, status)

    result = _implement(cli, number, "--confirm")

    (job,) = cluster_jobs.created
    (container,) = job["spec"]["template"]["spec"]["containers"]
    assert (
        result.exit_code,
        job["metadata"]["name"].startswith("devops-cli-implement-"),
        container["name"],
        container["args"],
        {entry["name"]: entry["value"] for entry in container["env"]}[REPO_ENV],
        job["metadata"]["labels"]["implement-repo"],
        roadmap_store_repos,
        roadmap_store.job_writes(),
    ) == (
        0,
        True,
        "runner",
        ["roadmap", "implement", "--repo", REPO, "--item", str(number), "--confirm"],
        REPO,
        _label(REPO),
        [REPO],
        [],
    )


def test_confirm_follows_the_log_and_exits_with_the_exit_code_of_the_container(
    cli: Callable[..., Any], roadmap_store: InMemoryRoadmapStore, cluster_jobs: JobCluster
) -> None:
    cluster_jobs.pods(job_pod("job-pod", containers={"runner": 3}))
    number = _item(roadmap_store)

    result = _implement(cli, number, "--confirm")

    (read,) = cluster_jobs.log_reads()
    assert (result.exit_code, read["name"], read["container"], read["follow"]) == (
        3,
        "job-pod",
        "runner",
        True,
    )


def test_no_wait_prints_the_name_of_the_job_and_follows_nothing(
    cli: Callable[..., Any], roadmap_store: InMemoryRoadmapStore, cluster_jobs: JobCluster
) -> None:
    number = _item(roadmap_store)

    result = _implement(cli, number, "--confirm", "--no-wait")

    name = cluster_jobs.created[0]["metadata"]["name"]
    assert (result.exit_code, name in _output(result), cluster_jobs.log_reads()) == (0, True, [])


def test_the_repository_is_the_origin_of_the_checkout_when_repo_is_not_given(
    cli: Callable[..., Any],
    roadmap_store: InMemoryRoadmapStore,
    roadmap_store_repos: list[str],
    cluster_jobs: JobCluster,
    process_fake: ProcessFake,
) -> None:
    process_fake.answer(
        ("git", "remote", "get-url", "origin"),
        ProcessAnswer(stdout="https://example.com/example/origin.git\n"),
    )
    number = _item(roadmap_store)

    result = _implement(cli, number, "--confirm", repo=False)

    (container,) = cluster_jobs.created[0]["spec"]["template"]["spec"]["containers"]
    assert (result.exit_code, container["args"][:4], roadmap_store_repos) == (
        0,
        ["roadmap", "implement", "--repo", "example/origin"],
        ["example/origin"],
    )


def test_an_item_that_the_service_holds_without_a_running_job_is_started(
    cli: Callable[..., Any], roadmap_store: InMemoryRoadmapStore, cluster_jobs: JobCluster
) -> None:
    number = _item(roadmap_store, "Ready", "owner/service")

    result = _implement(cli, number, "--confirm")

    assert (result.exit_code, len(cluster_jobs.created)) == (0, 1)


# ── The refusals before the Job ───────────────────────────────────────────────────────────


@pytest.mark.parametrize("owner", ["agent", "human"])
def test_an_item_that_another_owner_claimed_is_refused_and_no_request_reaches_the_cluster(
    cli: Callable[..., Any],
    roadmap_store: InMemoryRoadmapStore,
    cluster_jobs: JobCluster,
    owner: str,
) -> None:
    number = _item(roadmap_store, "Ready", f"owner/{owner}")

    result = _implement(cli, number, "--confirm")

    assert (result.exit_code, owner in _output(result), cluster_jobs.calls) == (1, True, [])


@pytest.mark.parametrize("status", ["New", "In Progress", "In Review", "Blocked"])
def test_an_item_that_is_not_ready_or_planned_is_refused_and_names_its_status(
    cli: Callable[..., Any],
    roadmap_store: InMemoryRoadmapStore,
    cluster_jobs: JobCluster,
    status: str,
) -> None:
    number = _item(roadmap_store, status)

    result = _implement(cli, number, "--confirm")

    assert (result.exit_code, status in _output(result), cluster_jobs.calls) == (1, True, [])


def test_an_issue_that_is_no_item_is_refused(
    cli: Callable[..., Any], roadmap_store: InMemoryRoadmapStore, cluster_jobs: JobCluster
) -> None:
    result = _implement(cli, 99, "--confirm")

    assert (result.exit_code, "not an item of the roadmap" in _output(result)) == (1, True)
    assert cluster_jobs.calls == []


def test_a_closed_item_is_refused(
    cli: Callable[..., Any], roadmap_store: InMemoryRoadmapStore, cluster_jobs: JobCluster
) -> None:
    number = _item(roadmap_store, "Ready", state=GitHubState.CLOSED)

    result = _implement(cli, number, "--confirm")

    assert (result.exit_code, "closed" in _output(result), cluster_jobs.calls) == (1, True, [])


def test_a_runner_job_of_the_repository_that_has_not_ended_refuses_the_start(
    cli: Callable[..., Any], roadmap_store: InMemoryRoadmapStore, cluster_jobs: JobCluster
) -> None:
    cluster_jobs.listed = [listed_job("devops-cli-runner-20261031-010101-abcd", REPO)]
    number = _item(roadmap_store)

    result = _implement(cli, number, "--confirm")

    assert (
        result.exit_code,
        "devops-cli-runner-20261031-010101-abcd" in _output(result),
        cluster_jobs.created,
    ) == (1, True, [])


def test_a_running_job_blocks_the_start_for_another_spelling_of_the_repository(
    cli: Callable[..., Any], roadmap_store: InMemoryRoadmapStore, cluster_jobs: JobCluster
) -> None:
    cluster_jobs.listed = [listed_job("devops-cli-runner-20261031-010101-abcd", REPO)]
    number = _item(roadmap_store)

    result = cli(
        "roadmap", "implement", "--repo", "Example/Roadmap", "--item", str(number),
        "--context", FAKE_CONTEXT, "--confirm",
    )  # fmt: skip

    assert (result.exit_code, cluster_jobs.created) == (1, [])


@pytest.mark.parametrize("repo", ["../..", "owner/..", "./name", "no-slash"])
def test_a_repository_that_is_no_owner_and_name_is_refused_before_any_read(
    cli: Callable[..., Any],
    roadmap_store: InMemoryRoadmapStore,
    roadmap_store_repos: list[str],
    cluster_jobs: JobCluster,
    repo: str,
) -> None:
    number = _item(roadmap_store)

    result = cli(
        "roadmap", "implement", "--repo", repo, "--item", str(number), "--context", FAKE_CONTEXT,
        "--confirm",
    )  # fmt: skip

    assert (result.exit_code != 0, roadmap_store_repos, cluster_jobs.calls) == (True, [], [])


@pytest.mark.parametrize(
    "flags", [["--limit", "2"], ["--filter", "status=ready"], ["--source", "."], ["--no-rebase"]]
)
def test_a_dry_run_ignores_the_options_that_need_the_runner_and_prints_the_job(
    cli: Callable[..., Any],
    roadmap_store: InMemoryRoadmapStore,
    cluster_jobs: JobCluster,
    flags: list[str],
) -> None:
    number = _item(roadmap_store)

    result = _implement(cli, number, "--dry-run", *flags)

    assert (
        result.exit_code,
        f"gh api repos/{REPO}/issues/{number}" in _output(result),
        f"GET jobs in devops with the labels implement-repo={_label(REPO)}" in _output(result),
        cluster_jobs.calls,
    ) == (0, True, True, [])


@pytest.mark.parametrize(
    ("flags", "option"),
    [
        (["--source", "."], "--source"),
        (["--filter", "status=ready"], "--filter"),
        (["--limit", "2"], "--limit"),
        (["--no-rebase"], "--no-rebase"),
    ],
)
def test_an_option_that_needs_the_runner_is_refused_with_the_run_job_command(
    cli: Callable[..., Any],
    roadmap_store: InMemoryRoadmapStore,
    roadmap_store_repos: list[str],
    cluster_jobs: JobCluster,
    flags: list[str],
    option: str,
) -> None:
    number = _item(roadmap_store)

    result = _implement(cli, number, "--confirm", *flags)

    assert (
        result.exit_code,
        option in _output(result),
        RUN_JOB in _output(result),
        roadmap_store_repos,
        cluster_jobs.calls,
    ) == (1, True, True, [], [])


def test_a_start_with_no_item_names_the_setting_and_the_run_job_command(
    cli: Callable[..., Any],
    roadmap_store: InMemoryRoadmapStore,
    roadmap_store_repos: list[str],
    cluster_jobs: JobCluster,
) -> None:
    result = _implement(cli, None, "--confirm")

    assert (
        result.exit_code,
        "roadmap.implement.in_runner" in _output(result),
        RUN_JOB in _output(result),
        roadmap_store_repos,
        cluster_jobs.calls,
    ) == (1, True, True, [], [])


# ── The dry run ───────────────────────────────────────────────────────────────────────────


def test_a_dry_run_makes_no_request_and_prints_the_read_of_the_item_and_the_job(
    cli: Callable[..., Any],
    roadmap_store: InMemoryRoadmapStore,
    roadmap_store_repos: list[str],
    cluster_jobs: JobCluster,
) -> None:
    result = _implement(cli, 7, "--dry-run")

    output = _output(result)
    assert (
        result.exit_code,
        f"gh api repos/{REPO}/issues/7" in output,
        "GET cronjob devops/devops-cli-runner" in output,
        f"GET jobs in devops with the labels implement-repo={_label(REPO)}" in output,
        '"roadmap", "implement", "--repo", "example/roadmap", "--item", "7", "--confirm"'
        in " ".join(result.output.replace("\n", " ").split()),
        "no request was made" in output,
        roadmap_store_repos,
        cluster_jobs.calls,
    ) == (0, True, True, True, True, True, [], [])


def test_the_dry_run_state_skips_the_job_even_when_confirm_is_given(
    cli: Callable[..., Any],
    roadmap_store: InMemoryRoadmapStore,
    roadmap_store_repos: list[str],
    cluster_jobs: JobCluster,
) -> None:
    """An exported `DEVOPS_CLI_DRY_RUN=true` wins over `--confirm` without module patching
    (#8507, #8612)."""
    result = _implement(cli, 7, "--confirm", env={"DEVOPS_CLI_DRY_RUN": "true"})

    assert (result.exit_code, roadmap_store_repos, cluster_jobs.calls) == (0, [], [])
    assert "no request was made" in _output(result)


# ── The guard of the pod ──────────────────────────────────────────────────────────────────


def test_in_a_runner_the_command_starts_no_job_and_keeps_the_guard(
    cli: Callable[..., Any],
    roadmap_store: InMemoryRoadmapStore,
    cluster_jobs: JobCluster,
    config: Callable[..., Path],
    tmp_path: Path,
) -> None:
    config(roadmap={"implement": {"in_runner": True}})
    number = _item(roadmap_store)

    result = _implement(
        cli,
        number,
        "--confirm",
        "--phase",
        "prepare",
        "--work",
        str(tmp_path / "phase"),
    )

    assert (
        result.exit_code,
        "runs only as the GitHub App" in _output(result),
        cluster_jobs.calls,
    ) == (1, True, [])


@pytest.mark.parametrize(
    ("options", "item_only", "passed"),
    [
        (["--filter"], True, False),
        (["--limit"], True, False),
        (["--source"], False, True),
        (["--no-rebase"], False, True),
        (["--filter", "--source"], True, True),
        ([], False, False),
    ],
    ids=["filter", "limit", "source", "no-rebase", "filter-and-source", "no-item"],
)
def test_the_refusal_says_which_options_a_runner_job_takes(
    options: list[str], item_only: bool, passed: bool
) -> None:
    """A runner Job runs only the item that `--item` names, so `--filter` and `--limit` do not
    apply, and only `--source` and `--no-rebase` go after the `--` of the command (#6743)."""
    from devops_cli.roadmap.implement.implement_outside import refusal

    text = refusal(REPO, options=options)

    assert (
        RUN_JOB in text,
        "do not apply" in text,
        "put them after the `--`" in text,
    ) == (True, item_only, passed)
