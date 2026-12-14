## MODIFIED Requirements

### Requirement: Useful share of answers
The useful share SHALL be the count of answered items whose status changed or that closed within 7 days of the answer, divided by the count of answered items. A run without `--plan` SHALL mark each answered item once after its 7 days and add one count of `devops_cli_roadmap_row_useful_total` with `row="resolve"`.

#### Scenario: Two answered items, one changed
- **WHEN** a unit test gives the useful-share function two answered items, and one item changed state within 7 days
- **THEN** the function returns 0.5.

#### Scenario: A status change within 7 days
- **WHEN** an item got its answers 10 days ago and its status changed 8 days ago
- **THEN** the run marks `resolve.useful` as `true` and reports a useful share of 1.0.
