# Design

## Context

See proposal.md - Why. The current code leaves unparseable YAML files out of kubeconform, returns from `k8s_validate` with code 0 after printing findings, calls Kyverno with the resource-output flag, reads a report shape that Kyverno does not write, returns an empty list for an unreadable report, and marks every true OPA binding as `fail`. The proofs are `src/devops_cli/security/kubeconform.py:33-41` and `:79-87`, `src/devops_cli/commands/k8s/security_audit.py:402-411`, `src/devops_cli/config/commands.py:313` and `:320`, and `src/devops_cli/k8s/policy.py:47-58` and `:88`.

Kyverno and OPA are not in the dev container. kubeconform `v0.8.0` is on PATH. The Kyverno and OPA runs that this document cites used the images `ghcr.io/kyverno/kyverno-cli:v1.20.0` and `docker.io/openpolicyagent/opa` (OPA 1.23.3), with `podman run --rm --network none`.

## Goals / Non-Goals

**Goals:**

- kubeconform reports each YAML file that does not parse, and the command exits 1 on each finding.
- `devops k8s validate-policy` reads the JSON policy report of Kyverno 1.20 and the JSON output of OPA eval, and fails on an empty or unreadable report.

**Non-Goals:**

- Replace kubeconform, Kyverno CLI or OPA, or add a new policy engine.
- Report a valid non-manifest YAML file (a Helm values file, a workflow) as a finding, or exclude a Helm template differently from #2214 closed as completed.
- Change the command options, the table columns or the JSON field names of `PolicyRuleResult`.
- Report a JSON file that does not parse. #11303 names YAML files, and a `tsconfig.json` with comments is no manifest.
- Change the outcome of a Kyverno report that holds only `warn` or `skip` results. Such a report is not empty.
- Evaluate each document of a multi-document input file with OPA. `opa eval --input` reads only the first document, before and after this change.

## Decisions

### Send unparseable non-template YAML to kubeconform

`kubernetes_manifests` returns each path that `is_kubernetes_manifest` accepts, plus each `.yaml` or `.yml` path that meets these conditions:

- The file exists and is not larger than `CONST_MAX_INSPECT_FILE_SIZE_BYTES`, as `is_kubernetes_manifest` requires.
- `_parse_documents` returns `None` for the file.
- The text does not hold both `{{` and `}}`. A file that holds both is a Helm template.
- `yaml.compose_all` with `YAML_SAFE_LOADER` (`src/devops_cli/core/serialization.py:40`) raises `yaml.YAMLError`, or one composed document is a mapping with the top-level key `apiVersion`.

The last condition is necessary, because `_parse_documents` also returns `None` for correct YAML. `yaml.safe_load_all` raises `ConstructorError` for a tag or a value that it cannot construct. An `mkdocs.yml` with a `!!python/name:` tag, a CloudFormation template with `!Ref` and a GitLab CI file with `!reference` are such files. kubeconform `v0.8.0` gives `statusError` with `missing 'kind' key` for each of them, so a correct file would become a HIGH finding. `yaml.compose_all` reads the three files, and fails for `bad: [unclosed`, for a tab indent and for an unknown alias. The key must be a key of the document and not a word of the text: a GitLab CI file with a `!reference` tag can hold `apiVersion: v1` in the block text of a script. `YAML_SAFE_LOADER` is the loader of libyaml. It reads a tab before a comment, as kubeconform does, and it raises `yaml.YAMLError` for a very deep nesting, where the pure Python loader raises `RecursionError`.

A document with the top-level key `apiVersion` that PyYAML cannot construct is a manifest. An example is a ConfigMap with the value `op: =`. PyYAML has no constructor for the tag `tag:yaml.org,2002:value`. kubeconform `v0.8.0` reads such a file and validates it against its schema. The current code leaves the file out, so an invalid manifest of this form passes.

`is_kubernetes_manifest` keeps its current contract, because the review pipeline uses it to select files (`src/devops_cli/ai/review/pipeline.py:598-605`). `KubeconformScanner.is_applicable` uses `kubernetes_manifests`. Thus a target with only an unparseable YAML file is applicable.

kubeconform writes a `statusError` resource with an empty `kind` and the YAML error for a file it cannot parse; `_kubeconform_finding` already names such a resource by its manifest alone (`src/devops_cli/security/kubeconform.py:90-110`). The recorded run at `tests/security/test_security_kubeconform.py:185-212` shows the `statusError` shape. Sending the file to kubeconform therefore reuses its finding format and message, with no second parser in devops-cli. A Helm template such as the one at `tests/security/test_security_kubeconform.py:204-206` holds `{{` and `}}`, so the helper keeps it out.

The adapter has three other readers, and each one gets the new findings:

- `devops scan report` runs the adapter from the scanner registry (`src/devops_cli/security/registry.py:36`).
- The agent tool `k8s_validate_manifests` replies with the outcome of the adapter (`src/devops_cli/ai/tools/builtin_tools.py:541-545`). The living requirement `The manifest validation and IaC tools run the pinned adapters` stays true.
- The MCP tool `k8s_validate` runs the command. For a non-zero exit code it raises `ToolError` with the output of the command (`src/devops_cli/ai/mcp/server.py:163-166`), so a client still reads the findings.

At commit `7636bc7a1`, git lists 3,564 `.yaml` and `.yml` files in this repository, and `_parse_documents` reads each of them. Thus the change adds no finding to a scan of this repository.

### Keep the living requirements on a target with no manifest

Two living requirements say that a target with no manifest is `not_applicable`: `kubeconform validates only the manifests of the target` (`openspec/specs/scanner-adapters/spec.md:92-101`) and `A validation that did not run is no pass` (`openspec/specs/k8s-validate/spec.md:8-17`). A folder with only `broken.yaml` holds no manifest, but kubeconform must start for it. The change modifies both requirements to name this case. A target with no manifest and no such file stays `not_applicable`, with the same reason text.

The change also modifies `kubeconform reads the one report object that it writes`. That requirement puts each finding at `<manifest>:<Kind>/<name>`, but a file that does not parse has no kind. The code already gives such a finding at `<manifest>` (`src/devops_cli/security/kubeconform.py:98-101`).

### Exit 1 after printing a finding in each format

`k8s_validate` keeps its current output paths and raises `typer.Exit(1)` after `emit_serialized` when `findings` is non-empty, and after `format_k8s_schema_table` when the table path has findings (`src/devops_cli/commands/k8s/security_audit.py:402-411`). The success message stays on the path with no finding. One exit rule covers table, `--json`, `--format json`, `--format yaml` and `--format yml` because the serialized path has one branch.

### Kyverno flags and report shape

`build_kyverno_validate_cmd` ends with `["--policy-report", "--output-format", "json"]` after the `--resource` argument (`src/devops_cli/config/commands.py:305-314`).

`parse_kyverno_output` reads the stdout line by line. Kyverno writes a `ClusterReport` JSON document on one line, then writes `---` before the line of each namespaced `Report` document (`printReports` of Kyverno 1.20.0). JSON writes a line break of a string as `\n`, so a report never covers two lines.

Other text comes before the reports. With a `MutatingPolicy` or a `GeneratingPolicy` in the policy folder, Kyverno writes the changed resource as YAML, and the report starts in the middle of a line: `Mutation has been applied successfully.{"kind":"ClusterReport",...}`. The option `--output` keeps that text on stdout. So the parser decodes each line from the first `{"kind":"ClusterReport"` or `{"kind":"Report"` to its end, and ignores the other text. It raises `KubernetesError` in these cases:

- No line holds a report, or the part of a line that starts a report is not valid JSON.
- A report has no `results` list, or all reports together hold no result.
- The other text holds `Policies Skipped:` or `Invalid Policies:`. Kyverno then did not apply a policy (`printSkippedAndInvalidPolicies` of Kyverno 1.20.0).

Each result entry is an object with string `policy`, `rule`, `result` and `message` fields and an optional `resources` list of objects with `kind` and `name`. The JSON tags of `rule` and `message` have `omitempty`: a `pass` entry of a `ValidatingAdmissionPolicy` has no `message`. An absent `message` gives an empty message, and an absent `rule` gives `unknown-rule`, as now. The parser returns one `PolicyRuleResult` for each entry, using the first resource when one exists and `Unknown`/`unnamed` otherwise. An entry that is not an object, an absent `policy` or `result`, and a `policy`, `rule` or `result` that is not a string each raise `KubernetesError`; the parser never calls `.get` on those fields. The fields come from the OpenReports `ReportResult` JSON tags (`policy`, `rule`, `result`, `message`, `resources`) that Kyverno 1.20 serializes.

Sample source: https://raw.githubusercontent.com/openreports/reports-api/main/config/crd/openreports.io_clusterreports.yaml
Sample source: https://raw.githubusercontent.com/kyverno/kyverno/v1.20.0/cmd/cli/kubectl-kyverno/commands/apply/print.go
Sample source: https://kyverno.io/docs/kyverno-cli/reference/kyverno_apply/
Sample source: https://raw.githubusercontent.com/openreports/reports-api/main/apis/openreports.io/v1alpha1/report_types.go

### Recorded Kyverno report

The three files below are the fixtures of group 2. The report is the unedited stdout of Kyverno 1.20.0 for `kyverno apply tests/fixtures/kyverno/policy.yaml --resource tests/fixtures/kyverno/manifest.yaml --policy-report --output-format json`, which exits 1 because one result is `fail`. The implementer copies the files and needs no Kyverno. The first Kyverno parser test reads the report.

`tests/fixtures/kyverno/policy.yaml`:

```yaml
apiVersion: policies.kyverno.io/v1
kind: ValidatingPolicy
metadata:
  name: require-app-label
spec:
  validationActions:
    - Audit
  matchConstraints:
    resourceRules:
      - apiGroups: [""]
        apiVersions: ["v1"]
        operations: ["CREATE", "UPDATE"]
        resources: ["configmaps"]
  validations:
    - expression: "'app' in object.metadata.?labels.orValue({})"
      message: The label app is required.
```

`tests/fixtures/kyverno/manifest.yaml`:

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: labeled
  labels:
    app: web
---
apiVersion: v1
kind: ConfigMap
metadata:
  name: unlabeled
```

`tests/fixtures/kyverno/policy-report.json`, which is one line:

```json
{"kind":"ClusterReport","apiVersion":"openreports.io/v1alpha1","metadata":{"name":"merged"},"source":"","summary":{"pass":1,"fail":1,"warn":0,"error":0,"skip":0},"results":[{"source":"KyvernoValidatingPolicy","policy":"require-app-label","rule":"validation","timestamp":{"seconds":1798163472,"nanos":860293131},"result":"pass","scored":true,"resources":[{"kind":"ConfigMap","namespace":"default","name":"labeled","apiVersion":"v1"}],"message":"success","properties":{"process":"background scan"}},{"source":"KyvernoValidatingPolicy","policy":"require-app-label","rule":"validation","timestamp":{"seconds":1798163472,"nanos":860295694},"result":"fail","scored":true,"resources":[{"kind":"ConfigMap","namespace":"default","name":"unlabeled","apiVersion":"v1"}],"message":"The label app is required.","properties":{"cel.validationIndex":"0","process":"background scan"}}]}
```

### Fail on an empty or unreadable report

Both parsers raise `KubernetesError` for empty text, invalid JSON and a decoded report with no rule results. `validate_k8s_policy` parses the stdout of each engine run, also after a non-zero exit, because Kyverno exits 1 with a complete report when a rule fails.

When an engine run exits non-zero and gives no rule result, `validate_k8s_policy` raises `KubernetesError` with the stderr text of the engine, or with the stdout text when stderr is empty. This is the current text of the error (`src/devops_cli/k8s/policy.py:162-167`). It keeps the existing requirement `Policy engine error with no parsed rules fails validate-policy` (`openspec/specs/k8s-policy-validation/spec.md`). OPA needs the stdout text: `opa eval --format json` exits 2, writes a JSON object with an `errors` list to stdout and writes nothing to stderr.

When the engine exits 0 and the parser raises, the error reaches the CLI wrapper, which exits non-zero. Kyverno 1.20.0 exits 0 with empty stdout when the policy path does not exist and when no policy matches a resource, so these two cases fail.

### OPA deny-only result and query

`parse_opa_output` decodes the `result` list of OPA eval JSON and raises `KubernetesError` when it is empty or invalid. The result shape is the `ResultSet` of OPA (`v1/rego/resultset.go`, fields `result`, `expressions`, `value`, `text`). An entry without these fields raises `KubernetesError`.

The `text` of an expression is the query, such as `data.k8s.deny`. It tells the parser what the value is:

- When `text` ends with `.deny`, the value is the value of the rule `deny`. The parser returns one `deny` result and never reads the keys of the value. The result is `fail` when the value is `true` or non-empty: a list, an object or a string. The result is `pass` when the value is `false`, an empty list or an empty object.
- For each other query, such as `data.k8s`, the value is a document. Each key of the document is a rule name and becomes a `PolicyRuleResult`. Only the key `deny` gets `fail`, when its value is `true` or non-empty. Each other key, including `allow`, gets `pass`. A value that is not an object raises `KubernetesError`.

The value alone cannot tell the two apart, because a `deny` rule can give an object. OPA 1.23.3 answers `{"root_user": "no pods"}` to the query of a rule `deny[k] := v` that has a violation, and `{}` when it has none. A parser that reads each object as a map of rule names gives `pass` for the first value and an error for the second.

`build_opa_eval_cmd` defaults its query to `data.deny`. `validate_k8s_policy` gets the queries from a helper. The helper reads the path that `opa eval` gets as `--data`: the policy path, or the manifest path when the user gives no policy.

- For a file, the helper reads the `package <name>` declarations of that file.
- For a directory, the helper reads the `package <name>` declarations of each `.rego` file below the directory, recursively.
- A declaration is a line that starts with `package`. The name ends at the next white space, so `package kubernetes["my-app"].x # note` gives `data.kubernetes["my-app"].x.deny`.
- Each distinct package name gives the query `data.<name>.deny`, in sorted order. Dots in the name stay dots, so `package kubernetes.admission` gives `data.kubernetes.admission.deny`.
- A path that does not exist or that gives no package name gives the query `data.deny`. OPA then reports a path that does not exist.

OPA docs use the form `opa eval --data policy.rego data.policy.allow` for a file with `package policy` (see <https://www.openpolicyagent.org/docs/cli#deps>), so the package path is the query path of the rule. OPA loads each `.rego` file of a directory under its own package path. `data.deny` names no rule of a packaged file, so OPA answers `{}` and the command fails on a valid policy directory.

When the helper gives more than one query, `validate_k8s_policy` runs `opa eval` once for each query and appends the rule results in query order. A run that exits 0 with no `result` entry adds no rule result, because a package with helper rules alone has no `deny` rule. An internal parse helper returns an empty list for it, while `parse_opa_output` keeps its error for empty or invalid output. The command raises `KubernetesError` when no query gives a rule result.

`validate_k8s_policy` checks the exit code of each run before it starts the next one. A run that exits non-zero with no rule result raises the engine error at once. Without this check, the results of one query hide the error of another. OPA 1.23.3 exits 2 with `eval_conflict_error` for one package of a directory, and exits 0 for the query of the package beside it.

Sample source: https://raw.githubusercontent.com/open-policy-agent/opa/main/v1/rego/resultset.go

The OPA fixture `tests/fixtures/opa/eval-output.json` is the stdout of OPA 1.23.3 for `opa eval --data k8s.rego --format json --input pod.yaml data.k8s`. The file `k8s.rego` holds `package k8s`, `default allow := true` and `default deny := false`. The first OPA parser test reads the fixture:

```json
{
  "result": [
    {
      "expressions": [
        {
          "value": {
            "allow": true,
            "deny": false
          },
          "text": "data.k8s",
          "location": {
            "row": 1,
            "col": 1
          }
        }
      ]
    }
  ]
}
```

## Rejected alternatives

- **Report a parse failure with a new Finding in the adapter and leave kubeconform out.** Rejected because kubeconform already writes a `statusError` finding for an unparsable file, and `_kubeconform_finding` already formats a resource with an empty `kind` (`src/devops_cli/security/kubeconform.py:90-110`; recorded shape at `tests/security/test_security_kubeconform.py:185-212`). A second parser would duplicate the message and the schema target and would not run when kubeconform is unavailable.
- **Send every YAML file below the target to kubeconform.** Rejected because kubeconform reports a Helm values file, workflow or dashboard as `statusError`; #2214 closed as completed added the manifest filter, and `test_kubeconform_reads_only_the_manifests_that_git_lists` at `tests/security/test_security_kubeconform.py:214-240` confirms that only `app.yaml` is passed.
- **Send each YAML file that `_parse_documents` cannot read to kubeconform.** Rejected because PyYAML raises `ConstructorError` for correct YAML with an application tag. kubeconform `v0.8.0` then reports `missing 'kind' key` for an `mkdocs.yml` with a `!!python/name:` tag, which is a HIGH finding for a correct file.
- **Read an object value as a map of rule names for each OPA query.** Rejected because OPA 1.23.3 answers `{"root_user": "no pods"}` to `data.obj.deny` for a rule `deny[k] := v`. The parser then finds no key `deny` and gives `pass` for a violation.
- **Record the Kyverno report with a `ClusterPolicy`.** Rejected because Kyverno 1.20.0 exits 1 for it: `Kyverno v1.20 removed execution of legacy kyverno.io policy types`. The fixture uses a `ValidatingPolicy` of `policies.kyverno.io/v1`.
- **Read the package names with `opa inspect --format json`.** Rejected because it needs a second command builder, a second process run and a second JSON parser to read one line of each file. OPA 1.23.3 gives the same name as that line, also for `package kubernetes["my-app"].x`.
- **Keep `--output json` on Kyverno and change only the parser.** Rejected because the Kyverno CLI reference gives `-o, --output` as the file or folder of generated resources and gives `-p, --policy-report` with `--output-format json` for a policy report (<https://kyverno.io/docs/kyverno-cli/reference/kyverno_apply/>). `--output json` does not produce the report that the parser reads.
- **Accept only the current list of objects with `policy.name` and `rule.name`.** Rejected because a real policy report has string `policy` and `rule` fields; the OpenReports `ReportResult` type gives `Policy string` and `Rule string` (`report_types.go`). The current test shape at `tests/k8s/test_k8s_policy.py:23-46` is not Kyverno output, and the nested lookup at `src/devops_cli/k8s/policy.py:57-58` raises `AttributeError` on it.
- **Return an empty list from the parser for empty or invalid output.** Rejected because `validate_k8s_policy` maps an empty list to zero failed rules, which prints `All manifests passed ... (0 rules passed)` and exits 0 (`src/devops_cli/commands/k8s/security_audit.py:463-468`).
- **Keep the OPA parser rule mapping or remove the OPA path.** Rejected because the mapping at `src/devops_cli/k8s/policy.py:88` fails a true `allow` rule, and the OPA path has callers: the `opa` engine branch at `src/devops_cli/k8s/policy.py:142-147`, the engine help at `src/devops_cli/lang/en/help.py:578`, and the test at `tests/k8s/test_k8s_policy.py:107-120`. The fix keeps the engine and queries its `deny` rule.
- **Use the fixed query `data.deny` for every file or directory.** Rejected because OPA loads a Rego rule under its `package` path; the OPA CLI example evaluates `data.policy.allow` for `package policy` (<https://www.openpolicyagent.org/docs/cli#deps>). OPA answers `{}` to `data.deny` for a directory of packaged Rego files, so the command fails on a valid policy set. Reading the package declarations of each `.rego` file makes each query name its `deny` rule.

## Risks / Trade-offs

- A malformed YAML file that also holds `{{` and `}}`, such as an Argo Workflow with `{{inputs.parameters.name}}`, is treated as a Helm template and stays out, as a Helm template does. The alternative would report Helm templates as findings, against #2214 closed as completed.
- kubeconform reports the YAML parse error in its own language and exit status. A file with no schema still gives a `statusError` finding, as it does for a custom resource.
- A complete rule `deny if ...` with no `default deny := false` has no value for a compliant manifest. OPA then answers `{}`, as it does for a policy with no `deny` rule. The command cannot tell the two apart, and an empty report is an error, so the command fails. The error text names `default deny := false` as the correction. A rule `deny contains msg if ...` gives an empty list and passes.
- Kyverno writes the list of skipped and invalid policies to stdout before the report (`printSkippedAndInvalidPolicies` of Kyverno 1.20.0). The parser raises for the headings of that list, so the command fails and does not hide the policy that Kyverno did not apply.

## Open Questions

None.
