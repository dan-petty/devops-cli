# ai-run-store Specification

## Purpose

Keep benchmark and evaluation run records in the local data directory without a shared Valkey run index.

## Requirements

### Requirement: Local-only evaluation run store
`devops_cli.ai.run_store` SHALL define no `RunIndex` class and no `RunIndexNotConfiguredError`, SHALL open no Valkey connection, and SHALL store and read evaluation runs from the local data directory with `SavedRun.shared` set to `False`.

#### Scenario: Recorded runs stay in the local data directory
- **WHEN** `record_run` saves a run and `load_runs` reads it back
- **THEN** the run file exists in the local data directory and `SavedRun.shared` is `False`

### Requirement: Stop connect and remove reindex
`devops ai runs` SHALL expose no `reindex` subcommand, and `devops ai runs connect` SHALL exit with status 1 and print a message naming the local run store.

#### Scenario: Connect reports removal and reindex is absent
- **WHEN** a user runs `devops ai runs --help` and `devops ai runs connect`
- **THEN** `--help` lists no `reindex` subcommand, and `connect` exits 1 naming the local run store

### Requirement: No valkey-runs references in source
`src/devops_cli/` SHALL hold no `valkey-runs` service name, no `valkey-runs-auth` cluster secret row, no `llm/valkey-runs.yaml` entry in `MANIFESTS_BY_STACK`, and no `runs.index_url` or `runs.index_password` setting.

#### Scenario: Stack manifests exclude valkey-runs
- **WHEN** a test inspects `MANIFESTS_BY_STACK`
- **THEN** no stack lists `llm/valkey-runs.yaml`
