# Proposal

## Why

`devops k8s deploy-stack` and `devops k8s teardown-stack` ignore the exit code of several `kubectl` and `helm` calls. They then print a success line and exit 0, so a person or an agent can believe that the stack is up or gone when a step failed (#11301).

The exit codes are discarded in `src/devops_cli/commands/k8s/stack_lifecycle.py` at the manifest applies (`:786`, `:792`), the Helm install (`:897`), the rendered ConfigMap deletes (`:2135`), the stack kustomization and namespace deletes (`:2148`, `:2164`), the manifest delete (`:2274`) and the Helm uninstall (`:2288`). The success lines at `:2080` and `:2296` are unconditional.

## What Changes

- `devops k8s deploy-stack` collects each failed manifest apply and Helm release install with its step name and error text. It still runs the remaining steps, omits the `deployed` success line, prints each failure and exits 1 when any step failed.
- `devops k8s teardown-stack` collects each failed rendered ConfigMap delete, stack kustomization delete, namespace delete, manifest delete and Helm release uninstall with its step name and error text. It still runs the remaining steps, omits the `torn down` success line, prints each failure and exits 1 when any step failed.
- A `kubectl delete --ignore-not-found` call that exits 0 for an absent object is no failure.
- The listed calls capture their output so a failed step carries the error text of `kubectl` or `helm`.
- Tests in `tests/commands/k8s/test_k8s_devops_stack.py` cover a failed apply (rendered and unrendered), a failed Helm install, failed deletes of each listed kind, a failed Helm uninstall, continuation after a failed step, and a zero exit code from `--ignore-not-found`.
- The command output messages change for a consumer, so this change carries a delta of the `k8s-helm-deploy` capability.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `k8s-helm-deploy`: adds requirements for reporting failed deploy applies and Helm installs, failed teardown deletes and Helm uninstalls, continuation after a failed step, and a zero exit code from an `--ignore-not-found` delete as no failure.

## Impact

- Code: `src/devops_cli/commands/k8s/stack_lifecycle.py`.
- Tests: `tests/commands/k8s/test_k8s_devops_stack.py`.
- Documents: generated command reference, if `devops docs generate` rewrites a document.
- No new command, option, dependency or manifest.

The change fits one pull request.

## Feasibility

**Premise verdict:** holds

The premise was confirmed against the source at commit `8fcdf6b51` and with an offline probe that ran `_apply_single_manifest`, `_delete_rendered_configmaps`, `_teardown_namespaces` and `_install_single_release` through a `ProcessFake` that answered exit code 1. Each call returned normally: the manifest apply, ConfigMap delete and namespace delete discarded the result of `_run_cmd(..., check=False)` (`stack_lifecycle.py:786-792`, `:2135-2140`, `:2148-2167`), and the Helm install only printed its error and returned (`:897-900`). The teardown manifest delete and Helm uninstall also pass `check=False` and discard the result (`:2274-2278`, `:2288-2291`), and the success lines at `:2080` and `:2296` run without a condition on any failure.

The probe used only process doubles, as the issue states: no cluster was reached. The `--ignore-not-found` deletes already pass the flag (`:2137`, `:2149`, `:2165`, `:2275`), so a zero exit code remains the condition for no failure.

The issue also names the `_apply_build` and `_apply_product_base` paths as stopping on a failed apply (`:818-842`, `:1419-1442`). They are outside the table of ignored calls and keep their current behavior.

## Existing Tool Considered

The alternatives check of 2026-12-24 in the issue body records the verdict `none` and names no tool. The need is a bug fix in existing devops-cli code that already calls `kubectl` and `helm`; no open library covers collecting the exit codes of these calls. Building the fix edits `src/devops_cli/commands/k8s/stack_lifecycle.py` and `tests/commands/k8s/test_k8s_devops_stack.py`; the cost is about 100 changed lines, roughly 1 to 2 hours and a few thousand tokens to build, keep and fix, with no new dependency. No internal code is deleted; the ignored calls and the inline Helm error branch are replaced in `stack_lifecycle.py`.
