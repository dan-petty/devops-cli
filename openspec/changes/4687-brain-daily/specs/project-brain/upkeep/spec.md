## ADDED Requirements

### Requirement: Brain command group
The CLI SHALL provide `devops roadmap brain` with subcommands `daily`, `repair`, `consolidate`, and `evaluate`, supporting `--dry-run` with zero external requests.

#### Scenario: Subcommands parse and dry-run sends no requests
- **WHEN** `devops roadmap brain <subcommand> --help` or `--dry-run` runs
- **THEN** each command exits 0 without sending GitHub or Valkey requests

### Requirement: Daily task sequence and bounds
The `daily` task SHALL run `repair`, `signals`, `consolidate`, and `evaluate` in order without calling `due_jobs`, starting in `RowMode` `plan` and enforcing the hard `0.10` USD ceiling.

#### Scenario: Daily run obeys plan mode and ceiling
- **WHEN** `daily` runs with default settings or when spend reaches `0.10` USD
- **THEN** `plan` makes no writes, and reaching the USD ceiling stops before exceeding it with `result=partial`

### Requirement: Brain repair bounds and durability
`repair` SHALL delete off-repository keys before the `1,000`-key orphan deletion bound, rebuild index keys via temporary keys and `RENAME`, check up to `100` links, repair missing `valkey-devops` TTLs, correct up to `10` item blocks, create the tracker issue once, and count missing insights in `devops_cli_brain_undurable_entries`.

#### Scenario: Bounded repair preserves durability contract
- **WHEN** `repair` runs across blocks, orphan keys, and missing insights
- **THEN** bounds hold and insights absent from Valkey are counted without rebuilding from comments

### Requirement: Selections skip the tracker issue
Each roadmap selection (`intake`, `refine`, `alternatives`, and `stage`) SHALL skip an issue carrying `type/epic` and the brain tracker marker.

#### Scenario: One tracker issue and one item
- **WHEN** selection runs over a store holding both a tracker issue and a normal item
- **THEN** each selection returns the normal item only

### Requirement: Consolidate rules and bounds
`consolidate` SHALL apply deterministic merges (`tool_id`, `(repo, path)`, Jaccard >= `0.5`), change at most `200` entries, judge at most `10` unjudged shortlists, ask at most `20` shadow `brain.merge_same_need` questions, and write no due mark.

#### Scenario: Bounded consolidate merges cleanly
- **WHEN** `consolidate` runs over unjudged shortlists, pairs, and rule merges
- **THEN** bounds are enforced and no `brain-consolidate` key is created

### Requirement: Evaluate scoring and shadow checks
`evaluate` SHALL score at most `300` entries deterministically from freshness, source state, use, and support, mark low-scoring entries `stale` or `weak`, ask at most `50` shadow `brain.entry_quality` questions, and make zero generative calls.

#### Scenario: Bounded evaluate marks stale entries
- **WHEN** `evaluate` runs across 350 entries
- **THEN** 300 entries are scored, stale unused entries are marked `stale`, and zero generative calls occur

### Requirement: Transactions, audit trail, and instruments
Upkeep tasks SHALL apply changes atomically via `WATCH/MULTI/EXEC`, stop cleanly between transactions on `SIGTERM` (`result=stopped`, exit `0`), exit `75` on Valkey connection failure, emit IDs-only JSON logs and `brain-events` `XADD` entries with zero hidden comment blocks, and update all five `devops_cli_brain_*` instruments.

#### Scenario: Safe stop and audit telemetry
- **WHEN** a Valkey connection error or `SIGTERM` occurs during upkeep
- **THEN** connection errors exit `75` with zero GitHub calls and `SIGTERM` records `result=stopped` exiting `0`

### Requirement: Daily Workflow manifests
`k8s/devops/workflowtemplate-roadmap-brain.yaml` and `k8s/devops/cronworkflow-brain-daily.yaml` SHALL define `roadmap-brain` (`row=brain`, Service image, mutex `brain`, retry on exit `75`, deadline `3000` s) and `brain-daily` (`30 2 * * *` UTC, `Forbid`, `3600` s deadline).

#### Scenario: Validate brain workflow manifests
- **WHEN** `devops k8s check` validates the manifests
- **THEN** both manifests render and pass with zero errors
