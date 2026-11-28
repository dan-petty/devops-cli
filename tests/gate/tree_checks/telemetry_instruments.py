"""Whole-source telemetry AST invariants collected in a single walk (#817, #2288, #3240, #4890)."""

from __future__ import annotations

import ast
import functools
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from devops_cli.telemetry.instruments import INSTRUMENTS, InstrumentKind
from tests.support.paths import REPO_ROOT
from tests.support.trees import ParsedTreeMap, tree_guard

_SRC = REPO_ROOT / "src" / "devops_cli"
_METRIC_METHODS = frozenset(
    {"increment_counter", "record_gauge", "record_histogram", "record_metric"}
)
_SERVICE_REGISTRY = "GLOBAL_METRICS"
_RESOURCE_LABELS = frozenset({"job", "instance"})


@dataclass(frozen=True)
class TelemetryWalkTables:
    """Tables collected in one AST walk of `src/` for all three telemetry checks."""

    scraped_gauges: frozenset[str]
    metric_violations: tuple[str, ...]
    resource_label_violations: tuple[str, ...]


def _resolve_gauge_call_arg(
    arg: ast.AST, const_dict: dict[str, str], inst_dict: dict[str, Any]
) -> str | None:
    """Resolve the gauge name from an AST argument node."""
    if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
        return arg.value
    if isinstance(arg, ast.Name) and arg.id in const_dict:
        return const_dict[arg.id]
    if isinstance(arg, ast.Attribute) and arg.attr == "name":
        if isinstance(arg.value, ast.Name) and arg.value.id in inst_dict:
            obj = inst_dict[arg.value.id]
            if hasattr(obj, "name"):
                return str(obj.name)
    return None


@functools.cache
def _gauge_name_tables() -> tuple[dict[str, str], dict[str, Any]]:
    """String constants of `config/constants.py` and objects of `telemetry/instruments.py`."""
    import devops_cli.telemetry.instruments as inst_mod
    from devops_cli.config import constants

    const_dict = {
        name: getattr(constants, name)
        for name in dir(constants)
        if isinstance(getattr(constants, name), str)
    }
    return const_dict, {name: getattr(inst_mod, name) for name in dir(inst_mod)}


def _scraped_gauge_names_in_tree(tree: ast.AST) -> set[str]:
    """Return gauge names recorded into an in-memory registry or exposed via Prometheus."""
    const_dict, inst_dict = _gauge_name_tables()
    names: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not node.args:
            continue
        first = node.args[0]
        if isinstance(node.func, ast.Attribute) and node.func.attr == "set_gauge":
            name = _resolve_gauge_call_arg(first, const_dict, inst_dict)
            if name:
                names.add(name)
        elif isinstance(node.func, ast.Name) and node.func.id == "GaugeMetricFamily":
            if isinstance(first, ast.Constant) and isinstance(first.value, str):
                names.add(first.value)
    return names


def _declared_instrument_imports(tree: ast.AST) -> tuple[set[str], set[str]]:
    """Local names of `emit` and declared instruments imported from `devops_cli.telemetry.instruments`."""
    import devops_cli.telemetry.instruments as instruments

    emit_names: set[str] = set()
    declared: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.ImportFrom) or node.module != instruments.__name__:
            continue
        for alias in node.names:
            local = alias.asname or alias.name
            if alias.name == "emit":
                emit_names.add(local)
            elif getattr(instruments, alias.name, None) in INSTRUMENTS:
                declared.add(local)
    return emit_names, declared


def _writes_outside_emit(call: ast.Call, emit_names: set[str], declared: set[str]) -> bool:
    """Whether a call writes a metric by name or emits an instrument outside `INSTRUMENTS`."""
    func = call.func
    if isinstance(func, ast.Attribute) and func.attr in _METRIC_METHODS:
        return not (isinstance(func.value, ast.Name) and func.value.id == _SERVICE_REGISTRY)
    if isinstance(func, ast.Name) and func.id in _METRIC_METHODS:
        return True
    if isinstance(func, ast.Name) and func.id in emit_names:
        first = call.args[0] if call.args else None
        return not (isinstance(first, ast.Name) and first.id in declared)
    return False


def _metric_writes_outside_emit(tree: ast.AST, label: str) -> list[str]:
    """Each `<label>:<line>` writing a metric by name or emitting an undeclared instrument."""
    emit_names, declared = _declared_instrument_imports(tree)
    lines = sorted(
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and _writes_outside_emit(node, emit_names, declared)
    )
    return [f"{label}:{line}" for line in lines]


def _emit_attributes(call: ast.Call) -> ast.expr | None:
    """The attributes argument of an `emit()` call, by position or keyword."""
    if len(call.args) > 2:
        return call.args[2]
    return next((keyword.value for keyword in call.keywords if keyword.arg == "attributes"), None)


def _attribute_keys(
    node: ast.expr | None,
    assigned: dict[str, list[ast.expr]],
    seen: frozenset[str] = frozenset(),
) -> set[str]:
    """Constant string keys in an attributes expression or bound variable / `**` unpack."""
    if isinstance(node, ast.Dict):
        keys: set[str] = set()
        for key, value in zip(node.keys, node.values, strict=True):
            if key is None:
                keys |= _attribute_keys(value, assigned, seen)
            elif isinstance(key, ast.Constant) and isinstance(key.value, str):
                keys.add(key.value)
        return keys
    if isinstance(node, ast.Name) and node.id not in seen:
        return {
            key
            for value in assigned.get(node.id, [])
            for key in _attribute_keys(value, assigned, seen | {node.id})
        }
    return set()


def _emits_with_a_resource_label(tree: ast.AST, label: str) -> list[str]:
    """Each `<label>:<line>` where an `emit()` sends resource-owned attribute `job` or `instance`."""
    emit_names, _ = _declared_instrument_imports(tree)
    if not emit_names:
        return []
    assigned: dict[str, list[ast.expr]] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target, value = node.targets[0], node.value
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            target, value = node.target, node.value
        else:
            continue
        if isinstance(target, ast.Name):
            assigned.setdefault(target.id, []).append(value)
    named = [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in emit_names
        and _attribute_keys(_emit_attributes(node), assigned) & _RESOURCE_LABELS
    ]
    return [f"{label}:{line}" for line in sorted(named)]


def _record_import_from(
    node: ast.ImportFrom,
    instruments_module_name: str,
    instruments_mod: Any,
    emit_names: set[str],
    declared: set[str],
) -> None:
    if node.module != instruments_module_name:
        return
    for alias in node.names:
        local = alias.asname or alias.name
        if alias.name == "emit":
            emit_names.add(local)
        elif getattr(instruments_mod, alias.name, None) in INSTRUMENTS:
            declared.add(local)


def _record_gauge_call(
    node: ast.Call,
    const_dict: dict[str, str],
    inst_dict: dict[str, Any],
    gauges: set[str],
) -> None:
    if not node.args:
        return
    first = node.args[0]
    if isinstance(node.func, ast.Attribute) and node.func.attr == "set_gauge":
        name = _resolve_gauge_call_arg(first, const_dict, inst_dict)
        if name:
            gauges.add(name)
    elif (
        isinstance(node.func, ast.Name)
        and node.func.id == "GaugeMetricFamily"
        and isinstance(first, ast.Constant)
        and isinstance(first.value, str)
    ):
        gauges.add(first.value)


def _record_assignment(node: ast.AST, assigned: dict[str, list[ast.expr]]) -> None:
    if isinstance(node, ast.Assign) and len(node.targets) == 1:
        target, value = node.targets[0], node.value
    elif isinstance(node, ast.AnnAssign) and node.value is not None:
        target, value = node.target, node.value
    else:
        return
    if isinstance(target, ast.Name):
        assigned.setdefault(target.id, []).append(value)


def _walk_single_module(
    tree: ast.AST,
    label: str,
    *,
    is_instruments_module: bool,
    instruments_module_name: str,
    const_dict: dict[str, str],
    inst_dict: dict[str, Any],
    instruments_mod: Any,
) -> tuple[set[str], list[str], list[str]]:
    """Collect gauges, calls, imports, and assignments in one `ast.walk` of a module."""
    gauges: set[str] = set()
    emit_names: set[str] = set()
    declared: set[str] = set()
    calls: list[ast.Call] = []
    assigned: dict[str, list[ast.expr]] = {}

    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            _record_import_from(
                node, instruments_module_name, instruments_mod, emit_names, declared
            )
        elif isinstance(node, ast.Call):
            calls.append(node)
            _record_gauge_call(node, const_dict, inst_dict, gauges)
        else:
            _record_assignment(node, assigned)

    metric_lines: list[int] = []
    emit_resource_lines: list[int] = []
    for call in calls:
        if not is_instruments_module and _writes_outside_emit(call, emit_names, declared):
            metric_lines.append(call.lineno)
        if (
            emit_names
            and isinstance(call.func, ast.Name)
            and call.func.id in emit_names
            and _attribute_keys(_emit_attributes(call), assigned) & _RESOURCE_LABELS
        ):
            emit_resource_lines.append(call.lineno)

    return (
        gauges,
        [f"{label}:{line}" for line in sorted(metric_lines)],
        [f"{label}:{line}" for line in sorted(emit_resource_lines)],
    )


def collect_telemetry_tables(
    trees: Mapping[Path, ast.Module] | ParsedTreeMap,
) -> TelemetryWalkTables:
    """Collect all three telemetry tables in one traversal of `trees` (#4890)."""
    import devops_cli.telemetry.instruments as instruments_mod

    snapshot = dict(trees.items())
    tree_guard(snapshot)
    const_dict, inst_dict = _gauge_name_tables()
    instruments_path = (_SRC / "telemetry" / "instruments.py").resolve()
    src_resolved = _SRC.resolve()

    scraped: set[str] = set()
    metric_violations: list[str] = []
    resource_violations: list[str] = []

    for path, tree in sorted(snapshot.items(), key=lambda item: item[0]):
        resolved = Path(path).resolve()
        try:
            label = str(resolved.relative_to(src_resolved))
        except ValueError:
            label = str(path)
        gauges, metrics, resources = _walk_single_module(
            tree,
            label,
            is_instruments_module=resolved == instruments_path,
            instruments_module_name=instruments_mod.__name__,
            const_dict=const_dict,
            inst_dict=inst_dict,
            instruments_mod=instruments_mod,
        )
        scraped |= gauges
        metric_violations.extend(metrics)
        resource_violations.extend(resources)

    return TelemetryWalkTables(
        scraped_gauges=frozenset(scraped),
        metric_violations=tuple(metric_violations),
        resource_label_violations=tuple(resource_violations),
    )


def check_no_gauge_reaches_prometheus_through_two_paths(
    telemetry_tables: TelemetryWalkTables,
) -> None:
    """Each gauge reaches Prometheus through one path (#2288)."""
    otlp_gauges = {
        instrument.name for instrument in INSTRUMENTS if instrument.kind is InstrumentKind.GAUGE
    }
    shared = otlp_gauges & telemetry_tables.scraped_gauges
    assert shared == set(), f"Gauges sent through both OTLP and scrape paths: {sorted(shared)}"


def check_every_metric_is_a_declared_instrument_sent_through_emit(
    telemetry_tables: TelemetryWalkTables,
) -> None:
    """Only `instruments.py` writes metrics by name, and every `emit()` sends a declared instrument (#817)."""
    assert list(telemetry_tables.metric_violations) == []


def check_no_emit_sends_an_attribute_that_the_resource_sets(
    telemetry_tables: TelemetryWalkTables,
) -> None:
    """No `emit()` call under `src/devops_cli/` sends resource-owned attribute `job` or `instance` (#3240)."""
    assert list(telemetry_tables.resource_label_violations) == []
