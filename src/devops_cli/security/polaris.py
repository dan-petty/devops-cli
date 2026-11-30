"""Fairwinds Polaris Kubernetes cluster best-practice audit integration."""

from __future__ import annotations

import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar

from devops_cli.ai.review_schema import Finding
from devops_cli.config.commands import BIN_POLARIS, build_polaris_cmd
from devops_cli.config.constants import CONST_POLARIS_SCAN_DIR_PREFIX
from devops_cli.security.base import BaseSecurityScanner, ScanOutcome

if TYPE_CHECKING:
    from devops_cli.security.tool_executor import KubeApiNetwork, ToolExecutor

# The severities that Polaris gives a check that it reports. A check of severity `ignore` does not
# run.
_SEVERITIES = {"danger": "HIGH", "warning": "MEDIUM"}


def _named_context(context: str | None) -> str | None:
    """The context that a scan names, or None for the current context, which a scan names as
    `current` or not at all."""
    return context if context and context != "current" else None


def _failed_checks(result: dict[str, Any]) -> Iterator[tuple[str | None, dict[str, Any]]]:
    """Each check of one resource of a report, with the container of a check of one container.

    Polaris writes the checks of the resource in `Results`, those of its pod in
    `PodResult.Results` and those of each container in `PodResult.ContainerResults`. It writes
    `null` for a part that holds nothing.
    """
    pod = result.get("PodResult") or {}
    for checks in (result.get("Results"), pod.get("Results")):
        for check in (checks or {}).values():
            yield None, check
    for container in pod.get("ContainerResults") or []:
        for check in (container.get("Results") or {}).values():
            yield container["Name"], check


def _polaris_finding(
    result: dict[str, Any], container: str | None, check: dict[str, Any]
) -> Finding:
    """One failed check of a Polaris report as a Finding at its kind, its resource and, for a
    check of one container, that container."""
    resource = "/".join(part for part in (result["Namespace"], result["Name"]) if part)
    location = f"k8s:{result['Kind']}/{resource}"
    if container:
        location = f"{location}/{container}"
    check_id, message = check["ID"], check["Message"]
    return Finding(
        severity=_SEVERITIES[check["Severity"]],
        location=location,
        title=f"[{check_id}] {message}",
        description=f"Polaris {check['Category']} check '{check_id}' on {result['Kind']} "
        f"{resource}: {message}",
        fix=f"Review and adjust Kubernetes specification for {resource}",
        confidence_score=None,
    )


def parse_polaris_json(data: dict[str, Any], namespace: str | None = None) -> list[Finding]:
    """The findings of a Polaris 10 JSON report of failed checks, over the resources of
    `namespace` or, with none, over every resource.

    With `--namespace`, Polaris 10.2.7 still lists the controllers of every namespace
    (`CreateResourceProviderFromAPI` in `pkg/kube/resources.go` calls
    `GetAllTopControllersSummary("")`), so the parser keeps only the resources of `namespace`.
    """
    return [
        _polaris_finding(result, container, check)
        for result in data["Results"]
        if namespace is None or result["Namespace"] == namespace
        for container, check in _failed_checks(result)
    ]


class PolarisScanner(BaseSecurityScanner):
    """Declarative security scanner adapter for the Fairwinds Polaris cluster audit."""

    name: str = "polaris"
    binary_name: str = BIN_POLARIS
    gating: ClassVar[bool] = True

    def __init__(
        self, tool_executor: ToolExecutor | None = None, *, namespace: str | None = None
    ) -> None:
        """Start Polaris through `tool_executor`; without one, in the sandbox (#2132). The scanner
        audits `namespace`, or every namespace with none.

        Polaris selects the network profile `kube-api` (`tool_network`), which only the sandbox
        runs. A host that cannot start the sandbox runs no Polaris scan: the scan reports a
        coverage gap with the cause.
        """
        if tool_executor is None:
            from devops_cli.security.tool_executor import SandboxToolExecutor

            tool_executor = SandboxToolExecutor()
        super().__init__(tool_executor)
        self._namespace = namespace

    def is_applicable(self, target_path: Path, **kwargs: Any) -> tuple[bool, str]:
        """Verify cluster context presence before invoking Polaris."""
        context = kwargs.get("context")
        if not context:
            return False, "Polaris requires a Kubernetes cluster context (--context)"
        return True, ""

    def build_command(
        self,
        target_path: Path,
        context: str | None = None,
        config: Path | None = None,
        **kwargs: Any,
    ) -> list[str]:
        """Build argument command list for invoking Polaris over the namespace of the scanner,
        with the config file `config` when it gets one."""
        return build_polaris_cmd(
            context=_named_context(context), namespace=self._namespace, config=config
        )

    def ruleset_files(
        self, target_path: Path, cwd: Path, config: Path | None = None, **kwargs: Any
    ) -> tuple[Path, ...]:
        """The config file of the scan, which changes the checks: the sandbox binds it read-only,
        and the record of the run holds its digest."""
        return () if config is None else (config,)

    def tool_network(self, context: str | None = None, **kwargs: Any) -> KubeApiNetwork:
        """The network profile `kube-api` for the context of the scan: Polaris reads the API
        server of that context, and no other network (#2132)."""
        from devops_cli.security.tool_executor import KubeApiNetwork

        return KubeApiNetwork(context=_named_context(context))

    def parse_output(self, data: Any, target_path: Path) -> list[Finding]:
        """Parse raw Polaris cluster JSON payload into Finding models."""
        if isinstance(data, dict):
            return parse_polaris_json(data, namespace=self._namespace)
        return []

    def dry_run_scan(self, target_path: Path, **kwargs: Any) -> list[Finding]:
        """Return simulated Polaris findings for dry-run validation."""
        return [
            Finding(
                severity="LOW",
                location="k8s:cluster/dry-run-node",
                title="[DRY-RUN] Simulated Polaris Kubernetes Cluster Audit",
                description="Polaris cluster audit simulation mode active.",
                fix="No action required (dry-run mode)",
                confidence_score=None,
            )
        ]


def run_polaris_scan(
    namespace: str | None = None, context: str | None = None, config: Path | None = None
) -> ScanOutcome:
    """Run Polaris over `namespace`, else over every namespace, of the context `context`, else of
    the current context, with its default checks, changed by the config file `config` when it gets
    one, and return the outcome of the scan.

    Polaris reads the cluster, not a tree. It runs in the sandbox with the network profile
    `kube-api`, from a new empty directory: the sandbox shows the tool the directory that a scan
    starts in, and Polaris needs no file there (#2132).
    """
    scanner = PolarisScanner(namespace=namespace)
    with tempfile.TemporaryDirectory(prefix=CONST_POLARIS_SCAN_DIR_PREFIX) as empty:
        return scanner.scan(Path(empty), context=context or "current", config=config)
