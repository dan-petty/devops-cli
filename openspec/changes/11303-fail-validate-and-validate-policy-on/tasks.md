# Tasks

## 1. Behavior: fail k8s validate on bad YAML and findings

Kind: behavior.

- [ ] 1.1 In `tests/commands/test_k8s_validate.py`, add a test for a folder with `ok.yaml` (a valid ConfigMap), `broken.yaml` with `bad: [unclosed`, and `chart/templates/deploy.yaml` with `{{ .Release.Name }}`. The kubeconform fake answers with a `statusError` resource for `broken.yaml`. Assert that the command prints the finding for `broken.yaml`, prints no finding for the Helm template, exits 1, and gives kubeconform the paths of `ok.yaml` and `broken.yaml` and not the Helm template. Add a test for a folder with only `broken.yaml` where kubeconform starts with `broken.yaml` and the command exits 1. Add a parametrized test that a finding with `--format table`, `--json`, `--format json`, `--format yaml` and `--format yml` prints the finding and exits 1. Change the expected exit code of `test_a_finding_shows_the_text_of_the_manifest_as_text` from 0 to 1.
  Verification: `$ uv run pytest -n 4 tests/commands/test_k8s_validate.py` (the new cases fail on the tree before task 1.3)
- [ ] 1.2 In `tests/security/test_security_kubeconform.py`, add a test that `kubernetes_manifests` returns a manifest and an unparseable non-Helm YAML file, and leaves out the Helm template from `_NOT_MANIFESTS`. Add a test that `run_kubeconform_validation` gives kubeconform both the manifest and the unparseable file, and starts for a target with only the unparseable file.
  Verification: `$ uv run pytest -n 4 tests/security/test_security_kubeconform.py` (the new cases fail on the tree before task 1.3)
- [ ] 1.3 In `src/devops_cli/security/kubeconform.py`, keep `is_kubernetes_manifest` as it is. Change `kubernetes_manifests` to return each valid manifest plus each YAML file for which `_parse_documents` returns `None` and whose text holds no `{{` and `}}` Helm template delimiters. Change `KubeconformScanner.is_applicable` to use `kubernetes_manifests` instead of `any(is_kubernetes_manifest(...))`. In `src/devops_cli/commands/k8s/security_audit.py`, raise `typer.Exit(1)` after `emit_serialized` when `findings` is non-empty, and after `format_k8s_schema_table` on the table path. Keep the success message and exit 0 only when `findings` is empty.
  Verification: `$ uv run pytest -n 4 tests/commands/test_k8s_validate.py tests/security/test_security_kubeconform.py`
- [ ] 1.4 Regenerate the command documents after the change to `validate_cmd` with `uv run devops docs generate`, and commit any generated change.
  Verification: `$ uv run devops docs generate && uv run devops docs check`

## 2. Data: record the Kyverno policy report

Kind: data.

- [ ] 2.1 On a host with `kyverno` 1.20.0 on PATH (not this dev container), create `tests/fixtures/kyverno/policy.yaml`, a `ClusterPolicy` with a rule that requires a label on each Pod, and `tests/fixtures/kyverno/manifest.yaml`, a multi-document YAML with a labeled Pod and an unlabeled Pod. Run `kyverno apply tests/fixtures/kyverno/policy.yaml --resource tests/fixtures/kyverno/manifest.yaml --policy-report --output-format json` and write its stdout to `tests/fixtures/kyverno/policy-report.json`. Commit the policy, the manifest and the report without editing the report.
  Verification: `$ uv run python -c "import json; from pathlib import Path; d = json.loads(Path('tests/fixtures/kyverno/policy-report.json').read_text()); assert d['apiVersion'] == 'openreports.io/v1alpha1' and d['kind'] == 'ClusterReport'; results = d['results']; assert {'pass', 'fail'} <= {r['result'] for r in results}; assert all(isinstance(r['policy'], str) and isinstance(r['rule'], str) for r in results)"`

## 3. Behavior: Kyverno policy report flags and parser

Kind: behavior.

- [ ] 3.1 In `tests/k8s/test_k8s_policy.py`, replace `test_parse_kyverno_output_empty` and the nested-`policy`/`rule` shape of `test_parse_kyverno_output_valid` with tests that `parse_kyverno_output` reads the report recorded in task 2.1, returns one result for each entry, and accepts two reports separated by a line `---`. Add tests that empty text, non-JSON text, a report without `results`, and a report with empty `results` raise `KubernetesError`. Add CLI tests with the Kyverno fake answering exit 0 with empty stdout and with non-JSON stdout: each run exits non-zero and prints no `All manifests passed`. Keep the existing non-zero engine error test that expects `error: failed to load policy` in the output. Change `test_validate_k8s_policy_live` and `test_cli_validate_policy_passes_with_passing_rule_and_fails_on_violation` to use a report with a `results` list.
  Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_policy.py` (the new cases fail on the tree before task 3.3)
- [ ] 3.2 In `tests/config/test_command_builders.py`, add a test for `build_kyverno_validate_cmd` with a manifest path and a policy path. Assert that the argument list contains `--policy-report`, `--output-format`, `json` and does not contain `--output`.
  Verification: `$ uv run pytest -n 4 tests/config/test_command_builders.py` (the new case fails on the tree before task 3.3)
- [ ] 3.3 In `src/devops_cli/config/commands.py`, change `build_kyverno_validate_cmd` to end with `--policy-report`, `--output-format`, `json` instead of `--output`, `json`. In `src/devops_cli/k8s/policy.py`, rewrite `parse_kyverno_output` to split stdout on `---` lines, decode each document as JSON, require a `results` list of objects with string `policy`, `rule` and `result` fields, read the first `resources` entry for kind and name, return one `PolicyRuleResult` for each entry, and raise `KubernetesError` for empty, invalid or result-less text. In `validate_k8s_policy`, keep the non-zero engine error with engine stderr text when stdout is empty or unreadable; let a parser `KubernetesError` on exit 0 reach the CLI wrapper so the command exits non-zero.
  Verification: `$ uv run pytest -n 4 tests/config/test_command_builders.py tests/k8s/test_k8s_policy.py`

## 4. Behavior: OPA deny-only rule and query

Kind: behavior.

- [ ] 4.1 Make the directory `tests/fixtures/opa` and add `tests/fixtures/opa/eval-output.json` with a `result` list whose first `expressions` entry holds a `value` object `{"allow": true, "deny": false}`. In `tests/k8s/test_k8s_policy.py`, replace `test_parse_opa_output_valid` with tests that read this fixture and assert the `allow` result is `pass`. Add tests that `parse_opa_output` gives `pass` for `allow: true` and `fail` for `deny: true`, gives `fail` for an object value with `deny: ["root user is not allowed"]` and `pass` for an object value with `deny: []`, gives `fail` for a direct `true` or non-empty list value and `pass` for a direct `false` or empty list value, and raises `KubernetesError` for empty and non-JSON text. In `tests/config/test_command_builders.py`, add a test that `build_opa_eval_cmd` with no query ends with `data.deny`. In `tests/k8s/test_k8s_policy.py`, add a CLI test with `--engine opa --policy <file>` where the Rego file has `package k8s`; assert that the `opa` fake received `data.k8s.deny` as the last argument. Add a CLI test with `--engine opa --policy <dir>` where the directory holds `a.rego` with `package k8s` and `b.rego` with `package k8s.pod`; assert that the `opa` fake received `data.k8s.deny` and `data.k8s.pod.deny` in one run each, and that the report holds the results of both queries. Add a CLI test with `--engine opa --policy <file>` whose only `.rego` file has no `package` line; assert that the `opa` fake received `data.deny`.
  Verification: `$ uv run pytest -n 4 tests/config/test_command_builders.py tests/k8s/test_k8s_policy.py` (the new cases fail on the tree before task 4.2)
- [ ] 4.2 In `src/devops_cli/config/commands.py`, change the default query of `build_opa_eval_cmd` to `data.deny`. In `src/devops_cli/k8s/policy.py`, change `_parse_opa_eval_entry` and `parse_opa_output` so an object value fails only the `deny` key when it is true or non-empty and passes `allow` and other keys, a direct `true` or non-empty value returns one failing `deny` result, a direct `false` or empty value returns one passing `deny` result, and empty or non-JSON output raises `KubernetesError`. Add a helper that reads the `package` declarations of an OPA policy file, or of each `.rego` file below an OPA policy directory recursively, and returns the distinct queries `data.<package>.deny` in sorted order; dots in a package name stay dots. Pass these queries to `build_opa_eval_cmd` from `validate_k8s_policy`, one `opa eval` per query, and append the parsed results in query order; use `data.deny` when no package name is found. Use an internal parse helper that returns no rule results for a query output with no `result` entry; raise `KubernetesError` when no query gives a rule result.
  Verification: `$ uv run pytest -n 4 tests/config/test_command_builders.py tests/k8s/test_k8s_policy.py`

## 5. Checks

Kind: other.

- [ ] 5.1 Run the repository lint gate over the changed tree.
  Verification: `$ make lint`

## Workflow follow-up

- Archive the change when every task is ticked: `uv run devops openspec archive 11303-fail-validate-and-validate-policy-on`.
- Pending an agent: run `uv run pytest -n 4 tests/commands/test_k8s_validate.py tests/security/test_security_kubeconform.py tests/config/test_command_builders.py tests/k8s/test_k8s_policy.py` on `origin/main` after the merge and post one comment on the item with the result.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
