# Proposal: run the agent of WorkflowTemplate roadmap-stage in a containerSet

## Why

The warning alert `KubePodNotReady` was active for 18 minutes on pod `devops/devops-cli-stage-devops-cli-10049-20070408d5-stage-3121719578` (issue #10284). The alert is right: guideline T5 (`docs/guidelines/kubernetes.md:33`) sets the target that no pod stays `Pending` for more than 15 minutes, and the kubernetes-mixin rule `KubePodNotReady` fires after 15 minutes in `Pending`, `Unknown` or `Failed` (`docs/guidelines/kubernetes.md:165`).

WorkflowTemplate `roadmap-stage` runs the long `prepare` and `agent` phases as init containers (`k8s/devops/workflowtemplate-stage.yaml:134`). Kubernetes keeps a pod in `Pending` while any init container runs (Kubernetes docs, Init Containers). A healthy stage pod that prepares and runs an agent for more than 15 minutes therefore stays `Pending` and fires the alert. The live rule also fires for a `Running` pod that is not ready for 15 minutes, and a container that ended keeps its pod not ready.

Application `devops` reads `k8s/devops` from this repository (`k8s/README.md:642-644`), so the fix is a pull request here. Argo Workflows v4.1.7 (`k8s/README.md:116`) runs a `containerSet` template as several containers of one pod, with `dependencies` between containers. With `prepare` as an init container and `agent` and `main` (`--phase publish`) in a `containerSet`, the pod is `Running` and ready while `agent` works.

The admission policy `roadmap-service-jobs` guards the `agent` container of every `roadmap-*` WorkflowTemplate against the GitHub credential (ADR 0061, `docs/adr/0061-agent-containers-hold-no-github-credential.md:40`), but its rule reads only `initContainers` and `container`. The new `containerSet` shape needs the same check.

## What Changes

1. `k8s/devops/workflowtemplate-stage.yaml` keeps `prepare` as an init container and gets one `containerSet` with the containers `agent` and `main` (`--phase publish`, `dependencies: [agent]`). It replaces the init container `agent` and the unnamed `container` that Argo named `main`. `agent` also mounts an empty read-only volume at `/run/roadmap/state`. Each container keeps its env, volume mounts, resources and security context; the template keeps its volumes, metadata, synchronization, deadlines, `retryStrategy` on exit code 75, `podGC` and TTL. The publish container is named `main` because Argo reads only the exit code of the container named `main` for the node result and its `retryStrategy`.
2. `k8s/devops/kustomizeconfig.yaml` names `spec/templates[]/containerSet/containers[]/image`, so the `images` entry of Application `devops` sets the release digest in the new container shape, and its comment names the stage template's `containerSet`.
3. `k8s/devops/roadmap-service/admissionpolicy.yaml` adds a `containerSet.containers` branch to the `agent` GitHub credential validation of `roadmap-service-jobs`, and updates the comment that names the checked container shapes. The same file gets a `containerSet.containers` clause in the `DEVOPS_CLI_ROADMAP_REVIEW_IN_SCAN_JOB` validation, so the policy still refuses that variable on every non-scan WorkflowTemplate (`openspec/specs/k8s-planner-run-job/spec.md:50-57`). A new validation refuses a `containerSet` `agent` that mounts the state volume or has no read-only mount of its own at `/run/roadmap/state` (design D8).
4. `tests/k8s/test_devops_jobs_llm_key.py` collects `containerSet.containers` in `_containers_of` and adds refused `containerSet` cases to the policy test. `tests/k8s/test_k8s_cluster_job.py` reads the memory of the stage `agent` container from `containerSet.containers`.
5. `docs/CLUSTER.md`, `docs/roadmap/stage.md` and `k8s/README.md` name the stage containers `prepare`, `agent` and `main` (`--phase publish`) and the `containerSet`. `SECURITY.md` and ADR 0061 record what the `containerSet` changes for `agent` (design D9). The `CLUSTER.md` bullet also corrects the `agent` memory row to 21Gi request and 21Gi limit, which the manifest and the requirement already set.
6. Specs: `roadmap-stage/job` modifies the stage WorkflowTemplate requirement and adds the post-release agent live proof; `roadmap-alternatives/agent` modifies the admission policy requirement.

The alert rule `KubePodNotReady` does not change. The build changes `src/devops_cli/k8s/cluster_job_api.py`, because the `containerSet` shape changes what the Service reads from the pod and the Workflow (design D7). The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-stage/job`: the stage WorkflowTemplate runs `prepare` as an init container and `agent` and `main` as `containerSet` containers, `agent` cannot replace the state folder, and the post-release agent live proof is added.
- `roadmap-alternatives/agent`: the `roadmap-service-jobs` validation checks the `agent` container in `containerSet.containers` as it checks the init container `agent`.

## Impact

- Runtime: a stage pod is `Running` and ready while `agent` works. The pod request becomes the sum of the requests of `agent` and `main`, and the pod limit the sum of their limits (2.25 CPU and 21.5Gi requested, 3 CPU and 23Gi limit, with the `agent` CPU of #10225). Before, the scheduler reserved at most 21Gi for the largest init container. The `agent` 21Gi request and limit stay.
- Files: `k8s/devops/workflowtemplate-stage.yaml`, `k8s/devops/kustomizeconfig.yaml`, `k8s/devops/roadmap-service/admissionpolicy.yaml`, `tests/k8s/test_devops_jobs_llm_key.py`, `tests/k8s/test_k8s_cluster_job.py`, `docs/CLUSTER.md`, `docs/roadmap/stage.md`, `k8s/README.md`.
- Rollback: revert the commit. Application `devops` returns to the init container template and the alert behavior before the change.
- No new command, flag, config key or data migration. The stage pod is still deleted on success by `podGC.strategy: OnWorkflowSuccess`, and the Workflow object still stays 86400 s.
- The `DEVOPS_CLI_ROADMAP_REVIEW_IN_SCAN_JOB` WorkflowTemplate branch of `roadmap-service-jobs` still reads only `initContainers` and `container`; this item does not change it (see design, Risks and Trade-offs).

## Feasibility

Confirmed against the tools and the repository on commit `27d174617`:

- Argo CLI `v4.1.7`. A scratch copy of `k8s/devops/workflowtemplate-stage.yaml` with the three containers in `containerSet` (and `dependencies: [prepare]`, `dependencies: [agent]`) passes `argo lint --offline` (`✔ no linting errors found!`, exit 0). The same copy passes `kubeconform` `v0.8.0` with `-strict` against the pinned CRD catalog (`failed validation: 0`, exit 0) and `kube-linter` `0.8.3` (`No lint errors found!`, exit 0).
- `argo lint --offline` rejects the field name `depends` (`json: unknown field "depends"`) and accepts `dependencies`; it rejects a dependency on a missing container (`dependency 'nope' not defined`). It accepts a `containerSet` with no container named `main`, so the name `main` is not enforced by lint; Argo Workflows v4.1.7 source `workflow/controller/operator.go:1783-1790` reads the exit code only of container `common.MainContainerName` (`"main"`, `workflow/common/common.go:15`), and `workflow/controller/workflowpod.go:416-418,549` keeps the name of each `containerSet` container and appends them to `pod.Spec.Containers`.
- Argo Workflows v4.1.7 source `pkg/apis/workflow/v1alpha1/workflow_types.go:3540-3552` treats every container of a `containerSet` template as a main container; `workflow/controller/container_set_template.go:32-42` creates a child node per container and an edge for each name in `dependencies`. The Argo documentation of `containerSet` says the workflow executor starts all containers and starts the main container process only after the containers it depends on complete, and that the containers can share `emptyDir` volumes.
- `kubectl` `v1.37.4` (`Kustomize v5.8.1`) renders `k8s/devops` with exit 0 (9244 lines) and the render holds `WorkflowTemplate` `roadmap-stage`. A scratch kustomization over a `containerSet` template with an `images` override sets the digest in `containerSet.containers[].image` with `configurations: [kustomizeconfig.yaml]` that names `spec/templates[]/containerSet/containers[]/image`, and also without that entry (Kustomize matches `containers[]` at any path). It does not replace `container.image` without the existing `spec/templates[]/container/image` entry, so both entries stay.
- A `celpy` probe of the proposed `roadmap-service-jobs` expression admits the transformed stage template and `workflowtemplate-roadmap-alternatives.yaml`, refuses a `containerSet` stage template whose `agent` container reads a GitHub Secret or sets `envFrom`, and admits a `containerSet` with no `containers` key.
- Census of the 10 `roadmap-*` WorkflowTemplates of `k8s/devops` (the policy matches 10 of the 20 WorkflowTemplates): `roadmap-alternatives`, `roadmap-resolve` and `roadmap-stage` have an `agent` container in `initContainers`; the other 7 (`roadmap-brain`, `roadmap-docs`, `roadmap-funnel`, `roadmap-implement`, `roadmap-intake`, `roadmap-split`, `roadmap-usage-errors`) have no `agent` container; none has a step template named `agent`. After this change `roadmap-stage` has its `agent` in `containerSet.containers`, and the other 9 are unchanged.
- `uv run devops prometheus query-range --help` confirms the `--start` and `--step` options; `src/devops_cli/roadmap/project_review/catalog.yaml:41` sets Prometheus retention to 30d, so the post-release read can cover the stage pods of the window after the Argo CD sync.

## Existing Tool Considered

Argo Workflows `containerSet` template (Argo Workflows v4.1.7, `k8s/README.md:116`; <https://argo-workflows.readthedocs.io/en/latest/container-set-template/>). It covers the need: one pod runs `prepare`, `agent` and `main` as containers, with `dependencies` gating each process, and the pod phase is `Running` while the work runs. It lacks per-container scheduling (the pod request is the sum of the container requests) and it has no `depends` expression logic; this change needs only linear dependencies. It does not read the pod for the Service, so two readers in `cluster_job_api.py` change (design D7). Internal code deleted: none. The alert rule `KubePodNotReady` comes from kubernetes-mixin (`docs/guidelines/kubernetes.md:165`) and stays unchanged.

## Dependencies

None.
