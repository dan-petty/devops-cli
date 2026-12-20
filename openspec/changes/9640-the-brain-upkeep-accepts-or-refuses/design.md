# Design

## Context

The durable brain of #9691 (closed) holds the writer and the pending store. The daily run does not call them:

- `grep -rn --include="*.py" "accept_proposals" src/` prints three lines only: the docstring at `src/devops_cli/roadmap/brain_proposals.py:5`, `def accept_proposals` at `:242` and the `__all__` entry at `:264`.
- `grep -c "proposal" src/devops_cli/roadmap/brain_upkeep.py` prints `0`. The daily run builds its steps at `src/devops_cli/roadmap/brain_upkeep.py:594-...` with `repair`, `consolidate` and `evaluate` only.
- `run_daily` returns before every step when the mode is `off` or `plan` (`src/devops_cli/roadmap/brain_upkeep.py:588-592`) and records `result="ok"` in `plan`. `DEFAULT_ROADMAP_BRAIN_MODE = "plan"` (`src/devops_cli/config/defaults.py:1174`); `k8s/devops/configmap.yaml:214-215` sets only `brain.digest: "on"`.
- `accept_proposals` writes an accepted entry through `brain_store.write_entries` (`src/devops_cli/roadmap/brain_proposals.py:249`) and logs each decision in the ids-only `brain_accept` JSON line (`:200-213`). There is no `brain-events` stream: `grep -rn XADD src/devops_cli/roadmap/ | wc -l` prints `0`, and `openspec/specs/project-brain/upkeep/spec.md:80` states it.
- The pending record is a hash field written with `HSETEX <key> FNX EX <ttl> FIELDS 1 <id> <json>` (`src/devops_cli/roadmap/brain_store.py:729-738`), changed in place with `HSETEX <key> KEEPTTL FIELDS 1 <name> <json>` (`:495`), and its TTL counts from `_PENDING_TTL` (`src/devops_cli/roadmap/brain_proposals.py:33`). The fake server keeps the field TTL on `KEEPTTL` (`tests/support/fakes/valkey_commands.py:49`).
- `run_consolidate` and `run_evaluate` read entries only from the `insights`/`entries` arguments that the daily run leaves empty (`src/devops_cli/roadmap/brain_upkeep.py:629-641`), so both do nothing in the daily run and still record `ok`.
- `brain_audit.py:32-50` holds the `17` `(task, result)` pairs that the metric-instruments spec counts at `openspec/specs/metric-instruments/spec.md:346`, and `:57-60` maps command to tasks. `prime_brain_task_series` primes a zero counter per pair and one last-success sample per task (`src/devops_cli/roadmap/brain_audit.py:157-183`).
- `job_result.py` has no `brain_daily` job: `RoadmapJob` (`src/devops_cli/roadmap/job_result.py:63-...`) lists 27 job names and none is `brain_daily`; the complete set is guarded by `tests/docs/test_docs_job_result_bounds.py` and `tests/roadmap/test_roadmap_result_pipeline_unit.py:53`.
- The `brain-daily` manifest is a `CronWorkflow` with schedule `30 2 * * *` (`k8s/devops/cronworkflow-brain-daily.yaml:3,15`) and its WorkflowTemplate passes `--repo dan-petty/devops-cli` (`k8s/devops/workflowtemplate-roadmap-brain.yaml:85-86`). `brain_daily_cmd` takes `repo: RepoOption = None` (`src/devops_cli/commands/roadmap_brain.py:135`).
- The alert group `project-brain` holds `4` rules today (`k8s/devops/monitoring/prometheus-rules-values.yaml:1368,1377,1390,1413`); `BrainTaskLate` reads the bare gauge with `for: 10m` (`:1370-1374`), so a batch pod that exited leaves no series and the alert cannot fire.

The issue body's two side details are stale against this tree and the plan follows the code: the decision reason is the ids-only `brain_accept` log line, not a `brain-events` stream; and the deployed schedule object is the `CronWorkflow` `brain-daily`, so the post-merge read is `kubectl -n devops get cronworkflow brain-daily -o jsonpath='{.spec.schedules[0]}'`.

## Goals / Non-Goals

**Goals:**

- The daily run decides each pending proposal once in mode `on`, and plans each pending proposal in mode `plan` with `planned_at`, `planned_verdict`, `planned_support` and `planned_rev` under `HSETEX ... KEEPTTL`, re-planning only when the rev or the support changes.
- Mode `plan` does the read work: `repair` in full, the `proposals` plan, `consolidate` and `evaluate` over the durable entries, with verdicts in the run log only.
- One `brain_daily` result line per repository run with `applied`, `planned` or `failed` and the work counts.
- `brain daily --all-scopes` runs every configured repository and the owner scope; `brain-daily` runs at `45 20 * * *` UTC.
- Honest series and alerts: the `proposals` task in the closed pair set, `planned` as a result, `devops_cli_brain_proposals_total`, a batch-safe `BrainTaskLate` with one absent rule per task, and `BrainCapRefusals`.

**Non-Goals:**

- The agentic review of decision 4.3 of #9643 (closed): its 50 slots, rubrics, model call and verdicts as curator proposals. The refined acceptance criteria of #9640 fix the daily sequence at `repair`, `proposals`, `consolidate`, `evaluate`, and `brain_store.write_entries` raises for ops outside `CONTENT_OPS` and `DECISION_PROTECTED_OPS` (`src/devops_cli/roadmap/brain_store.py:962-965`), so no verdict could be applied yet. The `consolidate` step sends its 5 pairs to a review seam; the tests pass a recorder for that seam.
- Flipping `roadmap.brain.mode` to `on` in the cluster. The default stays `plan` (`src/devops_cli/config/defaults.py:1174`); the cluster drill of #4687 (closed) and the tested restore of ADR 0047 are separate live steps.
- Removing the `project-brain/index` capability spec. Decision 18 of #9643 (closed) planned that removal "(no requirement that S8 or S9 changes)", but #9691 (closed) modified the index requirements (`openspec/changes/archive/2026-12-20-9691-durable-brain-entries/specs/project-brain/index/spec.md`) and `repair` still rebuilds the index keys through `brain_index.py` (`src/devops_cli/roadmap/brain_upkeep.py:330-380`), so those requirements are live.
- Changing the `brain_daily` result contract of other public commands or the grade report thresholds. `job_grade_report` reads `list(RoadmapJob)` and gives an unmapped job the `empty` outcome (`src/devops_cli/roadmap/job_grade_report.py:1665`), so `brain_daily` needs no grade mapping.

## Decisions

### D1. The `proposals` step follows `repair`

`run_daily` adds a `proposals` step between `repair` and `consolidate`, with `proposals_fn` as its seam beside `repair_fn`, `consolidate_fn` and `evaluate_fn`. A new `run_proposals` in `brain_upkeep.py` is the step body and also serves the standalone path.

- Rejected: put the accept call inside `repair`. `repair` has its own key bounds, orphan and block budgets, and its own stop monitor (`src/devops_cli/roadmap/brain_upkeep.py:302-407`); mixing decision audit lines into it gives one task two audit reasons and no separate work count.
- Rejected: a new `devops roadmap brain proposals` subcommand. The issue asks for the daily run, and a new public command adds help, docs and CLI surface with no requirement.

### D2. `plan_proposals` computes in `brain_proposals.py`; `brain_upkeep.py` writes the planned fields

`plan_proposals(scope, now)` returns one record per pending content proposal with its planned verdict, support and reason. It reads the pending hash and the entry hash, runs the same refusal rules as `accept_proposals`, and writes nothing. The provisions:

- `planned_verdict` is `accept` or `refuse`;
- `planned_support` is the number of distinct sources of the proposal (`len({s.url for s in proposal.sources})`);
- `planned_rev` is the proposal `rev` the plan was made at;
- `planned_at` is the ISO 8601 UTC time.

`run_proposals` writes the four fields with `HSETEX <pending key> KEEPTTL FIELDS 1 <id> <json>` in one pipeline, only when the stored `planned_rev` or `planned_support` differs from the new value, or `planned_rev` is absent. It leaves `state` at `pending` and writes no entry.

- Rejected: a log-only plan. The acceptance criteria require the three planned fields in the record with an unchanged TTL, and the owner correction of 2026-12-13 says the same.
- Rejected: change `accept_proposals` to take a mode. `accept_proposals` is one WATCH/MULTI transaction that deletes the pending field and writes the entry (`src/devops_cli/roadmap/brain_proposals.py:242-260`); a plan branch inside it would put two write paths and two test surfaces in one transaction.
- Rejected: duplicate the gate and cap rules in `brain_upkeep.py`. Two copies of the rules can give a different planned verdict and accepted verdict for the same proposal.

### D3. A store that stops during the proposals step is a soft miss

`run_proposals` catches `BrainStoreError` (and a `ValkeyError` wrapped by `brain_store.store_client`) and logs one warning: `logger.warning("brain proposals: store unavailable for scope %s: %s", scope, type(exc).__name__)`. It writes no decision, returns `BrainRunResult(task="proposals", mode=..., result="tempfail", exit_code=0)` and leaves the pending fields for the next run. `run_daily` continues with the other steps and exits 0, while the task metric records `tempfail`, so the miss is not counted as a success.

- Rejected: exit `75` with the job error path. ADR 0023 section 2 keeps a failed Valkey write out of the job error path, and a retry re-runs the whole daily job, which spends the consolidate judge budget. A `tempfail` task sample is enough for `BrainTaskFailing`.
- Rejected: catch every exception. A bug in the decision logic must still fail the job.

### D4. Plan mode does the read work and keeps the store free of decisions

`run_repair`, `run_consolidate` and `run_evaluate` no longer return early in `plan`; `run_daily` no longer returns early in `plan`. In `plan`:

- `repair` runs in full, because it writes only derived keys (ADR 0072 decision 4.2 of the design of #9643 (closed));
- `proposals` writes the planned fields of D2;
- `consolidate` and `evaluate` read the `brain-entries` hash, embed and score as in `on`, and write their verdicts to the run log only;
- every step records result `planned`, and the daily result line has outcome `planned`.

- Rejected: keep the plan-mode early return and only log. The acceptance criteria say the run writes `planned_at`, `planned_verdict` and `planned_support`, and the owner correction says `repair` runs in full. The early return also makes the `consolidate` and `evaluate` work counts zero in the default mode.
- Rejected: record `ok` in plan and map it to `planned` only in the result line. The task metric would then hide a plan run from `BrainTaskLate`'s `planned` timestamp rule and count a no-op as a success.

### D5. One `brain_daily` result line with work counts

`RoadmapJob.BRAIN_DAILY = "brain_daily"`, result values `applied`, `planned`, `failed` (`BrainDailyResult`), `SUCCESS_RESULTS[BRAIN_DAILY] = frozenset({"applied", "planned"})` and a `JOB_RESULTS` row whose counts are `proposals_accepted`, `proposals_refused`, `entries_scored` and `cases_recorded`. `run_daily` calls `log_job_result` once per repository run before it returns; a step with exit code 1 or 75 writes `failed` and the run ends with that code; mode `off` writes no line. A soft miss of D3 still writes `applied` with count 0, and the `proposals` task metric carries `tempfail`.

- Rejected: keep the outcomes `ok`/`partial`/`stopped`. The issue requires `planned` in plan mode and `applied` in on mode, and `failed` for a failed run.
- Rejected: log the line from the command instead of `run_daily`. The acceptance test calls `brain_upkeep.run_daily` and reads the line, and other roadmap jobs log their line in the task, not in the command.
- Rejected: leave `brain_daily` out of `RoadmapJob` and log free-form JSON. `tests/roadmap/test_roadmap_result_pipeline_unit.py:53` and the doc contract require every job name in `RoadmapJob` with a `JOB_RESULTS` row.

### D6. The `proposals` task rounds out the brain task metrics

`brain_audit.py` adds the pairs `("proposals", "ok")`, `("proposals", "tempfail")`, `("proposals", "off")` and `("proposals", "planned")`; adds `planned` for `repair`, `consolidate`, `evaluate` and `daily`; adds `proposals` to `_TASKS_OF_COMMAND["daily"]`; and treats `planned` as a success for `devops_cli_brain_task_last_success_timestamp_seconds`. The closed set goes from `17` pairs (`openspec/specs/metric-instruments/spec.md:346`) to `25`, and the guard in `tests/roadmap/test_roadmap_brain_daily.py` (`_TASK_RESULT_PAIRS`) is updated in the same change.

- Rejected: a separate `_proposals_only` branch in `record_task_metrics` for plan mode. A second set of result names would split the pair set that the metric requirement counts.
- Rejected: not setting the last-success timestamp for `planned`. The promtool case of a daily plan sample must keep `BrainTaskLate` quiet, and the owner correction says `planned` sets the timestamp.

### D7. `devops_cli_brain_proposals_total{outcome}`

A new counter in `src/devops_cli/telemetry/instruments.py` counts each decision: `accepted`, `refused_no_source`, `refused_gate`, `refused_cap` in mode `on`, and `planned_accept`, `planned_refuse`, `planned_refused_cap` in mode `plan`. `accept_proposals` emits the `on` outcomes; `run_proposals` emits the `plan` outcomes. The counter is declared in `INSTRUMENTS`, the Telemetry doc table, and the served series lists of `tests/prometheus/test_k8s_monitoring_alerting.py` and `tests/telemetry/test_telemetry_instruments.py`.

- Rejected: count only refusals. The same site knows the accepted and planned decisions, and one outcome label gives the cap rate and the plan volume from one instrument.
- Rejected: put the count in `devops_cli_brain_task_runs_total`. A task result has no room for an outcome profile, and the alert expression needs `outcome="refused_cap"`.

### D8. Alerts for a batch pod and the cap refusal

In `k8s/devops/monitoring/prometheus-rules-values.yaml`:

- `BrainTaskLate` becomes `time() - max by (task) (max_over_time(devops_cli_brain_task_last_success_timestamp_seconds{job="roadmap-brain"}[30h])) > 93600` with `for: 0m`, plus one `absent_over_time(devops_cli_brain_task_last_success_timestamp_seconds{job="roadmap-brain",task="<task>"}[30h])` rule for each of `repair`, `proposals`, `consolidate`, `evaluate`, `daily` (5 rules), all named `BrainTaskLate`;
- `BrainTaskFailing` accepts `result!~"ok|partial|planned"`, and its text names the three results;
- new `BrainCapRefusals` on `increase(devops_cli_brain_proposals_total{job="roadmap-brain",outcome="refused_cap"}[1d]) > 0`, with `for: 0m`.

The group goes from `4` rules to `10` (`1 + 5` `BrainTaskLate` rules, `BrainTaskFailing`, `BrainValkeyFallback`, `BrainSyncLagHigh`, `BrainCapRefusals`). The promtool fixtures in `tests/fixtures/prometheus_rules/project_brain_tests.yaml` feed one sample a day: a `planned` sample keeps both task alerts quiet, a run missing for 27 h fires `BrainTaskLate`, a task with no sample for 30 h fires its absent rule, and a `refused_cap` sample fires `BrainCapRefusals`.

- Rejected: keep the bare gauge with `for: 10m`. A batch pod leaves no series after its exit, so the elapsed expression has no input and never fires (`k8s/devops/monitoring/prometheus-rules-values.yaml:1370-1374`).
- Rejected: one absent rule with a `task=~".+"` matcher. `absent_over_time` returns the labels of its equality matchers only, so one rule cannot produce one series per task, and the alert could not say which task is late.
- Rejected: keep `BrainTaskFailing` at `ok|partial`. A daily plan run would fire it on every task.

### D9. `--all-scopes` on `brain daily`, and the owner scope

`brain_daily_cmd` replaces `repo: RepoOption = None` with `all_scopes: Annotated[bool, typer.Option("--all-scopes", help=HELP.roadmap.brain_all_scopes)] = False`. With `--all-scopes` the command:

1. reads `brain_store.known_scopes()` (`src/devops_cli/roadmap/brain_store.py:248-259`), which is `(OWNER_SCOPE, *load_settings().service.repos)`;
2. calls `run_daily` once for each repository scope in turn, under the existing pause gate and mutex;
3. calls `run_proposals(OWNER_SCOPE, ...)` once for the owner scope, because `RepoRef` needs an `owner/name` repository and the owner scope has no roadmap store or index.

The daily task does not accept `--repo`; the `repair`, `consolidate` and `evaluate` subcommands keep it. The WorkflowTemplate daily args become `roadmap brain daily --all-scopes --confirm --skip-if-paused`.

- Rejected: keep `--repo` and let the CronWorkflow pass one repository. The acceptance criteria say the daily command replaces `--repo` with `--all-scopes` and serves every configured repository.
- Rejected: call `run_daily(OWNER_SCOPE)`. `run_daily` builds a `RepoRef` for the run record, index keys and GitHub calls, which need an `owner/name` repository.
- Rejected: accept the owner scope once per repository run. That repeats the same decision for each configured repository and writes duplicate audit lines.

### D10. Consolidate and evaluate read `brain-entries` at run time

Both steps get their entries from the `brain-entries` hash of the run's scope at run time, through a new `brain_store.entries_of(scope)` reader over `HGETALL` (the same reader that `brain_proposals` uses for the accept check). The entries that the `proposals` step wrote in the same run are therefore visible to `consolidate` and `evaluate`.

- `consolidate` embeds each active entry's title and body with the run's embedder (`Edges.embed`), ranks unordered pairs by cosine similarity, skips a pair of which either entry holds `distinct_from` or `conflict_with`, takes the 5 highest, and passes them to `review_fn` (the review seam of the run: `run_consolidate(..., review_fn=None)`; the default logs the pair ids and returns no verdict). It records the count as `cases_recorded` and writes no relation label.
- `evaluate` scores up to `300` entries (existing scoring function), logs the stale and weak verdicts, records `entries_scored`, and writes no status field, because `write_entries` does not apply a status op in this release.

- Rejected: pass the accepted entries from `run_daily` to the two steps. The acceptance test calls `brain_upkeep.run_consolidate` directly, and the issue requires the run-time read so that the same run sees the entries that `proposals` wrote.
- Rejected: keep the shadow `brain.merge_same_need` and `brain.entry_quality` questions. Those decision points were removed with the dead brain paths; `grep -n "merge_same_need\|entry_quality" src/devops_cli/roadmap/*.py` prints nothing, so the requirements that name them are corrected with this change.

### D11. The schedule move

`k8s/devops/cronworkflow-brain-daily.yaml:15` becomes `- "45 20 * * *"`. `docs/ROADMAP_WORKFLOW.md:90` and `docs/roadmap/jobs.md:` rows and `k8s/README.md:337` follow the manifest, and `uv run devops docs generate` updates the generated schedule row and CLI reference. The grant's schedule row in `docs/adr/0023-...md:188-191` is an accepted ADR record and is not edited.

### D12. Documents name the final state

The three copies of `.agents/skills/project-brain/SKILL.md` currently say "Today no scheduled run calls the accept step ... #9640 adds the accept step" (lines 67-71 of `.agents/skills/project-brain/SKILL.md`); they change to state that the `proposals` task of `brain-daily` accepts or refuses each pending proposal with its reason in the ids-only `brain_accept` log line, and that plan mode writes the planned fields. `tests/invariants/test_skills.py` asserts the three copies hold the same text. `SECURITY.md` adds brain entries to rules 13 (model groups), 14 (roadmap item authors) and 17 (untrusted text), and adds the Agent Steps row for the accept decision. `docs/ROUTINE_TASKS.md:376` drops its "no brain_daily result line yet" sentence.

## Risks / Trade-offs

- **Plan writes to `valkey-roadmap`.** A plan run now writes derived index data and the four planned proposal fields. Keys stay derived, the pending TTL is kept by `KEEPTTL`, and no entry or relation label is written; a rollback to the previous release leaves the planned fields unread.
- **The result line adds a job name.** Any dashboard or grade report that reads `RoadmapJob` sees `brain_daily` with the `empty` outcome until it runs in the cluster; `job_grade_report` handles an unmapped job without error (`src/devops_cli/roadmap/job_grade_report.py:1665`).
- **The proposals soft miss exits 0.** The task sample `tempfail` is the only machine signal of a stopped store during proposals; `BrainTaskFailing` covers it. A person who greps for exit 75 will not see one for this case.
- **The review seam has no agent yet.** `consolidate` counts 5 pairs as `cases_recorded` and logs them; no verdict label is written. A reader may take `cases_recorded` for a judged count, so the result line and docs name the count as cases sent to the review.
- **Embedding cost.** `consolidate` embeds each active entry when it runs; the existing embedding cache in `shared_cache_tier` keeps a repeated run from paying again for an unchanged entry text.

## Migration Plan

1. The code, tests, manifests and documents land in one pull request.
2. `devops docs generate` rewrites `docs/CLI_REFERENCE.md`, `docs/TELEMETRY.md`, `docs/roadmap/job-success.md` and the schedule rows.
3. After the merge and the Argo sync, an agent reads the deployed schedule and the WorkflowTemplate args (the `Pending an agent` bullet of `tasks.md`).
4. The mode stays `plan`. A person flips `roadmap.brain.mode` to `on` in the cluster after the drill of #4687 (closed) and the tested restore of ADR 0047; no code change is needed for the flip.

## Open Questions

- Should the review agent of decision 4.3 of #9643 (closed) get its own issue, or stay in the hosted-shared-brain epic? This change leaves the review seam and logs the 5 pairs; a person decides the follow-up issue.
- Should `cases_recorded` be renamed to `review_cases_sent` when the review agent lands? The name fits the current log-only seam; a rename is cosmetic and belongs to the review change.
- Should `evaluate` write its stale and weak verdicts through curator proposals when the writer applies status ops? This change logs them; a person decides whether that belongs to the review work or to a later slice.
