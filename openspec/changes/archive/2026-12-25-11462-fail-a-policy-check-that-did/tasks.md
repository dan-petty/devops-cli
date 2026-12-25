# Tasks

Each behavior group starts with its tests in `tests/k8s/test_k8s_policy.py`, which runs them
against the current tree first: the five causes are the same at HEAD as at `26b2fff6b`
(proposal.md, Feasibility). The `cli` and `process_fake` fixtures are the ones that
`tests/k8s/test_k8s_policy.py` uses today, and `_kyverno_report`, `_kyverno_result`, `_opa_eval` and
`_opa_answer` at `:27-67` build their answers.

## 1. Behavior: OPA evaluates each document of a manifest

- [x] 1.1 In `tests/k8s/test_k8s_policy.py`, add tests of case 1 and of an empty manifest:
  `test_cli_validate_policy_opa_reads_the_second_document` runs
  `cli("k8s", "validate-policy", str(manifest), "--engine", "opa")` on a file that holds a ConfigMap,
  a line `---` and a Pod, with an `opa` answer whose callable reads the file named after `--input` of
  the recorded `ProcessCall.argv` (`tests/support/fakes/process.py:35-46`) and answers
  `data.deny` with `false` for the ConfigMap document and with `["root user is not allowed"]` for the
  Pod document; assert exit code non-zero, one `deny` result with status `fail`, and no
  `All manifests passed` in the output. Add `test_cli_validate_policy_opa_evaluates_one_document_once`
  for a one-document manifest (one `opa eval` call, exit 0, `All manifests passed OPA policy
  evaluation`). Add tests that an empty file, a file of `---` only, a file holding `broken: [unclosed`
  and a folder as the manifest each exit non-zero, name the manifest path in the output, print no
  `All manifests passed` message, and start no `opa` process.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_policy.py` (the new cases fail before task 1.2)
- [x] 1.2 In `src/devops_cli/k8s/policy.py`, add `_opa_documents(input_path)` that raises
  `KubernetesError(f"OPA policy evaluation needs a manifest file: {input_path}")` when the path is
  missing or not a regular file, catches `OSError` with
  `KubernetesError(f"OPA policy evaluation cannot read manifest {input_path}: {exc}")`, raises
  `KubernetesError(f"Manifest {input_path} is not valid YAML: {exc}")` on `yaml.YAMLError`, and
  raises `KubernetesError(f"OPA policy evaluation found no manifest document in {input_path}")` when
  every document is `None` or the file holds none; it returns the remaining documents. Change
  `_opa_rule_results` to keep a `tempfile.TemporaryDirectory`, write the source text of each document
  to `document-<n>.yaml`, and run each query of `_opa_queries` for each document
  through `build_opa_eval_cmd(data_path=data_path, input_path=<document file>, query=query)` and
  `_rule_results_of_run`, documents in the outer loop. Update the docstring of `_opa_rule_results`.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_policy.py`

- [x] 1.3 Raise for a document with no rule result when no document violates the policy, name its
  number, and keep the indent of the first line of each document. Tests:
  `test_cli_validate_policy_opa_fails_on_a_document_with_no_rule_result` and
  `test_cli_validate_policy_opa_reads_an_indented_document` in `tests/k8s/test_k8s_policy.py`.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_policy.py`

- [x] 1.4 Refuse no text that OPA reads: a tab between tokens, a JSON escape and a byte order mark.
  Test: `test_cli_validate_policy_opa_reads_each_text_that_opa_reads`.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_policy.py`

## 2. Behavior: Rego package discovery

- [x] 2.1 In `tests/k8s/test_k8s_policy.py`, add tests of case 2 and of the non-Rego data path:
  `test_cli_validate_policy_opa_reads_a_rego_file_with_a_byte_order_mark` writes `a.rego` with
  `package clean` and `default deny := false`, and `b.rego` with a UTF-8 byte order mark before
  `package k8s` and `default deny := true`, answers `data.k8s.deny` with `true` through
  `_opa_answer`, and asserts one `opa` call ends with `data.k8s.deny` and the command exits non-zero.
  `test_cli_validate_policy_fails_on_a_rego_file_without_a_readable_package` writes `a.rego` with
  `package clean` and `b.rego` with `package` and `k8s` on two lines, and asserts exit non-zero,
  `b.rego` in the output, and no `All manifests passed` message. Add
  `test_cli_validate_policy_defaults_to_the_deny_query_for_a_manifest_data_path` with no `--policy`
  option and an `_opa_answer("data.deny", False)`, asserting the last `opa` argument is `data.deny`
  and the exit code is 0.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_policy.py` (the two failing cases fail before task 2.2)
- [x] 2.2 In `src/devops_cli/k8s/policy.py`, read each file in `_opa_package_names` with
  `encoding="utf-8-sig"`, replace the `except OSError: continue` with a `KubernetesError` naming the
  path, and after reading a file whose suffix is `_OPA_REGO_SUFFIX` raise
  `KubernetesError(f"OPA policy file {path} declares no package name that policy evaluation can
  read")` when no line of that file gave a name. Keep the fallback `data.deny` for a data path that
  is no `.rego` file. Update the docstrings of `_opa_package_names` and `_opa_queries`.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_policy.py`

- [x] 2.3 Read the package name from the first line that is not empty and not a comment, and read no
  folder as a `.rego` file. Tests: `test_cli_validate_policy_reads_the_package_from_the_declaration_only`
  and `test_cli_validate_policy_reads_no_folder_as_a_rego_file`.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_policy.py`

## 3. Behavior: Kyverno parse diagnostics

- [x] 3.1 Write the fixture `tests/fixtures/kyverno/parse-error-stderr.txt` with the stderr text that
  Kyverno 1.20.0 writes for an unparseable policy document with `-v 0`, as recorded in #11462:
  `Non-fatal parsing error for single document`. In `tests/config/test_command_builders.py`, update
  `test_the_kyverno_command_builder_asks_for_a_policy_report` (`:146-165`) to expect
  `[BIN_KYVERNO, "apply", "-v", "0", "policies/policy.yaml", "--resource", "k8s/app.yaml",
  "--policy-report", "--output-format", "json"]`. In `tests/k8s/test_k8s_policy.py`, add
  `test_cli_validate_policy_fails_on_a_kyverno_parse_error`: a `kyverno` answer with exit code 0, the
  stdout of `_kyverno_report(_kyverno_result())` and the stderr text of the new fixture, asserting the
  command exits non-zero, the output holds `Non-fatal parsing error for single document`, and it
  prints no `All manifests passed` message. Read the fixture with
  `FIXTURES / "kyverno" / "parse-error-stderr.txt"` as `_KYVERNO_REPORT` is read at `:21`.
  - Verification: `$ uv run pytest -n 4 tests/config/test_command_builders.py tests/k8s/test_k8s_policy.py` (both updated cases fail before task 3.2)
- [x] 3.2 In `src/devops_cli/config/commands.py`, make `build_kyverno_validate_cmd` pass `"-v", "0"`
  after `"apply"`, and update its docstring. In `src/devops_cli/k8s/policy.py`, add
  `_KYVERNO_PARSE_ERROR_MARKERS: Final[tuple[str, ...]] = ("Non-fatal parsing error for single document",)`,
  give `_rule_results_of_run` a keyword parameter `stderr_error` with a function, and raise
  `KubernetesError(f"Kyverno did not parse a policy document: {line.strip()}")` for the first stderr
  line that the function returns after the `127` check and before `parse`, whatever the exit code and
  whatever stdout holds. Pass `_kyverno_parse_error` at the Kyverno call of
  `validate_k8s_policy` and none at the OPA calls. Update both docstrings.
  - Verification: `$ uv run pytest -n 4 tests/config/test_command_builders.py tests/k8s/test_k8s_policy.py`

- [x] 3.3 Replace the fixture with the stderr that Kyverno 1.20.0 writes, and add the stderr that it
  writes for a `kustomization.yaml` in the policy folder. The second one does not fail the command.
  Test: `test_cli_validate_policy_passes_a_kustomization_in_the_policy_folder`.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_policy.py`

## 4. Behavior: a manifest is a Helm template only under the templates directory of a chart

- [x] 4.1 In `tests/security/test_security_kubeconform.py`, extend
  `test_only_the_yaml_files_that_do_not_parse_and_are_no_helm_template_go_to_kubeconform`
  (`:340-367`) with a file `alerts/alert.yaml` holding `name: {{ x }}` and `broken: [unclosed`, and
  expect it in the arguments of kubeconform beside `broken.yaml` and `configmap.yaml` and no file
  under `chart/templates/`. In `tests/commands/test_k8s_validate.py`, add
  `test_a_broken_manifest_with_template_brackets_outside_templates_fails`: a folder with a valid
  ConfigMap in `ok.yaml` and `alerts/alert.yaml` holding `name: {{ x }}` and `broken: [unclosed`, a
  `kubeconform` fake that answers `statusError` for `alerts/alert.yaml` as
  `test_an_unparseable_yaml_file_is_a_finding_and_a_helm_template_stays_out` (`:111-145`) scripts it,
  and assertions that kubeconform starts with `alerts/alert.yaml`, the finding is printed, and the
  exit code is 1.
  - Verification: `$ uv run pytest -n 4 tests/security/test_security_kubeconform.py tests/commands/test_k8s_validate.py` (both fail before task 4.2)
- [x] 4.2 In `src/devops_cli/security/kubeconform.py`, replace the text test at `:115-116` in
  `_is_unparseable_yaml` with `if "templates" in path.parts: return False`, and say in the docstrings
  of `_is_unparseable_yaml` and `kubernetes_manifests` that a file under a `templates` directory is a
  Helm template and that `{{` alone does not make one.
  - Verification: `$ uv run pytest -n 4 tests/security/test_security_kubeconform.py tests/commands/test_k8s_validate.py`

- [x] 4.3 Replace the path test of 4.2 with `_is_helm_template(path, text)`: the text holds `{{` and
  `}}`, and the file lies below a `templates` directory with a `Chart.yaml` beside it. Tests:
  `test_a_helm_template_of_a_chart_stays_out_for_each_target` and
  `test_a_broken_file_that_is_no_helm_template_is_in_the_set` in
  `tests/security/test_security_kubeconform.py`.
  - Verification: `$ uv run pytest -n 4 tests/security/test_security_kubeconform.py`

## 5. Behavior: the policy violation table shows rule text literally

- [x] 5.1 In `tests/output/test_output.py`, next to the `format_k8s_policy_table` check at
  `:1340-1357`, add a test that builds the table from a failing result whose message is
  `disallow [/x] label` and whose rule name holds `[r]`, renders it with `render_table` and
  `ensure_output_theme(Console(width=80, file=buf, color_system=None))`, and asserts that the render
  raises no error and that `disallow [/x] label` is in the rendered text. In
  `tests/k8s/test_k8s_policy.py`, add `test_cli_validate_policy_prints_a_message_with_brackets` with
  a `kyverno` answer of exit 1 and a report whose failing entry has the message
  `disallow [/x] label`, asserting the exit code is non-zero, the output holds
  `disallow [/x] label`, and `UNEXPECTED_ERROR` is not in the output.
  - Verification: `$ uv run pytest -n 4 tests/output/test_output.py tests/k8s/test_k8s_policy.py` (both fail before task 5.2)
- [x] 5.2 In `src/devops_cli/output/formatters/tables.py`, wrap the policy name, rule name, resource
  and message of `format_k8s_policy_table` (`:596-605`) in `escape_text`, keep the Status cell as
  `f"[{st_style}]{st}[/{st_style}]"`, and update the docstring.
  - Verification: `$ uv run pytest -n 4 tests/output/test_output.py tests/k8s/test_k8s_policy.py`

## 6. Checks: the five regression tests and the repository checks

- [x] 6.1 Run the five test files of the change together and confirm each of the five cases has a
  passing regression test.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_policy.py tests/config/test_command_builders.py tests/commands/test_k8s_validate.py tests/security/test_security_kubeconform.py tests/output/test_output.py`
- [x] 6.2 Run the static checks of the repository over the tree.
  - Verification: `$ make lint`
- [x] 6.3 Confirm that no generated document changed, because the change alters no command, option
  or message under `src/devops_cli/commands/` or `src/devops_cli/lang/`.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Archive the change after every task is ticked: `uv run devops openspec archive 11462-fail-a-policy-check-that-did`.
- Pending an agent: run `uv run pytest -n 4 tests/k8s/test_k8s_policy.py tests/config/test_command_builders.py tests/commands/test_k8s_validate.py tests/security/test_security_kubeconform.py tests/output/test_output.py` after the merge and post in one comment on #11462 the pass and fail counts of the run; each regression test of the five cases shall pass.
- Pending a person: merge the pull request that closes #11462 (SECURITY.md: only a person merges pull requests).
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
