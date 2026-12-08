# Spec Delta

## ADDED Requirements

### Requirement: Split fans out over the repositories of the Service
When `--repo` and `--item` are absent, `devops roadmap split` SHALL run for each repository of `service.repos` and SHALL take at most `--limit` items over all repositories, and at most 2 items when `--limit` is absent. `--item` SHALL name an item of one repository: the repository of `--repo`, else the origin of the working folder. When `service.repos` is empty, the command SHALL exit 0 with a message and SHALL send no request.

#### Scenario: Two repositories with a fake store
- **WHEN** `devops roadmap split --plan --limit 2` runs with no `--repo`, in a folder that is not a git checkout, with two repositories in `service.repos` and a fake store
- **THEN** the run reads both repositories, takes at most 2 items in total, and prints the plan of each repository under its own heading

#### Scenario: No limit bounds the whole run
- **WHEN** `devops roadmap split --plan` runs with no `--limit` and two repositories of `service.repos` that each hold 2 due items
- **THEN** the run takes 2 items in total

#### Scenario: An item number names one repository
- **WHEN** `devops roadmap split --plan --item 3` runs with no `--repo`, in a checkout whose origin is one repository of `service.repos`, with two repositories in `service.repos`
- **THEN** the run reads that repository only

#### Scenario: An empty repository list
- **WHEN** `devops roadmap split --plan` runs with an empty `service.repos` and a fake HTTP client
- **THEN** the command exits 0, prints the message that names no repository, and the fake HTTP client records no request

### Requirement: The split row is a CronWorkflow only
The `split` row SHALL hold no place in `DEFAULT_DUE_TABLE` (`src/devops_cli/roadmap/run.py`), so `service_lanes()` returns no lane that holds it and CronWorkflow `roadmap-split` is its only schedule, and `docs/roadmap/jobs.md` SHALL name `#4819` for `split` and remove the `#4812` `group` row.

#### Scenario: The lanes and the due table hold no split row
- **WHEN** A test calls `service_lanes()` and reads `DEFAULT_DUE_TABLE`
- **THEN** no lane holds a row named `split` and `DEFAULT_DUE_TABLE` holds no row named `split`

#### Scenario: The split adapter leaves the row table
- **WHEN** `git grep -n '_run_split_adapter' -- src/` runs
- **THEN** it prints no line and exits 1

#### Scenario: The jobs document names the schedule
- **WHEN** `git grep -n -F -e '#4819' -e '#4812' -- docs/roadmap/jobs.md` runs
- **THEN** it prints the `split` line with `#4819` and prints no line with `#4812`

## MODIFIED Requirements

### Requirement: Plan, dry-run, and run bounds
`--plan` SHALL write nothing to GitHub, `--dry-run` SHALL send zero external requests, and runs SHALL stop at `--limit` items over the repositories of the Service, at 2 items of one repository, at 5 parts per item, at 10 parts per day, at 300,000 tokens per item, and at 0.05 USD per run.

#### Scenario: Plan, dry-run, and item bound
- **WHEN** `split` runs with `--plan`, `--dry-run`, 3 due items, or `--limit 1` over two repositories that each hold a due item
- **THEN** `--plan` writes nothing, `--dry-run` makes zero requests, the 3-item run stops before item 3, and the `--limit 1` run stops after the first item of the first repository

## REMOVED Requirements

### Requirement: Split row in due table and jobs schedule
**Reason**: The `split` row leaves `MODEL_ROWS`, so `DEFAULT_DUE_TABLE` holds no `split` row, `service_lanes()` holds no lane for it, and CronWorkflow `roadmap-split` is the only schedule of the row. The requirement named a due predicate that the row no longer has.
**Migration**: None. `devops roadmap split --repo owner/name` runs the row by hand, and CronWorkflow `roadmap-split` runs it in `plan` mode every 6 hours. `docs/roadmap/jobs.md` keeps its `split` line with `#4819`.
