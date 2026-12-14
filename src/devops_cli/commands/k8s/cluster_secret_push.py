"""`devops k8s push-secrets`: write the cluster Secret table from the workstation keyring.

The direction is workstation keyring → cluster, the reverse of `devops k8s sync-secrets`.
`devops k8s deploy-stack` runs the same push (`push_for_stacks`) before its manifests.
`--dry-run` makes no request and prints the requests a push would make; `--plan` reads the
keyring and the cluster to print each key's state, and writes nothing.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Annotated

import typer

import devops_cli.commands.k8s.cluster_runtime as runtime
from devops_cli.commands.k8s.networking import VALID_STACKS
from devops_cli.config.constants import CONST_K8S_ALL_STACKS
from devops_cli.config.os_keyring import SecretStorageError, require_persistent_keyring
from devops_cli.dry_run import dry_run_class, is_dry_run, render_request_plan
from devops_cli.exceptions.k8s import ClusterSecretPushError, ClusterSecretWriteError
from devops_cli.exceptions.validation import ValidationError
from devops_cli.k8s.cluster_secrets import (
    BASE_STACK,
    DETACHED_STACKS,
    ClusterSecret,
    load_cluster_secrets_table,
    secret_names,
    secrets_by_ref,
    secrets_for_stacks,
    table_stacks,
)
from devops_cli.k8s.secret_push import (
    EntryState,
    PushMode,
    PushOptions,
    PushPlan,
    PushResult,
    describe_problems,
    dry_run_push,
    execute_push,
    plan_push,
    preview_restarts,
    secret_line,
)
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import print_error, print_info, print_warning


def _push_stacks(table: tuple[ClusterSecret, ...] | None = None) -> tuple[str, ...]:
    """The stacks `--stack` accepts: the table's, deploy-stack's and `all`."""
    t = table if table is not None else load_cluster_secrets_table()
    return tuple(dict.fromkeys((BASE_STACK, *VALID_STACKS, *DETACHED_STACKS, *table_stacks(t))))


def _select(
    stack: str, only: Sequence[str], table: tuple[ClusterSecret, ...] | None = None
) -> tuple[ClusterSecret, ...]:
    """The rows `--only` names, else the rows of `--stack`; an unknown name exits 2."""
    current_table = table if table is not None else load_cluster_secrets_table()
    if only:
        selected, unknown = secrets_by_ref(only, table=current_table)
        if unknown:
            raise ValidationError(
                MESSAGES.k8s.push_unknown_secret.format(
                    names=", ".join(unknown), known=", ".join(secret_names(current_table))
                ),
                field="--only",
                exit_code=2,
            )
        return selected
    if stack not in _push_stacks(current_table):
        raise ValidationError(
            MESSAGES.k8s.push_unknown_stack.format(
                stack=stack, known=", ".join(_push_stacks(current_table))
            ),
            field="--stack",
            exit_code=2,
        )
    return (
        current_table
        if stack == CONST_K8S_ALL_STACKS
        else secrets_for_stacks([stack], table=current_table)
    )


def _render(plan: PushPlan, options: PushOptions, *, preview: bool) -> None:
    """One line per Secret, then warnings, restart commands and notes. Never a value."""
    for skipped in plan.skipped_namespaces:
        print_warning(
            MESSAGES.k8s.push_namespace_missing.format(
                namespace=skipped.namespace, secret=skipped.ref
            ),
            prefix=False,
            safe=True,
        )
    for secret_plan in plan.secrets:
        print_info(secret_line(secret_plan, preview=preview), prefix=False, safe=True)
        for entry in secret_plan.entries:
            if entry.state in (EntryState.SKIPPED, EntryState.REMOVED):
                print_warning(entry.problem, prefix=False, safe=True)
        for command in secret_plan.restart_commands:
            print_info(
                MESSAGES.k8s.push_restart_command.format(command=command), prefix=False, safe=True
            )
        if secret_plan.secret.change_note and secret_plan.changed():
            print_warning(secret_plan.secret.change_note, prefix=False, safe=True)


def _fail(message: str) -> typer.Exit:
    """Print a push failure; nothing was written."""
    print_error(MESSAGES.k8s.push_failed.format(reason=message), prefix=False, safe=True)
    return typer.Exit(1)


def _fail_while_writing(exc: ClusterSecretWriteError) -> typer.Exit:
    """Print a failure part-way through writing, naming what was already written."""
    print_error(
        MESSAGES.k8s.push_write_failed.format(
            completed="; ".join(exc.completed) or "nothing", reason=str(exc)
        ),
        prefix=False,
        safe=True,
    )
    return typer.Exit(1)


def require_keyring_for_push() -> None:
    """Exit 1 unless the keyring is persistent and unlocked, before anything is read or applied."""
    try:
        require_persistent_keyring()
    except SecretStorageError as exc:
        raise _fail(str(exc)) from exc


def _render_dry_run(result: PushResult) -> None:
    """The requests a push would make, in order, then what the placeholders and order mean."""
    render_request_plan(
        MESSAGES.k8s.push_dry_run_heading,
        result.requests,
        (MESSAGES.k8s.push_dry_run_writes, MESSAGES.dry_run.placeholders_note),
    )


def run_push(
    selected: Sequence[ClusterSecret], options: PushOptions, *, mode: PushMode
) -> PushResult:
    """Push, plan (`--plan`: reads only) or dry-run (no request at all), and return the result.

    A planning failure exits 1 before any write; a failure while writing exits 1 naming what
    was already written.
    """
    if mode is PushMode.DRY_RUN:
        result = dry_run_push(selected, options)
        _render_dry_run(result)
        return result
    plan_only = mode is PushMode.PLAN
    try:
        plan = plan_push(selected, options)
        if plan_only:
            preview_restarts(plan, options)
    except (SecretStorageError, ClusterSecretPushError) as exc:
        raise _fail(str(exc)) from exc
    if plan_only:
        context = f" (context {options.context})" if options.context else ""
        print_info(
            MESSAGES.k8s.push_plan_read.format(
                sources=MESSAGES.k8s.push_plan_sources, context=context
            ),
            prefix=False,
            safe=True,
        )
        _render(plan, options, preview=True)
    if plan.problems():
        problems = describe_problems(plan)
        raise _fail(problems) from ClusterSecretPushError(problems)
    if plan_only:
        return PushResult(mode, plan)
    try:
        execute_push(plan, options)
    except ClusterSecretWriteError as exc:
        raise _fail_while_writing(exc) from exc
    _render(plan, options, preview=False)
    return PushResult(mode, plan)


def push_for_stacks(
    stacks: Sequence[str], context: str | None, table: tuple[ClusterSecret, ...]
) -> None:
    """deploy-stack's push: the rows of its stacks in `table`, with `--stack` semantics, no
    rotation, restarts on and no wait for the rollouts.

    The push comes before the Helm and manifest steps of the run, so a wait there would stop the
    run before the step that can repair an unhealthy workload (#9210)."""
    run_push(
        secrets_for_stacks(stacks, table=table),
        PushOptions(context=context, wait=False),
        mode=PushMode.PUSH,
    )


@dry_run_class("request-plan")
def push_secrets(
    stack: Annotated[
        str, typer.Option("--stack", "-s", help=HELP.k8s.push_stack)
    ] = CONST_K8S_ALL_STACKS,
    only: Annotated[
        list[str] | None, typer.Option("--only", help=HELP.k8s.push_only, metavar="NS/NAME")
    ] = None,
    rotate: Annotated[bool, typer.Option("--rotate", help=HELP.k8s.push_rotate)] = False,
    restart: Annotated[
        bool, typer.Option("--restart/--no-restart", help=HELP.k8s.push_restart)
    ] = True,
    context: Annotated[
        str | None, typer.Option("--context", "-c", help=HELP.options.context)
    ] = None,
    plan: Annotated[bool, typer.Option("--plan", help=HELP.k8s.push_plan)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.k8s.push_dry_run)] = False,
    k8s_dir: Annotated[Path | None, typer.Option("--k8s-dir", help=HELP.k8s.k8s_dir)] = None,
) -> None:
    """Write the cluster's Secrets from the OS keyring: workstation keyring → cluster.

    The reverse of `sync-secrets`. Values never reach argv, a file, an annotation or the output.
    `--dry-run` makes no request, and wins over `--plan`, which reads but writes nothing.
    """
    effective_context = runtime.resolve_effective_context(context)
    if effective_context:
        runtime._validate_kubeconfig_context_name(effective_context, "context")
    table = load_cluster_secrets_table(k8s_dir=k8s_dir)
    selected = _select(stack, only or [], table=table)
    options = PushOptions(
        context=effective_context,
        rotate=rotate,
        restart=restart,
        strict_namespaces=bool(only),
    )
    if dry_run or is_dry_run():
        mode = PushMode.DRY_RUN
    else:
        mode = PushMode.PLAN if plan else PushMode.PUSH
    run_push(selected, options, mode=mode)
