"""The file and the line that a Trivy misconfiguration keeps, from the report to the scan report.

One rule in two files is two findings. The location names the file and its start line, and the
fingerprint of each finding keeps the file, so `deduplicate` drops neither (#7875).
"""

from __future__ import annotations

from typing import Any

from devops_cli.security.normalization import deduplicate, normalize_results
from devops_cli.security.trivy import parse_trivy_json


def _result(target: str, rule_id: str, start_line: int | None = None) -> dict[str, Any]:
    """One result of a `trivy config` report for `target`, with its start line when it has one."""
    misconfiguration: dict[str, Any] = {
        "ID": rule_id,
        "Title": "Default service account should not be used",
        "Severity": "MEDIUM",
        "Resolution": "Set automountServiceAccountToken to false",
    }
    if start_line is not None:
        misconfiguration["CauseMetadata"] = {"StartLine": start_line}
    return {"Target": target, "Misconfigurations": [misconfiguration]}


def test_one_rule_in_two_files_gives_one_finding_for_each_file() -> None:
    """A fix in one manifest must not move the finding of the rule to the next manifest."""
    findings = parse_trivy_json(
        {"Results": [_result("a.yaml", "KSV-0020", 12), _result("b.yaml", "KSV-0020", 30)]}
    )

    assert [finding.location for finding in findings] == ["a.yaml:12", "b.yaml:30"]


def test_a_misconfiguration_keeps_the_start_line_that_trivy_gives_it() -> None:
    """The alert of a misconfiguration points at the line that Trivy names."""
    findings = parse_trivy_json({"Results": [_result("k8s/app.yaml", "KSV-0020", 12)]})

    assert [finding.location for finding in findings] == ["k8s/app.yaml:12"]


def test_a_misconfiguration_with_no_start_line_keeps_its_target() -> None:
    """Trivy writes no `CauseMetadata` for a file that holds no line, and the file is enough."""
    findings = parse_trivy_json({"Results": [_result("Dockerfile", "DS-0002")]})

    assert [finding.location for finding in findings] == ["Dockerfile"]


def test_the_scan_report_keeps_one_result_for_each_file_that_fails_one_rule() -> None:
    """Two files that fail one rule are two results with two fingerprints and two paths."""
    findings = parse_trivy_json(
        {"Results": [_result("a.yaml", "KSV-0020", 12), _result("b.yaml", "KSV-0020", 30)]}
    )

    kept = deduplicate(normalize_results({"trivy-config": findings}))

    assert [finding.path for finding in kept] == ["a.yaml", "b.yaml"]
    assert len({finding.fingerprint for finding in kept}) == 2
