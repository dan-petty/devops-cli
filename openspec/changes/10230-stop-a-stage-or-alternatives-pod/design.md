# Design

## Context

- See proposal.md - Why for the alert history and the goal. This design assumes the build of #10053 (change `10053-warning-alert-kubepodnotready`) merged: the watch `_stop_stuck_pod` of `src/devops_cli/roadmap/implement/implement_deadline.py`, called from `manage_deadlines` before the skip of a Workflow that has no running pod (`implement_deadline.py:201-202`), the annotation `CONST_ROADMAP_IMPLEMENT_ANNOTATION_POD_PENDING` (`roadmap.devops-cli/pod-pending`), the message `implement_deadline_pod_pending`, the `created` field of `JobPodSnapshot` (`src/devops_cli/k8s/cluster_job_api.py:151-155,183-195`) and the admission of the annotation on UPDATE (`k8s/devops/roadmap-service/admissionpolicy-workflows.yaml:65,68`).
- The stage round lists the stage Workflows of every repository, keeps those of its repository by the labels `roadmap.devops-cli/owner` and `roadmap.devops-cli/repo` (`stage_submit.py:392-393`, `_of_repo` at `:294-297`) and computes the running ones at `:396`. It reads no pod. The alternatives round returns before it lists the Workflows when it selects no item (`alternatives_submit.py:102-103`), then lists the alternatives Workflows, keeps those of its repository (`:107-108`, `_of_repo` at `:59-61`) and reads no pod.
- The annotations of the two Workflows are not those of an implement Workflow: `stage_workflow` sets `branch` and `worktree` (`src/devops_cli/k8s/cluster_job.py:221-224,392`) and `alternatives_workflow` sets `repository` (`:271,288`). `is_managed(job)` is true only for a Workflow that holds `roadmap.devops-cli/progress-at` (`implement_deadline.py:68-70`), which `implement_workflow` sets at creation (`cluster_job.py:471`) and the 2 other builders do not.
- The Service makes 4 kinds of Argo Workflow (`grep -rn "create_workflow(" src/devops_cli --include=*.py`): implement (`implement_submit.py:752`), intake (`intake_submit.py:65,96`), stage (`stage_submit.py:344`) and alternatives (`alternatives_submit.py:120`). #10053 covers the implement Workflow and this change covers the stage and alternatives Workflows.
- The Service role allows `patch` on workflows and `list` on pods (`k8s/devops/roadmap-service/role.yaml:45,49-50`). The policy admits an UPDATE that adds the pod-pending annotation and sets `spec.shutdown: Terminate` on a stage Workflow and on an alternatives Workflow once #10053 adds the annotation to its 2 lists (probe in proposal.md - Feasibility).

## Goals / Non-Goals

**Goals:**

- Stop a stage Workflow and an alternatives Workflow when one of its step pods stays in phase `Pending` or `Unknown` for the pending time of its row, with the one watch and the one annotation of #10053.
- Keep the implement row's behavior of #10053 as it is: the same 600 seconds, the same message, the same guards.
- Prove both with tests that run offline on the fake Kubernetes API.

**Non-Goals:**

- No change to the alert rule `KubePodNotReady` and its 15-minute hold, which are in dan-petty/homelab.
- No change to the row intervals of the `stage` and `alternatives` rows, so the stop comes at the first round at or after the pending time (see Risks).
- No change to the admission policy, to the WorkflowTemplates, to the recovery of an ended stage Workflow, to the retry rules of the alternatives row, and no new message.
- No watch for the `roadmap-intake` Workflow, which the issue does not name (see Workflow follow-up of the tasks).

## Decisions

### D1: One watch, with the pending time as an argument

The watch of #10053 becomes the public function `stop_pending_pod(api, job, moment, *, pending_seconds: int)` of `implement_deadline.py`, exported in `__all__`, and it compares the age of the pod with `pending_seconds` instead of the constant. The 3 rows call the same function: `manage_deadlines` gives `CONST_ROADMAP_IMPLEMENT_PENDING_POD_SECONDS` and keeps its 600 seconds, `run_stage_round` gives `CONST_ROADMAP_STAGE_PENDING_POD_SECONDS` and `run_alternatives_round` gives `CONST_ROADMAP_ALTERNATIVES_PENDING_POD_SECONDS`.

One function and one annotation mean one mechanism: the issue Goal forbids a second one, and no other module of the tree reads the phase of a pod of a stage or alternatives Workflow (`grep -n "job_pods" src/devops_cli/roadmap/stage/stage_submit.py src/devops_cli/roadmap/alternatives_submit.py` prints no line). The function keeps its docstring, with the phase set, the guards and the patch of #10053 unchanged.

### D2: The caller decides that the Service made the Workflow

`is_managed` is the marker of an implement unit: it reads `roadmap.devops-cli/progress-at`, which `implement_workflow` sets at creation (`cluster_job.py:471`) and `stage_workflow` and `alternatives_workflow` do not (`:221-224,288`). So the change moves that check out of the watch to its callers:

- `manage_deadlines` calls the watch only for a Workflow where `job.workflow and is_managed(job)` is true, before its skip of a Workflow with no running pod (`implement_deadline.py:201-202`), so the requirement of #10053 "A Workflow that the Service did not make" holds with no other change.
- `run_stage_round` and `run_alternatives_round` call the watch for the Workflows of `held`, which holds only the Workflows of their repository, selected by the owner and repository labels that the Service sets (`_of_repo`, `stage_submit.py:294-297`, `alternatives_submit.py:59-61`). A stage or alternatives Workflow that a person submits with no such label is not in `held` and the round does not touch it.

### D3: Where each round calls it

`run_stage_round` calls the watch for each running stage Workflow of `held`, right after `running` (`stage_submit.py:396`) and before the read of the stage round (`:400`), so a refused patch fails the round before its expensive read. `run_alternatives_round` calls it for each Workflow of `held`, right after `:108`.

In both rounds the stopped Workflow stays `RUNNING` in the snapshot of the round. So the stage round counts it in `running` (its slot of `:398` and `_busy(running)` of `:407`) and creates no second Workflow for the item in that round; the alternatives round keeps its `old.state is JobState.RUNNING` branch (`:115`), so it deletes nothing and its create of the same name gets HTTP 409. The next round sees the ended Workflow.

### D4: The annotation, the log line and the admission are those of #10053

The watch sets `roadmap.devops-cli/pod-pending` to the seconds since the creation of the pod and logs the Workflow, the phase and the seconds with `implement_deadline_pod_pending`, both as #10053 defines them. The change adds no message, so no documentation is generated (`devops docs generate`), and no annotation key, so the admission policy and its CEL test of #10053 stand. The CEL test (`tests/k8s/test_k8s_cluster_job.py:534`) gains an UPDATE of a stage Workflow and of an alternatives Workflow with `spec.shutdown = "Terminate"` and the annotation, which proves that the policy admits the patch of these 2 Workflow kinds and not only of an implement Workflow.

### D5: The pending time of the 2 rows is 900 seconds

`CONST_ROADMAP_STAGE_PENDING_POD_SECONDS = 900` and `CONST_ROADMAP_ALTERNATIVES_PENDING_POD_SECONDS = 900` in `src/devops_cli/config/constants.py`, beside the constants of #10053. 900 seconds is the 15 minutes of the issue Goal and of guideline T5 (`docs/guidelines/kubernetes.md:33`). The implement row keeps its 600 seconds: this change does not touch a threshold that #10053 set. The limit table `tests/roadmap/test_roadmap_limit_classes.py` names both as `kept`, with the hold of the alert and the interval of their row as the reason, as it names `CONST_ROADMAP_IMPLEMENT_PENDING_POD_SECONDS`.

## Rejected alternatives

- **Call `manage_deadlines` in the 2 rounds, with `roadmap.devops-cli/progress-at` on the stage and alternatives Workflows at creation.** `manage_deadlines` also runs its log watch (`implement_deadline.py:165-184`): it extends `spec.activeDeadlineSeconds` on progress and stops the Workflow with the annotation `stalled` after `roadmap.implement.deadline_stall_seconds` of unchanged log (`:180-183`). That would stop a stage plan that a long model call keeps silent, which the issue does not ask for, and the deadline it would extend is the 21600 s of `k8s/devops/workflowtemplate-stage.yaml:80`, above the 14400 s ceiling that the admission policy admits with `spec.activeDeadlineSeconds` on an UPDATE. `progress-at` also means the time of the last progress that the Service saw (`implement_deadline.py:21-24`), not the marker of a Workflow that the Service made.
- **A second watch for the 2 rows.** The issue Goal is to reuse the watch and the annotation of #10053 and to write no second mechanism; the alternatives check of the issue records the verdict `none`.
- **Stop the pod from the poll recovery instead of the rows.** The poll reads the pods of a check-out unit already (`checkout.py:490-493`), but it acts only on an item whose record holds a check-out, and neither an ended Workflow's check-out nor an alternatives item without a verdict is in that path. It would also add a second place that stops a unit.
- **Delete the Pending pod instead of stopping the Workflow.** The Service role allows no `delete` on pods (`k8s/devops/roadmap-service/role.yaml:49-50`: `list` only), and a pod deleted under a running Workflow makes the Workflow fail, which leaves the same item behind with no annotation for the report.
- **An exclusion of these pods in the alert rule.** The rule and its hold are in dan-petty/homelab, not in this tree; guideline T5 keeps the alert as the check (`docs/guidelines/kubernetes.md:33`).
- **A shorter row interval so that the stop falls inside the 15 minutes.** The issue asks for the stop only, and the row intervals serve the item selection. The gap is recorded under Risks and in an open question.

## Risks / Trade-offs

- **The stop comes at the first round at or after the pending time, and the row interval is longer than 15 minutes.** The `stage` row runs at `interval_minutes` 37 by default (`DEFAULT_ROADMAP_STAGE_INTERVAL_MINUTES`, `src/devops_cli/config/defaults.py:1149`) and at `backlog_interval_minutes: 4` only while its queue counts `backlog_threshold: 10` or more items (`k8s/devops/configmap.yaml:226-227`), so a stage pod created just after a round can stay `Pending` up to about 37.2 minutes (37 minutes plus the tick of 151 s, `docs/CLUSTER.md:96`). The `alternatives` row runs at `backlog_interval_minutes: 20` while its queue counts `backlog_threshold: 1` or more items (`configmap.yaml:297-298`) and at `interval_minutes` 239 by default (`DEFAULT_ROADMAP_ALTERNATIVES_INTERVAL_MINUTES`, `defaults.py:1036`), so up to about 22.5 minutes while its queue holds an item; the item of a running Workflow has no check and counts in that queue (`alternatives.py:1034-1035`). Both exceed the 15-minute hold of `KubePodNotReady` (`docs/guidelines/kubernetes.md:33`). The change keeps the 900 s of the issue and adds no compensating rule; the post-release read shows the actual times.
- **A stopped stage Workflow leaves the item under the existing eviction accounting.** The poll recovery classifies an ended stage Workflow with no exit code as `evicted` (`checkout.py:446-449`), which is free up to `CONST_ROADMAP_STAGE_FREE_EVICTIONS` and then `ci_infra` (`stage_submit.py:224-228`). So an item that no node can schedule gets at most 4 stage Workflows on one body before the wait of its class, and the alert stops firing for the pod of each stopped Workflow.
- **A stopped alternatives Workflow leaves no record and no count.** The item of a stopped alternatives Workflow is still eligible with no check (`src/devops_cli/roadmap/alternatives.py:1026-1035`, the `unchecked` list), so the next alternatives round deletes the ended Workflow and creates one of the same name for the same body (`alternatives_submit.py:112-124`). An item whose pod no node can schedule therefore gets one new Workflow and one new Pending pod each round, until its body or its state changes. Its pod stays Pending for up to about 22.5 minutes per round.
- **The alternatives round watches only in a round that selects an item.** The round returns before it lists the Workflows when `selection.selected` is empty (`alternatives_submit.py:102-103`), so an alternatives Workflow whose item is no longer eligible, such as a closed item, keeps its Pending pod until the Workflow deadline of 3600 s (`k8s/devops/workflowtemplate-roadmap-alternatives.yaml:55`). The item of a running Workflow has no check and is therefore selected (`alternatives.py:1034-1045`), so the common path does reach the watch.
- **A refused list of pods leaves the Pending pod for one more round.** `job_pods` raises `ClusterJobError`, the watch catches it, patches nothing and raises nothing (`implement_deadline.py` docstring of `manage_deadlines`); a refused patch raises and the round fails, as both round docstrings say.
- **The change reads the merged build of #10053 as its base.** The names `_stop_stuck_pod`, `CONST_ROADMAP_IMPLEMENT_PENDING_POD_SECONDS`, `CONST_ROADMAP_IMPLEMENT_ANNOTATION_POD_PENDING` and `implement_deadline_pod_pending` come from the plan of that change. Task 1.2 reads the merged code and the tasks use its names.

## Open Questions

- Should the alternatives row count the stops, as the stage row counts its evictions, so that an item whose pod no node can schedule waits after some rounds? The change adds no counter: the issue asks for the stop only.
- Should the `stage` and `alternatives` rows run the watch at a shorter interval than the row, as the implement row may in a future change? The change keeps the row intervals; the post-release read shows whether the stop lands inside the 15 minutes.
- The history of the alert in issue #10230 is a count of pods and not of the phases: a `devops-cli-stage-*` or `devops-cli-alternatives-*` pod that stayed not ready for a reason other than `Pending` is not in the Goal of this change.
