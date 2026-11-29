"""OpenTofu and Terraform Infrastructure-as-Code subcommands."""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated, Any, Final

import typer

from devops_cli.config.constants import (
    CONST_OPENTOFU_BINARIES,
    CONST_OUTPUT_FORMAT_TABLE,
    CONST_TF_AWS_DIR,
    CONST_TF_AZURE_DIR,
    CONST_TF_GCP_DIR,
)
from devops_cli.config.defaults import (
    DEFAULT_CURRENT_PATH,
    DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
)
from devops_cli.core.binaries import check_binary
from devops_cli.core.cli import new_typer
from devops_cli.core.process import run_subprocess
from devops_cli.core.repo import find_worktree_root, main_worktree_root
from devops_cli.core.validation import validate_dir
from devops_cli.dry_run import is_dry_run
from devops_cli.dry_run.decorator import dry_run_class
from devops_cli.dry_run.requests import render_request_plan
from devops_cli.exceptions.validation import ValidationError
from devops_cli.lang import HELP, MESSAGES
from devops_cli.models.tf import (
    TFCostBreakdownResult,
    TFLintResult,
    TFOutputResult,
)
from devops_cli.output import (
    format_tf_status_table,
    format_tflint_table,
    print,
    print_error,
    print_info,
    print_success,
    print_table,
    print_warning,
    write_stdout,
)
from devops_cli.output.serialization import SerializationFormat, emit_serialized, resolve_format
from devops_cli.tf.tf_plans import (
    build_tf_apply_cmd,
    build_tf_deploy_cloud_cmds,
    build_tf_destroy_cmd,
    build_tf_init_cmd,
    build_tf_output_cmd,
    build_tf_passthrough_cmd,
    build_tf_plan_cmd,
    plan_tf_apply,
    plan_tf_cost_breakdown,
    plan_tf_cost_diff,
    plan_tf_deploy_cloud,
    plan_tf_destroy,
    plan_tf_init,
    plan_tf_lint,
    plan_tf_output,
    plan_tf_passthrough,
    plan_tf_plan,
)

# Allow wrapper options before <directory> and forward every token after it to OpenTofu (#5318).
_TF_PASSTHROUGH_SETTINGS: Final[dict[str, Any]] = {
    "allow_interspersed_args": False,
    "allow_extra_args": True,
    "ignore_unknown_options": False,
}

app = new_typer(
    help=HELP.tf.app,
    no_args_is_help=True,
)


# =============================================================================
# OpenTofu / Terraform Binary & Path Helpers
# =============================================================================


def _resolve_tf_binary(dry_run: bool = False) -> str:
    """Find available OpenTofu or Terraform executable in PATH."""
    for binary_name in CONST_OPENTOFU_BINARIES:
        if check_binary(binary_name):
            return binary_name

    if dry_run or is_dry_run():
        return "tofu"

    print_error(MESSAGES.tf.binary_not_found, prefix=False)
    raise typer.Exit(1)


def _get_cloud_dir(cloud_provider: str, repo_root: Path) -> Path:
    """The example root module of a supported cloud provider in the infra checkout `repo_root`."""
    provider_map = {
        "aws": repo_root / CONST_TF_AWS_DIR,
        "azure": repo_root / CONST_TF_AZURE_DIR,
        "gcp": repo_root / CONST_TF_GCP_DIR,
    }
    key = cloud_provider.lower()
    if key not in provider_map:
        print_error(
            f"Unsupported cloud provider '{cloud_provider}'. Supported providers: aws, azure, gcp",
            prefix=False,
        )
        raise typer.Exit(1)
    return provider_map[key]


def _get_default_var_file(cloud_provider: str, repo_root: Path) -> Path | None:
    """The values of the provider's example, `<provider>.tfvars.example` beside its root module,
    when the file exists."""
    key = cloud_provider.lower()
    candidate = _get_cloud_dir(key, repo_root) / f"{key}.tfvars.example"
    return candidate if candidate.exists() else None


def _prepare_tf_stack_run(target: Path, *, action: str, dry_run: bool) -> dict[str, str] | None:
    """Enforce agent access, core budget floor, and reader App credentials for a stack run."""
    from devops_cli.tf.access import prepare_tf_stack_run

    return prepare_tf_stack_run(target, action=action, dry_run=dry_run)


# =============================================================================
# Command: devops tf init
# =============================================================================


@app.command("init", context_settings=_TF_PASSTHROUGH_SETTINGS)
@dry_run_class("request-plan")
def tf_init(
    ctx: typer.Context,
    directory: Annotated[Path, typer.Argument(help=HELP.tf.target_dir)] = DEFAULT_CURRENT_PATH,
    upgrade: Annotated[bool, typer.Option("--upgrade", help=HELP.tf.upgrade_modules)] = False,
    reconfigure: Annotated[bool, typer.Option("--reconfigure", help=HELP.tf.reconfigure)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Initialize an OpenTofu working directory."""
    target = validate_dir(directory)
    binary = "tofu" if (dry_run or is_dry_run()) else _resolve_tf_binary(dry_run)
    cmd = build_tf_init_cmd(
        binary=binary, upgrade=upgrade, reconfigure=reconfigure, extra_args=ctx.args
    )

    if dry_run or is_dry_run():
        render_request_plan(
            f"Plan for initializing OpenTofu in {target}",
            plan_tf_init(
                target, upgrade=upgrade, reconfigure=reconfigure, binary=binary, extra_args=ctx.args
            ),
        )
        return

    print_info(MESSAGES.tf.init_header.format(path=str(target)), prefix=False)
    result = run_subprocess(
        cmd,
        cwd=target,
        check=True,
        timeout=DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
    )
    if result.returncode == 0:
        print_success(MESSAGES.tf.init_success)


# =============================================================================
# Command: devops tf plan
# =============================================================================


@app.command("plan", context_settings=_TF_PASSTHROUGH_SETTINGS)
@dry_run_class("request-plan")
def tf_plan(
    ctx: typer.Context,
    directory: Annotated[Path, typer.Argument(help=HELP.tf.target_dir)] = DEFAULT_CURRENT_PATH,
    var_file: Annotated[Path | None, typer.Option("--var-file", help=HELP.tf.var_file)] = None,
    out: Annotated[Path | None, typer.Option("--out", help=HELP.tf.out_plan)] = None,
    destroy: Annotated[bool, typer.Option("--destroy", help=HELP.tf.destroy_plan)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Generate and show an OpenTofu execution plan."""
    target = validate_dir(directory)
    dry = dry_run or is_dry_run()
    child_env = _prepare_tf_stack_run(target, action="plan", dry_run=dry)
    binary = "tofu" if dry else _resolve_tf_binary(dry_run)
    cmd = build_tf_plan_cmd(
        binary=binary, var_file=var_file, out=out, destroy=destroy, extra_args=ctx.args
    )

    if dry:
        render_request_plan(
            f"Plan for OpenTofu execution plan in {target}",
            plan_tf_plan(
                target,
                var_file=var_file,
                out=out,
                destroy=destroy,
                binary=binary,
                extra_args=ctx.args,
            ),
        )
        return

    print_info(MESSAGES.tf.plan_header.format(path=str(target)), prefix=False)
    result = run_subprocess(
        cmd,
        cwd=target,
        env=child_env,
        check=True,
        timeout=DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
    )
    if result.returncode == 0:
        print_success(MESSAGES.tf.plan_success)


# =============================================================================
# Command: devops tf apply
# =============================================================================


@app.command("apply", context_settings=_TF_PASSTHROUGH_SETTINGS)
@dry_run_class("request-plan")
def tf_apply(
    ctx: typer.Context,
    directory: Annotated[Path, typer.Argument(help=HELP.tf.target_dir)] = DEFAULT_CURRENT_PATH,
    var_file: Annotated[Path | None, typer.Option("--var-file", help=HELP.tf.var_file)] = None,
    plan_file: Annotated[Path | None, typer.Option("--plan-file", help=HELP.tf.plan_file)] = None,
    auto_approve: Annotated[
        bool, typer.Option("--auto-approve", help=HELP.options.auto_approve)
    ] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Create or update OpenTofu infrastructure."""
    target = validate_dir(directory)
    dry = dry_run or is_dry_run()
    _prepare_tf_stack_run(target, action="apply", dry_run=dry)
    binary = "tofu" if dry else _resolve_tf_binary(dry_run)
    cmd = build_tf_apply_cmd(
        binary=binary,
        var_file=var_file,
        plan_file=plan_file,
        auto_approve=auto_approve,
        extra_args=ctx.args,
    )

    if dry_run or is_dry_run():
        render_request_plan(
            f"Plan for applying OpenTofu infrastructure in {target}",
            plan_tf_apply(
                target,
                var_file=var_file,
                plan_file=plan_file,
                auto_approve=auto_approve,
                binary=binary,
                extra_args=ctx.args,
            ),
        )
        return

    print_info(MESSAGES.tf.apply_header.format(path=str(target)), prefix=False)
    result = run_subprocess(
        cmd,
        cwd=target,
        check=True,
        timeout=DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
    )
    if result.returncode == 0:
        print_success(MESSAGES.tf.apply_success)


# =============================================================================
# Command: devops tf destroy
# =============================================================================


@app.command("destroy", context_settings=_TF_PASSTHROUGH_SETTINGS)
@dry_run_class("request-plan")
def tf_destroy(
    ctx: typer.Context,
    directory: Annotated[Path, typer.Argument(help=HELP.tf.target_dir)] = DEFAULT_CURRENT_PATH,
    var_file: Annotated[Path | None, typer.Option("--var-file", help=HELP.tf.var_file)] = None,
    auto_approve: Annotated[
        bool, typer.Option("--auto-approve", help=HELP.options.auto_approve)
    ] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Destroy OpenTofu-managed infrastructure."""
    target = validate_dir(directory)
    dry = dry_run or is_dry_run()
    _prepare_tf_stack_run(target, action="destroy", dry_run=dry)
    binary = "tofu" if dry else _resolve_tf_binary(dry_run)
    cmd = build_tf_destroy_cmd(
        binary=binary, var_file=var_file, auto_approve=auto_approve, extra_args=ctx.args
    )

    if dry_run or is_dry_run():
        render_request_plan(
            f"Plan for destroying OpenTofu infrastructure in {target}",
            plan_tf_destroy(
                target,
                var_file=var_file,
                auto_approve=auto_approve,
                binary=binary,
                extra_args=ctx.args,
            ),
        )
        return

    print_info(MESSAGES.tf.destroy_header.format(path=str(target)), prefix=False)
    result = run_subprocess(
        cmd,
        cwd=target,
        check=True,
        timeout=DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
    )
    if result.returncode == 0:
        print_success(MESSAGES.tf.destroy_success)


# =============================================================================
# Command: devops tf output
# =============================================================================


@app.command("output", context_settings=_TF_PASSTHROUGH_SETTINGS)
@dry_run_class("request-plan")
def tf_output(
    ctx: typer.Context,
    directory: Annotated[Path, typer.Argument(help=HELP.tf.target_dir)] = DEFAULT_CURRENT_PATH,
    json_output: Annotated[
        bool, typer.Option("--json", "-j", help=HELP.options.json_output)
    ] = False,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    raw: Annotated[bool, typer.Option("--raw", "-r", help=HELP.options.raw)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Read an output variable from the OpenTofu state."""
    target = validate_dir(directory)
    binary = "tofu" if (dry_run or is_dry_run()) else _resolve_tf_binary(dry_run)
    resolved_format = resolve_format(output_format, json_output=json_output)
    is_json = resolved_format != CONST_OUTPUT_FORMAT_TABLE
    cmd = build_tf_output_cmd(binary=binary, json_mode=is_json, raw=raw, extra_args=ctx.args)

    if dry_run or is_dry_run():
        requests = plan_tf_output(
            target, json_mode=is_json, raw=raw, binary=binary, extra_args=ctx.args
        )
        if is_json:
            res = TFOutputResult(
                directory=str(target),
                outputs={},
                success=True,
                dry_run=True,
                requests=[r.__dict__ for r in requests],
            )
            emit_serialized(res.model_dump(), resolved_format)
            return
        render_request_plan(f"Plan for OpenTofu output in {target}", requests)
        return

    result = run_subprocess(
        cmd,
        cwd=target,
        check=True,
        capture_output=True,
        text=True,
        timeout=DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
    )
    if resolved_format != CONST_OUTPUT_FORMAT_TABLE:
        try:
            payload = json.loads(result.stdout)
        except json.JSONDecodeError:
            payload = result.stdout
        emit_serialized(payload, resolved_format)
        return
    write_stdout(result.stdout)


# =============================================================================
# Command: devops tf validate
# =============================================================================


@app.command("validate", context_settings=_TF_PASSTHROUGH_SETTINGS)
@dry_run_class("no-external-request")
def tf_validate(
    ctx: typer.Context,
    directory: Annotated[Path, typer.Argument(help=HELP.tf.target_dir)] = DEFAULT_CURRENT_PATH,
    no_color: Annotated[bool, typer.Option("--no-color", help=HELP.tf.no_color)] = False,
) -> None:
    """Validate the OpenTofu configuration files in a directory."""
    target = validate_dir(directory)
    binary = _resolve_tf_binary()

    flags = ["-no-color", *ctx.args] if no_color else ctx.args
    cmd = build_tf_passthrough_cmd("validate", extra_args=flags, binary=binary)

    print_info(MESSAGES.tf.validate_header.format(path=str(target)), prefix=False)
    result = run_subprocess(
        cmd,
        cwd=target,
        check=True,
        timeout=DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
    )
    if result.returncode == 0:
        print_success(MESSAGES.tf.validate_success)


# =============================================================================
# Command: devops tf fmt
# =============================================================================


@app.command("fmt", context_settings=_TF_PASSTHROUGH_SETTINGS)
@dry_run_class("no-external-request")
def tf_fmt(
    ctx: typer.Context,
    directory: Annotated[Path, typer.Argument(help=HELP.tf.target_dir)] = DEFAULT_CURRENT_PATH,
    check: Annotated[bool, typer.Option("--check", "-c", help=HELP.tf.check_fmt)] = False,
    recursive: Annotated[
        bool, typer.Option("--recursive", "-r", help=HELP.tf.recursive_fmt)
    ] = True,
) -> None:
    """Rewrites OpenTofu configuration files to canonical format."""
    target = validate_dir(directory)
    binary = _resolve_tf_binary()

    cmd = [binary, "fmt"]
    if check:
        cmd.append("-check")
    if recursive:
        cmd.append("-recursive")
    cmd.extend(ctx.args)

    print_info(MESSAGES.tf.fmt_header.format(path=str(target)), prefix=False)
    result = run_subprocess(
        cmd,
        cwd=target,
        check=True,
        timeout=DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
    )
    if result.returncode == 0:
        print_success(MESSAGES.tf.fmt_success)


# =============================================================================
# Pass-through mirror verbs: import, state, show, force-unlock
# =============================================================================


def _run_tf_mirror_verb(
    verb: str,
    directory: Path,
    *,
    dry_run: bool,
    extra_args: Sequence[str],
) -> None:
    """Execute or plan a thin OpenTofu mirror verb with trailing pass-through args."""
    target = validate_dir(directory)
    binary = "tofu" if (dry_run or is_dry_run()) else _resolve_tf_binary(dry_run)
    if dry_run or is_dry_run():
        render_request_plan(
            f"Plan for OpenTofu {verb} in {target}",
            plan_tf_passthrough(verb, target, extra_args=extra_args, binary=binary),
        )
        return
    cmd = build_tf_passthrough_cmd(verb, extra_args=extra_args, binary=binary)
    run_subprocess(
        cmd,
        cwd=target,
        check=True,
        timeout=DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
    )


@app.command("import", help=HELP.tf.import_cmd, context_settings=_TF_PASSTHROUGH_SETTINGS)
@dry_run_class("request-plan")
def tf_import(
    ctx: typer.Context,
    directory: Annotated[Path, typer.Argument(help=HELP.tf.target_dir)] = DEFAULT_CURRENT_PATH,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Import existing infrastructure resources into OpenTofu state."""
    _run_tf_mirror_verb("import", directory, dry_run=dry_run, extra_args=ctx.args)


@app.command("state", help=HELP.tf.state, context_settings=_TF_PASSTHROUGH_SETTINGS)
@dry_run_class("request-plan")
def tf_state(
    ctx: typer.Context,
    directory: Annotated[Path, typer.Argument(help=HELP.tf.target_dir)] = DEFAULT_CURRENT_PATH,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Inspect and manage resources in OpenTofu state."""
    _run_tf_mirror_verb("state", directory, dry_run=dry_run, extra_args=ctx.args)


@app.command("show", help=HELP.tf.show, context_settings=_TF_PASSTHROUGH_SETTINGS)
@dry_run_class("request-plan")
def tf_show(
    ctx: typer.Context,
    directory: Annotated[Path, typer.Argument(help=HELP.tf.target_dir)] = DEFAULT_CURRENT_PATH,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Show OpenTofu state or saved plan output."""
    _run_tf_mirror_verb("show", directory, dry_run=dry_run, extra_args=ctx.args)


@app.command("force-unlock", help=HELP.tf.force_unlock, context_settings=_TF_PASSTHROUGH_SETTINGS)
@dry_run_class("request-plan")
def tf_force_unlock(
    ctx: typer.Context,
    directory: Annotated[Path, typer.Argument(help=HELP.tf.target_dir)] = DEFAULT_CURRENT_PATH,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Release a stuck OpenTofu state lock by lock ID."""
    _run_tf_mirror_verb("force-unlock", directory, dry_run=dry_run, extra_args=ctx.args)


# =============================================================================
# Command: devops tf status
# =============================================================================


@app.command(name="status")
@dry_run_class("no-external-request")
def status_command(
    directory: Annotated[Path, typer.Argument(help=HELP.tf.target_dir)] = DEFAULT_CURRENT_PATH,
) -> None:
    """Show OpenTofu directory state, initialization status, and provider plugins."""
    target = validate_dir(directory)
    binary = _resolve_tf_binary()

    tf_dir = target / ".terraform"
    lock_file = target / ".terraform.lock.hcl"
    state_file = target / "terraform.tfstate"

    print(
        format_tf_status_table(
            target_name=target.name,
            target_dir=str(target),
            binary=binary,
            initialized=tf_dir.exists(),
            has_lock=lock_file.exists(),
            has_state=state_file.exists(),
        )
    )


# =============================================================================
# Command: devops tf graph
# =============================================================================


def _graph_rows(config: Any, graph: dict[str, list[str]]) -> list[list[str]]:
    """Render each declared address with its dependencies and source file."""
    origin = {r.address: r.source_file for r in config.resources}
    origin.update({m.address: m.source_file for m in config.modules})
    return [
        [address, ", ".join(dependencies) or "—", origin.get(address, "—")]
        for address, dependencies in sorted(graph.items())
    ]


def _report_parse_failures(config: Any) -> None:
    """Surface files that could not be parsed rather than silently omitting them."""
    if config.failed_files:
        print_warning(
            MESSAGES.tf.parse_failures.format(
                count=len(config.failed_files), files=", ".join(sorted(config.failed_files))
            )
        )


@app.command("graph")
@dry_run_class("no-external-request")
def tf_graph(
    directory: Annotated[Path, typer.Argument(help=HELP.tf.target_dir)] = DEFAULT_CURRENT_PATH,
    resource: Annotated[
        str | None, typer.Option("--resource", "-r", help=HELP.tf.resource_address)
    ] = None,
    json_output: Annotated[bool, typer.Option("--json", help=HELP.options.json_output)] = False,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
) -> None:
    """Inspect the in-memory resource dependency graph and blast radius."""
    from devops_cli.tf.analysis import (
        build_dependency_graph,
        compute_blast_radius,
        parse_hcl_directory,
    )

    resolved_format = resolve_format(output_format, json_output=json_output)
    target = validate_dir(directory)
    config = parse_hcl_directory(target)
    graph = build_dependency_graph(config)

    if resource:
        if resource not in graph:
            print_error(
                MESSAGES.tf.graph_unknown_address.format(address=resource, directory=target.name),
                prefix=False,
            )
            raise typer.Exit(1)
        radius = compute_blast_radius(graph, resource)
        if resolved_format != CONST_OUTPUT_FORMAT_TABLE:
            emit_serialized(radius.model_dump(), resolved_format)
            return
        print_table(
            title=MESSAGES.tf.table_title_blast_radius.format(address=resource),
            columns=[("Impacted Address", "cyan"), "Relationship"],
            rows=[[address, "direct"] for address in radius.direct_dependents]
            + [
                [address, "transitive"]
                for address in radius.transitive_dependents
                if address not in radius.direct_dependents
            ],
        )
        print_info(
            MESSAGES.tf.blast_radius_summary.format(
                address=resource,
                impact=radius.impact_count,
                depends=", ".join(radius.depends_on) or "nothing",
            )
        )
        return

    if resolved_format != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized({"graph": graph, "directory": str(target)}, resolved_format)
        return

    if not graph:
        print_info(MESSAGES.tf.graph_no_resources.format(directory=target.name), prefix=False)
        _report_parse_failures(config)
        return

    print_table(
        title=MESSAGES.tf.table_title_graph.format(directory=target.name),
        columns=[("Address", "cyan"), "Depends On", "Source File"],
        rows=_graph_rows(config, graph),
    )
    print_info(
        MESSAGES.tf.graph_summary.format(
            resources=len(config.resources),
            modules=len(config.modules),
            edges=sum(len(deps) for deps in graph.values()),
            files=len(config.parsed_files),
        )
    )
    _report_parse_failures(config)


# =============================================================================
# Command: devops tf drift
# =============================================================================


def _drift_rows(report: Any) -> list[list[str]]:
    """Render divergence rows for missing, orphaned, and attribute-drifted resources."""
    rows: list[list[str]] = []
    for address in report.missing_from_state:
        rows.append([address, "declared, not in state"])
    for address in report.orphaned_in_state:
        rows.append([address, "in state, not declared"])
    for address in report.drifted:
        rows.append([address, "attribute changed"])
    return rows


def _emit_state_unavailable(config: Any, resolved_format: str) -> None:
    """Surface state unavailable warning or serialized empty report."""
    from devops_cli.tf.analysis import detect_drift

    report = detect_drift(config, None)
    if resolved_format != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(report.model_dump(), resolved_format)
        return
    _report_parse_failures(config)
    print_warning(MESSAGES.tf.state_unavailable)


def _drift_exit_code(plan_result: Any, report: Any) -> int:
    """Resolve `devops tf drift` exit code: 1 (check error/unknown) wins over 2 (drift) over 0."""
    if plan_result.failed_checks or plan_result.unknown_checks:
        return 1
    if plan_result.plan_returncode == 2 or report.drift_detected:
        return 2
    return 0


def _emit_drift_checks(plan_result: Any) -> None:
    """Surface failed/error and unknown check addresses returned by the saved plan."""
    if plan_result.failed_checks:
        print_error(
            MESSAGES.tf.drift_failed_checks.format(
                count=len(plan_result.failed_checks),
                checks=", ".join(plan_result.failed_checks),
            ),
            prefix=False,
        )
    if plan_result.unknown_checks:
        print_error(
            MESSAGES.tf.drift_unknown_checks.format(
                count=len(plan_result.unknown_checks),
                checks=", ".join(plan_result.unknown_checks),
            ),
            prefix=False,
        )


def _emit_plan_error(config: Any, resolved_format: str, plan_error: str) -> None:
    """Emit plan execution failure in serialized or table mode."""
    from devops_cli.models.tf import IaCDriftReport

    if resolved_format != CONST_OUTPUT_FORMAT_TABLE:
        error_report = IaCDriftReport(
            directory=config.directory,
            state_present=True,
            plan_error=plan_error,
        )
        emit_serialized(error_report.model_dump(), resolved_format)
        return
    _report_parse_failures(config)
    print_error(plan_error, prefix=False)


def _emit_table_drift_report(
    target: Path, config: Any, report: Any, plan_result: Any, exit_code: int
) -> None:
    """Print drift table/status and saved-plan check errors for table format."""
    _report_parse_failures(config)
    if report.drift_detected:
        print_table(
            title=MESSAGES.tf.table_title_drift.format(directory=target.name),
            columns=[("Address", "cyan"), "Divergence"],
            rows=_drift_rows(report),
        )
        print_info(
            MESSAGES.tf.drift_summary.format(
                missing=len(report.missing_from_state),
                orphaned=len(report.orphaned_in_state),
                drifted=len(report.drifted),
                synced=len(report.in_sync),
            )
        )
    elif exit_code == 2:
        print_warning(MESSAGES.tf.drift_plan_changes, prefix=False)
    elif exit_code == 0:
        print_success(MESSAGES.tf.drift_in_sync.format(count=len(report.in_sync)))

    _emit_drift_checks(plan_result)


@app.command("drift")
@dry_run_class("no-external-request")
def tf_drift(
    directory: Annotated[Path, typer.Argument(help=HELP.tf.target_dir)] = DEFAULT_CURRENT_PATH,
    json_output: Annotated[bool, typer.Option("--json", help=HELP.options.json_output)] = False,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
) -> None:
    """Compare declared configuration against recorded state.

    Exit codes:
        0: No drift detected and all checks passed.
        1: Plan error, failed check, or unknown check result.
        2: Drift detected.
    """
    from devops_cli.tf.analysis import (
        detect_drift,
        is_directory_initialized,
        parse_hcl_directory,
        read_plan_drift,
        read_state,
    )

    resolved_format = resolve_format(output_format, json_output=json_output)
    target = validate_dir(directory)
    config = parse_hcl_directory(target)

    if not is_directory_initialized(target):
        _emit_state_unavailable(config, resolved_format)
        return

    binary = _resolve_tf_binary()
    state = read_state(target, binary=binary)
    if state is None:
        _emit_state_unavailable(config, resolved_format)
        return

    plan_result = read_plan_drift(target, binary=binary)
    if plan_result.plan_returncode not in (0, 2):
        _emit_plan_error(config, resolved_format, plan_result.plan_error)
        raise typer.Exit(1)

    report = detect_drift(
        config,
        state,
        drifted_addresses=plan_result.drifted,
        failed_checks=plan_result.failed_checks,
        unknown_checks=plan_result.unknown_checks,
    )
    exit_code = _drift_exit_code(plan_result, report)

    if resolved_format != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(report.model_dump(), resolved_format)
    else:
        _emit_table_drift_report(target, config, report, plan_result, exit_code)

    if exit_code:
        raise typer.Exit(exit_code)


# =============================================================================
# Command: devops tf deploy-cloud
# =============================================================================


def _confirm_deploy_without_checkout_state(
    provider: str,
    repo_root: Path,
    cloud_dir: Path,
    *,
    auto_approve: bool,
    dry_run: bool = False,
) -> None:
    """Stop a deploy from a linked worktree that would start from empty local state.

    The provider configurations keep their state in an untracked `terraform.tfstate` beside
    them, and `git worktree add` copies no untracked file, so a worktree's provider directory
    lacks the main checkout's state and `apply` there plans to create every resource again.
    When the main checkout's directory holds local resource state and this one does not, an
    auto-approved deploy stops and any other asks first; a dry run only warns. A remote
    backend's cached configuration is not local state, so a remote backend never stops it.
    """
    from devops_cli.tf.analysis import holds_local_resource_state

    checkout_dir = _get_cloud_dir(provider, main_worktree_root(repo_root))
    if (
        checkout_dir == cloud_dir
        or holds_local_resource_state(cloud_dir)
        or not holds_local_resource_state(checkout_dir)
    ):
        return
    print_warning(
        MESSAGES.tf.deploy_cloud_state_in_checkout.format(path=cloud_dir, checkout=checkout_dir),
        safe=True,
    )
    if dry_run or is_dry_run():
        return
    if auto_approve:
        print_error(MESSAGES.tf.deploy_cloud_state_auto_approve_refused, prefix=False)
        raise typer.Exit(1)
    if not typer.confirm(MESSAGES.tf.deploy_cloud_confirm_empty_state, default=False):
        raise typer.Exit(1)


@app.command(name="deploy-cloud")
@dry_run_class("request-plan")
def deploy_cloud(
    provider: Annotated[str, typer.Option("--provider", help=HELP.options.provider)],
    auto_approve: Annotated[
        bool, typer.Option("--auto-approve", help=HELP.options.auto_approve)
    ] = False,
    var_file: Annotated[Path | None, typer.Option("--var-file", help=HELP.tf.var_file)] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Deploy cloud Kubernetes infrastructure for AWS, Azure, or GCP from an infra checkout.

    Runs `tofu init` and `tofu apply` in `tf/examples/<provider>` of the infra checkout that holds
    the working folder, with `<provider>.tfvars.example` there as the default variable file.
    """
    repo_root = find_worktree_root(Path.cwd())
    cloud_dir = _get_cloud_dir(provider, repo_root)
    if not cloud_dir.is_dir():
        raise ValidationError(
            MESSAGES.tf.deploy_cloud_dir_not_found.format(path=cloud_dir), field="provider"
        )
    _confirm_deploy_without_checkout_state(
        provider, repo_root, cloud_dir, auto_approve=auto_approve, dry_run=dry_run
    )
    resolved_var_file = var_file or _get_default_var_file(provider, repo_root)
    binary = "tofu" if (dry_run or is_dry_run()) else _resolve_tf_binary(dry_run)

    print_info(
        MESSAGES.tf.deploy_cloud_header.format(provider=provider.upper(), path=str(cloud_dir)),
        prefix=False,
    )

    if dry_run or is_dry_run():
        requests = plan_tf_deploy_cloud(
            cloud_dir=cloud_dir,
            resolved_var_file=resolved_var_file,
            auto_approve=auto_approve,
            binary=binary,
        )
        render_request_plan(
            f"Plan for deploying cloud infrastructure ({provider.upper()}) in {cloud_dir}",
            requests,
        )
        return

    init_cmd, apply_cmd = build_tf_deploy_cloud_cmds(
        binary=binary,
        resolved_var_file=resolved_var_file,
        auto_approve=auto_approve,
    )

    # Step 1: Init
    run_subprocess(
        init_cmd,
        cwd=cloud_dir,
        check=True,
        timeout=DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
    )

    # Step 2: Apply
    run_subprocess(
        apply_cmd,
        cwd=cloud_dir,
        check=True,
        timeout=DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
    )
    msg = MESSAGES.tf.deploy_cloud_success.format(provider=provider.upper())
    print_success(msg)


@app.command("lint")
@dry_run_class("request-plan")
def tf_lint(
    directory: Annotated[
        Path,
        typer.Argument(help=HELP.tf.target_dir),
    ] = DEFAULT_CURRENT_PATH,
    config: Annotated[
        Path | None,
        typer.Option("--config", "-c", help=HELP.tf.tflint_config),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.tf.tflint_dry_run),
    ] = False,
    json_output: Annotated[
        bool,
        typer.Option("--json", help=HELP.options.json_output),
    ] = False,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
) -> None:
    """Run TFLint static analysis on Terraform/OpenTofu configurations."""
    from devops_cli.output import print_muted
    from devops_cli.security.tflint import run_tflint_scan

    resolved_format = resolve_format(output_format, json_output=json_output)
    target_dir = directory.resolve()
    if dry_run or is_dry_run():
        requests = plan_tf_lint(target_dir, config=config)
        if resolved_format != CONST_OUTPUT_FORMAT_TABLE:
            res = TFLintResult(
                directory=str(target_dir),
                passed=True,
                issues_count=0,
                issues=[],
                dry_run=True,
                requests=[r.__dict__ for r in requests],
            )
            emit_serialized(res.model_dump(), resolved_format)
            return
        render_request_plan(f"Plan for TFLint scan on {target_dir}", requests)
        return

    if resolved_format == CONST_OUTPUT_FORMAT_TABLE:
        print_muted(f"Executing TFLint static analysis on '{target_dir}'...")
    findings = run_tflint_scan(target_dir=target_dir, config_file=config)

    if findings.status != "ran":
        print_error(
            MESSAGES.tf.tflint_not_run.format(status=findings.status, reason=findings.reason),
            safe=True,
        )
        raise typer.Exit(1)

    if resolved_format != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized([f.model_dump() for f in findings], resolved_format)
        return

    if not findings:
        print_success("No Terraform / OpenTofu lint issues detected.")
        return

    print(format_tflint_table(findings, target_dir.name or str(target_dir)))


# =============================================================================
# Command: devops tf notify-plan
# =============================================================================

_PLAN_ACTION_COUNT = re.compile(r"(?P<count>\d+) to (?P<action>add|change|destroy)\b")


def _plan_counts(text: str) -> tuple[int, int, int]:
    """The adds, changes and destroys of a plan's summary line (#4929).

    Each `N to <action>` segment gives its count, so an import segment and other wording of the
    line change no count. A plan with no such segment reports zero for each."""
    counts = {"add": 0, "change": 0, "destroy": 0}
    for match in _PLAN_ACTION_COUNT.finditer(text):
        counts[match["action"]] = int(match["count"])
    return counts["add"], counts["change"], counts["destroy"]


@app.command("notify-plan")
@dry_run_class("no-external-request")
def tf_notify_plan(
    plan_file: Annotated[
        Path,
        typer.Option(
            "--plan-file",
            help=HELP.tf.plan_input_file,
            exists=True,
            file_okay=True,
            dir_okay=False,
            readable=True,
        ),
    ],
    pr_number: Annotated[
        int | None,
        typer.Option("--pr", help=HELP.tf.pr),
    ] = None,
    json_output: Annotated[
        bool,
        typer.Option("--json", help=HELP.options.json_output),
    ] = False,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
) -> None:
    """Format an OpenTofu plan as a collapsible pull request comment and print it. The command sends no request."""
    resolved_format = resolve_format(output_format, json_output=json_output)
    raw_text = plan_file.read_text(encoding="utf-8")
    adds, changes, destroys = _plan_counts(raw_text)

    comment_body = f"""### 🚀 OpenTofu / Terraform Plan Summary
**Result:** `+{adds} ~{changes} -{destroys}`

<details><summary>Click to expand execution plan details</summary>

```terraform
{raw_text}
```

</details>
"""
    if resolved_format != CONST_OUTPUT_FORMAT_TABLE:
        payload = {
            "pr": pr_number,
            "adds": adds,
            "changes": changes,
            "destroys": destroys,
            "comment": comment_body,
        }
        emit_serialized(payload, resolved_format)
        return

    print_success(
        f"Formatted Terraform plan notification (Adds: {adds}, Changes: {changes}, Destroys: {destroys}):"
    )
    write_stdout(comment_body + "\n")


# =============================================================================
# Command Group: devops tf cost
# =============================================================================

cost_app = new_typer(
    help="Infracost cloud cost estimation and FinOps budget reporting.",
    no_args_is_help=True,
)
app.add_typer(cost_app, name="cost")


@cost_app.command("breakdown")
@dry_run_class("request-plan")
def tf_cost_breakdown(
    directory: Annotated[Path, typer.Argument(help=HELP.tf.target_dir)] = DEFAULT_CURRENT_PATH,
    mock: Annotated[
        bool, typer.Option("--mock", help="Use deterministic mock cost output")
    ] = False,
    max_monthly_cost: Annotated[
        float | None,
        typer.Option("--max-monthly-cost", help="Maximum allowable monthly cost budget threshold"),
    ] = None,
    json_output: Annotated[
        bool, typer.Option("--json", "-j", help=HELP.options.json_output)
    ] = False,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Estimate monthly and hourly cloud infrastructure costs using Infracost."""
    from devops_cli.tf.cost import render_cost_table, run_infracost_breakdown, validate_cost_budget

    resolved_format = resolve_format(output_format, json_output=json_output)
    target = validate_dir(directory)
    if dry_run or is_dry_run():
        requests = plan_tf_cost_breakdown(target)
        if resolved_format != CONST_OUTPUT_FORMAT_TABLE:
            res = TFCostBreakdownResult(
                directory=str(target),
                currency="USD",
                total_hourly_cost=0.0,
                total_monthly_cost=0.0,
                resources=[],
                source="dry-run",
                dry_run=True,
                requests=[r.__dict__ for r in requests],
            )
            emit_serialized(res.model_dump(), resolved_format)
            return
        render_request_plan(f"Plan for Infracost breakdown in {target}", requests)
        return

    result = run_infracost_breakdown(target, offline_mock=mock)
    budget_ok = validate_cost_budget(result, max_monthly_cost)
    if resolved_format != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(result.model_dump(), resolved_format)
    else:
        print(render_cost_table(result))

    if not budget_ok:
        if resolved_format == CONST_OUTPUT_FORMAT_TABLE:
            print_error(
                f"Monthly cost budget exceeded: ${result.total_monthly_cost:.2f} > ${max_monthly_cost:.2f}"
            )
        raise typer.Exit(1)


@cost_app.command("diff")
@dry_run_class("request-plan")
def tf_cost_diff(
    directory: Annotated[Path, typer.Argument(help=HELP.tf.target_dir)] = DEFAULT_CURRENT_PATH,
    compare_to: Annotated[
        str | None,
        typer.Option(
            "--compare-to", "-c", help="Path to baseline Infracost JSON file for comparison"
        ),
    ] = None,
    mock: Annotated[
        bool, typer.Option("--mock", help="Use deterministic mock cost output")
    ] = False,
    max_monthly_cost: Annotated[
        float | None,
        typer.Option("--max-monthly-cost", help="Maximum allowable monthly cost budget threshold"),
    ] = None,
    json_output: Annotated[
        bool, typer.Option("--json", "-j", help=HELP.options.json_output)
    ] = False,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Calculate cost delta between local Terraform code and baseline state using Infracost."""
    from devops_cli.tf.cost import render_cost_table, run_infracost_diff, validate_cost_budget

    resolved_format = resolve_format(output_format, json_output=json_output)
    target = validate_dir(directory)
    if dry_run or is_dry_run():
        requests = plan_tf_cost_diff(target, compare_to=compare_to)
        if resolved_format != CONST_OUTPUT_FORMAT_TABLE:
            res = TFCostBreakdownResult(
                directory=str(target),
                currency="USD",
                total_hourly_cost=0.0,
                total_monthly_cost=0.0,
                past_monthly_cost=0.0,
                diff_monthly_cost=0.0,
                resources=[],
                source="dry-run",
                dry_run=True,
                requests=[r.__dict__ for r in requests],
            )
            emit_serialized(res.model_dump(), resolved_format)
            return
        render_request_plan(f"Plan for Infracost diff in {target}", requests)
        return

    result = run_infracost_diff(target, compare_to=compare_to, offline_mock=mock)
    budget_ok = validate_cost_budget(result, max_monthly_cost)
    if resolved_format != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(result.model_dump(), resolved_format)
    else:
        print(render_cost_table(result, title=f"Cost Diff: {result.directory} ({result.source})"))

    if not budget_ok:
        if resolved_format == CONST_OUTPUT_FORMAT_TABLE:
            print_error(
                f"Monthly cost budget exceeded: ${result.total_monthly_cost:.2f} > ${max_monthly_cost:.2f}"
            )
        raise typer.Exit(1)
