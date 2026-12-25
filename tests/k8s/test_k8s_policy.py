"""Unit tests for Kubernetes admission policy validation (Kyverno & OPA)."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from devops_cli.exceptions.k8s import KubernetesError
from devops_cli.k8s.policy import (
    parse_kyverno_output,
    parse_opa_output,
    validate_k8s_policy,
)
from tests.support.fakes.process import ProcessAnswer, ProcessFake
from tests.support.paths import FIXTURES

_KYVERNO_REPORT = FIXTURES / "kyverno" / "policy-report.json"
_OPA_EVAL_OUTPUT = FIXTURES / "opa" / "eval-output.json"


def _kyverno_report(*entries: dict[str, Any]) -> str:
    """One Kyverno `ClusterReport` line with the given `results` entries."""
    return json.dumps(
        {
            "kind": "ClusterReport",
            "apiVersion": "openreports.io/v1alpha1",
            "metadata": {"name": "merged"},
            "results": list(entries),
        },
        separators=(",", ":"),
    )


def _kyverno_result(**fields: Any) -> dict[str, Any]:
    """A `pass` entry of a Kyverno policy report, with the fields given."""
    entry: dict[str, Any] = {
        "policy": "require-app-label",
        "rule": "validation",
        "result": "pass",
        "message": "success",
        "resources": [{"kind": "ConfigMap", "name": "labeled"}],
    }
    entry.update(fields)
    return entry


def _opa_eval(text: str, value: Any) -> str:
    """The output of one `opa eval` run whose expression has the query `text` and the `value`."""
    return json.dumps(
        {"result": [{"expressions": [{"text": text, "value": value, "location": {"row": 1}}]}]}
    )


def _opa_answer(
    text: str, value: Any, returncode: int = 0
) -> tuple[Callable[[Any], bool], ProcessAnswer]:
    """An answer for one `opa eval` query of `text`, whichever answer is scripted last."""

    def matches(call: Any) -> bool:
        return call.argv[0] == "opa" and call.argv[-1] == text

    return matches, ProcessAnswer(returncode=returncode, stdout=_opa_eval(text, value))


def test_parse_kyverno_output_reads_the_recorded_policy_report() -> None:
    """A Kyverno 1.20.0 policy report holds string `policy` and `rule` fields and a `resources`
    list. The parser returns one result for each entry (#11303)."""
    results = parse_kyverno_output(_KYVERNO_REPORT.read_text(encoding="utf-8"))

    assert len(results) == 2
    assert (results[0].policy_name, results[0].rule_name, results[0].status) == (
        "require-app-label",
        "validation",
        "pass",
    )
    assert (results[0].resource_kind, results[0].resource_name) == ("ConfigMap", "labeled")
    assert results[0].message == "success"
    assert (results[1].status, results[1].resource_name) == ("fail", "unlabeled")
    assert results[1].message == "The label app is required."


def test_parse_kyverno_output_reads_two_reports_after_markers() -> None:
    """Kyverno writes a `ClusterReport`, then a `Report` after a line `---` (#11303)."""
    first = _kyverno_report(_kyverno_result(resources=[{"kind": "ConfigMap", "name": "one"}]))
    second = json.dumps(
        {
            "kind": "Report",
            "apiVersion": "openreports.io/v1alpha1",
            "results": [_kyverno_result(result="fail", resources=[{"kind": "Pod", "name": "two"}])],
        },
        separators=(",", ":"),
    )

    results = parse_kyverno_output(f"{first}\n---\n{second}\n")

    assert [(result.resource_name, result.status) for result in results] == [
        ("one", "pass"),
        ("two", "fail"),
    ]


def test_parse_kyverno_output_reads_a_report_after_yaml_text() -> None:
    """Kyverno writes the changed resource as YAML before the report of a mutating policy, so the
    report starts in the middle of a line (#11303)."""
    report = _kyverno_report(_kyverno_result())
    stdout = f"apiVersion: v1\nkind: ConfigMap\nMutation has been applied successfully.{report}\n"

    results = parse_kyverno_output(stdout)

    assert [(result.policy_name, result.status) for result in results] == [
        ("require-app-label", "pass")
    ]


def test_parse_kyverno_output_gives_an_empty_message_and_an_unknown_rule() -> None:
    """The `rule` and `message` fields have `omitempty`, so a report entry can hold neither."""
    entry = {"policy": "require-app-label", "result": "pass"}

    results = parse_kyverno_output(_kyverno_report(entry))

    assert (results[0].rule_name, results[0].message) == ("unknown-rule", "")
    assert (results[0].resource_kind, results[0].resource_name) == ("Unknown", "unnamed")


@pytest.mark.parametrize(
    ("stdout", "reason"),
    [
        ("", "no policy report"),
        ("invalid json", "no policy report"),
        ('{"kind":"ClusterReport","results":[', "not valid JSON"),
        ('{"kind":"ClusterReport"}', "no results list"),
        ('{"kind":"ClusterReport","results":[]}', "holds no result"),
        (f"Policies Skipped:\n{_kyverno_report(_kyverno_result())}\n", "did not apply a policy"),
        (f"Invalid Policies:\n{_kyverno_report(_kyverno_result())}\n", "did not apply a policy"),
        (_kyverno_report("not an object"), "not an object"),
        (_kyverno_report({"policy": ["require-app-label"], "result": "pass"}), "string policy"),
        (_kyverno_report({"policy": "p", "rule": 3, "result": "pass"}), "no string rule"),
    ],
    ids=[
        "empty",
        "non-json",
        "cut-report",
        "no-results-list",
        "empty-results",
        "policies-skipped",
        "invalid-policies",
        "entry-not-an-object",
        "policy-not-a-string",
        "rule-not-a-string",
    ],
)
def test_parse_kyverno_output_raises_on_a_report_it_cannot_read(stdout: str, reason: str) -> None:
    """An empty report, text that holds no JSON report and a report of skipped or invalid
    policies are errors, not a pass with 0 rules (#11303)."""
    with pytest.raises(KubernetesError, match=reason):
        parse_kyverno_output(stdout)


def test_parse_opa_output_reads_the_recorded_eval_output() -> None:
    """OPA 1.23.3 answers the query `data.k8s` with `allow: true` and `deny: false`. Only `deny`
    fails the check, so the `allow` rule passes (#11303)."""
    results = parse_opa_output(_OPA_EVAL_OUTPUT.read_text(encoding="utf-8"))

    assert [(result.rule_name, result.status) for result in results] == [
        ("allow", "pass"),
        ("deny", "pass"),
    ]


@pytest.mark.parametrize(
    ("value", "status"),
    [
        (True, "fail"),
        (["root user is not allowed"], "fail"),
        ([], "pass"),
    ],
    ids=["deny-true", "deny-list", "deny-empty-list"],
)
def test_parse_opa_output_fails_only_on_the_deny_rule(value: Any, status: str) -> None:
    """Each key of the query `data.k8s` is a rule name. A true or non-empty `deny` fails, and
    `allow` passes (#11303)."""
    results = parse_opa_output(_opa_eval("data.k8s", {"allow": True, "deny": value}))

    assert [(result.rule_name, result.status) for result in results] == [
        ("allow", "pass"),
        ("deny", status),
    ]


@pytest.mark.parametrize(
    ("value", "status"),
    [
        (True, "fail"),
        (["root user is not allowed"], "fail"),
        ({"root_user": "no root user"}, "fail"),
        ({"deny": False}, "fail"),
        (False, "pass"),
        ([], "pass"),
        ({}, "pass"),
    ],
    ids=[
        "true",
        "list",
        "object",
        "object-key-named-deny",
        "false",
        "empty-list",
        "empty-object",
    ],
)
def test_parse_opa_output_reads_the_deny_rule_of_a_query_for_it(value: Any, status: str) -> None:
    """The query `data.k8s.deny` gives one `deny` result, also when the value is an object that
    the `deny` rule collected (#11303)."""
    results = parse_opa_output(_opa_eval("data.k8s.deny", value))

    assert [(result.rule_name, result.status) for result in results] == [("deny", status)]


@pytest.mark.parametrize(
    ("stdout", "reason"),
    [
        ("", "no output"),
        ("invalid json", "not valid JSON"),
        ("{}", "holds no rule result"),
        ("[]", "not an object"),
        (json.dumps({"result": []}), "holds no result entry"),
        (json.dumps({"result": ["not an object"]}), "result entry is not an object"),
        (json.dumps({"result": [{"expressions": []}]}), "holds no expression"),
        (json.dumps({"result": [{"expressions": ["not an object"]}]}), "expression is not"),
        (json.dumps({"result": [{"expressions": [{"value": True}]}]}), "no text or value"),
        (_opa_eval("data.k8s", True), "is not an object"),
    ],
    ids=[
        "empty",
        "non-json",
        "no-result-entry",
        "output-not-an-object",
        "empty-result-list",
        "result-entry-not-an-object",
        "no-expression",
        "expression-not-an-object",
        "expression-without-text",
        "value-not-an-object",
    ],
)
def test_parse_opa_output_raises_on_output_it_cannot_read(stdout: str, reason: str) -> None:
    """Empty, invalid or empty-result OPA output is an error, not a pass (#11303)."""
    with pytest.raises(KubernetesError, match=reason):
        parse_opa_output(stdout)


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
        ProcessAnswer(returncode=0, stdout=_kyverno_report(_kyverno_result())),
    )
    manifest = tmp_path / "deployment.yaml"
    manifest.write_text("apiVersion: apps/v1\nkind: Deployment\n")
    report = validate_k8s_policy(manifest, engine="kyverno")
    assert report.engine == "kyverno"
    assert report.failed_count == 0
    assert report.passed_count == 1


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


@pytest.mark.parametrize(
    ("returncode", "stdout"),
    [(0, ""), (0, "Policy not found\n"), (0, '{"kind":"ClusterReport"}')],
    ids=["empty", "non-json", "no-results-list"],
)
def test_cli_validate_policy_fails_on_an_empty_or_unreadable_kyverno_report(
    cli: Callable[..., Any],
    process_fake: ProcessFake,
    tmp_path: Path,
    returncode: int,
    stdout: str,
) -> None:
    """Kyverno exits 0 with empty stdout when the policy path does not exist and when no policy
    matches. An empty or unreadable report fails the command (#11303)."""
    manifest = tmp_path / "pod.yaml"
    manifest.write_text("apiVersion: v1\nkind: Pod\n")
    process_fake.answer(
        lambda call: call.argv[0] == "kyverno",
        ProcessAnswer(returncode=returncode, stdout=stdout),
    )

    result = cli("k8s", "validate-policy", str(manifest), "--engine", "kyverno")

    assert result.exit_code != 0
    assert "All manifests passed" not in result.output


def test_cli_validate_policy_passes_with_passing_rule_and_fails_on_violation(
    cli: Callable[..., Any],
    process_fake: ProcessFake,
    tmp_path: Path,
) -> None:
    """Passing rules still exit 0 and failed rules still exit non-zero naming the rule (#9854)."""
    manifest = tmp_path / "pod.yaml"
    manifest.write_text("apiVersion: v1\nkind: Pod\n")
    passing_json = _kyverno_report(_kyverno_result(message="ok"))
    failing_json = _kyverno_report(
        _kyverno_result(
            rule="check-privileged",
            result="fail",
            message="privileged container disallowed",
            resources=[{"kind": "Pod", "name": "bad-pod"}],
        )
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


def test_cli_validate_policy_queries_the_package_of_a_rego_file(
    cli: Callable[..., Any], process_fake: ProcessFake, tmp_path: Path
) -> None:
    """OPA loads a rule under its `package` path, so the query ends with `data.k8s.deny`."""
    manifest = tmp_path / "pod.yaml"
    manifest.write_text("apiVersion: v1\nkind: Pod\n")
    policy = tmp_path / "k8s.rego"
    policy.write_text("package k8s\n\ndefault allow := true\ndefault deny := false\n")
    process_fake.answer(*_opa_answer("data.k8s.deny", False))

    result = cli(
        "k8s", "validate-policy", str(manifest), "--engine", "opa", "--policy", str(policy)
    )

    assert result.exit_code == 0
    assert process_fake.calls[-1].argv[-1] == "data.k8s.deny"


def test_cli_validate_policy_queries_each_package_of_a_rego_directory(
    cli: Callable[..., Any], process_fake: ProcessFake, tmp_path: Path
) -> None:
    """A policy directory holds several packages. The command runs `opa eval` once for each
    `deny` rule and keeps the results of every query."""
    manifest = tmp_path / "pod.yaml"
    manifest.write_text("apiVersion: v1\nkind: Pod\n")
    policies = tmp_path / "policies"
    policies.mkdir()
    (policies / "a.rego").write_text("package k8s\n\ndefault deny := false\n")
    (policies / "b.rego").write_text("package k8s.pod\n\ndefault deny := false\n")
    process_fake.answer(*_opa_answer("data.k8s.deny", False))
    process_fake.answer(*_opa_answer("data.k8s.pod.deny", ["a privileged pod"]))

    result = cli(
        "k8s",
        "validate-policy",
        str(manifest),
        "--engine",
        "opa",
        "--policy",
        str(policies),
        "--json",
    )

    payload = json.loads(result.output)
    assert result.exit_code == 1
    assert [call.argv[-1] for call in process_fake.calls] == [
        "data.k8s.deny",
        "data.k8s.pod.deny",
    ]
    assert [(entry["rule_name"], entry["status"]) for entry in payload["rule_results"]] == [
        ("deny", "pass"),
        ("deny", "fail"),
    ]


def test_cli_validate_policy_queries_a_package_with_a_quoted_part(
    cli: Callable[..., Any], process_fake: ProcessFake, tmp_path: Path
) -> None:
    """A package name with a quoted part holds a space, and the query keeps it whole."""
    manifest = tmp_path / "pod.yaml"
    manifest.write_text("apiVersion: v1\nkind: Pod\n")
    policy = tmp_path / "policy.rego"
    policy.write_text('package k8s["a b"]\n\ndefault deny := false\n')
    process_fake.answer(*_opa_answer('data.k8s["a b"].deny', False))

    result = cli(
        "k8s", "validate-policy", str(manifest), "--engine", "opa", "--policy", str(policy)
    )

    assert result.exit_code == 0
    assert process_fake.calls[-1].argv[-1] == 'data.k8s["a b"].deny'


def test_cli_validate_policy_reads_only_the_package_declarations_of_a_directory(
    cli: Callable[..., Any], process_fake: ProcessFake, tmp_path: Path
) -> None:
    """A line that is no `package` declaration gives no query, and an unreadable file in the
    policy directory is no query either."""
    manifest = tmp_path / "pod.yaml"
    manifest.write_text("apiVersion: v1\nkind: Pod\n")
    policies = tmp_path / "policies"
    policies.mkdir()
    (policies / "a.rego").write_text(
        'package\npackagefoo\n# package ignored\npackage k8s["a b"] # note\ndefault deny := false\n'
    )
    unreadable = policies / "b.rego"
    unreadable.write_text("package ignored.too\n")
    unreadable.chmod(0)
    try:
        process_fake.answer(*_opa_answer('data.k8s["a b"].deny', False))

        result = cli(
            "k8s",
            "validate-policy",
            str(manifest),
            "--engine",
            "opa",
            "--policy",
            str(policies),
        )
    finally:
        unreadable.chmod(0o644)

    assert result.exit_code == 0
    assert [call.argv[-1] for call in process_fake.calls] == ['data.k8s["a b"].deny']


def test_cli_validate_policy_queries_data_deny_for_a_missing_policy_path(
    cli: Callable[..., Any], process_fake: ProcessFake, tmp_path: Path
) -> None:
    """OPA reports a policy path that does not exist, so the query is `data.deny`."""
    manifest = tmp_path / "pod.yaml"
    manifest.write_text("apiVersion: v1\nkind: Pod\n")
    process_fake.answer(*_opa_answer("data.deny", False))

    result = cli(
        "k8s",
        "validate-policy",
        str(manifest),
        "--engine",
        "opa",
        "--policy",
        str(tmp_path / "missing.rego"),
    )

    assert result.exit_code == 0
    assert process_fake.calls[-1].argv[-1] == "data.deny"


def test_cli_validate_policy_queries_data_deny_for_a_rego_file_with_no_package(
    cli: Callable[..., Any], process_fake: ProcessFake, tmp_path: Path
) -> None:
    """A Rego file with no `package` declaration has the query `data.deny`."""
    manifest = tmp_path / "pod.yaml"
    manifest.write_text("apiVersion: v1\nkind: Pod\n")
    policy = tmp_path / "policy.rego"
    policy.write_text("default deny := false\n")
    process_fake.answer(*_opa_answer("data.deny", False))

    result = cli(
        "k8s", "validate-policy", str(manifest), "--engine", "opa", "--policy", str(policy)
    )

    assert result.exit_code == 0
    assert process_fake.calls[-1].argv[-1] == "data.deny"


def test_cli_validate_policy_fails_when_one_opa_query_fails(
    cli: Callable[..., Any], process_fake: ProcessFake, tmp_path: Path
) -> None:
    """OPA exits 2 with the error on stdout for one package of a directory and exits 0 for the
    package beside it. The command fails with the error text (#11303)."""
    manifest = tmp_path / "pod.yaml"
    manifest.write_text("apiVersion: v1\nkind: Pod\n")
    policies = tmp_path / "policies"
    policies.mkdir()
    (policies / "a.rego").write_text("package k8s\n\ndefault deny := false\n")
    (policies / "b.rego").write_text("package k8s.pod\n\ndefault deny := false\n")
    process_fake.answer(*_opa_answer("data.k8s.deny", []))
    process_fake.answer(
        lambda call: call.argv[0] == "opa" and call.argv[-1] == "data.k8s.pod.deny",
        ProcessAnswer(
            returncode=2,
            stdout=json.dumps(
                {"errors": [{"message": "rule data.k8s.pod.deny produced conflicting values"}]}
            ),
        ),
    )

    result = cli(
        "k8s", "validate-policy", str(manifest), "--engine", "opa", "--policy", str(policies)
    )

    assert result.exit_code != 0
    assert "produced conflicting values" in result.output
    assert "All manifests passed" not in result.output


def test_cli_validate_policy_fails_when_no_opa_query_gives_a_rule_result(
    cli: Callable[..., Any], process_fake: ProcessFake, tmp_path: Path
) -> None:
    """A policy with no `deny` rule gives no rule result. The command fails and names the
    correction (#11303)."""
    manifest = tmp_path / "pod.yaml"
    manifest.write_text("apiVersion: v1\nkind: Pod\n")
    policy = tmp_path / "k8s.rego"
    policy.write_text('package k8s\n\nallow if { input.kind == "Pod" }\n')
    process_fake.answer(
        lambda call: call.argv[0] == "opa",
        ProcessAnswer(returncode=0, stdout="{}"),
    )

    result = cli(
        "k8s", "validate-policy", str(manifest), "--engine", "opa", "--policy", str(policy)
    )

    assert result.exit_code != 0
    assert "default deny := false" in result.output
    assert "All manifests passed" not in result.output
