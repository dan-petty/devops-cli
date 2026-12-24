# Design

## Context

See proposal.md - Why. The current code leaves unparseable YAML files out of kubeconform, returns from `validate_cmd` with code 0 after printing findings, calls Kyverno with the resource-output flag, reads a report shape that Kyverno does not write, returns an empty list for an unreadable report, and marks every true OPA binding as `fail`. The proofs are `src/devops_cli/security/kubeconform.py:33-41` and `:79-87`, `src/devops_cli/commands/k8s/security_audit.py:402-411`, `src/devops_cli/config/commands.py:311` and `:321-324`, and `src/devops_cli/k8s/policy.py:47-58` and `:88`.

Kyverno and OPA are not in the dev container. kubeconform `v0.8.0` is on PATH.

## Goals / Non-Goals

**Goals:**

- kubeconform reports each YAML file that fails to parse, and the command exits 1 on each finding.
- `devops k8s validate-policy` reads the JSON policy report of Kyverno 1.20 and the JSON output of OPA eval, and fails on an empty or unreadable report.

**Non-Goals:**

- Replace kubeconform, Kyverno CLI or OPA, or add a new policy engine.
- Report a valid non-manifest YAML file (a Helm values file, a workflow) as a finding, or exclude a Helm template differently from #2214 closed as completed.
- Change the command options, the table columns or the JSON field names of `PolicyRuleResult`.

## Decisions

### Send unparseable non-template YAML to kubeconform

`kubernetes_manifests` returns each path that `is_kubernetes_manifest` accepts, plus each YAML path for which `_parse_documents` returns `None` and whose text does not hold Go template delimiters (`{{` and `}}`). `is_kubernetes_manifest` keeps its current contract, because the review pipeline uses it to select files (`src/devops_cli/ai/review/pipeline.py:602-605`). `KubeconformScanner.is_applicable` uses `kubernetes_manifests` so that a target with only an unparseable YAML file is applicable.

kubeconform writes a `statusError` resource with an empty `kind` and the YAML error for a file it cannot parse; `_kubeconform_finding` already names such a resource by its manifest alone (`src/devops_cli/security/kubeconform.py:90-110`). The recorded run at `tests/security/test_security_kubeconform.py:185-212` shows the `statusError` shape. Sending the file to kubeconform therefore reuses its finding format and message, with no second parser in devops-cli. A Helm template such as the one at `tests/security/test_security_kubeconform.py:204-206` holds `{{` and `}}`, so the helper keeps it out.

### Exit 1 after printing a finding in each format

`validate_cmd` keeps its current output paths and raises `typer.Exit(1)` after `emit_serialized` when `findings` is non-empty, and after `format_k8s_schema_table` when the table path has findings (`src/devops_cli/commands/k8s/security_audit.py:402-411`). The success message stays on the path with no finding. One exit rule covers table, `--json`, `--format json`, `--format yaml` and `--format yml` because the serialized path has one branch.

### Kyverno flags and report shape

`build_kyverno_validate_cmd` ends with `["--policy-report", "--output-format", "json"]` after the `--resource` argument (`src/devops_cli/config/commands.py:305-314`).

`parse_kyverno_output` splits stdout on lines that contain only `---` and decodes each non-empty document as JSON. Kyverno writes a `ClusterReport` JSON document, then writes `---` before each namespaced `Report` document (`printReports` of Kyverno 1.20.0). It requires each document to be an object with a `results` list, and raises `KubernetesError` when the text is empty, invalid JSON, a document has no `results` list, or all documents hold no results.

Each result entry is an object with string `policy`, `rule`, `result` and `message` fields and an optional `resources` list of objects with `kind` and `name`. The parser returns one `PolicyRuleResult` for each entry, using the first resource when one exists and `Unknown`/`unnamed` otherwise. A `policy`, `rule` or `result` field that is not a string raises `KubernetesError`; the parser never calls `.get` on those fields. The fields come from the OpenReports `ReportResult` JSON tags (`policy`, `rule`, `result`, `message`, `resources`) that Kyverno 1.20 serializes.

Sample source: https://raw.githubusercontent.com/openreports/reports-api/main/config/crd/openreports.io_clusterreports.yaml
Sample source: https://raw.githubusercontent.com/kyverno/kyverno/v1.20.0/cmd/cli/kubectl-kyverno/commands/apply/print.go
Sample source: https://kyverno.io/docs/kyverno-cli/reference/kyverno_apply/

Group 2 records `tests/fixtures/kyverno/policy-report.json` on a host with `kyverno` 1.20.0, from `kyverno apply tests/fixtures/kyverno/policy.yaml --resource tests/fixtures/kyverno/manifest.yaml --policy-report --output-format json`. The fixture is the unedited stdout of Kyverno, with the top-level `kind: ClusterReport`, `apiVersion: openreports.io/v1alpha1` and `results` entries that include a `pass` and a `fail` result. Each entry carries string `policy`, `rule`, `result` and `message` fields and a `resources` list. The first Kyverno parser test reads this file.

### Fail on an empty or unreadable report

Both parsers raise `KubernetesError` for empty text, invalid JSON and a decoded report with no rule results. `validate_k8s_policy` checks a non-zero engine exit before it parses: when the engine exits non-zero and stdout is empty or unreadable, it raises `KubernetesError` with the engine stderr text, which keeps the existing requirement `Policy engine error with no parsed rules fails validate-policy` (`openspec/specs/k8s-policy-validation/spec.md`). When the engine exits 0 and the parser raises, the error reaches the CLI wrapper, which exits non-zero.

### OPA deny-only result and query

`parse_opa_output` decodes the `result` list of OPA eval JSON and raises `KubernetesError` when it is empty or invalid. For a value that is an object, each key becomes a `PolicyRuleResult`; only key `deny` gets `fail` when its value is true or non-empty (for example a non-empty list or object), and every other key, including `allow`, gets `pass`. For a direct scalar, boolean, list or set value from a query on `deny`, the parser returns one `deny` result that fails when the value is `true` or non-empty. A `deny` value of `false`, an empty list or an empty object passes. The result shape is the `ResultSet` of OPA (`v1/rego/resultset.go`, fields `result`, `expressions`, `value`).

`build_opa_eval_cmd` defaults its query to `data.deny`. `validate_k8s_policy` resolves the queries from the policy path with a helper. For a file, the helper reads the `package <name>` declarations of that file. For a directory, the helper reads the `package <name>` declarations of each `.rego` file below the directory, recursively. Each distinct package name gives the query `data.<name>.deny`, in sorted order; dots in the name stay dots, so `package kubernetes.admission` gives `data.kubernetes.admission.deny`. A path that gives no package name gives the query `data.deny`. OPA docs use the form `opa eval --data policy.rego data.policy.allow` for a file with `package policy` (see <https://www.openpolicyagent.org/docs/cli#deps>), so the package path is the query path of the rule. OPA loads each `.rego` file of a directory under its own package path. `data.deny` names no rule of a packaged file, so OPA answers `{}` and the command fails on a valid policy directory. When the helper gives more than one query, `validate_k8s_policy` runs `opa eval` once for each query and appends the rule results in query order. A query with no `result` entry adds no rule result; an internal parse helper returns an empty list for it, while `parse_opa_output` keeps its error for empty or invalid output. The command raises `KubernetesError` when no query gives a rule result.

Sample source: https://raw.githubusercontent.com/open-policy-agent/opa/main/v1/rego/resultset.go

The OPA fixture is `tests/fixtures/opa/eval-output.json`, with a `result` list whose first `expressions` entry holds a `value` object `{"allow": true, "deny": false}`. The first OPA parser test reads this file.

## Rejected alternatives

- **Report a parse failure with a new Finding in the adapter and leave kubeconform out.** Rejected because kubeconform already writes a `statusError` finding for an unparsable file, and `_kubeconform_finding` already formats a resource with an empty `kind` (`src/devops_cli/security/kubeconform.py:90-110`; recorded shape at `tests/security/test_security_kubeconform.py:185-212`). A second parser would duplicate the message and the schema target and would not run when kubeconform is unavailable.
- **Send every YAML file below the target to kubeconform.** Rejected because kubeconform reports a Helm values file, workflow or dashboard as `statusError`; #2214 closed as completed added the manifest filter, and `test_kubeconform_reads_only_the_manifests_that_git_lists` at `tests/security/test_security_kubeconform.py:214-240` confirms that only `app.yaml` is passed.
- **Keep `--output json` on Kyverno and change only the parser.** Rejected because the Kyverno CLI reference gives `-o, --output` as the file or folder of generated resources and gives `-p, --policy-report` with `--output-format json` for a policy report (<https://kyverno.io/docs/kyverno-cli/reference/kyverno_apply/>). `--output json` does not produce the report that the parser reads.
- **Accept only the current list of objects with `policy.name` and `rule.name`.** Rejected because a real policy report has string `policy` and `rule` fields; the OpenReports `ReportResult` type gives `Policy string` and `Rule string` (`report_types.go`). The current test shape at `tests/k8s/test_k8s_policy.py:23-46` is not Kyverno output, and the nested lookup at `src/devops_cli/k8s/policy.py:57-58` raises `AttributeError` on it.
- **Return an empty list from the parser for empty or invalid output.** Rejected because `validate_k8s_policy` maps an empty list to zero failed rules, which prints `All manifests passed ... (0 rules passed)` and exits 0 (`src/devops_cli/commands/k8s/security_audit.py:463-468`).
- **Keep the OPA parser rule mapping or remove the OPA path.** Rejected because the mapping at `src/devops_cli/k8s/policy.py:88` fails a true `allow` rule, and the OPA path has callers: the `opa` engine branch at `src/devops_cli/k8s/policy.py:142-147`, the engine help at `src/devops_cli/lang/en/help.py:578`, and the test at `tests/k8s/test_k8s_policy.py:107-120`. The fix keeps the engine and queries its `deny` rule.
- **Use the fixed query `data.deny` for every file or directory.** Rejected because OPA loads a Rego rule under its `package` path; the OPA CLI example evaluates `data.policy.allow` for `package policy` (<https://www.openpolicyagent.org/docs/cli#deps>). OPA answers `{}` to `data.deny` for a directory of packaged Rego files, so the command fails on a valid policy set. Reading the package declarations of each `.rego` file makes each query name its `deny` rule.

## Risks / Trade-offs

- A malformed YAML file that also holds `{{` and `}}` is treated as a Helm template and stays out, as a Helm template does. The alternative would report Helm templates as findings, against #2214 closed as completed.
- kubeconform reports the YAML parse error in its own language and exit status. A file with no schema still gives a `statusError` finding, as it does for a custom resource.
- Splitting Kyverno output on a line `---` can split a JSON string that holds a line with only `---`. A policy report's string fields do not hold such a line; the decoder still rejects a document that loses its closing quote.

## Open Questions

- Kyverno and OPA are not on PATH in the dev container. Task 2.1 records the Kyverno policy report on a host with `kyverno` 1.20.0 and commits the unedited stdout with its policy and manifest inputs. The OPA fixture follows the documented `ResultSet` shape and the existing OPA test shape.
