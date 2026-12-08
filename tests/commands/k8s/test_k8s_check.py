"""Tests for `devops k8s check` over an environment tree (#7387)."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from devops_cli.k8s.check import check_alerting_table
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
                        "expr": ("avg by (hostname, gpu, modelName) (DCGM_FI_PROF_SM_UTIL_RATIO)"),
                    },
                    {
                        "refId": "B",
                        "expr": (
                            "avg by (hostname, gpu, modelName) (DCGM_FI_PROF_SM_OCCUPANCY_RATIO)"
                        ),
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


def test_k8s_check_reads_no_series_name_inside_a_label_name(
    tmp_path: Path, cli: Callable[..., Any]
) -> None:
    """A kube-state-metrics label name that holds `devops_cli_` is not a series name (#9078)."""
    tree = _write_clean_tree(tmp_path)
    (tree / "monitoring" / "dashboards" / "jobs.json").write_text(
        json.dumps(
            {
                "uid": "jobs",
                "title": "Jobs",
                "panels": [
                    {
                        "title": "Service jobs",
                        "targets": [
                            {
                                "refId": "A",
                                "expr": "max by (label_roadmap_devops_cli_item, "
                                "annotation_roadmap_devops_cli_branch) "
                                "(kube_job_labels * on (job_name) kube_job_annotations)",
                            },
                            {"refId": "B", "expr": "sum(devops_cli_not_sent_total)"},
                        ],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    result = cli("k8s", "check", "--k8s-dir", str(tree))

    assert result.exit_code == 1
    assert "devops_cli_not_sent_total" in result.output
    assert "devops_cli_item" not in result.output
    assert "devops_cli_branch" not in result.output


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
        ProcessAnswer(returncode=1, stderr="FAIL: mismatch on DCGM_FI_PROF_SM_UTIL_RATIO"),
    )

    result = cli("k8s", "check", "--k8s-dir", str(tree))

    assert result.exit_code == 1
    assert "llm-stack.json" in result.output
    assert "GPU SM Activity and Occupancy" in result.output
    assert "mismatch on DCGM_FI_PROF_SM_UTIL_RATIO" in result.output


def test_k8s_check_reports_a_case_that_is_not_the_query_of_its_panel(
    tmp_path: Path, cli: Callable[..., Any], process_fake: ProcessFake
) -> None:
    """A case whose `expr` is not the `expr` of its panel target is a finding that names the
    dashboard, the panel and the refId, and no promtool runs (#5085)."""
    tree = _write_clean_tree(tmp_path, include_llm_stack=True)
    (tree / "monitoring" / "dashboards" / "llm-stack.yaml").write_text(
        "tests:\n"
        "  - name: a case that drifted from its panel\n"
        "    promql_expr_test:\n"
        "      - panel: GPU SM Activity and Occupancy\n"
        "        ref_id: A\n"
        "        expr: avg by (hostname, gpu) (DCGM_FI_PROF_SM_UTIL_RATIO)\n"
        "        eval_time: 1h\n"
        "        exp_samples: []\n",
        encoding="utf-8",
    )

    result = cli("k8s", "check", "--k8s-dir", str(tree))

    assert (
        result.exit_code,
        "llm-stack.json" in result.output,
        "GPU SM Activity and Occupancy" in result.output,
        "refId A" in result.output,
        process_fake.call_count,
    ) == (1, True, True, True, 0)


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


_ALERTING_RULES = (
    "serverFiles:\n  rules.yml:\n    groups:\n      - name: demo\n        rules:\n"
    "          - alert: DemoAlert\n            expr: vector(1)\n"
)
_TABLE_HEAD = "| Alert | Fires when |\n| :--- | :--- |\n"


def _write_product(tmp_path: Path, *, rules: str | None, readme: str | None) -> Path:
    """Write a product root `tmp_path/k8s/devops` with the given rules file and `k8s/README.md`."""
    product = tmp_path / "k8s" / "devops"
    (product / "monitoring").mkdir(parents=True)
    if rules is not None:
        (product / "monitoring" / "prometheus-rules-values.yaml").write_text(
            rules, encoding="utf-8"
        )
    if readme is not None:
        (tmp_path / "k8s" / "README.md").write_text(readme, encoding="utf-8")
    return product


@pytest.mark.parametrize(
    ("rules", "readme", "expected"),
    [
        (None, None, "missing product alert rules file"),
        (_ALERTING_RULES, None, "missing k8s README Alerting table"),
        (_ALERTING_RULES, "# Cluster\n", "missing Alerting table"),
        (_ALERTING_RULES, "## Alerting\n\nNo table.\n", "missing Alerting table"),
        (_ALERTING_RULES, f"## Alerting\n\n{_TABLE_HEAD}", "missing Alerting table"),
        (_ALERTING_RULES, f"## Alerting\n\n{_TABLE_HEAD}| `Other` | Fires. |\n", "DemoAlert"),
    ],
    ids=["no-rules", "no-readme", "no-heading", "no-table", "no-body", "missing-row"],
)
def test_check_alerting_table_reports_each_gap_with_a_strict_product_root(
    tmp_path: Path, rules: str | None, readme: str | None, expected: str
) -> None:
    """A strict product root reports a missing rules file, README, table or row (#7314)."""
    product = _write_product(tmp_path, rules=rules, readme=readme)

    findings = check_alerting_table(product, root=tmp_path, require_files=True)

    assert [expected in finding for finding in findings] == [True]


def test_check_alerting_table_skips_a_missing_rules_file_by_default(tmp_path: Path) -> None:
    """Without `require_files` a product root with no rules file has nothing to check (#7314)."""
    product = _write_product(tmp_path, rules=None, readme=None)

    assert check_alerting_table(product, root=tmp_path) == []


def test_check_alerting_table_ignores_a_server_files_value_that_is_no_mapping(
    tmp_path: Path,
) -> None:
    """A `serverFiles` list holds no alert rule, so the table needs no row (#7314)."""
    product = _write_product(
        tmp_path,
        rules="serverFiles: [one]\n",
        readme=f"## Alerting\n\n{_TABLE_HEAD}| `Other` | Fires. |\n",
    )

    assert check_alerting_table(product, root=tmp_path, require_files=True) == []


def test_k8s_check_uses_the_product_root_of_this_checkout_without_product_dir(
    tmp_path: Path, cli: Callable[..., Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """From a folder that holds no product rules, `devops k8s check` checks the Alerting table of
    the checkout that ships the CLI, and the real table is complete (#7314)."""
    tree = _write_clean_tree(tmp_path)
    workdir = tmp_path / "elsewhere"
    workdir.mkdir()
    monkeypatch.chdir(workdir)

    result = cli("k8s", "check", "--k8s-dir", str(tree))

    assert (result.exit_code, "Alerting" in result.output) == (0, False)
