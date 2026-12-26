"""`devops roadmap review`: the project review of a version range or a period (#4686, #4692).

`run` resolves the window to two first-parent commits and two UTC times, reads the git facts of
the window from the checkout of the working directory, reads each fact of the catalog through its
reader (the issue listing, GitHub, Prometheus, Loki and OpenSpec), and writes data.json with its
JSON Schema. Its `--dry-run` starts no program and sends no request. `commands/roadmap.py`
registers the group once.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

import typer

from devops_cli.commands.roadmap_shared import SkipIfPausedOption, _skip_scheduled_run_if_paused
from devops_cli.config.settings import load_settings
from devops_cli.core.cli import new_typer
from devops_cli.core.repo import find_repo_root, get_repo_origin_name
from devops_cli.dry_run import dry_run_class, is_dry_run, render_request_plan
from devops_cli.exceptions.roadmap import RoadmapReviewError
from devops_cli.github.request_scope import request_scope
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import write_stdout
from devops_cli.roadmap.project_review.catalog import load_catalog
from devops_cli.roadmap.project_review.data import write_review
from devops_cli.roadmap.project_review.dispatch import planned_sections
from devops_cli.roadmap.project_review.due import (
    DueReview,
    collect_due_reviews,
    execute_due_review,
    execute_version_review,
    planned_due_reviews,
)
from devops_cli.roadmap.project_review.publish import publish_review
from devops_cli.roadmap.project_review.readiness import (
    evaluate_repository_readiness,
    planned_readiness,
)
from devops_cli.roadmap.project_review.rebuild import rebuild_review
from devops_cli.roadmap.project_review.review import (
    planned_review,
    render_readiness,
    render_review,
    review_folder,
    run_review,
)
from devops_cli.roadmap.project_review.window import parse_window

review_app = new_typer(help=HELP.roadmap.review_app, no_args_is_help=True)


def _repository(checkout: Path, repo: str | None) -> str:
    """`--repo`, which must be the origin of the checkout when it has one, or that origin."""
    origin = get_repo_origin_name(checkout)
    if repo and origin and repo.lower() != origin.lower():
        raise RoadmapReviewError(
            MESSAGES.roadmap.review_repo_mismatch.format(origin=origin, repo=repo)
        )
    target = repo or origin
    if not target or "/" not in target:
        raise RoadmapReviewError(MESSAGES.roadmap.review_no_repo)
    return target


@review_app.command("run", help=HELP.roadmap.review_run)
@dry_run_class("request-plan")
def run_cmd(
    version: Annotated[
        str | None, typer.Option("--version", help=HELP.roadmap.review_version)
    ] = None,
    since: Annotated[str | None, typer.Option("--since", help=HELP.roadmap.review_since)] = None,
    until: Annotated[str | None, typer.Option("--until", help=HELP.roadmap.review_until)] = None,
    week: Annotated[str | None, typer.Option("--week", help=HELP.roadmap.review_week)] = None,
    last: Annotated[str | None, typer.Option("--last", help=HELP.roadmap.review_last)] = None,
    repo: Annotated[str | None, typer.Option("--repo", "-R", help=HELP.roadmap.review_repo)] = None,
    ref: Annotated[str | None, typer.Option("--ref", help=HELP.roadmap.review_ref)] = None,
    out: Annotated[Path | None, typer.Option("--out", help=HELP.roadmap.review_out)] = None,
    json_output: Annotated[bool, typer.Option("--json", help=HELP.roadmap.review_json)] = False,
    publish: Annotated[
        bool, typer.Option("--publish", help=HELP.roadmap.review_run_publish)
    ] = False,
    replace: Annotated[bool, typer.Option("--replace", help=HELP.roadmap.review_replace)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.roadmap.review_dry_run)] = False,
) -> None:
    """Read the git facts, catalog facts, and readiness report of a window or branch ref."""
    has_window = any((version, since, until, week, last))
    if (dry_run or is_dry_run()) and not has_window:
        if ref is not None:
            heading = MESSAGES.roadmap.review_readiness_heading.format(repo=repo or ref)
            render_request_plan(heading, planned_readiness(load_settings(), ref=ref, repo=repo))
        else:
            write_stdout(planned_sections(load_catalog(), load_settings()) + "\n")
        return
    now = datetime.now(UTC)
    checkout = find_repo_root(Path.cwd())
    if ref is not None and not has_window:
        from devops_cli.github.session import get_github_session

        target = _repository(checkout, repo)
        with request_scope(repo=target, row="project_review"):
            readiness, _is_private = evaluate_repository_readiness(
                target, session=get_github_session(), now=now, ref=ref
            )
        if json_output:
            write_stdout(readiness.model_dump_json(indent=2) + "\n")
        else:
            write_stdout("\n".join(render_readiness(readiness)) + "\n")
        return
    request = parse_window(version=version, since=since, until=until, week=week, last=last, now=now)
    if dry_run or is_dry_run():
        heading = MESSAGES.roadmap.review_plan_heading.format(window=request.id, checkout=checkout)
        render_request_plan(heading, planned_review(checkout, request, repo=repo, ref=ref))
        return
    target = _repository(checkout, repo)
    # `review due` starts this command in a child process, which no scope of the parent reaches.
    with request_scope(repo=target, row="project_review"):
        data = run_review(checkout, target, request, now=now, ref=ref)
    folder = out or review_folder(target, data.window.id)
    written = write_review(data, folder)
    if json_output:
        write_stdout(data.model_dump_json(indent=2) + "\n")
    else:
        write_stdout(render_review(data, written) + "\n")
    if publish:
        with request_scope(repo=target, row="project_review"):
            report = publish_review(written.parent, replace=replace)
        if not json_output:
            write_stdout(
                MESSAGES.roadmap.review_published.format(
                    window_id=report.window_id, url=report.report_url
                )
                + "\n"
            )


@review_app.command("rebuild", help=HELP.roadmap.review_rebuild)
@dry_run_class("no-external-request")
def rebuild_cmd(
    data_file: Annotated[Path, typer.Argument(help=HELP.roadmap.review_rebuild_data)],
) -> None:
    """Write `review.html`, `summary.md`, and `charts/<id>.vl.json` beside `data_file` offline."""
    written = rebuild_review(data_file)
    write_stdout(
        MESSAGES.roadmap.review_rebuilt.format(count=len(written), folder=data_file.parent) + "\n"
    )


@review_app.command("publish", help=HELP.roadmap.review_publish)
@dry_run_class("request-plan")
def publish_cmd(
    directory: Annotated[Path, typer.Argument(help=HELP.roadmap.review_publish_dir)],
    replace: Annotated[bool, typer.Option("--replace", help=HELP.roadmap.review_replace)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.roadmap.review_dry_run)] = False,
) -> None:
    """Rebuild and publish a saved review folder to the content store."""
    effective_dry_run = dry_run or is_dry_run()
    report = publish_review(directory, replace=replace, dry_run=effective_dry_run)
    if effective_dry_run:
        for key in report.uploaded_keys:
            write_stdout(f"{key}\n")
        return
    write_stdout(
        MESSAGES.roadmap.review_published.format(window_id=report.window_id, url=report.report_url)
        + "\n"
    )


def _run_due_reviews(selected: Sequence[DueReview], *, timeout_seconds: int) -> None:
    """Run every selected week, then raise each failure together.

    One failed week must not stop the others: the oldest week would block every repository
    behind it on each run (#10656)."""
    failures: list[str] = []
    for item in selected:
        try:
            execute_due_review(item, timeout_seconds=timeout_seconds, publish=True, replace=True)
        except RoadmapReviewError as exc:
            failures.append(str(exc))
    if failures:
        raise RoadmapReviewError("\n".join(failures))


@review_app.command("due", help=HELP.roadmap.review_due)
@dry_run_class("request-plan")
def due_cmd(
    run: Annotated[bool, typer.Option("--run", help=HELP.roadmap.review_due_run)] = False,
    window: Annotated[
        str | None, typer.Option("--window", help=HELP.roadmap.review_due_window)
    ] = None,
    repo: Annotated[
        str | None, typer.Option("--repo", "-R", help=HELP.roadmap.review_due_repo)
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.roadmap.review_dry_run)] = False,
    skip_if_paused: SkipIfPausedOption = False,
) -> None:
    """Select due complete ISO weeks across `service.repos`, or run an on-demand version window."""
    settings = load_settings()
    review_cfg = settings.roadmap.project_review
    repos = [repo] if repo else list(settings.service.repos)
    if dry_run or is_dry_run():
        render_request_plan(
            MESSAGES.roadmap.review_due_plan_heading,
            planned_due_reviews(repos, window=window, run=run),
        )
        return
    _skip_scheduled_run_if_paused(skip_if_paused)
    if window:
        target = repo or (repos[0] if repos else "")
        if not target or "/" not in target:
            raise RoadmapReviewError(MESSAGES.roadmap.review_no_repo)
        if not run:
            write_stdout(f"{target}\t{window}\n")
            return
        execute_version_review(
            repo=target,
            window=window,
            timeout_seconds=review_cfg.review_timeout_seconds,
            publish=True,
            replace=True,
        )
        return

    now = datetime.now(UTC)
    due_items = collect_due_reviews(
        repos=repos,
        now=now,
        settings=settings,
        limit=review_cfg.due_limit,
    )
    selected = due_items[: review_cfg.due_limit]
    if not selected:
        write_stdout(MESSAGES.roadmap.review_due_none + "\n")
        return
    if not run:
        for item in selected:
            write_stdout(f"{item.repo}\t{item.week_id}\n")
        return
    _run_due_reviews(selected, timeout_seconds=review_cfg.review_timeout_seconds)
