# Tasks

## 1. The proposals plan and decision (behavior)

Kind: behavior. Reads: `src/devops_cli/roadmap/brain_proposals.py`, `src/devops_cli/roadmap/brain_store.py`,
`src/devops_cli/roadmap/brain_upkeep.py`, `tests/roadmap/test_brain_proposals.py`,
`tests/roadmap/test_roadmap_brain_daily.py`.
Changes: `src/devops_cli/roadmap/brain_proposals.py`, `src/devops_cli/roadmap/brain_store.py`,
`src/devops_cli/roadmap/brain_upkeep.py`, `src/devops_cli/telemetry/instruments.py`,
`tests/roadmap/test_brain_proposals.py`, `tests/roadmap/test_roadmap_brain_daily.py`,
`tests/telemetry/test_telemetry_instruments.py`, `tests/prometheus/test_k8s_monitoring_alerting.py`, `docs/TELEMETRY.md`.

- [ ] 1.1 Add the failing tests in `tests/roadmap/test_brain_proposals.py` and `tests/roadmap/test_roadmap_brain_daily.py`:
  `plan_proposals` gives one planned record per pending content proposal with its verdict, support and rev, and writes
  nothing; a plan run writes `planned_at`, `planned_verdict`, `planned_support` and `planned_rev` with `HSETEX ...
  KEEPTTL` and keeps the state `pending` and the field TTL; a second plan run sends no `HSETEX`, and a changed rev or
  support rewrites the fields with the TTL kept; a run in mode `on` over one sourced and one unsourced proposal writes
  the sourced entry to `brain-entries`, empties the pending hash, logs one `brain_accept` line per decision with its
  reason, and a second run adds no line and no entry; the owner scope is decided once; `valkey_server.connected = False`
  inside the repair step gives one warning, exit 0 and a pending proposal that stays `pending`; and the new counter
  `devops_cli_brain_proposals_total` counts `accepted`, `refused_no_source`, `refused_gate`, `refused_cap`,
  `planned_accept`, `planned_refuse` and `planned_refused_cap`.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_brain_proposals.py tests/roadmap/test_roadmap_brain_daily.py`
- [ ] 1.2 Add `plan_proposals` and the outcome counter emission to `brain_proposals.py` (shared gate, cap and support
  rules with `accept_proposals`; `accept_proposals` keeps its single WATCH/MULTI write path). Add `entries_of(scope)` to
  `brain_store.py`. Add `run_proposals(scope, *, mode, tier, now, client=None)` to `brain_upkeep.py` with the plan-mode
  `HSETEX ... KEEPTTL` write, the `on`-mode `accept_proposals` call, the owner-scope call and the soft miss. Add
  `BRAIN_PROPOSALS_TOTAL` to `src/devops_cli/telemetry/instruments.py` and to the served-series lists of the two
  telemetry/prometheus tests, and run the docs generator for `docs/TELEMETRY.md`.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_brain_proposals.py tests/roadmap/test_roadmap_brain_daily.py tests/telemetry/test_telemetry_instruments.py && uv run devops docs generate && uv run devops docs check`

## 2. Consolidate and evaluate read the durable entries (behavior)

Kind: behavior. Reads: `src/devops_cli/roadmap/brain_upkeep.py`, `src/devops_cli/roadmap/consolidate.py`,
`src/devops_cli/roadmap/brain_store.py`, `tests/roadmap/test_roadmap_brain_daily.py`.
Changes: `src/devops_cli/roadmap/brain_upkeep.py`, `tests/roadmap/test_roadmap_brain_daily.py`.

- [ ] 2.1 Add the failing tests in `tests/roadmap/test_roadmap_brain_daily.py`: 10 unlabelled entries with links in
  `brain-entries` give the `run_consolidate` review recorder 5 pair cases, and a pair whose entry holds `distinct_from`
  or `conflict_with` is skipped; the step reads the entries written by the proposals step of the same run; 350 active
  entries in `brain-entries` give `entries_scored` 300 on `run_evaluate`, with no status field written; and both steps
  write no relation label.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_brain_daily.py`
- [ ] 2.2 Read `brain-entries` at run time in `run_consolidate` and `run_evaluate`, embed each active entry with
  `Edges.embed`, select the 5 nearest unlabelled pairs by cosine and pass them to a new `review_fn` parameter whose
  default logs the pair ids and writes no verdict; drop the `insights`/`entries` arguments from the daily call path and
  count `cases_recorded` and `entries_scored` in the returned `BrainRunResult`.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_brain_daily.py`

## 3. Daily run order, plan work, result line and counts (behavior)

Kind: behavior. Reads: `src/devops_cli/roadmap/brain_upkeep.py`, `src/devops_cli/roadmap/job_result.py`,
`src/devops_cli/roadmap/brain_audit.py`, `tests/roadmap/test_roadmap_brain_daily.py`,
`tests/roadmap/test_roadmap_result_pipeline_unit.py`, `tests/docs/test_docs_job_result_bounds.py`.
Changes: `src/devops_cli/roadmap/brain_upkeep.py`, `src/devops_cli/roadmap/job_result.py`,
`tests/roadmap/test_roadmap_brain_daily.py`, `tests/roadmap/test_roadmap_result_pipeline_unit.py`,
`tests/docs/test_docs_job_result_bounds.py`.

- [ ] 3.1 Add the failing tests in `tests/roadmap/test_roadmap_brain_daily.py`: recorders for `repair`, `proposals`,
  `consolidate` and `evaluate` record the order `repair`, `proposals`, `consolidate`, `evaluate`; a `plan` run does
  every step, records `planned` and never `ok`, writes the planned fields and no entry or label; one `brain_daily`
  result line carries outcome `planned` in `plan`, `applied` in `on` and `failed` for a failing step, with the counts
  `proposals_accepted`, `proposals_refused`, `entries_scored` and `cases_recorded`, and mode `off` writes no line;
  update the result-pipeline fixture of `tests/roadmap/test_roadmap_result_pipeline_unit.py` for the 28th job name.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_brain_daily.py tests/roadmap/test_roadmap_result_pipeline_unit.py tests/docs/test_docs_job_result_bounds.py`
- [ ] 3.2 Remove the early return of `run_daily` (`src/devops_cli/roadmap/brain_upkeep.py:588-592`) and the plan-mode
  no-op returns of `run_repair`, `run_consolidate` and `run_evaluate`; add the `proposals` step after `repair` with the
  `proposals_fn` seam; keep `off` writing no result line and `SIGTERM`/exit `75` paths unchanged; add the work counts to
  `BrainRunResult`; add `RoadmapJob.BRAIN_DAILY`, `BrainDailyResult` (`applied`, `planned`, `failed`),
  `SUCCESS_RESULTS[BRAIN_DAILY]` and the `JOB_RESULTS` row to `job_result.py`; log the result line at the end of
  `run_daily`; regenerate `docs/roadmap/job-success.md`.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_brain_daily.py tests/roadmap/test_roadmap_result_pipeline_unit.py tests/docs/test_docs_job_result_bounds.py && uv run devops docs generate && uv run devops docs check`

## 4. Brain task metrics, alerts and fixtures (behavior)

Kind: behavior. Reads: `src/devops_cli/roadmap/brain_audit.py`,
`k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/fixtures/prometheus_rules/project_brain_tests.yaml`,
`tests/prometheus/test_k8s_monitoring_alerting.py`, `tests/roadmap/test_roadmap_brain_daily.py`.
Changes: `src/devops_cli/roadmap/brain_audit.py`, `k8s/devops/monitoring/prometheus-rules-values.yaml`,
`tests/fixtures/prometheus_rules/project_brain_tests.yaml`, `tests/prometheus/test_k8s_monitoring_alerting.py`,
`tests/roadmap/test_roadmap_brain_daily.py`.

- [ ] 4.1 Add the failing tests: `brain_audit.prime_brain_task_series(REPO, "daily", now=NOW)` gives exactly the `25`
  `(task, result)` pairs of `_TASK_RESULT_PAIRS` with `proposals` in `ok`, `tempfail`, `off` and `planned`, `planned`
  for `repair`, `consolidate`, `evaluate` and `daily`, and a `proposals` sample in
  `BRAIN_TASK_LAST_SUCCESS_TIMESTAMP_SECONDS`; a planned task sets its last-success sample; the promtool fixtures cover a
  plan sample a day keeping `BrainTaskLate` and `BrainTaskFailing` quiet, a 27-hour gap firing `BrainTaskLate`, a
  30-hour absent task firing its absent rule, and `refused_cap` firing `BrainCapRefusals` alone.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_brain_daily.py tests/prometheus/test_k8s_monitoring_alerting.py`
- [ ] 4.2 Extend `TASK_RESULT_PAIRS` and `_TASKS_OF_COMMAND["daily"]` in `brain_audit.py`, set the last-success
  timestamp for `planned`, rewrite `BrainTaskLate` to the `max_over_time(...[30h])` form with one `absent_over_time` rule
  for each of the 5 daily tasks, let `BrainTaskFailing` accept `planned`, add `BrainCapRefusals`, and update the
  fixtures and the alert texts.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_brain_daily.py tests/prometheus/test_k8s_monitoring_alerting.py`

## 5. The brain-daily command and the manifests (behavior)

Kind: behavior. Reads: `src/devops_cli/commands/roadmap_brain.py`, `src/devops_cli/lang/en/help.py`,
`k8s/devops/cronworkflow-brain-daily.yaml`, `k8s/devops/workflowtemplate-roadmap-brain.yaml`,
`tests/commands/test_roadmap_brain.py`, `tests/k8s/test_manifest_cli_options.py`,
`tests/docs/test_docs_schedule_rows.py`.
Changes: `src/devops_cli/commands/roadmap_brain.py`, `src/devops_cli/lang/en/help.py`,
`k8s/devops/cronworkflow-brain-daily.yaml`, `k8s/devops/workflowtemplate-roadmap-brain.yaml`,
`tests/commands/test_roadmap_brain.py`, `docs/CLI_REFERENCE.md`, `docs/ROADMAP_WORKFLOW.md`.

- [ ] 5.1 Add the failing tests in `tests/commands/test_roadmap_brain.py`: `devops roadmap brain daily --help` lists
  `--all-scopes` and no `--repo`; a `--all-scopes --confirm` run calls `brain_upkeep.run_daily` once for each of 2
  configured repositories and `brain_upkeep.run_proposals` once for the owner scope; the exit code is 75 when one
  repository run fails and 0 when all succeed; `repair`, `consolidate` and `evaluate` still take `--repo`.
  Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_brain.py`
- [ ] 5.2 Replace the `repo: RepoOption` parameter of `brain_daily_cmd` with `--all-scopes` (keep `_planned` and
  `_execute_brain_task` working for the other three subcommands), add `HELP.roadmap.brain_all_scopes`, update the
  schedule of `k8s/devops/cronworkflow-brain-daily.yaml` to `"45 20 * * *"`, and change the daily args of
  `k8s/devops/workflowtemplate-roadmap-brain.yaml` to `--all-scopes` with no `--repo`. Regenerate the command documents
  and the schedule row.
  Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_brain.py tests/k8s/test_manifest_cli_options.py tests/docs/test_docs_schedule_rows.py && uv run devops docs generate && uv run devops docs check`

## 6. Documents (docs)

Kind: docs. Changes: `SECURITY.md`, `.agents/skills/project-brain/SKILL.md`,
`.claude/skills/project-brain/SKILL.md`, `.kilocode/skills/project-brain/SKILL.md`, `docs/ROADMAP_WORKFLOW.md`,
`docs/roadmap/jobs.md`, `docs/ROUTINE_TASKS.md`, `k8s/README.md`.

- [ ] 6.1 Update the three copies of the project-brain skill to state the final state: the `proposals` task of
  `brain-daily` accepts or refuses each pending proposal in mode `on` with the reason in the ids-only `brain_accept`
  log line, and mode `plan` writes the planned fields only. Add brain entries to `SECURITY.md` rules 13, 14 and 17 and
  the Agent steps bullet `Accept of pending proposals`, naming that a person flips `roadmap.brain.mode` to `on` after
  the drill and the restore. Update the `brain-daily` rows of `docs/ROADMAP_WORKFLOW.md`, `docs/roadmap/jobs.md` and
  `k8s/README.md` (the time `20:45`, the 5 runbook rows) and drop the "no brain_daily result line yet" sentence of
  `docs/ROUTINE_TASKS.md`.
  Verification: `$ uv run pytest -n 4 tests/invariants/test_skills.py tests/docs && uv run devops docs check`
- [ ] 6.2 Validate the change folder.
  Verification: `$ uv run devops openspec validate 9640-the-brain-upkeep-accepts-or-refuses --strict`

## Workflow follow-up

- The review agent of decision 4.3 of the hosted shared brain design gets its own follow-up issue (see Open Questions in `design.md`); this change sends the 5 pairs to the review seam and logs them.
- The other ops of `propose` and the verdicts that the review produces as curator proposals belong to the later slices of the hosted shared brain.
- Archive the change after the pull request merges.

Pending an agent: after the merge and the release, run `kubectl -n devops get cronworkflow brain-daily -o jsonpath='{.spec.schedules[0]}'` and `kubectl -n devops get workflowtemplate roadmap-brain -o jsonpath='{.spec.templates[?(@.name=="brain-daily")].dag.tasks[*].arguments.parameters[*].value}'`, and post both outputs in one comment on #9640. Expected: `45 20 * * *` and one arg list holding `--all-scopes` with no `--repo`.

Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
