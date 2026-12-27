## REMOVED Requirements

### Requirement: A left-out item counts and logs its reason

**Reason**: The row runs in a sweep, where no log holds the line, and the rule "once, until the kind changes" was in the memory of one process (#11849).

**Migration**: Read the label `reason` of `devops_cli_roadmap_stage_total`, or run `devops roadmap explain <n>` for one item.

## ADDED Requirements

### Requirement: A left-out item counts under its reason
A stage round SHALL count a skipped item in `devops_cli_roadmap_stage_total` with the label `reason`, a bounded kind of the rule that left it out, such as `title_type`, `held`, `returned` or `rejected`, and `none` for another result. It SHALL log no line for a left-out item. `devops roadmap explain` SHALL give the text of the reason of one item.

#### Scenario: Each result carries a reason label
- **WHEN** a round leaves one item out for its title type, stages one, returns one and finds one rejected
- **THEN** the counter has one point each for `title_type`, `returned` and `rejected` under `skipped`, and one for `none` under `staged`

#### Scenario: Each round counts the reason that it finds
- **WHEN** three rounds leave one item out, the first two for its title type and the third for the label `needs-split`
- **THEN** the counter holds 2 for `title_type` and 1 for `needs_split`

#### Scenario: A person asks for the reason of one item
- **WHEN** a live check runs `devops roadmap explain <n> --repo <owner/repo>` for an open item that the row `stage` leaves out
- **THEN** the line `Stage job: no.` gives the reason
