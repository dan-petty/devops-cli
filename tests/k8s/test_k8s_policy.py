"""Unit tests for Kubernetes admission policy validation (Kyverno & OPA)."""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml

from devops_cli.core.serialization import YAML_SAFE_LOADER
from devops_cli.exceptions.k8s import KubernetesError
from devops_cli.k8s.policy import (
    parse_kyverno_output,
    parse_opa_output,
    validate_k8s_policy,
)
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake
from tests.support.paths import FIXTURES

_KYVERNO_REPORT = FIXTURES / "kyverno" / "policy-report.json"
_KYVERNO_PARSE_ERROR_STDERR = FIXTURES / "kyverno" / "parse-error-stderr.txt"
_KYVERNO_KUSTOMIZATION_STDERR = FIXTURES / "kyverno" / "kustomization-stderr.txt"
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
    """A line that is no `package` declaration gives no query."""
    manifest = tmp_path / "pod.yaml"
    manifest.write_text("apiVersion: v1\nkind: Pod\n")
    policies = tmp_path / "policies"
    policies.mkdir()
    (policies / "a.rego").write_text(
        '# package ignored\n\npackage k8s["a b"] # note\n\n'
        "note := `\npackage other\n`\n\ndefault deny := false\n"
    )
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

    assert result.exit_code == 0
    assert [call.argv[-1] for call in process_fake.calls] == ['data.k8s["a b"].deny']


def test_cli_validate_policy_fails_on_an_unreadable_rego_file(
    cli: Callable[..., Any], process_fake: ProcessFake, tmp_path: Path
) -> None:
    """A `.rego` file that the policy discovery cannot read is an error that names the file,
    because a skipped file leaves its deny rule out of the evaluation (#11462)."""
    manifest = tmp_path / "pod.yaml"
    manifest.write_text("apiVersion: v1\nkind: Pod\n")
    policies = tmp_path / "policies"
    policies.mkdir()
    (policies / "a.rego").write_text("package k8s\n\ndefault deny := false\n")
    unreadable = policies / "b.rego"
    unreadable.write_text("package ignored.too\n")
    unreadable.chmod(0)
    try:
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

    assert result.exit_code != 0
    assert "b.rego" in result.output
    assert "All manifests passed" not in result.output
    assert process_fake.calls == []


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


def test_cli_validate_policy_fails_on_a_rego_file_with_no_package(
    cli: Callable[..., Any], process_fake: ProcessFake, tmp_path: Path
) -> None:
    """A `.rego` file whose package name the discovery cannot read is an error that names the
    file, because a skipped file leaves its deny rule out of the evaluation (#11462)."""
    manifest = tmp_path / "pod.yaml"
    manifest.write_text("apiVersion: v1\nkind: Pod\n")
    policy = tmp_path / "policy.rego"
    policy.write_text("default deny := false\n")

    result = cli(
        "k8s", "validate-policy", str(manifest), "--engine", "opa", "--policy", str(policy)
    )

    assert result.exit_code != 0
    assert "policy.rego" in result.output
    assert "All manifests passed" not in result.output
    assert process_fake.calls == []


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


def _opa_input_document(call: ProcessCall) -> Any:
    """The YAML document that an `opa eval` call gives to `--input`."""
    path = Path(call.argv[call.argv.index("--input") + 1])
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def test_cli_validate_policy_opa_reads_the_second_document(
    cli: Callable[..., Any], process_fake: ProcessFake, tmp_path: Path
) -> None:
    """`opa eval --input` reads only the first YAML document of a file. The command gives each
    document to a run of its own, so a violating second document fails it (#11462)."""
    manifest = tmp_path / "multi.yaml"
    manifest.write_text(
        "apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: settings\n---\n"
        "apiVersion: v1\nkind: Pod\nmetadata:\n  name: root-pod\n",
        encoding="utf-8",
    )
    evaluated: list[str] = []

    def answer(call: ProcessCall) -> subprocess.CompletedProcess[str]:
        document = _opa_input_document(call)
        evaluated.append(str(document["kind"]))
        value: Any = ["root user is not allowed"] if document["kind"] == "Pod" else False
        return subprocess.CompletedProcess(
            call.argv, 0, stdout=_opa_eval("data.deny", value), stderr=""
        )

    process_fake.answer(lambda call: call.argv[0] == "opa", ProcessAnswer(side_effect=answer))

    result = cli("k8s", "validate-policy", str(manifest), "--engine", "opa", "--json")

    payload = json.loads(result.output)
    assert (result.exit_code, evaluated) == (1, ["ConfigMap", "Pod"])
    assert [(entry["rule_name"], entry["status"]) for entry in payload["rule_results"]] == [
        ("deny", "pass"),
        ("deny", "fail"),
    ]
    assert "All manifests passed" not in result.output


@pytest.mark.parametrize(
    ("pod_value", "failure"),
    [(None, "no rule result"), (["root user is not allowed"], None)],
    ids=["clean", "violation"],
)
def test_cli_validate_policy_opa_fails_on_a_document_with_no_rule_result(
    cli: Callable[..., Any],
    process_fake: ProcessFake,
    tmp_path: Path,
    pod_value: Any,
    failure: str | None,
) -> None:
    """A policy without `default deny := false` can give a result for one document and none for
    another. The command does not pass a document that no rule judged, and it names the
    document. A violation in the file shows in the report (#11462)."""
    manifest = tmp_path / "multi.yaml"
    kinds = ["ConfigMap", "Secret", "Pod"]
    manifest.write_text(
        "---\n".join(f"apiVersion: v1\nkind: {kind}\n" for kind in kinds), encoding="utf-8"
    )
    values = {"ConfigMap": False, "Secret": None, "Pod": pod_value}

    def answer(call: ProcessCall) -> subprocess.CompletedProcess[str]:
        value = values[_opa_input_document(call)["kind"]]
        stdout = "{}" if value is None else _opa_eval("data.deny", value)
        return subprocess.CompletedProcess(call.argv, 0, stdout=stdout, stderr="")

    process_fake.answer(lambda call: call.argv[0] == "opa", ProcessAnswer(side_effect=answer))

    result = cli("k8s", "validate-policy", str(manifest), "--engine", "opa")

    output = " ".join(result.output.split())
    assert (result.exit_code != 0, "All manifests passed" in output) == (True, False)
    assert ("OPA evaluated rule: deny" in output, "no rule result" in output) == (
        failure is None,
        failure is not None,
    )
    assert ("document 2, 3" in output) == (failure is not None)


def test_cli_validate_policy_opa_reads_an_indented_document(
    cli: Callable[..., Any], process_fake: ProcessFake, tmp_path: Path
) -> None:
    """Each document keeps the indentation of its first line, so an indented document is still
    valid YAML when `opa eval` reads it (#11462)."""
    manifest = tmp_path / "indented.yaml"
    manifest.write_text(
        "  apiVersion: v1\n  kind: ConfigMap\n--- {apiVersion: v1, kind: Pod}\n",
        encoding="utf-8",
    )
    seen: list[Any] = []

    def answer(call: ProcessCall) -> subprocess.CompletedProcess[str]:
        seen.append(_opa_input_document(call))
        return subprocess.CompletedProcess(
            call.argv, 0, stdout=_opa_eval("data.deny", False), stderr=""
        )

    process_fake.answer(lambda call: call.argv[0] == "opa", ProcessAnswer(side_effect=answer))

    result = cli("k8s", "validate-policy", str(manifest), "--engine", "opa")

    assert result.exit_code == 0, result.output
    assert seen == [
        {"apiVersion": "v1", "kind": "ConfigMap"},
        {"apiVersion": "v1", "kind": "Pod"},
    ]


@pytest.mark.parametrize(
    ("text", "documents"),
    [
        pytest.param(b'{\n\t"kind": "Pod"\n}\n', [{"kind": "Pod"}], id="json-with-tab-indent"),
        pytest.param(b"kind: Pod\t# note\n", [{"kind": "Pod"}], id="tab-before-comment"),
        pytest.param(b'{"kind": "\\ud83d\\ude00"}', [{"kind": "\U0001f600"}], id="json-escape"),
        pytest.param(b'\xef\xbb\xbf{"kind": "Pod"}', [{"kind": "Pod"}], id="json-with-bom"),
        pytest.param(
            b"\xef\xbb\xbfkind: Pod\n---\nkind: Secret\n",
            [{"kind": "Pod"}, {"kind": "Secret"}],
            id="yaml-with-bom",
        ),
    ],
)
def test_cli_validate_policy_opa_reads_each_text_that_opa_reads(
    cli: Callable[..., Any],
    process_fake: ProcessFake,
    tmp_path: Path,
    text: bytes,
    documents: list[dict[str, str]],
) -> None:
    """OPA reads a tab between tokens, each JSON escape and a byte order mark. The document split
    refuses none of them and loses no character (#11462)."""
    manifest = tmp_path / "manifest.yaml"
    manifest.write_bytes(text)
    seen: list[Any] = []

    def answer(call: ProcessCall) -> subprocess.CompletedProcess[str]:
        document = Path(call.argv[call.argv.index("--input") + 1]).read_text(encoding="utf-8")
        is_json = document.startswith("{")
        seen.extend(
            [json.loads(document)] if is_json else yaml.load_all(document, Loader=YAML_SAFE_LOADER)
        )
        return subprocess.CompletedProcess(
            call.argv, 0, stdout=_opa_eval("data.deny", False), stderr=""
        )

    process_fake.answer(lambda call: call.argv[0] == "opa", ProcessAnswer(side_effect=answer))

    result = cli("k8s", "validate-policy", str(manifest), "--engine", "opa")

    assert result.exit_code == 0, result.output
    assert seen == documents


def test_cli_validate_policy_opa_keeps_manifest_values_unchanged(
    cli: Callable[..., Any], process_fake: ProcessFake, tmp_path: Path
) -> None:
    """A manifest value such as `yes` or `off` reaches OPA as the string the file holds. PyYAML
    reads them as booleans and a re-dump would give OPA a different document (#11462)."""
    manifest = tmp_path / "configmap.yaml"
    manifest.write_text(
        "apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: settings\n"
        "data:\n  enable: yes\n  stop: off\n",
        encoding="utf-8",
    )
    seen: list[str] = []

    def answer(call: ProcessCall) -> subprocess.CompletedProcess[str]:
        path = Path(call.argv[call.argv.index("--input") + 1])
        seen.append(path.read_text(encoding="utf-8"))
        return subprocess.CompletedProcess(
            call.argv, 0, stdout=_opa_eval("data.deny", False), stderr=""
        )

    process_fake.answer(lambda call: call.argv[0] == "opa", ProcessAnswer(side_effect=answer))

    result = cli("k8s", "validate-policy", str(manifest), "--engine", "opa")

    assert result.exit_code == 0, result.output
    assert len(seen) == 1
    assert "enable: yes" in seen[0]
    assert "stop: off" in seen[0]
    loaded = yaml.load(seen[0], Loader=yaml.BaseLoader)
    assert loaded["data"] == {"enable": "yes", "stop": "off"}


def test_cli_validate_policy_opa_evaluates_one_document_once(
    cli: Callable[..., Any], process_fake: ProcessFake, tmp_path: Path
) -> None:
    """A manifest file of one document gives one `opa eval` run for each query (#11462)."""
    manifest = tmp_path / "pod.yaml"
    manifest.write_text(
        "apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: settings\n", encoding="utf-8"
    )
    policy = tmp_path / "k8s.rego"
    policy.write_text("package k8s\n\ndefault deny := false\n")
    process_fake.answer(*_opa_answer("data.k8s.deny", False))

    result = cli(
        "k8s", "validate-policy", str(manifest), "--engine", "opa", "--policy", str(policy)
    )

    assert (result.exit_code, len(process_fake.calls)) == (0, 1)
    assert "All manifests passed OPA policy evaluation" in result.output


@pytest.mark.parametrize(
    "content",
    ["", "---\n", "broken: [unclosed\n"],
    ids=["empty", "separators-only", "invalid-yaml"],
)
def test_cli_validate_policy_opa_refuses_a_manifest_with_no_document(
    cli: Callable[..., Any],
    process_fake: ProcessFake,
    tmp_path: Path,
    content: str,
) -> None:
    """An empty manifest file, a file of separators only and a file that does not parse are
    errors that name the file, and the command starts no `opa eval` (#11462)."""
    manifest = tmp_path / "pod.yaml"
    manifest.write_text(content, encoding="utf-8")

    result = cli("k8s", "validate-policy", str(manifest), "--engine", "opa")

    assert result.exit_code != 0
    assert str(manifest) in "".join(result.output.split())
    assert "All manifests passed" not in result.output
    assert process_fake.calls == []


def test_cli_validate_policy_opa_refuses_a_manifest_folder(
    cli: Callable[..., Any], process_fake: ProcessFake, tmp_path: Path
) -> None:
    """A manifest path that is a folder is no manifest file, so the command fails and starts no
    `opa eval` (#11462)."""
    folder = tmp_path / "manifests"
    folder.mkdir()
    policy = tmp_path / "k8s.rego"
    policy.write_text("package k8s\n\ndefault deny := false\n")

    result = cli("k8s", "validate-policy", str(folder), "--engine", "opa", "--policy", str(policy))

    assert result.exit_code != 0
    assert str(folder) in "".join(result.output.split())
    assert "All manifests passed" not in result.output
    assert process_fake.calls == []


def test_cli_validate_policy_opa_reads_a_rego_file_with_a_byte_order_mark(
    cli: Callable[..., Any], process_fake: ProcessFake, tmp_path: Path
) -> None:
    """A byte order mark before `package k8s` does not hide the package name, so the command
    queries `data.k8s.deny` and fails on the Pod (#11462)."""
    manifest = tmp_path / "pod.yaml"
    manifest.write_text("apiVersion: v1\nkind: Pod\n")
    policies = tmp_path / "policies"
    policies.mkdir()
    (policies / "a.rego").write_text("package clean\n\ndefault deny := false\n")
    (policies / "b.rego").write_bytes(b"\xef\xbb\xbfpackage k8s\n\ndefault deny := true\n")
    process_fake.answer(*_opa_answer("data.clean.deny", False))
    process_fake.answer(*_opa_answer("data.k8s.deny", True))

    result = cli(
        "k8s",
        "validate-policy",
        str(manifest),
        "--engine",
        "opa",
        "--policy",
        str(policies),
    )

    assert result.exit_code != 0
    assert [call.argv[-1] for call in process_fake.calls] == [
        "data.clean.deny",
        "data.k8s.deny",
    ]
    assert "All manifests passed" not in result.output


def test_cli_validate_policy_fails_on_a_rego_file_that_is_not_utf8(
    cli: Callable[..., Any], process_fake: ProcessFake, tmp_path: Path
) -> None:
    """A `.rego` file that is not UTF-8 fails the command with an error that names the file, and
    the command starts no `opa eval` (#11462)."""
    manifest = tmp_path / "pod.yaml"
    manifest.write_text("apiVersion: v1\nkind: Pod\n")
    policies = tmp_path / "policies"
    policies.mkdir()
    (policies / "a.rego").write_text("package clean\n\ndefault deny := false\n")
    (policies / "b.rego").write_bytes(b"package k8s\n# caf\xe9\ndefault deny := true\n")

    result = cli(
        "k8s",
        "validate-policy",
        str(manifest),
        "--engine",
        "opa",
        "--policy",
        str(policies),
    )

    assert result.exit_code != 0
    assert "b.rego" in "".join(result.output.split())
    assert "All manifests passed" not in result.output
    assert process_fake.calls == []


def test_cli_validate_policy_fails_on_a_manifest_that_is_not_utf8(
    cli: Callable[..., Any], process_fake: ProcessFake, tmp_path: Path
) -> None:
    """A manifest file that is not UTF-8 fails the command with an error that names the file, and
    the command starts no `opa eval` (#11462)."""
    manifest = tmp_path / "pod.yaml"
    manifest.write_bytes(b"apiVersion: v1\n# caf\xe9\nkind: Pod\n")

    result = cli("k8s", "validate-policy", str(manifest), "--engine", "opa")

    assert result.exit_code != 0
    assert str(manifest) in "".join(result.output.split())
    assert "All manifests passed" not in result.output
    assert process_fake.calls == []


def test_cli_validate_policy_fails_on_a_rego_file_without_a_readable_package(
    cli: Callable[..., Any], process_fake: ProcessFake, tmp_path: Path
) -> None:
    """A `.rego` file whose `package` and `k8s` tokens are on two lines gives no query. The
    command fails and names the file (#11462)."""
    manifest = tmp_path / "pod.yaml"
    manifest.write_text("apiVersion: v1\nkind: Pod\n")
    policies = tmp_path / "policies"
    policies.mkdir()
    (policies / "a.rego").write_text("package clean\n\ndefault deny := false\n")
    (policies / "b.rego").write_text("package\nk8s\n\ndefault deny := true\n")

    result = cli(
        "k8s",
        "validate-policy",
        str(manifest),
        "--engine",
        "opa",
        "--policy",
        str(policies),
    )

    assert result.exit_code != 0
    assert "b.rego" in "".join(result.output.split())
    assert "All manifests passed" not in result.output
    assert process_fake.calls == []


@pytest.mark.parametrize("line_break", ["\u2028", "\r"])
def test_cli_validate_policy_reads_the_package_from_the_declaration_only(
    cli: Callable[..., Any], process_fake: ProcessFake, tmp_path: Path, line_break: str
) -> None:
    """A line `package other` in a comment or in a raw string is no declaration, and a comment ends
    only at a line feed. The line does not hide that the name of the package is on a second line
    (#11462)."""
    manifest = tmp_path / "pod.yaml"
    manifest.write_text("apiVersion: v1\nkind: Pod\n")
    policy = tmp_path / "b.rego"
    policy.write_text(
        f"# note{line_break}package other\n\npackage\nk8s\n\ntext := `\npackage other\n`\n",
        encoding="utf-8",
        newline="",
    )

    result = cli(
        "k8s", "validate-policy", str(manifest), "--engine", "opa", "--policy", str(policy)
    )

    assert result.exit_code != 0
    assert "b.rego" in "".join(result.output.split())
    assert process_fake.calls == []


def test_cli_validate_policy_reads_no_folder_as_a_rego_file(
    cli: Callable[..., Any], process_fake: ProcessFake, tmp_path: Path
) -> None:
    """A folder whose name ends in `.rego` is no policy file. The command reads the files in it
    (#11462)."""
    manifest = tmp_path / "pod.yaml"
    manifest.write_text("apiVersion: v1\nkind: Pod\n")
    folder = tmp_path / "policies" / "k8s.rego"
    folder.mkdir(parents=True)
    (folder / "pod.rego").write_text("package k8s.pod\n\ndefault deny := false\n")
    process_fake.answer(*_opa_answer("data.k8s.pod.deny", False))

    result = cli(
        "k8s", "validate-policy", str(manifest), "--engine", "opa", "--policy", str(folder.parent)
    )

    assert result.exit_code == 0, result.output
    assert [call.argv[-1] for call in process_fake.calls] == ["data.k8s.pod.deny"]


def test_cli_validate_policy_defaults_to_the_deny_query_for_a_manifest_data_path(
    cli: Callable[..., Any], process_fake: ProcessFake, tmp_path: Path
) -> None:
    """With no `--policy` option the data path is the manifest, which is no `.rego` file, so the
    query is `data.deny` (#11462)."""
    manifest = tmp_path / "pod.yaml"
    manifest.write_text("apiVersion: v1\nkind: Pod\n")
    process_fake.answer(*_opa_answer("data.deny", False))

    result = cli("k8s", "validate-policy", str(manifest), "--engine", "opa")

    assert result.exit_code == 0
    assert process_fake.calls[-1].argv[-1] == "data.deny"


def test_cli_validate_policy_fails_on_a_kyverno_parse_error(
    cli: Callable[..., Any], process_fake: ProcessFake, tmp_path: Path
) -> None:
    """Kyverno skips a policy document that it cannot parse, exits 0 and gives a report of the
    other policies. The recorded stderr of Kyverno 1.20.0 with `-v 0` fails the command
    (#11462)."""
    manifest = tmp_path / "pod.yaml"
    manifest.write_text("apiVersion: v1\nkind: Pod\n")
    process_fake.answer(
        lambda call: call.argv[0] == "kyverno",
        ProcessAnswer(
            returncode=0,
            stdout=_kyverno_report(_kyverno_result()),
            stderr=_KYVERNO_PARSE_ERROR_STDERR.read_text(encoding="utf-8"),
        ),
    )

    result = cli("k8s", "validate-policy", str(manifest), "--engine", "kyverno")

    assert result.exit_code != 0
    assert "Non-fatal parsing error for single document" in result.output
    assert "All manifests passed" not in result.output


def test_cli_validate_policy_passes_a_kustomization_in_the_policy_folder(
    cli: Callable[..., Any], process_fake: ProcessFake, tmp_path: Path
) -> None:
    """A kustomization document is no policy. Kyverno 1.20.0 writes a parse error for it, and the
    recorded stderr does not fail the command (#11462)."""
    manifest = tmp_path / "pod.yaml"
    manifest.write_text("apiVersion: v1\nkind: Pod\n")
    process_fake.answer(
        lambda call: call.argv[0] == "kyverno",
        ProcessAnswer(
            returncode=0,
            stdout=_kyverno_report(_kyverno_result()),
            stderr=_KYVERNO_KUSTOMIZATION_STDERR.read_text(encoding="utf-8"),
        ),
    )

    result = cli("k8s", "validate-policy", str(manifest), "--engine", "kyverno")

    assert result.exit_code == 0, result.output
    assert "All manifests passed" in result.output


def test_cli_validate_policy_prints_a_message_with_brackets(
    cli: Callable[..., Any], process_fake: ProcessFake, tmp_path: Path
) -> None:
    """A Kyverno message with brackets renders as the tool wrote it, and the table raises no
    markup error (#11462)."""
    manifest = tmp_path / "pod.yaml"
    manifest.write_text("apiVersion: v1\nkind: Pod\n")
    process_fake.answer(
        lambda call: call.argv[0] == "kyverno",
        ProcessAnswer(
            returncode=1,
            stdout=_kyverno_report(
                _kyverno_result(
                    result="fail",
                    rule="check-label",
                    message="disallow [/x] label",
                    resources=[{"kind": "Pod", "name": "bad"}],
                )
            ),
        ),
    )

    result = cli("k8s", "validate-policy", str(manifest), "--engine", "kyverno")

    assert result.exit_code != 0
    assert "disallow [/x] label" in " ".join(result.output.split())
    assert "UNEXPECTED_ERROR" not in result.output
