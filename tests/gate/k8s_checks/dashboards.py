"""The product dashboards folder `k8s/devops/dashboards` builds, and Grafana can keep each of
its dashboards (#7290).

The environment repository takes the folder as a remote base at a release tag, and no
kustomization of this repository reaches it, so a build of `k8s/devops` does not show that it
builds. Grafana keeps one dashboard for each uid. The checks read file names and uids, never a
panel value.
"""

from __future__ import annotations

import json

from devops_cli.grafana import (
    lint_dashboard_files,
    load_dashboard,
    validate_declared_metrics,
    validate_roadmap_pipeline_dashboard,
)
from tests.gate.k8s_render import applied_documents
from tests.support.paths import REPO_ROOT

DASHBOARDS_DIR = REPO_ROOT / "k8s" / "devops" / "dashboards"


def check_the_dashboards_folder_builds_one_config_map_of_every_dashboard_file() -> None:
    """The kustomization of the folder builds, and its ConfigMap holds each JSON file of the
    folder, so a renamed, missing or unlisted dashboard file fails here and not in the build of
    the environment repository."""
    (config_map,) = applied_documents(DASHBOARDS_DIR)
    files = sorted(path.name for path in DASHBOARDS_DIR.glob("*.json"))

    assert files != []
    assert sorted(config_map["data"]) == files


def check_no_two_product_dashboards_share_a_uid_or_fail_the_linter() -> None:
    """The dashboard linter accepts the files of the folder together, so no uid is in two of
    them: Grafana would keep only one of the two."""
    reports = lint_dashboard_files(sorted(DASHBOARDS_DIR.glob("*.json")))
    errors = [
        f"{report.source_file}: {issue.message}" for report in reports for issue in report.errors
    ]

    assert errors == []


def check_product_dashboards_declare_metrics_and_pipeline_rules() -> None:
    """Every product dashboard names only declared metrics and satisfies pipeline rules."""
    errors: list[str] = []
    for path in sorted(DASHBOARDS_DIR.glob("*.json")):
        dashboard = load_dashboard(json.loads(path.read_text(encoding="utf-8")))
        found = (
            validate_roadmap_pipeline_dashboard(dashboard)
            if path.name == "roadmap-pipeline.json"
            else validate_declared_metrics(dashboard)
        )
        errors.extend(f"{path.name}: {issue}" for issue in found)

    assert errors == []


def check_ai_spend_and_rag_dashboards_follow_step_and_gateway_counters() -> None:
    """AI spend request/token bars follow 1h step via gateway counters, slot wait is removed,
    and devops-ai-rag spend panels read litellm_spend_metric_total (#5922)."""
    ai_spend = json.loads((DASHBOARDS_DIR / "ai-spend.json").read_text(encoding="utf-8"))
    by_title = {p.get("title"): p for p in ai_spend.get("panels", []) if p.get("title")}

    tokens_panel = by_title["Tokens per hour"]
    requests_panel = by_title["Requests per hour"]
    rag = json.loads((DASHBOARDS_DIR / "devops-ai-rag.json").read_text(encoding="utf-8"))
    rag_by_title = {p.get("title"): p for p in rag.get("panels", []) if p.get("title")}

    tokens_expr = tokens_panel["targets"][0]["expr"]
    requests_expr = requests_panel["targets"][0]["expr"]
    rag_range_expr = rag_by_title["Spend: AI spend in the range"]["targets"][0]["expr"]
    rag_day_expr = rag_by_title["Spend: AI spend in the last day"]["targets"][0]["expr"]
    rag_hourly_expr = rag_by_title["Spend: hourly AI spend by server"]["targets"][0]["expr"]

    assert (
        tokens_panel.get("interval"),
        tokens_panel["fieldConfig"]["defaults"]["custom"].get("drawStyle"),
        "litellm_total_tokens_metric_total[$__interval]" in tokens_expr,
        'provider!="gateway"' in tokens_expr,
        requests_panel.get("interval"),
        requests_panel["fieldConfig"]["defaults"]["custom"].get("drawStyle"),
        "litellm_proxy_total_requests_metric_total" in requests_expr
        and "[$__interval]" in requests_expr,
        'provider!="gateway"' in requests_expr,
        "Ollama Slot Wait by Priority (p95)" in by_title,
        "litellm_spend_metric_total" in rag_range_expr,
        'provider!="gateway"' in rag_range_expr,
        "litellm_spend_metric_total" in rag_day_expr,
        "litellm_spend_metric_total" in rag_hourly_expr,
    ) == (
        "1h",
        "bars",
        True,
        True,
        "1h",
        "bars",
        True,
        True,
        False,
        True,
        True,
        True,
        True,
    )
