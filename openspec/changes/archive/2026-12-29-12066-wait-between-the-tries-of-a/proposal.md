# Proposal: #12066

## Why

A step in `k8s/devops` ends with exit code 75 to ask for a later try, for example when Valkey or GitHub does not answer for a short time. #12066 reports that 16 templates in 15 WorkflowTemplates set `retryStrategy` with no `backoff`, so Argo starts the next try at once and four tries cover about one minute. The issue data from the controller log of 2026-12-19 to 2026-12-29 shows 7 of 38 Workflows with no `backoff` failed all four tries, with the failed tries 60 to 89 s apart, while 14 Workflows with a 30 s backoff and factor 2 had no failure of all tries. A daily run then waits one day for its next start.

## What Changes

- Add `retryStrategy.backoff` with `duration: 30s` and `factor: "2"` to the 16 templates of 15 WorkflowTemplates that set `retryStrategy` with no `backoff`: `grade-check`, `outcome-fit`, `project-review`, `roadmap-alternatives`, `roadmap-brain` (`brain-daily`), `roadmap-brain-weekly`, `roadmap-docs`, `roadmap-intake` (`intake-scoped` and `intake-batch`), `roadmap-metrics`, `roadmap-refine`, `roadmap-resolve`, `roadmap-split`, `roadmap-sweep`, `roadmap-task` and `roadmap-usage-errors`. Keep each `limit` and `expression`.
- Keep the `activeDeadlineSeconds` of each WorkflowTemplate and the schedule of each CronWorkflow or Service row. The plan checks that the 210 s of waits for `limit: "3"` (and 90 s for `limit: "2"`) fit below each deadline and start interval.
- Use the repository proof commands, not a pytest test that reads the manifests: `docs/TESTING.md:61-67` forbids a test that asserts a manifest value. The proof is the render census command, `kubeconform`, `argo-lint`, `uv run devops k8s lint k8s/devops` and the live read after the rollout. This is a manifest change, so it carries a spec delta for `argo-workflow-templates`.
- Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `argo-workflow-templates`: each template with a `retryStrategy` waits 30 s with factor 2 between exit-75 tries; the waits fit each deadline and start interval; the changed manifests pass kubeconform and the k8s lint; an agent reads the live templates after the rollout.

## Impact

- Changed manifests (15): `k8s/devops/workflowtemplate-grade-check.yaml`, `k8s/devops/workflowtemplate-outcome-fit.yaml`, `k8s/devops/workflowtemplate-project-review.yaml`, `k8s/devops/workflowtemplate-roadmap-alternatives.yaml`, `k8s/devops/workflowtemplate-roadmap-brain.yaml`, `k8s/devops/workflowtemplate-roadmap-brain-weekly.yaml`, `k8s/devops/workflowtemplate-roadmap-docs.yaml`, `k8s/devops/workflowtemplate-roadmap-intake.yaml`, `k8s/devops/workflowtemplate-roadmap-metrics.yaml`, `k8s/devops/workflowtemplate-roadmap-refine.yaml`, `k8s/devops/workflowtemplate-roadmap-resolve.yaml`, `k8s/devops/workflowtemplate-roadmap-split.yaml`, `k8s/devops/workflowtemplate-roadmap-sweep.yaml`, `k8s/devops/workflowtemplate-roadmap-task.yaml`, `k8s/devops/workflowtemplate-roadmap-usage-errors.yaml`.
- No change to source, tests, documents or dependencies. The proposed test `tests/k8s/test_workflowtemplate_retry_backoff.py` of the issue design is not built because `docs/TESTING.md:61-67` and the `openspec/config.yaml` spec rule forbid a test of manifest values.
- No change to `activeDeadlineSeconds`, CronWorkflow schedules or Service row intervals. No new hook, because standard tools and the render command cover the check.

## Feasibility

**Premise verdict:** holds

- The census command `kubectl kustomize k8s/devops | yq -o=json '.' | jq -r 'select(.kind == "WorkflowTemplate") | .metadata.name as $n | .spec.templates[]? | select(.retryStrategy and (.retryStrategy.backoff == null)) | "\($n)/\(.name)"'` on the base prints 16 lines: `grade-check/grade-check`, `outcome-fit/outcome-fit`, `project-review/due-review`, `roadmap-alternatives/alternatives`, `roadmap-brain/brain-daily`, `roadmap-brain-weekly/brain-weekly`, `roadmap-docs/run-step`, `roadmap-intake/intake-scoped`, `roadmap-intake/intake-batch`, `roadmap-metrics/metrics`, `roadmap-refine/refine`, `roadmap-resolve/resolve`, `roadmap-split/split`, `roadmap-sweep/sweep`, `roadmap-task/task` and `roadmap-usage-errors/usage-errors`. This confirms 16 templates in 15 WorkflowTemplates. The render holds 21 templates with a `retryStrategy` in 18 WorkflowTemplates; the other 5 (`rag-ingest/ingest`, `roadmap-implement/prepare|agent|publish`, `roadmap-stage/stage`) set `backoff`.
- The native field already runs in the cluster: `roadmap-stage` sets `limit: "2"`, `backoff.duration: 30s` and `backoff.factor: "2"` (`k8s/devops/workflowtemplate-stage.yaml:177-183`); `roadmap-implement` sets the same with `limit: "3"` (`k8s/devops/workflowtemplate-roadmap-implement.yaml:145-150`, `:283-288`, `:458-463`); `rag-ingest` sets it with `maxDuration: "10m"` (`k8s/devops/workflowtemplate-rag-ingest.yaml:48-55`). `uv run pre-commit run argo-lint --hook-stage manual --all-files` passes on the base with Argo CLI `v4.1.8`.
- Deadline and start interval check: the smallest `activeDeadlineSeconds` of the retry templates is 600 s (`k8s/devops/workflowtemplate-roadmap-metrics.yaml:20`, `k8s/devops/workflowtemplate-roadmap-sweep.yaml:42`), above the 210 s of `limit: "3"`. Among the 16 changed templates, the smallest start interval is 300 s (`k8s/devops/cronworkflow-roadmap-sweep.yaml:14`); the Service row intervals are 1740 s for `intake`, 420 s for `refine`, 1200 s for `alternatives` and 300 s for `task` (the 3-minute due interval is read only during the 5-minute sweep; `src/devops_cli/roadmap/run.py:1107-1112`, `src/devops_cli/config/defaults.py:1130`, and `submit_task` refuses a new Workflow while one runs at `src/devops_cli/roadmap/task_submit.py:79-81`). The existing `rag-ingest` CronWorkflow runs every 180 s, below its 210 s of waits, but it sets `concurrencyPolicy: Forbid` (`k8s/devops/cronworkflow-rag-ingest.yaml:12`), as every CronWorkflow does, so no late try meets the next run. So the plan changes no deadline or schedule.
- Not confirmed in the plan: the live cluster after the rollout, because this checkout has no cluster read. The post-merge live check runs then.

## Existing Tool Considered

Argo Workflows (`retryStrategy.backoff`; Apache-2.0) covers the need. The alternatives check of 2026-12-29 in #12066 gives the verdict `covers`, and the engine already runs in the cluster (ADR 0052). The field gives the wait between tries with no new code, and three templates of the repository already use `duration: 30s` and `factor: "2"`. This change adds only that field to the 16 templates. It deletes no internal code.
