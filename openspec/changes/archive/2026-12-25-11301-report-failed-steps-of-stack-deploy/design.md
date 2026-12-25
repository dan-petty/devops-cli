# Design

## Context

See [proposal.md](proposal.md) for the ignored results. These facts shape the change. Each path without a file name is in `src/devops_cli/commands/k8s/stack_lifecycle.py`.

- `runtime._run_cmd` returns no error text when the call does not pass `capture=True`: `_run_child` opens pipes only then (`src/devops_cli/core/process.py:889-890`).
- The console reads a message as Rich markup unless the call passes `safe=True` (`src/devops_cli/output/console.py:353`). With the error text `refused: [/spec/ports] is not valid`, the present line of a failed install (`:900`) raises `MarkupError` and stops the deploy.
- `deploy_stack` and `teardown_stack` have a complexity of 10, the cap of [Quality limits](../../../CONTRIBUTING.md#quality-limits). One more `if` in them fails `ruff-check`.

## Goals / Non-Goals

**Goals:**

- The output holds each failed step that the command ignores today, with its error text. This is also true when a later step stops the command.
- After such a step, the command prints no success line and exits 1.
- A second teardown exits 0 when the first one removed the releases and the objects of the stack. The kinds of a post-Helm file and the chart kinds of the product base can be absent, because the command checks them first. The cluster must still serve each other kind that the teardown deletes.

**Non-Goals:**

- A step that stops the deploy today still stops it, with its present error line. These steps are a refused build, a refused product base, a refused kustomization and a failed Helm recovery. A failed delete of a post-Helm path (`:1295-1315`) still stops the teardown.
- A post-Helm manifest of a kind that the cluster does not serve stays a warning. The requirement "Post-Helm custom resource CRD verification" says so.
- A call that runs past its time limit still stops the command.
- The steps after the success line of the deploy keep their behavior, because the stack is then up. They are the networking, the credentials, the restart of `roadmap-service` (`:985-988`) and the config writes.

## Decisions

### Print a failure when it occurs, and hold only that one occurred

`_StepFailures` is a dataclass with the field `failed: bool = False` and three methods:

- `add(step, error)` sets `failed` and prints `Failed to <step>: <error>` with `print_error(..., prefix=False, safe=True)`.
- `record(step, result)` does nothing for exit code 0. For another exit code it calls `add` with the text of `stderr`, else of `stdout`, else `exit code <n>`.
- `exit_if_failed()` raises `typer.Exit(1)` when `failed` is true.

The failure is on the output before the next step starts. So a later step that stops the command removes no failure, and the code needs no `try`/`finally`.

`deploy_stack` and `teardown_stack` each make one `_StepFailures` and give it to their helpers as a required parameter. Each call below passes `capture=True` and gives its result to `record`:

| Helper | Step |
| --- | --- |
| `_deploy_helm_repos` | `add Helm repository <name>` |
| `_apply_single_manifest`, both applies, also for a post-Helm file | `apply manifest <name>` |
| `_install_single_release` | `install <release>`, which gives the present line |
| `_delete_product_base` | `delete the product base` |
| `_delete_build` | `delete the build of Application <name> (<path>)` |
| `teardown_stack` | `delete manifest <name>` |
| `_delete_rendered_configmaps` | `delete ConfigMap devops/<name>` |
| `teardown_stack` | `uninstall <release>` |
| `_teardown_namespaces` | `delete namespace <name>` |
| `_delete_root_kustomization`, a new helper | `delete the root kustomization` |

So `add` writes each line, also in place of the present error line of `_install_single_release` and the present warnings of `_delete_product_base` and `_delete_build`. `_apply_manifest_files`, `_apply_post_helm_paths` and `_deploy_native_manifests` only pass the parameter on.

### The success line and the exit code go in helpers

The complexity cap leaves no room for an `if` in the two commands:

- `_report_deployed(stack, failures)` takes the lines `:2079-2081` of the deploy. It prints the `deployed` line only when no step failed. `deploy_stack` then runs the same steps as today and calls `failures.exit_if_failed()` last.
- `teardown_stack` calls `failures.exit_if_failed()` after `_teardown_namespaces` and before the `torn down` line.

### An absent release or chart kind of the product base is no failed step

The table of [proposal.md](proposal.md#feasibility) gives the exit codes behind these rules. Without the first two, the teardown of a stack that is gone can never exit 0.

- `helm uninstall` of `teardown_stack` gets no `--ignore-not-found`. With that flag, Helm ends with status 0 after each failed read of the release, also after a refused one (`pkg/action/uninstall.go:76-80` of v3.17.0). The teardown takes an error that ends with `release: not found` as done, and records each other one. The `helm uninstall` of a Helm recovery in the deploy does not change.
- On a cluster without the chart, `deploy-stack --stack devops` skips the objects of a chart kind of the product base and exits 0 (`:1445-1466`). The teardown skips the same objects, with the present message `MESSAGES.k8s.post_helm_delete_skipped`. The new helper `_served_documents(documents, kubectl_ctx, warning)` takes the check out of `_apply_product_base_after_helm`, and both commands use it.
- `_cluster_serves_kind` reads the rows of `kubectl api-resources` for each exit code, so the change deletes the lines `:1229-1230`. `kubectl` prints the row of a served kind also when another API group is down, and then exits 1. With those lines, the new skip would leave the CronWorkflows on the cluster and exit 0. A read with no row still answers `False`, and both commands then print their warning. Such a read exits 1 when it fails, but also when the kind is absent and another API group is down. So the exit code does not separate the two states.

### The delete of the root kustomization leaves out three Namespaces

The API server refuses each delete of the Namespaces `default`, `kube-system` and `kube-public`. The source is `admission.go:57,78-80` of the plugin NamespaceLifecycle, Kubernetes v1.34.0. The root kustomization of a tree can hold them, and `kubectl delete -k` then exits 1 each time.

`_delete_root_kustomization` replaces that call (`:2148-2152`):

- It renders the folder with `build_manifest_path`, which also renders the product base. The render gets a private `TMPDIR` (`src/devops_cli/k8s/template.py:127`).
- It leaves out the Namespaces of the new module constant `_KEPT_NAMESPACES`. It gives the other objects to `kubectl delete -f - --ignore-not-found` with `_documents` and `_yaml_stream`, in the order of the render.
- A failed render raises `KubernetesContextError`. The helper gives its text to `failures.add` and starts no delete.

### The callers of the deploy stop after exit code 1

- `devops k8s bootstrap` calls `deploy_stack` and then `net.configure_urls` (`src/devops_cli/commands/k8s/bootstrap.py:71-72`). After a failed step, `bootstrap` also exits 1 and writes no service URL, as today after a refused build.
- The onboarding of a Service repository runs `devops k8s deploy-stack` as a child. It already raises an error for an exit code other than 0 (`src/devops_cli/github/onboard/service_rows.py:407-408`).

## Rejected alternatives

- **Collect the failures and print them at the end.** A step that stops the command loses them. In stack `chat`, a failed install of `mattermost-operator` leaves its CRD absent. Then `kubectl apply -k <tree>/mattermost` raises `CalledProcessError` before the end (`:1187-1190`, `check=True` by default).
- **Raise an exception in each helper.** `_apply_manifest_files` applies the manifests of a stack in one loop (`:812-813`), so the first exception stops the others.
- **Give `--ignore-not-found` to `helm uninstall`.** Helm then hides a refused read of the release: the release stays, and the command prints `torn down`.
- **Read `may not be deleted` in the error text of the root kustomization.** One error text of `kubectl delete -k` can also hold the refusal of another object, which must stay a failed step.

## Risks / Trade-offs

- [A captured call shows no output while it runs, and the command drops the output of a successful call, also a warning of the API server.] → The line before each step shows the progress. The Helm install and the build apply already work this way (`:897`, `:834`).
- [A build, the root kustomization or the product base can hold a kind of an operator that is not on the cluster. `k8s/devops` holds one `HTTPRoute` and one `AgentgatewayPolicy`, and `PRODUCT_BASE_POST_HELM_KINDS` holds neither kind. `kubectl` then deletes the other objects and exits 1. So the teardown exits 1, also the next time.] → The error names the kind. `deploy-stack` stops at the same objects on that cluster (`:834-842`, `:1438-1442`, `:2021`), so the stack was never up as a whole.
- [When only the read of a chart kind fails, the teardown leaves the objects of that kind on the cluster and can exit 0.] → The warning names the kind, and the next teardown deletes the objects. The post-Helm files have the same skip today. When the API server stays down, the later `kubectl` steps fail and are reported. To start the delete after a read with no row is no better: for a stack that is gone, it exits 1 while another API group is down.
