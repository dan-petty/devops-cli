# Design

## Context

Issue #10284 is the warning alert `KubePodNotReady` on pod `devops/devops-cli-stage-devops-cli-10049-20070408d5-stage-3121719578`, active for 18 minutes. Guideline T5 (`docs/guidelines/kubernetes.md:33`) sets the target that no pod stays `Pending` for more than 15 minutes, and the kubernetes-mixin rule `KubePodNotReady` fires after 15 minutes in `Pending`, `Unknown` or `Failed` (`docs/guidelines/kubernetes.md:165`). The alert is correct; the stage WorkflowTemplate is the cause.

`k8s/devops/workflowtemplate-stage.yaml` has one `container` template `stage` with `initContainers` `prepare` and `agent` and an unnamed `container` (Argo names it `main`) running `--phase publish`. Kubernetes keeps a pod `Pending` while any init container runs (Kubernetes docs, Init Containers), so a healthy stage pod stays `Pending` for the whole `prepare` and `agent` time. The stage unit runs as an Argo Workflow of `WorkflowTemplate` `roadmap-stage` (`docs/CLUSTER.md:104`), and Application `devops` reads `k8s/devops` from this repository (`k8s/README.md:642-644`).

`k8s/devops` holds 20 `WorkflowTemplate` objects. `roadmap-service-jobs` matches the 10 whose name starts with `roadmap-` (`k8s/devops/roadmap-service/admissionpolicy.yaml:55-62`):

| WorkflowTemplate | Container shapes | `agent` container |
| :--- | :--- | :--- |
| `roadmap-alternatives` | `container`, `initContainers` | `initContainers` |
| `roadmap-brain` | `container` | none |
| `roadmap-docs` | `container` | none |
| `roadmap-funnel` | `container` | none |
| `roadmap-implement` | `container` | none |
| `roadmap-intake` | `container` | none |
| `roadmap-resolve` | `container`, `initContainers` | `initContainers` |
| `roadmap-split` | `container` | none |
| `roadmap-usage-errors` | `container` | none |
| `roadmap-stage` | `container`, `initContainers` | `initContainers` |

None has a step template named `agent`. After this change `roadmap-stage` has the shape `containerSet` only, with its `agent` container in `containerSet.containers`; the other 9 keep their shapes. The admission policy `roadmap-service-jobs` has a WorkflowTemplate validation for the `agent` GitHub credential (`admissionpolicy.yaml:111-134`) that reads only `t.initContainers` and `t.container`.

Argo Workflows v4.1.7 runs in the cluster (`k8s/README.md:116`). Its `containerSet` template runs several named containers in one pod, with `dependencies: []string` between them; the Argo documentation says the workflow executor starts all containers and starts the main container process only after the containers it depends on complete.

## Decisions

### D1: Run `prepare`, `agent` and `main` as containers of one `containerSet`

`k8s/devops/workflowtemplate-stage.yaml` changes one template:

- Remove `initContainers` and `container`; add `containerSet.containers` with three entries:
  - `prepare`, keeping its env, `volumeMounts`, `resources` and `securityContext`.
  - `agent`, keeping its env, `volumeMounts`, `resources` and `securityContext`, with `dependencies: [prepare]`.
  - `main`, the current unnamed publish container, named `main`, with its args `--phase publish` and `dependencies: [agent]`.
- Keep the template's `volumes` (all `emptyDir`), `metadata`, `synchronization`, `activeDeadlineSeconds: 10800`, `retryStrategy` (`limit: "2"`, `backoff` 30s factor 2, `expression: "asInt(lastRetry.exitCode) == 75"`), and the WorkflowTemplate's `workflowMetadata`, `podGC.strategy: OnWorkflowSuccess`, `ttlStrategy.secondsAfterCompletion: 86400`, `podSpecPatch` and `arguments`.
- Update the header comment and the template comment that name the init containers; the "pod that runs again removes the orphan" comment stays.

Why `main` must be the publish container's name: Argo Workflows v4.1.7 `getExitCode` reads the exit code only of the container named `common.MainContainerName` = `"main"` (`workflow/controller/operator.go:1783-1790`, `workflow/common/common.go:15`). For a `containerSet` template, `workflowpod.go:416-418` keeps each container's name (it does not rename to `main`), and `pkg/apis/workflow/v1alpha1/workflow_types.go:3540-3552` makes every container a main container for pod termination. A publish container named `publish` would leave the node's `Outputs.ExitCode` nil and `asInt(lastRetry.exitCode) == 75` would not see 75, so `retryStrategy` would not run again. `argo lint --offline` accepts a `containerSet` without a container named `main`, so the name is not enforced by the linter.

Why `dependencies`: `argo lint --offline` rejects the field name `depends` (`json: unknown field "depends"`) and accepts `dependencies`; it rejects a dependency on a missing container (`dependency 'nope' not defined`). Argo v4.1.7 `workflow/controller/container_set_template.go:32-42` creates a child node per container and an edge for each name in `dependencies`.

Why the pod phase is `Running`: the three user containers are regular containers of the pod (`workflowpod.go:549` appends them to `pod.Spec.Containers`); only Argo's short setup init container remains an init container. Kubernetes keeps the pod `Pending` while init containers run and moves it to `Running` when the regular containers start; the Argo documentation says the executor starts all containers and gates each process on its dependencies.

Pod resources: the pod request is the sum of the three container requests, 250m + 250m + 250m = 750m CPU and 512Mi + 21Gi + 512Mi = 22Gi memory. The pod limit is the sum of the limits, 3 CPU and 25Gi. The `agent` 21Gi request and limit row does not change. Open plan #10286 (issue #10225) sets the `agent` CPU request and limit of the same manifest to 2, so the CPU sums above change when it lands. The second of the two pull requests to merge rebases and recomputes the sums from the manifest. Open plan #10230 (PR #10288) must wait for this change: an init-container stage pod stays `Pending` while it works, and this change removes that shape.

### D2: Add the `containerSet.containers` branch to the agent GitHub credential validation

In `k8s/devops/roadmap-service/admissionpolicy.yaml`, the WorkflowTemplate validation at lines 111-134 gets a third clause inside the existing `object.spec.templates.all(t, ...)`:

```
(!has(t.containerSet) || !has(t.containerSet.containers) ||
t.containerSet.containers.all(c,
c.name != "agent" || (
!has(c.envFrom) &&
(!has(c.env) || c.env.all(e,
!has(e.valueFrom) || (
has(e.valueFrom.secretKeyRef) && !has(e.valueFrom.fieldRef) &&
!has(e.valueFrom.configMapKeyRef) && !has(e.valueFrom.resourceFieldRef) &&
e.name == "DEVOPS_CLI_AI_API_KEY" &&
e.valueFrom.secretKeyRef.name == "devops-jobs-llm-key" &&
e.valueFrom.secretKeyRef.key == "api-key"))))))
```

It is the same condition the rule already applies to `t.initContainers` and `t.container`, with `has(t.containerSet.containers)` so an empty `containerSet` does not error under `failurePolicy: Fail`. The rule stays self-contained: no `spec.variables` entry is added, so the `celpy` test continues to evaluate the expression with only `object` in the activation. The comment above the rule names `containerSet.containers` as a checked shape.

The `DEVOPS_CLI_ROADMAP_REVIEW_IN_SCAN_JOB` validation of the same policy (`admissionpolicy.yaml:241-252`) reads only `t.initContainers` and `t.container` for a WorkflowTemplate, and the requirement "The admission policy admits the planner shape" (`openspec/specs/k8s-planner-run-job/spec.md:50-57`) says the policy refuses the variable on every non-scan WorkflowTemplate. After D1 a `containerSet` template would escape that rule, so this change adds the same `containerSet.containers` clause to it (task 2.4). The clause needs no `spec.variables` entry, and no delta spec changes because the requirement already covers it.

The 10 `roadmap-*` WorkflowTemplates are each decided as follows: 3 have an `agent` container (`roadmap-alternatives` and `roadmap-resolve` in `initContainers`, `roadmap-stage` in `containerSet.containers` after D1) and are checked by the branch of their shape; 7 have no `agent` container and pass; the `t.container` branch stays for a step template named `agent` (0 today). A `celpy` probe of the proposed expression admits the transformed stage template and `workflowtemplate-roadmap-alternatives.yaml`, and refuses a `containerSet` stage template whose `agent` container reads a GitHub Secret or sets `envFrom`.

### D3: Name the `containerSet` image field in `k8s/devops/kustomizeconfig.yaml`

Add `spec/templates[]/containerSet/containers[]/image` for kind `WorkflowTemplate` to `k8s/devops/kustomizeconfig.yaml` and update its comment to name the stage template's `containerSet` instead of its init containers. The existing `spec/templates[]/container/image` and `spec/templates[]/initContainers[]/image` entries stay: the other 19 WorkflowTemplates still use them, and Kustomize v5.8.1 does not replace `container.image` without the entry.

Kustomize v5.8.1 already replaces `containerSet.containers[].image` without the entry (it matches `containers[]` at any path, and also matched a probe field `weird.containers[]`), so the new entry is not required by the local `kubectl kustomize`. It is added because the repository's contract is that the WorkflowTemplate image field is named in `kustomizeconfig.yaml` (`k8s/README.md:81`), the existing comment names the stage template's init containers that D1 removes, and the Kustomize version used by Argo CD is not recorded in this checkout.

### D4: Keep the manifest-reading tests and add the `containerSet` policy cases

- `tests/k8s/test_devops_jobs_llm_key.py`: `_containers_of` for a `WorkflowTemplate` adds the containers of each `containerSet.containers` entry, so `test_devops_workloads_read_ai_key_from_devops_jobs_llm_key` finds the model key of `workflowtemplate-stage.yaml` in its `agent` container. The docstring names `containerSet` containers.
- `tests/k8s/test_devops_jobs_llm_key.py`: `test_admission_policy_refuses_github_credential_or_envfrom_on_roadmap_workflowtemplate_agent` keeps the valid checks on `workflowtemplate-roadmap-alternatives.yaml` and `workflowtemplate-stage.yaml`, and adds two refused cases from a deep copy of the stage template: append a `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` `secretKeyRef` to the `agent` container of `containerSet.containers`, and set `envFrom` on that container. Both must be refused; they are admitted before D2 and refused after it.
- `tests/k8s/test_k8s_cluster_job.py:522-528`: read the stage `agent` container from `containerSet.containers` instead of `initContainers`; the 21Gi request and limit assertions stay.

No new test reads a manifest value to prove the new template: `argo lint`, `kubeconform` and `kube-linter` validate the `containerSet` template.

### D5: Update the documents that name the stage container shape

- `docs/CLUSTER.md:106`: the Template bullet names the `containerSet` containers `prepare`, `agent` and `main` (`--phase publish`) instead of the init containers `prepare` and `agent` and the main container `publish`; it also corrects the stale `agent` memory row from 12Gi/16Gi (#8488) to the 21Gi request and 21Gi limit the manifest and the requirement set (#9828), and names the pod request and limit of the `containerSet` pod as the sums computed from the manifest after #10286 merges.
- `docs/roadmap/stage.md:100`: the sentence names `WorkflowTemplate` `roadmap-stage` and the containers `prepare`, `agent` and `main` of its `containerSet` template (#6814, #10284).
- `k8s/README.md:514`: the `prepare` and `main` containers of `WorkflowTemplate` `roadmap-stage` read key `sweep` (the main container runs `--phase publish`).

### D6: Prove the pod phase after the release with the Prometheus series

The stage pod is deleted on success by `podGC.strategy: OnWorkflowSuccess` (`k8s/devops/workflowtemplate-stage.yaml:84-85`), so the pod object cannot be read after the run. The Workflow object stays 86400 s after completion, and Prometheus keeps the series for 30d (`src/devops_cli/roadmap/project_review/catalog.yaml:41`). The post-release agent therefore reads the `ALERTS` series of `KubePodNotReady` for namespace `devops` and pods matching `devops-cli-stage-.*` from the time of the Argo CD sync, with `--step 60s`, using `devops prometheus query-range` (`--start` and `--step` confirmed by `--help`). The command prints `0 series, 0 total data points (step=60s)` when no alert series exists; any series is a failure of the proof. The earliest start is the merge and the Argo CD sync of Application `devops`; the latest start is 30 days after the merge, the retention of the series. If no stage pod has run for more than 15 minutes yet, the agent waits and runs the query again within that window.

### D7: Keep the reading of the stage pod by the Service (added at build time)

The first plan stated that the change builds no code under `src/`. A check of the source on 2026-12-16 showed that the `containerSet` shape breaks two reads of the Service, so the build changes `src/devops_cli/k8s/cluster_job_api.py`:

- The kubelet lists `status.containerStatuses` by name (read live: spec `wait, main`, statuses `main, wait`). `log_tail` and `pod_end` read statuses in list order, so they read `agent`, which waits, while `prepare` works, and reported the dependency failure of `agent` (executor exit 64) in place of an OOM kill of `prepare`. The read now follows the order of the spec.
- A SIGTERM to the pod also reaches the waiting `main`. The Argo v4.1.7 emissary then exits 143 (`cmd/argoexec/commands/emissary.go`, `waitForDependencyExitCode`), and a failed dependency gives 64. Argo records it as `outputs.exitCode`, so the checkout recovery classified a disruption as `failed` in place of the free `evicted`. `_main_exit_code` now gives no exit code when a `Container` node of the last pod other than `main` did not succeed.

Argo starts all containers, and they share the executor volume `/var/run/argo`. A command of `agent` can write the exit file that `main` waits for, so `publish` can start while `agent` runs. `publish` reads each output one time into memory and treats it as data (ADR 0061), so this gives the agent no new input and no credential. The init containers of the old shape also mounted `/var/run/argo`. `docs/CLUSTER.md` records this.

## Rejected alternatives

- **Exclude Workflow pods from `KubePodNotReady`.** Guideline T5 (`docs/guidelines/kubernetes.md:33`) sets the target that no pod stays `Pending` for more than 15 minutes; the exclusion hides a real `Pending` pod and leaves the target unmet. The alert rule stays unchanged.
- **Raise the `for` duration of the alert.** Same reason: T5 names 15 minutes and the incident pod stayed `Pending` for 18 minutes while its work was healthy. The pod phase is the fault, not the threshold.
- **Native sidecar init containers (`restartPolicy: Always`).** Kubernetes treats such a container as a sidecar that continues running for the lifetime of the pod and restarts it when it exits (Kubernetes docs, Sidecar Containers). `prepare` and `agent` must exit and hand over to the next phase; a sidecar would keep running or rerun the finished phase.
- **Three Workflow steps in three pods.** The phases share `emptyDir` volumes in one pod (`run`, `state`, and the `tmp` and `home` folders; `k8s/devops/workflowtemplate-stage.yaml:408-442`). Three pods would need a PVC and change the eviction and retry behavior of the stage row.
- **One container running all three phases in one process.** The stage command has no phase that runs the three phases in one process (`docs/roadmap/stage.md:82`), and ADR 0061 (`docs/adr/0061-agent-containers-hold-no-github-credential.md:40`) requires each phase in its own container so only `agent` reads the model key and holds no GitHub credential.
- **Name the publish container `publish` or rely on Argo's default name.** For a `containerSet`, Argo keeps container names and `getExitCode` reads only the container named `main` (`workflow/controller/operator.go:1783-1790`). A container named `publish` would lose the exit code 75 that the `retryStrategy` reads.
- **Use the `depends` field for the container order.** `argo lint --offline` rejects `depends` as an unknown field; `containerSet` uses `dependencies: []string` (`workflow/controller/container_set_template.go:32-42`).
- **Leave `roadmap-service-jobs` unchanged.** The existing validation reads only `t.initContainers` and `t.container`; a `containerSet` `agent` container would read any Secret without refusal, against ADR 0061 (`docs/adr/0061-agent-containers-hold-no-github-credential.md:40`).
- **Rely on Kustomize's generic `containers[]` matching and leave `kustomizeconfig.yaml` unchanged.** Kustomize v5.8.1 replaces `containerSet.containers[].image` without the entry, but the repository's contract names the WorkflowTemplate image field in `kustomizeconfig.yaml` (`k8s/README.md:81`), the existing comment names the removed init containers, and the Argo CD Kustomize version is not in this checkout.

## Risks and Trade-offs

- The pod request grows from a 21Gi maximum init container request to 22Gi, and the pod limit from 21Gi to 25Gi. The CPU sums follow the manifest. Node capacity is not in this checkout. If no node can place 22Gi, the stage pod stays `Pending` and the alert fires again; the post-release live proof catches that, and the `agent` memory row of the stage size table is the knob.
- The `containerSet` template keeps the template-level `retryStrategy`. Argo v4.1.7 treats every container as a main container for pod termination (`pkg/apis/workflow/v1alpha1/workflow_types.go:3540-3552`, `workflow/controller/operator.go:1792-1808`): a non-zero exit of `prepare` or `agent` fails the pod. The stage commands record a non-success end in the state file and exit 0, and only `main` exits 75 or 1 (`docs/CLUSTER.md:108`), so the normal path is unchanged. A retry creates a new pod and reruns the phases, as the init container template did.
- The alert can still fire for a stage pod that stays `Pending` for another reason (unschedulable, image pull, node loss), and for an `Unknown` or `Failed` pod. That is the alert working; the live proof covers the new container shape.
- The post-release read depends on Prometheus retention (30d) and on a stage unit running for more than 15 minutes inside that window.

## Open Questions

- Which Kustomize version Argo CD uses in the cluster is not recorded in this checkout. The explicit `containerSet` image path in `kustomizeconfig.yaml` makes the digest independent of it.
- The free memory of the nodes that run stage pods is not in this checkout. The post-release live proof is the check for the 22Gi pod request; a `Pending` pod would appear as a `KubePodNotReady` series.
