# Proposal

## Why

`devops k8s validate` and `devops k8s validate-policy` pass when they checked nothing or found a fault (#11303). A script that uses either command as a check cannot tell a clean manifest from a schema finding, an unparseable YAML file, a wrong Kyverno report, or a true OPA `allow` rule. The commands must fail on bad input and must read the reports of their tools correctly.

## What Changes

- `devops k8s validate` gives each YAML file that does not parse to kubeconform, so kubeconform reports it as a `statusError` finding. A folder with only such a file starts kubeconform too. A Helm template stays out of the arguments, as it does now (#2214 closed as completed). A correct YAML file with an application tag, such as an `mkdocs.yml`, also stays out.
- `devops k8s validate` exits 1 when it has at least one finding, in table output and in each serialized output format.
- `build_kyverno_validate_cmd` asks for a Kyverno policy report with `--policy-report` and `--output-format json`. It does not pass `--output json`, which names an output file or folder for generated resources.
- `parse_kyverno_output` reads the result entries of a real Kyverno policy report, where `policy` and `rule` are strings and the checked resources are in `resources`. It accepts multiple JSON documents separated by `---`, which Kyverno writes before a namespaced report.
- An empty or unreadable report from either policy engine is a `KubernetesError`, not a pass with 0 rules. When an engine run exits non-zero with no rule result, the error keeps the error text of the engine: the stderr text, or the stdout text when stderr is empty, as OPA writes it.
- The OPA path queries the `deny` rule of each policy package in the policy file or directory and fails only when `deny` is true or non-empty. A `deny` rule that gives an object is one result. A true `allow` or other rule passes.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `k8s-validate`: an unparseable YAML file is reported as a finding, a Helm template stays out, and findings exit 1 in each output format. A target is `not_applicable` only when it holds no manifest and no such file.
- `scanner-adapters`: the kubeconform adapter gives kubeconform each YAML file that does not parse, and the finding for such a file is at its path alone.
- `k8s-policy-validation`: Kyverno report flags, policy report fields and documents, empty or unreadable reports, and the OPA `deny` rule and query are defined.

## Impact

- Code: `src/devops_cli/security/kubeconform.py`, `src/devops_cli/commands/k8s/security_audit.py`, `src/devops_cli/config/commands.py`, `src/devops_cli/k8s/policy.py`.
- Tests: `tests/commands/test_k8s_validate.py`, `tests/security/test_security_kubeconform.py`, `tests/config/test_command_builders.py`, `tests/k8s/test_k8s_policy.py`.
- Fixtures: `tests/fixtures/kyverno/policy.yaml`, `tests/fixtures/kyverno/manifest.yaml`, `tests/fixtures/kyverno/policy-report.json`, `tests/fixtures/opa/eval-output.json`.
- Behavior: both commands change their exit code on bad input, and the Kyverno and OPA output parsers change their accepted input. `devops scan report` and the agent tool `k8s_validate_manifests` use the same adapter, so they also report a YAML file that does not parse. No command option or dependency changes.
- Documents: the command help text and options do not change; the generated command documents stay current. The knowledge base page `src/devops_cli/ai/knowledge_base/it_domains/tools/kubeconform.md` states the old behavior and changes.

The change fits one pull request. It adds no dependency, manifest or workflow.

## Feasibility

**Premise verdict:** holds

The premise was confirmed against the source at commit `6d9c9984a` and the tool on PATH:

- `src/devops_cli/security/kubeconform.py:33-41` logs a YAML parse error at debug level and returns `None`; `is_kubernetes_manifest` turns that into `False` (`:59-76`), and `kubernetes_manifests` leaves the file out of the kubeconform arguments (`:79-87`). kubeconform `v0.8.0` is on PATH, and the recorded report in `tests/security/test_security_kubeconform.py:185-212` shows that kubeconform writes `statusError` for a file that it cannot parse when it gets the file.
- `src/devops_cli/commands/k8s/security_audit.py:402-411` prints the serialized findings or the table and returns without `typer.Exit(1)`.
- `src/devops_cli/config/commands.py:313` appends `--output`, `json`. The Kyverno CLI reference at <https://kyverno.io/docs/kyverno-cli/reference/kyverno_apply/> gives `-o, --output` as the file or directory of generated resources, and gives `-p, --policy-report` with `--output-format json` as the policy report form.
- `src/devops_cli/k8s/policy.py:57-58` calls `.get` on the `policy` and `rule` values, which are strings in a policy report, and `:47-52` returns `[]` for empty or non-JSON text. `:88` sets `fail` for each truthy binding, so `allow: true` fails.
- `src/devops_cli/config/commands.py:320` uses the whole document query `data`.
- A run of Kyverno 1.20.0 (`ghcr.io/kyverno/kyverno-cli:v1.20.0`) confirms the report shape, the `---` lines and the exit code 1 for a violation. It refuses a `ClusterPolicy` and accepts a `ValidatingPolicy`. design.md holds the recorded report.
- A run of OPA 1.23.3 (`docker.io/openpolicyagent/opa`) confirms that `text` holds the query, that a `deny` rule can give an object, and that an error is a JSON object on stdout with exit code 2.

## Existing Tool Considered

The alternatives check of 2026-12-24 in the issue body records the verdict `none`. It found no external tool that covers these repairs to the devops-cli wrapper. The change keeps the existing kubeconform `0.8.0` and Kyverno CLI tools and repairs the code that calls them and reads their reports. It builds no replacement validator.

Internal code deleted or replaced:

- The `--output json` argument of `build_kyverno_validate_cmd` (`src/devops_cli/config/commands.py:313`).
- The nested `policy` and `rule` mapping lookup in `parse_kyverno_output` (`src/devops_cli/k8s/policy.py:57-58`) and its `return []` paths for empty and non-JSON text (`:47-52`).
- The default `data` query of `build_opa_eval_cmd` (`src/devops_cli/config/commands.py:320`) and the rule mapping that marks every truthy OPA binding as `fail` (`src/devops_cli/k8s/policy.py:88`).
