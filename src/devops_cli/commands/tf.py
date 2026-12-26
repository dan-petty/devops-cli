"""OpenTofu and Terraform Infrastructure-as-Code subcommands."""

from __future__ import annotations

import json
import os
import subprocess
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
from devops_cli.core.repo import find_repo_root, related_checkouts
from devops_cli.core.validation import validate_dir
from devops_cli.dry_run import is_dry_run
from devops_cli.dry_run.decorator import dry_run_class
from devops_cli.dry_run.requests import render_request_plan
from devops_cli.exceptions.tools import DependencyError, SubprocessError
from devops_cli.exceptions.validation import ValidationError
from devops_cli.lang import ERRORS, HELP, MESSAGES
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
    write_stderr,
    write_stdout,
)
from devops_cli.output.models import TableColumn
from devops_cli.output.serialization import SerializationFormat, emit_serialized, resolve_format
from devops_cli.tf.env import tf_child_env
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

# The limit of a `tofu` child that a person answers: one week, in effect none. It counts from the
# start of the child, so a slow answer uses up its time, and the stop at a limit cuts off an apply
# that has begun. The person ends the run with Ctrl+C. One module reads it, so it stays here.
_ANSWERED_RUN_TIMEOUT_SECONDS: Final = 7 * 24 * 3600.0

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


def _person_can_answer() -> bool:
    """Whether a person sits at the terminal that a child inherits: descriptor 0, not `sys.stdin`.
    An agent tool can run a command in a pseudo terminal. It keeps the captured output, where
    secrets are masked, and it does not wait for an answer that nobody gives."""
    from devops_cli.core.caller import is_agent_caller

    return os.isatty(0) and not is_agent_caller()


def _run_tofu(
    cmd: Sequence[str],
    target: Path,
    env: dict[str, str] | None = None,
    *,
    show: bool = True,
    asks: bool = False,
) -> subprocess.CompletedProcess[str]:
    """Run one OpenTofu command in `target`. A child that exits non-zero stops the command with
    its error lines and its exit code (#9323). `check=True` keeps the error flag and the masked
    error sample on the span of the failed child. A child that exits 0 has its output shown, as
    `tofu` shows it, unless the caller sets `show=False` to read the output itself (#9327).

    A child that `asks` for an approval gets the terminal of a person, who sees the plan and the
    question before the answer. Its output is then on the terminal as `tofu` writes it, not masked
    and not in the error. With no person at a terminal it reads an empty input: OpenTofu then stops
    and does not wait.

    A child that writes the state gets one interrupt at a stop, and time to save the state
    (`tf_interrupt_grace`). Its captured output is then shown: it says which resources are done."""
    from devops_cli.core.process import stopped_child_stderr, stopped_child_stdout
    from devops_cli.core.signal_hold import SignalHold
    from devops_cli.tf.access import tf_interrupt_grace
    from devops_cli.tf.analysis import tofu_failure

    on_terminal = asks and _person_can_answer()
    grace = tf_interrupt_grace(cmd[1:])
    # The terminal sends Ctrl+C to `tofu` too. The hold keeps the runner from stopping the child as
    # well: OpenTofu takes a second signal as the order to give up, and loses a resource in flight.
    hold = SignalHold.start() if on_terminal else SignalHold()
    try:
        result = run_subprocess(
            list(cmd),
            input="" if asks and not on_terminal else None,
            cwd=target,
            env=env,
            capture_output=not on_terminal,
            check=True,
            timeout=_ANSWERED_RUN_TIMEOUT_SECONDS
            if on_terminal
            else DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
            interrupt_grace=grace,
        )
        if show:
            write_stdout(result.stdout or "")
            write_stderr(result.stderr or "")
        return result
    except subprocess.CalledProcessError as exc:
        # The error holds stderr, else stdout. With both, the stdout is shown here, so a warning
        # on stderr does not hide the plan of a child that exits 2 (#9378).
        if show and exc.stderr and exc.stdout:
            write_stdout(exc.stdout)
        stderr = ERRORS.tf.child_wrote_to_terminal if on_terminal else exc.stderr
        failed = subprocess.CompletedProcess(exc.cmd, exc.returncode, exc.stdout, stderr)
        raise tofu_failure(failed, cmd) from exc
    except FileNotFoundError as exc:
        raise DependencyError(Path(cmd[0]).name) from exc
    except (KeyboardInterrupt, subprocess.TimeoutExpired) as stopped:
        if grace is not None:
            write_stdout(str(stopped_child_stdout(stopped) or ""))
            write_stderr(str(stopped_child_stderr(stopped) or ""))
        raise
    finally:
        hold.release()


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
    _run_tofu(cmd, target, tf_child_env(target))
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
    from devops_cli.tf.access import tf_guard_action

    child_env = _prepare_tf_stack_run(target, action=tf_guard_action("plan", ctx.args), dry_run=dry)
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
    _run_tofu(cmd, target, tf_child_env(target, extra=child_env))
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
    from devops_cli.tf.access import tf_guard_action

    _prepare_tf_stack_run(target, action=tf_guard_action("apply", ctx.args), dry_run=dry)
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
    asks = not auto_approve and plan_file is None
    _run_tofu(cmd, target, tf_child_env(target), asks=asks)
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
    from devops_cli.tf.access import tf_guard_action

    _prepare_tf_stack_run(target, action=tf_guard_action("destroy", ctx.args), dry_run=dry)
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
    _run_tofu(cmd, target, tf_child_env(target), asks=not auto_approve)
    print_success(MESSAGES.tf.destroy_success)


# =============================================================================
# Command: devops tf output
# =============================================================================


def _parse_agent_output_args(
    extra_args: Sequence[str], *, raw: bool, is_json: bool
) -> tuple[bool, bool, str | None, list[str]]:
    """Split `devops tf output` trailing args into `(want_raw, want_json, name, safe_flags)`."""
    safe_flags: list[str] = []
    output_name: str | None = None
    want_raw = raw
    want_json = is_json
    for token in extra_args:
        if token.startswith("-"):
            flag = token.lstrip("-").partition("=")[0]
            if flag == "raw":
                want_raw = True
            elif flag == "json":
                want_json = True
            else:
                safe_flags.append(token)
        elif output_name is None:
            output_name = token
        else:
            safe_flags.append(token)
    return want_raw, want_json, output_name, safe_flags


def _run_agent_tf_output(
    *,
    target: Path,
    binary: str,
    cmd: Sequence[str],
    resolved_format: str,
    is_json: bool,
    raw: bool,
    extra_args: Sequence[str],
) -> None:
    """Run `devops tf output` for an agent caller with sensitive redaction and `-raw` refusal."""
    from collections.abc import Mapping

    from devops_cli.tf.access import refuse_agent_sensitive_read
    from devops_cli.tf.output import (
        format_redacted_table,
        is_sensitive_output,
        redact_sensitive_outputs,
    )

    want_raw, want_json, output_name, safe_flags = _parse_agent_output_args(
        extra_args, raw=raw, is_json=is_json
    )
    inspect_cmd = build_tf_output_cmd(
        binary=binary, json_mode=True, raw=False, extra_args=safe_flags
    )
    result = _run_tofu(inspect_cmd, target, tf_child_env(target), show=False)
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        payload = result.stdout
    if want_raw:
        if is_sensitive_output(payload, output_name):
            refuse_agent_sensitive_read("devops tf output -raw on a sensitive output")
        if output_name is not None and isinstance(payload, Mapping) and output_name in payload:
            entry = payload[output_name]
            value = entry["value"] if isinstance(entry, Mapping) and "value" in entry else entry
            write_stdout(f"{value}\n")
            return
        raw_result = _run_tofu(cmd, target, tf_child_env(target), show=False)
        write_stdout(raw_result.stdout)
        return
    redacted = redact_sensitive_outputs(payload)
    if want_json:
        out_data = (
            redacted[output_name]["value"]
            if (
                output_name is not None
                and isinstance(redacted, Mapping)
                and output_name in redacted
                and isinstance(redacted[output_name], Mapping)
                and "value" in redacted[output_name]
            )
            else redacted
        )
        emit_serialized(out_data, resolved_format if is_json else SerializationFormat.JSON)
        return
    write_stdout(format_redacted_table(redacted, name=output_name))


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
    dry = dry_run or is_dry_run()
    from devops_cli.core.caller import is_agent_caller
    from devops_cli.tf.access import tf_guard_action

    _prepare_tf_stack_run(target, action=tf_guard_action("output", ctx.args), dry_run=dry)
    binary = "tofu" if dry else _resolve_tf_binary(dry_run)
    resolved_format = resolve_format(output_format, json_output=json_output)
    is_json = resolved_format != CONST_OUTPUT_FORMAT_TABLE
    cmd = build_tf_output_cmd(binary=binary, json_mode=is_json, raw=raw, extra_args=ctx.args)

    if dry:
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

    if is_agent_caller():
        _run_agent_tf_output(
            target=target,
            binary=binary,
            cmd=cmd,
            resolved_format=resolved_format,
            is_json=is_json,
            raw=raw,
            extra_args=ctx.args,
        )
        return

    result = _run_tofu(cmd, target, tf_child_env(target), show=False)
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
    _run_tofu(cmd, target)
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
    _run_tofu(cmd, target)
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
    from devops_cli.tf.access import tf_guard_action

    target = validate_dir(directory)
    dry = dry_run or is_dry_run()
    _prepare_tf_stack_run(target, action=tf_guard_action(verb, extra_args), dry_run=dry)
    binary = "tofu" if dry else _resolve_tf_binary(dry_run)
    if dry:
        render_request_plan(
            f"Plan for OpenTofu {verb} in {target}",
            plan_tf_passthrough(verb, target, extra_args=extra_args, binary=binary),
        )
        return
    cmd = build_tf_passthrough_cmd(verb, extra_args=extra_args, binary=binary)
    _run_tofu(cmd, target, tf_child_env(target))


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


def _graph_rows(graph: dict[str, list[str]]) -> list[list[str]]:
    """Render each resource address with its dependency addresses."""
    return [
        [address, ", ".join(dependencies) or "—"] for address, dependencies in sorted(graph.items())
    ]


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
    """Inspect the OpenTofu resource dependency graph and plan-JSON blast radius."""
    from devops_cli.tf.analysis import (
        compute_blast_radius,
        is_directory_initialized,
        read_dot_graph,
        read_plan_graph,
    )

    resolved_format = resolve_format(output_format, json_output=json_output)
    target = validate_dir(directory)

    if not is_directory_initialized(target):
        if resource:
            print_error(
                MESSAGES.tf.graph_unknown_address.format(address=resource, directory=target.name),
                prefix=False,
            )
            raise typer.Exit(1)
        if resolved_format != CONST_OUTPUT_FORMAT_TABLE:
            emit_serialized({"graph": {}, "directory": str(target)}, resolved_format)
            return
        print_warning(MESSAGES.tf.state_unavailable)
        return

    binary = _resolve_tf_binary()
    if resource:
        graph = read_plan_graph(target, binary=binary, env=tf_child_env(target))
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
            columns=[
                TableColumn(header="Impacted Address", style="accent", overflow="fold"),
                "Relationship",
            ],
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

    graph = read_dot_graph(target, binary=binary, env=tf_child_env(target))
    if resolved_format != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized({"graph": graph, "directory": str(target)}, resolved_format)
        return

    if not graph:
        print_info(MESSAGES.tf.graph_no_resources.format(directory=target.name), prefix=False)
        return

    print_table(
        title=MESSAGES.tf.table_title_graph.format(directory=target.name),
        columns=[
            TableColumn(header="Address", style="accent", overflow="fold"),
            TableColumn(header="Depends On", overflow="fold"),
        ],
        rows=_graph_rows(graph),
    )
    print_info(
        MESSAGES.tf.graph_summary.format(
            resources=len(graph),
            edges=sum(len(deps) for deps in graph.values()),
        )
    )


# =============================================================================
# Command: devops tf drift
# =============================================================================


def _drift_rows(report: Any) -> list[list[str]]:
    """One row for each `resource_drift` entry: its address, the names of its changed attributes
    (never their values) and whether it counts as drift."""
    counted = [
        [address, ", ".join(report.changed_attributes.get(address, [])) or "-", "drift"]
        for address in report.drifted
    ]
    ignored = [[item.address, ", ".join(item.attributes), "ignored"] for item in report.ignored]
    return counted + ignored


def _emit_state_unavailable(target: Path, resolved_format: str) -> None:
    """Surface state unavailable warning or serialized empty report."""
    from devops_cli.tf.analysis import detect_drift

    report = detect_drift(None, directory=str(target))
    if resolved_format != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(report.model_dump(), resolved_format)
        return
    print_warning(MESSAGES.tf.state_unavailable)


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


def _emit_drift_error(
    target: Path, resolved_format: str, *, plan_error: str = "", state_error: str = ""
) -> None:
    """Emit a failed state read or a failed plan in serialized or table mode. A report with a
    state error has `state_present` false."""
    from devops_cli.models.tf import IaCDriftReport

    if resolved_format != CONST_OUTPUT_FORMAT_TABLE:
        error_report = IaCDriftReport(
            directory=str(target),
            state_present=not state_error,
            plan_error=plan_error,
            state_error=state_error,
        )
        emit_serialized(error_report.model_dump(), resolved_format)
        return
    print_error(state_error or plan_error, prefix=False)


def _emit_table_drift_report(target: Path, report: Any, plan_result: Any, exit_code: int) -> None:
    """Print drift table/status and saved-plan check errors for table format."""
    rows = _drift_rows(report)
    if rows:
        print_table(
            title=MESSAGES.tf.table_title_drift.format(directory=target.name),
            columns=[
                TableColumn(header="Address", style="accent", overflow="fold"),
                "Changed Attributes",
                "Result",
            ],
            rows=rows,
        )
        print_info(
            MESSAGES.tf.drift_summary.format(
                drifted=len(report.drifted),
                ignored=len(report.ignored),
                synced=len(report.in_sync),
            )
        )
        for reason in dict.fromkeys(item.reason for item in report.ignored):
            print_info(MESSAGES.tf.drift_ignored.format(reason=reason), prefix=False)
    if report.output_changes:
        print_warning(
            MESSAGES.tf.drift_plan_changes.format(outputs=", ".join(report.output_changes)),
            prefix=False,
        )
    if exit_code == 0 and not rows:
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
    """Detect live drift with a refresh-only plan. Ignore etag and vulnerability_alerts drift.

    The command reads the OpenTofu state and runs `tofu plan -refresh-only`. The report names the
    changed top-level attributes of each resource_drift entry, never their values. An entry of the
    provider integrations/github is no drift when each changed attribute can change alone. The
    computed `etag` of any resource type differs with each token
    (integrations/terraform-provider-github#3694). The deprecated copy `vulnerability_alerts` of
    `github_repository` stays stale until the next apply, because
    `github_repository_vulnerability_alerts` holds the setting (#9821). The report lists such an
    entry as ignored, with its reason. The drift check of `devops tf converge` uses the same rule.

    Exit codes:
        0: No drift detected and all checks passed.
        1: No state read, state read error, plan error, failed check, or unknown check result.
        2: Drift detected: a counted resource_drift entry or an output change. The exit code 2 of
           tofu plan alone is no drift.
    """
    from devops_cli.tf.access import record_drift
    from devops_cli.tf.analysis import (
        detect_drift,
        drift_exit_code,
        is_directory_initialized,
        read_plan_drift,
        read_state,
    )

    resolved_format = resolve_format(output_format, json_output=json_output)
    target = validate_dir(directory)

    if not is_directory_initialized(target):
        # No state means no drift check, so exit 0 would report no drift (#9738).
        _emit_state_unavailable(target, resolved_format)
        raise typer.Exit(1)

    binary = _resolve_tf_binary()
    extra_env = _prepare_tf_stack_run(target, action="plan", dry_run=False)
    child_env = tf_child_env(target, extra=extra_env)
    try:
        state = read_state(target, binary=binary, env=child_env)
    except SubprocessError as exc:
        # Exit 1, not the exit code of `tofu show`: its 2 is not the drift exit code 2.
        _emit_drift_error(target, resolved_format, state_error=exc.message)
        raise typer.Exit(1) from exc
    if state is None:
        _emit_state_unavailable(target, resolved_format)
        raise typer.Exit(1)

    plan_result = read_plan_drift(target, binary=binary, env=child_env)
    if plan_result.plan_error or plan_result.plan_returncode not in (0, 2):
        _emit_drift_error(target, resolved_format, plan_error=plan_result.plan_error)
        raise typer.Exit(1)

    report = detect_drift(
        state,
        directory=str(target),
        drifted_addresses=plan_result.drifted,
        changed=plan_result.changed_attributes,
        ignored=plan_result.ignored,
        output_changes=plan_result.output_changes,
        failed_checks=plan_result.failed_checks,
        unknown_checks=plan_result.unknown_checks,
    )
    exit_code = drift_exit_code(plan_result)
    if exit_code != 1:
        record_drift(target, len(report.drifted) + len(report.output_changes))

    if resolved_format != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(report.model_dump(), resolved_format)
    else:
        _emit_table_drift_report(target, report, plan_result, exit_code)

    if exit_code:
        raise typer.Exit(exit_code)


@app.command("drift-stacks", help=HELP.tf.drift_stacks)
@dry_run_class("no-external-request")
def tf_drift_stacks(
    json_output: Annotated[bool, typer.Option("--json", help=HELP.options.json_output)] = False,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
) -> None:
    """Print the stacks that the GitHub settings drift run plans; exit 1 when there is none."""
    from devops_cli.tf.access import drift_stacks

    resolved_format = resolve_format(output_format, json_output=json_output)
    stacks = drift_stacks()
    if resolved_format != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(stacks, resolved_format)
        return
    print_table(
        title=MESSAGES.tf.table_title_drift_stacks,
        columns=[("Repository", "accent"), "Path"],
        rows=[[stack["repo"], stack["path"]] for stack in stacks],
    )


# =============================================================================
# Command: devops tf converge
# =============================================================================


@app.command("converge")
@dry_run_class("request-plan")
def tf_converge(
    directory: Annotated[Path, typer.Argument(help=HELP.tf.converge_root)],
    plan_file: Annotated[
        Path | None, typer.Option("--plan-file", help=HELP.tf.converge_plan_file)
    ] = None,
    reviewed_sha256: Annotated[
        str | None, typer.Option("--reviewed-sha256", help=HELP.tf.converge_reviewed_sha256)
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Converge an allowed GitHub settings root: move the rules, plan, check, apply, check drift.

    Runs on configured allowed roots (`tf.converge_roots`, defaulting to tf/github/dan-petty and
    tf/github/dan-petty-private in dan-petty/homelab) from a clean checkout of main at
    origin/main (ADR 0046, ADR 0063). For roots requiring saved-plan review, a first run writes a
    saved plan outside the checkout and stops, and a second run applies that saved plan only when
    --reviewed-sha256 matches the reviewed file. Around the apply, a ruleset snapshot saves each
    ruleset that the plan updates and then stops when a field changed that the plan did not
    change. A dry run checks the checkout and prints the requests of a run, and makes none of
    them.
    """
    from devops_cli.tf.converge import (
        converge,
        plan_converge,
        preflight_local,
        verify_reviewed_plan,
    )

    target = validate_dir(directory)
    if dry_run or is_dry_run():
        context = preflight_local(target, fetch=False)
        verified_plan, _ = verify_reviewed_plan(
            context, plan_file, reviewed_sha256, check_file=False
        )
        render_request_plan(
            f"Plan for converging {target}",
            plan_converge(context, plan_file=verified_plan),
            notes=[MESSAGES.tf.converge_dry_run_note],
        )
        return
    converge(target, plan_file=plan_file, reviewed_sha256=reviewed_sha256)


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
    """Stop a deploy that would start from empty local state while another checkout holds it.

    The provider configurations keep their state in an untracked `terraform.tfstate` beside
    them, and `git worktree add` copies no untracked file, so a worktree's provider directory
    lacks the main checkout's state and `apply` there plans to create every resource again.
    The same is true the other way, and between two worktrees. The workspace around a `repos/`
    clone counts too: a deploy in the clone ran there before. When one of these holds local
    resource state and this directory does not, an auto-approved deploy stops and any other asks
    first; a dry run only warns. A state file of zero bytes counts in another checkout, where a
    first deploy can run at this moment, but not in this one. A remote backend's cached
    configuration is not local state, so it stops no deploy elsewhere, and a backend configured
    only here does not lift the stop.
    """
    from devops_cli.tf.analysis import holds_local_resource_state

    if holds_local_resource_state(cloud_dir, count_empty=False):
        return
    others = (_get_cloud_dir(provider, root) for root in related_checkouts(repo_root))
    checkout_dir = next(filter(holds_local_resource_state, others), None)
    if checkout_dir is None:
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
    repo_root = find_repo_root(Path.cwd())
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
    _run_tofu(init_cmd, cloud_dir)

    # Step 2: Apply
    _run_tofu(apply_cmd, cloud_dir, asks=not auto_approve)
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
