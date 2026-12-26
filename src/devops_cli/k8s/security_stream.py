"""Kubernetes Falco eBPF runtime security streaming, anomaly detection, and alert filtering."""

from __future__ import annotations

import json
import logging
import re
import subprocess
from typing import Any, Final

from devops_cli.config.constants import CONST_FALCO_SEVERITY_LEVELS
from devops_cli.core import clock
from devops_cli.core.process import run_subprocess
from devops_cli.exceptions.k8s import KubernetesLoggingError
from devops_cli.models.k8s import (
    FalcoAlert,
    SecurityStreamRequest,
    SecurityStreamResult,
)
from devops_cli.output import (
    escape_text,
    print_info,
    print_panel,
)
from devops_cli.telemetry import trace_span

logger = logging.getLogger(__name__)

SEVERITY_LEVELS = CONST_FALCO_SEVERITY_LEVELS

# Each read stops at this bound, so a read that fails is an error and not a short window.
_READ_TIMEOUT_SECONDS: Final = 20

# Without `-f`, kubectl reads the pods of a selector one after another, and the kubelet computes
# `--since` when each request arrives. The margin equals the read bound, so each pod that kubectl
# reaches within the read gets the whole window.
_SINCE_MARGIN_SECONDS: Final = _READ_TIMEOUT_SECONDS

# Text alert line regex pattern for standard Falco syslog/terminal output. With the Falco setting
# `time_format_iso_8601` the time of an alert has a date and an offset. A log line of Falco itself,
# such as its start line, has no fraction of a second before the offset, so it does not match.
_TEXT_ALERT_RE = re.compile(
    r"^(?P<time>[^:]+:\d+:\d+(?:\.\d+(?:[+-]\d{4})?)?):"
    r"\s*(?P<priority>[A-Za-z]+)\s*(?P<output>.*)$"
)


def matches_severity_filter(priority: str, min_severity: str | None) -> bool:
    """Evaluate whether an alert priority meets or exceeds the minimum severity threshold."""
    if not min_severity:
        return True
    target_rank = SEVERITY_LEVELS.get(min_severity.upper().strip())
    if target_rank is None:
        return False
    alert_rank = SEVERITY_LEVELS.get(priority.upper().strip())
    if alert_rank is None:
        return False
    return alert_rank >= target_rank


def _parse_json_falco_alert(data: dict[str, Any]) -> FalcoAlert | None:
    """Build a FalcoAlert from a decoded JSON object, or return None when it is no alert.

    Falco writes `rule` and `priority` in each JSON alert. FalcoAlert gives them a default, so the
    keys must be present before FalcoAlert validates the values. Falco leaves `output` out with the
    setting `json_include_output_property: false`.
    """
    if not {"rule", "priority"}.issubset(data):
        return None
    return FalcoAlert(
        time=data.get("time", ""),
        rule=data["rule"],
        priority=data["priority"],
        source=data.get("source", "syscall"),
        output=data.get("output", ""),
        output_fields=data.get("output_fields", {}),
        tags=data.get("tags", []),
    )


def parse_text_falco_alert(line: str) -> FalcoAlert | None:
    """Parse a text alert line into FalcoAlert, or return None when the line is no alert."""
    match = _TEXT_ALERT_RE.match(line)
    if not match:
        return None
    prio = match.group("priority").capitalize()
    return FalcoAlert(
        time=match.group("time"),
        rule="Syscall Anomaly Detected",
        priority=prio if prio.upper() in SEVERITY_LEVELS else "Warning",
        source="syscall",
        output=match.group("output").strip(),
    )


def parse_falco_alert(raw_line: str) -> FalcoAlert | None:
    """Parse a raw log line into a FalcoAlert, or return None when the line is no alert.

    A line that starts with `{` is a JSON alert or no alert: it is never read as text.
    """
    clean_line = raw_line.strip()
    if not clean_line.startswith("{"):
        return parse_text_falco_alert(clean_line)
    try:
        return _parse_json_falco_alert(json.loads(clean_line))
    except ValueError, RecursionError:
        return None


def generate_simulated_alerts(count: int = 3) -> list[FalcoAlert]:
    """Generate realistic eBPF syscall anomaly detection alerts for dry-runs and validation."""
    templates = [
        FalcoAlert(
            time="2026-09-16T04:20:00.100000Z",
            rule="Terminal shell in container",
            priority="Critical",
            source="syscall",
            output="A shell was spawned in a running container with root privileges (user=root proc=sh k8s.pod=app-worker-67b4c9)",
            output_fields={
                "container.id": "c8f2190ab7e",
                "container.name": "worker",
                "k8s.pod.name": "app-worker-67b4c9",
                "k8s.ns.name": "default",
                "proc.name": "sh",
                "user.name": "root",
            },
            tags=["container", "privilege_escalation", "mitre_execution"],
        ),
        FalcoAlert(
            time="2026-09-16T04:20:01.250000Z",
            rule="Read sensitive file untrusted",
            priority="Warning",
            source="syscall",
            output="Sensitive file /etc/shadow opened for reading by untrusted program (user=app proc=cat fd.name=/etc/shadow)",
            output_fields={
                "container.id": "d14e821bc34",
                "container.name": "api-gateway",
                "k8s.pod.name": "api-gateway-549df",
                "k8s.ns.name": "default",
                "proc.name": "cat",
                "fd.name": "/etc/shadow",
                "user.name": "app",
            },
            tags=["filesystem", "credential_access", "mitre_credential_access"],
        ),
        FalcoAlert(
            time="2026-09-16T04:20:02.500000Z",
            rule="Unexpected outbound connection to external IP",
            priority="Warning",
            source="syscall",
            output="Outbound connection to unapproved public destination (user=root proc=nc rip=198.51.100.25 rport=4444)",
            output_fields={
                "container.id": "f55c340ae11",
                "container.name": "payment-service",
                "k8s.pod.name": "payment-service-89cb1",
                "k8s.ns.name": "production",
                "proc.name": "nc",
                "fd.rip": "198.51.100.25",
                "fd.rport": 4444,
                "user.name": "root",
            },
            tags=["network", "exfiltration", "command_and_control"],
        ),
    ]
    return templates[: max(1, min(count, len(templates)))]


def security_stream_argv(
    namespace: str,
    label: str,
    tail: int,
    follow: bool,
    duration: int,
) -> list[str]:
    """Build the argv of `devops k8s security-stream` for the live read and for the plan.

    With `follow` the read takes the window from the Falco log file: `--since` bounds it and an
    explicit `--tail=-1` removes the 10 line default of a selector, so no `-f` is needed.
    """
    cmd = ["kubectl", "logs", "-n", namespace, "-l", label]
    if follow:
        return [*cmd, f"--since={duration + _SINCE_MARGIN_SECONDS}s", "--tail=-1"]
    return [*cmd, "--tail", str(tail)]


def tally_severity_counts(alerts: list[FalcoAlert]) -> tuple[int, int, int]:
    """Calculate critical, warning, and notice alert frequency buckets derived from canonical severity ranks."""
    crit_count = 0
    warn_count = 0
    note_count = 0
    crit_threshold = CONST_FALCO_SEVERITY_LEVELS["CRITICAL"]
    warn_threshold = CONST_FALCO_SEVERITY_LEVELS["WARNING"]
    for a in alerts:
        rank = CONST_FALCO_SEVERITY_LEVELS.get(a.priority.upper().strip())
        if rank is None:
            warn_count += 1
        elif rank >= crit_threshold:
            crit_count += 1
        elif rank >= warn_threshold:
            warn_count += 1
        else:
            note_count += 1
    return crit_count, warn_count, note_count


def _process_stream_output(stdout: str, min_severity: str | None) -> tuple[list[FalcoAlert], int]:
    """The alerts of the output that meet the minimum severity, and the count of the lines that
    are no alert. The severity filter does not change the count, and an empty line is not counted."""
    parsed = [parse_falco_alert(line) for line in stdout.splitlines() if line.strip()]
    alerts = [alert for alert in parsed if alert is not None]
    matched = [alert for alert in alerts if matches_severity_filter(alert.priority, min_severity)]
    return matched, len(parsed) - len(alerts)


def _build_stream_result(
    alerts: list[FalcoAlert],
    start_time: float,
    span: Any,
    unparsed_lines: int = 0,
) -> SecurityStreamResult:
    """Construct SecurityStreamResult and record its counts on the stream span.

    The stream reads the last lines of the Falco log, so a second read finds the same alerts
    again: a counter of them would count each alert once for each read.
    """
    crit, warn, note = tally_severity_counts(alerts)
    elapsed = clock.monotonic() - start_time
    span.set_attribute("alerts.count", len(alerts))
    span.set_attribute("alerts.critical", crit)
    return SecurityStreamResult(
        alerts=alerts,
        total_alerts=len(alerts),
        critical_count=crit,
        warning_count=warn,
        notice_count=note,
        unparsed_lines=unparsed_lines,
        duration_seconds=round(elapsed, 3),
    )


def stream_security_events(
    request: SecurityStreamRequest,
    dry_run: bool = False,
) -> SecurityStreamResult:
    """Stream and filter runtime security anomaly events from Kubernetes Falco probes."""
    start_time = clock.monotonic()

    with trace_span(
        "k8s.security_stream",
        attributes={
            "k8s.namespace": request.namespace,
            "k8s.label_selector": request.label_selector,
            "stream.simulate": request.simulate,
            "stream.dry_run": dry_run,
        },
    ) as span:
        if dry_run or request.simulate:
            simulated = generate_simulated_alerts(count=3)
            filtered = [
                a for a in simulated if matches_severity_filter(a.priority, request.severity)
            ]
            return _build_stream_result(filtered, start_time, span)

        argv = security_stream_argv(
            namespace=request.namespace,
            label=request.label_selector,
            tail=request.tail_lines,
            follow=request.follow,
            duration=request.duration_seconds,
        )
        if request.follow:
            clock.sleep(request.duration_seconds)
        try:
            proc = run_subprocess(argv, timeout=_READ_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired as exc:
            raise KubernetesLoggingError(
                f"Failed to read the security window: kubectl logs stopped after "
                f"{_READ_TIMEOUT_SECONDS} s",
                query=f"kubectl logs -n {request.namespace} -l {request.label_selector}",
                details={
                    "namespace": request.namespace,
                    "label_selector": request.label_selector,
                    "timeout_seconds": _READ_TIMEOUT_SECONDS,
                },
            ) from exc

        if proc.returncode != 0:
            logger.debug("kubectl logs failed with exit code %s", proc.returncode)
            raise KubernetesLoggingError(
                "Failed to stream security events from Falco: kubectl logs returned non-zero exit code",
                query=f"kubectl logs -n {request.namespace} -l {request.label_selector}",
                details={
                    "namespace": request.namespace,
                    "label_selector": request.label_selector,
                    "exit_code": proc.returncode,
                },
            )

        alerts, unparsed_lines = _process_stream_output(proc.stdout, request.severity)
        return _build_stream_result(alerts, start_time, span, unparsed_lines)


def get_severity_color(priority: str) -> str:
    """Return styling color markup based on canonical alert priority rank."""
    rank = CONST_FALCO_SEVERITY_LEVELS.get(priority.upper().strip())
    if rank is not None:
        if rank >= CONST_FALCO_SEVERITY_LEVELS["CRITICAL"]:
            return "bold red"
        if rank >= CONST_FALCO_SEVERITY_LEVELS["WARNING"]:
            return "bold yellow"
    return "bold blue"


def render_security_alerts(result: SecurityStreamResult) -> None:
    """Format and render security alert events with Rich badges to stdout, and the count of the log
    lines that are no alert."""
    if not result.alerts:
        print_info("No security anomaly events detected.")

    for alert in result.alerts:
        color = get_severity_color(alert.priority)
        time_str = f"[{escape_text(alert.time)}] " if alert.time else ""
        esc_prio = escape_text(alert.priority.upper())
        esc_rule = escape_text(alert.rule)
        header = f"{time_str}[{color}]{esc_prio}[/{color}] — {esc_rule}"
        body_lines = [escape_text(alert.output)]
        if alert.output_fields:
            fields_str = " | ".join(
                f"{escape_text(str(k))}={escape_text(str(v))}"
                for k, v in alert.output_fields.items()
            )
            body_lines.append(f"[muted]{fields_str}[/muted]")
        if alert.tags:
            tags_str = " ".join(f"#{escape_text(str(t))}" for t in alert.tags)
            body_lines.append(f"[accent]{tags_str}[/accent]")

        print_panel("\n".join(body_lines), title=header)

    if result.unparsed_lines:
        print_info(f"Unparsed log lines left out: {result.unparsed_lines}")


__all__ = [
    "FalcoAlert",
    "SecurityStreamRequest",
    "SecurityStreamResult",
    "get_severity_color",
    "parse_text_falco_alert",
    "render_security_alerts",
    "stream_security_events",
    "tally_severity_counts",
]
