# roadmap-stage-size Specification

## Purpose

Persistent `stage.size` job record key, plan size measurement, bounded `size_bucket` and `item_class` labels across stage and implement counters, and synchronized docs.

## Requirements

### Requirement: Stage size record key
`StageRecordKey` SHALL include `SIZE = "stage.size"`, and `_stage_one` SHALL write `stage.size` with `groups`, `tasks`, `requirements`, and `paths` when it stages an item's plan.

#### Scenario: Stage record holds size metrics on publish
- **WHEN** `_stage_one` writes a plan with 3 numbered groups, 9 checkbox tasks, 4 requirement headings, and 12 distinct planned paths
- **THEN** the item's `stage.size` record holds `groups=3`, `tasks=9`, `requirements=4`, and `paths=12`

### Requirement: Stage size survives branch removal
`STAGE_PLAN_KEYS` and `STAGE_REMOVAL_KEYS` SHALL exclude `StageRecordKey.SIZE` so `_remove_staged` keeps `stage.size` on closed items.

#### Scenario: Removal leaves stage.size intact
- **WHEN** `_remove_staged` removes the staged branch and clears plan keys for an item holding `stage.size`
- **THEN** `stage.size` remains readable with the same values

### Requirement: Numbered group counting
Plan size counting SHALL count only top-level level-2 Markdown headings matching `## <n>. <title>` and ignore headings inside fenced code blocks.

#### Scenario: Criteria headings and fenced headings are excluded
- **WHEN** a `tasks.md` contains `## 1. First`, `## 2. Second`, `## Criteria`, and a fenced block containing `## 3. Example`
- **THEN** the measured `groups` count is `2`

### Requirement: Bounded size_bucket and item_class labels
`devops_cli_roadmap_stage_total` SHALL include `size_bucket` (`none`, `s`, `m`, `l`, `xl`) and `item_class` (values in `CONST_BRANCH_TYPES`, defaulting to `chore`), `devops_cli_service_implement_jobs_total` SHALL include `size_bucket` alongside `repo`, `item_class`, and `result`, and `devops_cli_service_implement_failures_total` SHALL keep `class` and `repo` only (#8023).

#### Scenario: Service primes and emits bounded label sets
- **WHEN** `prime_service_counters` initializes the Service metrics for one repository
- **THEN** all `5 * len(CONST_BRANCH_TYPES)` combinations of `size_bucket` and `item_class` exist at zero on `devops_cli_service_implement_jobs_total`, and `devops_cli_service_implement_failures_total` primes `len(FailureClass)` label sets with `class` and `repo` only

### Requirement: Telemetry and workflow documentation
`docs/TELEMETRY.md` SHALL document `size_bucket` and `item_class` for `devops_cli_roadmap_stage_total` and `devops_cli_service_implement_jobs_total`, document `class` and `repo` for `devops_cli_service_implement_failures_total`, and `docs/ROADMAP_WORKFLOW.md` SHALL document `stage.size` in the stage record key table.

#### Scenario: Docs generation stays in sync
- **WHEN** `uv run devops docs generate --check` and `uv run devops docs check` run
- **THEN** both pass without drift
