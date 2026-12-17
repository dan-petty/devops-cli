## MODIFIED Requirements

### Requirement: Split on the series limit
A count grade query SHALL split its window in half down to a `1h` floor and sum the partial vectors when Loki returns HTTP 400 with `maximum number of series`.

#### Scenario: Counts query on a store over the series limit
- **WHEN** Loki answers the `[7d]` `COUNTS` query with HTTP 400 naming `maximum number of series` and answers both `[84h]` half-window queries
- **THEN** `grade_report` queries both `[84h]` halves at `end - 84h` and `end` and returns their summed counts

#### Scenario: The efficiency counts of the grade check over the series limit
- **WHEN** the `grade-check` step reads the success counts of its efficiency signal and Loki answers the `[7d]` query with HTTP 400 naming `maximum number of series`
- **THEN** the step reads both `[84h]` halves and divides the token and seconds sums by the summed counts
