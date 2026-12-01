## ADDED Requirements

### Requirement: Merged diff lines and changed files in shadow report
The `--from-shadow` report SHALL use `get_closing_pull`, `get_pull`, and `get_compare_files` to compute changed lines (`sum(file.changes)`) and `changed_files`, treating missing merged PRs or truncated compares as no signal.

#### Scenario: Merged PR compare gives primary and additional signals
- **WHEN** a closed item holds a shadow mark and a merged closing PR with two compared files (`changes` 100 and 50)
- **THEN** the report records 150 changed lines and 2 changed files

#### Scenario: No merged pull request or truncated compare counts as no signal
- **WHEN** a closed item has no closing PR or a truncated compare result
- **THEN** the item counts as `no_signal` and is excluded from the match share

## MODIFIED Requirements

### Requirement: The report of the shadow records
`devops roadmap eval jev --from-shadow` SHALL join `intake.jev_shadow` marks with current labels and legacy `priority` marks, score `effort` against merged closing-PR changed lines (`changes` sum), record changed files, fit or load Low/Medium/High edges via `effort_signal_edges.json`, state the >=100 closed-item bar before the data, and make no model request or write.

#### Scenario: A person changes a label
- **WHEN** Jev answered P1-High, the `triage` model answered P2-Medium, and a person set P1-High
- **THEN** the report counts one record where only Jev equals the final label

#### Scenario: No issue holds a mark
- **WHEN** no issue holds the mark
- **THEN** the report says so and names the setting `shadow`

#### Scenario: A dry run
- **WHEN** the command runs with `--from-shadow --dry-run`
- **THEN** it opens no store and makes no request

## REMOVED Requirements

### Requirement: Merged diff lines, changed files, and trace seconds in shadow report
**Reason**: The job record holds no trace (#8040).
**Migration**: None.
