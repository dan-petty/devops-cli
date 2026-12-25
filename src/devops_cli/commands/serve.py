"""FastAPI REST & OpenAPI Service Engine command implementation."""

from __future__ import annotations

from functools import partial
from typing import TYPE_CHECKING, Any

import typer

from devops_cli import __version__
from devops_cli.config.constants import CONST_SERVICE_METRICS_PORT
from devops_cli.config.defaults import (
    DEFAULT_LOG_LEVEL,
    DEFAULT_REST_HOST,
    DEFAULT_REST_PORT,
    DEFAULT_SERVER_WORKERS,
)
from devops_cli.core.cli import new_typer
from devops_cli.dry_run import is_dry_run
from devops_cli.dry_run.decorator import dry_run_class
from devops_cli.dry_run.requests import PlannedRequest, render_request_plan
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import (
    print_error,
    print_info,
    print_success,
)

if TYPE_CHECKING:
    pass

app = new_typer(
    help=HELP.serve.app,
    rich_markup_mode="rich",
)


# =============================================================================
# Command: devops serve
# =============================================================================


def uvicorn_options(
    *, host: str, port: int, reload: bool, workers: int, log_level: str, service: bool
) -> dict[str, Any]:
    """The options that `devops serve` passes to `uvicorn.run`, besides the app. The start and
    its dry run both use them."""
    if service:
        return {"host": host, "port": port}
    if reload:
        return {"host": host, "port": port, "reload": True, "log_level": log_level.lower()}
    return {"host": host, "port": port, "workers": workers, "log_level": log_level.lower()}


def plan_serve(options: dict[str, Any], *, service: bool) -> list[PlannedRequest]:
    """The binds and the start of the server. The Service also binds its metrics port (#4876). A
    start makes no outbound request."""
    app_name = "service" if service else "rest"
    settings = " ".join(f"{name}={value}" for name, value in options.items())
    binds = [PlannedRequest(method="BIND", target=f"tcp {options['host']}:{options['port']}")]
    if service:
        metrics = f"tcp {options['host']}:{CONST_SERVICE_METRICS_PORT}"
        binds.append(PlannedRequest(method="BIND", target=metrics))
    return [*binds, PlannedRequest(method="START", target=f"uvicorn {app_name} app ({settings})")]


@app.callback(invoke_without_command=True)
@dry_run_class("request-plan")
def serve(
    ctx: typer.Context,
    host: str = typer.Option(
        DEFAULT_REST_HOST,
        "--host",
        "-h",
        help=HELP.serve.host,
    ),
    port: int = typer.Option(
        DEFAULT_REST_PORT,
        "--port",
        "-p",
        help=HELP.serve.port,
    ),
    reload: bool = typer.Option(
        False,
        "--reload",
        "-r",
        help=HELP.serve.reload,
    ),
    workers: int = typer.Option(
        DEFAULT_SERVER_WORKERS,
        "--workers",
        "-w",
        help=HELP.serve.workers,
    ),
    log_level: str = typer.Option(
        DEFAULT_LOG_LEVEL,
        "--log-level",
        "-l",
        help=HELP.serve.log_level,
    ),
    docs: bool = typer.Option(
        True,
        "--docs/--no-docs",
        help=HELP.serve.docs,
    ),
    service: bool = typer.Option(
        False,
        "--service",
        "-s",
        help=HELP.serve.service,
    ),
    dry_run: bool = typer.Option(False, "--dry-run", help=HELP.options.dry_run),
) -> None:
    """Start the asynchronous FastAPI REST service and OpenAPI engine."""
    if ctx.invoked_subcommand is not None:
        return

    options = uvicorn_options(
        host=host, port=port, reload=reload, workers=workers, log_level=log_level, service=service
    )
    if dry_run or is_dry_run():
        notes = [MESSAGES.serve.dry_run_note]
        if service:
            notes.append(MESSAGES.serve.service_dry_run_note)
        render_request_plan(
            MESSAGES.serve.dry_run_heading, plan_serve(options, service=service), notes
        )
        return

    from devops_cli.server.start import get_server_starter

    starter = get_server_starter()
    if service:
        from devops_cli.ai.research.store import expire_research_pages
        from devops_cli.config.settings import load_settings
        from devops_cli.github.app_installation import check_installation_grant
        from devops_cli.roadmap.job_probe import run_job_probe
        from devops_cli.roadmap.run import identity_refused, service_state_dir
        from devops_cli.server.json_logs import service_log_config
        from devops_cli.server.service import create_service_app, validate_service_mode

        settings = load_settings()

        try:
            parsed_secret = validate_service_mode(settings, reload=reload, workers=workers)
        except ValueError as exc:
            msg = str(exc)
            print_error(msg, prefix=False, safe=True)
            code = 2 if ("auto-reload" in msg or "worker processes" in msg) else 1
            raise typer.Exit(code=code) from None
        # The Service keeps only the webhook router, /metrics and the read-only API (#4574).
        state_dir = service_state_dir()
        service_app = partial(
            create_service_app,
            settings=settings,
            webhook_secret=parsed_secret,
            identity_refused=identity_refused,
            state_dir=state_dir,
            metrics_host=host,
            metrics_port=CONST_SERVICE_METRICS_PORT,
            check_grant=None if settings.service.preview else check_installation_grant,
            job_probe=None if settings.service.preview else run_job_probe,
            research_expiry=(
                None
                if settings.service.preview or not settings.qdrant.url
                else expire_research_pages
            ),
        )
        starter.start(
            service_app,
            factory=True,
            log_config=service_log_config(log_level),
            **options,
        )
        return

    print_success(
        MESSAGES.serve.starting_service.format(version=__version__),
        prefix=False,
    )
    print_info(MESSAGES.serve.listening_on.format(host=host, port=port), prefix=False)
    if docs:
        print_info(
            MESSAGES.serve.swagger_ui.format(host=host, port=port),
            prefix=False,
        )
        print_info(
            MESSAGES.serve.redoc.format(host=host, port=port),
            prefix=False,
        )
        print_info(
            MESSAGES.serve.openapi_json.format(host=host, port=port),
            prefix=False,
        )
    print_info(
        MESSAGES.serve.health_endpoint.format(host=host, port=port),
        prefix=False,
    )
    print_info(
        MESSAGES.serve.metrics_endpoint.format(host=host, port=port),
        prefix=False,
    )

    docs_url = "/docs" if docs else None
    redoc_url = "/redoc" if docs else None
    openapi_url = "/openapi.json" if docs else None

    from devops_cli.server.app import create_app

    fastapi_app = create_app(
        docs_url=docs_url,
        redoc_url=redoc_url,
        openapi_url=openapi_url,
    )

    if reload:
        # In reload mode, pass module string
        starter.start("devops_cli.server.app:create_app", factory=True, **options)
    else:
        starter.start(fastapi_app, **options)
