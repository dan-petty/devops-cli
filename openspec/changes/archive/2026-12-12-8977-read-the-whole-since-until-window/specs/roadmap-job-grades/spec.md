## MODIFIED Requirements

### Requirement: Release compare version window and paged result-line read
`version_compare` SHALL split attempts into an after window from the first result line of version `V` to `now` (capped at 7 days) and a before window covering the 7 days before `V`'s first merge, excluding the gap between merge and first line, and the result-line reader SHALL read all pages from Loki `/loki/api/v1/query_range` through `read_loki_window`, so that an entry whose timestamp is the oldest timestamp of a page is returned.

#### Scenario: Window bounds exclude gap and out-of-window lines
- **WHEN** a fixture places result lines inside the after window, inside the before window, in the gap between merge and first result line, and outside both windows
- **THEN** the compare window helper returns only the attempts inside the before and after windows

#### Scenario: Paged reader collects all pages
- **WHEN** a fake Loki endpoint returns two pages of result lines
- **THEN** the reader returns the result lines from both pages

#### Scenario: An entry at the oldest timestamp of the first page
- **WHEN** the fake Loki returns only the entries with `start` not later than the timestamp and the timestamp below `end`, a full first page, and a second page that holds one more entry with the oldest timestamp of the first page
- **THEN** `read_result_lines` returns that entry
