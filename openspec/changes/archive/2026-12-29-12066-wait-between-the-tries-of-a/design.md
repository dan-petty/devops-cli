# Design

## Context

See `proposal.md` - Why. The base render holds 21 templates with a `retryStrategy` in 18 WorkflowTemplates. 16 templates in 15 WorkflowTemplates have no `backoff`; the census command in the proposal prints those 16 lines. The other 5 templates already set `backoff`: `roadmap-implement/prepare`, `agent` and `publish` (`k8s/devops/workflowtemplate-roadmap-implement.yaml:145-150`, `:283-288`, `:458-463`), `roadmap-stage/stage` (`k8s/devops/workflowtemplate-stage.yaml:177-183`) and `rag-ingest/ingest` (`k8s/devops/workflowtemplate-rag-ingest.yaml:48-55`). They use `duration: 30s` and `factor: "2"`; only `rag-ingest` also sets `maxDuration: "10m"`.

Argo Workflows reads `retryStrategy.backoff` as the wait between retries of a template (`docs/guidelines/agentic-jobs.md:52`; ADR 0052). With `limit: "3"` the waits before tries 2, 3 and 4 are 30 s, 60 s and 120 s, 210 s in total. With `limit: "2"` the waits are 30 s and 60 s, 90 s in total. The WorkflowTemplate admission policy caps `activeDeadlineSeconds` at 14400 (`k8s/devops/roadmap-service/admissionpolicy-workflows.yaml:57`; `docs/CLUSTER.md:94`).

## Goals / Non-Goals

**Goals:**

- Give each of the 16 templates the native `retryStrategy.backoff` with `duration: 30s` and `factor: "2"`.
- Keep each `limit`, `expression`, `activeDeadlineSeconds` and start schedule unchanged, because each value fits or serializes the waits.
- Prove the manifests with the repository's validator commands and a post-merge live read.

**Non-Goals:**

- Add or change a pytest test of a manifest value.
- Change the retry limit, the retry expression, the step commands or any source code.
- Change `docs/CLUSTER.md` or another document; no existing statement becomes wrong.
- Add a dependency, a hook or a Kubernetes object.

## Decisions

### D1: Add the field with the values of the existing templates

Add this block under `retryStrategy` of the 16 templates, in the form of `roadmap-stage` and `roadmap-implement`:

```yaml
        backoff:
          duration: 30s
          factor: "2"
```

The 15 files and 16 templates are:

- `k8s/devops/workflowtemplate-grade-check.yaml`: `grade-check` (`:53-55`)
- `k8s/devops/workflowtemplate-outcome-fit.yaml`: `outcome-fit` (`:52-54`)
- `k8s/devops/workflowtemplate-project-review.yaml`: `due-review` (`:67-69`)
- `k8s/devops/workflowtemplate-roadmap-alternatives.yaml`: `alternatives` (`:101-106`)
- `k8s/devops/workflowtemplate-roadmap-brain.yaml`: `brain-daily` (`:70-72`)
- `k8s/devops/workflowtemplate-roadmap-brain-weekly.yaml`: `brain-weekly` (`:59-61`)
- `k8s/devops/workflowtemplate-roadmap-docs.yaml`: `run-step` (`:137-139`)
- `k8s/devops/workflowtemplate-roadmap-intake.yaml`: `intake-scoped` (`:108-110`) and `intake-batch` (`:214-216`)
- `k8s/devops/workflowtemplate-roadmap-metrics.yaml`: `metrics` (`:50-52`)
- `k8s/devops/workflowtemplate-roadmap-refine.yaml`: `refine` (`:94-97`)
- `k8s/devops/workflowtemplate-roadmap-resolve.yaml`: `resolve` (`:70-75`)
- `k8s/devops/workflowtemplate-roadmap-split.yaml`: `split` (`:63-65`)
- `k8s/devops/workflowtemplate-roadmap-sweep.yaml`: `sweep` (`:72-74`)
- `k8s/devops/workflowtemplate-roadmap-task.yaml`: `task` (`:89-91`)
- `k8s/devops/workflowtemplate-roadmap-usage-errors.yaml`: `usage-errors` (`:57-59`)

Keep each `limit` and `expression` as they are. Keep the existing 5 templates unchanged.

### D2: Keep the deadline and the schedule, because each one fits or forbids overlap

The smallest `activeDeadlineSeconds` of the 21 retry templates is 600 s (`k8s/devops/workflowtemplate-roadmap-metrics.yaml:20`, `k8s/devops/workflowtemplate-roadmap-sweep.yaml:42`), above 210 s. The table gives the total waits, the deadline and the start interval of each of the 16 changed templates.

| WorkflowTemplate | Retry template(s) | Wait | `activeDeadlineSeconds` | Start interval |
| :--- | :--- | ---: | ---: | :--- |
| `grade-check` | `grade-check` (3) | 210 s | 1800 | 21600 s, `cronworkflow-grade-check.yaml:12` |
| `outcome-fit` | `outcome-fit` (3) | 210 s | 1800 | 604800 s, `cronworkflow-outcome-fit.yaml:12` |
| `project-review` | `due-review` (3) | 210 s | 1800 | 3600 s, `cronworkflow-project-review.yaml:13` |
| `roadmap-alternatives` | `alternatives` (3) | 210 s | 3600 | 1200 s, row backlog 20 min at `k8s/devops/configmap.yaml:327` |
| `roadmap-brain` | `brain-daily` (3) | 210 s | 3000 | 86400 s, `cronworkflow-brain-daily.yaml:15` |
| `roadmap-brain-weekly` | `brain-weekly` (3) | 210 s | 3600 | 604800 s, `cronworkflow-brain-weekly.yaml:15` |
| `roadmap-docs` | `run-step` (3) | 210 s | 7200 | 86400 s, `cronworkflow-roadmap-pages-health.yaml:14` |
| `roadmap-intake` | `intake-scoped`, `intake-batch` (3) | 210 s | 900 | 1740 s, row default 29 min at `src/devops_cli/config/defaults.py:939` |
| `roadmap-metrics` | `metrics` (3) | 210 s | 600 | 900 s, `cronworkflow-roadmap-metrics.yaml:15` |
| `roadmap-refine` | `refine` (3) | 210 s | 3600 | 420 s, row backlog 7 min at `k8s/devops/configmap.yaml:284` |
| `roadmap-resolve` | `resolve` (3) | 210 s | 3600 | 14400 s, `cronworkflow-roadmap-resolve.yaml:14` |
| `roadmap-split` | `split` (3) | 210 s | 3000 | 21600 s, `cronworkflow-roadmap-split.yaml:14` |
| `roadmap-sweep` | `sweep` (3) | 210 s | 600 | 300 s, `cronworkflow-roadmap-sweep.yaml:14` |
| `roadmap-task` | `task` (3) | 210 s | 3600 | 300 s, sweep cadence; row due interval 180 s at `src/devops_cli/roadmap/run.py:1109` |
| `roadmap-usage-errors` | `usage-errors` (3) | 210 s | 1800 | 86400 s, `cronworkflow-roadmap-usage-errors.yaml:14` |

For `roadmap-intake`, the two steps are in one `when`-selected step list (`k8s/devops/workflowtemplate-roadmap-intake.yaml:80-88`), so a run uses one of them. The `task` row has a 180 s due interval from `DEFAULT_ROADMAP_WATCH_INTERVAL_MINUTES` (`src/devops_cli/config/defaults.py:1130`) but the sweep CronWorkflow starts the sweep every 300 s, and `submit_task` returns `existed` while any task Workflow of the repository runs (`src/devops_cli/roadmap/task_submit.py:79-81`). So a task run starts at most every 300 s, above 210 s.

The existing `rag-ingest` CronWorkflow runs every 180 s (`k8s/devops/cronworkflow-rag-ingest.yaml:11`), below its 210 s of waits, and sets `concurrencyPolicy: Forbid` (`:12`). Every CronWorkflow of `k8s/devops` sets that policy. The existing `roadmap-stage` has a 90 s wait with `limit: "2"` and starts at the stage row interval (37 min default, 4 min backlog at `k8s/devops/configmap.yaml:263`). No deadline or schedule changes.

### D3: Prove the manifests with commands, without a manifest test

`docs/TESTING.md:61-67` says that no test asserts a value of a manifest and that a scenario of a manifest names a validator command or a live check as its proof. The `openspec/config.yaml` spec rule repeats this. So the proposed `tests/k8s/test_workflowtemplate_retry_backoff.py` is not built. The proofs are:

- The render census command in the spec returns `true` and exits 0, and prints no template line.
- `uv run pre-commit run kubeconform --hook-stage manual --all-files` and `uv run pre-commit run argo-lint --hook-stage manual --all-files` validate the rendered base and the Argo objects.
- `uv run devops k8s lint k8s/devops` validates the kustomize render with kube-linter.
- The post-merge live command reads the live WorkflowTemplates in namespace `devops`.

No new hook is added: `docs/TESTING.md:76` says a check that no standard tool expresses is not built, and the standard validators plus the render command cover the form.

### D4: Read the live templates after the sync

The last task bullet names the live command of the issue and asks an agent to post its output in one comment on #12066 at earliest 1 hour and at latest 7 days after the merge. The 1-hour lower bound gives Argo CD time to sync Application `devops`; the 7-day upper bound is inside the retention of a service workflow.

## Rejected alternatives

- **Add `tests/k8s/test_workflowtemplate_retry_backoff.py` that reads the manifests.** The issue design names it. `docs/TESTING.md:61-67` forbids a test that asserts a manifest value, and the `openspec/config.yaml` spec rule refuses a scenario that names such a test. A manifest change gets a validator command or a live check, not a pytest test.
- **Wait inside each step command.** The engine gives the wait in `retryStrategy.backoff`, and three templates already use it (`k8s/devops/workflowtemplate-stage.yaml:177-183`, `k8s/devops/workflowtemplate-roadmap-implement.yaml:145-150`, `k8s/devops/workflowtemplate-rag-ingest.yaml:48-55`). A wait in code holds a pod open and adds code for a field that Argo reads.
- **Shorten the wait to 15 s or raise the deadlines and schedules.** The issue asks for about 4 minutes of outage coverage, and 30 s with factor 2 gives 210 s across 3 retries. The smallest deadline is 600 s (`k8s/devops/workflowtemplate-roadmap-metrics.yaml:20`, `k8s/devops/workflowtemplate-roadmap-sweep.yaml:42`), the smallest interval of the 16 changed templates is 300 s (`k8s/devops/cronworkflow-roadmap-sweep.yaml:14`), and the existing `rag-ingest` CronWorkflow forbids overlap (`k8s/devops/cronworkflow-rag-ingest.yaml:12`). Shorter waits cut the outage window and need no schedule or deadline edit.
- **Raise the `task` row interval to 240 s.** The row due interval is 180 s (`src/devops_cli/roadmap/run.py:1109`, `src/devops_cli/config/defaults.py:1130`), but the sweep CronWorkflow starts a sweep every 300 s and `submit_task` refuses a new Workflow while one runs (`src/devops_cli/roadmap/task_submit.py:79-81`). A due interval is read only at a sweep, so no second task Workflow starts before 300 s and no late try meets the next run.
- **Add `maxDuration: "10m"` to all 16 templates.** `limit: "3"` caps the third wait at 120 s, so the cap of `maxDuration` never takes effect. The two templates named in the issue (`roadmap-stage`, `roadmap-implement`) set only `duration` and `factor`.

## Risks / Trade-offs

- **Deadline budget.** The 210 s of waits comes out of the same `activeDeadlineSeconds`. The smallest deadline is 600 s, leaving 390 s for four attempts; the issue data shows four tries with no backoff span 60 to 89 s. The live read after the merge confirms the templates, not the runtime span.
- **Task row interval.** The 180 s due interval is below 210 s; the 300 s sweep cadence and the running guard keep starts apart. If the sweep schedule drops below 210 s or the guard is removed, the task row needs its own interval of 240 s or more.
- **Rollout timing.** The live check reads the cluster only after Argo CD syncs `k8s/devops`. It runs as a post-merge agent task, not in this pull request.

## Open Questions

None.
