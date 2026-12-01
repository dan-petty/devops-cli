"""Docker command group (Engine API over the daemon socket)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Annotated, Any

import typer

from devops_cli.config.constants import (
    CONST_DOCKER_CPU_CRITICAL_PERCENT,
    CONST_DOCKER_CPU_WARNING_PERCENT,
    CONST_OUTPUT_FORMAT_TABLE,
)
from devops_cli.config.defaults import (
    DEFAULT_CURRENT_PATH,
    DEFAULT_PYTHON_IMAGE,
    DEFAULT_SANDBOX_NETWORK,
)
from devops_cli.core.cli import new_typer
from devops_cli.docker.docker_plans import (
    plan_docker_build,
    plan_docker_cache,
    plan_docker_images,
    plan_docker_prune,
    plan_docker_push,
    plan_docker_sandbox,
    plan_docker_sign,
    plan_docker_stats,
    plan_docker_verify,
)
from devops_cli.docker.engine import DockerEngineService, get_engine
from devops_cli.dry_run import is_dry_run
from devops_cli.dry_run.decorator import dry_run_class
from devops_cli.dry_run.requests import render_request_plan
from devops_cli.exceptions.docker import DockerEngineError, DockerError
from devops_cli.lang import ERRORS, HELP, MESSAGES
from devops_cli.models.docker import BuildCacheReport, ContainerStatEntry
from devops_cli.output import (
    TablePayload,
    escape_text,
    format_docker_stats_table,
    format_duration,
    print_error,
    print_info,
    print_success,
    print_table,
    write_stderr,
    write_stdout,
)
from devops_cli.output import (
    format_bytes as _format_bytes,
)
from devops_cli.output.serialization import SerializationFormat, emit_serialized, resolve_format

app = new_typer(help=HELP.docker.app, no_args_is_help=True)


# =============================================================================
# Docker Engine API Connection Helper
# =============================================================================


def _engine() -> DockerEngineService:
    """Resolve the shared Engine API service, surfacing daemon failures as CLI errors."""
    engine = get_engine()
    try:
        engine.client()
    except DockerError as exc:
        print_error(ERRORS.docker.cannot_connect.format(exc=exc), prefix=False, safe=True)
        raise typer.Exit(1) from exc
    return engine


# =============================================================================
# Command: devops docker images
# =============================================================================


@app.command("images")
@dry_run_class("request-plan")
def list_images(
    name: Annotated[str | None, typer.Option("--name", "-n", help=HELP.docker.name_filter)] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """List local Docker images."""
    if dry_run or is_dry_run():
        plan = plan_docker_images(name=name)
        render_request_plan("Planned requests for devops docker images:", plan)
        return
    images = _engine().list_images(name=name)

    rows: list[list[str]] = []
    for image in images:
        tags = image.tags or ["<none>:<none>"]
        for tag in tags:
            repo, _, t = tag.rpartition(":")
            size_mb = image.attrs.get("Size", 0) // (1024 * 1024)
            rows.append([repo or "<none>", t or "<none>", image.short_id, f"{size_mb} MB"])

    print_table(
        title=MESSAGES.docker.table_title_images,
        columns=[("Repository", "cyan"), "Tag", "ID", "Size"],
        rows=rows,
    )


# =============================================================================
# Command: devops docker build
# =============================================================================


@app.command()
@dry_run_class("request-plan")
def build(
    context: Annotated[Path, typer.Argument(help=HELP.docker.context_dir)] = DEFAULT_CURRENT_PATH,
    tag: Annotated[str | None, typer.Option("--tag", "-t", help=HELP.docker.tag)] = None,
    dockerfile: Annotated[
        Path | None, typer.Option("--file", "-f", help=HELP.docker.dockerfile)
    ] = None,
    no_cache: Annotated[bool, typer.Option("--no-cache", help=HELP.docker.no_cache)] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Build a Docker image."""
    if dry_run or is_dry_run():
        plan = plan_docker_build(context=context, tag=tag, dockerfile=dockerfile, no_cache=no_cache)
        render_request_plan("Planned requests for devops docker build:", plan)
        return
    client = _engine().client()
    kwargs: dict[str, Any] = {"path": str(context), "rm": True, "nocache": no_cache}
    if tag:
        kwargs["tag"] = tag
    if dockerfile:
        kwargs["dockerfile"] = str(dockerfile)

    print_info(MESSAGES.docker.building_from.format(context=context), prefix=False)
    image, build_logs = client.images.build(**kwargs)
    for chunk in build_logs:
        if "stream" in chunk:
            line = re.sub(r"[\x00-\x1f\x7f]", "", chunk["stream"]).rstrip()
            if line:
                print_info(line, prefix=False, safe=True)
    tag_suffix = f" ({tag})" if tag else ""
    print_success(MESSAGES.docker.built_image.format(short_id=image.short_id, suffix=tag_suffix))


# =============================================================================
# Command: devops docker push
# =============================================================================


@app.command()
@dry_run_class("request-plan")
def push(
    image: Annotated[str, typer.Argument(help=HELP.docker.image_name)],
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Push a Docker image to a registry."""
    if dry_run or is_dry_run():
        plan = plan_docker_push(image=image)
        render_request_plan("Planned requests for devops docker push:", plan)
        return
    from http import HTTPStatus

    from docker.errors import APIError, InvalidRepository

    client = _engine().client()
    print_info(MESSAGES.docker.pushing_image.format(image=escape_text(image)), prefix=False)
    try:
        for chunk in client.images.push(image, stream=True, decode=True):
            if "status" in chunk and "progressDetail" not in chunk:
                clean_status = re.sub(r"[\x00-\x1f\x7f]", "", str(chunk["status"]))
                print_info(clean_status, prefix=False, safe=True)
            elif "error" in chunk:
                clean_err = re.sub(r"[\x00-\x1f\x7f]", "", str(chunk["error"]))
                print_error(clean_err, prefix=False, safe=True)
                raise typer.Exit(1)
    except (InvalidRepository, APIError) as exc:
        is_bad_request = isinstance(exc, APIError) and exc.status_code == HTTPStatus.BAD_REQUEST
        if isinstance(exc, InvalidRepository) or is_bad_request:
            print_error(
                ERRORS.docker.invalid_image_name.format(image=image), prefix=False, safe=True
            )
            reason = getattr(exc, "explanation", None) or str(exc)
            if reason:
                print_error(str(reason), prefix=False, safe=True)
        else:
            reason = getattr(exc, "explanation", None) or str(exc)
            print_error(str(reason), prefix=False, safe=True)
        raise typer.Exit(1) from exc
    print_success(MESSAGES.docker.pushed_success)


# =============================================================================
# Command: devops docker prune
# =============================================================================


@app.command(help=HELP.docker.prune)
@dry_run_class("request-plan")
def prune(
    volumes: Annotated[bool, typer.Option("--volumes", help=HELP.docker.volumes)] = False,
    force: Annotated[bool, typer.Option("--force", "-f", help=HELP.options.force)] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Remove stopped containers, unused networks, dangling images and, with --volumes, unused volumes."""
    if dry_run or is_dry_run():
        plan = plan_docker_prune(volumes=volumes)
        render_request_plan("Planned requests for devops docker prune:", plan)
        return
    if not force:
        prompt = (
            "Remove stopped containers, unused networks, dangling images, and unused volumes?"
            if volumes
            else "Remove stopped containers, unused networks, and dangling images?"
        )
        typer.confirm(prompt, abort=True)
    engine = _engine()
    try:
        reclaimed_bytes = engine.prune(volumes=volumes)
    except DockerEngineError as exc:
        print_error(str(exc), prefix=False, safe=True)
        raise typer.Exit(1) from exc
    reclaimed_mb = reclaimed_bytes // (1024 * 1024)
    print_success(MESSAGES.docker.pruned_success.format(mb=reclaimed_mb))


# =============================================================================
# Command: devops docker stats
# =============================================================================


def _cpu_color(cpu_percentage: float) -> str:
    """Select the utilisation severity colour for a CPU percentage."""
    if cpu_percentage > CONST_DOCKER_CPU_CRITICAL_PERCENT:
        return "red"
    return "yellow" if cpu_percentage > CONST_DOCKER_CPU_WARNING_PERCENT else "green"


def _stats_row(sample: ContainerStatEntry) -> list[str]:
    """Render a typed container resource sample as a Rich table row."""
    color = _cpu_color(sample.cpu_percentage)
    return [
        sample.name,
        f"[{color}]{sample.cpu_percentage:.1f}%[/{color}]",
        f"{_format_bytes(sample.memory_usage_bytes)} / {_format_bytes(sample.memory_limit_bytes)}",
        f"{_format_bytes(sample.net_io_in_bytes)} / {_format_bytes(sample.net_io_out_bytes)}",
    ]


def _build_docker_stats_table(name_filter: str | None) -> TablePayload:
    """Build a TablePayload of live Docker container statistics from the Engine API."""
    engine = _engine()
    try:
        containers = engine.list_containers(name=name_filter)
    except DockerError:
        containers = []

    rows: list[list[str]] = []
    for container in containers:
        try:
            rows.append(_stats_row(engine.container_stats(container.container_id)))
        except DockerError:
            rows.append([container.name, "—", "—", "—"])

    return format_docker_stats_table(rows)


@app.command("stats")
@dry_run_class("request-plan")
def stats(
    name: Annotated[str | None, typer.Option("--name", "-n", help=HELP.docker.name_filter)] = None,
    watch: Annotated[bool, typer.Option("--watch", "-w", help=HELP.docker.watch)] = False,
    interval: Annotated[float, typer.Option("--interval", "-i", help=HELP.docker.interval)] = 2.0,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Display live container CPU, memory, and network I/O statistics."""
    if dry_run or is_dry_run():
        plan = plan_docker_stats(name=name)
        render_request_plan("Planned requests for devops docker stats:", plan)
        return

    if watch:
        from devops_cli.watchers.live_resource import LiveResourceWatcher

        watcher = LiveResourceWatcher(
            lambda: _build_docker_stats_table(name).render(),
            interval_seconds=interval,
            name="docker_stats",
        )
        watcher.watch()
    else:
        from devops_cli.output import print

        print(_build_docker_stats_table(name))


# =============================================================================
# Command: devops docker cache
# =============================================================================


def _build_cache_rows(report: BuildCacheReport) -> list[list[str]]:
    """Render BuildKit cache records as Rich table rows ordered by descending size."""
    ordered = sorted(report.records, key=lambda record: record.size_bytes, reverse=True)
    return [
        [
            record.cache_id[:12],
            record.cache_type or "—",
            _format_bytes(record.size_bytes),
            str(record.usage_count),
            "yes" if record.in_use else "no",
            "yes" if record.shared else "no",
            record.description[:60] or "—",
        ]
        for record in ordered
    ]


@app.command("cache")
@dry_run_class("request-plan")
def build_cache(
    prune: Annotated[bool, typer.Option("--prune", help=HELP.docker.prune_cache)] = False,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[bool, typer.Option("--json", help=HELP.options.json_output)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Introspect BuildKit multi-stage layer cache occupancy, reuse, and reclaimable space."""
    if dry_run or is_dry_run():
        plan = plan_docker_cache(prune=prune)
        render_request_plan("Planned requests for devops docker cache:", plan)
        return

    engine = _engine()
    if engine.is_podman():
        print_error(ERRORS.docker.podman_no_build_cache, prefix=False, safe=True)
        raise typer.Exit(1)
    report = engine.build_cache()

    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(report.model_dump(), resolved)
        return

    print_table(
        title=MESSAGES.docker.table_title_build_cache,
        columns=[
            ("ID", "cyan"),
            "Type",
            ("Size", "right"),
            ("Uses", "right"),
            "In Use",
            "Shared",
            "Step",
        ],
        rows=_build_cache_rows(report),
    )
    print_info(
        MESSAGES.docker.build_cache_summary.format(
            total=_format_bytes(report.total_bytes),
            reclaimable=_format_bytes(report.reclaimable_bytes),
            reuse=report.reuse_ratio * 100,
            in_use=report.in_use_count,
            shared=report.shared_count,
        )
    )

    if prune:
        reclaimed = engine.prune_build_cache()
        print_success(MESSAGES.docker.build_cache_pruned.format(reclaimed=_format_bytes(reclaimed)))


# =============================================================================
# Command: devops docker sandbox
# =============================================================================


@app.command("sandbox")
@dry_run_class("request-plan")
def docker_sandbox(
    command: Annotated[
        list[str],
        typer.Argument(help="Workload command to execute inside container sandbox"),
    ],
    image: Annotated[
        str | None,
        typer.Option("--image", "-i", help=HELP.sandbox.python_image),
    ] = None,
    workspace: Annotated[
        Path,
        typer.Option("--workspace", "-w", help="Workspace directory to mount"),
    ] = Path(DEFAULT_CURRENT_PATH),
    memory: Annotated[
        str,
        typer.Option("--memory", "-m", help="Memory limit (e.g. 2g, 512m)"),
    ] = "2g",
    cpus: Annotated[
        float,
        typer.Option("--cpus", "-c", help="CPU limit"),
    ] = 2.0,
    network: Annotated[
        str,
        typer.Option(
            "--network",
            "-n",
            help="Network mode: isolated | sandbox_namespace | public_whitelist | local_whitelist | bridge",
        ),
    ] = DEFAULT_SANDBOX_NETWORK,
    network_mode: Annotated[
        str | None,
        typer.Option(
            "--network-mode",
            help="Multi-tier network mode: isolated | sandbox_namespace | public_whitelist | local_whitelist | bridge",
        ),
    ] = None,
    public_whitelist: Annotated[
        str | None,
        typer.Option(
            "--public-whitelist", help="Comma-separated public domains/IPs allowed for egress"
        ),
    ] = None,
    local_whitelist: Annotated[
        str | None,
        typer.Option("--local-whitelist", help="Comma-separated local URLs/IPs allowed for egress"),
    ] = None,
    read_only: Annotated[
        bool,
        typer.Option("--read-only", help="Mount workspace as read-only"),
    ] = False,
    rootless: Annotated[
        bool,
        typer.Option("--rootless/--root", help="Run container with host user UID/GID"),
    ] = True,
    seccomp_profile: Annotated[
        Path | None,
        typer.Option("--seccomp-profile", help=HELP.sandbox.seccomp_profile),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Execute workload inside an isolated, disposable Docker container sandbox."""
    from devops_cli.docker.sandbox import WorkloadSandboxConfig, WorkloadSandboxRunner
    from devops_cli.sandbox.models import container_sandbox_policy

    policy = container_sandbox_policy(seccomp_profile)
    image = image or DEFAULT_PYTHON_IMAGE

    effective_mode = network_mode or network
    pub_list = (
        [item.strip() for item in public_whitelist.split(",") if item.strip()]
        if public_whitelist
        else []
    )
    loc_list = (
        [item.strip() for item in local_whitelist.split(",") if item.strip()]
        if local_whitelist
        else []
    )

    cfg = WorkloadSandboxConfig(
        workspace_dir=workspace,
        command=command,
        image=image,
        read_only=read_only,
        memory_limit=memory,
        cpu_limit=cpus,
        network_mode=effective_mode,
        public_whitelist=pub_list,
        local_whitelist=loc_list,
        rootless=rootless,
        policy=policy,
    )
    sandbox_runner = WorkloadSandboxRunner(cfg)

    if dry_run or is_dry_run():
        ws_resolved = sandbox_runner._validate_workspace_dir()
        plan = plan_docker_sandbox(
            command=command,
            image=image,
            workspace=ws_resolved,
            network_mode=effective_mode,
            read_only=read_only,
            rootless=rootless,
            declared_controls=sandbox_runner.declared_controls(),
            seccomp_profile=policy.seccomp_profile.path if policy.seccomp_profile else None,
        )
        render_request_plan("Planned requests for devops docker sandbox (dry-run):", plan)
        return

    print_info(f"Running command in sandbox ({image}, network={cfg.network_mode})...")
    res = sandbox_runner.run()
    if res.stdout:
        write_stdout(res.stdout)
    if res.stderr:
        write_stderr(res.stderr)

    if res.exit_code != 0:
        raise typer.Exit(res.exit_code)
    print_success(f"Sandbox workload completed in {format_duration(res.duration_seconds)}")


# =============================================================================
# Sigstore Cosign Commands (Signing & Verification)
# =============================================================================


@app.command("sign")
@dry_run_class("request-plan")
def docker_sign(
    image: Annotated[
        str, typer.Argument(help="Target container image reference (name:tag or digest)")
    ],
    key: Annotated[
        str | None,
        typer.Option("--key", "-k", help="Path to private key or keyring:<name>"),
    ] = None,
    keyless: Annotated[
        bool,
        typer.Option("--keyless/--keyed", help="Sign keylessly using OIDC/Fulcio"),
    ] = True,
    oidc_token: Annotated[
        str | None,
        typer.Option(
            "--oidc-token", help="OIDC identity token or keyring:<name> for keyless signing"
        ),
    ] = None,
    annotation: Annotated[
        list[str] | None,
        typer.Option("--annotation", "-a", help="Custom supply chain key=value annotations"),
    ] = None,
    upload: Annotated[
        bool,
        typer.Option("--upload/--no-upload", help="Upload signature to remote registry"),
    ] = True,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Sign a container image using Sigstore Cosign (keyless or keyed)."""
    if dry_run or is_dry_run():
        plan = plan_docker_sign(
            image=image,
            key=key,
            keyless=keyless,
            upload=upload,
            annotations=annotation,
        )
        render_request_plan("Planned requests for devops docker sign (dry-run):", plan)
        return

    from devops_cli.docker.cosign import CosignRunner
    from devops_cli.exceptions.docker import CosignError
    from devops_cli.exceptions.tools import DependencyError
    from devops_cli.models.docker import DockerSignRequest

    runner = CosignRunner()
    req = DockerSignRequest(
        image=image,
        key=key,
        keyless=keyless,
        oidc_token=oidc_token,
        annotations=annotation or [],
        upload=upload,
        dry_run=False,
    )

    try:
        res = runner.sign_image(req)
        print_success(f"Image '{image}' signed successfully. (signature: {res.signature_ref})")
    except (DependencyError, CosignError) as exc:
        print_error(str(exc))
        raise typer.Exit(1) from exc


@app.command("verify")
@dry_run_class("request-plan")
def docker_verify(
    image: Annotated[str, typer.Argument(help="Target container image reference to verify")],
    key: Annotated[
        str | None,
        typer.Option("--key", "-k", help="Path to public key or keyring:<name>"),
    ] = None,
    certificate_identity: Annotated[
        str | None,
        typer.Option(
            "--certificate-identity", help="Expected signer certificate identity (SAN/email/URI)"
        ),
    ] = None,
    certificate_oidc_issuer: Annotated[
        str | None,
        typer.Option("--certificate-oidc-issuer", help="Expected OIDC certificate issuer URL"),
    ] = None,
    attestation: Annotated[
        bool,
        typer.Option(
            "--attestation", help="Verify in-toto attestation predicate instead of signature"
        ),
    ] = False,
    predicate_type: Annotated[
        str | None,
        typer.Option(
            "--type", help="Attestation predicate type (e.g. slsaprovenance, spdx, custom)"
        ),
    ] = None,
    insecure_ignore_tlog: Annotated[
        bool,
        typer.Option("--insecure-ignore-tlog", help="Ignore Rekor transparency log verification"),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Verify container image signature or attestation using Sigstore Cosign."""
    if dry_run or is_dry_run():
        plan = plan_docker_verify(
            image=image,
            key=key,
            cert_identity=certificate_identity,
            cert_issuer=certificate_oidc_issuer,
            attestation=attestation,
            predicate_type=predicate_type,
            insecure_ignore_tlog=insecure_ignore_tlog,
        )
        render_request_plan("Planned requests for devops docker verify (dry-run):", plan)
        return

    from devops_cli.docker.cosign import CosignRunner
    from devops_cli.exceptions.docker import CosignVerificationError
    from devops_cli.exceptions.tools import DependencyError
    from devops_cli.models.docker import DockerVerifyRequest

    runner = CosignRunner()
    req = DockerVerifyRequest(
        image=image,
        key=key,
        cert_identity=certificate_identity,
        cert_issuer=certificate_oidc_issuer,
        attestation=attestation,
        predicate_type=predicate_type,
        insecure_ignore_tlog=insecure_ignore_tlog,
        dry_run=False,
    )

    try:
        res = runner.verify_image(req)
        print_success(
            f"Image '{image}' signature verified successfully ({len(res.signatures)} signatures)."
        )
    except (DependencyError, CosignVerificationError) as exc:
        print_error(str(exc))
        raise typer.Exit(1) from exc
