"""SARIF 2.1.0 ingestion and emission for the unified scanner pipeline.

Every scanner in this codebase has its own output shape and its own parser. SARIF is the
interchange format those tools already speak, and it is what GitHub code scanning, IDEs and
policy engines consume, so producing it turns findings from something only this CLI can
read into something the rest of the toolchain can. Reading it means a scanner that emits
SARIF needs no bespoke parser at all.

Emission and ingestion are inverses over the normalized taxonomy, which is what the
round-trip tests assert.

A review keeps the `ToolRun` of each run of its tools. Each tool that gave a result or has a
record gets a run in the document. The run of a tool holds each record of that tool in its property
bag, under `tool_runs`, with the field names of `ToolRun`, and one invocation for each record that
its scanner settled. The driver takes the version of the records when no result names one. The
module docstring of `devops_cli.security.tool_executor` gives the SARIF name of each field, and the
reason why the record cannot fill the other SARIF names.

Reference: https://docs.oasis-open.org/sarif/sarif/v2.1.0/sarif-v2.1.0.html
"""

from __future__ import annotations

import json
import logging
import shlex
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import quote, unquote, urljoin, urlsplit

from devops_cli.config.constants import (
    CONST_SARIF_FINGERPRINT_KEY,
    CONST_SARIF_LEVEL_NOTE,
    CONST_SARIF_LEVEL_TO_SEVERITY,
    CONST_SARIF_LEVEL_WARNING,
    CONST_SARIF_LEVELS,
    CONST_SARIF_SCHEMA_URI,
    CONST_SARIF_SECURITY_SEVERITY_PROPERTY,
    CONST_SARIF_VERSION,
    CONST_SEVERITY_TO_SARIF_LEVEL,
    CONST_SEVERITY_TO_SECURITY_SCORE,
    CONST_TOOL_CONFIG_PLACEHOLDER,
    CONST_TOOL_RULESET_PLACEHOLDER,
    CONST_TOOL_TARGETS_PLACEHOLDER,
)
from devops_cli.security.normalization import (
    NormalizedFinding,
    normalize_severity,
    to_finding,
)

if TYPE_CHECKING:
    from devops_cli.ai.review_schema import Finding
    from devops_cli.security.base import ScanOutcome
    from devops_cli.security.tool_executor import ToolRun

logger = logging.getLogger(__name__)

CONST_SARIF_TOOL_NAME = "devops-cli"
CONST_SARIF_TOOL_URI = "https://github.com/dan-petty/devops-cli"

# Only a scanner that ran gets a run of its own; any other outcome is a notification.
_STATUS_RAN = "ran"
_NOTIFICATION_LEVELS: dict[str, str] = {"failed": "error", "unavailable": "warning"}
# GitHub code scanning shows a rule with this property as a recommendation, not an alert.
_PROBLEM_SEVERITY_PROPERTY = "problem.severity"
_PROBLEM_SEVERITY_RECOMMENDATION = "recommendation"
# The property of a run that holds the records of its tool: the name of the field of the profile.
_TOOL_RUNS_PROPERTY = "tool_runs"
# The placeholders that stand for paths in the template of a record. They are the redaction tokens
# of a run, in this order (SARIF 2.1.0, 3.5.2 and 3.14.28).
_REDACTION_TOKENS = (
    CONST_TOOL_TARGETS_PLACEHOLDER,
    CONST_TOOL_CONFIG_PLACEHOLDER,
    CONST_TOOL_RULESET_PLACEHOLDER,
)


class SarifError(ValueError):
    """Raised when a document does not conform to SARIF 2.1.0."""


# =============================================================================
# Emission
# =============================================================================


def _rule_for(finding: NormalizedFinding) -> dict[str, Any]:
    """Build the rule descriptor a result refers to by id."""
    properties: dict[str, Any] = {"tags": ["security", finding.tool]}
    if finding.rule_properties:
        properties.update(finding.rule_properties)
    if finding.gating:
        # GitHub code scanning orders by this rather than by `level`, so both are
        # emitted: the level for generic consumers, the score for GitHub.
        properties[CONST_SARIF_SECURITY_SEVERITY_PROPERTY] = CONST_SEVERITY_TO_SECURITY_SCORE.get(
            finding.severity, "5.0"
        )
    else:
        # A non-gating finding is advice; a security score would rank it as an alert.
        properties[_PROBLEM_SEVERITY_PROPERTY] = _PROBLEM_SEVERITY_RECOMMENDATION
    return {
        "id": finding.rule_id,
        "name": finding.rule_id,
        "shortDescription": {"text": finding.message or finding.rule_id},
        "fullDescription": {"text": finding.description or finding.message},
        "help": {"text": finding.fix or finding.description or finding.message},
        "properties": properties,
    }


def _location_for(finding: NormalizedFinding) -> list[dict[str, Any]]:
    """Build the physical location for a result, omitting it when there is no path."""
    if not finding.path:
        return []
    # A URI holds no space, and a ':' in the first segment of a relative reference reads as a
    # scheme (RFC 3986, 3.3 and 4.2). `quote` escapes each reserved character, and `from_sarif`
    # decodes it back.
    physical: dict[str, Any] = {"artifactLocation": {"uri": quote(finding.path, safe="/")}}
    if finding.line is not None:
        # SARIF regions are one-based; a zero or negative line is not expressible, so it is
        # dropped rather than written as an invalid region a consumer would reject.
        if finding.line > 0:
            reg: dict[str, Any] = {"startLine": finding.line}
            if finding.end_line is not None and finding.end_line >= finding.line:
                reg["endLine"] = finding.end_line
            physical["region"] = reg
    location: dict[str, Any] = {"physicalLocation": physical}
    logical: list[dict[str, Any]] = []
    if finding.symbol:
        logical.append({"name": finding.symbol})
    if finding.logical_locations:
        logical.extend(finding.logical_locations)
    if logical:
        location["logicalLocations"] = logical
    return [location]


def _result_for(finding: NormalizedFinding, rule_index: int) -> dict[str, Any]:
    """Build a single SARIF result."""
    partial_fps: dict[str, str] = {CONST_SARIF_FINGERPRINT_KEY: finding.fingerprint}
    if finding.partial_fingerprints:
        partial_fps.update(finding.partial_fingerprints)
    result: dict[str, Any] = {
        "ruleId": finding.rule_id,
        "ruleIndex": rule_index,
        "level": (
            CONST_SEVERITY_TO_SARIF_LEVEL.get(finding.severity, CONST_SARIF_LEVEL_WARNING)
            if finding.gating
            else CONST_SARIF_LEVEL_NOTE
        ),
        "message": {"text": finding.message or finding.description or finding.rule_id},
        "partialFingerprints": partial_fps,
        "properties": {"tool": finding.tool, "severity": finding.severity},
    }
    if finding.baseline_state:
        result["baselineState"] = finding.baseline_state
    locations = _location_for(finding)
    if locations:
        result["locations"] = locations
    return result


def _driver_version_of(findings: list[NormalizedFinding], records: Sequence[ToolRun]) -> str | None:
    """The version that a result names, else the one version that every record names.

    Records that name two versions do not say which version gave the results.
    """
    for finding in findings:
        if finding.tool_version:
            return finding.tool_version
    versions = {record.version for record in records}
    return versions.pop() if len(versions) == 1 else None


def _command_line(template: Sequence[str]) -> str:
    """The command line of a record: each argument quoted for a POSIX shell, but a placeholder.

    A placeholder stays as it is, so it is the same string as its redaction token.
    """
    return " ".join(arg if arg in _REDACTION_TOKENS else shlex.quote(arg) for arg in template)


def _invocation_of(record: ToolRun) -> dict[str, Any]:
    """The invocation of a settled record. A run that timed out or that a signal ended has no
    exit code (SARIF 2.1.0, 3.20.9)."""
    invocation: dict[str, Any] = {
        "commandLine": _command_line(record.argv_template),
        "executionSuccessful": record.success,
    }
    if record.exit_code is not None:
        invocation["exitCode"] = record.exit_code
    return invocation


def _run_for(
    tool: str,
    findings: list[NormalizedFinding],
    invocation: dict[str, Any] | None = None,
    records: Sequence[ToolRun] = (),
) -> dict[str, Any]:
    """Build one SARIF run for a single tool, with the records of the runs of that tool.

    Each tool gets its own run because a run carries exactly one tool driver; merging them
    would attribute every finding to whichever driver was written first.

    Each settled record is one invocation, in the order of the runs. With no settled record, the
    run keeps `invocation`, the invocation of a scanner outcome. A run with no results says that
    the tool looked and found nothing (SARIF 2.1.0, 3.14.23). So a tool with no result has an empty
    results array only when every record of the tool succeeded. Otherwise the run has no results,
    which SARIF reads as null.
    """
    rule_indices: dict[str, int] = {}
    rules: list[dict[str, Any]] = []
    results: list[dict[str, Any]] = []

    for finding in findings:
        index = rule_indices.get(finding.rule_id)
        if index is None:
            index = len(rules)
            rule_indices[finding.rule_id] = index
            rules.append(_rule_for(finding))
        results.append(_result_for(finding, index))

    driver: dict[str, Any] = {
        "name": tool,
        "informationUri": CONST_SARIF_TOOL_URI,
        "rules": rules,
    }
    version = _driver_version_of(findings, records)
    if version:
        driver["version"] = version

    run: dict[str, Any] = {"tool": {"driver": driver}}
    if findings or all(record.success for record in records):
        run["results"] = results
    settled = [record for record in records if record.success is not None]
    invocations = [_invocation_of(record) for record in settled]
    if not invocations and invocation is not None:
        invocations = [invocation]
    if invocations:
        run["invocations"] = invocations
    tokens = [
        token for token in _REDACTION_TOKENS if any(token in r.argv_template for r in settled)
    ]
    if tokens:
        run["redactionTokens"] = tokens
    if records:
        run["properties"] = {
            _TOOL_RUNS_PROPERTY: [record.model_dump(mode="json") for record in records]
        }
    provenance = _provenance_for(records)
    if provenance:
        run["versionControlProvenance"] = provenance
    return run


def _provenance_for(records: Sequence[ToolRun]) -> list[dict[str, str]]:
    """The `versionControlProvenance` entries of the records of one tool.

    A record adds an entry when its repository URI is set and its commit is set and does not end
    with `-dirty`: a dirty commit identifies no revision of the scanned files (SARIF 2.1.0,
    3.23.4), and each entry requires a `repositoryUri` (3.23.3). A pair of the two stands once, in
    the order of the first record that gave it.
    """
    provenance: dict[tuple[str, str], dict[str, str]] = {}
    for record in records:
        uri = record.repository_uri
        commit = record.commit
        if not uri or not commit or commit.endswith("-dirty"):
            continue
        provenance.setdefault((uri, commit), {"repositoryUri": uri, "revisionId": commit})
    return list(provenance.values())


def _execution_window(started: str | None, ended: str | None) -> dict[str, str]:
    """Return the start and end times that are known."""
    window: dict[str, str] = {}
    if started:
        window["startTimeUtc"] = started
    if ended:
        window["endTimeUtc"] = ended
    return window


def _notification_for(tool: str, outcome: ScanOutcome) -> dict[str, Any]:
    """Record why a scanner has no run of its own."""
    text = f"{tool}: {outcome.status}" + (f": {outcome.reason}" if outcome.reason else "")
    return {
        "level": _NOTIFICATION_LEVELS.get(outcome.status, CONST_SARIF_LEVEL_NOTE),
        "message": {"text": text},
        "properties": {"tool": tool, "status": outcome.status},
    }


def _orchestrator_invocation(outcomes: Mapping[str, ScanOutcome]) -> dict[str, Any]:
    """Describe devops-cli's own invocation, with a notification per scanner that did not run."""
    starts = [o.started_utc for o in outcomes.values() if o.started_utc]
    ends = [o.ended_utc for o in outcomes.values() if o.ended_utc]
    invocation: dict[str, Any] = {
        "executionSuccessful": all(o.status != "failed" for o in outcomes.values()),
        **_execution_window(min(starts, default=None), max(ends, default=None)),
    }
    notifications = [
        _notification_for(tool, outcome)
        for tool, outcome in sorted(outcomes.items())
        if outcome.status != _STATUS_RAN
    ]
    if notifications:
        invocation["toolExecutionNotifications"] = notifications
    return invocation


def _runs_for_outcomes(
    by_tool: dict[str, list[NormalizedFinding]],
    outcomes: Mapping[str, ScanOutcome],
    records: Mapping[str, list[ToolRun]],
) -> list[dict[str, Any]]:
    """Build one run per scanner that ran, and devops-cli's run for everything else.

    A run for a scanner that did not run would read as a clean scan and close that tool's
    open alerts, so non-ran outcomes belong to devops-cli's own run.
    """
    ran = {tool for tool, outcome in outcomes.items() if outcome.status == _STATUS_RAN}
    runs = [
        _run_for(
            tool,
            by_tool.get(tool, []),
            {
                "executionSuccessful": True,
                **_execution_window(outcomes[tool].started_utc, outcomes[tool].ended_utc),
            },
            records.get(tool, []),
        )
        for tool in sorted(ran)
    ]
    others = [f for tool, found in sorted(by_tool.items()) if tool not in ran for f in found]
    if others or len(ran) < len(outcomes) or not runs:
        runs.append(_run_for(CONST_SARIF_TOOL_NAME, others, _orchestrator_invocation(outcomes)))
    return runs


def to_sarif(
    findings: list[NormalizedFinding],
    outcomes: Mapping[str, ScanOutcome] | None = None,
    tool_runs: Iterable[ToolRun] = (),
) -> dict[str, Any]:
    """Render normalized findings as a SARIF 2.1.0 document.

    An empty list still produces a valid document with a single empty run. Emitting nothing
    would be read by a consumer as "the scan did not happen" rather than "the scan found
    nothing", which are very different claims to make about a security scan.

    With the scanners' outcomes, only a scanner that ran gets a run, and every other outcome
    becomes a notification on devops-cli's own invocation. Without them, as for ingested
    SARIF, each tool named by a finding gets a run.

    `tool_runs` are the records of the runs of the tools, in the order of the runs. The run of a
    tool holds the records of that tool, and an invocation for each record that its scanner
    settled. Without outcomes, each tool that has a record gets a run, also with no result.
    """
    by_tool: dict[str, list[NormalizedFinding]] = {}
    for finding in findings:
        by_tool.setdefault(finding.tool or CONST_SARIF_TOOL_NAME, []).append(finding)
    records: dict[str, list[ToolRun]] = {}
    for record in tool_runs:
        records.setdefault(record.tool, []).append(record)

    if outcomes is not None:
        runs = _runs_for_outcomes(by_tool, outcomes, records)
    else:
        runs = [
            _run_for(tool, by_tool.get(tool, []), records=records.get(tool, []))
            for tool in sorted(by_tool.keys() | records.keys())
        ]
    if not runs:
        runs = [_run_for(CONST_SARIF_TOOL_NAME, [])]

    return {
        "$schema": CONST_SARIF_SCHEMA_URI,
        "version": CONST_SARIF_VERSION,
        "runs": runs,
    }


def write_sarif(
    findings: list[NormalizedFinding],
    destination: Path,
    outcomes: Mapping[str, ScanOutcome] | None = None,
) -> Path:
    """Write a SARIF document to disk, returning the path written."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    document = to_sarif(findings, outcomes)
    destination.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    return destination


# =============================================================================
# Ingestion
# =============================================================================


def _driver_name(run: dict[str, Any]) -> str:
    """Resolve the tool name for a run, falling back when the driver is absent."""
    tool = run.get("tool")
    if isinstance(tool, dict):
        driver = tool.get("driver")
        if isinstance(driver, dict):
            name = driver.get("name")
            if isinstance(name, str) and name.strip():
                return name.strip()
    return "unknown"


def _driver_rules(run: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the rule descriptors declared by a run's driver."""
    tool = run.get("tool")
    driver = tool.get("driver") if isinstance(tool, dict) else None
    rules = driver.get("rules") if isinstance(driver, dict) else None
    return [rule for rule in rules if isinstance(rule, dict)] if isinstance(rules, list) else []


def _resolve_rule(result: dict[str, Any], rules: list[dict[str, Any]]) -> dict[str, Any]:
    """Resolve the rule a result refers to, by id or by index."""
    rule_id = result.get("ruleId")
    if isinstance(rule_id, str):
        for rule in rules:
            if rule.get("id") == rule_id:
                return rule
    index = result.get("ruleIndex")
    if isinstance(index, int) and 0 <= index < len(rules):
        return rules[index]
    return {}


def _severity_from(result: dict[str, Any], rule: dict[str, Any]) -> str:
    """Derive a severity from a result's level or its rule's security-severity score.

    The numeric score is preferred where present, because `level` collapses critical and
    high into `error` and that distinction is the one a triage queue is ordered by.
    """
    properties = rule.get("properties")
    if isinstance(properties, dict):
        score = properties.get(CONST_SARIF_SECURITY_SEVERITY_PROPERTY)
        severity = _severity_from_score(score)
        if severity:
            return severity

    result_properties = result.get("properties")
    if isinstance(result_properties, dict):
        declared = result_properties.get("severity")
        if isinstance(declared, str) and declared.strip():
            return normalize_severity(declared)

    level = result.get("level")
    if isinstance(level, str) and level in CONST_SARIF_LEVELS:
        return CONST_SARIF_LEVEL_TO_SEVERITY[level]
    # SARIF's default level when unspecified is "warning".
    return CONST_SARIF_LEVEL_TO_SEVERITY[CONST_SARIF_LEVEL_WARNING]


def _severity_from_score(score: Any) -> str | None:
    """Map GitHub's numeric security-severity onto the shared vocabulary."""
    if score is None:
        return None
    try:
        value = float(score)
    except TypeError, ValueError:
        return None
    if value >= 9.0:
        return "CRITICAL"
    if value >= 7.0:
        return "HIGH"
    if value >= 4.0:
        return "MEDIUM"
    if value > 0.0:
        return "LOW"
    return "INFO"


def _text_of(container: Any, key: str) -> str:
    """Read a SARIF multiformat message string."""
    if isinstance(container, dict):
        nested = container.get(key)
        if isinstance(nested, dict):
            text = nested.get("text")
            if isinstance(text, str):
                return text
        if isinstance(nested, str):
            return nested
    return ""


def _resolved_uri(artifact: dict[str, Any], base_ids: Mapping[str, Any]) -> str:
    """The URI of an artifact location, resolved through the chain of its `uriBaseId` in the
    `originalUriBaseIds` of its run (SARIF 2.1.0, 3.4.4 and 3.14.14).

    The chain stops at a base id that it met before, and at a base id that the run does not
    define. The URI then stays relative: a consumer finds the artifact from other information.

    Raises :class:`SarifError` when the URI or a base URI of the chain is malformed.
    """
    uri: str = artifact["uri"]
    base_id = artifact.get("uriBaseId")
    met: set[str] = set()
    while isinstance(base_id, str) and base_id not in met:
        met.add(base_id)
        base = base_ids.get(base_id)
        if not isinstance(base, dict):
            break
        base_uri = base.get("uri")
        if isinstance(base_uri, str):
            try:
                uri = urljoin(base_uri, uri)
            except ValueError as exc:
                raise SarifError(
                    f"artifact URI '{uri}' does not resolve against the base URI '{base_uri}' "
                    f"of '{base_id}': {exc}"
                ) from exc
        base_id = base.get("uriBaseId")
    return uri


def _decoded_path(uri: str) -> str:
    """The path that a URI names: the local path of a `file` URI, else the URI with each
    percent escape decoded. A relative URI stays relative.

    Raises :class:`SarifError` for a `file` URI that names a host or is not absolute, which names
    no local path.
    """
    try:
        if urlsplit(uri).scheme == "file":
            return str(Path.from_uri(uri))
    except ValueError as exc:
        raise SarifError(f"artifact URI '{uri}' names no local path: {exc}") from exc
    return unquote(uri)


def _physical_location_of(
    location: dict[str, Any], base_ids: Mapping[str, Any]
) -> tuple[str, int | None, int | None]:
    physical = location.get("physicalLocation")
    if not isinstance(physical, dict):
        return "", None, None
    path, line, end_line = "", None, None
    artifact = physical.get("artifactLocation")
    if isinstance(artifact, dict) and isinstance(artifact.get("uri"), str):
        path = _decoded_path(_resolved_uri(artifact, base_ids))
    region = physical.get("region")
    if isinstance(region, dict):
        start = region.get("startLine")
        if isinstance(start, int) and start > 0:
            line = start
        end = region.get("endLine")
        if isinstance(end, int) and end > 0:
            end_line = end
    return path, line, end_line


def _logical_symbol_of(location: dict[str, Any]) -> str | None:
    logical = location.get("logicalLocations")
    if isinstance(logical, list) and logical and isinstance(logical[0], dict):
        name = logical[0].get("name")
        if isinstance(name, str) and name.strip():
            return name.strip()
    return None


def _location_of(
    result: dict[str, Any], base_ids: Mapping[str, Any]
) -> tuple[str, int | None, int | None, str | None]:
    """Extract path, line, end line, and logical name from a result's first location."""
    locations = result.get("locations")
    if not isinstance(locations, list) or not locations or not isinstance(locations[0], dict):
        return "", None, None, None
    first = locations[0]
    path, line, end_line = _physical_location_of(first, base_ids)
    symbol = _logical_symbol_of(first)
    return path, line, end_line, symbol


def _driver_version(run: dict[str, Any]) -> str | None:
    """Resolve the tool driver version for a run."""
    tool = run.get("tool")
    if isinstance(tool, dict):
        driver = tool.get("driver")
        if isinstance(driver, dict):
            version = driver.get("version")
            if isinstance(version, str) and version.strip():
                return version.strip()
    return None


def _logical_locations_of(result: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract logical locations from a result's first location."""
    locations = result.get("locations")
    if not isinstance(locations, list) or not locations:
        return []
    first = locations[0]
    if not isinstance(first, dict):
        return []
    logical = first.get("logicalLocations")
    if isinstance(logical, list):
        return [loc for loc in logical if isinstance(loc, dict)]
    return []


def _first_fix_description(result: dict[str, Any]) -> str:
    """The description of the first fix that a result offers (SARIF 2.1.0, 3.27.30 and 3.55.2)."""
    fixes = result.get("fixes")
    if isinstance(fixes, list) and fixes and isinstance(fixes[0], dict):
        return _text_of(fixes[0], "description")
    return ""


def _help_uri_of(rule: dict[str, Any]) -> str:
    """The URI of the documentation of a rule (SARIF 2.1.0, 3.49.12)."""
    help_uri = rule.get("helpUri")
    return help_uri.strip() if isinstance(help_uri, str) else ""


def _finding_from_result(
    result: dict[str, Any],
    rules: list[dict[str, Any]],
    tool: str,
    tool_version: str | None = None,
    base_ids: Mapping[str, Any] | None = None,
) -> NormalizedFinding:
    """Convert one SARIF result into a normalized finding.

    Raises :class:`SarifError` when the URI of the result is malformed or names no local path.
    """
    rule = _resolve_rule(result, rules)
    rule_id = result.get("ruleId") or rule.get("id") or f"{tool}.unknown"
    path, line, end_line, symbol = _location_of(result, base_ids or {})
    help_uri = _help_uri_of(rule)
    message = _text_of(result, "message") or _text_of(rule, "shortDescription")
    raw_fps = result.get("partialFingerprints")
    partial_fps = raw_fps if isinstance(raw_fps, dict) else {}
    raw_props = rule.get("properties")
    rule_props = raw_props if isinstance(raw_props, dict) else {}
    raw_base = result.get("baselineState")
    baseline_state = raw_base.strip() if isinstance(raw_base, str) and raw_base.strip() else None
    logical_locs = _logical_locations_of(result)

    return NormalizedFinding(
        tool=tool,
        rule_id=str(rule_id),
        severity=_severity_from(result, rule),
        message=message or str(rule_id),
        path=path,
        line=line,
        end_line=end_line,
        symbol=symbol,
        description=_text_of(rule, "fullDescription") or message,
        fix=_text_of(rule, "help"),
        references=(help_uri,) if help_uri else (),
        tool_version=tool_version,
        partial_fingerprints=partial_fps,
        rule_properties=rule_props,
        baseline_state=baseline_state,
        logical_locations=tuple(logical_locs),
        fix_description=_first_fix_description(result),
    )


def from_sarif(document: Any) -> list[NormalizedFinding]:
    """Parse a SARIF document into normalized findings.

    Raises :class:`SarifError` when the document is not SARIF at all. A malformed *result*
    inside an otherwise valid document is skipped rather than fatal: discarding an entire
    scan because one tool emitted one bad entry loses every real finding alongside it. A result
    whose URI is malformed, or whose `file` URI names no local path, is such a result, and a
    warning names it.

    The path of a finding is the path that the URI of its first location names, resolved through
    the `originalUriBaseIds` of its run, with each percent escape decoded: the local path of a
    `file` URI, and a relative path for a relative URI.
    """
    if not isinstance(document, dict):
        raise SarifError("SARIF document must be a JSON object")
    version = document.get("version")
    if version != CONST_SARIF_VERSION:
        raise SarifError(f"Unsupported SARIF version '{version}'; expected {CONST_SARIF_VERSION}")
    runs = document.get("runs")
    if not isinstance(runs, list):
        raise SarifError("SARIF document is missing a 'runs' array")

    findings: list[NormalizedFinding] = []
    for run in runs:
        if not isinstance(run, dict):
            continue
        tool = _driver_name(run)
        tool_version = _driver_version(run)
        rules = _driver_rules(run)
        raw_base_ids = run.get("originalUriBaseIds")
        base_ids = raw_base_ids if isinstance(raw_base_ids, dict) else {}
        results = run.get("results")
        if not isinstance(results, list):
            continue
        for result in results:
            if not isinstance(result, dict):
                continue
            try:
                finding = _finding_from_result(
                    result, rules, tool, tool_version=tool_version, base_ids=base_ids
                )
            except SarifError as exc:
                logger.warning("Skipped a SARIF result of %s: %s", tool, exc)
                continue
            findings.append(finding)
    return findings


def findings_from_sarif(
    document: Any,
    *,
    path_of: Callable[[str], str] | None = None,
    text_from_result: bool = False,
) -> list[Finding]:
    """The display findings of a SARIF document, as `from_sarif` reads it.

    `path_of` maps the path of each finding, such as to a path relative to the scanned tree.
    With `text_from_result`, the description of a finding is its message, and its fix is the
    description of the first fix of its result, else a pointer to the `helpUri` of its rule, else
    empty. A tool such as Ruff writes a manual page into the `fullDescription` of a rule and the
    message template into its `help`, so neither describes the result.

    Raises :class:`SarifError` when the document is not SARIF 2.1.0.
    """
    findings: list[Finding] = []
    for normalized in from_sarif(document):
        finding = normalized
        if path_of is not None and finding.path:
            finding = replace(finding, path=path_of(finding.path))
        if text_from_result:
            see = f"See {finding.references[0]}" if finding.references else ""
            finding = replace(
                finding, description=finding.message, fix=finding.fix_description or see
            )
        findings.append(to_finding(finding))
    return findings


def read_sarif(source: Path) -> list[NormalizedFinding]:
    """Read and parse a SARIF document from disk."""
    try:
        document = json.loads(source.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SarifError(f"'{source}' is not valid JSON: {exc}") from exc
    return from_sarif(document)


__all__ = [
    "SarifError",
    "findings_from_sarif",
    "from_sarif",
    "read_sarif",
    "to_sarif",
    "write_sarif",
]
