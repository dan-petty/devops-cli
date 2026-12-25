"""Kubernetes admission policy validation engine (Kyverno & OPA Gatekeeper)."""

from __future__ import annotations

import contextlib
import json
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any, Final

import yaml
from pydantic import BaseModel, Field

from devops_cli.config.commands import (
    build_kyverno_validate_cmd,
    build_opa_eval_cmd,
)
from devops_cli.config.constants import CONST_KUSTOMIZE_API_GROUP
from devops_cli.config.defaults import DEFAULT_K8S_POLICY_ENGINE
from devops_cli.core.process import run_subprocess
from devops_cli.core.serialization import YAML_SAFE_LOADER
from devops_cli.dry_run import is_dry_run, render_dry_run_result
from devops_cli.exceptions.k8s import KubernetesError
from devops_cli.telemetry.tracer import trace_span

# The start of the JSON policy report of each Kyverno CLI document. Kyverno writes one
# `ClusterReport` document, then a `Report` document after a line `---` (#11303).
_KYVERNO_REPORT_STARTS: Final[tuple[str, ...]] = ('{"kind":"ClusterReport"', '{"kind":"Report"')
# The headings of the list that Kyverno writes when it did not apply a policy. The parser raises
# for them, so a report does not hide the policy that Kyverno skipped or refused (#11303).
_KYVERNO_UNAPPLIED_MARKERS: Final[tuple[str, ...]] = ("Policies Skipped:", "Invalid Policies:")
# The stderr text that Kyverno writes for a policy document that it cannot parse. Kyverno skips
# such a document, exits 0 and gives no result for it (#11462).
_KYVERNO_PARSE_ERROR: Final[str] = "Non-fatal parsing error for single document"
# The part of that text for a kustomization document, which is no policy (#11462).
_KYVERNO_KUSTOMIZATION: Final[str] = f"OpenAPI spec for GV: {CONST_KUSTOMIZE_API_GROUP}/"
# The OPA rule that makes a manifest fail the policy, and the query that names it alone.
_OPA_DENY_RULE: Final[str] = "deny"
_OPA_DEFAULT_QUERY: Final[str] = "data.deny"
_OPA_PACKAGE_KEYWORD: Final[str] = "package"
_OPA_REGO_SUFFIX: Final[str] = ".rego"
_OPA_QUOTE_CHARS: Final[frozenset[str]] = frozenset({'"', "`"})


class PolicyRuleResult(BaseModel):
    """Result of a single policy rule evaluation."""

    policy_name: str
    rule_name: str
    resource_kind: str
    resource_name: str
    status: str  # "pass", "fail", "warn", "skip"
    message: str = ""


class PolicyValidationReport(BaseModel):
    """Aggregated policy validation report."""

    engine: str
    manifest_path: str
    policy_path: str | None = None
    passed_count: int = 0
    failed_count: int = 0
    warning_count: int = 0
    rule_results: list[PolicyRuleResult] = Field(default_factory=list)


def _kyverno_report_text(line: str) -> str | None:
    """The JSON policy report that starts in `line`, or `None` when the line holds no report.

    Kyverno writes the changed resource as YAML before the report of a mutating policy, so a
    report can start in the middle of a line (#11303).
    """
    starts = [index for start in _KYVERNO_REPORT_STARTS if (index := line.find(start)) >= 0]
    return line[min(starts) :] if starts else None


def _decode_kyverno_report(text: str) -> dict[str, Any]:
    """Decode one Kyverno policy report, or raise when it holds no `results` list."""
    try:
        report = json.loads(text)
    except json.JSONDecodeError as exc:
        raise KubernetesError(f"Kyverno policy report is not valid JSON: {exc}") from exc
    if not isinstance(report, dict) or not isinstance(report.get("results"), list):
        raise KubernetesError("Kyverno policy report holds no results list")
    return report


def _kyverno_first_resource(entry: dict[str, Any]) -> dict[str, Any]:
    """The first resource that a policy report entry checked, or an empty object."""
    resources = entry.get("resources")
    if isinstance(resources, list) and resources and isinstance(resources[0], dict):
        return resources[0]
    return {}


def _kyverno_rule_result(entry: Any) -> PolicyRuleResult:
    """One entry of the `results` list of a Kyverno policy report.

    The `policy`, `rule`, `result` and `message` fields of the OpenReports report type are
    strings, and the checked resources are in `resources` (#11303). The `rule` and `message`
    fields have `omitempty`, so an entry can hold neither.
    """
    if not isinstance(entry, dict):
        raise KubernetesError("Kyverno policy report entry is not an object")
    policy_name = entry.get("policy")
    status = entry.get("result")
    rule_name = entry.get("rule", "unknown-rule")
    if not isinstance(policy_name, str) or not isinstance(status, str):
        raise KubernetesError("Kyverno policy report entry has no string policy or result")
    if not isinstance(rule_name, str):
        raise KubernetesError("Kyverno policy report entry has no string rule")
    resource = _kyverno_first_resource(entry)
    message = entry.get("message")
    return PolicyRuleResult(
        policy_name=policy_name,
        rule_name=rule_name,
        resource_kind=str(resource.get("kind", "Unknown")),
        resource_name=str(resource.get("name", "unnamed")),
        status=status.lower(),
        message=message if isinstance(message, str) else "",
    )


def parse_kyverno_output(raw_stdout: str) -> list[PolicyRuleResult]:
    """Parse the JSON policy reports that the Kyverno CLI writes to stdout.

    Each report is one line, and other text comes before the reports. The parser raises
    `KubernetesError` when no line holds a report, when a report is not valid JSON or holds no
    `results` list, when the reports hold no result entry, and when Kyverno lists a policy that
    it skipped or refused (#11303).
    """
    reports: list[dict[str, Any]] = []
    for line in raw_stdout.splitlines():
        text = _kyverno_report_text(line)
        if text is None:
            if any(marker in line for marker in _KYVERNO_UNAPPLIED_MARKERS):
                raise KubernetesError(f"Kyverno did not apply a policy: {line.strip()}")
            continue
        reports.append(_decode_kyverno_report(text))
    if not reports:
        raise KubernetesError("Kyverno wrote no policy report on stdout")
    results = [_kyverno_rule_result(entry) for report in reports for entry in report["results"]]
    if not results:
        raise KubernetesError("Kyverno policy report holds no result")
    return results


def _opa_value_fails(value: Any) -> bool:
    """Report whether the value of the OPA `deny` rule is a violation: true or non-empty."""
    if isinstance(value, bool):
        return value
    return bool(value)


def _opa_rule_result(rule_name: str, value: Any) -> PolicyRuleResult:
    """One rule of an OPA policy document, as a `PolicyRuleResult`.

    Only the rule `deny` fails the check. OPA 1.23.3 returns a non-boolean value for `deny` when
    the rule collects messages: a list, an object or a string (#11303).
    """
    fails = rule_name == _OPA_DENY_RULE and _opa_value_fails(value)
    return PolicyRuleResult(
        policy_name="opa-gatekeeper",
        rule_name=rule_name,
        resource_kind="Manifest",
        resource_name="input",
        status="fail" if fails else "pass",
        message=f"OPA evaluated rule: {rule_name}",
    )


def _parse_opa_expression(expression: Any) -> list[PolicyRuleResult]:
    """Parse one expression of an OPA eval result set, by the query in its `text` field."""
    if not isinstance(expression, dict):
        raise KubernetesError("OPA eval expression is not an object")
    text = expression.get("text")
    if not isinstance(text, str) or "value" not in expression:
        raise KubernetesError("OPA eval expression holds no text or value")
    value = expression["value"]
    if text.endswith(f".{_OPA_DENY_RULE}"):
        return [_opa_rule_result(_OPA_DENY_RULE, value)]
    if not isinstance(value, dict):
        raise KubernetesError(f"OPA eval value of the query '{text}' is not an object")
    return [_opa_rule_result(rule_name, rule) for rule_name, rule in value.items()]


def _parse_opa_eval_entry(entry: Any) -> list[PolicyRuleResult]:
    """Parse one entry of the `result` list of OPA eval output."""
    if not isinstance(entry, dict):
        raise KubernetesError("OPA eval result entry is not an object")
    expressions = entry.get("expressions")
    if not isinstance(expressions, list) or not expressions:
        raise KubernetesError("OPA eval result entry holds no expression")
    return [result for expression in expressions for result in _parse_opa_expression(expression)]


def _parse_opa_eval_stdout(stdout: str) -> list[PolicyRuleResult]:
    """Parse the JSON output of one `opa eval` run.

    Output with no `result` entry gives no rule result: `opa eval` writes such output for a
    package that holds no `deny` rule, and an error report on a non-zero exit (#11303).
    """
    if not stdout.strip():
        raise KubernetesError("OPA eval wrote no output")
    try:
        data = json.loads(stdout)
    except json.JSONDecodeError as exc:
        raise KubernetesError(f"OPA eval output is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise KubernetesError("OPA eval output is not an object")
    entries = data.get("result")
    if entries is None:
        return []
    if not isinstance(entries, list) or not entries:
        raise KubernetesError("OPA eval output holds no result entry")
    return [result for entry in entries for result in _parse_opa_eval_entry(entry)]


def parse_opa_output(stdout: str) -> list[PolicyRuleResult]:
    """Parse JSON output from OPA CLI eval."""
    results = _parse_opa_eval_stdout(stdout)
    if not results:
        raise KubernetesError("OPA eval output holds no rule result")
    return results


def _opa_package_name(text: str) -> str | None:
    """The package path that the Rego `text` declares, or `None` when it declares none.

    The declaration is the first line that is not empty and not a comment. The path ends at the
    next white space outside brackets and quotes, so `package kubernetes["my-app"].x # note` gives
    `kubernetes["my-app"].x` and `package k8s["a b"]` gives `k8s["a b"]`.
    """
    lines = (line.strip() for line in text.split("\n"))
    declaration = next((line for line in lines if line and not line.startswith("#")), "")
    if not declaration.startswith(_OPA_PACKAGE_KEYWORD):
        return None
    rest = declaration[len(_OPA_PACKAGE_KEYWORD) :]
    if not rest[:1].isspace():
        return None
    return _opa_path_token(rest.lstrip()) or None


def _opa_path_token(text: str) -> str:
    """The package path at the start of `text`, to the first white space outside brackets and
    quotes."""
    kept: list[str] = []
    depth = 0
    quote: str | None = None
    for char in text:
        if quote is not None:
            kept.append(char)
            quote = None if char == quote else quote
            continue
        if char in _OPA_QUOTE_CHARS:
            quote = char
        elif char == "[":
            depth += 1
        elif char == "]":
            depth = max(depth - 1, 0)
        elif char.isspace() and depth == 0:
            break
        kept.append(char)
    return "".join(kept)


def _opa_package_names(data_path: Path) -> set[str]:
    """The package names that the `.rego` files of `data_path` declare.

    Each file is decoded as UTF-8 with byte order mark handling, so a byte order mark before the
    `package` declaration does not hide the package name. A readable `.rego` file whose package
    name the discovery cannot read raises `KubernetesError`, because a skipped file leaves its
    `deny` rule out of the evaluation (#11462). A data path that is no `.rego` file keeps the
    fallback query of `_opa_queries`.
    """
    if not data_path.exists():
        return set()
    found = [data_path] if data_path.is_file() else sorted(data_path.rglob(f"*{_OPA_REGO_SUFFIX}"))
    names: set[str] = set()
    for path in (path for path in found if not path.is_dir()):
        try:
            # A Rego comment ends only at a line feed, so a lone carriage return stays as it is.
            text = path.read_text(encoding="utf-8-sig", newline="")
        except (OSError, UnicodeDecodeError) as exc:
            raise KubernetesError(f"OPA policy file {path} cannot be read: {exc}") from exc
        name = _opa_package_name(text)
        if name is not None:
            names.add(name)
        elif path.suffix == _OPA_REGO_SUFFIX:
            raise KubernetesError(
                f"OPA policy file {path} declares no package name that policy evaluation can read"
            )
    return names


def _opa_queries(data_path: Path) -> list[str]:
    """The `opa eval` queries of the policy at `data_path`: `data.<package>.deny` for each
    `package` declaration of its `.rego` files, in sorted order, else `data.deny`.

    The fallback applies to a data path that is no `.rego` file, such as the manifest path of a
    run with no `--policy` option (#11462).
    """
    names = _opa_package_names(data_path)
    return [f"data.{name}.{_OPA_DENY_RULE}" for name in sorted(names)] or [_OPA_DEFAULT_QUERY]


def _engine_failure(engine: str, returncode: int, stdout: str, stderr: str) -> KubernetesError:
    """The error of an engine run that exited non-zero and gave no rule result."""
    detail = (stderr or stdout or f"exit code {returncode}").strip()
    return KubernetesError(
        f"Policy engine '{engine}' failed with exit code {returncode}: {detail}",
        exit_code=returncode,
    )


def _kyverno_parse_error(stderr: str) -> str | None:
    """The first line of `stderr` that names a policy document that Kyverno did not parse, or
    `None` when no line does. A kustomization document is no policy, so its line does not count."""
    for line in stderr.splitlines():
        if _KYVERNO_PARSE_ERROR in line and _KYVERNO_KUSTOMIZATION not in line:
            return line.strip()
    return None


def _rule_results_of_run(
    engine: str,
    cmd: list[str],
    parse: Callable[[str], list[PolicyRuleResult]],
    *,
    stderr_error: Callable[[str], str | None] = lambda _stderr: None,
) -> list[PolicyRuleResult]:
    """Run one policy engine command and parse the rule results of its output.

    A run that exits 127 raises the unavailable error. A stderr line that `stderr_error` returns
    raises the parse error, whatever the exit code and whatever the stdout holds (#11462). A run
    that exits non-zero and gives no rule result raises the engine error, with the stderr text or
    the stdout text when stderr is empty. A parser error on a run that exits 0 reaches the caller
    (#11303).
    """
    res = run_subprocess(cmd, check=False)
    if res.returncode == 127:
        detail = (res.stderr or f"Executable '{cmd[0]}' not found in PATH").strip()
        raise KubernetesError(
            f"Policy engine '{cmd[0]}' is unavailable: {detail}",
            exit_code=127,
        )
    error_line = stderr_error(res.stderr)
    if error_line is not None:
        raise KubernetesError(f"Kyverno did not parse a policy document: {error_line}")
    try:
        rule_results = parse(res.stdout)
    except KubernetesError:
        if res.returncode == 0:
            raise
        rule_results = []
    if res.returncode != 0 and not rule_results:
        raise _engine_failure(engine, res.returncode, res.stdout, res.stderr)
    return rule_results


def _opa_documents(input_path: Path) -> list[str]:
    """The YAML document texts of the manifest file `input_path`.

    A missing path, a path that is no regular file, a file that cannot be read or does not parse,
    and a file that holds no document are errors that name the path. `opa eval --input` reads
    only the first document of a file, so the caller gives each document to a run of its own
    (#11462). Each document keeps its source text, so no YAML type rule changes a value such as
    `yes` before OPA reads it (#11462).
    """
    if not input_path.is_file():
        raise KubernetesError(f"OPA policy evaluation needs a manifest file: {input_path}")
    try:
        text = input_path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        raise KubernetesError(
            f"OPA policy evaluation cannot read manifest {input_path}: {exc}"
        ) from exc
    # JSON is one document. The YAML loader refuses a JSON escape such as `\ud83d`, OPA does not.
    with contextlib.suppress(ValueError):
        json.loads(text)
        return [text]
    try:
        nodes = list(yaml.compose_all(text, Loader=YAML_SAFE_LOADER))
    except yaml.YAMLError as exc:
        raise KubernetesError(f"Manifest {input_path} is not valid YAML: {exc}") from exc
    # A slice starts with its line, because an indented document needs the indent of that line.
    kept = [
        text[node.start_mark.index - node.start_mark.column : node.end_mark.index]
        for node in nodes
        if node is not None and node.end_mark.index > node.start_mark.index
    ]
    if not kept:
        raise KubernetesError(f"OPA policy evaluation found no manifest document in {input_path}")
    return kept


def _opa_rule_results(data_path: Path, input_path: Path) -> list[PolicyRuleResult]:
    """Run `opa eval` for each document of the manifest file and each query of the policy.

    Each document goes to `opa eval --input` in a file of its own, so a second document of the
    manifest file is checked (#11462). The rule results of every document and query are
    collected. A document with no rule result is not checked, so it is an error, also when
    another document gives a result. A violation comes first: its report also fails the command.
    """
    queries = _opa_queries(data_path)
    documents = _opa_documents(input_path)
    results: list[PolicyRuleResult] = []
    unchecked: list[int] = []
    with tempfile.TemporaryDirectory() as folder:
        for index, document in enumerate(documents, start=1):
            document_path = Path(folder) / f"document-{index}.yaml"
            document_path.write_text(document, encoding="utf-8")
            found: list[PolicyRuleResult] = []
            for query in queries:
                cmd = build_opa_eval_cmd(data_path=data_path, input_path=document_path, query=query)
                found.extend(_rule_results_of_run("opa", cmd, _parse_opa_eval_stdout))
            results.extend(found)
            if not found:
                unchecked.append(index)
    if unchecked and all(result.status != "fail" for result in results):
        raise KubernetesError(
            f"OPA eval gave no rule result for the queries {', '.join(queries)} in document "
            f"{', '.join(map(str, unchecked))} of {input_path}. "
            "Add `default deny := false` to the policy."
        )
    return results


def validate_k8s_policy(
    manifest_path: Path,
    policy_path: Path | None = None,
    engine: str = DEFAULT_K8S_POLICY_ENGINE,
    dry_run: bool = False,
) -> PolicyValidationReport:
    """Validate Kubernetes manifests against Kyverno or OPA admission policies."""
    norm_engine = engine.lower().strip()
    if dry_run or is_dry_run():
        mock_rule = PolicyRuleResult(
            policy_name="require-non-root-user",
            rule_name="check-run-as-non-root",
            resource_kind="Deployment",
            resource_name="sample-app",
            status="pass",
            message="[DRY-RUN] Manifest adheres to non-root execution policy.",
        )
        report = PolicyValidationReport(
            engine=norm_engine,
            manifest_path=str(manifest_path),
            policy_path=str(policy_path) if policy_path else None,
            passed_count=1,
            failed_count=0,
            warning_count=0,
            rule_results=[mock_rule],
        )
        render_dry_run_result(
            command="devops k8s validate-policy",
            action="validate_admission_policy",
            details=report.model_dump(),
        )
        return report

    with trace_span("k8s.validate_policy", attributes={"engine": norm_engine}):
        if norm_engine == "opa":
            rule_results = _opa_rule_results(
                data_path=policy_path or manifest_path,
                input_path=manifest_path,
            )
        else:
            cmd = build_kyverno_validate_cmd(manifest_path=manifest_path, policy_path=policy_path)
            rule_results = _rule_results_of_run(
                norm_engine,
                cmd,
                parse_kyverno_output,
                stderr_error=_kyverno_parse_error,
            )

        passed_c = sum(1 for r in rule_results if r.status in ("pass", "success"))
        failed_c = sum(1 for r in rule_results if r.status in ("fail", "error"))
        warn_c = sum(1 for r in rule_results if r.status in ("warn", "warning"))

        return PolicyValidationReport(
            engine=norm_engine,
            manifest_path=str(manifest_path),
            policy_path=str(policy_path) if policy_path else None,
            passed_count=passed_c,
            failed_count=failed_c,
            warning_count=warn_c,
            rule_results=rule_results,
        )


__all__ = [
    "PolicyRuleResult",
    "PolicyValidationReport",
    "parse_kyverno_output",
    "parse_opa_output",
    "validate_k8s_policy",
]
