"""Checks of the product alert tables and their `Do this` steps (#5471)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml
from markdown_it import MarkdownIt
from markdown_it.tree import SyntaxTreeNode

from tests.support.paths import REPO_ROOT

K8S_README = REPO_ROOT / "k8s" / "README.md"
CLUSTER_DOC = REPO_ROOT / "docs" / "CLUSTER.md"
PRODUCT_RULES_VALUES = K8S_README.parent / "devops" / "monitoring" / "prometheus-rules-values.yaml"


def parse_alert_tables(
    text: str, heading: str, *, heading_tag: str
) -> list[tuple[list[str], list[tuple[str, ...]]]]:
    """Return `(headers, body_rows)` for each GFM table in the `heading_tag` == `heading` section."""
    nodes = SyntaxTreeNode(MarkdownIt("commonmark").enable("table").parse(text)).children
    stop_tags = {"h1", "h2"} if heading_tag == "h2" else {"h1", "h2", "h3"}
    tables: list[tuple[list[str], list[tuple[str, ...]]]] = []
    for index, node in enumerate(nodes):
        if node.tag == heading_tag and node.children and node.children[0].content == heading:
            for section_node in nodes[index + 1 :]:
                if section_node.tag in stop_tags:
                    break
                if section_node.type != "table":
                    continue
                head = next(n for n in section_node.children if n.type == "thead")
                body = next(n for n in section_node.children if n.type == "tbody")
                headers = [cell.children[0].content.strip() for cell in head.children[0].children]
                rows = [
                    tuple(cell.children[0].content.strip() for cell in row.children)
                    for row in body.children
                ]
                tables.append((headers, rows))
    return tables


def documented_alert_tables() -> list[tuple[str, list[str], list[tuple[str, ...]]]]:
    """Return all documented product alert tables across `k8s/README.md` and `docs/CLUSTER.md`."""
    readme_tables = parse_alert_tables(
        K8S_README.read_text(encoding="utf-8"), "Alerting", heading_tag="h2"
    )
    cluster_tables = parse_alert_tables(
        CLUSTER_DOC.read_text(encoding="utf-8"), "Alerts", heading_tag="h3"
    )
    return [
        *[("k8s/README.md", headers, rows) for headers, rows in readme_tables],
        *[("docs/CLUSTER.md", headers, rows) for headers, rows in cluster_tables],
    ]


def product_rule_files(path: Path = PRODUCT_RULES_VALUES) -> dict[str, dict[str, Any]]:
    """Return each rule file in `serverFiles` of `path` that defines groups."""
    loaded: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    server_files: dict[str, Any] = loaded["serverFiles"]
    return {key: rules for key, rules in server_files.items() if (rules or {}).get("groups")}


def do_this_column_gaps(
    tables: list[tuple[str, list[str], list[tuple[str, ...]]]],
) -> list[str]:
    """Return descriptions of tables missing a `Do this` column or rows with an empty step."""
    gaps: list[str] = []
    for doc_name, headers, rows in tables:
        if "Do this" not in headers:
            gaps.append(f"{doc_name}: alert table header lacks a 'Do this' column: {headers}")
            continue
        col = headers.index("Do this")
        for cells in rows:
            step = cells[col].strip() if col < len(cells) else ""
            if not step or step == "—":
                gaps.append(f"{doc_name}: row {cells[0]} has an empty 'Do this' cell")
    return gaps


def missing_do_this_alerts(
    rules_files: dict[str, dict[str, Any]],
    tables: list[tuple[str, list[str], list[tuple[str, ...]]]],
) -> list[str]:
    """Return product alert names that lack a table row with a non-empty `Do this` cell (#5471)."""
    covered: dict[str, bool] = {}
    for _, headers, rows in tables:
        if "Do this" not in headers:
            continue
        col = headers.index("Do this")
        for cells in rows:
            step = cells[col].strip() if col < len(cells) else ""
            has_step = bool(step and step != "—")
            for alert_name in re.findall(r"`([A-Za-z0-9_]+)`", cells[0]):
                covered[alert_name] = covered.get(alert_name, False) or has_step
    product_alerts = [
        str(rule["alert"])
        for rules in rules_files.values()
        for group in (rules or {}).get("groups", [])
        for rule in group.get("rules", [])
        if "alert" in rule
    ]
    return [name for name in product_alerts if not covered.get(name, False)]


def check_each_alert_row_has_a_non_empty_do_this_step() -> None:
    """Every alert table in `k8s/README.md` and `docs/CLUSTER.md` holds a `Do this` column and
    each row gives a non-empty action step (#5471)."""
    tables = documented_alert_tables()
    assert len(tables) >= 3
    assert "k8s/README.md" in {doc_name for doc_name, _, _ in tables}
    assert do_this_column_gaps(tables) == []


def check_every_product_alert_rule_has_a_do_this_row() -> None:
    """Every alert rule in `k8s/devops/monitoring/prometheus-rules-values.yaml` has a row with a
    non-empty `Do this` step (#5471)."""
    assert missing_do_this_alerts(product_rule_files(), documented_alert_tables()) == []
