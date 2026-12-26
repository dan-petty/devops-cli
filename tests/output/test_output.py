"""Unit tests for the centralized output generation and stream management subsystem."""

from __future__ import annotations

import ast
import io
import os
from pathlib import Path
from unittest.mock import patch

import pytest
from pydantic import BaseModel
from syrupy.assertion import SnapshotAssertion

from devops_cli.ai.review_schema import Finding
from devops_cli.dry_run.models import CommandDryRunResult
from devops_cli.exceptions import SecurityError
from devops_cli.output.console import (
    escape_text,
    get_console,
    get_stderr_console,
    print_dry_run_command,
    print_dry_run_result,
    print_error,
    print_info,
    print_markdown,
    print_message,
    print_muted,
    print_panel,
    print_section,
    print_step,
    print_success,
    print_syntax,
    print_syntax_panel,
    print_table,
    print_warning,
    progress_context,
    render_dry_run_result,
    track_progress,
    write_stderr,
    write_stdout,
    write_stream,
)
from devops_cli.output.console import (
    print as devops_print,
)
from devops_cli.output.file_writer import (
    write_bytes_file,
    write_file,
    write_json_file,
    write_serialized_file,
    write_text_file,
    write_yaml_file,
)
from devops_cli.output.formatter import (
    format_code_span,
    format_duration,
    format_json,
    format_k8s_lint_table,
    format_key_value_pairs,
    format_latency,
    format_link,
    format_location,
    format_output,
    format_serialized,
    format_severity,
    format_status_badge,
    format_yaml,
    render_table,
)
from devops_cli.output.models import (
    KeyValuePayload,
    MarkdownPayload,
    MessagePayload,
    PanelPayload,
    PrintRequest,
    PrintResult,
    ProgressStep,
    RulePayload,
    StatusBadge,
    SyntaxPayload,
    TableColumn,
    TablePayload,
)
from tests.support.paths import REPO_ROOT


class SampleModel(BaseModel):
    name: str
    count: int


def test_console_instances() -> None:
    """Test standard console and stderr console instances."""
    c1 = get_console()
    assert hasattr(c1, "print")
    assert getattr(c1, "is_terminal", None) in (True, False, None)

    err1 = get_stderr_console()
    assert hasattr(err1, "print")
    assert getattr(err1, "is_terminal", None) in (True, False, None)


def test_write_stdout_and_stderr() -> None:
    """Test raw stream writing to stdout and stderr."""
    with patch("sys.stdout.write") as mock_stdout, patch("sys.stdout.flush"):
        write_stdout("hello world")
        mock_stdout.assert_called_once_with("hello world")

    with patch("sys.stderr.write") as mock_stderr, patch("sys.stderr.flush"):
        write_stderr("error diagnostic")
        mock_stderr.assert_called_once_with("error diagnostic")

    with patch("sys.stdout.write") as mock_stdout, patch("sys.stdout.flush"):
        write_stream("custom stream", stream="stdout")
        mock_stdout.assert_called_once_with("custom stream")

    with patch("sys.stderr.write") as mock_stderr, patch("sys.stderr.flush"):
        write_stream("custom err", stream="stderr")
        mock_stderr.assert_called_once_with("custom err")


def test_escape_text_and_streaming() -> None:
    """Test escape_text markup escaping and low-level streams."""
    assert escape_text("[bold red]alert[/bold red]") == r"\[bold red]alert\[/bold red]"


def test_styled_print_helpers() -> None:
    """Test styled printing functions (success, error, warning, info, muted, step)."""
    buf = io.StringIO()
    test_console = get_console(file=buf, color_system=None)

    print_success("Operation completed", console=test_console)
    print_error("Failed to connect", console=test_console)
    print_warning("High latency detected", console=test_console)
    print_info("Starting background worker", console=test_console)
    print_muted("Checking cache", console=test_console)
    print_step("Deploy stack", "k8s-prod", console=test_console)
    print_message("Raw text", level="raw", console=test_console)
    print_message("Custom prefix", level="info", prefix=">> ", console=test_console)

    output = buf.getvalue()
    assert "✓ Operation completed" in output
    assert "✗ Failed to connect" in output
    assert "! High latency detected" in output
    assert "ℹ Starting background worker" in output
    assert "Checking cache" in output
    assert "➔ Deploy stack (k8s-prod)" in output
    assert "Raw text" in output
    assert ">> Custom prefix" in output


def test_print_panel_and_table() -> None:
    """Test panel and table rendering helpers."""
    buf = io.StringIO()
    test_console = get_console(file=buf, color_system=None)

    print_panel("Important Notice", title="Alert", console=test_console)
    table = render_table("Status Overview", ["Component", "Status"], [["API", "Healthy"]])
    print_table(table, console=test_console)

    output = buf.getvalue()
    assert "Important Notice" in output
    assert "Alert" in output
    assert "API" in output
    assert "Healthy" in output


def test_unified_print_with_pydantic_models() -> None:
    """Verify unified print() function with various Pydantic payload models and PrintRequest."""
    buf = io.StringIO()
    test_console = get_console(file=buf, color_system=None)

    # 1. PrintRequest
    req = PrintRequest(content="Structured request text", level="info", prefix=True)
    res_req = devops_print(req, console=test_console)
    assert isinstance(res_req, PrintResult)
    assert res_req.success is True
    assert res_req.level == "info"

    # 2. MessagePayload
    msg_p = MessagePayload(message="Success message payload", level="success")
    res_msg = devops_print(msg_p, console=test_console)
    assert res_msg.success is True
    assert res_msg.level == "success"

    # 3. TablePayload
    tbl_p = TablePayload(
        title="Pydantic Table",
        columns=[TableColumn(header="Name"), TableColumn(header="Value")],
        rows=[["Key1", "Val1"]],
    )
    res_tbl = devops_print(tbl_p, console=test_console)
    assert res_tbl.rendered_type == "table"

    # 4. PanelPayload
    pnl_p = PanelPayload(content="Panel text inside", title="Panel Title")
    res_pnl = devops_print(pnl_p, console=test_console)
    assert res_pnl.rendered_type == "panel"

    # 5. MarkdownPayload
    md_p = MarkdownPayload(content="# Markdown Title\n- Item 1")
    res_md = devops_print(md_p, console=test_console)
    assert res_md.rendered_type == "markdown"

    # 6. KeyValuePayload
    kv_p = KeyValuePayload(title="KV Summary", items={"Cluster": "minikube", "Status": "ready"})
    res_kv = devops_print(kv_p, console=test_console)
    assert res_kv.rendered_type == "table"

    # 7. RulePayload
    rule_p = RulePayload(title="Section Divider")
    res_rule = devops_print(rule_p, console=test_console)
    assert res_rule.rendered_type == "rule"

    output = buf.getvalue()
    assert "Structured request text" in output
    assert "Success message payload" in output
    assert "Key1" in output
    assert "Val1" in output
    assert "Panel Title" in output
    assert "Markdown Title" in output
    assert "minikube" in output


def test_unified_print_with_levels_and_result() -> None:
    """Verify unified print() handles all level types, prefix styles, and returns structured PrintResult."""
    buf = io.StringIO()
    err_buf = io.StringIO()
    test_console = get_console(file=buf, color_system=None)
    err_console = get_console(file=err_buf, color_system=None)

    # Success
    r_succ = devops_print("Build successful", level="success", console=test_console)
    assert r_succ.level == "success"
    assert r_succ.stream == "stdout"

    # Warning
    r_warn = devops_print("High memory usage", level="warning", console=test_console)
    assert r_warn.level == "warning"

    # Info
    r_info = devops_print("Scanning dependencies", level="info", console=test_console)
    assert r_info.level == "info"

    # Muted
    r_muted = devops_print("Skipping cache miss", level="muted", console=test_console)
    assert r_muted.level == "muted"

    # Step
    r_step = devops_print("Compiling binaries", level="step", console=test_console)
    assert r_step.level == "step"

    # Error directed to stderr console
    r_err = devops_print("Fatal connection timeout", level="error", console=err_console)
    assert r_err.level == "error"
    assert r_err.stream == "stderr"

    out = buf.getvalue()
    err_out = err_buf.getvalue()

    assert "✓ Build successful" in out
    assert "! High memory usage" in out
    assert "ℹ Scanning dependencies" in out
    assert "Skipping cache miss" in out
    assert "➔ Compiling binaries" in out
    assert "✗ Fatal connection timeout" in err_out


def test_file_writer_atomic_text_json_yaml_bytes(tmp_path: Path) -> None:
    """Test defensive and atomic file output generation for text, JSON, YAML, and binary data."""
    # 1. Text file with nested directory creation
    text_file = tmp_path / "deep" / "nested" / "doc.txt"
    written_text = write_text_file(text_file, "Hello, DevOps!", atomic=True, mode=0o644)
    assert written_text.is_file()
    assert written_text.read_text(encoding="utf-8") == "Hello, DevOps!"

    # 1b. Non-atomic text file with mode
    text_file_non_atomic = tmp_path / "deep" / "direct.txt"
    written_direct = write_text_file(text_file_non_atomic, "Direct write", atomic=False, mode=0o600)
    assert written_direct.is_file()
    assert written_direct.read_text(encoding="utf-8") == "Direct write"

    # 2. JSON file with Pydantic model serialization
    json_file = tmp_path / "data" / "model.json"
    model = SampleModel(name="test", count=42)
    written_json = write_json_file(json_file, model, atomic=True)
    assert written_json.is_file()
    assert '"name": "test"' in written_json.read_text(encoding="utf-8")
    assert '"count": 42' in written_json.read_text(encoding="utf-8")

    # 3. YAML file with list serialization
    yaml_file = tmp_path / "configs" / "stack.yaml"
    data = [{"service": "valkey", "port": 6379}]
    written_yaml = write_yaml_file(yaml_file, data, atomic=True)
    assert written_yaml.is_file()
    assert "service: valkey" in written_yaml.read_text(encoding="utf-8")

    # 4. Binary file
    bin_file = tmp_path / "bin" / "data.bin"
    written_bin = write_bytes_file(bin_file, b"\x00\x01\x02\x03", atomic=True, mode=0o600)
    assert written_bin.is_file()
    assert written_bin.read_bytes() == b"\x00\x01\x02\x03"

    # 4b. Non-atomic binary file
    bin_file_direct = tmp_path / "bin" / "direct.bin"
    written_bin_direct = write_bytes_file(
        bin_file_direct, b"\x04\x05\x06", atomic=False, mode=0o644
    )
    assert written_bin_direct.is_file()
    assert written_bin_direct.read_bytes() == b"\x04\x05\x06"

    # 5. General write_file auto dispatch
    auto_json = tmp_path / "auto.json"
    written_auto_json = write_file(auto_json, {"key": "val"})
    assert written_auto_json.is_file()
    assert '"key": "val"' in written_auto_json.read_text(encoding="utf-8")

    auto_yaml = tmp_path / "auto.yaml"
    written_auto_yaml = write_file(auto_yaml, {"key": "val"})
    assert written_auto_yaml.is_file()
    assert "key: val" in written_auto_yaml.read_text(encoding="utf-8")

    # 6. base_dir boundary validation
    with pytest.raises(SecurityError, match="escapes allowed base directory"):
        write_file(tmp_path.parent / "escape.txt", "data", base_dir=tmp_path)


def test_a_write_that_fails_keeps_the_old_file_and_leaves_no_partial_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A full disk or a refused rename stops the write after the partial file exists (#11660)."""
    target = tmp_path / "folder" / "kept.json"
    write_text_file(target, "old")

    def refuse(*_: object) -> None:
        raise OSError("no space left on device")

    monkeypatch.setattr(os, "replace", refuse)
    with pytest.raises(OSError, match="no space left"):
        write_text_file(target, "new")

    assert [(path.name, path.read_text()) for path in target.parent.iterdir()] == [
        ("kept.json", "old")
    ]


def test_format_location_canonical_syntax() -> None:
    """Test format_location adhering to filename.ext:n-n canonical location standard."""
    assert format_location("src/main.py", 10, 20) == "src/main.py:10-20"
    assert format_location("src/main.py", 15, 15) == "src/main.py:15"
    assert format_location("src/main.py", 15) == "src/main.py:15"
    assert format_location("src/main.py") == "src/main.py"


def test_format_output_serializers() -> None:
    """Test format_output dispatcher and direct format_json / format_yaml helpers."""
    data = {"status": "ok", "code": 200}
    json_str = format_output(data, "json")
    assert isinstance(json_str, str)
    assert '"status": "ok"' in json_str
    assert format_json(data) == json_str

    yaml_str = format_output(data, "yaml")
    assert isinstance(yaml_str, str)
    assert "status: ok" in yaml_str
    assert format_yaml(data) == yaml_str

    ser_str = format_serialized({"key": "val"}, format_type="yaml")
    assert "key: val" in ser_str

    ser_json_file = write_serialized_file(
        "out_ser.json", [{"a": 1}], format_type="json", atomic=False
    )
    assert ser_json_file.exists()
    ser_json_file.unlink(missing_ok=True)


def test_rich_formatters() -> None:
    """Test format_status_badge, format_link, format_duration, format_latency, format_severity, format_code_span, format_key_value_pairs."""
    # 1. Status badge
    assert format_status_badge(True) == "[status.ok]Active[/status.ok]"
    assert format_status_badge(False) == "[status.error]Disabled[/status.error]"
    assert format_status_badge(True, label="Connected") == "[status.ok]Connected[/status.ok]"
    assert (
        format_status_badge("warn", label="Warning State")
        == "[status.warn]Warning State[/status.warn]"
    )

    # 2. Hyperlinks
    assert (
        format_link("http://localhost:3200")
        == "[link=http://localhost:3200]http://localhost:3200[/link]"
    )
    assert (
        format_link("http://localhost:3200", "Tempo") == "[link=http://localhost:3200]Tempo[/link]"
    )

    # 3. Durations & Latency
    assert format_duration(0.0) == "0.00s"
    assert format_duration(-5.0) == "0.00s"
    assert format_duration(0.0005) == "500\u00b5s"
    assert format_duration(0.05) == "50.0ms"
    assert format_duration(2.5) == "2.50s"
    assert format_duration(7.37) == "7.37s"
    assert format_duration(9.94) == "9.94s"
    assert format_duration(10.0) == "10s"
    assert format_duration(10.4) == "10s"
    assert format_duration(10.6) == "11s"
    assert format_duration(12.55) == "13s"
    assert format_duration(45.73) == "46s"
    assert format_duration(55.0) == "55s"
    assert format_duration(59.4) == "59s"
    assert format_duration(59.9) == "1m"
    assert format_duration(60.0) == "1m"
    assert format_duration(65.0) == "1m 5s"
    assert format_duration(92.27) == "1m 32s"
    assert format_duration(120.0) == "2m"
    assert format_duration(163.37) == "2m 43s"
    assert format_duration(166.68) == "2m 47s"
    assert format_duration(3600.0) == "1h"
    assert format_duration(3665.0) == "1h 1m 5s"
    assert format_duration(86400.0) == "1d"
    assert format_duration(90060.0) == "1d 1h 1m"
    assert format_duration(92.27, precision=1) == "1m 32.3s"
    assert format_duration(92.27, precision=0) == "1m 32s"
    # Boundary carrying tests (prevent "1m 60s", "59m 60s" etc.)
    assert format_duration(59.96, precision=0) == "1m"
    assert format_duration(59.96, precision=1) == "1m"
    assert format_duration(119.6, precision=0) == "2m"
    assert format_duration(119.96, precision=1) == "2m"
    assert format_duration(3599.96, precision=1) == "1h"
    assert format_duration(86399.96, precision=0) == "1d"
    assert format_latency(12.34) == "12.3ms"

    # 4. Severity & Code span
    assert format_severity("CRITICAL") == "[sev.critical]CRITICAL[/sev.critical]"
    assert format_severity("high") == "[sev.high]HIGH[/sev.high]"
    assert format_severity("medium") == "[sev.medium]MEDIUM[/sev.medium]"
    assert format_severity("low") == "[sev.low]LOW[/sev.low]"
    assert format_severity("clean") == "[status.ok]CLEAN[/status.ok]"
    assert format_code_span("my-service") == "[code]my-service[/code]"

    # 5. Bytes and Timestamp age
    from devops_cli.output import format_bytes, format_timestamp_age

    assert format_bytes(0) == "0.0 B"
    assert format_bytes(1536) == "1.5 KB"
    assert format_bytes(5_242_880) == "5.0 MB"
    assert format_bytes(10_737_418_240) == "10.0 GB"
    assert format_timestamp_age("invalid") == "—"

    # 6. Key-value pairs
    pairs = format_key_value_pairs({"key": "val", "count": 5})
    assert pairs == [["key", "val"], ["count", "5"]]


def test_output_pydantic_models() -> None:
    """Test TablePayload, KeyValuePayload, StatusBadge, PanelPayload, MarkdownPayload, SyntaxPayload, RulePayload, ProgressStep."""
    # 1. StatusBadge
    badge = StatusBadge(status=True, label="Online")
    assert badge.render() == "[status.ok]Online[/status.ok]"
    assert str(badge) == "[status.ok]Online[/status.ok]"

    badge_warn = StatusBadge(status="warn", label="Degraded")
    assert badge_warn.render() == "[status.warn]Degraded[/status.warn]"

    # 2. KeyValuePayload
    kv = KeyValuePayload(title="Summary", items={"Region": "us-east-1", "Pods": 4})
    tbl_payload = kv.to_table_payload()
    assert tbl_payload.title == "Summary"
    assert len(tbl_payload.rows) == 2

    # 3. TablePayload & TableColumn
    table_p = TablePayload(
        title="Services",
        columns=[
            TableColumn(header="Name", style="cyan"),
            TableColumn(header="Port", justify="right"),
        ],
        rows=[["api", 8080], ["valkey", 6379]],
    )
    rich_table = table_p.render()
    assert rich_table.title == "Services"

    # 4. format_output with TablePayload and BaseModel list
    formatted_table = format_output(table_p, "table")
    assert formatted_table.title == "Services"

    models_list = [SampleModel(name="Worker 1", count=10), SampleModel(name="Worker 2", count=20)]
    auto_table = format_output(models_list, "table", title="Workers")
    assert auto_table.title == "Workers"

    # 5. print_table directly with TablePayload and KeyValuePayload
    buf = io.StringIO()
    test_console = get_console(file=buf, color_system=None)
    print_table(table_p, console=test_console)
    print_table(kv, console=test_console)
    output = buf.getvalue()
    assert "Services" in output
    assert "Worker" not in output
    assert "Summary" in output

    # 6. PanelPayload, MarkdownPayload, SyntaxPayload, RulePayload, ProgressStep
    buf2 = io.StringIO()
    test_console2 = get_console(file=buf2, color_system=None)

    panel_p = PanelPayload(content="Important text", title="Notice", subtitle="Footer")
    assert panel_p.render() is not None
    print_panel(panel_p, console=test_console2)

    md_p = MarkdownPayload(content="# Markdown Title\nSome body text.")
    assert md_p.render() is not None
    print_markdown(md_p, console=test_console2)

    syn_p = SyntaxPayload(code="x = 42", language="python")
    assert syn_p.render() is not None
    print_syntax(syn_p, console=test_console2)
    print_syntax_panel(syn_p, title="Python Code", console=test_console2)

    rule_p = RulePayload(title="Section Divider", style="green")
    assert rule_p.render() is not None
    print_section(rule_p, console=test_console2)

    step = ProgressStep(description="Syncing...", completed=50.0, total=100.0)
    assert step.completed == 50.0

    output2 = buf2.getvalue()
    assert "Important text" in output2
    assert "Markdown Title" in output2
    assert "Section Divider" in output2


def test_progress_tracking_and_context() -> None:
    """Test track_progress generator and progress_context manager."""
    buf = io.StringIO()
    c = get_console(file=buf, color_system=None)

    items = [1, 2, 3]
    collected = list(track_progress(items, description="Looping", console=c))
    assert collected == [1, 2, 3]

    with progress_context("Testing progress", total=50.0, console=c) as update_fn:
        update_fn("Step 1", 25.0)
        update_fn("Step 2", 50.0)


def test_progress_context_multi_stage() -> None:
    """Test progress_context with multi_stage=True transitions across sequential tasks."""
    buf = io.StringIO()
    c = get_console(file=buf, color_system=None)

    with progress_context(
        "Scanning files...", total=100.0, console=c, multi_stage=True
    ) as update_fn:
        update_fn("Scanning files (50/100)", 50.0)
        update_fn("Scanning files (100/100)", 100.0)
        update_fn("Embedding code (0/200)", 0.0)
        update_fn("Embedding code (100/200)", 50.0)
        update_fn("Embedding code (200/200)", 100.0)
        update_fn("Embedding docs (10/50)", 20.0)

    output = buf.getvalue()
    assert ("Scanning files" in output, "Embedding code" in output) == (True, True)


def test_dry_run_printers() -> None:
    """Test print_dry_run_command, print_dry_run_result, and render_dry_run_result."""
    buf = io.StringIO()
    c = get_console(file=buf, color_system=None)

    print_dry_run_command(["git", "checkout", "main"], cwd="/app", delegated=False, console=c)
    print_dry_run_command("docker build -t app .", delegated=True, console=c)

    res_model = CommandDryRunResult(command="k8s apply", action="deploy", target="prod")
    print_dry_run_result(res_model, console=c)
    print_dry_run_result('{"raw": "json"}', console=c)
    print_dry_run_result({"dict_key": "val"}, console=c)

    res_rendered = render_dry_run_result(
        "tf apply", action="infra", target="vpc", details={"tier": 1}, console=c
    )
    assert res_rendered.command == "tf apply"

    output = buf.getvalue()
    assert "git checkout main" in output
    assert "docker build -t app ." in output
    assert "k8s apply" in output
    assert "tf apply" in output


def test_render_table_key_value_payload() -> None:
    """KeyValuePayload formats as a two-column Key/Value table."""
    kv = KeyValuePayload(title="Metrics", items={"QPS": 100})
    t1 = render_table(kv)
    assert t1.title == "Metrics"
    assert len(t1.columns) == 2


def test_render_table_column_tuple_specs() -> None:
    """render_table supports column tuples specifying width and justify."""
    t2 = render_table("Table", [("Col1", 20), ("Col2", "center"), ("Col3",)], [["A", "B", "C"]])
    assert t2 is not None
    assert t2.title == "Table"
    assert len(t2.columns) == 3


def test_format_output_payload_table_dispatch() -> None:
    """format_output dispatches TablePayload and KeyValuePayload to table rendering."""
    table_p = TablePayload(title="Payload", columns=["C1"], rows=[["V1"]])
    t3 = format_output(table_p, "table")
    assert t3.title == "Payload"

    kv = KeyValuePayload(title="Metrics", items={"QPS": 100})
    t4 = format_output(kv, "table")
    assert t4.title == "Metrics"


def test_format_output_unknown_format_fallback() -> None:
    """format_output with unknown format string falls back to string representation."""
    raw_fallback = format_output("fallback string", "unknown_fmt")
    assert "fallback string" in raw_fallback


def test_format_output_table_payload_and_pydantic_list() -> None:
    """Test format_output with to_table_payload and Pydantic model lists."""
    from pydantic import BaseModel

    from devops_cli.output.formatter import format_output, render_table
    from devops_cli.output.models import TableColumn, TablePayload

    class DummyModel(BaseModel):
        name: str
        count: int

    items = [DummyModel(name="test1", count=10), DummyModel(name="test2", count=20)]
    table_rendered = format_output(items, format_type="table", title="Dummy Items")
    assert table_rendered.title == "Dummy Items"

    class PayloadContainer:
        def to_table_payload(self) -> TablePayload:
            return TablePayload(
                title="Container Table",
                columns=[TableColumn(header="Col1")],
                rows=[["val1"]],
            )

    container = PayloadContainer()
    container_table = format_output(container, format_type="table")
    assert container_table.title == "Container Table"

    direct_table = render_table(container)
    assert direct_table.title == "Container Table"


def test_format_repo_map_text() -> None:
    """Test format_repo_map_text utility."""
    from devops_cli.ai.repomap import FileMapNode, SymbolNode
    from devops_cli.output import format_repo_map_text

    nodes = [
        FileMapNode(
            path="src/main.py",
            line_count=20,
            symbols=[
                SymbolNode(
                    name="App",
                    kind="class",
                    docstring="Main app class",
                    line_number=1,
                    children=[
                        SymbolNode(
                            name="run", kind="method", signature="(self) -> None", line_number=5
                        )
                    ],
                ),
                SymbolNode(
                    name="helper",
                    kind="function",
                    signature="() -> int",
                    docstring="Helper doc",
                    line_number=10,
                ),
            ],
        )
    ]
    rendered = format_repo_map_text(nodes)
    assert "src/main.py (20 lines):" in rendered
    assert "class App:" in rendered
    assert "# Main app class" in rendered
    assert "def run(self) -> None" in rendered
    assert "def helper() -> int" in rendered
    assert "# Helper doc" in rendered


# Inspects src files directly (sees mutmut mutants in mutants/).
@pytest.mark.mutation_skip
def test_rich_imports_confined_to_output_submodule(
    parsed_source_trees: dict[Path, ast.Module],
) -> None:
    """Verify that all direct imports of the 'rich' package are strictly confined to src/devops_cli/output/."""
    src_dir = REPO_ROOT / "src" / "devops_cli"
    output_dir = src_dir / "output"

    violations: list[str] = []
    for py_file, tree in parsed_source_trees.items():
        if py_file.is_relative_to(output_dir):
            continue

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                violations.extend(
                    f"{py_file.relative_to(src_dir)}: import {alias.name}"
                    for alias in node.names
                    if alias.name == "rich" or alias.name.startswith("rich.")
                )
            elif isinstance(node, ast.ImportFrom) and (
                node.module == "rich" or (node.module and node.module.startswith("rich."))
            ):
                violations.append(f"{py_file.relative_to(src_dir)}: from {node.module} import ...")

    assert not violations, "Direct 'rich' imports found outside 'output' submodule:\n" + "\n".join(
        violations
    )


def test_print_key_values_and_renderable() -> None:
    """Test print_key_values and objects with .render() method."""
    from devops_cli.output.console import print as devops_print
    from devops_cli.output.console import print_key_values

    # Test print_key_values
    print_key_values("Test Summary", {"Key1": "Val1", "Key2": "Val2"})
    print_key_values("List Summary", [("A", "1"), ("B", "2")])

    # Test object with .render() method
    class CustomRenderable:
        def render(self) -> str:
            return "Custom Rendered Content"

    res = devops_print(CustomRenderable())
    assert res.success is True
    assert res.rendered_type == "renderable"


def test_print_syntax_and_raw_panel() -> None:
    """Test print with syntax highlighting and raw panel title."""
    from devops_cli.output.console import print as devops_print

    # Syntax without title
    res1 = devops_print("def hello(): pass", language="python")
    assert res1.success is True
    assert res1.rendered_type == "syntax"

    # Syntax with title (syntax_panel)
    res2 = devops_print("def world(): pass", language="python", title="Python Code")
    assert res2.success is True
    assert res2.rendered_type == "syntax_panel"

    # Raw level with title creates panel
    res3 = devops_print("raw content block", title="Raw Title", level="raw")
    assert res3.success is True
    assert res3.rendered_type == "panel"


def test_sanitize_command_args_masking() -> None:
    """Test command argument masking for credentials and tokens."""
    from devops_cli.output.console import _sanitize_command_args_for_display

    cmd = [
        "devops",
        "--password",
        "secret-pass-123",
        "-p",
        "another-secret",
        "--token=ghp_secretTokenVal",
        "--api-key",
        "key-456",
        "--other-arg",
        "safe-value",
    ]
    sanitized = _sanitize_command_args_for_display(cmd)
    assert sanitized[0] == "devops"
    assert sanitized[1] == "--password"
    assert sanitized[2] == "<masked>"
    assert sanitized[3] == "-p"
    assert sanitized[4] == "<masked>"
    assert sanitized[5] == "--token=<masked>"
    assert sanitized[6] == "--api-key"
    assert sanitized[7] == "<masked>"
    assert sanitized[8] == "--other-arg"
    assert sanitized[9] == "safe-value"


def test_print_panel_fallback_on_exception(capsys: pytest.CaptureFixture[str]) -> None:
    """Test print_panel fallback to rich Text when initial panel render raises."""
    from devops_cli.output.console import print_panel

    class FailingRenderable:
        def __rich__(self) -> None:
            raise TypeError("Cannot render as rich object")

    # Should not raise; catches exception and renders via fallback Text
    print_panel(FailingRenderable(), title="Fallback Panel")
    assert "Fallback Panel" in capsys.readouterr().out


def test_is_markdown_syntax_detection() -> None:
    """Verify is_markdown_syntax accurately detects Markdown syntax elements and ignores plain text."""
    from devops_cli.output.console import is_markdown_syntax

    # Plain text / empty
    assert not is_markdown_syntax("")
    assert not is_markdown_syntax("   ")
    assert not is_markdown_syntax("Hello, how can I help you today?")
    assert not is_markdown_syntax("Check cluster status with devops k8s status.")
    assert not is_markdown_syntax("Variable snake_case_name and kebab-case are not markdown.")

    # Fenced code blocks
    assert is_markdown_syntax("```bash\ndevops k8s pods\n```")
    assert is_markdown_syntax("~~~python\nprint(1)\n~~~")

    # Inline code
    assert is_markdown_syntax("Run `devops k8s pods` to see pod states.")

    # Headers
    assert is_markdown_syntax("# Heading 1")
    assert is_markdown_syntax("## Heading 2\nBody content")
    assert is_markdown_syntax("### Step 3: Deploy")

    # Unordered lists
    assert is_markdown_syntax("- First point\n- Second point")
    assert is_markdown_syntax("* Asterisk point")
    assert is_markdown_syntax("+ Plus point")

    # Ordered lists
    assert is_markdown_syntax("1. First step\n2. Second step")

    # Blockquotes
    assert is_markdown_syntax("> This is a quoted note.")

    # Tables
    assert is_markdown_syntax("| Col 1 | Col 2 |\n|---|---|")

    # Bold / Italic
    assert is_markdown_syntax("This is **critical** to configure.")
    assert is_markdown_syntax("This is __important__.")

    # Links
    assert is_markdown_syntax("See [documentation](https://example.com) for details.")
    assert is_markdown_syntax("![Image](https://example.com/logo.png)")

    # Horizontal rules
    assert is_markdown_syntax("---\nNext section")
    assert is_markdown_syntax("***")


def test_render_chat_response_plain_and_markdown() -> None:
    """Verify render_chat_response outputs plain text and Rich Markdown appropriately."""
    from io import StringIO

    from rich.console import Console

    from devops_cli.output.console import render_chat_response

    # 1. Plain text response
    plain_buf = StringIO()
    plain_console = Console(file=plain_buf, force_terminal=False)
    render_chat_response("Hello, I am the DevSecOps Architect.", console=plain_console)
    plain_out = plain_buf.getvalue()
    assert "Hello, I am the DevSecOps Architect." in plain_out

    # 2. Markdown response
    md_buf = StringIO()
    md_console = Console(file=md_buf, force_terminal=False)
    md_input = "Here is the solution:\n```bash\ndevops k8s pods\n```\n- Point 1\n- Point 2"
    render_chat_response(md_input, console=md_console)
    md_out = md_buf.getvalue()
    assert "Here is the solution:" in md_out
    assert "devops k8s pods" in md_out
    assert "Point 1" in md_out

    # 3. Empty or whitespace response
    empty_buf = StringIO()
    empty_console = Console(file=empty_buf, force_terminal=False)
    render_chat_response("   \n\t  ", console=empty_console)
    assert empty_buf.getvalue() == ""


def test_print_step_escapes_markup() -> None:
    """Verify print with level='step' escapes markup tags in content and detail."""
    from io import StringIO

    from rich.console import Console

    from devops_cli.output.console import print as d_print

    buf = StringIO()
    test_console = Console(file=buf, force_terminal=True)
    d_print(
        "[bold red]injected[/bold red]", level="step", detail="[dim]tag[/dim]", console=test_console
    )
    out = buf.getvalue()
    assert "[bold red]injected[/bold red]" in out
    assert "[dim]tag[/dim]" in out
    # Verify that ANSI color escape sequences for red and dim are NOT applied to the escaped text
    assert "\x1b[31m" not in out
    assert "\x1b[1;31m" not in out
    assert "\x1b[2m" not in out


def test_print_safe_escapes_markup_across_levels() -> None:
    """Verify print_safe escapes Rich markup in content and details across all levels."""
    from io import StringIO

    from rich.console import Console

    from devops_cli.output.console import print as d_print
    from devops_cli.output.console import print_safe

    for lvl in ("error", "warning", "info", "success", "muted"):
        buf = StringIO()
        test_console = Console(file=buf, force_terminal=True)
        print_safe("[bold red]injected[/bold red]", level=lvl, console=test_console)
        out = buf.getvalue()
        assert "[bold red]injected[/bold red]" in out
        # Rich should not have styled "injected" as a separate red token
        assert "\x1b[1;31minjected\x1b[0m" not in out

    # Verify print with safe=True on table rendering
    buf_tbl = StringIO()
    test_console_tbl = Console(file=buf_tbl, force_terminal=True)
    d_print(
        columns=["[bold red]Col[/bold red]"],
        rows=[["[dim]val[/dim]"]],
        console=test_console_tbl,
        safe=True,
    )
    tbl_out = buf_tbl.getvalue()
    assert "[bold red]Col[/bold red]" in tbl_out
    assert "[dim]val[/dim]" in tbl_out


@pytest.mark.parametrize("level", ["raw", "success", "error", "warning", "info", "muted", "step"])
def test_a_message_wider_than_the_console_reaches_the_terminal_as_one_line(level: str) -> None:
    """Rich would break it at a space, and a reader copying the command would get two lines."""
    from rich.console import Console

    from devops_cli.output.console import print as d_print

    buf = io.StringIO()
    message = "Keyring left locked; run `devops devcontainer unlock-keyring`."

    d_print(message, level=level, console=Console(file=buf, color_system=None, width=40))

    out = buf.getvalue()
    assert (out.count("\n"), "`devops devcontainer unlock-keyring`" in out) == (1, True)


def test_format_link_and_badges_escape_markup() -> None:
    """Verify format_link and format_status_badge escape Rich markup characters."""
    from devops_cli.output.formatters.scalars import format_link, format_status_badge

    link = format_link("http://example.com/[id]?a=1", text="[bold]Click Here[/bold]")
    assert r"\[bold]Click Here\[/bold]" in link
    assert r"http://example.com/\[id]?a=1" in link

    badge = format_status_badge("ok", label="[bold]Status: OK[/bold]")
    assert r"\[bold]Status: OK\[/bold]" in badge


def test_the_kube_linter_table_names_each_check(
    snapshot: SnapshotAssertion, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A kube-linter title is `[<check>] <message>`; the table prints the check, not a tag.

    The test builds its own console, so the colour mode and the width of the shell do not
    reach the table. It sets the two variables that made the table wrap, so it proves the
    isolation on every run.
    """
    from rich.console import Console

    from devops_cli.output import ensure_output_theme

    monkeypatch.setenv("FORCE_COLOR", "1")
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    finding = Finding(
        severity="MEDIUM",
        location="k8s/cloudflared/deployment.yaml:Deployment/cloudflared/cloudflared",
        title="[no-anti-affinity] object has 2 replicas but does not specify inter pod "
        "anti-affinity",
    )
    buf = io.StringIO()

    ensure_output_theme(
        Console(file=buf, color_system=None, width=300, force_terminal=False)
    ).print(format_k8s_lint_table([finding], "deployment.yaml").render())

    assert "[no-anti-affinity] object has 2 replicas" in buf.getvalue()
    assert buf.getvalue() == snapshot


def test_table_payload_render_honors_header_options() -> None:
    """Verify TablePayload.render honors show_header and header_style."""
    from devops_cli.output.models import TablePayload

    payload_custom = TablePayload(
        title="Custom Header",
        columns=["Name", "Value"],
        rows=[["A", "1"]],
        show_header=False,
        header_style="italic yellow",
    )
    tbl = payload_custom.render()
    assert (tbl.show_header, tbl.header_style) == (False, "italic yellow")

    payload_default = TablePayload(
        title="Default Header",
        columns=["Name", "Value"],
        rows=[["B", "2"]],
    )
    tbl_default = payload_default.render()
    assert (tbl_default.show_header, tbl_default.header_style) == (True, "bold")


# =============================================================================
# Terminal capability negotiation
# =============================================================================


def test_a_customised_console_still_negotiates_colour(monkeypatch) -> None:
    """`color_system=None` is not "unspecified" to Rich; it means no colour at all.

    The wrapper defaulted to it, so every caller passing `file=` or `force_terminal=`
    silently lost colour -- the opposite of negotiating a terminal's capabilities. The
    suite runs under `NO_COLOR=1` and `TERM=dumb`, so this test has to describe a terminal
    that can show colour before it can tell whether the wrapper would use it.
    """
    import io

    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setenv("TERM", "xterm-256color")
    buf = io.StringIO()
    get_console(file=buf, force_terminal=True).print("[red]x[/red]")
    assert "\x1b[31m" in buf.getvalue()


def test_a_caller_can_still_ask_for_no_colour() -> None:
    """Plain text is what the assertions in this suite are written against."""
    import io

    buf = io.StringIO()
    get_console(file=buf, force_terminal=True, color_system=None).print("[red]x[/red]")
    assert buf.getvalue() == "x\n"


def test_no_color_suppresses_styling(monkeypatch) -> None:
    """`NO_COLOR` is honoured because the wrapper leaves the decision to Rich."""
    import io

    monkeypatch.setenv("NO_COLOR", "1")
    buf = io.StringIO()
    get_console(file=buf, force_terminal=True).print("[red]x[/red]")
    assert "\x1b[" not in buf.getvalue()


def test_a_non_terminal_destination_gets_no_escapes() -> None:
    """Redirecting output to a file must not write escape sequences into it."""
    import io

    buf = io.StringIO()
    get_console(file=buf).print("[red]x[/red]")
    assert "\x1b[" not in buf.getvalue()


# =============================================================================
# Output format serialization
# =============================================================================


def test_the_same_payload_renders_in_either_format() -> None:
    """A format is a representation of one result, not a different result."""
    import json

    import yaml

    from devops_cli.output.serialization import serialize

    payload = {"name": "qdrant", "ports": [6333, 6334], "ready": True}
    assert json.loads(serialize(payload, "json")) == yaml.safe_load(serialize(payload, "yaml"))


def test_yaml_output_is_portable_rather_than_python_tagged() -> None:
    """`yaml.dump` tags anything it does not recognise with a Python constructor.

    An enum came out as `!!python/object/apply:...`, which `yaml.safe_load` refuses to
    read, so the YAML was unusable by any consumer that is not this interpreter.
    """
    import enum

    import yaml

    from devops_cli.output.serialization import serialize

    class State(enum.StrEnum):
        QUIESCED = "quiesced"

    rendered = serialize({"state": State.QUIESCED}, "yaml")
    assert yaml.safe_load(rendered) == {"state": "quiesced"}


def test_both_formats_agree_on_values_json_has_to_coerce(tmp_path: Path) -> None:
    """Paths, datetimes and enums must not differ between the two representations."""
    import datetime
    import json

    import yaml

    from devops_cli.output.serialization import serialize

    payload = {
        "path": tmp_path / "x",
        "when": datetime.datetime(2026, 9, 22, tzinfo=datetime.UTC),
    }
    assert json.loads(serialize(payload, "json")) == yaml.safe_load(serialize(payload, "yaml"))


def test_a_pydantic_model_serializes_without_the_caller_unwrapping_it() -> None:
    """Commands each remembered whether their own result needed `model_dump()` first."""
    import json

    from pydantic import BaseModel

    from devops_cli.output.serialization import serialize

    class Result(BaseModel):
        name: str
        count: int

    assert json.loads(serialize(Result(name="a", count=2), "json")) == {"name": "a", "count": 2}


def test_an_object_exposing_to_dict_serializes_too() -> None:
    """The other convention in this codebase; both reach the same join point."""
    import json

    from devops_cli.output.serialization import serialize

    class Report:
        def to_dict(self) -> dict[str, int]:
            return {"failures": 0}

    assert json.loads(serialize(Report(), "json")) == {"failures": 0}


def test_yml_is_accepted_as_yaml() -> None:
    """Both spellings are in common use and neither should be a usage error."""
    from devops_cli.output.serialization import normalize_format

    assert normalize_format("yml") == "yaml"


def test_an_unknown_format_is_refused_rather_than_falling_back() -> None:
    """A misspelled format that quietly produced a table would hand a parser a table.

    The failure then surfaces wherever that output is consumed, not where it was asked for.
    """
    import pytest

    from devops_cli.exceptions.validation import ValidationError
    from devops_cli.output.serialization import normalize_format

    with pytest.raises(ValidationError) as raised:
        normalize_format("toml")
    assert raised.value.error_code == "VALIDATION_ERROR"


def test_asking_for_both_formats_is_refused() -> None:
    """Only one representation can be written; a precedence rule would hide the mistake."""
    import pytest

    from devops_cli.exceptions.validation import ValidationError
    from devops_cli.output.serialization import resolve_format

    with pytest.raises(ValidationError) as raised:
        resolve_format(json_output=True, yaml_output=True)
    assert raised.value.error_code == "VALIDATION_ERROR"

    with pytest.raises(ValidationError, match="Conflicting format options"):
        resolve_format("yaml", json_output=True)

    with pytest.raises(ValidationError, match="Conflicting format options"):
        resolve_format("json", yaml_output=True)


def test_no_flag_means_the_human_readable_default() -> None:
    """The table is what a person at a terminal asked for by not asking for anything."""
    from devops_cli.output.serialization import resolve_format

    assert (
        resolve_format(),
        resolve_format("table"),
        resolve_format("table", json_output=True),
        resolve_format("json"),
        resolve_format("yaml"),
        resolve_format("yml"),
    ) == ("table", "table", "json", "json", "yaml", "yaml")


def test_cli_help_panel_renders_at_conftest_width_under_github_actions(monkeypatch) -> None:
    """With GITHUB_ACTIONS=true in the environment, CliRunner renders help at conftest width (#1041)."""
    import typer.rich_utils
    from typer.testing import CliRunner

    from devops_cli.main import app

    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    result = CliRunner().invoke(app, ["--help"])
    lines = [line for line in result.output.splitlines() if line.strip()]

    assert (
        result.exit_code,
        typer.rich_utils.FORCE_TERMINAL is False,
        max(len(line) for line in lines),
        any(len(line) > 80 for line in lines),
    ) == (0, True, 250, True)


def _leading_text(node: ast.expr) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr) and node.values:
        first = node.values[0]
        if isinstance(first, ast.Constant) and isinstance(first.value, str):
            return first.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _leading_text(node.left)
    return None


def _call_prefix_violation(
    node: ast.Call,
    prefix_map: dict[str, tuple[str, ...]],
) -> str | None:
    func_name = None
    if isinstance(node.func, ast.Name):
        func_name = node.func.id
    elif isinstance(node.func, ast.Attribute):
        func_name = node.func.attr

    if func_name not in prefix_map or not node.args:
        return None

    prefix_kw = next((kw for kw in node.keywords if kw.arg == "prefix"), None)
    if (
        prefix_kw is not None
        and isinstance(prefix_kw.value, ast.Constant)
        and prefix_kw.value.value is False
    ):
        return None

    text = _leading_text(node.args[0])
    if text is None:
        return None

    stripped = text.lstrip()
    forbidden = prefix_map[func_name]
    if any(stripped.startswith(pfx) for pfx in forbidden):
        return f"{func_name} called with duplicate prefix: {text!r}"
    return None


# Parses source files under src to verify leveled print prefixes.
@pytest.mark.mutation_skip
def test_leveled_print_calls_do_not_duplicate_level_prefixes(
    parsed_source_trees: dict[Path, ast.Module],
) -> None:
    """Verify that no leveled print call starts with the prefix symbol added by the function (#2261)."""
    src_dir = REPO_ROOT / "src" / "devops_cli"
    prefix_map: dict[str, tuple[str, ...]] = {
        "print_success": ("✓",),
        "print_error": ("✗",),
        "print_warning": ("!",),
        "print_info": ("ℹ",),
        "print_step": ("➔",),
    }

    violations: list[str] = []
    for py_file, tree in sorted(parsed_source_trees.items()):
        if not py_file.is_relative_to(src_dir):
            continue

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            violation = _call_prefix_violation(node, prefix_map)
            if violation is not None:
                rel_path = py_file.relative_to(REPO_ROOT)
                violations.append(f"{rel_path}:{node.lineno}: {violation}")

    assert not violations, "Found leveled print calls with duplicate prefixes:\n" + "\n".join(
        violations
    )


def test_formatters_emit_theme_roles_without_raw_color_markup() -> None:
    """Output panels, scalars, and tables resolve every branch using semantic theme roles."""
    from types import SimpleNamespace

    from devops_cli.output.formatters.panels import format_finding_panel
    from devops_cli.output.formatters.scalars import (
        format_finding_status_badge,
        format_review_recommendation,
    )
    from devops_cli.output.formatters.tables import (
        format_benchmark_leaderboard_table,
        format_dependencies_table,
        format_k8s_contexts_table,
        format_k8s_policy_table,
        format_review_findings_table,
    )

    finding = SimpleNamespace(
        severity="UNKNOWN",
        status="OTHER",
        verified=False,
        mitigated=False,
        title="Sample [title]",
        location="src/app.py:1",
        description="desc",
        fix="fix",
        references=["https://example.com/ref"],
    )
    panel = format_finding_panel(finding, finding_index=2)
    assert panel.border_style == "status.info"
    assert "[bold][status.info]" in str(panel.title)
    assert "[muted]References:" in panel.content

    assert format_finding_status_badge("unmapped") == "[muted]? UNVERIFIED[/muted]"
    assert format_review_recommendation("comment") == "[bold][muted]COMMENT[/muted][/bold]"

    findings_table = format_review_findings_table([finding])
    assert "[sev.info]UNKNOWN[/sev.info]" in findings_table.rows[0][0]

    deps_table = format_dependencies_table([SimpleNamespace(severity="UNKNOWN", name="pkg")])
    assert "[status.ok]UNKNOWN[/status.ok]" in deps_table.rows[0][0]

    leaderboard = format_benchmark_leaderboard_table(
        SimpleNamespace(
            leaderboard=[
                SimpleNamespace(model="m1", self_preference_bias=-6.0),
                SimpleNamespace(model="m2", self_preference_bias=16.0),
            ]
        )
    )
    assert "[status.ok]-6.0%[/status.ok] (strict)" in leaderboard.rows[0][-1]
    assert "[status.error]+16.0%[/status.error] (inflated)" in leaderboard.rows[1][-1]

    contexts_table = format_k8s_contexts_table([SimpleNamespace(name="ctx-a")], active_name="ctx-a")
    assert contexts_table.rows == [["[status.ok]●[/status.ok]", "ctx-a", "", ""]]

    policy_table = format_k8s_policy_table(
        SimpleNamespace(
            engine="kyverno",
            rule_results=[
                SimpleNamespace(
                    policy_name="p",
                    rule_name="r",
                    resource_kind="Pod",
                    resource_name="n",
                    status="pass",
                    message="ok",
                )
            ],
        )
    )
    assert policy_table.rows[0][3] == "[status.ok]pass[/status.ok]"


def test_the_policy_table_shows_a_rule_text_with_brackets_as_it_is() -> None:
    """A policy violation message that holds `[/x]` renders as the policy engine wrote it, and
    Rich raises no markup error (#11462)."""
    from types import SimpleNamespace

    from rich.console import Console

    from devops_cli.output.console import ensure_output_theme
    from devops_cli.output.formatters.tables import format_k8s_policy_table

    payload = format_k8s_policy_table(
        SimpleNamespace(
            engine="kyverno",
            rule_results=[
                SimpleNamespace(
                    policy_name="require-label",
                    rule_name="[r]",
                    resource_kind="Pod",
                    resource_name="bad",
                    status="fail",
                    message="disallow [/x] label",
                )
            ],
        )
    )
    buf = io.StringIO()

    ensure_output_theme(Console(file=buf, width=120, color_system=None)).print(payload.render())

    rendered = buf.getvalue()
    assert "disallow [/x] label" in rendered
    assert "[r]" in rendered


def test_a_console_does_not_read_force_color_from_the_shell() -> None:
    """The test session strips `FORCE_COLOR` so Rich consoles never enter 80x25 dumb-terminal
    mode from the outer shell environment (#8584)."""
    from rich.console import Console

    assert Console(file=io.StringIO()).is_terminal is False


def test_table_column_overflow_defaults_to_ellipsis_and_supports_fold() -> None:
    """`TableColumn` defaults to `ellipsis` and forwards `overflow="fold"` through both
    `TablePayload.render()` and `render_table()` (#9823)."""
    from rich.console import Console

    from devops_cli.output.console import ensure_output_theme

    long_address = 'module.repository["github-workflows"].github_repository.this'
    default_col = TableColumn(header="Address", style="accent")
    assert default_col.overflow == "ellipsis"

    default_buf = io.StringIO()
    default_console = ensure_output_theme(Console(width=80, file=default_buf, color_system=None))
    default_console.print(
        render_table(
            title="Default",
            columns=[default_col, "Changed Attributes", "Result"],
            rows=[[long_address, "vulnerability_alerts", "drift"]],
        )
    )
    assert "…" in default_buf.getvalue()

    payload = TablePayload(title="Folded")
    payload.add_column("Address", style="accent", overflow="fold")
    payload.add_column("Changed Attributes")
    payload.add_column("Result")
    payload.add_row(long_address, "vulnerability_alerts", "drift")

    fold_payload_buf = io.StringIO()
    ensure_output_theme(Console(width=80, file=fold_payload_buf, color_system=None)).print(
        payload.render()
    )
    assert "…" not in fold_payload_buf.getvalue()
    assert payload.render().columns[0].overflow == "fold"

    fold_table_buf = io.StringIO()
    ensure_output_theme(Console(width=80, file=fold_table_buf, color_system=None)).print(
        render_table(
            title="Folded",
            columns=[
                TableColumn(header="Address", style="accent", overflow="fold"),
                "Changed Attributes",
                "Result",
            ],
            rows=[[long_address, "vulnerability_alerts", "drift"]],
        )
    )
    assert "…" not in fold_table_buf.getvalue()
