# Tasks

## 1. Behavior: deploy-stack names a failed step and exits 1

Kind: behavior. Changes: `src/devops_cli/commands/k8s/stack_lifecycle.py`, `tests/commands/k8s/test_k8s_devops_stack.py`, `tests/commands/k8s/test_k8s.py`.

- [x] 1.1 Add the four tests below to `tests/commands/k8s/test_k8s_devops_stack.py`. They use the fixtures `cluster`, `process_fake` and `env_tree` and the options `--no-push-secrets --no-wait`. They use `answer_helm_version` and `answer_no_pending_releases` of `tests/support/k8s_commands.py`. A callable answer gives the error text only when `call.capture_output` is true, because the process fake also gives it to a call that does not capture it (`tests/support/fakes/process.py:657-664`).
  - `test_deploy_stack_names_a_failed_manifest_apply_and_goes_on`, stack `llm`, parametrized over the scenarios "A manifest file is refused" and "A rendered manifest file is refused". The output holds `Failed to apply manifest` one time only.
  - `test_deploy_stack_names_a_failed_helm_repository_and_goes_on`, stack `llm`: the scenario "The name of a Helm repository has another URL".
  - `test_deploy_stack_names_a_failed_helm_install_and_goes_on`, stack `llm`: the scenario "A Helm install fails". The output holds no `open-webui installed`. The double matches each `helm upgrade` call that holds `open-webui`, because flags come before the release name.
  - `test_a_step_that_stops_the_deploy_keeps_the_failures_before_it_on_the_output`, stack `chat`: the scenario "A later step stops the deploy".
  - Verification: `$ uv run pytest -n 4 tests/commands/k8s/test_k8s_devops_stack.py::test_deploy_stack_names_a_failed_manifest_apply_and_goes_on tests/commands/k8s/test_k8s_devops_stack.py::test_deploy_stack_names_a_failed_helm_repository_and_goes_on tests/commands/k8s/test_k8s_devops_stack.py::test_deploy_stack_names_a_failed_helm_install_and_goes_on tests/commands/k8s/test_k8s_devops_stack.py::test_a_step_that_stops_the_deploy_keeps_the_failures_before_it_on_the_output` (`test_a_step_that_stops_the_deploy_keeps_the_failures_before_it_on_the_output` passes before and after task 1.2; the others fail before it)
- [x] 1.2 In `src/devops_cli/commands/k8s/stack_lifecycle.py`, add `_StepFailures` and `_report_deployed` as [design.md](design.md#decisions) gives them. Give the required parameter `failures` to `_deploy_helm_repos`, `_apply_single_manifest`, `_apply_manifest_files`, `_apply_post_helm_paths`, `_deploy_native_manifests` and `_install_single_release`. Add `capture=True` to the `helm repo add` calls and to the two applies of `_apply_single_manifest`. Record the result of each of these calls and of the Helm install, whose present error line goes away. In `deploy_stack`, make the `_StepFailures` before step 4, replace the lines of the success message with `_report_deployed`, and call `failures.exit_if_failed()` after `_apply_stack_config_writes`. Pass a `_StepFailures` in the two tests that call a changed helper: `test_apply_single_manifest_renders_domain_template` and `test_llm_stack_applies_gateway_servicemonitor_after_helm_and_deletes_before_uninstall`.
  - Verification: `$ uv run pytest -n 4 tests/commands/k8s/test_k8s_devops_stack.py tests/commands/k8s/test_k8s.py && uv run ruff check --config pyproject.toml src/devops_cli/commands/k8s/stack_lifecycle.py`

## 2. Behavior: teardown-stack names a failed step and exits 1

Kind: behavior. Changes: the files of group 1.

- [x] 2.1 Add the five tests below to the same file, with the fixtures and the callable answer of task 1.1. `kubectl kustomize` answers with the helper `_kustomize` of the file where a test needs the objects of a folder.
  - `test_teardown_stack_names_a_failed_step_and_goes_on`: the first five scenarios of the second requirement of the [spec delta](specs/k8s-helm-deploy/spec.md). The uninstall has three cases: an error text, no text and a refused read of the release. The root kustomization has two cases: the render and the delete. Each case has one `Failed to` line only.
  - `test_teardown_stack_exits_one_after_a_failed_delete_of_a_build`, stack `devops`: the scenario "The deletes of a build and of the product base are refused". `kubectl kustomize` answers with `_CONFIGMAP_TEMPLATE` for both builds.
  - `test_teardown_stack_of_a_stack_that_is_gone_exits_zero`, stack `logging`: the scenario "The stack is gone". The test also asserts that the uninstall does not hold `--ignore-not-found`.
  - `test_teardown_stack_all_leaves_the_namespaces_that_the_api_server_keeps`, stack `all`: the scenario "The root kustomization holds Namespaces that always stay". The root kustomization names one file for each of the four Namespaces.
  - `test_teardown_stack_deletes_only_the_chart_kinds_that_the_cluster_serves`, stack `devops`, parametrized over the last two scenarios of the [k8s-environment-root delta](specs/k8s-environment-root/spec.md), with the helper `_product_base` of the file.
  - Verification: `$ uv run pytest -n 4 tests/commands/k8s/test_k8s_devops_stack.py::test_teardown_stack_names_a_failed_step_and_goes_on tests/commands/k8s/test_k8s_devops_stack.py::test_teardown_stack_exits_one_after_a_failed_delete_of_a_build tests/commands/k8s/test_k8s_devops_stack.py::test_teardown_stack_of_a_stack_that_is_gone_exits_zero tests/commands/k8s/test_k8s_devops_stack.py::test_teardown_stack_all_leaves_the_namespaces_that_the_api_server_keeps tests/commands/k8s/test_k8s_devops_stack.py::test_teardown_stack_deletes_only_the_chart_kinds_that_the_cluster_serves` (the case "Another API group is down" passes before and after task 2.2; the others fail before it)
- [x] 2.2 In `src/devops_cli/commands/k8s/stack_lifecycle.py`, make a `_StepFailures` in `teardown_stack` before step 1. Give the required parameter `failures` to `_delete_product_base`, `_delete_build`, `_delete_rendered_configmaps` and `_teardown_namespaces`. Record the result of each of their calls and of the two calls of `teardown_stack`, with `capture=True`, as the table of [design.md](design.md#print-a-failure-when-it-occurs-and-hold-only-that-one-occurred) gives them. The two present warnings go away. Record a failed `helm uninstall` of `teardown_stack`, except an error that ends with `release: not found`. Move the check of `_apply_product_base_after_helm` into `_served_documents`, and give its result for `product_base.after_helm` to `_delete_product_base`. Delete the lines of `_cluster_serves_kind` that answer `False` for an exit code other than 0. Replace the `kubectl delete -k` of `_teardown_namespaces` with `_delete_root_kustomization`, as [design.md](design.md#the-delete-of-the-root-kustomization-leaves-out-three-namespaces) gives it. Call `failures.exit_if_failed()` before the `torn down` line. Change three tests of `tests/commands/k8s/test_k8s.py`:
  - `test_trivy_operator_helm_repo_release_and_unchanged_infra_tables` passes a `_StepFailures` to `_teardown_namespaces`, and its double of `_run_cmd` returns a `subprocess.CompletedProcess` with exit code 0.
  - `test_teardown_stack_removes_the_monitoring_perimeter_with_its_namespace` loses the case `all`, which names `kubectl delete -k`. The new test of stack `all` covers it.
  - `test_each_kustomization_call_of_a_stack_runs_with_a_private_tmpdir` loses the pair `("delete", "k8s")`. `test_a_kustomize_build_runs_with_a_private_tmpdir` of `tests/k8s/test_k8s_template.py` covers the render.
  - Verification: `$ uv run pytest -n 4 tests/commands/k8s/test_k8s_devops_stack.py tests/commands/k8s/test_k8s.py tests/commands/k8s/test_k8s_logging_stack.py tests/commands/k8s/test_k8s_context.py && uv run ruff check --config pyproject.toml src/devops_cli/commands/k8s/stack_lifecycle.py`

## 3. Documents: regenerate the command reference

Kind: other.

- [x] 3.1 Run `uv run devops docs generate` and commit each document that it changes. No help text changes, so it can change none.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Archive the change when every task is ticked: `uv run devops openspec archive 11301-report-failed-steps-of-stack-deploy`.
- Pending an agent: after the merge, run `uv run pytest -n 4 tests/commands/k8s/test_k8s_devops_stack.py tests/commands/k8s/test_k8s.py` on `origin/main` and post one comment on #11301 with the exit status and the test counts.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
