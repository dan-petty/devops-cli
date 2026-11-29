# gh-api-native-cli Specification

## Purpose

How `devops gh api` delegates pagination (`--paginate`, `--slurp`), filtering (`--jq`), and response caching (`--cache <duration>`) natively to `gh api` while enforcing agent write guards and counting one pacing-ledger request per call.

## Requirements

### Requirement: Pagination passes to gh
`devops gh api` SHALL pass `--paginate` to `gh api` when specified.

#### Scenario: Paginated read
- **WHEN** `devops gh api repos/o/r/issues --paginate` runs against the gh process double
- **THEN** the double records `api repos/o/r/issues --paginate`

### Requirement: Slurp passes to gh
`devops gh api` SHALL pass `--slurp` to `gh api` when specified.

#### Scenario: Slurp of all pages
- **WHEN** `devops gh api repos/o/r/issues --paginate --slurp` runs against the gh process double
- **THEN** the double records `api repos/o/r/issues --paginate --slurp`

### Requirement: Cache duration passes to gh
`devops gh api` SHALL pass `--cache <duration>` to `gh api` when `--cache` is given.

#### Scenario: Cached read
- **WHEN** `devops gh api user --cache 60m` runs against the gh process double
- **THEN** the double records `api user --cache 60m`

### Requirement: The custom cache option is gone
`devops gh api` SHALL NOT accept `--cache-ttl`.

#### Scenario: Removed option
- **WHEN** `devops gh api --help` runs
- **THEN** output shows `--cache` and omits `--cache-ttl`

### Requirement: The jq filter passes to gh
`devops gh api` SHALL pass `--jq` / `-q` to `gh api` when specified.

#### Scenario: Filter on each page
- **WHEN** `devops gh api repos/o/r/issues --paginate --jq .number` runs against the gh process double
- **THEN** the double records `api repos/o/r/issues --paginate -q .number`

### Requirement: The page module is deleted
The package SHALL NOT contain `devops_cli.github.api_pages`.

#### Scenario: Import of removed module
- **WHEN** importing `devops_cli.github.api_pages`
- **THEN** `ModuleNotFoundError` is raised

### Requirement: The response cache is deleted
`run_gh` SHALL forward each read to `gh` without caching earlier responses.

#### Scenario: Two equal reads
- **WHEN** `devops gh api user --cache 60m` runs twice against the gh process double
- **THEN** the double records two invocations

### Requirement: The ledger counts one request for each call
The pacing ledger SHALL record one request per `gh api` invocation.

#### Scenario: Paginated read of two pages
- **WHEN** `devops gh api repos/o/r/issues --paginate` runs once
- **THEN** the request metric increments by one

### Requirement: The agent write guard stays
`devops gh api` SHALL enforce agent write restrictions before invoking `gh`.

#### Scenario: Guarded write
- **WHEN** an agent sends a write via `devops gh api -X POST repos/o/r/issues/1/transfer` or another protected route
- **THEN** the command exits non-zero and records no `gh` invocation
