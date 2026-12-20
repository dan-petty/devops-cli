# Proposal

## Why

`devops brain add` and `devops brain update` write a pending proposal, and no production code decides it: `accept_proposals` has no caller outside `tests/roadmap/test_brain_proposals.py` (`grep -rn --include="*.py" "accept_proposals" src/` on 0.397.1 prints only `src/devops_cli/roadmap/brain_proposals.py:5`, `:242` and `:264`). The daily run `brain-daily` returns before every step in `plan` mode (`src/devops_cli/roadmap/brain_upkeep.py:588-592`) and runs no proposals step in `on` mode, so a pending proposal waits until its 45-day field TTL ends and no accepted insight becomes a durable entry. The durable writer and the pending store of #9691 (closed) are in place; the daily caller is the missing half that issue #9640 asks for.

## What Changes

- Add a `proposals` step to the daily run, between `repair` and `consolidate`, with a `proposals_fn` seam beside `repair_fn`, `consolidate_fn` and `evaluate_fn`. In `on` mode it calls `accept_proposals` for the repository scope and the owner scope, so each pending `add` or `update` proposal becomes an accepted entry or a refusal with its reason in the ids-only `brain_accept` log line. In `plan` mode it plans each pending proposal and writes `planned_at`, `planned_verdict`, `planned_support` and `planned_rev` into the pending record with `HSETEX ... KEEPTTL`, and plans the record again only when its rev or its support changes.
- Run `repair` in full in `plan` mode, because it writes only derived data; run `consolidate` and `evaluate` in `plan` mode over the durable entries and write their verdicts to the run log only. A run in `plan` mode no longer returns before the steps, and records result `planned` instead of `ok`.
- Make the `proposals` step a soft miss: a store that does not answer logs one warning, writes no decision, leaves the pending proposal for the next run, and the daily run exits 0.
- Make the `consolidate` step read the `brain-entries` hash at run time, embed each entry with the run's embedder, select the 5 nearest unlabelled pairs by cosine and send them to the review seam. Make the `evaluate` step read the `brain-entries` hash at run time and score up to 300 entries.
- Write one `brain_daily` result line per repository run with outcome `applied` in `on` mode, `planned` in `plan` mode and `failed` when a step fails, with the work counts `proposals_accepted`, `proposals_refused`, `entries_scored` and `cases_recorded`. Mode `off` writes no line.
- Replace the `--repo` option of `devops roadmap brain daily` with `--all-scopes`, which runs the daily step for each repository of `service.repos` and the proposals step for the owner scope. Keep `--repo` on the other three subcommands.
- Move the `brain-daily` CronWorkflow schedule to `45 20 * * *` UTC and change the `roadmap-brain` WorkflowTemplate daily args from `--repo dan-petty/devops-cli` to `--all-scopes`.
- Add the `proposals` task to the brain task metrics: its four `(task, result)` pairs, a last-success gauge for `proposals`, the `planned` result for every daily task, and a last-success timestamp for a `planned` run. Add the counter `devops_cli_brain_proposals_total{outcome}` in `on` and `plan` modes.
- Make `BrainTaskLate` batch-safe (`max_over_time(...[30h])` plus one `absent_over_time` rule for each of the 5 daily tasks), let `BrainTaskFailing` accept result `planned`, and add the alert `BrainCapRefusals` on `increase(devops_cli_brain_proposals_total{outcome="refused_cap"}[1d]) > 0`. Update the promtool fixtures, `k8s/README.md` runbook rows and the product-monitoring-content spec.
- Update the three copies of `.agents/skills/project-brain/SKILL.md`, `SECURITY.md` rules 13, 14 and 17, `docs/ROADMAP_WORKFLOW.md`, `docs/roadmap/jobs.md`, `docs/ROUTINE_TASKS.md`, and regenerate `docs/CLI_REFERENCE.md`, `docs/TELEMETRY.md` and `docs/roadmap/job-success.md`.

**BREAKING**: the `--repo` option of `devops roadmap brain daily` is removed in favour of `--all-scopes`; a scheduled run no longer takes a repository argument. The `devops roadmap brain daily` schedule moves from 02:30 to 20:45 UTC.

## Capabilities

### New Capabilities

None. Every requirement belongs to a capability that already exists.

### Modified Capabilities

- `project-brain/upkeep`: the daily task sequence and bounds, the mode gate of the daily command, the consolidate and evaluate rules, the transaction/audit/instrument requirement, the command group and the Workflow manifests change; the proposals step, the plan-mode planned fields, the soft miss, the result line, the all-scopes command and the run-time entry read are added.
- `metric-instruments`: the brain task run counter and last-success gauge requirements change for the `proposals` task and the `planned` result; a new requirement declares `devops_cli_brain_proposals_total`.
- `product-monitoring-content`: the `project-brain` alert group requirement, the `BrainTaskLate` text requirement and the runbook rows change for the batch-safe `BrainTaskLate`, the `planned` result and `BrainCapRefusals`.

## Impact

- Code: `src/devops_cli/roadmap/brain_upkeep.py`, `src/devops_cli/roadmap/brain_proposals.py`, `src/devops_cli/roadmap/brain_audit.py`, `src/devops_cli/roadmap/job_result.py`, `src/devops_cli/commands/roadmap_brain.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/telemetry/instruments.py`.
- Manifests: `k8s/devops/cronworkflow-brain-daily.yaml`, `k8s/devops/workflowtemplate-roadmap-brain.yaml`, `k8s/devops/monitoring/prometheus-rules-values.yaml`.
- Tests: `tests/roadmap/test_brain_proposals.py`, `tests/roadmap/test_roadmap_brain_daily.py`, `tests/commands/test_roadmap_brain.py`, `tests/roadmap/test_roadmap_result_pipeline_unit.py`, `tests/docs/test_docs_job_result_bounds.py`, `tests/telemetry/test_telemetry_instruments.py`, `tests/prometheus/test_k8s_monitoring_alerting.py`, `tests/fixtures/prometheus_rules/project_brain_tests.yaml`.
- Documents: `SECURITY.md`, `.agents/skills/project-brain/SKILL.md` and its two copies, `docs/ROADMAP_WORKFLOW.md`, `docs/roadmap/jobs.md`, `docs/ROUTINE_TASKS.md`, `k8s/README.md`, and the generated `docs/CLI_REFERENCE.md`, `docs/TELEMETRY.md`, `docs/roadmap/job-success.md`.
- Systems: `valkey-roadmap` (`roadmap:v1:brain-pending-ws*`, `roadmap:v1:brain-entries*`, run records), Prometheus rule group `project-brain`, and the Grafana `project-brain` dashboard series allowlist.

## Feasibility

**Premise verdict:** holds

The premise was confirmed against the real tree at `0839ea17adcee99e84d501ded4687bc51df8b70f` with `devops-cli 0.397.1` and `openspec 2.4.1`:

- `grep -rn --include="*.py" "accept_proposals" src/` prints only `src/devops_cli/roadmap/brain_proposals.py:5` (docstring), `:242` (`def accept_proposals`) and `:264` (`__all__`). No production module calls it.
- `grep -c "proposal" src/devops_cli/roadmap/brain_upkeep.py` prints `0`: the daily run has no proposals step.
- `src/devops_cli/roadmap/brain_upkeep.py:588-592` returns before every step in `off` and `plan` with result `ok`, so a default run does no work. `src/devops_cli/config/defaults.py:1174` sets `DEFAULT_ROADMAP_BRAIN_MODE = "plan"`, and `k8s/devops/configmap.yaml:214-215` sets only `brain.digest: "on"`.
- `k8s/devops/cronworkflow-brain-daily.yaml:15` holds `- "30 2 * * *"`, and `k8s/devops/workflowtemplate-roadmap-brain.yaml:81-88` passes `roadmap brain daily --repo dan-petty/devops-cli --confirm --skip-if-paused`.
- Two statements of the issue body are side details that the plan corrects with the code: the reason of a decision is the ids-only `brain_accept` JSON log line (`src/devops_cli/roadmap/brain_proposals.py:200-213`) and there is no `brain-events` stream (`grep -rn XADD src/devops_cli/roadmap/ | wc -l` prints `0`; `openspec/specs/project-brain/upkeep/spec.md:80`); and the deployed object is a `CronWorkflow` (`k8s/devops/cronworkflow-brain-daily.yaml:3`), so the post-merge read is `kubectl -n devops get cronworkflow brain-daily -o jsonpath='{.spec.schedules[0]}'`.
- `openspec/specs/project-brain/upkeep/spec.md:51-52` still names the removed `signals` step and `brain.merge_same_need` / `brain.entry_quality` questions (`:66`, `:73`), and the group requirement at `openspec/specs/product-monitoring-content/spec.md:158` still names the removed `BrainUndurable` alert; this change corrects each requirement it modifies.

## Existing Tool Considered

The alternatives check recorded in the issue body (2026-12-17) gives verdict `none` with `Tool: none found`. No open, maintained tool accepts or refuses pending brain proposals with an audit reason and a durable insight key for this store. The project keeps its own `accept_proposals` and `brain_store.write_entries`, and this change adds their daily caller, the plan-mode planned fields, the result line, the `--all-scopes` run and the run-time entry read.

Written cost of the own code: about 40k tokens to build, 5k tokens each year to keep and fix, and 4 hours of elapsed work.

Internal code that this change deletes:

- the early return of `run_daily` for `active_mode in ("off", "plan")` (`src/devops_cli/roadmap/brain_upkeep.py:588-592`), replaced by the step loop whose `off` branch records `off` and writes no result line;
- the plan-mode no-op return of `run_repair` (`:317-321`), `run_consolidate` (`:445-449`) and `run_evaluate` (`:529-533`);
- the `repo: RepoOption = None` parameter and the `--repo` handling of `brain_daily_cmd` (`src/devops_cli/commands/roadmap_brain.py:135`) and the `--repo` argv of `_planned` for the `daily` task (`:43`);
- the `--repo dan-petty/devops-cli` daily args of `k8s/devops/workflowtemplate-roadmap-brain.yaml:85-86`;
- the stale `signals` step and `brain.merge_same_need` / `brain.entry_quality` clauses of the modified `project-brain/upkeep` requirements, and the `BrainUndurable` name of the modified product-monitoring-content requirement.
