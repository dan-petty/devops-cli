# Change: Run each refine item in its own pod

Issue: #4568

## Why

Refine runs in the roadmap Service pod. A refine round took 390 s at p50 and 2,060 s at p99. A Service stop waits at most 600 s for the item in progress, so a longer item is cut and its work runs again (#4568, ADR 0049). Each refine item now runs as one Argo Workflow of WorkflowTemplate `roadmap-refine`. The Service selects the items and creates the units, makes no model call and does not wait.

## What Changes

- Add `devops roadmap refine --job-item <n>` (`src/devops_cli/commands/roadmap_jobs.py`, `src/devops_cli/roadmap/refine/refine_job.py`). It refines item `n` only when the rules of a refine round take it at the start of the pod. It exits 0, 1 or 75. Without `--source`, it clones the repository with `--filter=blob:none` into the data folder of the pod.
- Add WorkflowTemplate `k8s/devops/workflowtemplate-roadmap-refine.yaml`: one container that holds the model key and the App key, the mutex `refine-<owner>.<name>-<n>`, the semaphore `agent`, `activeDeadlineSeconds: 3600`, `ttlStrategy` of 3,600 s after a success and 691,200 s after a failure, and a retry of exit 75 only. The design says why the unit has one container (design.md, "One container").
- Add the Workflow builders of `roadmap-refine` to `src/devops_cli/k8s/cluster_job.py` and the submitters to `src/devops_cli/roadmap/refine_submit.py`: deterministic names from the repository, the item and the hash of what a person wrote, HTTP 409 recovery, and the delete of an ended unit before the create.
- Change the refine row and the scoped refine of a comment (`_run_refine_adapter`, `_refine_one` of `src/devops_cli/roadmap/run.py`) to select and submit. The Service makes no refine model call. The row keeps its clone, because the selection reads the file tree and the commit times of the cited paths.
- Add NetworkPolicy `searxng-refine-clients` (`k8s/devops/networkpolicy-research.yaml`) and the pod labels `valkey-client` and `browser-client`.
- Remove the carrier of the `stage_due` stamp: `JobOutcome.set_ready`, `_outcome_of_failure` and `CONST_ROADMAP_STAGE_DUE_STAMP`. The stamp itself went with #4565.
- Update `docs/CLUSTER.md`, `docs/roadmap/jobs.md`, `docs/roadmap/refine.md`, the command reference, and the specs `roadmap-refine-pods` (new), `searxng-service`, `roadmap-scoped-updates` and `refine-clone-commit-times` (modified).
- File #10265 for the three-phase shape (design.md, "One container").

## Impact

- Affected specs: `roadmap-refine-pods` (new), `searxng-service`, `roadmap-scoped-updates` and `refine-clone-commit-times` (modified).
- Affected code: `k8s/devops/workflowtemplate-roadmap-refine.yaml`, `k8s/devops/networkpolicy-research.yaml`, `k8s/devops/kustomization.yaml`, `src/devops_cli/k8s/cluster_job.py`, `src/devops_cli/roadmap/refine_submit.py`, `src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/roadmap/refine/refine_job.py`, `src/devops_cli/commands/roadmap_jobs.py`, `src/devops_cli/roadmap/run.py`.
- The change fits one pull request. The template, the policy, the option, the submitters and the dead code of the stamp edit the same roadmap and cluster files.

## Feasibility

The premise holds on `main` (checked 2026-12-16):

- Refine runs in the Service: `MODEL_ROWS` holds the row `refine` with `runner=_run_refine_adapter`, and the scoped refine of a comment is `_refine_one` (`src/devops_cli/roadmap/run.py`).
- The Role of `roadmap-service` has the rule `argoproj.io` `workflows` with `create`, `delete`, `get`, `list` and `patch` (`k8s/devops/roadmap-service/role.yaml:43-45`). The issue text that says the Role has none is out of date. The admission policy `roadmap-service-workflows` admits a `roadmap-*` template with `arguments` only.
- ConfigMap `roadmap-limits` holds `agent: "2"` (`k8s/devops/configmap-roadmap-limits.yaml:11`). The issue text that says it holds only `steward` is out of date.
- `kubectl get workflowtemplates -n devops` lists `roadmap-alternatives`, `roadmap-resolve`, `roadmap-split` and `roadmap-stage` and no `roadmap-refine`.
- The `stage_due` stamp is gone: `git grep -n "stage_due" -- src` finds a constant, three docstrings and no write (#4565). Only its carrier `set_ready` is left.
- `searxng-stage-clients` is gone. The searxng policies are `searxng-clients` and `searxng-alternatives-clients`.
- `plan_refine` already plans before it writes, and `RefineWriter` already writes one item at a time, so the unit reuses them with one item.
- The dependencies are met: #6592, #4564, #4563 and #5506 are closed.

## Existing Tool Considered

Argo Workflows (Apache-2.0, maintained, in use under ADR 0052) covers the pod, the mutex, the semaphore, the deadline, the TTL and the retry. The alternatives check of the issue gives the verdict `in-use`. The change builds only what the tool lacks: the template with the roadmap labels and keys, the submitters that name a unit from its input, and `--job-item`. The issue gives the cost: about 90,000 tokens and 4 hours to build, about 8,000 tokens a month to keep and about 15,000 tokens to fix. A plain Job from the CronJob `devops-cli-runner` is rejected, because ADR 0052 moves each job to a WorkflowTemplate.

The change deletes the in-process refine round of the Service (the model calls, `RefineWriter` and the writes of `_run_refine_adapter`) and the lane clone use of the scoped refine.
