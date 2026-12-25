# Proposal

## Why

`devops k8s deploy-stack` and `devops k8s teardown-stack` ignore the exit code of several `kubectl` and `helm` calls. They then print a success line and exit 0. So a person or an agent believes that the stack is up or gone after a step failed (#11301).

## What Changes

- `devops k8s deploy-stack` prints each failed `helm repo add`, each failed apply of a manifest file and each failed Helm install when it occurs, with the error text. It goes on with the next step, prints no `deployed` line and exits 1 at the end.
- `devops k8s teardown-stack` does the same for each failed `helm uninstall` and each failed delete. It prints no `torn down` line. The deletes are those of the product base, the builds, the manifest paths, the rendered ConfigMaps, the namespaces and the root kustomization.
- An absent release, an absent chart kind of the product base and a Namespace that the API server never deletes are no failed step.
- The line of such a failure is `Failed to <step>: <error>`, with the error as `kubectl` or `helm` wrote it, also with brackets. Two warnings of the teardown that start with `Could not delete` get this form.
- A step that stops the deploy or the teardown today still stops it, with its present message.
- The messages and the exit codes of two commands change, so the change carries a spec delta.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `k8s-helm-deploy`: three ADDED requirements. They cover the failed steps of the deploy, the failed steps of the teardown, and what is no failed step of the teardown.
- `k8s-environment-root`: one MODIFIED requirement. The teardown of the product base skips a chart kind that the cluster does not serve, as the deploy does.

## Impact

- Code: `src/devops_cli/commands/k8s/stack_lifecycle.py`.
- Tests: `tests/commands/k8s/test_k8s_devops_stack.py` and `tests/commands/k8s/test_k8s.py`.
- Callers: `devops k8s bootstrap` and the onboarding of a Service repository stop after a failed step of the deploy ([design](design.md#the-callers-of-the-deploy-stop-after-exit-code-1)).
- No new command, option, dependency or manifest.

The change fits one pull request.

## Feasibility

**Premise verdict:** holds

The source at `ba8cf6c44` (release 0.423.5) holds each ignored result that the issue names, all in `src/devops_cli/commands/k8s/stack_lifecycle.py`:

- The manifest applies pass `check=False` and drop the result (`:786`, `:792`). So does `helm repo add` (`:763`), which the issue does not name.
- The deletes of the ConfigMaps (`:2135`), of the root kustomization (`:2148`), of the namespaces (`:2164`) and of the manifests (`:2274`) do the same. So do the uninstalls (`:2288`).
- `_install_single_release` prints the error of a failed install (`:900`), and the deploy goes on to its success line (`:2080`).
- `_delete_build` (`:861`) and `_delete_product_base` (`:1485`) print a warning, and the teardown goes on to its success line (`:2296`).

`grep -c 'check=False'` counts 23 calls in that file. The 11 calls of the list above lose a failure, and the change corrects each one. Of the other 12, 8 already stop the command, and 3 run after the success line of the deploy. The last one is the read of the served kinds (`:1228`), which the [design](design.md#an-absent-release-or-chart-kind-of-the-product-base-is-no-failed-step) covers.

An offline run of the new tests of [tasks.md](tasks.md) on that commit showed the defect: 15 of the 17 cases failed. The other 2 cases pass before and after the change. They guard a line that the deploy prints today and a delete that the teardown does today.

Local stub servers gave these exit codes, with `helm` v4.3.3 and `kubectl` v1.37.4:

| Command | Exit code |
| --- | --- |
| `helm uninstall loki` of an absent release | 1, `release: not found` |
| `helm uninstall loki --ignore-not-found` of an absent release | 0 |
| `helm uninstall loki` while the API server answers 403 for the Secrets | 1, `failed to query with labels: secrets is forbidden` |
| `helm uninstall loki --ignore-not-found` in that state | 0, and the release stays |
| `kubectl delete -f - --ignore-not-found` of an absent object | 0 |
| `kubectl delete -f - --ignore-not-found` of a kind that the cluster does not serve | 1, `no matches for kind` |
| `kubectl delete -k <tree> --ignore-not-found` of the Namespaces `default`, `kube-system` and `kube-public` | 1, `this namespace may not be deleted` for each one |
| `kubectl api-resources --api-group=argoproj.io` while `metrics.k8s.io` answers 503 | 1, and it prints the row of each `argoproj.io` kind |
| `kubectl delete -f - --ignore-not-found` of a CronWorkflow in that state | 0, and the object is deleted |
| `kubectl api-resources --api-group=argoproj.io` in that state, on a cluster without that group | 1, and it prints no row |
| `helm repo add qdrant <url>` when the name has the same URL | 0 |
| `helm repo add qdrant <url>` when the name has another URL | 1, `repository name (qdrant) already exists`; `helm repo update` then exits 0 |

Helm 3.17.0, the oldest version that `deploy-stack` accepts, ignores the same errors with the flag (`pkg/action/uninstall.go:76-80` of that tag).

## Existing Tool Considered

The alternatives check of the issue gives the verdict `none`. The change corrects code that already calls `kubectl` and `helm`, and no tool covers the exit codes of these calls. The change needs about 150 lines of code and 310 lines of tests. The cost is about 10,000 tokens to write, keep and fix it, and less than 1 hour with the checks. It deletes no module and no function.
