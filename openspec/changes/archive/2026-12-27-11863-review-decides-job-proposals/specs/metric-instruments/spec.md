# metric-instruments delta

## MODIFIED Requirements

### Requirement: Brain review counter
`devops_cli_brain_review_total` SHALL be a counter with the attributes `class` and `verdict`, declared in `INSTRUMENTS`. It SHALL count each case that the brain review judged, with a pair of `REVIEW_VERDICTS`. `none` SHALL be a case with no verdict. `devops roadmap brain` SHALL create a zero child of each pair before the first task runs.

#### Scenario: A daily command starts the counter
- **WHEN** a test primes the brain task series for the `daily` command and reads the exporter
- **THEN** the exporter holds a `devops_cli_brain_review_total` sample with the value 0 for each of the 16 pairs, and no sample for another pair

#### Scenario: The pairs of the counter
- **WHEN** a person reads `REVIEW_VERDICTS`
- **THEN** it holds `topic` with `add`, `refuse` and `none`, `approval` with `approve`, `publish`, `refuse` and `none`, `conflict` with `stale` and `none`, `due` with `confirm`, `stale` and `none`, and `pair` with `distinct`, `conflict`, `supersede` and `none`
