# Design

## Context

See `proposal.md` for the motivation. The source at commit `8fcdf6b51` has these ignored results:

- `_apply_single_manifest` passes `check=False` to `kubectl apply` for a rendered manifest (`stack_lifecycle.py:786-790`) and a manifest file (`:792`) and discards the result.
- `_install_single_release` prints the error of `helm upgrade --install` (`:897-900`) and returns, so `deploy_stack` continues to its success line (`:2063-2072`, `:2080`).
- `_delete_rendered_configmaps` discards the result of each ConfigMap delete (`:2131-2140`).
- `_teardown_namespaces` discards the result of the stack kustomization delete (`:2148-2152`) and each namespace delete (`:2164-2167`).
- The teardown manifest loop (`:2268-2278`) and Helm uninstall loop (`:2286-2291`) discard their results, and the success line at `:2296` runs unconditionally.

`runtime._run_cmd` defaults to `check=True`, and the listed calls pass `check=False`. With the default `capture=False`, `DefaultProcessRunner.run` calls `_run_child` without pipes (`src/devops_cli/core/process.py:889-890`) and returns `stdout` and `stderr` as `None` (`:914`). A failed call cannot carry its error text unless it sets `capture=True`, as `_install_single_release` and `_apply_build` already do (`stack_lifecycle.py:834`, `:897`).

The build apply (`_apply_build`, `:818-842`), product-base apply (`_apply_product_base`, `:1419-1442`), kustomization apply (`_apply_kustomizations`, `:1184-1190`, which keeps the default `check=True`), product-base delete (`_delete_product_base`, `:1469-1485`) and post-Helm path delete (`_delete_post_helm_paths`, `:1295-1315`, `check=True`) are outside the issue table and keep their current behavior.

## Goals / Non-Goals

**Goals:**

- Collect every failed call of the eight rows of the issue table with a step name and the error text of `kubectl` or `helm`.
- Continue with the remaining deploy and teardown steps after one of those calls fails.
- Print each failed step, omit the success line, and exit 1 when the collector is not empty.
- Treat exit code 0 of a `kubectl delete --ignore-not-found` call as no failure.

**Non-Goals:**

- No change to the fail-fast build apply, product-base apply or delete, kustomization apply, post-Helm path delete, Helm repository add or update, Secret push, or post-deploy networking and credentials behavior.
- No new command, option, exit-code value other than 1, dependency, or manifest.
- No change to the success messages of individual Helm releases or ConfigMaps.

## Decisions

### Pass one explicit failure collector through the helpers

Add a small `_StepFailures` class in `stack_lifecycle.py`. Its `record(step, result)` method returns when `result.returncode == 0`; on a non-zero code it appends one message with `(result.stderr or result.stdout or "").strip()`, or `exit code <code>` when both streams are empty. The message has the form `Failed to <step>: <error>`. The class holds no I/O, so every helper records a failure and continues.

Pass the collector as a required parameter to `_apply_single_manifest`, `_apply_manifest_files`, `_deploy_native_manifests`, `_apply_post_helm_paths`, `_install_single_release`, `_delete_rendered_configmaps` and `_teardown_namespaces`. Record failures at these call sites with these step names:

| Call | Step name |
| --- | --- |
| Manifest apply through `kubectl apply -f -` or `kubectl apply -f <path>` | `apply manifest <name>` |
| Helm install through `helm upgrade --install` | `install <release>` |
| Rendered ConfigMap delete | `delete ConfigMap devops/<name>` |
| Stack kustomization delete with `-k <root>` | `delete stack kustomization <root>` |
| Namespace delete | `delete namespace <namespace>` |
| Teardown manifest delete | `delete manifest <name>` |
| Helm uninstall | `uninstall <release>` |

`_install_single_release` records a failed install with `failures.record` and keeps `print_success(f"{release['name']} installed")` only when `result.returncode == 0`, so a failed release prints no success message. `_apply_post_helm_paths` passes its collector to `_apply_manifest_files` for a file path and keeps `_apply_kustomizations` unchanged for a directory. `deploy_stack` creates one collector before the kustomize base and passes it through steps 4 to 9b. `teardown_stack` creates one collector before step 1 and passes it to the manifest loop, the rendered ConfigMap delete, the Helm uninstall loop and `_teardown_namespaces`.

A top-level `_report_step_failures(failures)` prints each message with `print_error(message, prefix=False)` and raises `typer.Exit(1)` when the collector is not empty. When it is empty it does nothing.

`deploy_stack` keeps the current order: if the collector is empty it prints the `deployed` success line and blank lines at `:2079-2081`; it then runs the existing networking, credential and config-write steps, and calls `_report_step_failures(failures)` at the end. A failed step therefore stops none of the other steps, and the command ends with exit 1 and no success line. `teardown_stack` calls `_report_step_failures(failures)` after `_teardown_namespaces` and prints the `torn down` success line only when that call returns.

### Capture the output of the listed calls

Add `capture=True` to the listed `runtime._run_cmd` calls: the two `kubectl apply` calls in `_apply_single_manifest`, both deletes in `_delete_rendered_configmaps`, the `-k` and namespace deletes in `_teardown_namespaces`, the teardown manifest delete and the Helm uninstall. The Helm install already captures its output (`:897`). This is necessary because `DefaultProcessRunner` returns no streams with `capture=False` (`core/process.py:889-890`, `:914`). The `print_info` line before each step still shows progress, and a failure prints the captured error.

### Choose one collector over exceptions or per-helper printing

Rejected: raise an exception from each helper and catch it at the top level. `_apply_manifest_files` loops over several manifests in one call (`stack_lifecycle.py:812-815`), so the first exception would stop the remaining manifests and the caller could record only one failed file. The issue requires continuation after a failed apply.

Rejected: let each helper print its own error and return a boolean. `_install_single_release` already prints its error (`:898-900`), but the top level then knows only that a step failed, not the full list required by the issue. The collector gives the top level the step names and errors for one report and one exit decision.

Rejected: use `check=True` and let the CLI error wrapper report the first failure. `_run_cmd` raises on the first non-zero exit when `check=True` (`core/process.py:1587-1590`), which stops the remaining manifests, deletes and uninstalls.

Rejected: detect an absent object by reading the text of `kubectl` output. The deletes already pass `--ignore-not-found` (`stack_lifecycle.py:2137`, `:2149`, `:2165`, `:2275`); `kubectl` exits 0 for an absent object with that flag. Exit code 0 is the rule, and text matching is unnecessary.

## Risks / Trade-offs

- [Capturing output hides live `kubectl` and `helm` progress for the listed calls.] → Each step already prints its own `print_info` line before the call, and `_install_single_release` already captures its Helm output (`stack_lifecycle.py:895-897`). A failure shows the captured error in the report.
- [Existing tests that call the helpers directly need the new parameter.] → Update `test_apply_single_manifest_renders_domain_template` in `tests/commands/k8s/test_k8s_devops_stack.py` and the direct calls to `_apply_post_helm_paths` and `_teardown_namespaces` in `tests/commands/k8s/test_k8s.py`; the monkeypatched `_run_cmd` in the trivy table test must return a `CompletedProcess` with exit code 0.
- [A failed deploy still runs the post-deploy networking, credential and config-write steps, as it does today.] → This keeps the acceptance rule that one failed step does not stop the other steps. The command omits the `deployed` success line and exits 1, so the outcome is still failure.
- [A failure with no `stderr` or `stdout` text.] → The collector records `exit code <code>`, so the failed step is still named.

## Open Questions

None.
