## ADDED Requirements

### Requirement: Kyverno asks for a policy report
`build_kyverno_validate_cmd` SHALL pass `--policy-report` and `--output-format json` to `kyverno apply`. It SHALL NOT pass `--output json`, which names an output file or folder for generated resources.

#### Scenario: Kyverno command arguments
- **WHEN** a test calls `build_kyverno_validate_cmd` with a manifest path and a policy path
- **THEN** the argument list contains `--policy-report`, `--output-format` and `json`, and contains no `--output` option

### Requirement: Kyverno parser reads policy report fields
`parse_kyverno_output` SHALL read each entry of the `results` list of a Kyverno JSON policy report, where `policy`, `rule`, `result` and `message` are strings and the checked resources are in `resources`. It SHALL return one `PolicyRuleResult` for each entry and SHALL NOT call `.get` on a `policy` or `rule` string.

#### Scenario: Recorded Kyverno policy report
- **WHEN** a test calls `parse_kyverno_output` with the contents of `tests/fixtures/kyverno/policy-report.json`
- **THEN** the parser returns one result for each entry of the report, with the policy name, rule name, resource kind and name, status and message of the entry, and raises no `AttributeError`

#### Scenario: Kyverno output with a namespaced report marker
- **WHEN** a test calls `parse_kyverno_output` with two JSON policy reports separated by a line `---`
- **THEN** the parser returns the results of both reports in order

### Requirement: An empty or unreadable policy report fails
`devops k8s validate-policy` SHALL fail with a non-zero exit code when its engine writes an empty report, text that is not JSON, a report without a `results` list, or a report with no result entries. It SHALL NOT report a pass with 0 rules. A non-zero engine exit with no parsed rule SHALL keep the stderr text of the engine in the error.

#### Scenario: Empty report and unreadable text
- **WHEN** a test calls `parse_kyverno_output` or `parse_opa_output` with empty text and with non-JSON text
- **THEN** each call raises `KubernetesError`

#### Scenario: Command fails on an empty or unreadable Kyverno report
- **WHEN** a test runs `devops k8s validate-policy` with the Kyverno fake answering exit 0 with empty stdout, and then with non-JSON stdout
- **THEN** each run exits non-zero and prints no `All manifests passed` message

#### Scenario: Engine error keeps its stderr text
- **WHEN** a test runs `devops k8s validate-policy` with the Kyverno fake answering exit 1, empty stdout and stderr `error: failed to load policy`
- **THEN** the command exits non-zero and its output contains `error: failed to load policy`

### Requirement: OPA fails only on the deny rule
The OPA policy parser SHALL mark a rule result as `fail` only when the rule named `deny` is true or non-empty. A true or non-empty `allow` or other rule SHALL be `pass`.

#### Scenario: OPA allow value and deny value
- **WHEN** a test parses OPA eval output whose value holds `allow: true` and `deny: false`, and output whose value holds `deny: true`
- **THEN** the allow result is `pass` in the first output and the deny result is `fail` in the second output

#### Scenario: OPA deny value that is a list
- **WHEN** a test parses OPA eval output whose value holds `deny: ["root user is not allowed"]`, and output whose value holds `deny: []`
- **THEN** the deny result is `fail` in the first output and `pass` in the second output

#### Scenario: OPA query value for the deny rule alone
- **WHEN** a test parses OPA eval output whose value is `true`, and output whose value is `false`
- **THEN** the first result is a `deny` rule with status `fail` and the second is a `deny` rule with status `pass`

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
