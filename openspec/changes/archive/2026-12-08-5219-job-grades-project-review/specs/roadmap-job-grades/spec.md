## MODIFIED Requirements

### Requirement: Shared `devops-signal` comment link format
`signal_link` SHALL parse and format `<!-- devops-signal {...} -->` HTML comment blocks with at most 20 lines and widened key fields where optional `value` is a number or boolean only, raising `SignallinkError` in strict mode and recording refused lines via `scan_signal_links`, while reading `devops-job-grade` markers as `kind="job_grade"`.

#### Scenario: Signal link round-trip, job-grade mapping, and strict validation
- **WHEN** valid links round-trip through format and parse, a `devops-job-grade` marker is parsed, and inputs with a string `value`, unknown field, or 21 lines are parsed
- **THEN** valid links round-trip identically, the marker yields `kind="job_grade"`, and invalid inputs raise `SignallinkError`

#### Scenario: Key fields without value parse cleanly and invalid lines do not hide sibling links
- **WHEN** a Markdown body contains `usage_error`, `config`, `job_grade`, `job_efficiency`, or `tool_error` links without `value`, alongside one invalid `devops-signal` block
- **THEN** `scan_signal_links` returns every valid link and records the invalid block with its line number and raw text
