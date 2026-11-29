"""Environment tree product-code checks (#7387)."""

from __future__ import annotations

import json
import re
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Final

import yaml

from devops_cli.core.process import run_subprocess
from devops_cli.exceptions import ToolExecutionError
from devops_cli.k8s.cluster_secrets import check_secret_key_refs, load_cluster_secrets_table
from devops_cli.k8s.environment import EnvironmentTree
from devops_cli.prometheus.dashboard_queries import promtool_file_for_dashboard
from devops_cli.roadmap.failure import FAILURE_CLASS_VALUES, failure_class_values
from devops_cli.telemetry.instruments import sent_series

SERIES_NAME_PATTERN: Final[re.Pattern[str]] = re.compile(r"devops_cli_[a-z0-9_]+")
ENVIRONMENT_DASHBOARD_NAMES: Final[tuple[str, ...]] = ("llm-stack", "devops-roadmap-service")
_CASE_DIR: Final[Path] = Path(__file__).parent / "dashboard_queries"


def _display_path(path: Path, root: Path | None) -> str:
    """Return `path` relative to `root` when under `root`, else `str(path)`."""
    if root is not None:
        try:
            return path.relative_to(root).as_posix()
        except ValueError:
            pass
    return str(path)


def _is_loki_node(node: dict[str, Any]) -> bool:
    """Return True when `node` belongs to a Loki log query rather than Prometheus."""
    ds = node.get("datasource")
    return (isinstance(ds, dict) and ds.get("type") == "loki") or node.get("type") == "logs"


def extract_expressions(node: Any, *, skip_loki: bool = False) -> Iterator[str]:
    """Yield every string value under key `expr` in a parsed JSON or YAML node."""
    if isinstance(node, dict):
        if skip_loki and _is_loki_node(node):
            return
        expr = node.get("expr")
        if isinstance(expr, str):
            yield expr
        for value in node.values():
            yield from extract_expressions(value, skip_loki=skip_loki)
    elif isinstance(node, list):
        for value in node:
            yield from extract_expressions(value, skip_loki=skip_loki)


def check_dashboard_series(dashboards_dir: Path, *, root: Path | None = None) -> list[str]:
    """Report each `devops_cli_` series queried by a dashboard that no product metric sends."""
    known = sent_series()
    findings: list[str] = []
    for path in sorted(dashboards_dir.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        unsent = sorted(
            {
                match
                for expr in extract_expressions(data, skip_loki=True)
                for match in SERIES_NAME_PATTERN.findall(expr)
            }
            - known
        )
        if unsent:
            findings.append(
                f"{_display_path(path, root)}: queries unsent devops-cli metric(s): {', '.join(unsent)}"
            )
    return findings


def _load_monitoring_documents(path: Path) -> list[Any]:
    """Parse a JSON or multi-document YAML file into loaded Python values."""
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".json":
        return [json.loads(text)]
    if path.suffix in {".yaml", ".yml"}:
        return list(yaml.safe_load_all(text))
    return []


def _unknown_classes_in_file(path: Path, *, root: Path | None = None) -> list[str]:
    """Return finding strings for any unknown failure class in one monitoring file."""
    label = _display_path(path, root)
    return [
        f"{label}: unknown failure class {value!r}"
        for doc in _load_monitoring_documents(path)
        for expr in extract_expressions(doc)
        for value in failure_class_values(expr)
        if value not in FAILURE_CLASS_VALUES
    ]


def check_failure_classes(monitoring_dir: Path, *, root: Path | None = None) -> list[str]:
    """Report any `class` label value matched on implement failures outside `FailureClass`."""
    if not monitoring_dir.is_dir():
        return []
    findings: list[str] = []
    for path in sorted(monitoring_dir.rglob("*")):
        if path.is_file() and path.suffix in {".json", ".yaml", ".yml"}:
            findings.extend(_unknown_classes_in_file(path, root=root))
    return findings


def _case_panels(case_file: dict[str, Any]) -> list[str]:
    """Collect unique panel titles referenced by a dashboard promtool case file."""
    seen: dict[str, None] = {}
    for group in case_file.get("tests", []):
        for case in group.get("promql_expr_test", []):
            panel = case.get("panel")
            if isinstance(panel, str):
                seen.setdefault(panel, None)
    return list(seen)


def _run_dashboard_promtool(
    name: str, dashboard_path: Path, case_path: Path, *, root: Path | None = None
) -> str | None:
    """Evaluate one dashboard's promtool unit tests and return a failure string or None."""
    dashboard = json.loads(dashboard_path.read_text(encoding="utf-8"))
    case_file: dict[str, Any] = yaml.safe_load(case_path.read_text(encoding="utf-8"))
    display = _display_path(dashboard_path, root)
    panels = ", ".join(_case_panels(case_file)) or name
    try:
        unit_doc = promtool_file_for_dashboard(name, case_file, dashboard)
    except ValueError as exc:
        return f"{display} ({panels}): {exc}"

    with tempfile.TemporaryDirectory(prefix="devops-k8s-check-") as temp_dir:
        unit_path = Path(temp_dir) / f"{name}.yaml"
        unit_path.write_text(yaml.safe_dump(unit_doc, sort_keys=False), encoding="utf-8")
        try:
            proc = run_subprocess(["promtool", "test", "rules", str(unit_path)], check=False)
        except (OSError, ToolExecutionError) as exc:
            return f"{display} ({panels}): promtool failed: {exc}"
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or f"exit code {proc.returncode}").strip()
            return f"{display} ({panels}): {detail}"
    return None


def check_dashboard_promtool_cases(dashboards_dir: Path, *, root: Path | None = None) -> list[str]:
    """Run `promtool test rules` for `llm-stack.json` and `devops-roadmap-service.json` when present."""
    findings: list[str] = []
    for name in ENVIRONMENT_DASHBOARD_NAMES:
        dashboard_path = dashboards_dir / f"{name}.json"
        if not dashboard_path.is_file():
            continue
        case_path = dashboards_dir / f"{name}.yaml"
        if not case_path.is_file():
            case_path = _CASE_DIR / f"{name}.yaml"
        failure = _run_dashboard_promtool(name, dashboard_path, case_path, root=root)
        if failure is not None:
            findings.append(failure)
    return findings


def check_environment_tree(env: EnvironmentTree) -> list[str]:
    """Run all product-coupled checks on `env` and return every finding."""
    env.require(env.dashboards)
    table = load_cluster_secrets_table(env)
    return [
        *check_dashboard_series(env.dashboards, root=env.root),
        *check_failure_classes(env.dashboards.parent, root=env.root),
        *check_dashboard_promtool_cases(env.dashboards, root=env.root),
        *check_secret_key_refs(env.root, table=table),
    ]


__all__ = [
    "ENVIRONMENT_DASHBOARD_NAMES",
    "SERIES_NAME_PATTERN",
    "check_dashboard_promtool_cases",
    "check_dashboard_series",
    "check_environment_tree",
    "check_failure_classes",
    "extract_expressions",
]
