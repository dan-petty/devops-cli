# k8s-policy-validation Delta

## ADDED Requirements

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
