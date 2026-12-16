# Tasks

## 1. Run WorkflowTemplate roadmap-stage as a containerSet

Kind: manifests. Reads: `k8s/devops/workflowtemplate-stage.yaml`, `k8s/devops/kustomizeconfig.yaml`, `k8s/devops/kustomization.yaml`, `tests/k8s/test_devops_jobs_llm_key.py`, `tests/k8s/test_k8s_cluster_job.py`, `docs/guidelines/kubernetes.md`. Changes: `k8s/devops/workflowtemplate-stage.yaml`, `k8s/devops/kustomizeconfig.yaml`, `tests/k8s/test_devops_jobs_llm_key.py`, `tests/k8s/test_k8s_cluster_job.py`.

- [x] 1.1 In `k8s/devops/workflowtemplate-stage.yaml`, replace the `initContainers` (`prepare`, `agent`) and the unnamed `container` of `spec.templates[0]` (template `stage`) with a `containerSet` field in that same template.
  - `containerSet.containers` holds three entries: `prepare` (its env, `volumeMounts`, `resources` and `securityContext` unchanged); `agent` (its env, `volumeMounts`, `resources` and `securityContext` unchanged, with `dependencies: [prepare]`); and `main` (the current unnamed `container` renamed to `main`, with its `--phase publish` args, env, `volumeMounts`, `resources` and `securityContext`, and `dependencies: [agent]`).
  - Keep `spec.templates[0].volumes` (the `emptyDir` volumes), `metadata`, `synchronization`, `activeDeadlineSeconds`, `retryStrategy` (`limit: "2"`, backoff 30s factor 2, `expression: "asInt(lastRetry.exitCode) == 75"`), and the WorkflowTemplate's `workflowMetadata`, `podGC.strategy: OnWorkflowSuccess`, `ttlStrategy`, `podSpecPatch` and `arguments`. Do not add `restartPolicy` or a containerSet `retryStrategy`.
  - Update the header comment and the template comment that name the init containers `prepare` and `agent`; keep the comment that the pod that runs again removes the orphan of its own intent mark.
  - Verification: `$ uv run pre-commit run argo-lint --hook-stage manual --all-files`
- [x] 1.2 In `k8s/devops/kustomizeconfig.yaml`, add the `images` entry `path: spec/templates[]/containerSet/containers[]/image` for `kind: WorkflowTemplate`, keep the existing `spec/templates[]/container/image` and `spec/templates[]/initContainers[]/image` entries, and update the comment that names the stage template's init containers to name its `containerSet` containers.
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`
- [x] 1.3 Update the tests that read the stage manifest. In `tests/k8s/test_devops_jobs_llm_key.py`, `_containers_of` for a `WorkflowTemplate` also collects the containers of each `containerSet.containers` entry (and the docstring names them), so `test_devops_workloads_read_ai_key_from_devops_jobs_llm_key` finds the `agent` model key of `workflowtemplate-stage.yaml`. In `tests/k8s/test_k8s_cluster_job.py:522-528`, read the stage `agent` container from `spec.templates[0].containerSet.containers` instead of `initContainers`; keep the 21Gi request and limit assertions.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_devops_jobs_llm_key.py tests/k8s/test_k8s_cluster_job.py`
- [x] 1.4 Run the three manifest validators on the rendered `k8s/devops`.
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run argo-lint --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files`

## 2. Check the containerSet containers in the admission policy

Kind: behavior. Reads: `k8s/devops/roadmap-service/admissionpolicy.yaml`, `k8s/devops/workflowtemplate-stage.yaml`, `tests/k8s/test_devops_jobs_llm_key.py`, `docs/adr/0061-agent-containers-hold-no-github-credential.md`. Changes: `tests/k8s/test_devops_jobs_llm_key.py`, `k8s/devops/roadmap-service/admissionpolicy.yaml`.

- [x] 2.1 Write the failing tests first in `tests/k8s/test_devops_jobs_llm_key.py`. In `test_admission_policy_refuses_github_credential_or_envfrom_on_roadmap_workflowtemplate_agent`, after the existing `initContainers` cases, deep-copy `workflowtemplate-stage.yaml` twice, find the `agent` container in `containerSet.containers`, append a `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` `secretKeyRef` from Secret `devops-cli` to the first copy, and set `envFrom: [{"secretRef": {"name": "devops-cli"}}]` on the second copy. Assert that `_admits` is `False` for both copies. On the base both are admitted, so this fails before 2.2.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_devops_jobs_llm_key.py` (fails before 2.2, passes after)
- [x] 2.2 In `k8s/devops/roadmap-service/admissionpolicy.yaml`, add the `containerSet.containers` clause to the WorkflowTemplate `agent` GitHub credential validation at lines 111-134, inside the existing `object.spec.templates.all(t, ...)`: `(!has(t.containerSet) || !has(t.containerSet.containers) || t.containerSet.containers.all(c, c.name != "agent" || (...)))` with the same `envFrom` and Secret-key condition the rule applies to `t.initContainers` and `t.container`. Do not add a `spec.variables` entry. Update the comment at lines 108-110 to name `containerSet.containers` beside `initContainers` and `container`.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_devops_jobs_llm_key.py`
- [x] 2.3 Validate the admission policy manifest with the repository hook.
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`
- [x] 2.4 Keep the scan environment guard for the `containerSet` shape (`openspec/specs/k8s-planner-run-job/spec.md:50-57`). Test first, in `tests/k8s/test_devops_jobs_llm_key.py`: find the `roadmap-service-jobs` validation whose expression contains `DEVOPS_CLI_ROADMAP_REVIEW_IN_SCAN_JOB`, deep-copy `workflowtemplate-stage.yaml`, append `{"name": "DEVOPS_CLI_ROADMAP_REVIEW_IN_SCAN_JOB", "value": "1"}` to the env of one `containerSet.containers` entry, and assert that the rule refuses the copy and admits the unchanged template. If `celpy` needs a `variables` value for the `Job` branches of the rule, give it the same shape the other tests give. On the base the copy is admitted, so the test fails before the policy change. Then, in `k8s/devops/roadmap-service/admissionpolicy.yaml` (the validation at lines 241-252), add this clause to the WorkflowTemplate branch inside `object.spec.templates.all(t, ...)`, joined by `&&` with the `initContainers` and `container` clauses: `(!has(t.containerSet) || !has(t.containerSet.containers) || t.containerSet.containers.all(c, !has(c.env) || c.env.all(e, e.name != "DEVOPS_CLI_ROADMAP_REVIEW_IN_SCAN_JOB")))`. Do not add a `spec.variables` entry. The delta specs stay unchanged: the requirement in `openspec/specs/k8s-planner-run-job/spec.md` already says the policy refuses the variable on every non-scan WorkflowTemplate, and this task makes the policy meet it for the new shape.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_devops_jobs_llm_key.py` (fails before the policy change, passes after)

## 3. Document the containerSet stage containers

Kind: documents. Reads: `docs/CLUSTER.md`, `docs/roadmap/stage.md`, `k8s/README.md`, `k8s/devops/workflowtemplate-stage.yaml`, `openspec/specs/roadmap-stage/job/spec.md`. Changes: `docs/CLUSTER.md`, `docs/roadmap/stage.md`, `k8s/README.md`.

- [x] 3.1 In `docs/CLUSTER.md:106`, update the Template bullet: WorkflowTemplate `roadmap-stage` runs `prepare`, `agent` and `main` (`--phase publish`) as the containers of a `containerSet` template, with `agent` dependent on `prepare` and `main` dependent on `agent`; replace the `publish` container name with `main` (`--phase publish`) in the mount and Secret sentences; correct the `agent` memory row from 12Gi/16Gi (#8488) to the 21Gi request and 21Gi limit (#9828); and state the pod request and limit as the sums of the three container requests and limits in the manifest. Recompute the memory and CPU sums from `k8s/devops/workflowtemplate-stage.yaml` after open plan #10286 (issue #10225), which sets the `agent` CPU request and limit, merges; do not copy a fixed CPU sum into the document before then.
  - Verification: `$ uv run devops docs check`
- [x] 3.2 In `docs/roadmap/stage.md:100`, replace the sentence that names CronJob `roadmap-stage` with the init containers `prepare` and `agent` and the container `publish` by `WorkflowTemplate` `roadmap-stage` running the three phases as the containers `prepare`, `agent` and `main` of its `containerSet` template (#6814, #10284).
  - Verification: `$ uv run devops docs check`
- [x] 3.3 In `k8s/README.md:514` (the line number on `origin/main`; find the sentence by its text if the line moved), split the shared phrase so the `prepare` and `main` containers of WorkflowTemplate `roadmap-stage` and the `prepare` and `publish` containers of CronJob `devops-cli-runner` read key `sweep`.
  - Verification: `$ uv run devops docs check`

## 6. Close the findings of the review (design D1, D8, D9)

Kind: manifests. Reads: `k8s/devops/workflowtemplate-stage.yaml`, `k8s/devops/roadmap-service/admissionpolicy.yaml`, `SECURITY.md`. Changes: the same files, `tests/k8s/test_devops_jobs_llm_key.py`, `tests/k8s/test_k8s_cluster_job_api.py`, `src/devops_cli/core/process_hardening.py`, `docs/CLUSTER.md`, `docs/roadmap/stage.md`, `docs/adr/0061-agent-containers-hold-no-github-credential.md`.

- [x] 6.1 Write the failing policy test, then add the validation of the state folder and the mount of `agent`. This task replaces the shape of 1.1: `prepare` is an init container. It also replaces the status order of 5.1, which the names `agent` and `main` make unnecessary.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_devops_jobs_llm_key.py tests/k8s/test_k8s_cluster_job_api.py`
- [x] 6.2 Record the exposure of process 1 of `agent` in `SECURITY.md` and file the hardening issue.
  - Verification: `$ uv run devops docs check`

## 4. Integration checks

Kind: other. Reads: `Makefile`, `openspec/changes/10284-warning-alert-kubepodnotready/.openspec.yaml`. Changes: none.

- [x] 4.1 Run the targeted tests.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_devops_jobs_llm_key.py tests/k8s/test_k8s_cluster_job.py`
- [x] 4.2 Run the three manifest validators.
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run argo-lint --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files`
- [x] 4.3 Run the lint target of the repository.
  - Verification: `$ make lint`
- [x] 4.4 Run the test suite with the coverage floor.
  - Verification: `$ make test`
- [x] 4.5 Validate the change folder and the repository documents.
  - Verification: `$ uv run devops docs check && uv run devops openspec validate 10284-warning-alert-kubepodnotready --strict`

## 5. Keep the reading of the stage pod (design D7)

Kind: behavior. Reads: `src/devops_cli/k8s/cluster_job_api.py`, `src/devops_cli/roadmap/checkout.py`. Changes: `src/devops_cli/k8s/cluster_job_api.py`, `tests/k8s/test_k8s_cluster_job_api.py`.

- [x] 5.1 Write the failing tests of the requirement of `roadmap-stage/job` for the exit code, then give no exit code for a `main` that never ran its command.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_cluster_job_api.py`

## Workflow follow-up

- The build pull request names the issue with `Closes #10284`. The agent comment below gives the live proof.
- Archive the change with `uv run devops openspec archive 10284-warning-alert-kubepodnotready` after every task is ticked and the checks pass.
- Pending an agent: after Application `devops` syncs the merged change and a stage unit has run for more than 15 minutes (earliest start: the merge and the Argo CD sync; latest start: 30 days after the merge), run `uv run devops prometheus query-range 'ALERTS{alertname="KubePodNotReady",namespace="devops",pod=~"devops-cli-stage-.*"}' --start <time of the Argo CD sync> --step 60s` and post the command, the start time and its output (`0 series, 0 total data points (step=60s)`, or the pod names and times of the series) in one comment on #10284. If no stage unit has run for more than 15 minutes yet, wait and run the query again within the 30-day window; if the output reports a series, the live proof fails and the stage pod name and times are in the comment.
