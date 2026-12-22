"""Tests for scanner ignore expiry detection and reporting (#8318)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from typer.testing import CliRunner

from devops_cli.commands.scan import app as scan_app
from tests.support.fakes.scanners import ScannerFake
from tests.support.fakes.tool_executor import ToolAnswer

TODAY = datetime(2026, 12, 5, 12, 0, tzinfo=UTC).date()
# The scanners whose ignore files the malformed-entry test writes (#8749, #8989).
_MALFORMED_TREE_SCANNERS = frozenset({"trivy-config", "osv-scanner", "str"})


def test_lists_entry_ending_in_3_days_and_excludes_4_days(tmp_path: Path) -> None:
    from devops_cli.security.ignore_expiry import evaluate_ignore_expiry

    in_3_days = (TODAY + timedelta(days=3)).isoformat()
    in_4_days = (TODAY + timedelta(days=4)).isoformat()
    (tmp_path / ".trivyignore.yaml").write_text(
        "misconfigurations:\n"
        "  - id: KSV-0013\n"
        f"    expired_at: {in_3_days}\n"
        "    statement: Untagged image (#7778)\n"
        "  - id: KSV-0020\n"
        f"    expired_at: {in_4_days}\n"
        "    statement: Later expiry (#7779)\n",
        encoding="utf-8",
    )

    report = evaluate_ignore_expiry(tmp_path, scanners={"trivy-config"}, today=TODAY)

    assert report.exit_code == 0
    assert len(report.lines) == 1
    assert "KSV-0013" in report.lines[0]
    assert in_3_days in report.lines[0]
    assert "#7778" in report.lines[0]
    assert "KSV-0020" not in "\n".join(report.lines)


def test_exits_1_when_entry_ends_within_1_day_and_has_not_ended(tmp_path: Path) -> None:
    from devops_cli.security.ignore_expiry import evaluate_ignore_expiry

    tomorrow = (TODAY + timedelta(days=1)).isoformat()
    (tmp_path / ".trivyignore.yaml").write_text(
        "misconfigurations:\n"
        "  - id: KSV-0013\n"
        f"    expired_at: {tomorrow}\n"
        "    statement: Expiring tomorrow (#7778)\n",
        encoding="utf-8",
    )

    report = evaluate_ignore_expiry(tmp_path, scanners={"trivy-config"}, today=TODAY)

    assert report.exit_code == 1
    assert len(report.lines) == 1
    assert "KSV-0013" in report.lines[0]
    assert tomorrow in report.lines[0]


def test_exits_1_when_entry_has_ended(tmp_path: Path) -> None:
    from devops_cli.security.ignore_expiry import evaluate_ignore_expiry

    yesterday = (TODAY - timedelta(days=1)).isoformat()
    (tmp_path / ".trivyignore.yaml").write_text(
        "misconfigurations:\n"
        "  - id: KSV-0013\n"
        f"    expired_at: {yesterday}\n"
        "    statement: Already ended (#7778)\n",
        encoding="utf-8",
    )

    report = evaluate_ignore_expiry(tmp_path, scanners={"trivy-config"}, today=TODAY)

    assert report.exit_code == 1
    assert len(report.lines) == 1
    assert "KSV-0013" in report.lines[0]
    assert yesterday in report.lines[0]


def test_reads_osv_toml_and_custom_ignore_yaml_files(tmp_path: Path) -> None:
    from devops_cli.security.ignore_expiry import evaluate_ignore_expiry

    in_2_days = (TODAY + timedelta(days=2)).isoformat()
    (tmp_path / "osv-scanner.toml").write_text(
        "[[IgnoredVulns]]\n"
        'id = "GHSA-xxxx"\n'
        f'effectiveUntil = "{in_2_days}T00:00:00Z"\n'
        'reason = "no fix (#1234)"\n',
        encoding="utf-8",
    )
    (tmp_path / "secrets-ignore.yaml").write_text(
        f"  - id: SECRET-1\n    expired_at: {in_2_days}\n    statement: tracked (#5678)\n",
        encoding="utf-8",
    )

    report = evaluate_ignore_expiry(tmp_path, scanners={"osv-scanner", "secrets"}, today=TODAY)

    joined = "\n".join(report.lines)
    assert report.exit_code == 0
    assert len(report.lines) == 2
    assert "GHSA-xxxx" in joined
    assert "#1234" in joined
    assert "SECRET-1" in joined
    assert "#5678" in joined
    assert in_2_days in joined


def test_reads_trivyignore_vulnerabilities_section_and_missing_issue_shows_none(
    tmp_path: Path,
) -> None:
    from devops_cli.security.ignore_expiry import evaluate_ignore_expiry

    in_2_days = (TODAY + timedelta(days=2)).isoformat()
    (tmp_path / ".trivyignore.yaml").write_text(
        "vulnerabilities:\n"
        "  - id: CVE-2026-1\n"
        f"    expired_at: {in_2_days}\n"
        "    statement: tracked (#1234)\n"
        "  - id: CVE-2026-2\n"
        f"    expired_at: {in_2_days}\n"
        "    statement: no issue reference\n",
        encoding="utf-8",
    )

    report = evaluate_ignore_expiry(tmp_path, scanners={"trivy-config"}, today=TODAY)

    assert report.exit_code == 0
    assert len(report.lines) == 2
    assert "CVE-2026-1" in report.lines[0]
    assert "#1234" in report.lines[0]
    assert "CVE-2026-2" in report.lines[1]
    assert "none" in report.lines[1]


def test_reads_read_only_ignore_files_without_writing(tmp_path: Path) -> None:
    from devops_cli.security.ignore_expiry import evaluate_ignore_expiry

    in_2_days = (TODAY + timedelta(days=2)).isoformat()
    trivy_file = tmp_path / ".trivyignore.yaml"
    osv_file = tmp_path / "osv-scanner.toml"
    trivy_file.write_text(
        f"misconfigurations:\n  - id: KSV-0001\n    expired_at: {in_2_days}\n    statement: (#1)\n",
        encoding="utf-8",
    )
    osv_file.write_text(
        f'[[IgnoredVulns]]\nid = "GHSA-1"\neffectiveUntil = "{in_2_days}T00:00:00Z"\nreason = "(#2)"\n',
        encoding="utf-8",
    )
    trivy_file.chmod(0o444)
    osv_file.chmod(0o444)

    report = evaluate_ignore_expiry(tmp_path, scanners={"trivy-config", "osv-scanner"}, today=TODAY)

    assert report.exit_code == 0
    assert len(report.lines) == 2


def test_scan_report_renders_expiring_ignores_and_exits_1_for_urgent(
    tmp_path: Path, scanner_fake: ScannerFake
) -> None:
    scanner_fake.script("trivy", ToolAnswer(stdout='{"Results": []}'))
    urgent_date = datetime.now(UTC).date().isoformat()
    (tmp_path / ".trivyignore.yaml").write_text(
        "misconfigurations:\n"
        "  - id: KSV-9999\n"
        f"    expired_at: {urgent_date}\n"
        "    statement: Urgent expiry (#9001)\n",
        encoding="utf-8",
    )

    result = CliRunner().invoke(scan_app, ["report", "--scanner", "trivy-config", str(tmp_path)])

    assert result.exit_code == 1
    assert "Ignore entries ending soon" in result.output
    assert "KSV-9999" in result.output
    assert "#9001" in result.output


def test_scan_report_json_includes_expiring_ignores(
    tmp_path: Path, scanner_fake: ScannerFake
) -> None:
    scanner_fake.script("trivy", ToolAnswer(stdout='{"Results": []}'))
    in_2_days = (datetime.now(UTC).date() + timedelta(days=2)).isoformat()
    (tmp_path / ".trivyignore.yaml").write_text(
        f'misconfigurations:\n  - id: KSV-8888\n    expired_at: "{in_2_days}"\n    statement: 42\n',
        encoding="utf-8",
    )

    result = CliRunner().invoke(
        scan_app, ["report", "--scanner", "trivy-config", "--format", "json", str(tmp_path)]
    )

    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert payload["expiring_ignores"] == [
        {
            "finding_id": "KSV-8888",
            "expires_on": in_2_days,
            "issue": "none",
            "source": ".trivyignore.yaml",
            "days_left": 2,
            "urgent": False,
        }
    ]


def test_handles_missing_target_and_malformed_or_distant_entries(tmp_path: Path) -> None:
    from devops_cli.security.ignore_expiry import evaluate_ignore_expiry

    missing = tmp_path / "does-not-exist"
    assert (
        evaluate_ignore_expiry(missing, scanners=_MALFORMED_TREE_SCANNERS, today=TODAY).entries
        == ()
    )

    (tmp_path / "str-ignore.yaml").write_text('"not-a-list-or-dict"\n', encoding="utf-8")
    (tmp_path / ".trivyignore.yaml").write_text(
        "misconfigurations:\n"
        "  - id: BAD-EMPTY\n"
        '    expired_at: ""\n'
        "  - id: BAD-NUM\n"
        "    expired_at: 123\n"
        "  - id: BAD-TEXT\n"
        '    expired_at: "not-a-date"\n'
        "  - id: TIMESTAMP-1\n"
        f"    expired_at: {TODAY.isoformat()}T01:00:00+00:00\n"
        "    statement: (#77)\n",
        encoding="utf-8",
    )
    in_5_days = (TODAY + timedelta(days=5)).isoformat()
    (tmp_path / "osv-scanner.toml").write_text(
        'IgnoredVulns = ["bad-entry"]\n',
        encoding="utf-8",
    )
    assert (
        len(
            evaluate_ignore_expiry(tmp_path, scanners=_MALFORMED_TREE_SCANNERS, today=TODAY).entries
        )
        == 1
    )

    (tmp_path / "osv-scanner.toml").write_text(
        f'[[IgnoredVulns]]\nid = "GHSA-FAR"\neffectiveUntil = "{in_5_days}"\nreason = "(#99)"\n',
        encoding="utf-8",
    )
    report = evaluate_ignore_expiry(tmp_path, scanners=_MALFORMED_TREE_SCANNERS, today=TODAY)
    assert [e.finding_id for e in report.entries] == ["TIMESTAMP-1"]
    assert report.exit_code == 1


def test_the_ignore_file_table_names_the_config_scan_for_the_trivy_yaml_file() -> None:
    """`.trivyignore.yaml` maps to `trivy-config` only (#8989)."""
    from devops_cli.security.ignore_expiry import _IGNORE_FILE_SCANNERS

    trivy_rows = [row for row in _IGNORE_FILE_SCANNERS if row[0] == ".trivyignore.yaml"]
    assert trivy_rows == [(".trivyignore.yaml", "trivy-config")]


def test_uv_audit_ignore_expiry_reads_comment_dates_from_pyproject(tmp_path: Path) -> None:
    """`[tool.uv.audit]` entries with `Expires YYYY-MM-DD` comments are reported (#10970)."""
    from devops_cli.security.ignore_expiry import evaluate_ignore_expiry

    soon = (TODAY + timedelta(days=2)).isoformat()
    urgent = (TODAY + timedelta(days=1)).isoformat()
    far = (TODAY + timedelta(days=10)).isoformat()
    (tmp_path / "pyproject.toml").write_text(
        "[project]\nname = 'demo'\n\n"
        "[tool.uv.audit]\n"
        "ignore-until-fixed = [\n"
        f"    # pkg 1.0.0 (#10969). Expires {soon}.\n"
        '    "GHSA-SOON-0001",\n'
        f"    # other 2.0.0 (#10999). Expires {far}.\n"
        '    "GHSA-FAR-0002",\n'
        "]\n"
        "ignore = [\n"
        f'    "GHSA-URG-0003",  # legacy (#10888). Expires: {urgent}\n'
        "]\n",
        encoding="utf-8",
    )

    report = evaluate_ignore_expiry(tmp_path, scanners={"osv-scanner"}, today=TODAY)
    assert [(e.finding_id, e.issue, e.source, e.is_urgent) for e in report.entries] == [
        ("GHSA-URG-0003", "#10888", "pyproject.toml:tool.uv.audit", True),
        ("GHSA-SOON-0001", "#10969", "pyproject.toml:tool.uv.audit", False),
    ]
    assert report.exit_code == 1


def test_scan_report_with_trivy_config_names_the_near_expiry_entry(
    tmp_path: Path, scanner_fake: ScannerFake
) -> None:
    """`scan report --scanner trivy-config` reads `.trivyignore.yaml` and exits 1 (#8989)."""
    scanner_fake.script("trivy", ToolAnswer(stdout='{"Results": []}'))
    tomorrow = (datetime.now(UTC).date() + timedelta(days=1)).isoformat()
    (tmp_path / ".trivyignore.yaml").write_text(
        "misconfigurations:\n"
        "  - id: KSV-9999\n"
        f"    expired_at: {tomorrow}\n"
        "    statement: Expiring tomorrow (#9001)\n",
        encoding="utf-8",
    )

    result = CliRunner().invoke(scan_app, ["report", "--scanner", "trivy-config", str(tmp_path)])

    assert (
        result.exit_code,
        "KSV-9999" in result.output,
        tomorrow in result.output,
        "#9001" in result.output,
    ) == (1, True, True, True)


def test_scan_report_with_trivy_names_no_near_expiry_trivy_yaml_entry(
    tmp_path: Path, scanner_fake: ScannerFake
) -> None:
    """`scan report --scanner trivy` ignores `.trivyignore.yaml` and exits 0 (#8989)."""
    scanner_fake.script("trivy", ToolAnswer(stdout='{"Results": []}'))
    tomorrow = (datetime.now(UTC).date() + timedelta(days=1)).isoformat()
    (tmp_path / ".trivyignore.yaml").write_text(
        "misconfigurations:\n"
        "  - id: KSV-9999\n"
        f"    expired_at: {tomorrow}\n"
        "    statement: Expiring tomorrow (#9001)\n",
        encoding="utf-8",
    )

    result = CliRunner().invoke(scan_app, ["report", "--scanner", "trivy", str(tmp_path)])

    assert (
        result.exit_code,
        "Ignore entries ending soon" in result.output,
        "KSV-9999" in result.output,
    ) == (0, False, False)
