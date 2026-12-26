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

### Requirement: OPA policy evaluation reads each manifest document
`devops k8s validate-policy --engine opa` SHALL evaluate each YAML document of the manifest file: it SHALL give each document to `opa eval` on its own, run each query for each document, and collect the rule results of every document. It SHALL exit non-zero when any document violates the policy, and when any document gets no rule result.

#### Scenario: Clean first document and violating second document
- **WHEN** a test runs `devops k8s validate-policy --engine opa` on a manifest file that holds a ConfigMap, a line `---` and a Pod, and the `opa` fake answers `data.deny` with `false` for the ConfigMap and with `["root user is not allowed"]` for the Pod
- **THEN** the command exits non-zero, the report holds a `deny` result with status `fail`, and the command prints no `All manifests passed` message

#### Scenario: Manifest of one document
- **WHEN** a test runs `devops k8s validate-policy --engine opa` on a manifest file that holds one ConfigMap document and the `opa` fake answers `data.deny` with `false`
- **THEN** `opa eval` runs once, the command exits 0, and it prints `All manifests passed OPA policy evaluation`

#### Scenario: A document that no rule judges
- **WHEN** a test runs `devops k8s validate-policy --engine opa` on a file with a ConfigMap, a Secret and a Pod, and the `opa` fake gives `data.deny` the value `false` for the ConfigMap and no result for the other two documents
- **THEN** the command exits non-zero, its output names the documents 2 and 3, and it prints no `All manifests passed` message

#### Scenario: Indented document
- **WHEN** a test runs `devops k8s validate-policy --engine opa` on a file whose first document has an indent of two spaces
- **THEN** the file that `opa eval` reads holds the same YAML document, and the command exits 0

#### Scenario: Tab, JSON escape and byte order mark
- **WHEN** a test runs `devops k8s validate-policy --engine opa` on JSON text with a tab indent, YAML text with a tab before a comment, JSON text with the escape of an emoji, and a file with a byte order mark
- **THEN** `opa eval` reads each document with no lost character, and the command exits 0

### Requirement: OPA policy evaluation refuses an empty manifest
`devops k8s validate-policy --engine opa` SHALL raise `KubernetesError` that names the manifest path when the manifest file is empty, holds no YAML document other than an empty one, cannot be read, holds YAML that does not parse, or is not a regular file. It SHALL NOT report a pass for such a manifest and SHALL start no `opa eval`.

#### Scenario: Empty manifest file
- **WHEN** a test runs `devops k8s validate-policy --engine opa` on a file that holds no bytes
- **THEN** the command exits non-zero, its output names the file, and it prints no `All manifests passed` message

#### Scenario: Manifest of separators and invalid YAML
- **WHEN** a test runs `devops k8s validate-policy --engine opa` on a file that holds only `---`, and then on a file that holds `broken: [unclosed`
- **THEN** each run exits non-zero, its output names the file, and neither run starts `opa eval`

#### Scenario: Manifest path is a folder
- **WHEN** a test runs `devops k8s validate-policy --engine opa --policy <rego file>` on a folder
- **THEN** the command exits non-zero, its output names the folder, and it starts no `opa eval`

### Requirement: Rego package discovery decodes a byte order mark
OPA package discovery SHALL decode each `.rego` file as UTF-8 with byte order mark handling, so that a byte order mark before the `package` declaration does not hide the package name from the query. The declaration is the first line that is not empty and not a comment. A folder whose name ends in `.rego` SHALL NOT be read as a policy file.

#### Scenario: Byte order mark before the package declaration
- **WHEN** a test runs `devops k8s validate-policy --engine opa` on a Pod and a policy folder whose `a.rego` declares `package clean` with `default deny := false`, and whose `b.rego` holds a UTF-8 byte order mark, then `package k8s`, then `default deny := true`, and the `opa` fake answers `data.k8s.deny` with `true`
- **THEN** one `opa eval` call ends with the query `data.k8s.deny`, and the command exits non-zero

### Requirement: An unreadable Rego package name is an error
When a readable `.rego` file below the policy path declares no package name that the discovery can read, such as `package` and `k8s` on two lines, `devops k8s validate-policy` SHALL raise `KubernetesError` whose text names that file, and SHALL NOT skip the file. A data path that is not a `.rego` file SHALL keep the query `data.deny`.

#### Scenario: Split package declaration
- **WHEN** a test runs `devops k8s validate-policy --engine opa` on a Pod and a policy folder whose `a.rego` declares `package clean` and whose `b.rego` declares `package` and `k8s` on two lines
- **THEN** the command exits non-zero, its output names `b.rego`, and it prints no `All manifests passed` message

#### Scenario: Data path is no Rego file
- **WHEN** a test runs `devops k8s validate-policy --engine opa` on a manifest file with no `--policy` option, and the `opa` fake answers `data.deny` with `false`
- **THEN** the `opa eval` arguments end with the query `data.deny` and the command exits 0

### Requirement: Kyverno asks for parse diagnostics
`build_kyverno_validate_cmd` SHALL pass `-v 0` to `kyverno apply` together with `--policy-report` and `--output-format json`, so that Kyverno writes the parser text of a policy document that it cannot parse to stderr.

#### Scenario: Kyverno command arguments
- **WHEN** a test calls `build_kyverno_validate_cmd` with a manifest path and a policy path
- **THEN** the argument list holds `-v` followed by `0`, and holds `--policy-report`, `--output-format` and `json`

### Requirement: A Kyverno policy document that does not parse fails the check
`devops k8s validate-policy --engine kyverno` SHALL read the stderr of `kyverno apply` and SHALL raise `KubernetesError` that carries the parser text when a stderr line holds `Non-fatal parsing error for single document` for a document that is no kustomization, also when Kyverno exits 0 and writes a policy report that holds only passing results. The regression test uses the stderr text that Kyverno 1.20.0 records for such a document, from `tests/fixtures/kyverno/parse-error-stderr.txt`.

#### Scenario: Recorded Kyverno stderr with exit 0
- **WHEN** a test runs `devops k8s validate-policy --engine kyverno` on a Pod, and the `kyverno` fake answers exit 0 with a policy report that holds one passing result and with the stderr of `tests/fixtures/kyverno/parse-error-stderr.txt`
- **THEN** the command exits non-zero, its output holds the parser text, and it prints no `All manifests passed` message

#### Scenario: Kustomization in the policy folder
- **WHEN** a test runs `devops k8s validate-policy --engine kyverno` on a Pod, and the `kyverno` fake answers exit 0 with a policy report that holds one passing result and with the stderr of `tests/fixtures/kyverno/kustomization-stderr.txt`
- **THEN** the command exits 0 and prints `All manifests passed`

### Requirement: The policy violation table shows a rule text as it is
The policy violation table SHALL escape the policy name, rule name, resource and message of each rule result with `escape_text` before Rich renders the table, so that a message or name with bracketed text renders as the tool wrote it. The Status cell SHALL keep its role markup.

#### Scenario: Violation message with closing tag brackets
- **WHEN** a test builds `format_k8s_policy_table` with a failing result whose message is `disallow [/x] label` and renders the table to a console
- **THEN** rendering raises no markup error and the rendered text holds `disallow [/x] label`
