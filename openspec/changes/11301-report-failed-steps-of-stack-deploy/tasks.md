# Tasks

## 1. Behavior: deploy-stack names a failed step and exits 1

Kind: behavior. Changes: `src/devops_cli/commands/k8s/stack_lifecycle.py`, `tests/commands/k8s/test_k8s_devops_stack.py`, `tests/commands/k8s/test_k8s.py`.

- [ ] 1.1 Add five tests to `tests/commands/k8s/test_k8s_devops_stack.py`, one for each row below. They use the fixtures `cluster`, `process_fake` and `env_tree` and the options `--no-push-secrets --no-wait`. They use `answer_helm_version` and `answer_no_pending_releases` of `tests/support/k8s_commands.py`. The error text of the manifest test and of the install test is `refused: [/spec/ports] is not valid`. A callable answer gives that text only when `call.capture_output` is true, because the process fake also gives it to a call that does not capture it.
  - `test_deploy_stack_names_a_failed_manifest_apply_and_goes_on`, stack `llm`, parametrized over the scenarios "A manifest file is refused" and "A rendered manifest file is refused". It also asserts that the output holds `Failed to apply manifest` one time only.
  - `test_deploy_stack_names_a_failed_helm_repository_and_goes_on`, stack `llm`: the scenario "The name of a Helm repository has another URL".
  - `test_deploy_stack_names_a_failed_helm_install_and_goes_on`, stack `llm`: the scenario "A Helm install fails". It also asserts that the output holds no `open-webui installed`. The double matches each `helm upgrade` call that holds `open-webui`, because flags come before the release name.
  - `test_a_step_that_stops_the_deploy_keeps_the_failures_before_it_on_the_output`, stack `chat`: the scenario "A later step stops the deploy".
  - `test_deploy_stack_applies_a_post_helm_file_after_a_failed_read_of_the_served_kinds`, stack `llm`: the scenario "The read fails in the deploy".
  - Verification: `$ uv run pytest -n 4 tests/commands/k8s/test_k8s_devops_stack.py::test_deploy_stack_names_a_failed_manifest_apply_and_goes_on tests/commands/k8s/test_k8s_devops_stack.py::test_deploy_stack_names_a_failed_helm_repository_and_goes_on tests/commands/k8s/test_k8s_devops_stack.py::test_deploy_stack_names_a_failed_helm_install_and_goes_on tests/commands/k8s/test_k8s_devops_stack.py::test_a_step_that_stops_the_deploy_keeps_the_failures_before_it_on_the_output tests/commands/k8s/test_k8s_devops_stack.py::test_deploy_stack_applies_a_post_helm_file_after_a_failed_read_of_the_served_kinds` (`test_a_step_that_stops_the_deploy_keeps_the_failures_before_it_on_the_output` passes before and after task 1.2; the others fail before it)
- [ ] 1.2 In `src/devops_cli/commands/k8s/stack_lifecycle.py`, add `_StepFailures` and `_report_deployed` as [design.md](design.md#decisions) gives them. Give the required parameter `failures` to `_deploy_helm_repos`, `_apply_single_manifest`, `_apply_manifest_files`, `_apply_post_helm_paths`, `_deploy_native_manifests` and `_install_single_release`. Add `capture=True` to the `helm repo add` calls and to the two applies of `_apply_single_manifest`, and record each result. Change `_cluster_serves_kind` as [design.md](design.md#a-failed-read-of-the-served-kinds-skips-no-object) gives it. Keep the error line of `_install_single_release`, add `safe=True` to it and set `failures.failed = True` after it. In `deploy_stack`, make the `_StepFailures` before step 4, replace the lines of the success message with `_report_deployed`, and call `failures.exit_if_failed()` after `_apply_stack_config_writes`. Pass a `_StepFailures` in the two tests that call a changed helper: `test_apply_single_manifest_renders_domain_template`, and `test_llm_stack_applies_gateway_servicemonitor_after_helm_and_deletes_before_uninstall` of `tests/commands/k8s/test_k8s.py`.
  - Verification: `$ uv run pytest -n 4 tests/commands/k8s/test_k8s_devops_stack.py tests/commands/k8s/test_k8s.py && uv run ruff check --config pyproject.toml src/devops_cli/commands/k8s/stack_lifecycle.py`

## 2. Behavior: teardown-stack names a failed step and exits 1

Kind: behavior. Changes: the files of group 1.

- [ ] 2.1 Add five tests to `tests/commands/k8s/test_k8s_devops_stack.py`, with the fixtures and the error text of task 1.1.
  - `test_teardown_stack_names_a_failed_step_and_goes_on`, parametrized over the first five scenarios of the second requirement of the [spec delta](specs/k8s-helm-deploy/spec.md). The uninstall has two cases: an error text and no text. Each case asserts the line of the failed step, no other failed step, and the start of the next step that the scenario names. It also asserts no `torn down` line and exit code 1.
  - `test_teardown_stack_exits_one_after_a_failed_delete_of_a_build`, stack `devops`: the scenario "The deletes of a build and of the product base are refused". `kubectl kustomize` answers with `_CONFIGMAP_TEMPLATE` for both builds.
  - `test_teardown_stack_of_a_stack_that_is_gone_exits_zero`, stack `logging`: the scenario "The stack is gone". The double answers `helm uninstall` and `kubectl delete` with exit code 1 when the call does not hold `--ignore-not-found`. The test also asserts that the uninstall holds the flag.
  - `test_teardown_stack_skips_the_chart_kinds_that_the_cluster_does_not_serve`, stack `devops`: the scenario "The teardown of a cluster without the chart of the kind" of the [k8s-environment-root delta](specs/k8s-environment-root/spec.md), with the helpers `_product_base` and `_kustomize` of the file.
  - `test_teardown_stack_deletes_a_chart_kind_after_a_failed_read_of_the_served_kinds`, stack `devops`, with the same helpers: the two cases of the scenario "The read fails in the teardown".
  - Verification: `$ uv run pytest -n 4 tests/commands/k8s/test_k8s_devops_stack.py::test_teardown_stack_names_a_failed_step_and_goes_on tests/commands/k8s/test_k8s_devops_stack.py::test_teardown_stack_exits_one_after_a_failed_delete_of_a_build tests/commands/k8s/test_k8s_devops_stack.py::test_teardown_stack_of_a_stack_that_is_gone_exits_zero tests/commands/k8s/test_k8s_devops_stack.py::test_teardown_stack_skips_the_chart_kinds_that_the_cluster_does_not_serve tests/commands/k8s/test_k8s_devops_stack.py::test_teardown_stack_deletes_a_chart_kind_after_a_failed_read_of_the_served_kinds` (`test_teardown_stack_deletes_a_chart_kind_after_a_failed_read_of_the_served_kinds` passes before and after task 2.2; the others fail before it)
- [ ] 2.2 In `src/devops_cli/commands/k8s/stack_lifecycle.py`, make a `_StepFailures` in `teardown_stack` before step 1. Give the required parameter `failures` to `_delete_product_base`, `_delete_build`, `_delete_rendered_configmaps` and `_teardown_namespaces`. The first two keep their warning, add `safe=True` to it and set `failures.failed = True`. Add `capture=True` to the other five calls of the table of [design.md](design.md#print-a-failure-when-it-occurs-and-hold-only-that-one-occurred) and record each result. Add `--ignore-not-found` to the `helm uninstall` of `teardown_stack`. Move the check of `_apply_product_base_after_helm` into `_served_documents`, and give its result for `product_base.after_helm` to `_delete_product_base`. Call `failures.exit_if_failed()` before the `torn down` line. In `test_trivy_operator_helm_repo_release_and_unchanged_infra_tables` of `tests/commands/k8s/test_k8s.py`, pass a `_StepFailures` to `_teardown_namespaces`, and let the double of `_run_cmd` return a `subprocess.CompletedProcess` with exit code 0.
  - Verification: `$ uv run pytest -n 4 tests/commands/k8s/test_k8s_devops_stack.py tests/commands/k8s/test_k8s.py tests/commands/k8s/test_k8s_logging_stack.py tests/commands/k8s/test_k8s_context.py && uv run ruff check --config pyproject.toml src/devops_cli/commands/k8s/stack_lifecycle.py`

## 3. Documents: regenerate the command reference

Kind: other.

- [ ] 3.1 Run `uv run devops docs generate` and commit each document that it changes. No help text changes, so it can change none.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Archive the change when every task is ticked: `uv run devops openspec archive 11301-report-failed-steps-of-stack-deploy`.
- Pending an agent: after the merge, run `uv run pytest -n 4 tests/commands/k8s/test_k8s_devops_stack.py tests/commands/k8s/test_k8s.py` on `origin/main` and post one comment on #11301 with the exit status and the test counts.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
