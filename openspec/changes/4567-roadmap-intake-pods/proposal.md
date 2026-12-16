# Change: Run intake and scoped intake in their own pods

Issue: #4567

## Why

Scoped intake waited for the one model slot of the roadmap Service process (64 s at p50, 194 s at p99) and queued in memory, so a rollout dropped queued updates and stopped batch passes (#4567). Each batch pass and each scoped pass now runs as one Argo Workflow of WorkflowTemplate `roadmap-intake`. The Service runs no intake selection and takes no `model_call_slot` for intake.

## What Changes

- Add `devops roadmap step intake --repo <owner/name> [--item <n>] [--limit <n>] [--dry-run]` (`src/devops_cli/roadmap/steps/intake.py`, `src/devops_cli/commands/roadmap_step_intake.py`). It needs no clone, writes one JSON result line, and exits 0, 1 or 75.
- Add WorkflowTemplate `k8s/devops/workflowtemplate-roadmap-intake.yaml` with `activeDeadlineSeconds: 900`, `command: [devops]`, the mutex `intake-{{workflow.parameters.repo}}`, the semaphore `triage` of ConfigMap `roadmap-limits`, and one container that holds the model key and the App key (see design.md, "One container").
- Add the Workflow builders of `roadmap-intake` in `src/devops_cli/k8s/cluster_job.py` and the submitters in `src/devops_cli/roadmap/intake_submit.py`: deterministic unit names, HTTP 409 recovery, and the hold check.
- Make the router create the unit for an `issues` `opened`, `edited` or `reopened` delivery (`src/devops_cli/server/routes/webhooks.py`). The create runs in a worker thread. The router records the delivery id only after the create succeeds or gets 409, and never during the maintenance pause or after a failed create. It writes no due key.
- Remove the intake row of `SCOPED_UPDATES` and the lane `intake` of `service_lanes()`. The row `intake` runs after `retitle` in the lane of `retitle`, and `_run_intake_adapter` only submits the batch unit when `_intake_due` is true. An edit of an issue wakes no other lane. `enqueue_scoped` and `_pending_scoped` stay for the other four scoped updates of ADR 0077.
- Write ADR 0077, which supersedes ADR 0009 and ADR 0017 and restates their rules that stay in force (#5233), and repoint each citation of ADR 0017 to it.
- Update `docs/roadmap/jobs.md`, `docs/roadmap/intake.md`, `docs/CLUSTER.md`, `docs/ROADMAP_WORKFLOW.md`, and the specs `roadmap-intake-pods` (new), `roadmap-scoped-updates` and `roadmap-intake-listing` (modified).

## Impact

- Affected specs: `roadmap-intake-pods` (new), `roadmap-scoped-updates` and `roadmap-intake-listing` (modified).
- Affected code: `k8s/devops/workflowtemplate-roadmap-intake.yaml`, `k8s/devops/kustomization.yaml`, `src/devops_cli/k8s/cluster_job.py`, `src/devops_cli/roadmap/steps/intake.py`, `src/devops_cli/roadmap/intake_submit.py`, `src/devops_cli/commands/roadmap_step_intake.py`, `src/devops_cli/commands/roadmap_step.py`, `src/devops_cli/roadmap/run.py`, `src/devops_cli/server/routes/webhooks.py`.
- The change fits one pull request. It touches one capability of the roadmap (the intake path) and its two callers, the router and the sweep.

## Feasibility

The premise holds. The proof of each part:

- WorkflowTemplate fields that a Workflow cannot hold: the admission policy `roadmap-service-workflows` admits only `workflowTemplateRef` and `arguments` (`k8s/devops/roadmap-service/admissionpolicy-workflows.yaml`), so the mutex, the semaphore and the deadline sit in the template.
- The semaphore key exists: `rg -n triage k8s/devops/configmap-roadmap-limits.yaml` gives `triage: "1"`.
- The Role of `roadmap-service` allows `create` on `workflows` (#6592), and the existing templates `roadmap-split` and `roadmap-brain` run with the labels `app.kubernetes.io/name: devops-cli-job` and `valkey-client: "true"` that the network policies and the Valkey ACL user `sweep` admit.
- A step with no shell needs no three phases: `build_agent` of the Jev proposal passes no `tools` or `toolsets` (`src/devops_cli/roadmap/intake/intake_jev.py:369`), and the other model calls are `chat_structured` and `decide`, which take no tool (`src/devops_cli/roadmap/intake/intake_model.py:206`, `src/devops_cli/roadmap/steps/premise.py:392`).
- `uv run devops roadmap step intake --help` lists `--repo`, `--item`, `--limit` and `--dry-run`.

## Existing Tool Considered

Argo Workflows (Apache-2.0, maintained, in use under ADR 0052) covers the pod, the mutex, the semaphore, the deadline and the retry. The router creates the Workflow through the Kubernetes API, as ADR 0049 chooses. Argo Events and WorkflowEventBinding are rejected there: each is a second receiver, and the second needs argo-server with a public route. The change builds only what the tool lacks: the router target that names the unit from the issue, the `_intake_due` rule for the sweep, and the intake record rules of ADR 0077. The issue gives the cost: about 120,000 tokens and 6 hours to build, about 10,000 tokens a month to keep, and about 20,000 tokens to fix.

The change deletes `_SCOPED_INTAKE`, `_intake_one`, `_apply_round`, `_restore_reopened_statuses` of `src/devops_cli/roadmap/run.py`, the intake lane of the Service, the edit wake of `scoped_update_wakes_lanes`, and the tests of those.
