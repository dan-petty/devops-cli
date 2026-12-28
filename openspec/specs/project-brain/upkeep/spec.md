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
One count SHALL hold the spend of each model call of the daily run, over all scopes and in each mode. The consolidate step SHALL pass the remaining ceiling of the setting `roadmap.brain.daily_cap_usd`, at most 0.10 USD, to the job, which SHALL stop before the next judge call would pass it. The step SHALL count the shortlists that it leaves, and a run that the ceiling stopped SHALL end with result `partial`.

#### Scenario: The judge cost reaches the ceiling before ten calls
- **WHEN** a test runs the daily command with 12 shortlists that have no judge result, a judge that costs 0.01 USD a call and `roadmap.brain.daily_cap_usd` at 0.05 USD
- **THEN** the judge gets at most 5 calls, the run spends at most 0.05 USD, the run record of the consolidate task holds `unjudged` at `7`, and the daily run ends with result `partial`

#### Scenario: One ceiling for all steps of the day
- **WHEN** a test runs the daily command for 2 repositories with scripted steps that each pay 0.03 USD for a model call, in mode `plan` and in mode `on`
- **THEN** the second repository gets a spend of 0.03 USD, and the brain review gets a cap of 0.10 USD with 0.06 USD spent

### Requirement: The daily run judges no case that holds a judge result
The step SHALL read the judge result of each case from `valkey-roadmap` before a model call and SHALL make no call for a case that holds a result. A second run over the same store SHALL judge the shortlists that hold no result only. A store that does not answer SHALL give a miss, and the run SHALL judge the case.

#### Scenario: A second run on the same store
- **WHEN** a test runs the daily command a second time on the same fake `valkey-roadmap`, with the plan file and the progress file of the first run removed, after the first run judged 10 of 12 shortlists
- **THEN** the judge gets calls for the 2 shortlists with no judge result only, and the run record of the consolidate task holds `unjudged` at `0`

### Requirement: The mode of the daily command is the setting behind confirm
`devops roadmap brain daily` SHALL use the mode of the setting `roadmap.brain.mode` when `--confirm` is given, as `devops roadmap step review` does, and SHALL use mode `plan` with no `--confirm`. A run in mode `plan` SHALL judge no shortlist, SHALL write the verdicts of the brain review to the run log only, and SHALL write only derived index data, run records and the planned proposal fields, with no `brain-entries` field and no relation label.

#### Scenario: No confirm, or a plan setting
- **WHEN** a test runs the daily command with no `--confirm`, and again with `--confirm` and `roadmap.brain.mode` at `plan`, over the same 12 shortlists and the same scripted judge
- **THEN** each run judges no shortlist, writes no `brain-judged` key, writes the planned proposal fields only, and exits 0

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
The `daily` task SHALL run `repair`, `proposals`, `consolidate`, and `evaluate` in order without calling `due_jobs`, starting in `RowMode` `plan` and enforcing the hard `0.10` USD ceiling. `repair` SHALL run in full in `plan` mode. After the steps of all scopes, the command SHALL run the task `review` once (#11723). The `proposals` step SHALL run after `repair` and before `consolidate` and `evaluate`.

#### Scenario: Daily run obeys plan mode and ceiling
- **WHEN** `daily` runs with default settings or when spend reaches `0.10` USD
- **THEN** `plan` writes only derived data (the index and the job digests), planned proposal fields and run records, and reaching the USD ceiling stops before exceeding it with `result=partial`

#### Scenario: The recorded step order
- **WHEN** a test passes a recorder for each of the `repair`, `proposals`, `consolidate` and `evaluate` steps to `brain_upkeep.run_daily` with mode `on` in `tests/roadmap/test_roadmap_brain_daily.py`
- **THEN** the recorded order is `repair`, `proposals`, `consolidate`, `evaluate`

### Requirement: Brain repair bounds and durability
`repair` SHALL delete off-repository keys before the `1,000`-key orphan deletion bound, rebuild index keys via temporary keys and `RENAME`, check up to `100` links, repair missing `valkey-devops` TTLs, correct up to `10` item blocks, create the tracking issue once, and run in full in `plan` mode because it writes only derived data.

#### Scenario: Bounded repair preserves durability contract
- **WHEN** `repair` runs across blocks, orphan keys, and missing insights in mode `plan`
- **THEN** bounds hold, insights absent from Valkey are not rebuilt from comments, no `brain-entries` field is written, and no `devops_cli_brain_undurable_entries` series is emitted

### Requirement: Consolidate rules and bounds
`consolidate` SHALL apply deterministic merges (`tool_id`, `(repo, path)`, Jaccard >= `0.5`), change at most `200` entries, judge at most `10` unjudged shortlists, read the `brain-entries` hash at run time, embed each entry that the review can pair, send the 5 nearest unlabelled pairs to the review, and write no due mark.

#### Scenario: Bounded consolidate merges cleanly
- **WHEN** `consolidate` runs over unjudged shortlists, pairs, and rule merges
- **THEN** bounds are enforced and no `brain-consolidate` key is created

### Requirement: Evaluate scoring and shadow checks
`evaluate` SHALL read the `brain-entries` hash at run time, score at most `300` active entries deterministically from freshness, source state, use, and support, record its stale and weak verdicts in the run log only, and make zero generative calls.

#### Scenario: Bounded evaluate marks stale entries
- **WHEN** `evaluate` runs across 350 entries in the `brain-entries` hash
- **THEN** 300 entries are scored, stale unused entries are recorded `stale` in the run log, no entry status field is written, and zero generative calls occur

### Requirement: Transactions, audit trail, and instruments
Upkeep tasks SHALL apply changes via `WATCH/MULTI/EXEC`, stop cleanly on `SIGTERM` (`result=stopped`, exit `0`), exit `75` on Valkey errors, emit IDs-only JSON logs with no `brain-events` stream and no hidden comment blocks, and update the six active `devops_cli_brain_*` upkeep instruments with no undurable gauge.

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
`devops roadmap brain daily` SHALL offer `--all-scopes` and SHALL not offer `--repo`; with `--all-scopes` it SHALL run the daily step for each repository of `service.repos` the proposals step for the owner scope, and then one review of the entries of all scopes. When a step of a repository fails, the command SHALL make no review, because the Workflow runs the command again. The `repair`, `consolidate` and `evaluate` subcommands SHALL keep `--repo`.

#### Scenario: The command options
- **WHEN** a test calls `devops roadmap brain daily --help` and runs the command with `--all-scopes` in `tests/commands/test_roadmap_brain.py`
- **THEN** the help lists `--all-scopes` and no `--repo`, and the command calls `brain_upkeep.run_daily` for each configured repository and the proposals step for the owner scope

#### Scenario: One review for all scopes
- **WHEN** a test runs the command for 2 repositories with scripted steps
- **THEN** the review runs once, after both repositories and the owner scope, and gets the pairs of all 3 scopes

#### Scenario: A step of a repository fails
- **WHEN** the step of the first repository ends with the exit code 75
- **THEN** the second repository and the owner scope get their steps, no review runs, and the command exits 75

### Requirement: Consolidate reads durable entries at run time
The `consolidate` step SHALL read the `brain-entries` hash at run time, embed each approved active entry that holds no `injection` and no `action` mark, select the 5 nearest pairs by cosine similarity whose entries name each other in no label, send them to the review, and record the count as `cases_recorded`. Mode `plan` SHALL also read the entries that the accept step would write and those that wait for approval. The step SHALL write no relation label.

#### Scenario: The consolidate step reads entries written by the proposals step
- **WHEN** a test seeds 10 approved unlabelled entries with links in the fake `valkey-roadmap`, calls `brain_upkeep.run_consolidate` with mode `on` and a recorder review, and asserts the review receives 5 cases in `tests/roadmap/test_roadmap_brain_daily.py`
- **THEN** the review receives 5 cases, and the consolidate step reads the entries from the `brain-entries` hash

#### Scenario: An entry that waits for approval
- **WHEN** a test runs the consolidate step in mode `on` after the proposals step wrote an entry, and again after a verdict of the curator approved it
- **THEN** the first run gives no pair, and the second run gives the pair of that entry and the approved one

#### Scenario: A label on one pair
- **WHEN** entry A holds the label of a pair with entry B
- **THEN** the pair A and B goes to no review, and A goes to the review with a third entry

#### Scenario: The embedding model does not answer
- **WHEN** the run embedder raises that the gateway does not answer
- **THEN** the step writes one warning, records no pair, and ends with its normal result

### Requirement: Evaluate reads durable entries at run time
The `evaluate` step SHALL read the `brain-entries` hash at run time, score at most 300 active entries deterministically, record the count as `entries_scored`, and write no entry status field.

#### Scenario: Evaluate scores the durable entries
- **WHEN** a test seeds 350 active entries in the fake `valkey-roadmap` and calls `brain_upkeep.run_evaluate` with mode `on` in `tests/roadmap/test_roadmap_brain_daily.py`
- **THEN** 300 entries are scored, `entries_scored` is 300, and the store holds no status field

### Requirement: The weekly run resolves its repository from service.repos

`devops roadmap brain weekly` SHALL take its repository from `--repo`, else from the origin of the checkout of the working folder, else from the first repository of `service.repos`, by the rule of the incident step.

#### Scenario: No checkout with a configured service.repos
- **WHEN** a test in `tests/commands/test_roadmap_brain.py` runs `devops roadmap brain weekly --confirm` in a folder that is no checkout, with `service.repos` set to `["acme/one", "acme/two"]` and no `--repo`, and a recorder replaces the weekly run
- **THEN** the run receives `acme/one` as its repository and the command exits 0

#### Scenario: An explicit repository overrides the setting
- **WHEN** a test runs `devops roadmap brain weekly --repo acme/explicit --confirm` with `service.repos` set to `["acme/setting"]` and a recorder replaces the weekly run
- **THEN** the run receives `acme/explicit` as its repository

### Requirement: The weekly run names service.repos when it resolves no repository

When `--repo`, a checkout and `service.repos` all name no repository, `devops roadmap brain weekly` SHALL exit 1 with a message that names `--repo` and `service.repos`.

#### Scenario: No repository source
- **WHEN** a test in `tests/commands/test_roadmap_brain.py` runs `devops roadmap brain weekly --confirm` in a folder that is no checkout, with `service.repos` empty and no `--repo`
- **THEN** the command exits 1 and its error output holds `--repo` and `service.repos`

### Requirement: A brain run ends with exit 75 when the cache store is down
`devops roadmap brain daily --all-scopes --confirm` and `devops roadmap brain repair --confirm` SHALL end with exit code 75, the value of `CONST_EXIT_TEMPFAIL`, when the cache store of `valkey.url` refuses the connection or gives no answer before the timeout, and SHALL send no GitHub request in that case.

#### Scenario: Refused connection in the daily command
- **WHEN** a test in `tests/commands/test_roadmap_brain.py` invokes `devops roadmap brain daily --all-scopes --confirm` with a `service.repos` setting and `open_brain_tiers` replaced by a function that raises `devops_cli.exceptions.valkey.ValkeyConnectionError`
- **THEN** the exit code is 75 and no GitHub request is sent

#### Scenario: Timeout in the daily command
- **WHEN** a test in `tests/commands/test_roadmap_brain.py` invokes `devops roadmap brain daily --all-scopes --confirm` with `open_brain_tiers` replaced by a function that raises `devops_cli.exceptions.valkey.ValkeyTimeoutError`
- **THEN** the exit code is 75

#### Scenario: Refused connection in the repair command
- **WHEN** a test in `tests/commands/test_roadmap_brain.py` invokes `devops roadmap brain repair --confirm` with a repository in `service.repos` and `open_brain_tiers` replaced by a function that raises `devops_cli.exceptions.valkey.ValkeyConnectionError`
- **THEN** the exit code is 75 and the error output holds the message `Valkey unavailable for brain repair`

### Requirement: A brain run that cannot reach the cache store counts one tempfail
A run of `devops roadmap brain daily --all-scopes --confirm` or `devops roadmap brain repair --confirm` that cannot reach the cache store SHALL add 1 to `devops_cli_brain_task_runs_total{result="tempfail"}` for its task, and SHALL set no value of `devops_cli_brain_task_last_success_timestamp_seconds`.

#### Scenario: Tempfail counter after a refused connection in the daily command
- **WHEN** a test runs `devops roadmap brain daily --all-scopes --confirm` with `open_brain_tiers` replaced by a function that raises `devops_cli.exceptions.valkey.ValkeyConnectionError` and reads the counter through the `otlp` fixture of `tests/support/fakes/otlp.py`
- **THEN** the series `devops_cli_brain_task_runs_total` with the attributes `task=daily` and `result=tempfail` holds 1, and the last success gauge holds no point

#### Scenario: Tempfail counter after a refused connection in the repair command
- **WHEN** a test runs `devops roadmap brain repair --confirm` with `open_brain_tiers` replaced by a function that raises `devops_cli.exceptions.valkey.ValkeyConnectionError`
- **THEN** the series `devops_cli_brain_task_runs_total` with the attributes `task=repair` and `result=tempfail` holds 1

### Requirement: Every Valkey handler of the brain modules catches the project error
Each Valkey handler of `src/devops_cli/commands/roadmap_brain.py`, `src/devops_cli/roadmap/brain_audit.py`, `src/devops_cli/roadmap/brain_jobdigest.py`, `src/devops_cli/roadmap/brain_upkeep.py`, `src/devops_cli/roadmap/consolidate.py` and `src/devops_cli/roadmap/phases/brain.py` SHALL catch `devops_cli.exceptions.valkey.ValkeyError`, the class that `_valkey_failures` of `src/devops_cli/valkey/client.py` raises, and no such handler SHALL name `valkey.exceptions.ValkeyError`.

#### Scenario: A store error in the job digest
- **WHEN** a test in `tests/roadmap/test_brain_jobdigest.py` makes the client of `write_job_digest` and of `read_job_digest` raise `devops_cli.exceptions.valkey.ValkeyConnectionError`
- **THEN** each call raises `BrainStoreError` with the name of the error, and no Valkey error leaves the call

#### Scenario: A scan that gives no step
- **WHEN** a test in `tests/roadmap/test_brain_upkeep_helpers.py` calls `brain_audit.scan_keys` with a tier whose `scan` returns None
- **THEN** the call raises `devops_cli.exceptions.valkey.ValkeyError`

#### Scenario: An unreachable tier in the upkeep steps
- **WHEN** a test in `tests/roadmap/test_roadmap_brain_daily.py` makes `assert_tier_reachable` raise `devops_cli.exceptions.valkey.ValkeyConnectionError`
- **THEN** the repair, consolidate, evaluate and daily steps return result `tempfail` with exit code 75

#### Scenario: A consolidate store that raises
- **WHEN** a test in `tests/roadmap/test_roadmap_consolidate.py` reads and keeps a judgement through a tier that raises `devops_cli.exceptions.valkey.ValkeyConnectionError`
- **THEN** the read gives None and the write gives False

#### Scenario: The store errors of the brain phases
- **WHEN** a test in `tests/roadmap/phases/test_roadmap_phase_brain.py` reads `_STORE_ERRORS` of `devops_cli.roadmap.phases.brain`
- **THEN** the tuple holds `devops_cli.exceptions.valkey.ValkeyError` and not `valkey.exceptions.ValkeyError`, and it holds each error that `ValkeyClient` raises
