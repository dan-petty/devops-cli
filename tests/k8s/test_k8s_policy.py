"""Unit tests for Kubernetes admission policy validation (Kyverno & OPA)."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from devops_cli.k8s.policy import (
    parse_kyverno_output,
    parse_opa_output,
    validate_k8s_policy,
)
from tests.support.fakes.process import ProcessAnswer, ProcessFake


def test_parse_kyverno_output_empty() -> None:
    assert parse_kyverno_output("") == []
    assert parse_kyverno_output("invalid json") == []


def test_parse_kyverno_output_valid() -> None:
    sample_json = json.dumps(
        [
            {
                "policy": {"name": "disallow-privileged"},
                "rule": {"name": "check-privileged"},
                "resource": {"kind": "Pod", "name": "nginx"},
                "result": "pass",
                "message": "Resource is non-privileged",
            },
            {
                "policy": {"name": "require-labels"},
                "rule": {"name": "check-app-label"},
                "resource": {"kind": "Deployment", "name": "web"},
                "result": "fail",
                "message": "Missing app label",
            },
        ]
    )
    results = parse_kyverno_output(sample_json)
    assert len(results) == 2
    assert results[0].status == "pass"
    assert results[1].status == "fail"
    assert results[0].resource_kind == "Pod"


def test_parse_opa_output_valid() -> None:
    sample_opa = json.dumps(
        {
            "result": [
                {
                    "expressions": [
                        {
                            "value": {
                                "violation_root_user": False,
                                "violation_host_network": True,
                            }
                        }
                    ]
                }
            ]
        }
    )
    results = parse_opa_output(sample_opa)
    assert len(results) == 2
    assert results[0].status == "pass"
    assert results[1].status == "fail"


def test_validate_k8s_policy_dry_run(tmp_path: Path) -> None:
    manifest = tmp_path / "deployment.yaml"
    manifest.write_text("apiVersion: apps/v1\nkind: Deployment\n")
    report = validate_k8s_policy(manifest, dry_run=True)
    assert report.engine == "kyverno"
    assert report.passed_count == 1
    assert len(report.rule_results) == 1


def test_validate_k8s_policy_live(process_fake: ProcessFake, tmp_path: Path) -> None:
    process_fake.answer(
        lambda call: "kyverno" in call.argv[0],
        ProcessAnswer(returncode=0, stdout="[]"),
    )
    manifest = tmp_path / "deployment.yaml"
    manifest.write_text("apiVersion: apps/v1\nkind: Deployment\n")
    report = validate_k8s_policy(manifest, engine="kyverno")
    assert report.engine == "kyverno"
    assert report.failed_count == 0


def test_cli_validate_policy_dry_run(cli: Callable[..., Any]) -> None:
    result = cli("k8s", "validate-policy", "--dry-run")
    assert result.exit_code == 0
    assert "DRY_RUN" in result.output


def test_cli_validate_policy_fails_when_engine_binary_is_missing(
    cli: Callable[..., Any],
    process_fake: ProcessFake,
    tmp_path: Path,
) -> None:
    """Missing kyverno or opa binaries must fail non-zero and name the missing tool (#9854)."""
    manifest = tmp_path / "pod.yaml"
    manifest.write_text("apiVersion: v1\nkind: Pod\n")

    for engine in ("kyverno", "opa"):
        process_fake.answer(
            lambda call, eng=engine: call.argv[0] == eng,
            ProcessAnswer(
                returncode=127, stdout="", stderr=f"Executable '{engine}' not found in PATH"
            ),
        )
        result = cli("k8s", "validate-policy", str(manifest), "--engine", engine)
        assert result.exit_code != 0
        assert engine in result.output.lower()
        assert "All manifests passed" not in result.output


def test_cli_validate_policy_fails_on_engine_error_with_no_rule_results(
    cli: Callable[..., Any],
    process_fake: ProcessFake,
    tmp_path: Path,
) -> None:
    """A non-zero engine exit with no parsed rules must fail and show engine error text (#9854)."""
    manifest = tmp_path / "pod.yaml"
    manifest.write_text("apiVersion: v1\nkind: Pod\n")
    process_fake.answer(
        lambda call: call.argv[0] == "kyverno",
        ProcessAnswer(returncode=1, stdout="", stderr="error: failed to load policy"),
    )

    result = cli("k8s", "validate-policy", str(manifest), "--engine", "kyverno")

    assert result.exit_code != 0
    assert "error: failed to load policy" in result.output
    assert "All manifests passed" not in result.output


def test_cli_validate_policy_passes_with_passing_rule_and_fails_on_violation(
    cli: Callable[..., Any],
    process_fake: ProcessFake,
    tmp_path: Path,
) -> None:
    """Passing rules still exit 0 and failed rules still exit non-zero naming the rule (#9854)."""
    manifest = tmp_path / "pod.yaml"
    manifest.write_text("apiVersion: v1\nkind: Pod\n")
    passing_json = json.dumps(
        [
            {
                "policy": {"name": "disallow-privileged"},
                "rule": {"name": "check-privileged"},
                "resource": {"kind": "Pod", "name": "nginx"},
                "result": "pass",
                "message": "ok",
            }
        ]
    )
    failing_json = json.dumps(
        [
            {
                "policy": {"name": "disallow-privileged"},
                "rule": {"name": "check-privileged"},
                "resource": {"kind": "Pod", "name": "bad-pod"},
                "result": "fail",
                "message": "privileged container disallowed",
            }
        ]
    )

    process_fake.answer(
        lambda call: call.argv[0] == "kyverno",
        ProcessAnswer(returncode=0, stdout=passing_json),
    )
    ok = cli("k8s", "validate-policy", str(manifest), "--engine", "kyverno")
    assert ok.exit_code == 0
    assert "All manifests passed" in ok.output

    process_fake.answer(
        lambda call: call.argv[0] == "kyverno",
        ProcessAnswer(returncode=1, stdout=failing_json),
    )
    bad = cli("k8s", "validate-policy", str(manifest), "--engine", "kyverno")
    assert bad.exit_code != 0
    assert "check-privileged" in bad.output
