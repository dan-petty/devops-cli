"""Kubernetes RBAC auditing, manifest security linting, Polaris cluster auditing, Pluto deprecation checks, Kubeconform schema validation, and admission policy enforcement."""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path
from typing import Annotated

import typer
from pydantic import BaseModel, ValidationError

import devops_cli.commands.k8s.cluster_runtime as runtime
from devops_cli.config.commands import BIN_KUBECTL
from devops_cli.config.constants import (
    CONST_KUBE_LINTER_CONFIG_FILE,
    CONST_KUBECONFORM_DEFAULT_SCHEMA_LOCATION,
    CONST_OUTPUT_FORMAT_TABLE,
    CONST_POLARIS_CONFIG_FILE,
)
from devops_cli.config.defaults import (
    DEFAULT_CURRENT_PATH,
    DEFAULT_KUBECONFORM_VERSION,
)
from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.k8s.rbac import RbacBindingList, RbacRoleList, audit_rbac
from devops_cli.lang import ERRORS, HELP, MESSAGES
from devops_cli.output import (
    TableColumn,
    TablePayload,
    escape_text,
    format_k8s_lint_table,
    format_k8s_policy_table,
    format_k8s_rbac_table,
    format_k8s_schema_table,
    print,
    print_error,
    print_info,
    print_muted,
    print_success,
)
from devops_cli.output.serialization import SerializationFormat, emit_serialized, resolve_format


def _read_rbac[ListT: BaseModel](
    resources: str, namespace: str | None, as_list: type[ListT]
) -> ListT:
    """Read RBAC objects with a read-only `kubectl get`; exit 1 when they cannot be read."""
    scope = ["-n", namespace] if namespace else ["--all-namespaces"]
    cmd = [BIN_KUBECTL, "get", resources, "-o", "json", *scope]
    try:
        proc = runtime._run_cmd(cmd, check=False, capture=True)
        if proc.returncode == 0:
            return as_list.model_validate_json(proc.stdout)
        error = (proc.stderr or proc.stdout or f"exit code {proc.returncode}").strip()
    except (OSError, subprocess.SubprocessError, ValidationError) as exc:
        error = str(exc)
    print_error(
        ERRORS.k8s.resource_lookup_failed.format(resource=resources, exc=error[:256]), safe=True
    )
    raise typer.Exit(1)


@dry_run_class("request-plan")
def rbac_audit(
    namespace: Annotated[
        str | None, typer.Option("--namespace", "-n", help=HELP.k8s.rbac_namespace)
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Audit RBAC RoleBindings and ServiceAccounts for overprivileged access."""
    if namespace:
        runtime._validate_k8s_identifier(namespace, "namespace", namespace=True)

    if dry_run or is_dry_run():
        from devops_cli.dry_run.requests import render_request_plan
        from devops_cli.k8s.cluster_plans import plan_k8s_rbac_audit

        requests = plan_k8s_rbac_audit(namespace=namespace)
        render_request_plan("devops k8s rbac-audit", requests)
        return

    bindings = _read_rbac("clusterrolebindings,rolebindings", namespace, RbacBindingList).items
    roles = _read_rbac("clusterroles,roles", namespace, RbacRoleList).items
    violations = audit_rbac(bindings, roles)
    if not violations:
        print_success(MESSAGES.k8s.rbac_audit_passed.format(bindings=len(bindings)))
        return

    rows = [
        [
            escape_text(v.namespace or MESSAGES.k8s.rbac_cluster_scope),
            escape_text(v.binding),
            escape_text(v.role),
            escape_text(v.subject),
            f"[status.error]FAIL[/status.error] {escape_text(v.reason)}",
        ]
        for v in violations
    ]
    print(format_k8s_rbac_table(rows))
    print_error(
        MESSAGES.k8s.rbac_audit_failed.format(violations=len(violations), bindings=len(bindings))
    )
    raise typer.Exit(1)


@dry_run_class("no-external-request")
def k8s_lint(
    target: Annotated[
        Path | None,
        typer.Argument(help=HELP.k8s.lint_target, show_default=False),
    ] = None,
    k8s_dir: Annotated[Path | None, typer.Option("--k8s-dir", help=HELP.k8s.k8s_dir)] = None,
    charts: Annotated[bool, typer.Option("--charts/--no-charts", help=HELP.k8s.lint_charts)] = True,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Lint Kubernetes manifests with kube-linter. With no TARGET, render each path and Helm chart
    source of the Argo CD Applications of the environment tree as Argo CD renders it, and lint the
    builds in one run with the .kube-linter.yaml of the repository that holds the tree. In a
    chart render and in a Kustomize build of a path source, a namespaced object that names no
    namespace takes the destination namespace of its Application. A path folder with no
    kustomization gets it from the set-namespace function of the KRM function catalog, which runs
    as a container with docker or podman. The function cannot read the scope of a custom kind, so
    the lint reads spec.scope of each CRD in the folder: a custom resource of a Namespaced kind
    gets the namespace, and one of a Cluster kind, or of a kind with no CRD in the folder, stays
    without one. A git source of another public
    repository is fetched at its revision. With --no-charts, render no chart source and name each
    one that was not linted. With TARGET, lint it with the
    .kube-linter.yaml of the repository that holds it. Exits 1 on a finding, when a chart source
    renders no object, when kube-linter did not run, and when it found no Kubernetes object. The
    kube-linter hook of pre-commit lints k8s/devops."""
    from devops_cli.dry_run.state import set_dry_run
    from devops_cli.exceptions.k8s import KubernetesError
    from devops_cli.k8s.environment import find_repository, resolve_environment

    set_dry_run(dry_run)
    if target is not None:
        target_abs = target.resolve() if target.exists() else target
        if not is_dry_run():
            print_info(
                f"[muted]Executing Kube-linter manifest audit on '{target_abs}'...[/muted]",
                prefix=False,
            )
        repo = find_repository(target_abs.resolve())
        config = repo / CONST_KUBE_LINTER_CONFIG_FILE if repo is not None else None
        _kube_lint(
            target_abs,
            target_abs.name or str(target_abs),
            config=config if config is not None and config.is_file() else None,
        )
        return

    env = resolve_environment(k8s_dir)
    env.require_applications()
    if is_dry_run():
        return
    from devops_cli.k8s.image_pins import chart_sources, write_application_renders

    config = env.repo / CONST_KUBE_LINTER_CONFIG_FILE
    with tempfile.TemporaryDirectory(prefix="devops-k8s-lint-") as workdir:
        try:
            renders = write_application_renders(env, Path(workdir), charts=charts)
        except KubernetesError as exc:
            print_error(exc.message, safe=True)
            raise typer.Exit(1) from exc
        print_info(
            MESSAGES.k8s.kube_linter_tree.format(
                count=sum(1 for _ in renders.iterdir()), root=env.root
            ),
            prefix=False,
        )
        if not charts and (left_out := chart_sources(env)):
            print_info(
                MESSAGES.k8s.kube_linter_charts_left_out.format(
                    count=len(left_out), names=", ".join(left_out)
                ),
                prefix=False,
                safe=True,
            )
        _kube_lint(renders, str(env.root), config=config if config.is_file() else None)


def _kube_lint(target: Path, name: str, *, config: Path | None = None) -> None:
    """Lint `target` with kube-linter and report as `name`: exit 1 on a finding, when kube-linter
    did not run, and when `target` holds no Kubernetes object. `config` names the config file
    that kube-linter reads."""
    from devops_cli.security.kubelinter import run_kubelinter_scan

    findings = run_kubelinter_scan(target=target, config=config, require_objects=True)

    if is_dry_run():
        return

    if findings.status != "ran":
        print_error(
            MESSAGES.k8s.kube_linter_not_run.format(status=findings.status, reason=findings.reason),
            safe=True,
        )
        raise typer.Exit(1)

    if not findings:
        print_success(MESSAGES.k8s.kube_linter_passed)
        return

    print(format_k8s_lint_table(findings, name))
    raise typer.Exit(1)


def _polaris_config(k8s_dir: Path | None) -> Path | None:
    """The Polaris config of the repository that holds the environment tree, or None with no
    environment tree or no such file. Without a file, Polaris runs its default checks."""
    from devops_cli.k8s.environment import find_environment

    env = find_environment(k8s_dir)
    if env is None:
        return None
    config = env.repo / CONST_POLARIS_CONFIG_FILE
    return config if config.is_file() else None


@dry_run_class("request-plan")
def k8s_audit(
    k8s_dir: Annotated[Path | None, typer.Option("--k8s-dir", help=HELP.k8s.k8s_dir)] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Audit the resources of the current cluster for best practices with Fairwinds Polaris, with
    its default checks. A .polaris.yaml at the root of the repository that holds the environment
    tree changes them: the audit names the file that it reads. The tree comes from --k8s-dir, else
    from the project profile of the current repository or of an infra repo."""
    config = _polaris_config(k8s_dir)
    if dry_run or is_dry_run():
        from devops_cli.dry_run.requests import render_request_plan
        from devops_cli.k8s.cluster_plans import plan_k8s_audit

        requests = plan_k8s_audit(config=config)
        render_request_plan("devops k8s audit", requests)
        return

    from devops_cli.security.polaris import run_polaris_scan

    print_info(MESSAGES.k8s.polaris_executing, prefix=False)
    if config is not None:
        print_info(MESSAGES.k8s.polaris_config.format(path=config), prefix=False, safe=True)
    findings = run_polaris_scan(config=config)

    if findings.status != "ran":
        print_error(
            MESSAGES.k8s.polaris_not_run.format(status=findings.status, reason=findings.reason),
            safe=True,
        )
        raise typer.Exit(1)

    if not findings:
        print_success(MESSAGES.k8s.polaris_passed)
        return

    columns: list[TableColumn | str | tuple[str, str | int]] = [
        TableColumn(header="Severity", style="bold"),
        TableColumn(header="Cluster Resource"),
        TableColumn(header="Finding Title"),
        TableColumn(header="Remediation"),
    ]
    sev_colors = {"HIGH": "red", "MEDIUM": "yellow", "LOW": "cyan", "INFO": "dim"}
    rows: list[list[str]] = []
    for finding in findings:
        style = sev_colors.get(finding.severity.upper(), "status.info")
        rows.append(
            [
                f"[{style}]{finding.severity}[/{style}]",
                escape_text(finding.location),
                escape_text(finding.title),
                escape_text(finding.fix or "-"),
            ]
        )

    print(TablePayload(title="Polaris Cluster Audit", columns=columns, rows=rows))


@dry_run_class("request-plan")
def k8s_check_deprecated(
    target: Annotated[
        Path | None,
        typer.Argument(help=HELP.k8s.pluto_target, show_default=False),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Scan manifests for deprecated/removed K8s API versions using Fairwinds Pluto. Exits 1 on a
    finding, when Pluto did not run, and when it found no Kubernetes object."""
    from devops_cli.k8s.environment import resolve_environment

    if target is None:
        env = resolve_environment()
        env.require_applications()
        target = env.root
    if dry_run or is_dry_run():
        from devops_cli.dry_run.requests import render_request_plan
        from devops_cli.k8s.manifest_plans import plan_k8s_check_deprecated

        requests = plan_k8s_check_deprecated(target)
        render_request_plan("devops k8s check-deprecated", requests)
        return

    from devops_cli.security.pluto import run_pluto_scan

    target_abs = target.resolve() if target.exists() else target
    print_info(
        f"[muted]Checking for deprecated Kubernetes APIs in '{target_abs}'...[/muted]", prefix=False
    )

    findings = run_pluto_scan(target=target_abs, require_objects=True)

    if findings.status != "ran":
        print_error(
            MESSAGES.k8s.pluto_not_run.format(status=findings.status, reason=findings.reason),
            safe=True,
        )
        raise typer.Exit(1)

    if not findings:
        print_success(MESSAGES.k8s.pluto_passed)
        return

    columns: list[TableColumn | str | tuple[str, str | int]] = [
        TableColumn(header="Severity", style="status.error"),
        TableColumn(header="Resource Location"),
        TableColumn(header="Deprecation Warning"),
        TableColumn(header="Migration Target"),
    ]
    rows = [
        [finding.severity, finding.location, finding.title, finding.fix or "-"]
        for finding in findings
    ]
    print(
        TablePayload(
            title=f"Pluto Deprecated K8s API Report: {target_abs.name or target_abs}",
            columns=columns,
            rows=rows,
        )
    )
    raise typer.Exit(1)


def _schema_locations(values: list[str] | None) -> tuple[str, ...]:
    """The given schema locations, each local path absolute from the directory of the caller.

    kubeconform starts in the folder of the manifests, so it would look for a relative path there.
    `absolute` keeps a path template and a symlink as the person wrote them."""
    return tuple(
        value
        if value == CONST_KUBECONFORM_DEFAULT_SCHEMA_LOCATION or value.startswith("http")
        else str(Path(value).absolute())
        for value in values or ()
    )


@dry_run_class("request-plan")
def k8s_validate(
    manifest_path: Annotated[
        Path,
        typer.Argument(help=HELP.k8s.manifest_path),
    ] = DEFAULT_CURRENT_PATH,
    k8s_version: Annotated[
        str,
        typer.Option("--kubernetes-version", "-v", help=HELP.k8s.k8s_version),
    ] = DEFAULT_KUBECONFORM_VERSION,
    strict: Annotated[
        bool,
        typer.Option("--strict/--no-strict", help=HELP.k8s.strict_schema),
    ] = True,
    schema_locations: Annotated[
        list[str] | None,
        typer.Option("--schema-location", help=HELP.k8s.schema_location),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", help=HELP.options.json_output),
    ] = False,
) -> None:
    """Validate Kubernetes YAML manifests against OpenAPI schemas using Kubeconform."""
    target_path = manifest_path.resolve()
    locations = _schema_locations(schema_locations)
    if dry_run or is_dry_run():
        from devops_cli.dry_run.requests import render_request_plan
        from devops_cli.k8s.manifest_plans import plan_k8s_validate

        requests = plan_k8s_validate(
            manifest_path=target_path,
            k8s_version=k8s_version,
            strict=strict,
            schema_locations=locations,
        )
        render_request_plan("devops k8s validate", requests)
        return

    from devops_cli.security.kubeconform import run_kubeconform_validation

    print_muted(f"Validating Kubernetes manifests at '{target_path}' (k8s: {k8s_version})...")
    findings = run_kubeconform_validation(
        manifest_path=target_path,
        k8s_version=k8s_version,
        strict=strict,
        schema_locations=locations,
    )

    if findings.status != "ran":
        print_error(
            MESSAGES.k8s.kubeconform_not_run.format(status=findings.status, reason=findings.reason),
            safe=True,
        )
        raise typer.Exit(1)

    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized([f.model_dump() for f in findings], resolved)
        if findings:
            raise typer.Exit(1)
        return

    if not findings:
        print_success(f"All Kubernetes manifests at '{target_path}' are valid schemas.")
        return

    print(format_k8s_schema_table(findings, target_path.name or str(target_path)))
    raise typer.Exit(1)


@dry_run_class("no-external-request")
def validate_policy_cmd(
    manifest_path: Annotated[
        Path,
        typer.Argument(help=HELP.k8s.manifest_path),
    ] = DEFAULT_CURRENT_PATH,
    policy_path: Annotated[
        Path | None,
        typer.Option("--policy", "-p", help=HELP.k8s.policy_path),
    ] = None,
    engine: Annotated[
        str,
        typer.Option("--engine", "-e", help=HELP.k8s.policy_engine),
    ] = "kyverno",
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", help=HELP.options.json_output),
    ] = False,
) -> None:
    """Validate Kubernetes manifests against Kyverno or OPA admission policies."""
    from devops_cli.k8s.policy import validate_k8s_policy

    report = validate_k8s_policy(
        manifest_path=manifest_path.resolve(),
        policy_path=policy_path.resolve() if policy_path else None,
        engine=engine,
        dry_run=dry_run,
    )

    if dry_run or is_dry_run():
        return

    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(report.model_dump(), resolved)
        if report.failed_count > 0:
            raise typer.Exit(1)
        return

    if report.failed_count == 0:
        print_success(
            f"All manifests passed {report.engine.upper()} policy evaluation ({report.passed_count} rules passed)."
        )
        return

    print(format_k8s_policy_table(report))
    raise typer.Exit(1)
