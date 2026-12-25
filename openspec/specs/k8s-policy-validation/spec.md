# k8s-policy-validation Specification

## Purpose

Kubernetes admission policy validation (`devops k8s validate-policy`) fails closed when its configured policy engine binary (`kyverno` or `opa`) is missing or fails without emitting rule results, preventing false passes.

## Requirements

### Requirement: Missing policy engine binary fails validate-policy
`validate_k8s_policy` SHALL raise `KubernetesError` naming the missing engine executable when `kyverno` or `opa` is not found on PATH (`returncode == 127`), so `devops k8s validate-policy` exits non-zero and never reports a pass.

#### Scenario: Missing kyverno or opa binary
- **WHEN** `devops k8s validate-policy` runs with `--engine kyverno` or `--engine opa` and the binary is missing (`returncode == 127`)
- **THEN** the command exits non-zero, names the missing binary, and prints no passing message

### Requirement: Policy engine error with no parsed rules fails validate-policy
`validate_k8s_policy` SHALL raise `KubernetesError` carrying the engine error output when the engine exits non-zero and produces no parsed rule results, while preserving normal pass/fail reporting when rule results are parsed.

#### Scenario: Engine exits non-zero without rule results
- **WHEN** `kyverno` exits 1 with stderr `error: failed to load policy` and empty stdout
- **THEN** `devops k8s validate-policy` exits non-zero and includes `error: failed to load policy` in its output

### Requirement: Kyverno asks for a policy report
`build_kyverno_validate_cmd` SHALL pass `--policy-report` and `--output-format json` to `kyverno apply`. It SHALL NOT pass `--output json`, which names an output file or folder for generated resources.

#### Scenario: Kyverno command arguments
- **WHEN** a test calls `build_kyverno_validate_cmd` with a manifest path and a policy path
- **THEN** the argument list contains `--policy-report`, `--output-format` and `json`, and contains no `--output` option

### Requirement: Kyverno parser reads policy report fields
`parse_kyverno_output` SHALL read each entry of the `results` list of a Kyverno JSON policy report, where `policy`, `rule`, `result` and `message` are strings and the checked resources are in `resources`. It SHALL return one `PolicyRuleResult` for each entry and SHALL NOT call `.get` on a `policy` or `rule` string. An entry with no `message` SHALL give an empty message.

#### Scenario: Recorded Kyverno policy report
- **WHEN** a test calls `parse_kyverno_output` with the contents of `tests/fixtures/kyverno/policy-report.json`
- **THEN** the parser returns one result for each entry of the report, with the policy name, rule name, resource kind and name, status and message of the entry, and raises no `AttributeError`

#### Scenario: Kyverno output with a namespaced report marker
- **WHEN** a test calls `parse_kyverno_output` with two JSON policy reports, each after a line `---`
- **THEN** the parser returns the results of both reports in order

#### Scenario: Kyverno output of a mutating policy
- **WHEN** a test calls `parse_kyverno_output` with YAML text, and then a line that holds `Mutation has been applied successfully.` and a JSON policy report
- **THEN** the parser returns the results of the report

#### Scenario: Kyverno did not apply a policy
- **WHEN** a test calls `parse_kyverno_output` with a line `Policies Skipped:`, or with a line `Invalid Policies:`, before a JSON policy report
- **THEN** the parser raises `KubernetesError`

#### Scenario: Kyverno entry with no message
- **WHEN** a test calls `parse_kyverno_output` with a report whose only entry has the result `pass` and no `message`
- **THEN** the parser returns one `pass` result with an empty message

### Requirement: An empty or unreadable policy report fails
`devops k8s validate-policy` SHALL fail with a non-zero exit code when its engine writes an empty report, text that is not JSON, a report without a result list, or a report with no result entries. It SHALL NOT report a pass for such a report. When one engine run exits non-zero and gives no rule result, the command SHALL fail with the error text of the engine, also when another run gives rule results.

#### Scenario: Empty report and unreadable text
- **WHEN** a test calls `parse_kyverno_output` or `parse_opa_output` with empty text and with non-JSON text
- **THEN** each call raises `KubernetesError`

#### Scenario: Command fails on an empty or unreadable Kyverno report
- **WHEN** a test runs `devops k8s validate-policy` with the Kyverno fake answering exit 0 with empty stdout, and then with non-JSON stdout
- **THEN** each run exits non-zero and prints no `All manifests passed` message

#### Scenario: Engine error keeps its stderr text
- **WHEN** a test runs `devops k8s validate-policy` with the Kyverno fake answering exit 1, empty stdout and stderr `error: failed to load policy`
- **THEN** the command exits non-zero and its output contains `error: failed to load policy`

#### Scenario: One OPA query of two fails
- **WHEN** a test runs `devops k8s validate-policy --engine opa` on a policy directory with two packages. The `opa` fake answers one query with a `deny` value of `[]`. It answers the other query with exit 2, empty stderr and a JSON `errors` list on stdout that holds `produced conflicting values`
- **THEN** the command exits non-zero, its output contains `produced conflicting values`, and it prints no `All manifests passed` message

#### Scenario: No OPA query gives a result
- **WHEN** a test runs `devops k8s validate-policy --engine opa` and the `opa` fake answers each query with exit 0 and `{}`
- **THEN** the command exits non-zero and prints no `All manifests passed` message

### Requirement: OPA fails only on the deny rule
The OPA policy parser SHALL read the query from the `text` of the expression. For a query of the rule `deny`, it SHALL return one `deny` result: `fail` when the value is true or non-empty, and `pass` when the value is false or empty. For each other query, each key of the value is a rule name. A true or non-empty `deny` SHALL be `fail`, and each other rule SHALL be `pass`.

#### Scenario: OPA allow value and deny value
- **WHEN** a test parses OPA eval output of the query `data.k8s` whose value holds `allow: true` and `deny: false`, and output whose value holds `deny: true`
- **THEN** the allow result is `pass` in the first output and the deny result is `fail` in the second output

#### Scenario: OPA deny value that is a list
- **WHEN** a test parses OPA eval output of the query `data.k8s` whose value holds `deny: ["root user is not allowed"]`, and output whose value holds `deny: []`
- **THEN** the deny result is `fail` in the first output and `pass` in the second output

#### Scenario: OPA query value for the deny rule alone
- **WHEN** a test parses OPA eval output of the query `data.k8s.deny` whose value is `true`, and output whose value is `false`
- **THEN** the first result is a `deny` rule with status `fail` and the second is a `deny` rule with status `pass`

#### Scenario: OPA deny rule whose value is an object
- **WHEN** a test parses OPA eval output of the query `data.k8s.deny` whose value is `{"root_user": "no root user"}`, and output whose value is `{}`
- **THEN** each output gives one result with the rule name `deny`, with status `fail` for the first and `pass` for the second

### Requirement: OPA eval query names the deny rule
`build_opa_eval_cmd` SHALL query the `deny` rule instead of the whole `data` document. For a Rego policy file with a `package` declaration, the query SHALL use the package path of that declaration. For a policy directory, the query SHALL use the package path of each `package` declaration of the `.rego` files below the directory.

#### Scenario: OPA query for a packaged policy
- **WHEN** a test runs `devops k8s validate-policy --engine opa --policy <file>` where the Rego file declares `package k8s`
- **THEN** the `opa eval` arguments end with the query `data.k8s.deny`

#### Scenario: OPA query for a packaged policy directory
- **WHEN** a test runs `devops k8s validate-policy --engine opa --policy <dir>` where `a.rego` declares `package k8s` and `b.rego` declares `package k8s.pod`
- **THEN** one `opa eval` call ends with the query `data.k8s.deny` and one ends with `data.k8s.pod.deny`, and the report holds the results of both queries

#### Scenario: Default OPA query
- **WHEN** a test calls `build_opa_eval_cmd` with a data path and no query
- **THEN** the last argument is `data.deny`
