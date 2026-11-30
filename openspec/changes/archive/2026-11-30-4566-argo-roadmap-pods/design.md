# Design

## Decisions

- **The base names the template image field.** `k8s/devops/kustomization.yaml` holds `configurations: [kustomizeconfig.yaml]`, and the file names `images: [{path: spec/templates[]/container/image, kind: WorkflowTemplate}]`. kustomize merges this configuration into an overlay and into an `images` entry of the same file, so both forms of Argo CD set the digest. The built-in fields of the core workloads stay.
- **The digest check reads each template.** `check_each_workload_runs_the_digest_image_updater_sets_and_pulls_it_only_when_missing` in `tests/gate/k8s_checks/devops_runtime.py` reads the containers of each CronJob, Deployment and WorkflowTemplate with `pod_containers` of `tests/gate/k8s_render.py`. That helper is the former `_containers` of `tests/gate/k8s_checks/telemetry_resource.py`, so both checks read containers one way.
- **The no-op template keeps the measured unit.** `devops-cli-noop` runs `devops --version`, the unit that ADR 0008 measured with `devops-cli-version`. The command exits before any command runs, so the pod mounts no Secret, makes no GitHub request and exports no telemetry (`DEVOPS_CLI_TELEMETRY_ENABLED=false`). It sets `K8S_CONTEXT` and `POD_NAMESPACE`, as the telemetry check asks of each devops-cli container.
- **The pods mount no token.** The spec sets `automountServiceAccountToken: false`, and the executor writes the task results as `argo-executor`, the account of #5289. The pod account stays `devops-cli`, which has no token and no Role.
- **The template holds the item mutex.** `spec.synchronization.mutexes` holds `item-{{workflow.parameters.repo}}-{{workflow.parameters.item}}`, the lock of each job of an item (owner decision of 2026-11-13). The parameters `repo` and `item` have no default, so each submit names its item.
- **A suspend step holds the mutex.** The step `hold` is a `suspend` template with `duration: "{{workflow.parameters.hold}}"`, and `hold` defaults to `"0"`. It starts no pod. With a hold, a person can restart the controller while a second Workflow waits, and can compare the wait with a deadline.
- **The alert has an `absent()` branch.** `RagIngestBehind` is `time() - max by (repo) (...) > 360 or absent(...)`. `absent()` gives one series with no `repo` label, so the annotations use `{{ with $labels.repo }}` to name the repository or to say that the series is missing. `for: 0m` stays.
- **The promtool cases run in the existing test.** `test_promtool_accepts_every_alert_rule` runs `promtool test rules` on each file of `PROMTOOL_UNIT_TESTS`: `llm_gateway_tests.yaml` and the new `rag_ingest_tests.yaml`. The test already reads the product rules, so the count of `config_reads.toml` does not change.

## Rejected alternatives

- **Image Updater on the template.** Image Updater writes the `images` entry of the Application. It does not know the fields of a WorkflowTemplate.
- **A digest written in the template.** Renovate or a person must then change each template at each release, and the template leaves the release of Application `devops`.
- **The default account for the no-op pods.** The main container then mounts a token, and the executor loses its narrow account.
- **A `sleep` in the main container.** A shell command reads a parameter at run time. The `suspend` template of Argo holds the mutex with no pod and no shell.
- **`absent_over_time()` with a window.** The issue asks for the `absent()` branch, and the first branch already waits two schedule periods for a present series.
- **The removal of `devops-cli-version` here.** It conflicts with #7141, which owns the move of that template, and its follow-up in dan-petty/homelab owns the removal.
