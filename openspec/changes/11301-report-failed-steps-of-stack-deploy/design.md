# Design

## Context

See [proposal.md](proposal.md) for the ignored results. These facts shape the change. Each path without a file name is in `src/devops_cli/commands/k8s/stack_lifecycle.py`.

- `runtime._run_cmd` returns no error text when the call does not pass `capture=True`: `_run_child` opens pipes only then (`src/devops_cli/core/process.py:889-890`).
- The console reads a message as Rich markup unless the call passes `safe=True` (`src/devops_cli/output/console.py:353`). With the error text `refused: [/spec/ports] is not valid`, the present line of a failed install (`:900`) raises `MarkupError` and stops the deploy.
- `deploy_stack` and `teardown_stack` have a complexity of 10, the cap of [Quality limits](../../../CONTRIBUTING.md#quality-limits). One more `if` in them fails `ruff-check`.
- The process fake of the tests returns the error text also to a call that does not capture it (`tests/support/fakes/process.py:657-664`).

## Goals / Non-Goals

**Goals:**

- The output holds each failed step before the success line that the command passes over today, with its error text. This is also true when a later step stops the command.
- After such a step, the command prints no success line and exits 1.
- A second teardown exits 0 when the first one removed the releases and the objects of the stack. The cluster must still serve the kinds of the builds and of the post-Helm kustomizations. A chart kind of the product base can be absent.

**Non-Goals:**

- A step that stops the deploy today still stops it. These steps are a refused build, a refused product base, a refused kustomization and a failed Helm recovery. A failed delete of a post-Helm path (`:1295-1315`) still stops the teardown.
- A kind of a post-Helm manifest that the cluster does not serve stays a warning and no failed step, as the requirement "Post-Helm custom resource CRD verification" says.
- A call that runs past its time limit still stops the command.
- The steps after the success line of the deploy keep their behavior, because the stack is then up. These steps are the networking, the credentials, the restart of `roadmap-service` (`:985-988`) and the config writes.

## Decisions

### Print a failure when it occurs, and hold only that one occurred

`_StepFailures` is a dataclass with the field `failed: bool = False` and two methods:

- `record(step, result)` does nothing for exit code 0. For another exit code it sets `failed` and prints `Failed to <step>: <error>` with `print_error(..., prefix=False, safe=True)`. The error is the text of `stderr`, else of `stdout`, else `exit code <n>`.
- `exit_if_failed()` raises `typer.Exit(1)` when `failed` is true.

The failure is on the output before the next step starts. So a later step that stops the command removes no failure, and the code needs no `try`/`finally`.

`deploy_stack` and `teardown_stack` each make one `_StepFailures` and give it to their helpers as a required parameter:

| Helper | Step | Line on the output |
| --- | --- | --- |
| `_deploy_helm_repos` | `helm repo add` | `Failed to add Helm repository <name>: <error>` |
| `_apply_single_manifest`, both applies | manifest file, also a post-Helm one | `Failed to apply manifest <name>: <error>` |
| `_install_single_release` | Helm install | the present line, `Failed to install <release>: <error>` |
| `_delete_product_base` | product base | the present warning, `Could not delete the product base: <error>` |
| `_delete_build` | build of a path source | the present warning, `Could not delete the build of Application <name> (<path>): <error>` |
| `teardown_stack` | manifest path | `Failed to delete manifest <name>: <error>` |
| `_delete_rendered_configmaps` | rendered ConfigMap | `Failed to delete ConfigMap devops/<name>: <error>` |
| `teardown_stack` | Helm uninstall | `Failed to uninstall <release>: <error>` |
| `_teardown_namespaces` | namespace | `Failed to delete namespace <name>: <error>` |
| `_teardown_namespaces` | root kustomization | `Failed to delete the root kustomization: <error>` |

The three helpers with a present line keep it, add `safe=True` to it and set `failures.failed = True`. Each other call adds `capture=True` and gives its result to `record`. `_apply_manifest_files`, `_apply_post_helm_paths` and `_deploy_native_manifests` only pass the parameter on.

### The success line and the exit code go in helpers

The complexity cap leaves no room for an `if` in the two commands:

- `_report_deployed(stack, failures)` takes the lines `:2079-2081` of the deploy. It prints the `deployed` line only when no step failed. `deploy_stack` then runs the same steps as today and calls `failures.exit_if_failed()` last.
- `teardown_stack` calls `failures.exit_if_failed()` after `_teardown_namespaces` and before the `torn down` line.

### An absent release or chart kind of the product base is no failed step

The table of [proposal.md](proposal.md#feasibility) gives the exit codes behind these two rules. Without them, the teardown of a stack that is gone can never exit 0.

- `helm uninstall` of `teardown_stack` gets `--ignore-not-found`. The `helm uninstall` of a Helm recovery in the deploy does not change.
- `kubectl` exits 1 for a kind that the cluster does not serve. On a cluster without the chart, `deploy-stack --stack devops` skips the objects of a chart kind of the product base and exits 0 (`:1445-1466`). The requirement "The objects of a chart kind go after the Helm step" of `k8s-environment-root` says so. The teardown of that cluster skips the same objects, with the present message `MESSAGES.k8s.post_helm_delete_skipped`. The new helper `_served_documents(documents, kubectl_ctx, warning)` takes the check out of `_apply_product_base_after_helm`, and both commands use it.

### A failed read of the served kinds skips no object

`kubectl api-resources` exits 1 when one API group is down, also a group that the kind does not need. `_cluster_serves_kind` then answers `False` (`:1229-1230`). With the new skip of the teardown, the command would leave the CronWorkflows, print `torn down` and exit 0. Today it deletes them.

So `_cluster_serves_kind` reads the rows for each exit code. When no row has the kind, it returns `res.returncode != 0`. An unknown kind goes to `kubectl`, and the step handles a refusal as each other failure. The deploy and the post-Helm files use the same function, so the rule holds for each skip.

### The callers of the deploy stop after exit code 1

- `devops k8s bootstrap` calls `deploy_stack` and then `net.configure_urls` (`src/devops_cli/commands/k8s/bootstrap.py:71-72`). When `deploy_stack` exits 1 after a failed step, `bootstrap` exits 1 too and does not write the service URLs. It does so today after a refused build. The person corrects the step and runs `bootstrap` again.
- The onboarding of a Service repository runs `devops k8s deploy-stack` as a child and already raises an error for an exit code other than 0 (`src/devops_cli/github/onboard/service_rows.py:407-408`).

## Rejected alternatives

- **Collect the failures and print them at the end.** A step that stops the command loses them. In stack `chat`, a failed install of `mattermost-operator` leaves its CRD absent. Then `kubectl apply -k <tree>/mattermost` raises `CalledProcessError` before the end (`:1187-1190`, `check=True` by default).
- **Raise an exception in each helper.** `_apply_manifest_files` applies the manifests of a stack in one loop (`:812-813`), so the first exception stops the others.
- **Read the text `not found` in the error of `helm`.** The flag `--ignore-not-found` gives the same result from Helm itself.

## Risks / Trade-offs

- [A captured call shows no output while it runs, and the command drops the output of a successful call. This includes a warning of the API server, such as one for a deprecated API.] → The line before each step shows the progress. The Helm install and the build apply already work this way (`:897`, `:834`).
- [A build can hold a kind of an operator that is not on the cluster. `kubectl` then deletes the other objects of the build and exits 1. So the teardown exits 1, also the next time.] → The line names the build and the kind. `deploy-stack` stops at the same build on that cluster, so the stack was never deployed as a whole.
- [On a cluster without the chart, `kubectl` refuses the object while an unrelated API group is down. The command then exits 1, and a post-Helm file stops the teardown before the first uninstall. Today it skips the object.] → The error names the kind, and the next run skips the object when the group answers again.
