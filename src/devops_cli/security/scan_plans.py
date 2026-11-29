"""Planned execution requests for scan commands under dry run (#2250)."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from devops_cli.config.commands import build_trivy_scan_cmd
from devops_cli.config.constants import (
    CONST_TRIVY_CONFIG_ALERT_ISSUE_LABELS,
    CONST_TRIVY_CONFIG_ALERT_TOOL,
)
from devops_cli.config.defaults import (
    DEFAULT_SEMGREP_CONFIG,
    DEFAULT_TRIVY_HIGH_SEVERITY,
    DEFAULT_TRIVY_SCAN_TYPE,
)
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.security.registry import global_scanner_registry
from devops_cli.security.semgrep import _build_scan_command
from devops_cli.security.semgrep_registry import CachedRuleset


def plan_trivy_scan(
    target: Path | str,
    scan_type: str = DEFAULT_TRIVY_SCAN_TYPE,
    severity: str = DEFAULT_TRIVY_HIGH_SEVERITY,
) -> list[PlannedRequest]:
    """Generate planned request for Aqua Trivy scan."""
    cmd = build_trivy_scan_cmd(target, scan_type=scan_type, severity=severity)
    return [
        PlannedRequest(
            method="EXEC",
            target=f"trivy {scan_type}",
            argv=tuple(cmd),
        )
    ]


def plan_scan_alerts(repo: str | None = None) -> list[PlannedRequest]:
    """Planned requests for `devops scan alerts` (#4401): the session reads the open alerts of the
    `Trivy-config` tool and the open issues, then files one issue for each group with none. The
    requests go through the GitHub session, not gh, so they hold no argv."""
    target = repo or ":owner/:repo"
    labels = ", ".join(CONST_TRIVY_CONFIG_ALERT_ISSUE_LABELS)
    return [
        PlannedRequest(
            method="GET",
            target=(
                f"repos/{target}/code-scanning/alerts?state=open"
                f"&tool_name={CONST_TRIVY_CONFIG_ALERT_TOOL}"
            ),
            repeat="for each page",
        ),
        PlannedRequest(
            method="GET",
            target=f"repos/{target}/issues?state=open",
            repeat="for each page",
            condition="an alert is open",
        ),
        PlannedRequest(
            method="POST",
            target=f"repos/{target}/issues",
            stdin=f'{{"title": "<title of the group>", "body": "<group>", "labels": [{labels}]}}',
            condition="no open issue holds the title of a group",
            repeat="for each group, up to the limit",
        ),
    ]


def plan_semgrep_scan(
    target: Path | list[Path],
    config: str = DEFAULT_SEMGREP_CONFIG,
    ruleset: CachedRuleset | None = None,
) -> list[PlannedRequest]:
    """Generate planned request for Semgrep SAST scan."""
    cmd = _build_scan_command(target, config, ruleset) or [
        "semgrep",
        "scan",
        "--config",
        config,
        "--json",
        str(target if isinstance(target, Path) else target[0]),
    ]
    return [
        PlannedRequest(
            method="EXEC",
            target="semgrep scan",
            argv=tuple(cmd),
        )
    ]


def plan_scan_report(
    target: Path | str,
    selected_scanners: Sequence[str] | None = None,
    min_severity: str | None = None,
) -> list[PlannedRequest]:
    """Generate planned requests for all selected scanners in registry."""
    target_path = Path(target).resolve() if Path(target).exists() else Path(target)
    registry = global_scanner_registry
    names = selected_scanners if selected_scanners is not None else registry.list_scanners()

    plans: list[PlannedRequest] = []
    for name in names:
        scanner = registry.get(name)
        if scanner is None:
            continue
        try:
            kwargs = {}
            if min_severity is not None:
                kwargs["min_severity"] = min_severity
            cmd = scanner.build_command(target_path, **kwargs)
            plans.append(
                PlannedRequest(
                    method="EXEC",
                    target=f"{name} scan",
                    argv=tuple(cmd),
                )
            )
        except TypeError, ValueError, AttributeError:
            plans.append(
                PlannedRequest(
                    method="EXEC",
                    target=f"{name} scan",
                    argv=(name, str(target_path)),
                )
            )
    return plans
