# Proposal: stop a stage or alternatives pod that stays Pending (#10230)

## Why

The alert `KubePodNotReady` fires for a pod that stays not ready for 15 minutes, and guideline T5 keeps it as the check for a pod that stays `Pending` (`docs/guidelines/kubernetes.md:33`). Its 14-day history in issue #10230 holds 14 `devops-cli-stage-*` pods and 2 `devops-cli-alternatives-*` pods.

The build of #10053 stops an implement Workflow when a step pod stays in phase `Pending` or `Unknown` for 600 seconds (change `10053-warning-alert-kubepodnotready`). It covers the implement Workflow only: neither the stage round nor the alternatives round reads a pod (`grep -n "job_pods\|Pending" src/devops_cli/roadmap/stage/stage_submit.py src/devops_cli/roadmap/alternatives_submit.py` prints no line and exits 1). A pod of a stage or alternatives Workflow that no node can schedule stays `Pending` until the Workflow deadline: 21600 s for `roadmap-stage` (`k8s/devops/workflowtemplate-stage.yaml:80`) and 3600 s for `roadmap-alternatives` (`k8s/devops/workflowtemplate-roadmap-alternatives.yaml:55`). The alert fires on every pod of the history.

## What Changes

The two rounds that the issue names call the Pending-pod watch and the annotation that the build of #10053 adds, and write no second mechanism:

- The watch of #10053 becomes the public `stop_pending_pod` of `src/devops_cli/roadmap/implement/implement_deadline.py` and takes the pending time as an argument. The implement row keeps its 600 seconds; the stage and the alternatives rows give 900 seconds, the 15 minutes of the issue.
- `run_stage_round` (`src/devops_cli/roadmap/stage/stage_submit.py`) calls it for each running stage Workflow of its repository, and `run_alternatives_round` (`src/devops_cli/roadmap/alternatives_submit.py`) for each alternatives Workflow that the round lists.
- Two constants hold the pending time of the two rows: `CONST_ROADMAP_STAGE_PENDING_POD_SECONDS` and `CONST_ROADMAP_ALTERNATIVES_PENDING_POD_SECONDS`. The limit table names both.

No new controller, no new WorkflowTemplate, no new annotation, no new message and no change to the admission policy: `roadmap.devops-cli/pod-pending`, its admission on UPDATE, its log line and its constant come from #10053.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-stage/job`: a new requirement stops a stage Workflow whose step pod stays `Pending` or `Unknown` for the pending time of the stage row, and a new requirement names the post-release read of the alert history.
- `roadmap-alternatives/run`: a new requirement stops an alternatives Workflow whose step pod stays `Pending` or `Unknown` for the pending time of the alternatives row.

## Impact

- `src/devops_cli/roadmap/implement/implement_deadline.py`: the watch of #10053 becomes public, takes the pending time, and leaves the check that the Service made the Workflow to its 3 callers.
- `src/devops_cli/roadmap/stage/stage_submit.py` and `src/devops_cli/roadmap/alternatives_submit.py`: one call in each round.
- `src/devops_cli/config/constants.py`: 2 constants.
- `tests/roadmap/stage/test_roadmap_stage_submit.py` and `tests/roadmap/test_roadmap_alternatives_pod.py`: the stop of each row.
- `tests/roadmap/test_roadmap_limit_classes.py`: the 2 constants.
- `tests/k8s/test_k8s_cluster_job.py`: the admission policy admits the patch of a stage Workflow and of an alternatives Workflow.
- `docs/CLUSTER.md`: the stage and the alternatives rows.

No command, no option and no message changes. The change needs the build of #10053 merged, because the watch, the annotation, the message and the admission all come from it. Fits one pull request.

## Feasibility

Confirmed against the source and probes at devops-cli 0.371.2 (commit d66fad8ae).

- Neither round reads a pod: `grep -n "job_pods\|Pending\|manage_deadlines" src/devops_cli/roadmap/stage/stage_submit.py src/devops_cli/roadmap/alternatives_submit.py` prints no line and exits 1. The stage round lists the Workflows (`stage_submit.py:392`), selects those of its repository by the owner and repository labels (`_of_repo`, `:294-297`), and reads no pod. The alternatives round lists its Workflows (`alternatives_submit.py:107`) with the same filter (`_of_repo`, `:59-61`).
- The base of the change is the merged build of #10053. That build is not in this checkout: `ls openspec/changes openspec/changes/archive` holds no `10053-warning-alert-kubepodnotready` and `grep -rn "10053" openspec/ docs/` prints no line. The symbol names in this plan come from the plan of that change (`openspec/changes/10053-warning-alert-kubepodnotready`: `_stop_stuck_pod`, `CONST_ROADMAP_IMPLEMENT_PENDING_POD_SECONDS`, `CONST_ROADMAP_IMPLEMENT_ANNOTATION_POD_PENDING`, `implement_deadline_pod_pending`), and task 1.2 reads the merged code before it edits it.
- The Service makes 4 kinds of Argo Workflow: `grep -rn "create_workflow(" src/devops_cli --include=*.py` prints the calls of `implement_submit.py:752`, `intake_submit.py:65`, `intake_submit.py:96`, `stage_submit.py:344` and `alternatives_submit.py:120`. The issue names the stage and the alternatives Workflows, and #10053 covers the implement Workflow. The `roadmap-intake` Workflow has no Pending-pod watch either and the issue does not name it (see Workflow follow-up).
- The API allows what the stop needs: `patch` on `argoproj.io/workflows` (`k8s/devops/roadmap-service/role.yaml:45`) and `list` on pods (`:49-50`).
- The admission policy admits the patch once #10053 adds its annotation. A probe added `roadmap.devops-cli/pod-pending` to the 2 annotation lists of `k8s/devops/roadmap-service/admissionpolicy-workflows.yaml:65,68`, as the plan of #10053 sets it, and evaluated the 3 expressions with celpy over the objects that `stage_workflow(...)` (`src/devops_cli/k8s/cluster_job.py:392`) and `alternatives_workflow(...)` (`:271`) return: CREATE admitted `True` for both, and UPDATE with `spec.shutdown = "Terminate"` and `roadmap.devops-cli/pod-pending = "900"` admitted `True` for both. The policy and its CEL test need no change here.
- The pods of a Workflow are in reach: `api.job_pods(name, workflow=True)` selects by the label `workflows.argoproj.io/workflow=<name>` (`src/devops_cli/k8s/cluster_job_api.py:287-289,738-748`), which Argo sets on a step pod.
- The creation time that the pending time reads is the `created` field that #10053 adds to `JobPodSnapshot` (`src/devops_cli/k8s/cluster_job_api.py:151-155,183-195`).
- The rows that call the watch: the `stage` row runs at `interval_minutes` 37 by default (`DEFAULT_ROADMAP_STAGE_INTERVAL_MINUTES`, `src/devops_cli/config/defaults.py:1149`) and at `backlog_interval_minutes: 4` while it counts `backlog_threshold: 10` or more items (`k8s/devops/configmap.yaml:226-227`); the `alternatives` row runs at `interval_minutes` 239 by default (`DEFAULT_ROADMAP_ALTERNATIVES_INTERVAL_MINUTES`, `defaults.py:1036`) and at `backlog_interval_minutes: 20` while it counts `backlog_threshold: 1` or more items (`configmap.yaml:297-298`). A due row starts at a tick of 151 s (`docs/CLUSTER.md:96`).

No compensating code is proposed.

## Existing Tool Considered

The alternatives check of 2026-12-16 in issue #10230 records the verdict `none`: 10 searches found no open, maintained tool that stops an Argo Workflow when its pod stays `Pending` (sources: the Docker Hub pages of `bitnamicharts/argo-workflows`, `dhi/argo-workflow-controller` and `dhi/argocli`). ADR 0052 rejects a cluster-wide controller, and the issue asks to reuse the watch and the annotation of #10053.

The change builds no mechanism: it calls the one function of #10053 from 2 more rounds. Its cost is 1 argument on that function, 2 constants, 1 call in each round, and the tests and the document line of the two calls. It adds no dependency and deletes no internal code.
