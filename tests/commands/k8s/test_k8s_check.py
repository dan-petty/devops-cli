"""Tests for `devops k8s check` over an environment tree (#7387)."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from tests.support.fakes.process import ProcessAnswer, ProcessFake
from tests.support.k8s_commands import write_cluster_secrets


def _write_clean_tree(root: Path, *, include_llm_stack: bool = False) -> Path:
    """Create a minimal valid environment tree under `root`."""
    tree = root / "k8s"
    dashboards = tree / "monitoring" / "dashboards"
    rules = tree / "monitoring" / "rules"
    llm = tree / "llm"
    dashboards.mkdir(parents=True)
    rules.mkdir(parents=True)
    llm.mkdir(parents=True)

    write_cluster_secrets(tree)
    (llm / "values.yaml").write_text(
        "apiKey:\n  secretKeyRef:\n    name: qdrant-api-key\n    key: read-only-api-key\n",
        encoding="utf-8",
    )
    (rules / "alerts.yaml").write_text(
        "groups:\n  - name: implement\n    rules:\n      - alert: ImplementFail\n"
        '        expr: sum(increase(devops_cli_service_implement_failures_total{class="oom"}[1h])) > 0\n',
        encoding="utf-8",
    )

    panels: list[dict[str, Any]] = [
        {
            "title": "CLI commands",
            "datasource": {"type": "prometheus", "uid": "prometheus"},
            "targets": [
                {"refId": "A", "expr": "sum(increase(devops_cli_command_total[1h]))"},
                {"refId": "B", "expr": "sum(increase(devops_cli_service_jobs_total[1h]))"},
            ],
        }
    ]
    if include_llm_stack:
        llm_panels = [
            {
                "title": "GPU SM Activity and Occupancy",
                "datasource": {"type": "prometheus", "uid": "prometheus"},
                "targets": [
                    {
                        "refId": "A",
                        "expr": "avg by (hostname, gpu, modelName) (DCGM_FI_PROF_SM_ACTIVE)",
                    },
                    {
                        "refId": "B",
                        "expr": "avg by (hostname, gpu, modelName) (DCGM_FI_PROF_SM_OCCUPANCY)",
                    },
                ],
            }
        ]
        (dashboards / "llm-stack.json").write_text(
            json.dumps(
                {"uid": "llm-stack", "title": "LLM Stack", "panels": [*panels, *llm_panels]}
            ),
            encoding="utf-8",
        )
    else:
        (dashboards / "ok.json").write_text(
            json.dumps({"uid": "ok", "title": "OK", "panels": panels}),
            encoding="utf-8",
        )
    return tree


def test_k8s_check_exits_1_and_names_unsent_series_and_dashboard(
    tmp_path: Path, cli: Callable[..., Any]
) -> None:
    """Unsent `devops_cli_` series in a tree dashboard fail with dashboard path and metric."""
    tree = _write_clean_tree(tmp_path)
    bad = tree / "monitoring" / "dashboards" / "custom.json"
    bad.write_text(
        json.dumps(
            {
                "uid": "custom",
                "title": "Custom",
                "panels": [
                    {
                        "title": "Missing metric",
                        "targets": [{"refId": "A", "expr": "sum(devops_cli_missing_total)"}],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    result = cli("k8s", "check", "--k8s-dir", str(tree))

    assert result.exit_code == 1
    assert "custom.json" in result.output
    assert "devops_cli_missing_total" in result.output


def test_k8s_check_reports_unknown_failure_class(tmp_path: Path, cli: Callable[..., Any]) -> None:
    """Unknown `FailureClass` values under `monitoring/` fail with file path and class."""
    tree = _write_clean_tree(tmp_path)
    bad_rule = tree / "monitoring" / "rules" / "bad.yaml"
    bad_rule.write_text(
        "groups:\n  - name: implement\n    rules:\n      - alert: BadClass\n"
        '        expr: devops_cli_service_implement_failures_total{class="bogus_class"} > 0\n',
        encoding="utf-8",
    )

    result = cli("k8s", "check", "--k8s-dir", str(tree))

    assert result.exit_code == 1
    assert "bad.yaml" in result.output
    assert "bogus_class" in result.output


def test_k8s_check_runs_promtool_and_reports_panel_on_failure(
    tmp_path: Path, cli: Callable[..., Any], process_fake: ProcessFake
) -> None:
    """Failing `promtool test rules` prints the dashboard, panel title, and promtool output."""
    tree = _write_clean_tree(tmp_path, include_llm_stack=True)
    process_fake.answer(
        ("promtool", "test", "rules"),
        ProcessAnswer(returncode=1, stderr="FAIL: mismatch on DCGM_FI_PROF_SM_ACTIVE"),
    )

    result = cli("k8s", "check", "--k8s-dir", str(tree))

    assert result.exit_code == 1
    assert "llm-stack.json" in result.output
    assert "GPU SM Activity and Occupancy" in result.output
    assert "mismatch on DCGM_FI_PROF_SM_ACTIVE" in result.output


def test_k8s_check_reports_missing_secret_key_ref_and_all_other_findings(
    tmp_path: Path, cli: Callable[..., Any]
) -> None:
    """All four checks run before exiting 1 so both unsent metrics and Secret gaps print."""
    tree = _write_clean_tree(tmp_path)
    (tree / "monitoring" / "dashboards" / "custom.json").write_text(
        json.dumps(
            {
                "uid": "custom",
                "panels": [{"targets": [{"expr": "devops_cli_missing_total"}]}],
            }
        ),
        encoding="utf-8",
    )
    (tree / "llm" / "missing.yaml").write_text(
        "apiKey:\n  secretKeyRef:\n    name: qdrant-api-key\n    key: absent-key\n",
        encoding="utf-8",
    )

    result = cli("k8s", "check", "--k8s-dir", str(tree))

    assert result.exit_code == 1
    assert "devops_cli_missing_total" in result.output
    assert "missing.yaml" in result.output
    assert "llm/qdrant-api-key" in result.output
    assert "absent-key" in result.output


def test_k8s_check_clean_tree_exits_zero_with_no_finding_line(
    tmp_path: Path, cli: Callable[..., Any], process_fake: ProcessFake
) -> None:
    """A tree passing all checks exits 0 and prints no finding line."""
    tree = _write_clean_tree(tmp_path, include_llm_stack=True)
    process_fake.answer(
        ("promtool", "test", "rules"), ProcessAnswer(returncode=0, stdout="SUCCESS\n")
    )

    result = cli("k8s", "check", "--k8s-dir", str(tree))

    assert result.exit_code == 0, result.output
    assert "finding" not in result.output.lower()


def test_k8s_check_refuses_empty_environment_tree(
    tmp_path: Path, cli: Callable[..., Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A hollow tree without `monitoring/dashboards` or `cluster-secrets.toml` is refused."""
    monkeypatch.setenv("COLUMNS", "400")
    empty = tmp_path / "empty"
    empty.mkdir()

    result = cli("k8s", "check", "--k8s-dir", str(empty))

    assert result.exit_code != 0
    assert "monitoring/dashboards" in result.output
    assert "--k8s-dir" in result.output


def test_k8s_check_exits_1_and_names_missing_product_alert_row(
    tmp_path: Path, cli: Callable[..., Any]
) -> None:
    """Active product alerts absent from the `## Alerting` table fail `devops k8s check` (#7314)."""
    tree = _write_clean_tree(tmp_path)
    product_root = tmp_path / "product" / "devops"
    (product_root / "monitoring").mkdir(parents=True)
    (product_root / "monitoring" / "prometheus-rules-values.yaml").write_text(
        "serverFiles:\n"
        "  devops_cli_alerting_rules.yml:\n"
        "    groups:\n"
        "      - name: demo\n"
        "        rules:\n"
        "          - record: job:metric:total\n"
        "            expr: vector(1)\n"
        "          - alert: DemoDocumentedAlert\n"
        "            expr: vector(1)\n"
        "          - alert: DemoMissingAlert\n"
        "            expr: vector(1)\n",
        encoding="utf-8",
    )
    (tmp_path / "product" / "README.md").write_text(
        "# Cluster\n\n## Alerting\n\n"
        "| Alert | Fires when | For | Severity | Do this |\n"
        "| :--- | :--- | :--- | :--- | :--- |\n"
        "| `DemoDocumentedAlert` | Fires. | — | warning | Fix it. |\n",
        encoding="utf-8",
    )

    result = cli("k8s", "check", "--k8s-dir", str(tree), "--product-dir", str(product_root))

    assert (
        result.exit_code,
        "DemoMissingAlert" in result.output,
        "DemoDocumentedAlert" in result.output,
        "README.md" in result.output,
    ) == (1, True, False, True)
