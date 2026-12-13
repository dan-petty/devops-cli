# project-brain/upkeep Specification

## Purpose

The upkeep of the project brain of each repository (ADR 0072 item 6): the daily run `brain-daily` and the weekly run `brain-weekly`, their modes and USD ceilings, the store `valkey-roadmap` that keeps the derived data of the brain, and the steps repair, signals, consolidate and evaluate.

## Requirements

### Requirement: The daily run judges the shortlists of the consolidate job
The consolidate step of `devops roadmap brain daily` SHALL run the job of `devops roadmap consolidate`: it SHALL build the shortlists of the open items and SHALL judge at most `DEFAULT_ROADMAP_CONSOLIDATE_JUDGED` shortlists with no judge result. It SHALL hold the count of shortlists with no judge result in the `unjudged` field of its run record. A shortlist that a run leaves SHALL wait for the next daily run.

#### Scenario: Twelve shortlists with no judge result
- **WHEN** a test runs `devops roadmap brain daily --confirm` with `roadmap.brain.mode` at `on`, the `roadmap_store` and `roadmap_state_valkey` fixtures, 24 open items in 12 pairs whose two bodies are the same, and a scripted judge
- **THEN** the judge gets at most 10 calls, the run record of the consolidate task holds `unjudged` at `2`, and the run exits 0

### Requirement: The daily run stops at the daily ceiling
The step SHALL pass the remaining ceiling of the setting `roadmap.brain.daily_cap_usd`, at most 0.10 USD, to the job, which SHALL stop before the next judge call would pass it. The step SHALL count the shortlists that it leaves, and a run that the ceiling stopped SHALL end with result `partial`.

#### Scenario: The judge cost reaches the ceiling before ten calls
- **WHEN** a test runs the daily command with 12 shortlists that have no judge result, a judge that costs 0.01 USD a call and `roadmap.brain.daily_cap_usd` at 0.05 USD
- **THEN** the judge gets at most 5 calls, the run spends at most 0.05 USD, the run record of the consolidate task holds `unjudged` at `7`, and the daily run ends with result `partial`

### Requirement: The daily run judges no case that holds a judge result
The step SHALL read the judge result of each case from `valkey-roadmap` before a model call and SHALL make no call for a case that holds a result. A second run over the same store SHALL judge the shortlists that hold no result only. A store that does not answer SHALL give a miss, and the run SHALL judge the case.

#### Scenario: A second run on the same store
- **WHEN** a test runs the daily command a second time on the same fake `valkey-roadmap`, with the plan file and the progress file of the first run removed, after the first run judged 10 of 12 shortlists
- **THEN** the judge gets calls for the 2 shortlists with no judge result only, and the run record of the consolidate task holds `unjudged` at `0`

### Requirement: The mode of the daily command is the setting behind confirm
`devops roadmap brain daily` SHALL use the mode of the setting `roadmap.brain.mode` when `--confirm` is given, as `devops roadmap step review` does, and SHALL use mode `plan` with no `--confirm`. A run in mode `plan` SHALL make no judge call and SHALL write no key of the store.

#### Scenario: No confirm, or a plan setting
- **WHEN** a test runs the daily command with no `--confirm`, and again with `--confirm` and `roadmap.brain.mode` at `plan`, over the same 12 shortlists and the same scripted judge
- **THEN** each run makes no judge call, writes no `brain-judged` key and exits 0

### Requirement: The roadmap-brain pod reaches its stores
The WorkflowTemplate `roadmap-brain` SHALL give its pod the label `valkey-client: "true"`, `DEVOPS_CLI_VALKEY_PASSWORD` of the cache tier, `DEVOPS_CLI_ROADMAP_STATE_PASSWORD` from key `brain` of Secret `valkey-roadmap-auth`, and `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` of Secret `devops-cli`. Its egress policy SHALL admit TCP 6379 to the pods with `app.kubernetes.io/name: valkey` of namespace `devops`.

#### Scenario: The manifests pass the validators of the repository
- **WHEN** a developer runs `uv run devops k8s lint k8s/devops`, `uv run pre-commit run kubeconform --hook-stage manual --all-files`, `uv run pre-commit run kube-linter --hook-stage manual --all-files` and `uv run pre-commit run argo-lint --hook-stage manual --all-files` after the edit of the template and the new policy
- **THEN** each command exits 0 and reports no error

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
