# Tasks

## 1. Behavior: fail k8s validate on bad YAML and findings

Kind: behavior.

- [ ] 1.1 In `tests/commands/test_k8s_validate.py`, add a test for a folder with `ok.yaml` (a valid ConfigMap), `broken.yaml` with `bad: [unclosed`, and `chart/templates/deploy.yaml` with `apiVersion: apps/v1` and `name: {{ .Release.Name }}`. The kubeconform fake answers with a `statusError` resource for `broken.yaml`. Assert that the command prints the finding for `broken.yaml`, prints no finding for the Helm template, exits 1, and gives kubeconform the paths of `ok.yaml` and `broken.yaml` and not the Helm template. Add a test for a folder with only `broken.yaml` where kubeconform starts with `broken.yaml` and the command exits 1. Add a parametrized test that a finding with `--format table`, `--json`, `--format json`, `--format yaml` and `--format yml` prints the finding and exits 1. Change the expected exit code of `test_a_finding_shows_the_text_of_the_manifest_as_text` from 0 to 1. Keep `test_a_target_with_no_manifest_says_so_and_fails` as it is.
  Verification: `$ uv run pytest -n 4 tests/commands/test_k8s_validate.py` (the new cases fail on the tree before task 1.3)
- [ ] 1.2 In `tests/security/test_security_kubeconform.py`, add a test that `kubernetes_manifests` returns a manifest and an unparseable non-Helm YAML file, and leaves out the Helm template from `_NOT_MANIFESTS`. Add a test that `run_kubeconform_validation` gives kubeconform both the manifest and the unparseable file, and starts for a target with only the unparseable file. Add a test for a directory with `broken.yaml` (`bad: [unclosed`), a ConfigMap with the value `op: =`, an `mkdocs.yml` with a `!!python/name:` tag and that Helm template: kubeconform gets only `broken.yaml` and the ConfigMap. Keep `test_a_target_with_no_manifest_is_not_applicable_and_starts_no_kubeconform` as it is.
  Verification: `$ uv run pytest -n 4 tests/security/test_security_kubeconform.py` (the new cases fail on the tree before task 1.3)
- [ ] 1.3 In `src/devops_cli/security/kubeconform.py`, keep `is_kubernetes_manifest` as it is. Change `kubernetes_manifests` to return each file that `is_kubernetes_manifest` accepts, plus each `.yaml` or `.yml` file that a new helper accepts. The helper accepts a file that exists, that is not larger than `CONST_MAX_INSPECT_FILE_SIZE_BYTES`, for which `_parse_documents` returns `None`, and whose text does not hold both `{{` and `}}`. The text must also hold `apiVersion`, or `yaml.compose_all` with `yaml.SafeLoader` must raise `yaml.YAMLError` for it. Change `KubeconformScanner.is_applicable` to use `kubernetes_manifests` instead of `any(is_kubernetes_manifest(...))`. Correct the docstrings of `kubernetes_manifests`, `is_applicable` and `build_command`, which name only manifests. In `src/devops_cli/commands/k8s/security_audit.py`, raise `typer.Exit(1)` after `emit_serialized` when `findings` is non-empty, and after `format_k8s_schema_table` on the table path. Keep the success message and exit 0 only when `findings` is empty.
  Verification: `$ uv run pytest -n 4 tests/commands/test_k8s_validate.py tests/security/test_security_kubeconform.py`
- [ ] 1.4 Regenerate the command documents after the change to `k8s_validate` with `uv run devops docs generate`, and commit any generated change.
  Verification: `$ uv run devops docs generate && uv run devops docs check`

## 2. Data: record the Kyverno policy report

Kind: data.

- [ ] 2.1 Copy the three files of the section "Recorded Kyverno report" of design.md to `tests/fixtures/kyverno/policy.yaml` (a `ValidatingPolicy` that requires a label on each ConfigMap), `tests/fixtures/kyverno/manifest.yaml` (a labeled and an unlabeled ConfigMap) and `tests/fixtures/kyverno/policy-report.json`. Do not edit the report: it is the recorded stdout of Kyverno 1.20.0. This task needs no Kyverno.
  Verification: `$ uv run python -c "import json; from pathlib import Path; d = json.loads(Path('tests/fixtures/kyverno/policy-report.json').read_text()); assert d['apiVersion'] == 'openreports.io/v1alpha1' and d['kind'] == 'ClusterReport'; results = d['results']; assert {'pass', 'fail'} <= {r['result'] for r in results}; assert all(isinstance(r['policy'], str) and isinstance(r['rule'], str) for r in results)"`

## 3. Behavior: Kyverno policy report flags and parser

Kind: behavior.

- [ ] 3.1 In `tests/k8s/test_k8s_policy.py`, replace `test_parse_kyverno_output_empty` and the nested-`policy`/`rule` shape of `test_parse_kyverno_output_valid` with tests that `parse_kyverno_output` reads the report recorded in task 2.1, returns one result for each entry, accepts two reports that each follow a line `---`, and gives an empty message for an entry with no `message`. Add tests that empty text, non-JSON text, a report without `results`, and a report with empty `results` raise `KubernetesError`. Add CLI tests with the Kyverno fake answering exit 0 with empty stdout and with non-JSON stdout: each run exits non-zero and prints no `All manifests passed`. Keep the existing non-zero engine error test that expects `error: failed to load policy` in the output. Change `test_validate_k8s_policy_live` and `test_cli_validate_policy_passes_with_passing_rule_and_fails_on_violation` to use a report with a `results` list.
  Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_policy.py` (the new cases fail on the tree before task 3.3)
- [ ] 3.2 In `tests/config/test_command_builders.py`, add a test for `build_kyverno_validate_cmd` with a manifest path and a policy path. Assert that the argument list contains `--policy-report`, `--output-format`, `json` and does not contain `--output`.
  Verification: `$ uv run pytest -n 4 tests/config/test_command_builders.py` (the new case fails on the tree before task 3.3)
- [ ] 3.3 In `src/devops_cli/config/commands.py`, change `build_kyverno_validate_cmd` to end with `--policy-report`, `--output-format`, `json` instead of `--output`, `json`. In `src/devops_cli/k8s/policy.py`, rewrite `parse_kyverno_output` to split stdout on `---` lines, decode each document as JSON, require a `results` list of objects with string `policy`, `rule` and `result` fields, read the first `resources` entry for kind and name, give an empty message for an absent `message` and `unknown-rule` for an absent `rule`, return one `PolicyRuleResult` for each entry, and raise `KubernetesError` for empty, invalid or result-less text. In `validate_k8s_policy`, parse the stdout also after a non-zero exit. When the exit code is not zero and the parser gives no rule result or raises, keep the current engine error (`src/devops_cli/k8s/policy.py:162-167`): the stderr text, or the stdout text when stderr is empty. Let a parser `KubernetesError` on exit 0 reach the CLI wrapper so the command exits non-zero.
  Verification: `$ uv run pytest -n 4 tests/config/test_command_builders.py tests/k8s/test_k8s_policy.py`

## 4. Behavior: OPA deny-only rule and query

Kind: behavior.

- [ ] 4.1 Make the directory `tests/fixtures/opa` and copy the recorded OPA output of the section "OPA deny-only result and query" of design.md to `tests/fixtures/opa/eval-output.json`. It holds the `text` `data.k8s` and the `value` `{"allow": true, "deny": false}`. In `tests/k8s/test_k8s_policy.py`, replace `test_parse_opa_output_valid` with tests that read this fixture and assert the `allow` result is `pass`. Add tests of `parse_opa_output` with the `text` `data.k8s`: `allow: true` gives `pass`, `deny: true` and `deny: ["root user is not allowed"]` give `fail`, and `deny: []` gives `pass`. Add tests with the `text` `data.k8s.deny`: the values `true`, `["root user is not allowed"]`, `{"root_user": "no root user"}` and `{"deny": false}` each give one `deny` result with `fail`, and the values `false`, `[]` and `{}` each give one `deny` result with `pass`. Add tests that empty text, non-JSON text, `{}` and a `data.k8s` value that is not an object raise `KubernetesError`. In `tests/config/test_command_builders.py`, add a test that `build_opa_eval_cmd` with no query ends with `data.deny`. In `tests/k8s/test_k8s_policy.py`, add a CLI test with `--engine opa --policy <file>` where the Rego file has `package k8s`; assert that the `opa` fake received `data.k8s.deny` as the last argument. Add a CLI test with `--engine opa --policy <dir>` where the directory holds `a.rego` with `package k8s` and `b.rego` with `package k8s.pod`; assert that the `opa` fake received `data.k8s.deny` and `data.k8s.pod.deny` in one run each, and that the report holds the results of both queries. Add a CLI test with `--engine opa --policy <file>` whose only `.rego` file has no `package` line; assert that the `opa` fake received `data.deny`. Add a CLI test for the same two-package directory where the `opa` fake answers the first query with a `deny` value of `[]` and the second with exit 2, empty stderr and `{"errors": [{"message": "rule data.k8s.pod.deny produced conflicting values"}]}` on stdout: the command exits non-zero, prints `produced conflicting values` and prints no `All manifests passed`. Add a CLI test where the `opa` fake answers each query with exit 0 and `{}`: the command exits non-zero, names `default deny := false` and prints no `All manifests passed`.
  Verification: `$ uv run pytest -n 4 tests/config/test_command_builders.py tests/k8s/test_k8s_policy.py` (the new cases fail on the tree before task 4.2)
- [ ] 4.2 In `src/devops_cli/config/commands.py`, change the default query of `build_opa_eval_cmd` to `data.deny`. In `src/devops_cli/k8s/policy.py`, change `_parse_opa_eval_entry` and `parse_opa_output` to read the `text` of the expression. When `text` ends with `.deny`, return one `deny` result for the value, also for an object: `fail` when the value is true or non-empty, and `pass` when it is false or empty. For each other `text`, read the keys of the object as rule names, and give `fail` only to a true or non-empty `deny`. Raise `KubernetesError` for empty text, non-JSON text, an empty `result` list, an entry without these fields and a document that is not an object. Add a helper that reads the path given to OPA as `--data`: the `package` declarations of a file, or of each `.rego` file below a directory recursively. It returns the distinct queries `data.<package>.deny` in sorted order; dots in a package name stay dots. Pass these queries to `build_opa_eval_cmd` from `validate_k8s_policy`, one `opa eval` per query, and append the parsed results in query order; use `data.deny` when the path does not exist or gives no package name. Check each run before the next one: exit 127 and a non-zero exit with no rule result raise the current errors at once. Use an internal parse helper that returns no rule results for the output of an exit 0 run with no `result` entry. Raise `KubernetesError` when no query gives a rule result; its text names the queries and the correction `default deny := false`.
  Verification: `$ uv run pytest -n 4 tests/config/test_command_builders.py tests/k8s/test_k8s_policy.py`

## 5. Documents: the kubeconform page of the knowledge base

Kind: documents.

- [ ] 5.1 In `src/devops_cli/ai/knowledge_base/it_domains/tools/kubeconform.md`, correct the two paragraphs at lines 20 and 22. The finding of a resource with no kind is at `<manifest>` alone. The adapter also gives kubeconform each YAML file that does not parse and that is not a Helm template. A target is `not_applicable` when it holds no manifest and no such file. `devops k8s validate` exits 1 when it has a finding.
  Verification: `$ uv run devops docs check`

## 6. Checks

Kind: other.

- [ ] 6.1 Run the repository lint gate over the changed tree.
  Verification: `$ make lint`

## Workflow follow-up

- Archive the change when every task is ticked: `uv run devops openspec archive 11303-fail-validate-and-validate-policy-on`.
- Pending an agent: run `uv run pytest -n 4 tests/commands/test_k8s_validate.py tests/security/test_security_kubeconform.py tests/config/test_command_builders.py tests/k8s/test_k8s_policy.py` on `origin/main` after the merge and post one comment on the item with the result.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
