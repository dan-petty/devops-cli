## REMOVED Requirements

### Requirement: Bounded size_bucket and item_class labels
**Reason**: The scenario of the requirement says that `prime_service_counters` starts the implement counters at zero. A row pod counts them, and the Service starts none of them (#11126).
**Migration**: None. The labels and their values stay, in the requirement "The size and item class labels hold fixed values".

## ADDED Requirements

### Requirement: The size and item class labels hold fixed values
`devops_cli_roadmap_stage_total` SHALL include `size_bucket` (`none`, `s`, `m`, `l`, `xl`) and `item_class` (values in `CONST_BRANCH_TYPES`, defaulting to `chore`). `devops_cli_service_implement_jobs_total` SHALL include `size_bucket` alongside `repo`, `item_class` and `result`. `devops_cli_service_implement_failures_total` SHALL keep `class` and `repo` only (#8023).

#### Scenario: A failed implement Job
- **WHEN** the row `implement` records a failed Job of an item with the title `feat: add a command` and the size bucket `m`
- **THEN** the Jobs counter has the labels `item_class="feat"` and `size_bucket="m"` beside `repo` and `result`, and the failures counter has the labels `class` and `repo` only
