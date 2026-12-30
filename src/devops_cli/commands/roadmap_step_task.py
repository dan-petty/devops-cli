"""`devops roadmap step task`: the plan, agent and publish steps of the task job (#10748, #10746, #10747)."""

from __future__ import annotations

from pathlib import Path
from subprocess import TimeoutExpired
from typing import TYPE_CHECKING, Annotated

import typer

from devops_cli.config.constants import (
    CONST_EXIT_TEMPFAIL,
    CONST_ROADMAP_TASK_WINDOW_WAIT_END_SECONDS,
)
from devops_cli.core import clock
from devops_cli.core.repo import find_repo_root, get_repo_origin_name
from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.lang import HELP
from devops_cli.output import print_error, write_stdout

if TYPE_CHECKING:
    from collections.abc import Callable

    from devops_cli.roadmap.alert_agent import AlertRun
    from devops_cli.roadmap.alert_tools import AlertReads
    from devops_cli.roadmap.shared_state import RequestWindows
    from devops_cli.roadmap.stores.store import Item, RoadmapStore
    from devops_cli.roadmap.task_agent import TaskReply, TaskRun
    from devops_cli.roadmap.task_publish import TaskPublish


def _exit_code(exc: Exception) -> int:
    """`CONST_EXIT_TEMPFAIL` for a fault that a new pod can pass (`is_transient_fault`), else 1. The
    retry of the template takes that exit code only (ADR 0049)."""
    from devops_cli.roadmap.failure import is_transient_fault

    return CONST_EXIT_TEMPFAIL if is_transient_fault(exc) else 1


@dry_run_class("no-external-request")
def task_cmd(
    repo: Annotated[str | None, typer.Option("--repo", "-R", help=HELP.roadmap.repo)] = None,
    item: Annotated[int | None, typer.Option("--item", help=HELP.roadmap.step_task_item)] = None,
) -> None:
    """Investigate `item` when it is an alert issue (#12183). Else pick the item. In the mode `on`, run the read-only agent and end with its result; else end
    `planned` with no write. A reply is published with the token of the task permission set
    (#10748, #10746, #10747)."""
    from devops_cli.config.constants import CONST_GITHUB_APP_TASK_TOKEN_PERMISSIONS
    from devops_cli.config.settings import load_settings
    from devops_cli.core.process import token_permissions_scope
    from devops_cli.github.request_scope import request_scope
    from devops_cli.roadmap.job_result import job_lines_to_stderr
    from devops_cli.roadmap.steps.task import TaskResult, run_task
    from devops_cli.roadmap.stores.store import get_roadmap_store

    target = repo or get_repo_origin_name(find_repo_root(Path.cwd()))
    if not target or "/" not in target:
        print_error("Cannot resolve the repository; pass --repo owner/name.")
        raise typer.Exit(1)
    mode = load_settings().roadmap.task.mode
    if is_dry_run():
        # A dry run reads nothing: it names the item that the caller gives, or none.
        write_stdout(TaskResult(repo=target, mode=mode, item=item).to_json() + "\n")
        return
    try:
        store = get_roadmap_store(target)
        with (
            job_lines_to_stderr(),
            request_scope(repo=target, row="task"),
            token_permissions_scope(CONST_GITHUB_APP_TASK_TOKEN_PERMISSIONS),
        ):
            from devops_cli.core.process import acts_as_github_app
            from devops_cli.roadmap.shared_state import install_shared_windows

            windows = install_shared_windows(
                target,
                optional=not acts_as_github_app(),
                wait_end=CONST_ROADMAP_TASK_WINDOW_WAIT_END_SECONDS,
            )
            line = _alert_line(store, target, item, windows)
            if line is None:
                line = run_task(
                    store,
                    target,
                    mode=mode,
                    item=item,
                    agent=_agent_of(store, target, windows) if mode == "on" else None,
                    publish=_publisher_of(store, target) if mode == "on" else None,
                    stop=_stopper_of(store) if mode == "on" else None,
                ).to_json()
    except (DevOpsCLIError, ConnectionError, TimeoutError, TimeoutExpired) as exc:
        print_error(f"Could not run the task step for {target}: {exc}", safe=True)
        raise typer.Exit(_exit_code(exc)) from exc
    write_stdout(line + "\n")


def _alert_line(
    store: RoadmapStore, repo: str, number: int | None, windows: RequestWindows | None
) -> str | None:
    """The result line of the investigation of issue `number`, or None when it is no alert issue or
    `roadmap.task.alerts.mode` is `off` (#12183). The live reads take their addresses from the
    settings and one start time, so the second run of a query reads the same window."""
    from datetime import UTC, datetime

    from devops_cli.config.settings import load_settings

    settings = load_settings()
    limits = settings.roadmap.task.alerts
    if number is None or limits.mode == "off":
        return None
    from devops_cli.roadmap.alert_due import is_alert_issue
    from devops_cli.roadmap.alert_tools import AlertReads
    from devops_cli.roadmap.steps.alert import run_alert

    chosen = store.item(number)
    if chosen is None or not is_alert_issue(chosen):
        return None
    now = datetime.now(UTC)
    live = AlertReads(
        prometheus_url=settings.prometheus.url,
        loki_url=settings.loki.url,
        alertmanager_url=settings.roadmap.incident.alertmanager_url,
        max_chars=settings.roadmap.task.read_max_chars,
        started=now,
    )
    return run_alert(
        store,
        repo,
        chosen,
        mode=limits.mode,
        max_runs_per_day=limits.max_runs_per_day,
        agent=_alert_agent_of(repo, live, windows),
        check=live.check,
        now=now,
    ).to_json()


def _publisher_of(store: RoadmapStore, repo: str) -> Callable[[Item, TaskReply], TaskPublish]:
    """The publish of one reply on `store`, with the cap of `roadmap.task.max_actions`."""
    from devops_cli.config.settings import load_settings
    from devops_cli.roadmap.task_publish import publish_task

    def publish(chosen: Item, reply: TaskReply) -> TaskPublish:
        return publish_task(
            store,
            repo,
            chosen,
            reply,
            max_actions=load_settings().roadmap.task.max_actions,
        )

    return publish


def _stopper_of(store: RoadmapStore) -> Callable[[Item, str], None]:
    """The record of a run that ended with no reply, on `store` (#11368)."""
    from devops_cli.roadmap.task_publish import record_stop

    def stop(chosen: Item, reason: str) -> None:
        record_stop(store, chosen, reason)

    return stop


def _work_clock(windows: RequestWindows | None) -> Callable[[], float]:
    """The clock of a run. A wait for a full window of `windows` is no work, so it leaves it out
    (#11593)."""

    def read() -> float:
        return clock.monotonic() - (windows.waited() if windows is not None else 0.0)

    return read


def _checkout_of(repo: str) -> tuple[Path, str]:
    """The clone of `repo` under the data directory, made or updated first, and its commit: a pod
    starts in a folder with no checkout (#11368)."""
    from devops_cli.config.commands import BIN_GIT
    from devops_cli.core.process import run_subprocess
    from devops_cli.roadmap.run import status_clone

    source = status_clone(repo, blobless=True)
    code = run_subprocess([BIN_GIT, "-C", str(source), "rev-parse", "HEAD"], quiet=True, timeout=30)
    if code.returncode != 0 or not code.stdout.strip():
        raise DevOpsCLIError(f"Could not read the HEAD commit of {source}.")
    return source, code.stdout.strip()


def _alert_agent_of(
    repo: str, live: AlertReads, windows: RequestWindows | None
) -> Callable[[Item, str], AlertRun]:
    """The agent run on one alert issue of `repo`, with the limits of `roadmap.task.alerts`."""
    from devops_cli.ai.client.factory import get_task_model
    from devops_cli.config.settings import load_settings
    from devops_cli.github.session import get_github_session
    from devops_cli.roadmap.alert_agent import run_alert_agent
    from devops_cli.roadmap.task_github import TaskGitHubTools

    def run(chosen: Item, episode: str) -> AlertRun:
        source, sha = _checkout_of(repo)
        settings = load_settings()
        limits = settings.roadmap.task.alerts
        return run_alert_agent(
            model=get_task_model("task"),
            number=chosen.number,
            title=chosen.title,
            body=chosen.body,
            episode=episode,
            source=source,
            sha=sha,
            live=live,
            token_budget=limits.token_budget,
            time_limit_minutes=limits.time_limit_minutes,
            github=TaskGitHubTools(
                get_github_session(),
                repo=repo,
                allowed=settings.service.repos,
                max_chars=settings.roadmap.task.read_max_chars,
            ),
            clock=_work_clock(windows),
        )

    return run


def _agent_of(
    store: RoadmapStore, repo: str, windows: RequestWindows | None
) -> Callable[[Item], TaskRun]:
    """The agent run of one item of `repo`, with the limits of `roadmap.task`, the open issues that
    an earlier run of the item filed, and the GitHub read tools of `repo` and `service.repos`. The
    run works in the clone of `repo` (`_checkout_of`) on the clock of `_work_clock`."""
    from devops_cli.ai.client.factory import get_task_model
    from devops_cli.config.settings import load_settings
    from devops_cli.github.session import get_github_session
    from devops_cli.roadmap.task_agent import run_task_agent
    from devops_cli.roadmap.task_due import follow_ups
    from devops_cli.roadmap.task_github import TaskGitHubTools

    def run(chosen: Item) -> TaskRun:
        source, sha = _checkout_of(repo)
        settings = load_settings()
        limits = settings.roadmap.task
        return run_task_agent(
            model=get_task_model("task"),
            number=chosen.number,
            title=chosen.title,
            body=chosen.body,
            source=source,
            sha=sha,
            token_budget=limits.token_budget,
            time_limit_minutes=limits.time_limit_minutes,
            max_actions=limits.max_actions,
            follow_ups=follow_ups(store, chosen.number),
            fetch=True,
            page_fetch_max=limits.page_fetch_max,
            max_search_queries=limits.max_search_queries,
            github=TaskGitHubTools(
                get_github_session(),
                repo=repo,
                allowed=settings.service.repos,
                max_chars=limits.read_max_chars,
            ),
            clock=_work_clock(windows),
        )

    return run
