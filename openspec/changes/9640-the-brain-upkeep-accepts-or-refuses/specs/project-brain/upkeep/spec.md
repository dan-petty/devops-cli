## MODIFIED Requirements

### Requirement: The mode of the daily command is the setting behind confirm
`devops roadmap brain daily` SHALL use the mode of the setting `roadmap.brain.mode` when `--confirm` is given, as `devops roadmap step review` does, and SHALL use mode `plan` with no `--confirm`. A run in mode `plan` SHALL make no judge call and SHALL write only derived index data and the planned proposal fields, with no `brain-entries` field and no relation label.

#### Scenario: No confirm, or a plan setting
- **WHEN** a test runs the daily command with no `--confirm`, and again with `--confirm` and `roadmap.brain.mode` at `plan`, over the same 12 shortlists and the same scripted judge
- **THEN** each run makes no judge call, writes no `brain-judged` key, writes the planned proposal fields only, and exits 0

### Requirement: Daily task sequence and bounds
The `daily` task SHALL run `repair`, `proposals`, `consolidate`, and `evaluate` in order without calling `due_jobs`, starting in `RowMode` `plan` and enforcing the hard `0.10` USD ceiling. `repair` SHALL run in full in `plan` mode. The `proposals` step SHALL run after `repair` and before `consolidate` and `evaluate`.

#### Scenario: Daily run obeys plan mode and ceiling
- **WHEN** `daily` runs with default settings or when spend reaches `0.10` USD
- **THEN** `plan` writes only derived index data, planned proposal fields and run records, and reaching the USD ceiling stops before exceeding it with `result=partial`

#### Scenario: The recorded step order
- **WHEN** a test passes a recorder for each of the `repair`, `proposals`, `consolidate` and `evaluate` steps to `brain_upkeep.run_daily` with mode `on` in `tests/roadmap/test_roadmap_brain_daily.py`
- **THEN** the recorded order is `repair`, `proposals`, `consolidate`, `evaluate`

### Requirement: Brain repair bounds and durability
`repair` SHALL delete off-repository keys before the `1,000`-key orphan deletion bound, rebuild index keys via temporary keys and `RENAME`, check up to `100` links, repair missing `valkey-devops` TTLs, correct up to `10` item blocks, create the tracking issue once, and run in full in `plan` mode because it writes only derived data.

#### Scenario: Bounded repair preserves durability contract
- **WHEN** `repair` runs across blocks, orphan keys, and missing insights in mode `plan`
- **THEN** bounds hold, insights absent from Valkey are not rebuilt from comments, no `brain-entries` field is written, and no `devops_cli_brain_undurable_entries` series is emitted

### Requirement: Consolidate rules and bounds
`consolidate` SHALL apply deterministic merges (`tool_id`, `(repo, path)`, Jaccard >= `0.5`), change at most `200` entries, judge at most `10` unjudged shortlists, read the `brain-entries` hash at run time, embed each entry, send the 5 nearest unlabelled pairs to the review, and write no due mark.

#### Scenario: Bounded consolidate merges cleanly
- **WHEN** `consolidate` runs over unjudged shortlists, pairs, and rule merges
- **THEN** bounds are enforced and no `brain-consolidate` key is created

### Requirement: Evaluate scoring and shadow checks
`evaluate` SHALL read the `brain-entries` hash at run time, score at most `300` active entries deterministically from freshness, source state, use, and support, record its stale and weak verdicts in the run log only, and make zero generative calls.

#### Scenario: Bounded evaluate marks stale entries
- **WHEN** `evaluate` runs across 350 entries in the `brain-entries` hash
- **THEN** 300 entries are scored, stale unused entries are recorded `stale` in the run log, no entry status field is written, and zero generative calls occur

### Requirement: Transactions, audit trail, and instruments
Upkeep tasks SHALL apply changes via `WATCH/MULTI/EXEC`, stop cleanly on `SIGTERM` (`result=stopped`, exit `0`), exit `75` on Valkey errors, emit IDs-only JSON logs with no `brain-events` stream and no hidden comment blocks, and update the five active `devops_cli_brain_*` upkeep instruments with no undurable gauge.

#### Scenario: Safe stop and audit telemetry
- **WHEN** a Valkey connection error or `SIGTERM` occurs during upkeep, or a change is audited
- **THEN** connection errors exit `75` with zero GitHub calls, `SIGTERM` records `result=stopped` exiting `0`, audit logs emit IDs-only JSON with zero `XADD` commands, and no `devops_cli_brain_undurable_entries` series is emitted

### Requirement: Daily Workflow manifests
`k8s/devops/workflowtemplate-roadmap-brain.yaml` and `k8s/devops/cronworkflow-brain-daily.yaml` SHALL define `roadmap-brain` (`row=brain`, Service image, mutex `brain`, retry on exit `75`, deadline `3000` s) and `brain-daily` (`45 20 * * *` UTC, `Forbid`, `3600` s deadline). The daily WorkflowTemplate args SHALL pass `--all-scopes` and no `--repo`.

#### Scenario: Validate brain workflow manifests
- **WHEN** `uv run pytest -n 4 tests/k8s/test_manifest_cli_options.py tests/docs/test_docs_schedule_rows.py` runs
- **THEN** the daily args name `--all-scopes` and no `--repo`, and the schedule row of `docs/ROADMAP_WORKFLOW.md` matches the manifest

#### Scenario: The deployed schedule
- **WHEN** an agent runs `kubectl -n devops get cronworkflow brain-daily -o jsonpath='{.spec.schedules[0]}'` after the release
- **THEN** the command prints `45 20 * * *`

## ADDED Requirements

### Requirement: The daily run decides each pending proposal once
The `proposals` step in mode `on` SHALL accept or refuse each pending content proposal of the repository scope and of the owner scope once, SHALL write each decision's reason in the ids-only `brain_accept` JSON log line, and SHALL write an accepted proposal as one `brain-entries` entry.

#### Scenario: One sourced and one unsourced proposal
- **WHEN** a test seeds one sourced and one unsourced pending proposal in the fake `valkey-roadmap`, passes a recorder for the repair, proposals, consolidate and evaluate steps to `brain_upkeep.run_daily` with mode `on`, and runs it two times in `tests/roadmap/test_roadmap_brain_daily.py`
- **THEN** the `brain-entries` hash holds the sourced proposal and not the unsourced proposal, the pending proposal hash is empty, the log holds one `brain_accept` line for each decision with its reason, and the second run adds no line and no entry

### Requirement: Plan mode writes planned proposal fields with KEEPTTL
The `proposals` step in mode `plan` SHALL plan each pending content proposal, SHALL write `planned_at`, `planned_verdict`, `planned_support` and `planned_rev` into the pending record with `HSETEX ... KEEPTTL`, and SHALL leave the state `pending`. It SHALL plan a record again only when its rev or its support changes, and SHALL write no `brain-entries` field and no relation label.

#### Scenario: A plan run with one pending proposal
- **WHEN** a test seeds one pending proposal in the fake `valkey-roadmap`, reads its TTL, and calls `brain_upkeep.run_daily` with mode `plan` and recorders for the repair, proposals, consolidate and evaluate steps in `tests/roadmap/test_roadmap_brain_daily.py`
- **THEN** the proposal record holds `planned_at`, `planned_verdict`, `planned_support` and `planned_rev`, its state stays `pending`, its TTL is unchanged, and the store holds no `brain-entries` entry and no `brain_accept` line

#### Scenario: A record is planned again only when it changes
- **WHEN** the same plan run repeats, and then the proposal rev or its support changes
- **THEN** the repeat sends no `HSETEX` for the record, and the changed proposal rewrites the planned fields and keeps its TTL

### Requirement: The proposals step is a soft miss when the store does not answer
When the store does not answer during the `proposals` step, the daily run SHALL log one warning, SHALL write no decision, SHALL exit 0, and SHALL leave the pending proposal for the next run.

#### Scenario: The store stops during the proposals step
- **WHEN** a test seeds one pending proposal in the fake `valkey-roadmap`, sets `valkey_server.connected` to false inside the repair step, and calls `brain_upkeep.run_daily` with mode `on` and recorders for the repair, proposals, consolidate and evaluate steps in `tests/roadmap/test_roadmap_brain_daily.py`
- **THEN** the run exits 0 with one warning in the log, and the proposal keeps the state `pending` after `valkey_server.connected` is true again

### Requirement: The daily run writes one result line
Each `brain_daily` repository run SHALL write one result line with job name `brain_daily` and outcome `applied` in mode `on`, `planned` in mode `plan`, or `failed` when a step fails, with the counts `proposals_accepted`, `proposals_refused`, `entries_scored` and `cases_recorded`. A run in mode `off` SHALL write no result line.

#### Scenario: The result line of a plan run
- **WHEN** a test calls `brain_upkeep.run_daily` with mode `plan` and reads the result line in `tests/roadmap/test_roadmap_brain_daily.py`
- **THEN** the result line has job name `brain_daily`, outcome `planned`, and the four counts, a run with mode `on` has outcome `applied`, a failing step has outcome `failed`, and a run with mode `off` writes no line

### Requirement: The brain-daily command uses all scopes
`devops roadmap brain daily` SHALL offer `--all-scopes` and SHALL not offer `--repo`; with `--all-scopes` it SHALL run the daily step for each repository of `service.repos` and the proposals step for the owner scope. The `repair`, `consolidate` and `evaluate` subcommands SHALL keep `--repo`.

#### Scenario: The command options
- **WHEN** a test calls `devops roadmap brain daily --help` and runs the command with `--all-scopes` in `tests/commands/test_roadmap_brain.py`
- **THEN** the help lists `--all-scopes` and no `--repo`, and the command calls `brain_upkeep.run_daily` for each configured repository and the proposals step for the owner scope

### Requirement: Consolidate reads durable entries at run time
The `consolidate` step SHALL read the `brain-entries` hash at run time, embed each active entry with the run embedder, select the 5 nearest unlabelled pairs by cosine similarity, send them to the review, and record the count as `cases_recorded`. It SHALL write no relation label.

#### Scenario: The consolidate step reads entries written by the proposals step
- **WHEN** a test seeds 10 unlabelled entries with links in the fake `valkey-roadmap`, calls `brain_upkeep.run_consolidate` with mode `on` and a recorder review, and asserts the review receives 5 cases in `tests/roadmap/test_roadmap_brain_daily.py`
- **THEN** the review receives 5 cases, and the consolidate step reads the entries from the `brain-entries` hash

### Requirement: Evaluate reads durable entries at run time
The `evaluate` step SHALL read the `brain-entries` hash at run time, score at most 300 active entries deterministically, record the count as `entries_scored`, and write no entry status field.

#### Scenario: Evaluate scores the durable entries
- **WHEN** a test seeds 350 active entries in the fake `valkey-roadmap` and calls `brain_upkeep.run_evaluate` with mode `on` in `tests/roadmap/test_roadmap_brain_daily.py`
- **THEN** 300 entries are scored, `entries_scored` is 300, and the store holds no status field
