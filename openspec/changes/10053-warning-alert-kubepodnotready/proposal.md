# Proposal: warning alert KubePodNotReady (#10053)

## Why

Issue #10053 reports the warning alert `KubePodNotReady` active for 131 minutes for pod `devops/devops-cli-implement-homelab-1335-38cb19-prepare-2628450268`. The pod is the `prepare` step pod of the implement Workflow of item 1335 of dan-petty/homelab: the Service names an implement Workflow `<component>-<slug>-<item>-<6 hex>` (`RepoRef.adhoc_name`, `src/devops_cli/github/repo_ref.py:175-187`; a probe gives `devops-cli-implement-homelab-1335-872835`), and Argo names each step pod `<workflow>-<template>-<node id>` of the template `prepare` (`k8s/devops/workflowtemplate-roadmap-implement.yaml:106,112`). Guideline T5 says that no pod stays Pending for more than 15 minutes, and the alert `KubePodNotReady` reports it (`docs/guidelines/kubernetes.md:33`).

Two rules of this tree keep the pod not ready for more than 15 minutes:

- WorkflowTemplate `roadmap-implement` sets `podGC.strategy: OnWorkflowSuccess` (`k8s/devops/workflowtemplate-roadmap-implement.yaml:59-60`). A step pod that ended Failed stays until the Workflow succeeds; a failed Workflow never succeeds, and `ttlStrategy.secondsAfterCompletion: 86400` keeps the Workflow for 24 hours (`k8s/devops/workflowtemplate-roadmap-implement.yaml:57-58`).
- The Service's watch leaves a Workflow that has no running pod alone (`src/devops_cli/roadmap/implement/implement_deadline.py:201-202`). A step pod that no node can schedule stays Pending until the Workflow deadline of 14400 seconds (`k8s/devops/workflowtemplate-roadmap-implement.yaml:56`), because the watch reads the log of a running pod only (`implement_deadline.py:165-184`).

The phase of the pod in the incident is not in this tree: the issue records only that the pod was not ready, and the alert rule lives in dan-petty/homelab. The change removes both a Failed step pod (pod GC) and a Pending or Unknown step pod (the watch).

## What Changes

- Set `spec.podGC.strategy` of WorkflowTemplate `roadmap-implement` to `OnPodCompletion`, so Argo deletes each step pod when the step completes, and set `spec.podGC.deleteDelayDuration` to `10m`, so the pod of a failed step stays for the report of the item and below the 15 minutes of the `KubePodNotReady` hold.
- Add `JobPodSnapshot.created`, the creation time of the pod, from `pod.metadata.creation_timestamp` (`src/devops_cli/k8s/cluster_job_api.py:151-155,183-195`).
- Stop an implement Workflow that has a step pod in phase `Pending` or `Unknown` that was created `CONST_ROADMAP_IMPLEMENT_PENDING_POD_SECONDS` (600) seconds or more before the round: patch `spec.shutdown: Terminate` and set the annotation `roadmap.devops-cli/pod-pending` to the seconds since the creation of the pod (`src/devops_cli/roadmap/implement/implement_deadline.py`). Log the Workflow, the phase and the seconds.
- Admit the annotation `roadmap.devops-cli/pod-pending` on an UPDATE of a Workflow by the Service in `k8s/devops/roadmap-service/admissionpolicy-workflows.yaml:65-69`, and cover it in `tests/k8s/test_k8s_cluster_job.py:534`.
- Name the stop in the report comment of the item, and stop the item as a Workflow that ended without a result (`src/devops_cli/roadmap/implement/implement_submit.py:326-364,435`), with 2 new messages in `src/devops_cli/lang/en/messages.py`.
- Add tests in `tests/k8s/test_k8s_cluster_job_api.py`, `tests/roadmap/implement/test_roadmap_implement_deadline.py` and the limit table in `tests/roadmap/test_roadmap_limit_classes.py`.
- Update the Workflow admission policy bullet, the Implement Workflows bullet and the Deadline bullet of `docs/CLUSTER.md:92-96`.

The Service's watch behavior, the annotation of the Workflow and the two messages are observable, so the change carries spec deltas in `roadmap-implement-job/deadline` and `roadmap-implement-job/runner-job`. The alert rule, its fixture cases and the homelab manifests do not change here.

## Capabilities

### New Capabilities

### Modified Capabilities

- `roadmap-implement-job/deadline`: the queued-Workflow requirement excludes a step pod in phase `Pending` or `Unknown`, and a new requirement stops a Workflow whose pod is in one of those phases for the pending time and names the stop in the report.
- `roadmap-implement-job/runner-job`: the implement WorkflowTemplate deletes each step pod when the step completes, and an agent runs a live pod read after the release.

## Impact

- `k8s/devops/workflowtemplate-roadmap-implement.yaml`, `k8s/devops/roadmap-service/admissionpolicy-workflows.yaml`.
- `src/devops_cli/k8s/cluster_job_api.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/roadmap/implement/implement_deadline.py`, `src/devops_cli/roadmap/implement/implement_submit.py`, `src/devops_cli/lang/en/messages.py`.
- `tests/k8s/test_k8s_cluster_job_api.py`, `tests/k8s/test_k8s_cluster_job.py`, `tests/roadmap/implement/test_roadmap_implement_deadline.py`, `tests/roadmap/test_roadmap_limit_classes.py`.
- `docs/CLUSTER.md`.
- No dependency, setting or API change.

Fits one pull request.

## Feasibility

Confirmed against the source and probes at devops-cli 0.370.5 (commit cf795b26e).

- `argo lint --offline` of the `argo` v4.1.7 binary accepts `strategy: OnPodCompletion` and rejects an unknown strategy with `podGC.strategy unknown strategy 'BogusStrategy'`; it also accepts `deleteDelayDuration: 10m` (`argo` in the repository image). The binary's Workflow UI holds the field `json:"deleteDelayDuration,omitempty"` and the text `Logs may not appear for pods that are deleted unless you have configure`, so a pod that Argo deletes at once loses the log that the report reads (`src/devops_cli/roadmap/implement/implement_submit.py:426-427`).
- `uv run devops kustomize build k8s/devops | yq -e 'select(.kind == "WorkflowTemplate" and .metadata.name == "roadmap-implement") | .spec.podGC.strategy'` prints `OnWorkflowSuccess` on the base and exits 0; with the change it prints `OnPodCompletion`.
- The Workflow admission policy admits on UPDATE only `spec.activeDeadlineSeconds`, `spec.shutdown: Terminate` and the annotations `roadmap.devops-cli/progress`, `roadmap.devops-cli/progress-at` and `roadmap.devops-cli/stalled` (`k8s/devops/roadmap-service/admissionpolicy-workflows.yaml:53-69`); a patch that adds any other annotation is refused. The Service sets 3 annotation keys on a Workflow (`grep -c "^CONST_ROADMAP_IMPLEMENT_ANNOTATION_" src/devops_cli/config/constants.py` gives 3: `progress`, `progress-at`, `stalled`), and the policy names those 3 (`grep -o "roadmap.devops-cli/[a-z-]*" k8s/devops/roadmap-service/admissionpolicy-workflows.yaml | sort -u` gives 3). The change adds the fourth, `roadmap.devops-cli/pod-pending`, to both, and updates the policy and the CEL test in the same pull request.
- The implement row runs at `interval_minutes: 30`, and at `backlog_interval_minutes: 7` while its queue holds `backlog_threshold: 1` or more items (`k8s/devops/configmap.yaml:331-333`, `docs/CLUSTER.md:70`). The Service checks its rows at a tick of 151 s, so a due round starts up to 151 s after its 7 minutes (`docs/CLUSTER.md:96`). The issue says that the sweep runs every 5 minutes; this tree runs the row at most every 7 minutes plus one tick of 151 s. A pod created just after a round is therefore stopped at the first round at or after 600 seconds after its creation, at most about 571 seconds later, which is up to about 19.5 minutes after its creation and so up to about 4.5 minutes after the 15 minutes of the hold of `KubePodNotReady`. The change keeps the 600 seconds that the issue requires and adds no compensating rule.
- The pods of the Workflow are selected by `workflows.argoproj.io/workflow=<name>` (`src/devops_cli/k8s/cluster_job_api.py:287-289`) and the Service role allows `list` on pods (`docs/CLUSTER.md:90`), so the read and the stop need no RBAC change.
- A probe of the pod name: `runner_job_name(RepoRef('dan-petty/homelab'), 1335)` prints `devops-cli-implement-homelab-1335-872835`; the 6 hex characters come from `RepoRef.adhoc_name`, and the suffix `-prepare-2628450268` is the template name and the node id of the step pod.

No compensating code is proposed.

## Existing Tool Considered

The alternatives check in the issue gives the verdict `none` and found no tool: the issue reports one pod that stayed not ready, and the searches found only debugging documents. The change extends the existing Argo `podGC`, the existing `implement_deadline.py` watch, `patch_workflow`, the Workflow admission policy and the report of the implement row. It adds no dependency and deletes no internal code.
