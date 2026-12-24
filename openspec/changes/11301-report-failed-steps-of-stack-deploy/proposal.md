# Proposal

## Why

`devops k8s deploy-stack` and `devops k8s teardown-stack` ignore the exit code of several `kubectl` and `helm` calls. They then print a success line and exit 0. So a person or an agent believes that the stack is up or gone after a step failed (#11301).

## What Changes

- `devops k8s deploy-stack` prints each failed apply of a manifest file and each failed Helm install when it occurs, with the error text. It goes on with the next step, prints no `deployed` line and exits 1 at the end.
- `devops k8s teardown-stack` does the same for each failed `helm uninstall` and for each failed delete. It prints no `torn down` line and exits 1. The deletes are those of the product base, the builds, the manifest paths, the rendered ConfigMaps, the namespaces and the root kustomization.
- The teardown gives `--ignore-not-found` to `helm uninstall`. It skips an object of a chart kind that the cluster does not serve. So the teardown of a stack that is gone still exits 0.
- An error text with brackets, such as `[/spec/ports]`, prints as `kubectl` and `helm` wrote it.
- A step that stops the deploy or the teardown today still stops it: no present requirement changes.
- The messages and the exit codes of two commands change, so the change carries a spec delta.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `k8s-helm-deploy`: three ADDED requirements. They cover the failed steps of the deploy, the failed steps of the teardown, and an absent target of the teardown.

## Impact

- Code: `src/devops_cli/commands/k8s/stack_lifecycle.py`.
- Tests: `tests/commands/k8s/test_k8s_devops_stack.py` and `tests/commands/k8s/test_k8s.py`.
- Callers: `devops k8s bootstrap` and the onboarding of a Service repository stop after a failed step of the deploy ([design](design.md#the-callers-of-the-deploy-stop-after-exit-code-1)).
- No new command, option, dependency or manifest.

The change fits one pull request.

## Feasibility

**Premise verdict:** holds

The source at `ba8cf6c44` (release 0.423.5) holds each ignored result that the issue names, all in `src/devops_cli/commands/k8s/stack_lifecycle.py`:

- The manifest applies pass `check=False` and drop the result (`:786`, `:792`).
- The deletes of the ConfigMaps (`:2135`), of the root kustomization (`:2148`), of the namespaces (`:2164`) and of the manifests (`:2274`) do the same. So do the uninstalls (`:2288`).
- `_install_single_release` prints the error of a failed install (`:900`), and the deploy goes on to its success line (`:2080`).
- `_delete_build` (`:861`) and `_delete_product_base` (`:1485`) print a warning, and the teardown goes on to its success line (`:2296`).

An offline run of the new tests of [tasks.md](tasks.md) on that commit showed the defect: 12 of the 13 cases failed. The last case, `test_a_step_that_stops_the_deploy_keeps_the_failures_before_it_on_the_output`, passes before and after the change. It guards a line that the deploy prints today.

A local stub of the API server gave the exit codes for absent objects, with `helm` v4.3.3 and `kubectl` v1.37.4:

| Command | Exit code |
| --- | --- |
| `helm uninstall loki` of an absent release | 1, `release: not found` |
| `helm uninstall loki --ignore-not-found` of an absent release | 0 |
| `kubectl delete -f - --ignore-not-found` of an absent object | 0 |
| `kubectl delete -f - --ignore-not-found` of a kind that the cluster does not serve | 1, `no matches for kind` |

Helm 3.17.0, the oldest version that `deploy-stack` accepts, has the flag too (`cmd/helm/uninstall.go:77` of that tag).

## Existing Tool Considered

The alternatives check of the issue gives the verdict `none`. The change corrects code that already calls `kubectl` and `helm`, and no tool covers the exit codes of these calls. The change needs about 120 lines of code and 250 lines of tests. The cost is about 10,000 tokens to write, keep and fix it, and less than 1 hour with the checks. It deletes no module and no function.
