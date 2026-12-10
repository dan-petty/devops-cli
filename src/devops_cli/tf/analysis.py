"""OpenTofu/Terraform DOT graph, plan JSON blast radius, state, and drift analysis (#7503)."""

from __future__ import annotations

import json
import logging
import re
import subprocess
import tempfile
from collections import deque
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from devops_cli.config.constants import (
    CONST_TF_BACKEND_CACHE_KEY,
    CONST_TF_GRAPH_META_NODES,
    CONST_TF_NON_RESOURCE_NAMESPACES,
    CONST_TF_STATE_FILE_NAMES,
)
from devops_cli.core.process import run_subprocess
from devops_cli.exceptions.tools import SubprocessError
from devops_cli.lang import ERRORS
from devops_cli.models.tf import (
    IaCBlastRadius,
    IaCDriftReport,
    IaCState,
    IaCStateResource,
    PlanDriftResult,
)

logger = logging.getLogger(__name__)

_DOT_EDGE_RE = re.compile(r'"((?:[^"\\]|\\.)*)"\s*->\s*"((?:[^"\\]|\\.)*)"')
_DOT_NODE_RE = re.compile(r'^\s*"((?:[^"\\]|\\.)*)"\s*(?:\[|$)')
_DOT_ROOT_PREFIX = "[root] "
_DOT_SUFFIX_RE = re.compile(r"\s+\([^)]+\)$")


# =============================================================================
# Address & JSON Helpers
# =============================================================================


def _decode_json_dict(raw_output: str | dict[str, Any]) -> dict[str, Any] | None:
    """Decode `raw_output` JSON into a mapping, or return None on malformed/non-dict input."""
    if isinstance(raw_output, str):
        text = raw_output.strip()
        if not text:
            return None
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            return None
    else:
        data = raw_output
    return data if isinstance(data, dict) else None


def _subprocess_error_text(res: subprocess.CompletedProcess[str], fallback: str) -> str:
    """Return trimmed stderr/stdout from a failed subprocess run, or a concise fallback."""
    return (res.stderr or res.stdout or "").strip() or fallback


def tofu_failure(res: subprocess.CompletedProcess[str], cmd: Sequence[str]) -> SubprocessError:
    """The error of an OpenTofu child that exited non-zero: the command, its exit code and its
    error lines (stderr, else stdout). The command that raises it exits with the exit code of the
    child, so `tofu plan -detailed-exitcode` keeps its 2 (#9323)."""
    argv = [str(arg) for arg in cmd]
    return SubprocessError(
        ERRORS.tf.child_failed.format(
            command=" ".join([Path(argv[0]).name, *argv[1:2]]),
            code=res.returncode,
            detail=_subprocess_error_text(res, ERRORS.tf.child_no_output),
        ),
        command=argv,
        exit_code=res.returncode,
        stderr=res.stderr,
    )


def _is_resource_address(address: str) -> bool:
    """Report whether `address` identifies a resource, data source, or module call."""
    if not address or address in CONST_TF_GRAPH_META_NODES:
        return False
    if address.startswith("provider[") or address.startswith("meta."):
        return False
    parts = address.split(".")
    for segment in parts:
        if segment.startswith("provider["):
            return False
    return not any(
        part in CONST_TF_NON_RESOURCE_NAMESPACES
        for idx, part in enumerate(parts)
        if idx == 0 or (idx >= 2 and parts[idx - 2] == "module")
    )


def _normalize_dot_label(raw_label: str) -> str | None:
    """Unquote and normalize a DOT node label, dropping OpenTofu graph meta-nodes."""
    label = raw_label.replace('\\"', '"').strip()
    if label.startswith(_DOT_ROOT_PREFIX):
        label = label[len(_DOT_ROOT_PREFIX) :]
    label = _DOT_SUFFIX_RE.sub("", label).strip()
    return label if _is_resource_address(label) else None


def _reference_root(traversal: str, *, module_prefix: str = "") -> str | None:
    """Reduce a plan configuration reference traversal to its target node address."""
    parts = [part for part in traversal.strip().split(".") if part]
    if len(parts) < 2:
        return None
    head = parts[0]
    if head in CONST_TF_NON_RESOURCE_NAMESPACES:
        return None
    if head == "module":
        target = f"{parts[0]}.{parts[1]}"
    elif head == "data":
        if len(parts) < 3:
            return None
        target = f"{parts[0]}.{parts[1]}.{parts[2]}"
    else:
        target = f"{parts[0]}.{parts[1]}"
    return (
        f"{module_prefix}.{target}"
        if module_prefix and not target.startswith("module.")
        else target
    )


def _collect_expression_references(node: Any) -> set[str]:
    """Recursively collect all `references` lists within a plan `expressions` structure."""
    refs: set[str] = set()
    if isinstance(node, dict):
        raw_refs = node.get("references")
        if isinstance(raw_refs, list):
            refs.update(str(item) for item in raw_refs if isinstance(item, str))
        for value in node.values():
            refs |= _collect_expression_references(value)
    elif isinstance(node, list):
        for item in node:
            refs |= _collect_expression_references(item)
    return refs


# =============================================================================
# DOT Dependency Graph & Plan JSON Blast Radius
# =============================================================================


def parse_dot_graph(dot_output: str) -> dict[str, list[str]]:
    """Parse `tofu graph` DOT output into an address-to-dependencies mapping."""
    if not dot_output or not dot_output.strip():
        return {}

    edges: dict[str, set[str]] = {}
    for line in dot_output.splitlines():
        edge_match = _DOT_EDGE_RE.search(line)
        if edge_match:
            src = _normalize_dot_label(edge_match.group(1))
            dst = _normalize_dot_label(edge_match.group(2))
            if src:
                edges.setdefault(src, set())
            if dst:
                edges.setdefault(dst, set())
            if src and dst and src != dst:
                edges[src].add(dst)
            continue

        node_match = _DOT_NODE_RE.match(line)
        if node_match:
            node = _normalize_dot_label(node_match.group(1))
            if node:
                edges.setdefault(node, set())

    return {address: sorted(deps) for address, deps in sorted(edges.items())}


def read_dot_graph(
    directory: Path, binary: str | None = None, env: dict[str, str] | None = None
) -> dict[str, list[str]]:
    """Run `tofu graph` in an initialized directory and parse its DOT output. `env` adds variables
    to the child process, such as the backend settings of the root."""
    if not is_directory_initialized(directory):
        return {}

    tf_binary = binary or "tofu"
    cmd = [tf_binary, "graph"]
    try:
        res = run_subprocess(
            cmd, cwd=directory, env=env, capture_output=True, check=False, local_read=True
        )
    except (subprocess.SubprocessError, OSError) as exc:
        logger.debug("Failed running %s in %s: %s", cmd, directory, exc)
        return {}

    if res.returncode != 0:
        logger.debug("%s exited %s: %s", cmd, res.returncode, res.stderr)
        return {}

    return parse_dot_graph(res.stdout or "")


def _extract_node_dependencies(
    entry: dict[str, Any],
    *,
    address: str,
    module_prefix: str,
) -> set[str]:
    """Extract normalized resource/module dependency targets from a plan configuration node."""
    refs = _collect_expression_references(entry.get("expressions"))
    depends = entry.get("depends_on")
    if isinstance(depends, list):
        refs.update(str(dep) for dep in depends if isinstance(dep, str))

    resolved: set[str] = set()
    for ref in refs:
        root = _reference_root(ref, module_prefix=module_prefix)
        if root and root != address:
            resolved.add(root)
    return resolved


def _walk_plan_module(
    module_node: dict[str, Any],
    raw_edges: dict[str, set[str]],
    *,
    module_prefix: str = "",
) -> None:
    """Collect resource/module addresses and dependency references from plan `configuration`."""
    for item in module_node.get("resources", []):
        if not isinstance(item, dict):
            continue
        raw_addr = str(item.get("address", "")).strip()
        if not raw_addr:
            continue
        addr = (
            f"{module_prefix}.{raw_addr}"
            if module_prefix and not raw_addr.startswith(f"{module_prefix}.")
            else raw_addr
        )
        raw_edges.setdefault(addr, set()).update(
            _extract_node_dependencies(item, address=addr, module_prefix=module_prefix)
        )

    module_calls = module_node.get("module_calls")
    if not isinstance(module_calls, dict):
        return
    for call_name, call_body in module_calls.items():
        if not isinstance(call_body, dict):
            continue
        call_addr = (
            f"{module_prefix}.module.{call_name}" if module_prefix else f"module.{call_name}"
        )
        raw_edges.setdefault(call_addr, set()).update(
            _extract_node_dependencies(call_body, address=call_addr, module_prefix=module_prefix)
        )
        nested_module = call_body.get("module")
        if isinstance(nested_module, dict):
            _walk_plan_module(nested_module, raw_edges, module_prefix=call_addr)


def parse_plan_graph(payload: dict[str, Any] | str) -> dict[str, list[str]]:
    """Build a resource dependency graph from `tofu show -json <plan>` `configuration`."""
    data = _decode_json_dict(payload)
    if data is None:
        return {}

    configuration = data.get("configuration")
    if isinstance(configuration, dict):
        root_module = configuration.get("root_module")
    else:
        root_module = data.get("root_module")

    if not isinstance(root_module, dict):
        return {}

    raw_edges: dict[str, set[str]] = {}
    _walk_plan_module(root_module, raw_edges)
    declared = set(raw_edges)
    return {addr: sorted(deps & declared) for addr, deps in sorted(raw_edges.items())}


def read_plan_graph(
    directory: Path, binary: str | None = None, env: dict[str, str] | None = None
) -> dict[str, list[str]]:
    """Generate a temporary unlocked plan and parse its `configuration` dependency graph. `env` adds
    variables to the child processes, such as the backend settings of the root."""
    if not is_directory_initialized(directory):
        return {}

    tf_binary = binary or "tofu"
    with tempfile.TemporaryDirectory() as tmp_dir:
        plan_file = Path(tmp_dir) / "graph.plan"
        plan_cmd = [tf_binary, "plan", "-lock=false", f"-out={plan_file}"]
        try:
            plan_res = run_subprocess(
                plan_cmd, cwd=directory, env=env, capture_output=True, check=False
            )
        except (subprocess.SubprocessError, OSError) as exc:
            logger.debug("Failed running %s in %s: %s", plan_cmd, directory, exc)
            return {}

        if plan_res.returncode not in (0, 2):
            logger.debug("%s exited %s: %s", plan_cmd, plan_res.returncode, plan_res.stderr)
            return {}

        show_cmd = [tf_binary, "show", "-json", str(plan_file)]
        try:
            show_res = run_subprocess(
                show_cmd, cwd=directory, env=env, capture_output=True, check=False
            )
        except (subprocess.SubprocessError, OSError) as exc:
            logger.debug("Failed running %s in %s: %s", show_cmd, directory, exc)
            return {}

        if show_res.returncode != 0:
            logger.debug("%s exited %s: %s", show_cmd, show_res.returncode, show_res.stderr)
            return {}

        return parse_plan_graph(show_res.stdout or "")


def _invert_graph(graph: dict[str, list[str]]) -> dict[str, set[str]]:
    """Invert dependencies into dependents, so impact can be traversed forwards."""
    dependents: dict[str, set[str]] = {address: set() for address in graph}
    for address, dependencies in graph.items():
        for dependency in dependencies:
            dependents.setdefault(dependency, set()).add(address)
    return dependents


def compute_blast_radius(graph: dict[str, list[str]], address: str) -> IaCBlastRadius:
    """Compute every address transitively impacted by changing one resource."""
    dependents = _invert_graph(graph)
    direct = sorted(dependents.get(address, set()))

    transitive: set[str] = set()
    queue = deque(direct)
    while queue:
        current = queue.popleft()
        if current in transitive or current == address:
            continue
        transitive.add(current)
        queue.extend(dependents.get(current, set()))

    return IaCBlastRadius(
        address=address,
        direct_dependents=direct,
        transitive_dependents=sorted(transitive),
        depends_on=sorted(graph.get(address, [])),
        impact_count=len(transitive),
    )


def blast_radius_from_plan(payload: dict[str, Any] | str, address: str) -> IaCBlastRadius:
    """Compute blast radius for `address` directly from `tofu show -json` output."""
    return compute_blast_radius(parse_plan_graph(payload), address)


# =============================================================================
# State Introspection & Live Drift Detection
# =============================================================================


def is_directory_initialized(directory: Path) -> bool:
    """Report whether a configuration directory has been initialized with OpenTofu or Terraform."""
    return (directory / ".terraform").is_dir()


def _is_backend_configuration_cache(path: Path) -> bool:
    """Whether a state file is the backend configuration `init` caches, not resource state."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return False
    return isinstance(payload, dict) and CONST_TF_BACKEND_CACHE_KEY in payload


def holds_local_resource_state(directory: Path) -> bool:
    """Report whether a configuration directory keeps resource state on local disk.

    With a configured backend, `init` writes `.terraform/terraform.tfstate` to cache that
    backend's settings; the resources live in the backend, so that file does not count. A
    state file that cannot be read counts, since it may still hold resources.
    """
    return any(
        path.is_file() and not _is_backend_configuration_cache(path)
        for path in (directory / name for name in CONST_TF_STATE_FILE_NAMES)
    )


def _extract_show_resources(
    module_node: dict[str, Any], module_prefix: str = ""
) -> list[IaCStateResource]:
    """Recursively collect managed and data resource instances from show module nodes."""
    resources: list[IaCStateResource] = []
    current_module = str(module_node.get("address", "") or module_prefix)

    for item in module_node.get("resources", []):
        if not isinstance(item, dict):
            continue
        address = str(item.get("address", ""))
        mode = str(item.get("mode", "managed"))
        resource_type = str(item.get("type", ""))
        name = str(item.get("name", ""))
        provider = str(item.get("provider_name", "") or item.get("provider", ""))
        resources.append(
            IaCStateResource(
                address=address,
                mode=mode,
                resource_type=resource_type,
                name=name,
                provider=provider,
                module=current_module,
                instance_count=1,
            )
        )

    for child in module_node.get("child_modules", []):
        if isinstance(child, dict):
            child_address = str(child.get("address", ""))
            resources.extend(_extract_show_resources(child, child_address))

    return resources


def parse_show_state(payload: dict[str, Any] | str) -> IaCState:
    """Project `tofu show -json` output into typed state models."""
    data = _decode_json_dict(payload)
    if data is None:
        return IaCState()

    values = data.get("values")
    root_module = values.get("root_module") if isinstance(values, dict) else None
    resources = _extract_show_resources(root_module) if isinstance(root_module, dict) else []
    outputs = values.get("outputs") if isinstance(values, dict) else {}

    format_version = str(data.get("format_version", "1")).split(".")[0]
    version = int(format_version) if format_version.isdigit() else 1

    return IaCState(
        version=version,
        terraform_version=str(data.get("terraform_version", "") or ""),
        serial=int(data.get("serial", 0) or 0),
        lineage=str(data.get("lineage", "") or ""),
        resources=resources,
        outputs=outputs if isinstance(outputs, dict) else {},
    )


def read_state(
    directory: Path, binary: str | None = None, env: dict[str, str] | None = None
) -> IaCState | None:
    """Read and project state by executing `tofu show -json` in the target directory. `env` adds
    variables to the child, such as the backend settings of a root that needs them. None means no
    `.terraform` or no output; a failed `tofu show -json` raises `SubprocessError` with its error
    lines, because a state that cannot be read is not an absent state (#9323)."""
    if not is_directory_initialized(directory):
        return None

    tf_binary = binary or "tofu"
    cmd = [tf_binary, "show", "-json"]
    try:
        res = run_subprocess(
            cmd, cwd=directory, env=env, capture_output=True, check=False, local_read=True
        )
    except (subprocess.SubprocessError, OSError) as exc:
        logger.debug("Failed running %s in %s: %s", cmd, directory, exc)
        return None

    if res.returncode != 0:
        raise tofu_failure(res, cmd)

    stdout = (res.stdout or "").strip()
    if not stdout:
        return None

    return parse_show_state(stdout)


def _extract_drift_addr(item: dict[str, Any]) -> str:
    """Extract address string from a drift event payload."""
    change = item.get("change")
    if isinstance(change, dict):
        resource = change.get("resource")
        if isinstance(resource, dict):
            addr = resource.get("addr") or resource.get("resource")
            if addr:
                return str(addr)
    return str(item.get("address", "") or "")


def _extract_drift_from_dict(data: dict[str, Any]) -> list[str]:
    """Collect addresses from a static plan JSON structure."""
    drifted: list[str] = []
    for entry in data.get("resource_drift", []):
        if not isinstance(entry, dict):
            continue
        addr = str(entry.get("address", "") or _extract_drift_addr(entry))
        if addr:
            drifted.append(addr)
    return sorted(set(drifted))


def _drift_from_record(item: Any) -> list[str]:
    """Extract drifted addresses from a decoded JSON record."""
    if not isinstance(item, dict):
        return []
    if "resource_drift" in item:
        return _extract_drift_from_dict(item)
    if item.get("type") == "resource_drift":
        addr = _extract_drift_addr(item)
        return [addr] if addr else []
    return []


def parse_plan_drift(raw_output: str | dict[str, Any]) -> list[str]:
    """Extract drifted resource addresses from `tofu show -json` or plan event JSON."""
    if isinstance(raw_output, dict):
        return _drift_from_record(raw_output)

    text = raw_output.strip()
    if not text:
        return []

    drifted: list[str] = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        drifted.extend(_drift_from_record(item))

    return sorted(set(drifted))


def _check_display_name(entry: dict[str, Any]) -> str:
    """Extract `address.to_display` from a saved-plan `checks` entry."""
    address = entry.get("address")
    if isinstance(address, dict):
        return str(address.get("to_display") or address.get("name") or "").strip()
    if isinstance(address, str):
        return address.strip()
    return ""


def parse_plan_checks(raw_output: str | dict[str, Any]) -> tuple[list[str], list[str]]:
    """Extract `(failed_checks, unknown_checks)` from saved `tofu show -json` data."""
    data = _decode_json_dict(raw_output)
    checks = data.get("checks", []) if data is not None else []
    if not isinstance(checks, list):
        return [], []

    failed: set[str] = set()
    unknown: set[str] = set()
    for entry in checks:
        if not isinstance(entry, dict):
            continue
        name = _check_display_name(entry)
        if not name:
            continue
        status = str(entry.get("status", "")).lower()
        if status in {"fail", "error"}:
            failed.add(name)
        elif status == "unknown":
            unknown.add(name)
    return sorted(failed), sorted(unknown)


def read_plan_drift(
    directory: Path, binary: str | None = None, env: dict[str, str] | None = None
) -> PlanDriftResult:
    """Run unlocked `tofu plan -refresh-only` into a temp plan file and inspect `tofu show -json`.

    `env` adds variables to the two child processes, such as the token and the backend settings of
    a run that holds them."""
    if not is_directory_initialized(directory):
        return PlanDriftResult()

    tf_binary = binary or "tofu"
    with tempfile.TemporaryDirectory() as tmp_dir:
        plan_file = Path(tmp_dir) / "drift.plan"
        plan_cmd = [
            tf_binary,
            "plan",
            "-refresh-only",
            "-detailed-exitcode",
            "-lock=false",
            f"-out={plan_file}",
        ]
        try:
            plan_res = run_subprocess(
                plan_cmd, cwd=directory, env=env, capture_output=True, check=False
            )
        except (subprocess.SubprocessError, OSError) as exc:
            logger.debug("Failed running %s in %s: %s", plan_cmd, directory, exc)
            return PlanDriftResult(plan_returncode=1, plan_error=str(exc))

        if plan_res.returncode not in (0, 2):
            return PlanDriftResult(
                plan_returncode=plan_res.returncode,
                plan_error=_subprocess_error_text(
                    plan_res, f"{tf_binary} plan exited with code {plan_res.returncode}"
                ),
            )

        show_cmd = [tf_binary, "show", "-json", str(plan_file)]
        try:
            show_res = run_subprocess(
                show_cmd, cwd=directory, env=env, capture_output=True, check=False
            )
        except (subprocess.SubprocessError, OSError) as exc:
            logger.debug("Failed running %s in %s: %s", show_cmd, directory, exc)
            return PlanDriftResult(plan_returncode=1, plan_error=str(exc))

        if show_res.returncode != 0:
            return PlanDriftResult(
                plan_returncode=show_res.returncode,
                plan_error=_subprocess_error_text(
                    show_res, f"{tf_binary} show exited with code {show_res.returncode}"
                ),
            )

        stdout = show_res.stdout or ""
        drifted = parse_plan_drift(stdout)
        failed_checks, unknown_checks = parse_plan_checks(stdout)
        return PlanDriftResult(
            drifted=drifted,
            failed_checks=failed_checks,
            unknown_checks=unknown_checks,
            plan_returncode=plan_res.returncode,
        )


def detect_drift(
    state: IaCState | dict[str, Any] | str | None,
    *,
    directory: str = "",
    drifted_addresses: Sequence[str] | None = None,
    failed_checks: Sequence[str] | None = None,
    unknown_checks: Sequence[str] | None = None,
    plan_error: str = "",
) -> IaCDriftReport:
    """Build a drift report from OpenTofu `resource_drift` and recorded state.

    Accepts either an `IaCState` paired with `drifted_addresses`, a raw `tofu show -json`
    mapping/string containing `resource_drift` (and optional `values`/`checks`), or `None` when
    state is unavailable.
    """
    drifted_set = set(drifted_addresses or ())
    failed_set = set(failed_checks or ())
    unknown_set = set(unknown_checks or ())

    resolved_state: IaCState | None
    if isinstance(state, (dict, str)):
        resolved_state = parse_show_state(state)
        drifted_set.update(parse_plan_drift(state))
        parsed_failed, parsed_unknown = parse_plan_checks(state)
        failed_set.update(parsed_failed)
        unknown_set.update(parsed_unknown)
    else:
        resolved_state = state

    failed_list = sorted(failed_set)
    unknown_list = sorted(unknown_set)

    if resolved_state is None:
        return IaCDriftReport(
            directory=directory,
            state_count=0,
            drifted=sorted(drifted_set),
            failed_checks=failed_list,
            unknown_checks=unknown_list,
            in_sync=[],
            drift_detected=bool(drifted_set),
            state_present=False,
            plan_error=plan_error,
        )

    recorded_addresses = {
        resource.address for resource in resolved_state.resources if resource.mode == "managed"
    }
    in_sync = sorted(recorded_addresses - drifted_set)
    drifted = sorted(drifted_set)

    return IaCDriftReport(
        directory=directory,
        state_count=len(recorded_addresses),
        drifted=drifted,
        failed_checks=failed_list,
        unknown_checks=unknown_list,
        in_sync=in_sync,
        drift_detected=bool(drifted),
        state_present=True,
        plan_error=plan_error,
    )


__all__ = [
    "blast_radius_from_plan",
    "compute_blast_radius",
    "detect_drift",
    "holds_local_resource_state",
    "is_directory_initialized",
    "parse_dot_graph",
    "parse_plan_checks",
    "parse_plan_drift",
    "parse_plan_graph",
    "parse_show_state",
    "read_dot_graph",
    "read_plan_drift",
    "read_plan_graph",
    "read_state",
]
