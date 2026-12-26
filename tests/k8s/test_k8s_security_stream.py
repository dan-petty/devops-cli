"""Unit and integration tests for Kubernetes Falco eBPF security stream and anomaly detection."""

from __future__ import annotations

import json
import logging
import subprocess
from collections.abc import Callable
from typing import Any

import pytest

from devops_cli.exceptions.k8s import KubernetesLoggingError
from devops_cli.k8s.cluster_plans import plan_k8s_security_stream
from devops_cli.k8s.security_stream import (
    _READ_TIMEOUT_SECONDS,
    generate_simulated_alerts,
    get_severity_color,
    matches_severity_filter,
    parse_falco_alert,
    parse_text_falco_alert,
    security_stream_argv,
    stream_security_events,
    tally_severity_counts,
)
from devops_cli.models.k8s import (
    FalcoAlert,
    SecurityStreamRequest,
    SecurityStreamResult,
)
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.process import ProcessAnswer, ProcessFake

START_LINE = "Falco initialized with configuration file: /etc/falco/falco.yaml"


def test_falco_alert_model_defaults() -> None:
    alert = FalcoAlert(
        time="2026-09-16T04:00:00Z",
        rule="Read sensitive file untrusted",
        priority="Warning",
        output="Sensitive file /etc/shadow opened",
    )
    assert alert.priority == "Warning"
    assert alert.source == "syscall"
    assert alert.tags == []
    assert alert.output_fields == {}


def test_matches_severity_filter() -> None:
    assert matches_severity_filter("Critical", "Warning") is True
    assert matches_severity_filter("Warning", "Critical") is False
    assert matches_severity_filter("Notice", "Notice") is True
    assert matches_severity_filter("DEBUG", "Info") is False
    assert matches_severity_filter("UnknownSeverity", "Warning") is False
    assert matches_severity_filter("Critical", None) is True


def test_parse_falco_alert_json() -> None:
    raw_json = json.dumps(
        {
            "time": "2026-09-16T04:00:00Z",
            "rule": "Terminal shell in container",
            "priority": "Critical",
            "source": "syscall",
            "output": "A shell was spawned in container (user=root)",
            "output_fields": {
                "container.id": "abc1234",
                "container.name": "worker",
                "proc.name": "sh",
                "user.name": "root",
            },
            "tags": ["container", "privilege_escalation"],
        }
    )
    alert = parse_falco_alert(raw_json)
    assert alert is not None
    assert alert.rule == "Terminal shell in container"
    assert alert.priority == "Critical"
    assert alert.output_fields["proc.name"] == "sh"
    assert "privilege_escalation" in alert.tags


@pytest.mark.parametrize(
    "line",
    [
        pytest.param('{"level":"info","msg":"config loaded"}', id="no-rule-no-priority"),
        pytest.param('{"rule":"Terminal shell in container","output":"x"}', id="no-priority"),
        pytest.param('{"priority":"Warning","output":"x"}', id="no-rule"),
    ],
)
def test_parse_falco_alert_json_without_a_field_is_no_alert(line: str) -> None:
    assert parse_falco_alert(line) is None


@pytest.mark.parametrize(
    "line",
    [
        pytest.param('{"rule":{"a":1},"priority":"Warning","output":"x"}', id="rule-object"),
        pytest.param('{"rule":null,"priority":"Warning","output":"x"}', id="rule-null"),
        pytest.param('{"rule":"x","priority":4,"output":"x"}', id="priority-number"),
    ],
)
def test_parse_falco_alert_json_with_a_value_of_another_type_is_no_alert(line: str) -> None:
    assert parse_falco_alert(line) is None


def test_parse_falco_alert_json_with_only_the_required_fields() -> None:
    """Falco writes no `output` with the setting `json_include_output_property: false`."""
    alert = parse_falco_alert('{"rule":"Terminal shell in container","priority":"Critical"}')

    assert alert == FalcoAlert(
        time="",
        rule="Terminal shell in container",
        priority="Critical",
        source="syscall",
        output="",
        output_fields={},
        tags=[],
    )


def test_a_non_alert_json_line_is_counted_as_unread(process_fake: ProcessFake) -> None:
    alert_line = json.dumps(
        {
            "time": "2026-09-16T04:00:00Z",
            "rule": "Read sensitive file untrusted",
            "priority": "Warning",
            "source": "syscall",
            "output": "read /etc/shadow",
            "output_fields": {"proc.name": "cat"},
            "tags": ["filesystem"],
        }
    )
    stdout = f"{alert_line}\n{json.dumps({'level': 'info', 'msg': 'config loaded'})}\n"
    process_fake.answer(lambda _call: True, ProcessAnswer(returncode=0, stdout=stdout))

    result = stream_security_events(SecurityStreamRequest(namespace="falco"))

    assert (len(result.alerts), result.unparsed_lines) == (1, 1)


def test_parse_falco_alert_text() -> None:
    raw_text = "04:00:00.123456: Warning Sensitive file /etc/shadow opened (user=root proc=cat)"
    alert = parse_falco_alert(raw_text)
    assert alert is not None
    assert alert.priority == "Warning"
    assert "Sensitive file" in alert.output
    assert alert.source == "syscall"


def test_parse_falco_alert_invalid() -> None:
    assert parse_falco_alert("") is None
    assert parse_falco_alert("   ") is None
    assert parse_falco_alert(START_LINE) is None


def test_generate_simulated_alerts() -> None:
    alerts = generate_simulated_alerts(count=3)
    assert len(alerts) == 3
    rules = [a.rule for a in alerts]
    assert any("privilege" in r.lower() or "shell" in r.lower() for r in rules)
    assert any("sensitive" in r.lower() or "file" in r.lower() for r in rules)
    assert any(
        "egress" in r.lower() or "network" in r.lower() or "connection" in r.lower() for r in rules
    )


def test_stream_security_events_dry_run() -> None:
    req = SecurityStreamRequest(namespace="falco", severity="Warning")
    result = stream_security_events(req, dry_run=True)
    assert isinstance(result, SecurityStreamResult)
    assert result.total_alerts > 0
    assert all(matches_severity_filter(a.priority, "Warning") for a in result.alerts)


def test_stream_security_events_simulate() -> None:
    req = SecurityStreamRequest(namespace="falco", simulate=True)
    result = stream_security_events(req, dry_run=False)
    assert isinstance(result, SecurityStreamResult)
    assert result.total_alerts >= 3
    assert result.critical_count >= 1


def test_stream_security_events_live_kubectl(process_fake: ProcessFake) -> None:
    stdout = (
        json.dumps(
            {
                "time": "2026-09-16T04:00:00Z",
                "rule": "Read sensitive file untrusted",
                "priority": "Warning",
                "output": "read /etc/shadow",
            }
        )
        + "\n"
        + json.dumps(
            {
                "time": "2026-09-16T04:00:01Z",
                "rule": "Privilege escalation",
                "priority": "Critical",
                "output": "root escalation detected",
            }
        )
    )
    process_fake.answer(lambda _call: True, ProcessAnswer(returncode=0, stdout=stdout))

    req = SecurityStreamRequest(namespace="falco", tail_lines=50)
    result = stream_security_events(req, dry_run=False)
    assert result.total_alerts == 2
    assert result.critical_count == 1
    assert result.warning_count == 1
    assert len(process_fake.calls) == 1
    call_args = process_fake.calls[0].argv
    assert "kubectl" in call_args
    assert "logs" in call_args
    assert "-n" in call_args
    assert "falco" in call_args


def test_stream_security_events_reports_kubectl_error(
    process_fake: ProcessFake, caplog: pytest.LogCaptureFixture
) -> None:
    process_fake.answer(
        lambda _call: True,
        ProcessAnswer(
            returncode=1,
            stdout="",
            stderr="Authorization: Bearer super-secret-token",
        ),
    )

    req = SecurityStreamRequest(namespace="falco")
    with caplog.at_level(logging.DEBUG, logger="devops_cli.k8s.security_stream"):
        with pytest.raises(
            KubernetesLoggingError,
            match="Failed to stream security events from Falco",
        ) as exc_info:
            stream_security_events(req, dry_run=False)

    assert (
        "super-secret-token" not in caplog.text,
        "super-secret-token" not in str(exc_info.value),
    ) == (True, True)


def test_security_stream_argv_follow_reads_the_window() -> None:
    """A follow read takes its window from the Falco log file, with no follower."""
    argv = security_stream_argv("falco", "app=falco", tail=100, follow=True, duration=30)
    assert "--since=50s" in argv
    assert "--tail=-1" in argv
    assert "-f" not in argv
    plan = plan_k8s_security_stream("falco", "app=falco", tail=100, follow=True, duration=30)
    assert plan[0].argv == tuple(argv)


def test_security_stream_argv_without_follow_keeps_the_tail_lines() -> None:
    """Without `--follow` the read takes the last lines that the user asks for."""
    argv = security_stream_argv("falco", "app=falco", tail=50, follow=False, duration=30)
    assert "--tail" in argv
    assert "50" in argv
    assert not any(argument.startswith("--since") for argument in argv)
    assert "-f" not in argv


def test_stream_security_events_follow_waits_then_reads_once(
    process_fake: ProcessFake, clock: ClockFake
) -> None:
    """The wait is the window, and one plain read then takes the lines of the window."""
    process_fake.answer(lambda _call: True, ProcessAnswer(returncode=0, stdout=""))

    req = SecurityStreamRequest(namespace="falco", follow=True, duration_seconds=10)
    stream_security_events(req, dry_run=False)

    assert clock.waits == [10]
    assert len(process_fake.calls) == 1
    call = process_fake.calls[0]
    assert call.timeout == _READ_TIMEOUT_SECONDS
    assert "--since=30s" in call.argv
    assert "--tail=-1" in call.argv
    assert "-f" not in call.argv


def test_stream_security_events_without_follow_reads_at_once(
    process_fake: ProcessFake, clock: ClockFake
) -> None:
    """Without `--follow` the read happens at once and takes the tail lines."""
    process_fake.answer(lambda _call: True, ProcessAnswer(returncode=0, stdout=""))

    req = SecurityStreamRequest(namespace="falco", follow=False)
    stream_security_events(req, dry_run=False)

    assert clock.waits == []
    assert len(process_fake.calls) == 1
    assert process_fake.calls[0].timeout == _READ_TIMEOUT_SECONDS


@pytest.mark.parametrize("follow", [True, False])
def test_stream_security_events_read_timeout_is_a_logging_error(
    process_fake: ProcessFake, clock: ClockFake, follow: bool
) -> None:
    """A partial read is not a window, so a read that passes its bound is an error (#8515).

    The old block returned the partial output as a `SecurityStreamResult`, so a failed read
    looked like a window that held alerts. This guard fails on the tree before the fix.
    """
    process_fake.answer(
        lambda _call: True,
        ProcessAnswer(
            side_effect=subprocess.TimeoutExpired(
                cmd=["kubectl", "logs"],
                timeout=_READ_TIMEOUT_SECONDS,
                output="04:00:00: Warning Suspicious syscall\n",
            )
        ),
    )

    req = SecurityStreamRequest(namespace="falco", follow=follow, duration_seconds=10)
    with pytest.raises(KubernetesLoggingError) as raised:
        stream_security_events(req, dry_run=False)
    assert str(_READ_TIMEOUT_SECONDS) in str(raised.value)


def test_security_stream_cli_dry_run(cli: Callable[..., Any]) -> None:
    result = cli("k8s", "security-stream", "--dry-run")
    assert result.exit_code == 0
    assert (
        "Dry-run simulation" in result.output
        or "Falco" in result.output
        or "security-stream" in result.output
    )


def test_security_stream_cli_json(cli: Callable[..., Any]) -> None:
    result = cli("k8s", "security-stream", "--simulate", "--json")
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert "alerts" in data
    assert "total_alerts" in data
    assert data["total_alerts"] >= 3


def test_security_stream_cli_export(
    tmp_path: pytest.TempPathFactory, cli: Callable[..., Any]
) -> None:
    out_file = tmp_path / "alerts.json"
    result = cli("k8s", "security-stream", "--simulate", "--output", str(out_file))
    assert result.exit_code == 0
    assert out_file.exists()
    data = json.loads(out_file.read_text())
    assert data["total_alerts"] >= 3


def test_security_stream_cli_render(cli: Callable[..., Any]) -> None:
    result = cli("k8s", "security-stream", "--simulate")
    assert result.exit_code == 0
    assert "Terminal shell in container" in result.output or "CRITICAL" in result.output


def test_render_security_alerts_empty(capsys: pytest.CaptureFixture[str]) -> None:
    from devops_cli.k8s.security_stream import render_security_alerts

    empty_result = SecurityStreamResult(alerts=[])
    render_security_alerts(empty_result)
    assert "No security anomaly events detected." in capsys.readouterr().out


def test_get_severity_color() -> None:
    assert get_severity_color("Critical") == "bold red"
    assert get_severity_color("Warning") == "bold yellow"
    assert get_severity_color("Notice") == "bold blue"


def test_parse_text_falco_alert_reads_an_iso_8601_time() -> None:
    """Falco writes an alert with this time when its setting `time_format_iso_8601` is on."""
    alert = parse_text_falco_alert(
        "2026-12-24T04:00:00.123456789+0000: Critical Shell in container (user=root)"
    )

    assert alert is not None
    assert (alert.time, alert.priority, alert.output) == (
        "2026-12-24T04:00:00.123456789+0000",
        "Critical",
        "Shell in container (user=root)",
    )


@pytest.mark.parametrize(
    "line",
    [
        pytest.param(START_LINE, id="start"),
        pytest.param(f"Thu Dec 24 04:00:00 2026: {START_LINE}", id="start-default-time"),
        pytest.param(f"2026-12-24T04:00:00+0000: {START_LINE}", id="start-iso-time"),
        pytest.param('{"time": "2026-12-24T04:00:00Z", "priority": "Crit', id="cut-json"),
        pytest.param("{04:00:00.1: Warning not JSON}", id="braces-not-json"),
    ],
)
def test_a_line_that_is_no_alert_is_left_out_and_counted(
    process_fake: ProcessFake, line: str
) -> None:
    """A line that the parser cannot read gives no alert, and the result counts it (#11383)."""
    process_fake.answer(lambda _call: True, ProcessAnswer(returncode=0, stdout=f"{line}\n\n"))

    result = stream_security_events(SecurityStreamRequest(namespace="falco"))

    assert (result.alerts, result.warning_count, result.unparsed_lines) == ([], 0, 1)


@pytest.mark.parametrize("severity", [[], ["--severity", "critical"]])
@pytest.mark.parametrize("alert_line", ["", "04:00:00.123456: Critical Shell in container"])
def test_security_stream_cli_shows_the_count_of_unparsed_lines(
    process_fake: ProcessFake, cli: Callable[..., Any], severity: list[str], alert_line: str
) -> None:
    """The table and the JSON output show how many lines the command left out, also with a filter
    and also when no alert is left."""
    stdout = f"{START_LINE}\n{alert_line}\n{START_LINE}\n"
    process_fake.answer(lambda _call: True, ProcessAnswer(returncode=0, stdout=stdout))

    table = cli("k8s", "security-stream", *severity)
    as_json = cli("k8s", "security-stream", *severity, "--json")

    assert (table.exit_code, as_json.exit_code) == (0, 0)
    assert "Unparsed log lines left out: 2" in table.output
    assert json.loads(as_json.output)["unparsed_lines"] == 2


def test_security_stream_cli_names_no_unparsed_line_when_each_line_is_an_alert(
    process_fake: ProcessFake, cli: Callable[..., Any]
) -> None:
    process_fake.answer(
        lambda _call: True,
        ProcessAnswer(returncode=0, stdout="04:00:00.123456: Critical Shell in container\n"),
    )

    result = cli("k8s", "security-stream")

    assert "Shell in container" in result.output
    assert "Unparsed log lines" not in result.output


def test_security_stream_cli_shows_the_count_of_a_non_alert_json_line(
    process_fake: ProcessFake, cli: Callable[..., Any]
) -> None:
    alert_line = json.dumps(
        {
            "rule": "Read sensitive file untrusted",
            "priority": "Warning",
            "output": "read /etc/shadow",
        }
    )
    non_alert_line = json.dumps({"level": "info", "msg": "config loaded"})
    process_fake.answer(
        lambda _call: True,
        ProcessAnswer(returncode=0, stdout=f"{alert_line}\n{non_alert_line}\n"),
    )

    table = cli("k8s", "security-stream")
    as_json = cli("k8s", "security-stream", "--json")

    assert (table.exit_code, as_json.exit_code) == (0, 0)
    assert "Read sensitive file untrusted" in table.output
    assert "Unparsed log lines left out: 1" in table.output
    assert json.loads(as_json.output)["unparsed_lines"] == 1


def test_security_stream_request_validation() -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError, match="Invalid severity"):
        SecurityStreamRequest(severity="Warnng")

    req = SecurityStreamRequest(severity="warning")
    assert req.severity == "WARNING"

    with pytest.raises(ValidationError) as raised:
        SecurityStreamRequest(duration_seconds=0)
    assert len(raised.value.errors()) > 0

    with pytest.raises(ValidationError) as raised:
        SecurityStreamRequest(duration_seconds=5000)
    assert len(raised.value.errors()) > 0

    with pytest.raises(ValidationError) as raised:
        SecurityStreamRequest(tail_lines=0)
    assert len(raised.value.errors()) > 0

    with pytest.raises(ValidationError) as raised:
        SecurityStreamRequest(tail_lines=20000)
    assert len(raised.value.errors()) > 0


def test_security_stream_cli_invalid_severity(cli: Callable[..., Any]) -> None:
    result = cli("k8s", "security-stream", "--severity", "Warnng")
    assert result.exit_code != 0
    assert "Invalid severity" in result.output or "Error:" in result.output


def test_security_stream_cli_refuses_a_tail_below_its_bound(cli: Callable[..., Any]) -> None:
    """The `--tail` bound of the command refuses 0 before it streams anything."""
    result = cli("k8s", "security-stream", "--tail", "0")

    assert result.exit_code != 0
    assert "1<=x<=10000" in result.output or "greater than or equal to 1" in result.output


@pytest.mark.parametrize("duration", ["1", "31", "3600"])
def test_security_stream_cli_accepts_a_duration_inside_its_bounds(
    cli: Callable[..., Any], duration: str
) -> None:
    """The `--duration` bound of the command is 1 to 3600 seconds (#9786)."""
    result = cli("k8s", "security-stream", "--duration", duration, "--simulate")

    assert result.exit_code == 0


@pytest.mark.parametrize("duration", ["0", "3601"])
def test_security_stream_cli_refuses_a_duration_outside_its_bounds(
    cli: Callable[..., Any], duration: str
) -> None:
    result = cli("k8s", "security-stream", "--duration", duration, "--simulate")

    assert result.exit_code != 0


def test_security_stream_cli_failure_exit(
    process_fake: ProcessFake, cli: Callable[..., Any]
) -> None:
    process_fake.answer(
        lambda _call: True,
        ProcessAnswer(returncode=1, stderr="Failed to stream security events from Falco"),
    )
    result = cli("k8s", "security-stream")
    assert result.exit_code == 1
    assert "Failed to stream security events from Falco" in result.output


def test_security_stream_cli_reports_the_read_bound(
    process_fake: ProcessFake, cli: Callable[..., Any]
) -> None:
    """A read that passes its bound prints the message of the error and exits 1."""
    process_fake.answer(
        lambda _call: True,
        ProcessAnswer(
            side_effect=subprocess.TimeoutExpired(
                cmd=["kubectl", "logs"], timeout=_READ_TIMEOUT_SECONDS
            )
        ),
    )
    result = cli("k8s", "security-stream")
    assert result.exit_code == 1
    assert str(_READ_TIMEOUT_SECONDS) in result.output


def test_render_security_alerts_escapes_markup(capsys: pytest.CaptureFixture[str]) -> None:
    from devops_cli.k8s.security_stream import render_security_alerts

    alert = FalcoAlert(
        time="2026-09-16T04:00:00Z",
        rule="Rule with [markup]",
        priority="Critical",
        output="Alert containing [bold red]unescaped tags[/bold red]",
        output_fields={"test[key]": "value[with]brackets"},
        tags=["tag[one]"],
    )
    result = SecurityStreamResult(alerts=[alert], total_alerts=1)
    render_security_alerts(result)
    captured = capsys.readouterr().out
    assert "unescaped tags" in captured


def test_tally_severity_counts_canonical_ranks() -> None:
    alerts = [
        FalcoAlert(rule="r1", priority="Emergency", output="o1"),
        FalcoAlert(rule="r2", priority="Alert", output="o2"),
        FalcoAlert(rule="r3", priority="Critical", output="o3"),
        FalcoAlert(rule="r4", priority="Error", output="o4"),
        FalcoAlert(rule="r5", priority="Warning", output="o5"),
        FalcoAlert(rule="r6", priority="Notice", output="o6"),
        FalcoAlert(rule="r7", priority="Informational", output="o7"),
        FalcoAlert(rule="r8", priority="Info", output="o8"),
        FalcoAlert(rule="r9", priority="Debug", output="o9"),
    ]
    crit, warn, note = tally_severity_counts(alerts)
    assert crit == 3
    assert warn == 2
    assert note == 4
