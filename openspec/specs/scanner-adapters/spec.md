# scanner-adapters Specification

## Purpose
How the scanner adapters of `devops_cli.security` start Gitleaks, Polaris and Pluto with the flags that each tool takes, and read the report that each tool writes, so that a scan that finds something is never read as a failed scan or a clean scan.

## Requirements

### Requirement: Gitleaks writes its report on stdout, with each secret redacted
The Gitleaks adapter SHALL run `gitleaks dir --report-format json --report-path - --redact <path>` to scan files, and `gitleaks git --report-format json --report-path - --redact <path>` to scan the history of a repository. A run that exits 1 with a JSON report that holds findings SHALL be a scan that ran, with one finding for each item of the report.

#### Scenario: Gitleaks finds a leak
- **WHEN** Gitleaks scans a file, exits 1, and writes a report with one `github-pat` item at line 1
- **THEN** the scan ran, and its one finding is CRITICAL, at `<file>:1`, with the title `[GITLEAKS:github-pat] <description>`

#### Scenario: Gitleaks finds nothing
- **WHEN** Gitleaks scans a file, exits 0, and writes `[]`
- **THEN** the scan ran and has no finding

#### Scenario: The agent tool reports the leak
- **WHEN** the agent calls `scan_gitleaks` over a file in which Gitleaks finds a leak
- **THEN** the reply is `Gitleaks scan status: ok`, then `Findings (1):`, then the line of the finding

### Requirement: Pluto names its target relative to its working directory
The Pluto adapter SHALL name its target relative to the directory that the command starts in, because Pluto writes each `filePath` as that directory joined to the path that it read. The parser SHALL name the manifest by the normalized `filePath`.

#### Scenario: A review runs Pluto from its scratch directory
- **WHEN** a review runs Pluto over a manifest from a scratch directory outside the tree
- **THEN** the command names the manifest by its path relative to the scratch directory, and a `filePath` that climbs out of the scratch directory with `..` names the manifest

### Requirement: A Pluto finding reports only what Pluto writes
The parser SHALL give one finding for each item of a Pluto report, at `<manifest>:<Kind>/<namespace>/<name>`, or `<manifest>:<Kind>/<name>` when the item has no namespace. A finding SHALL be HIGH for a removed API and MEDIUM for a deprecated API, SHALL name the release that removed or deprecated it, and SHALL name the replacement API, or say that Kubernetes has no replacement API when `replacement-api` is empty. The parser SHALL invent no kind, API or replacement.

#### Scenario: Pluto finds two removed APIs, one with no replacement
- **WHEN** Pluto runs over a manifest directory and reports the Deployment `shop/web` on `extensions/v1beta1` and the PodSecurityPolicy `restricted` on `policy/v1beta1`, both removed, the second with an empty `replacement-api`
- **THEN** the command starts in that directory with `-d .`, and the findings are HIGH at `deploy.yaml:Deployment/shop/web` with the fix `Change apiVersion from extensions/v1beta1 to apps/v1.`, and HIGH at `deploy.yaml:PodSecurityPolicy/restricted` with the fix `Remove PodSecurityPolicy 'restricted': no Kubernetes API replaces policy/v1beta1.`

### Requirement: uv audit audits the lockfile as it is
The uv audit adapter SHALL start `uv audit --frozen --quiet --output-format json` in the directory that it scans, so that uv audits the `uv.lock` of the project as it is and does not write it.

#### Scenario: The adapter scans a project directory
- **WHEN** the uv audit adapter scans a project directory
- **THEN** uv starts in that directory with `uv audit --frozen --quiet --output-format json`

### Requirement: uv audit reports each finding of its report
The uv audit adapter SHALL give one finding for each vulnerability of the JSON report of uv, at `uv.lock:<package>`, with the advisory id and the summary in its title and the releases that fix it in its fix. It SHALL give one finding for each adverse project status of the report.

#### Scenario: uv audit finds vulnerabilities and adverse statuses
- **WHEN** uv audit exits 1 and reports a vulnerability of urllib3 1.26.5 that the releases 1.26.19 and 2.2.2 fix, a vulnerability `PYSEC-2024-60` of idna 3.6 with no summary and no fix release, and the adverse statuses `archived` of `legacy-lib` and `quarantined` of `suspect-lib`
- **THEN** the outcome is `ran` with four findings at the severity `MEDIUM`: the fix of the first is `Upgrade urllib3 from 1.26.5 to 1.26.19 or 2.2.2`, the title of the second is `[PYSEC-2024-60] idna 3.6 has a known vulnerability`, and the titles of the last two are `[archived] legacy-lib is archived on its index` and `[quarantined] suspect-lib is quarantined on its index`

#### Scenario: uv audit finds nothing
- **WHEN** uv audit exits 0 with a report of no vulnerability and no adverse status
- **THEN** the outcome is `ran` with no finding

### Requirement: A uv audit run with no project report is a failed scan
The uv audit adapter SHALL read a run that writes no report and exits non-zero as a failed scan, with what uv wrote on stderr as the reason. It SHALL read a report with no `vulnerabilities` list or no `adverse_statuses` list as a failed scan, and not as a scan that found nothing.

#### Scenario: The project has no lockfile
- **WHEN** uv audit exits 1, writes no report, and writes "error: Unable to find lockfile at `uv.lock`" and the rest of its message on stderr
- **THEN** the outcome is `failed`, with a reason that is `Scanner exited with code 1:` and then the message of uv

#### Scenario: The report has another layout
- **WHEN** uv audit exits 0 and writes a report with no `vulnerabilities` list and no `adverse_statuses` list
- **THEN** the outcome is `failed` with no finding, and its reason starts with `Scanner execution failed:`

### Requirement: uv audit scans only a directory
The uv audit adapter SHALL NOT start uv for a path that is not a directory, such as a directory that does not exist or a file. It SHALL give the outcome `not_applicable` with a reason that names the path, so that uv does not audit the project of a parent directory as the project of that path.

#### Scenario: The directory does not exist
- **WHEN** the uv audit adapter scans the path `services/api-typo` of a project, and no directory is at that path
- **THEN** uv does not start, and the outcome is `not_applicable` with no finding and the reason `<path> is not a directory. uv audit audits the project of a directory.`

#### Scenario: The path is a file
- **WHEN** the uv audit adapter scans the `uv.lock` file of a project
- **THEN** uv does not start, and the outcome is `not_applicable` with no finding and the reason `<path> is not a directory. uv audit audits the project of a directory.`

### Requirement: kubeconform reads the one report object that it writes
The kubeconform adapter SHALL run the kubeconform on PATH with `-output json`. The parser SHALL give one HIGH finding for each resource with the status `statusInvalid` or `statusError`. The finding SHALL be at `<manifest>:<Kind>/<name>`, or at `<manifest>` when the resource has no kind. The parser SHALL give no finding for `statusValid` or `statusSkipped`.

#### Scenario: kubeconform finds two invalid resources and one it cannot validate
- **WHEN** kubeconform 0.8.0 validates a manifest directory and exits 1. It reports the ConfigMap `settings` and the Service `web` as `statusInvalid`, and the Widget `blue` as `statusError`
- **THEN** the scan ran, and its findings are three HIGH findings, at `k8s/app.yaml:Widget/blue`, `k8s/app.yaml:ConfigMap/settings` and `k8s/app.yaml:Service/web`, in the order of the report

#### Scenario: A verbose report also lists valid and skipped resources
- **WHEN** the parser reads a kubeconform 0.8.0 `-verbose` report with one resource of each status
- **THEN** the findings are two HIGH findings, for the `statusError` resource and the `statusInvalid` resource

#### Scenario: kubeconform finds nothing
- **WHEN** kubeconform writes `{"resources": []}` and exits 0
- **THEN** the scan ran and has no finding

#### Scenario: kubeconform reports a file that does not parse
- **WHEN** the parser reads a report with a `statusError` resource of `k8s/app.yaml` that has an empty `kind` and an empty `name`
- **THEN** the finding is one HIGH finding at `k8s/app.yaml`

### Requirement: kubeconform validates only the manifests of the target
The kubeconform adapter SHALL give kubeconform only the path of each Kubernetes manifest of the target, and of each YAML file of the target that does not parse and is not a Helm template. Each file SHALL be one that git lists and does not ignore. The adapter SHALL leave out a file whose manifest documents all have the API group `kustomize.config.k8s.io`. If no file remains, the scan SHALL be `not_applicable` and kubeconform SHALL NOT start.

#### Scenario: A directory holds manifests and other YAML and JSON files
- **WHEN** the adapter validates a directory with a manifest and other YAML and JSON files. The other files are a Helm values file, a Helm template, a dashboard, a workflow, a package file, and a manifest that git ignores
- **THEN** kubeconform starts once, and its command names only the manifest

#### Scenario: A directory holds no manifest
- **WHEN** the adapter validates a directory that holds no manifest and no YAML file that does not parse, other than a Helm template
- **THEN** the outcome status is `not_applicable`, the reason is `No Kubernetes manifest in the target`, and kubeconform does not start

#### Scenario: A directory holds YAML files that devops-cli cannot load
- **WHEN** the adapter validates a directory with `broken.yaml` that holds `bad: [unclosed`, a ConfigMap with the value `op: =`, an `mkdocs.yml` with a `!!python/name:` tag, a `.gitlab-ci.yml` with a `!reference` tag whose script text holds `apiVersion: v1`, and a Helm template with `name: {{ .Release.Name }}`
- **THEN** kubeconform starts once, and its command names only `broken.yaml` and the ConfigMap

#### Scenario: A directory holds a kustomization file beside a manifest
- **WHEN** the adapter validates a directory with a Pod manifest and `base.yaml` whose documents all have the API group `kustomize.config.k8s.io`
- **THEN** kubeconform starts once, and its command names only the Pod manifest and no `base.yaml`

#### Scenario: A file holds a kustomization document beside a Pod
- **WHEN** the adapter validates a `mixed.yaml` that holds a Pod and a kustomization document with `apiVersion: kustomize.config.k8s.io/v1beta1` and `kind: Kustomization`
- **THEN** kubeconform starts once, and its command names `mixed.yaml` and `-skip kustomize.config.k8s.io/v1beta1/Kustomization`

### Requirement: A pinned tool has no hand-written fallback
The kubeconform adapter SHALL keep no built-in patterns. When no directory of PATH holds kubeconform, the scan SHALL be `unavailable` with the reason `Binary 'kubeconform' not found on PATH`, and SHALL have no finding.

#### Scenario: kubeconform is not installed
- **WHEN** no directory of PATH holds kubeconform, and the adapter validates a manifest
- **THEN** the outcome status is `unavailable`, the reason is `Binary 'kubeconform' not found on PATH`, and the outcome has no finding

### Requirement: Trivy's misconfiguration scan is the IaC scanner of the registry
The scanner registry SHALL hold `trivy-config`, which runs `trivy config <target> --severity <severities> --format json --quiet` with the Trivy on PATH, and SHALL hold no Checkov adapter. No scanner of the registry SHALL have built-in patterns that stand in for a missing program.

#### Scenario: devops scan report scans IaC files with Trivy
- **WHEN** `devops scan report` runs every registered scanner over a directory
- **THEN** Trivy starts once with `fs` and once with `config`, and no scanner named `checkov` runs

### Requirement: A review's kube-linter scan leaves out dangling-service
The config that a review hands kube-linter SHALL exclude the check `dangling-service` and SHALL name no other check, so kube-linter runs every other default check.

#### Scenario: A review scans a manifest
- **WHEN** a review's isolated kube-linter scan runs on a manifest
- **THEN** the `kube-linter.yaml` in its working directory reads `checks: {exclude: [dangling-service]}`

### Requirement: A review's Semgrep scan leaves out two rules by rule id
A review's Semgrep scan SHALL name `--exclude-rule` for `python.lang.security.audit.non-literal-import.non-literal-import` and for `python.lang.security.audit.exec-detected.exec-detected`, and for no other rule. It SHALL keep `python.lang.security.audit.logging.logger-credential-leak.python-logger-credential-disclosure`.

#### Scenario: A review scans a Python file
- **WHEN** a review's isolated Semgrep scan runs on a Python file
- **THEN** its command excludes exactly the two rule ids, and does not name the logger rule

### Requirement: A scan outside a review leaves out no rule
A Semgrep scan that is not a review's SHALL name no `--exclude-rule`.

#### Scenario: devops scan runs Semgrep
- **WHEN** Semgrep scans a file outside a review
- **THEN** its command names no `--exclude-rule`

### Requirement: The excluded rules drop no finding that was labelled valid
Replayed over the labelled scanner candidates of the review sessions S3 to S5 and the labelled findings of S11 to S21, the rules that a review leaves out SHALL drop no finding that is labelled valid.

#### Scenario: The labelled findings are replayed
- **WHEN** the exclusions that a review's scans are handed are applied to the labelled findings of S3 to S5 and of S11 to S21
- **THEN** they drop 12 `dangling-service`, 21 `non-literal-import` and 1 `exec-detected` candidate of S3 to S5, and 17 `dangling-service` and 4 `non-literal-import` findings of S11 to S21, none of them valid, and every valid finding stays

### Requirement: The tflint adapter reads the report that tflint writes
The tflint adapter SHALL run `tflint --format json --recursive`, with `--config <file>` when the caller names an existing config file, in the directory of the target, so that tflint lints each directory below it. It SHALL give one finding for each item of `issues` in the one JSON object that tflint writes, with the severity `error` as HIGH, `warning` as MEDIUM and `info` as LOW. A run that exits 2 with issues SHALL be a scan that ran. A run that exits 1 with no issue SHALL be a failed scan.

#### Scenario: tflint reports an issue of each severity
- **WHEN** tflint exits 2 and writes a report with one issue of severity `error`, one of `warning` and one of `info`
- **THEN** the scan ran, and its findings are one HIGH, one MEDIUM and one LOW finding, in the order of the report, each at `<file>:<line>` of its range

#### Scenario: The Terraform files are in sub-directories
- **WHEN** the adapter scans a directory that has `.tf` files in its sub-directories only
- **THEN** the command of the run is `tflint --format json --recursive`, started in that directory, and the findings are at the files of the sub-directories

#### Scenario: tflint reports an error and no issue
- **WHEN** tflint exits 1 and writes `{"issues": [], "errors": [{"severity": "error", "message": "boom"}]}`
- **THEN** the scan failed and has no finding

#### Scenario: tflint finds nothing
- **WHEN** tflint exits 0 and writes `{"issues": [], "errors": []}`
- **THEN** the scan ran and has no finding

### Requirement: The tflint adapter keeps no hand-written fallback
The tflint adapter SHALL keep no built-in patterns. When no directory of PATH holds tflint, the scan SHALL be `unavailable` with the reason `Binary 'tflint' not found on PATH`, and SHALL have no finding, whatever the `.tf` files of the target hold.

#### Scenario: tflint is not installed
- **WHEN** no directory of PATH holds tflint, and the adapter scans a directory with a security group open to `0.0.0.0/0`
- **THEN** the outcome status is `unavailable`, the reason is `Binary 'tflint' not found on PATH`, and the outcome has no finding

### Requirement: No scanner or command runs dive
The scanner registry SHALL hold no scanner named `dive`. The `devops docker` commands SHALL include no `analyze-layers` command.

#### Scenario: The registry lists its scanners
- **WHEN** a test lists the scanners of the default registry
- **THEN** the list has 13 scanners, and none is named `dive`

#### Scenario: The docker command group lists its commands
- **WHEN** `devops docker analyze-layers alpine:latest` *(example)* runs
- **THEN** the command exits 2 and says that the command does not exist

### Requirement: uv audit refuses a project outside the workspace
The uv audit adapter SHALL resolve the project that uv would audit from the target, and SHALL NOT start the audit when that project lies outside the workspace. It SHALL give the outcome `not_applicable`, with no finding, and a reason that names the directory of that project. It SHALL resolve the project with `uv workspace dir`, so the project is the one that uv would audit. It SHALL treat the working directory of the process as the workspace.

#### Scenario: The project is outside the workspace
- **WHEN** the uv audit adapter scans a subdirectory of a uv project, and the project that uv finds from that subdirectory lies in a parent of the workspace
- **THEN** the audit does not start, and the outcome is `not_applicable` with no finding and the reason `uv audit would audit the project at <project>, which lies outside the workspace. The scan audits only the project of the workspace.`

#### Scenario: The project is in the workspace
- **WHEN** the uv audit adapter scans a directory, and the project that uv finds from it lies in the workspace
- **THEN** the audit starts, and the outcome is the findings of the report of the project

#### Scenario: uv finds no project
- **WHEN** the uv audit adapter scans a directory, and uv finds no project from it or its parents
- **THEN** the audit starts, and the outcome is what the audit gives, as it is when there is no lockfile

#### Scenario: uv is not installed
- **WHEN** the uv audit adapter scans a directory, and no directory of PATH holds uv
- **THEN** the probe does not run, and the outcome is `unavailable`, as it is when the audit starts

### Requirement: osv-scanner reports unavailable when its binary is not on PATH
The osv-scanner adapter SHALL verify the presence of the `osv-scanner` binary before executing a scan over lockfiles. When `osv-scanner` is not available on PATH, the adapter SHALL NOT start the process and SHALL return the outcome `unavailable` with no findings.

#### Scenario: osv-scanner binary is missing from PATH
- **WHEN** the osv-scanner adapter scans a tree with lockfiles and no directory of PATH holds `osv-scanner`
- **THEN** the scan does not start, and the outcome is `unavailable` with no findings

### Requirement: The osv-scanner inventory names no tool version
The CycloneDX inventory of the osv-scanner adapter SHALL name the tool with `vendor` and `name` only. It SHALL NOT have the optional `version` field, because the adapter reads no version of the scanner that ran.

#### Scenario: The tool entry has no version
- **WHEN** a test parses an osv-scanner report with `parse_osv_scanner_output`
- **THEN** `metadata.tools` of the inventory is one entry with `vendor` `Google` and `name` `osv-scanner`, and the entry has no `version` key

### Requirement: Scanner base and adapters carry no fallback machinery
`BaseSecurityScanner` and every scanner class in `ScannerRegistry` SHALL NOT define `has_builtin_patterns` or `fallback_scan`, and no file under `src/devops_cli/` SHALL reference `built-in patterns` or `built-in fallback`.

#### Scenario: Registry classes and source scan
- **WHEN** a test inspects `BaseSecurityScanner` and every registered scanner class
- **THEN** none defines `has_builtin_patterns` or `fallback_scan`, and missing binaries produce `unavailable` with no findings

### Requirement: Scanner failures and timeouts return failed outcomes
`BaseSecurityScanner` SHALL return a `failed` outcome when the tool command raises, times out, or exits non-zero without producing findings.

#### Scenario: Timeout, exception, and non-zero non-JSON output
- **WHEN** a fake tool executor times out, raises an exception, or exits with code 2 and non-JSON output
- **THEN** the `ScanOutcome` status is `failed` and its reason names the timeout, exception, or exit code without mentioning built-in patterns

### Requirement: Review report omits built-in patterns state
The AI review pipeline and security pipeline SHALL NOT define `ANALYZER_BUILTIN_PATTERNS` or include `"built-in patterns"` in `CONST_SCAN_STATUS_PRECEDENCE` or `_RAN_STATUSES`.

#### Scenario: Status constants and missing analyzer prediction
- **WHEN** `static_analyzer_states` runs for an analyzer whose binary is missing and no outcome is observed
- **THEN** the predicted state is `not installed`, and neither `CONST_SCAN_STATUS_PRECEDENCE` nor `_RAN_STATUSES` contains `"built-in patterns"`

### Requirement: kubeconform accepts extra schema locations
The kubeconform runner in `src/devops_cli/security/kubeconform.py` (`KubeconformScanner.build_command` and `run_kubeconform_validation`) SHALL accept extra `schema_locations` values and SHALL append one `-schema-location <value>` argument for each distinct value, in the order of the requirement "kubeconform keeps its default schema location beside extra locations".

#### Scenario: The runner passes the default and a pinned catalog
- **WHEN** the runner is called with `schema_locations=("default", "https://raw.githubusercontent.com/datreeio/CRDs-catalog/<40-char-sha>/{{.Group}}/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json")`
- **THEN** the constructed kubeconform command contains `-strict`, `-schema-location default`, and `-schema-location` with the pinned catalog URL

### Requirement: The Polaris adapter audits the namespace that it gets
The Polaris adapter SHALL run `polaris audit --format json --only-show-failed-tests --log-level error`, followed by `--namespace <namespace>` when it gets a namespace, and by `--context <context>` when it gets a context other than the current one. With a namespace, the parser SHALL give no finding for a resource of another namespace.

#### Scenario: A report with a resource of another namespace
- **WHEN** Polaris runs over the namespace `argocd` and reports failed checks of a Deployment and a RoleBinding of `argocd`, and of a Deployment of `cert-manager`
- **THEN** the scan ran, and the findings are the checks of the two resources of `argocd`

#### Scenario: Polaris gets no namespace
- **WHEN** the adapter runs Polaris with no namespace
- **THEN** the command names no `--namespace`, and each resource of the report gives its findings

### Requirement: Polaris reports one finding for each failed check
The parser SHALL give one finding for each check of a resource, of its pod and of each of its containers, at `k8s:<kind>/<namespace>/<name>`, followed by `/<container>` for a check of a container. A cluster-scoped resource SHALL have no `<namespace>/`. The title SHALL be `[<check ID>] <message>`, and the severity HIGH for `danger` and MEDIUM for `warning`.

#### Scenario: Checks of a resource, its pod and its container
- **WHEN** the report holds failed `warning` checks of a Deployment, of its pod and of its container, and a failed `danger` check of a RoleBinding
- **THEN** the checks of the Deployment and of its pod are MEDIUM findings at the Deployment, the check of the container is a MEDIUM finding at the container, and the check of the RoleBinding is a HIGH finding

#### Scenario: A cluster-scoped resource
- **WHEN** the report holds a failed `danger` check of a ClusterRoleBinding
- **THEN** the finding is HIGH at `k8s:ClusterRoleBinding/<name>`

### Requirement: Ruff and golangci-lint read SARIF through the one reader
`RuffScanner.parse_output` and `GolangciLintScanner.parse_output` SHALL read their SARIF output through `findings_from_sarif`, which reads the document with `from_sarif`.

#### Scenario: golangci-lint names a file with a percent escape
- **WHEN** `GolangciLintScanner.parse_output` reads a SARIF result at `pkg/a%40b.go`, line 6
- **THEN** the finding has the location `pkg/a@b.go:6`

### Requirement: A Ruff finding names its file relative to the scanned tree
`RuffScanner` SHALL keep the tree that its scan gets, and SHALL make the decoded path of each finding relative to that tree.

#### Scenario: A Ruff result names a file in the tree
- **WHEN** Ruff answers a scan of `<tree>/canary.py` with a result at the URI `file://<tree>/canary.py`, line 21
- **THEN** the scan has the status `ran` and one finding at `canary.py:21`

#### Scenario: A Ruff URI holds percent escapes
- **WHEN** Ruff answers with a result at the URI `file://<tree>/sub%40dir/b%2520.py`, line 21
- **THEN** the finding is at `sub@dir/b%20.py:21`

#### Scenario: The review admits the Ruff finding of a changed file
- **WHEN** a review of the changed file `canary.py` runs Ruff, and Ruff answers with a result at the URI `file://<tree>/canary.py`, line 21
- **THEN** the evidence of `canary.py` holds the Ruff finding at `canary.py:21`

### Requirement: The text of a Ruff finding comes from its result
The description of a Ruff finding SHALL be the message of its result. Its fix SHALL be the description of the first fix of the result, else `See <helpUri>` of its rule, else empty. Its references SHALL hold the `helpUri` of its rule. The scan SHALL NOT read the `help` or the `fullDescription` of a Ruff rule.

#### Scenario: A Ruff result has a message and a fix
- **WHEN** Ruff answers with a B006 result with the message `Do not use mutable data structures for argument defaults` and the fix `Replace with None; initialize within function`
- **THEN** the finding has that message as its description and that fix as its fix

#### Scenario: A Ruff result has no fix
- **WHEN** Ruff answers with a BLE001 result with no fix, whose rule has the help URI `https://docs.astral.sh/ruff/rules/blind-except`
- **THEN** the fix of the finding is `See https://docs.astral.sh/ruff/rules/blind-except`

### Requirement: Only an empty SARIF output is a clean scan
A Ruff or golangci-lint scan SHALL have the status `ran` with no findings when the output of the tool is empty. A scan whose output is not empty and is not a SARIF 2.1.0 object SHALL have the status `failed`, also when the tool exits 0.

#### Scenario: The tool answers an empty output
- **WHEN** the tool executor answers Ruff or golangci-lint with an empty output and the exit code 0
- **THEN** the scan has the status `ran` and no findings

#### Scenario: The tool answers a JSON list
- **WHEN** the tool executor answers Ruff or golangci-lint with the output `[]` and the exit code 0
- **THEN** the scan has the status `failed`, no findings and the reason `Scanner execution failed: SARIF document must be a JSON object`

#### Scenario: The tool answers a text line
- **WHEN** the tool executor answers Ruff or golangci-lint with a text line that is not JSON and the exit code 0
- **THEN** the scan has the status `failed` and no findings

### Requirement: The scanner base reads one JSON document
`BaseSecurityScanner` SHALL parse the output of a tool with one `json.loads`. Output that is not one JSON document SHALL go to `parse_output` as text.

#### Scenario: A recorded scanner run
- **WHEN** a test parses the output of each recorded scanner run
- **THEN** each output parses with one `json.loads`

### Requirement: The kube-linter command builder passes each ignore pattern

`build_kubelinter_cmd` SHALL add one `--ignore-paths <pattern>` option for each pattern of its `ignore_paths` argument, after `--format json` and before `--config`, and SHALL add no `--ignore-paths` when the caller gives no pattern.

#### Scenario: The builder adds and omits the ignore option

- **WHEN** a test builds the command of the target `k8s` with the pattern `/srv/tree/k8s/.data/**`, and again with no pattern
- **THEN** the first command is `kube-linter lint k8s --format json --ignore-paths /srv/tree/k8s/.data/**`, and the second is `kube-linter lint k8s --format json`

### Requirement: The kube-linter scan ignores the data folder of its target

`KubelinterScanner` SHALL give kube-linter the pattern `<resolved target>/.data/**` through the `--ignore-paths` option of the tool when its target is a folder, and SHALL add no `--ignore-paths` when its target is a file. The scan SHALL add no folder walk of its own.

#### Scenario: The scan joins the data folder to the resolved target

- **WHEN** a test scans the folder `root` and the file `root/app.yaml` with the fake tool executor
- **THEN** the first command holds `--ignore-paths` with the absolute path of `root/.data/**`, and the second holds no `--ignore-paths`

### Requirement: A scan of a folder that holds a data folder reports no object under it

A kube-linter scan of a folder that holds a `.data` folder SHALL report no object of that folder.

#### Scenario: A scan of the fixture reports no object under the data folder

- **WHEN** a test runs `run_kubelinter_scan` on the folder `tests/fixtures/kubelinter_data_ignore/root` with the recorded run of kube-linter over that folder
- **THEN** each finding names `tests/fixtures/kubelinter_data_ignore/root/app/deploy.yaml`, and the command holds `--ignore-paths` with the absolute path of `root/.data/**`

### Requirement: A scan of a folder that holds a data folder builds no kustomization under it

A kube-linter scan of a folder that holds a `.data` folder SHALL build no kustomization of that folder, so it starts no clone of a remote base there.

#### Scenario: The recorded builds of a data folder

- **WHEN** a test reads `tests/fixtures/scanner_runs/kubelinter_data_ignore_builds.json`, which a `record` test wrote from real runs of kube-linter in a private `TMPDIR` over a scratch tree whose `.data/agent/wt1/app/kustomization.yaml` names a scratch git repository with a Deployment `base-app` as a `file://` remote base, and runs `run_kubelinter_scan` on a folder with the fake tool executor
- **THEN** the command of the scan is the recorded command of the run with `--ignore-paths`, which left no `kustomize-*` folder and reported no `base-app` object, while the recorded run without that option left one `kustomize-*` folder and reported 6 `base-app` objects

### Requirement: kubeconform keeps its default schema location beside extra locations
When `schema_locations` is empty, the kubeconform adapter SHALL pass no `-schema-location` argument. When `schema_locations` holds `default`, the adapter SHALL pass each distinct value in the given order. When it holds values but no `default`, the adapter SHALL pass `-schema-location default` first and then each distinct value in the given order.

#### Scenario: No extra schema location
- **WHEN** `run_kubeconform_validation` runs with empty `schema_locations`
- **THEN** the constructed kubeconform command contains no `-schema-location` argument

#### Scenario: One custom schema location beside the default
- **WHEN** `run_kubeconform_validation` runs with `schema_locations=("https://schema-a.example",)`
- **THEN** the constructed kubeconform command contains `-schema-location default` before `-schema-location https://schema-a.example`

#### Scenario: Two custom locations
- **WHEN** `run_kubeconform_validation` runs with `schema_locations=("https://schema-a.example", "https://schema-b.example")`
- **THEN** the command contains `-schema-location default`, `-schema-location https://schema-a.example` and `-schema-location https://schema-b.example` in that order

#### Scenario: The default is given first
- **WHEN** `run_kubeconform_validation` runs with `schema_locations=("default", "https://schema-a.example")`
- **THEN** the command contains one `-schema-location default` followed by `-schema-location https://schema-a.example`

#### Scenario: The default is given last
- **WHEN** `run_kubeconform_validation` runs with `schema_locations=("https://schema-a.example", "default")`
- **THEN** the command contains `-schema-location https://schema-a.example` followed by one `-schema-location default`

#### Scenario: A location is given twice
- **WHEN** `run_kubeconform_validation` runs with `schema_locations=("https://schema-a.example", "https://schema-a.example")`
- **THEN** the command contains `-schema-location default` followed by one `-schema-location https://schema-a.example`

### Requirement: kubeconform leaves out kustomization documents by API group
The kubeconform adapter SHALL leave out a file whose Kubernetes manifest documents all have the API group `kustomize.config.k8s.io`, whatever its file name and also when a document has no `kind`. A file that also holds a manifest document of another group SHALL stay in the command, and the adapter SHALL pass `-skip <apiVersion>/<Kind>` for each kustomization document of that file that has a `kind` and no comma in its `apiVersion` or `kind`.

#### Scenario: A target holds a kustomization file beside a manifest
- **WHEN** `run_kubeconform_validation` builds the kubeconform command for a target with a Pod manifest and a `kustomization.yaml` holding `apiVersion: kustomize.config.k8s.io/v1beta1` and `kind: Kustomization`
- **THEN** the command contains the path of the Pod manifest and no path of the kustomization file

#### Scenario: A kustomization document has another file name
- **WHEN** `run_kubeconform_validation` builds the kubeconform command for a target with a Pod manifest and `base.yaml` holding `apiVersion: kustomize.config.k8s.io/v1beta1` and `kind: Kustomization`
- **THEN** the command contains the path of the Pod manifest and no path of `base.yaml`

#### Scenario: A kustomization document has no kind
- **WHEN** `run_kubeconform_validation` builds the kubeconform command for a target with a Pod manifest and a `kustomization.yaml` that holds `apiVersion: kustomize.config.k8s.io/v1beta1` and no `kind`
- **THEN** the command contains the path of the Pod manifest and no path of the kustomization file

#### Scenario: A file holds a kustomization document beside a Pod
- **WHEN** `run_kubeconform_validation` builds the kubeconform command for a target with `mixed.yaml` holding a Pod and a kustomization document with `apiVersion: kustomize.config.k8s.io/v1beta1` and `kind: Kustomization`
- **THEN** the command contains the path of `mixed.yaml` and `-skip kustomize.config.k8s.io/v1beta1/Kustomization`

#### Scenario: A mixed file holds two kustomization document versions
- **WHEN** `run_kubeconform_validation` builds the kubeconform command for a target with `mixed.yaml` holding a Pod and kustomization documents with `apiVersion: kustomize.config.k8s.io/v1beta1` and `apiVersion: kustomize.config.k8s.io/v1alpha1`, both with `kind: Kustomization`
- **THEN** the `-skip` value names `kustomize.config.k8s.io/v1beta1/Kustomization` and `kustomize.config.k8s.io/v1alpha1/Kustomization`

#### Scenario: A kustomization document names another kind after a comma
- **WHEN** `run_kubeconform_validation` builds the kubeconform command for a target with `mixed.yaml` holding a Pod and a document with `apiVersion: kustomize.config.k8s.io/v1beta1` and `kind: "a,Pod"`
- **THEN** the command contains the path of `mixed.yaml` and no `-skip`, so kubeconform validates the Pod

### Requirement: kubeconform leaves out a Helm Chart.yaml without a kind
The kubeconform adapter SHALL leave out a file named `Chart.yaml` when each manifest document in it holds no `kind` key. It SHALL keep a document with `apiVersion` and no `kind` in a file with another name. A `Chart.yaml` that holds a manifest document with a `kind` SHALL stay. If no manifest remains, the scan SHALL be `not_applicable` and kubeconform SHALL NOT start.

#### Scenario: A manifest beside a Helm Chart.yaml
- **WHEN** a test calls `kubernetes_manifests` on a folder with a valid ConfigMap in `ok.yaml` and `chart/Chart.yaml` holding `apiVersion: v2`, `name: web` and `version: 1.0.0`
- **THEN** the returned list contains the path of `ok.yaml` and no path of `chart/Chart.yaml`

#### Scenario: A command built for a manifest and a Helm Chart.yaml
- **WHEN** a test calls `KubeconformScanner().build_command` on that folder
- **THEN** the command list contains the path of `ok.yaml` and no item that ends with `Chart.yaml`

#### Scenario: A target that holds only a Helm Chart.yaml
- **WHEN** a folder holds only `chart/Chart.yaml` with `apiVersion: v2`, `name: web` and `version: 1.0.0` and no `kind`, and a test calls `KubeconformScanner().is_applicable` on it
- **THEN** the call returns `False` with the message `No Kubernetes manifest in the target`

#### Scenario: A document with apiVersion and no kind in another file
- **WHEN** a folder holds `other.yaml` with `apiVersion: v1` and no `kind`, and a test calls `kubernetes_manifests` on it
- **THEN** the returned list contains the path of `other.yaml`

#### Scenario: A Chart.yaml that holds a manifest document with a kind
- **WHEN** a folder holds `Chart.yaml` with `apiVersion: v1`, `kind: ConfigMap` and `metadata.name`, and a test calls `kubernetes_manifests` on it
- **THEN** the returned list contains the path of `Chart.yaml`
