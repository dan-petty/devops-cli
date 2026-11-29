# research-releases Specification

## Purpose

Reads upstream dependency versions and release-note links from a Renovate JSON report, queries `endoflife.date` API v1 for end-of-life status under a per-sweep request limit, exposes `devops research releases`, and feeds end-of-life status into `devops research sweep` actionability (#3907).

## Requirements

### Requirement: Watch entry names the eol product
The watch list SHALL accept an optional `eol` product on a `[[watch]]` or `[[pin]]` entry and SHALL still reject any other unknown key.

#### Scenario: Recorded watch file with an eol product
- **WHEN** a recorded watch file names `eol = "litellm"` on an entry
- **THEN** `read_watch_list` returns that entry with `eol == "litellm"`, and unknown keys still fail validation

### Requirement: Renovate report row
The release report SHALL produce one row for each dependency named in the Renovate JSON report with its current version, newer version, release-notes URL (empty when absent), and `behind` flag.

#### Scenario: Recorded Renovate report
- **WHEN** the reader reads a recorded Renovate JSON file whose dependency has a newer version and release-notes URL
- **THEN** the row holds the current version, new version, release-notes URL, and `behind=True`

### Requirement: End-of-life row, no source, and host/request limits
The `endoflife.date` collector SHALL query only `https://endoflife.date/api/v1/products/<product>` using public-API egress, record `eolFrom` and `is_eol` for matching cycles, mark components without an `eol` product as `no source` without issuing HTTP calls, and stop after `research.max_requests_per_sweep` requests while recording `requests_made` and `request_limit`.

#### Scenario: Recorded endoflife.date answer and request cap
- **WHEN** recorded `endoflife.date` API v1 answers mark a pinned cycle past `eolFrom` and another run hits `research.max_requests_per_sweep`
- **THEN** the EOL row carries `eolFrom` and `is_eol=True`, components without `eol` stay `no source` with 0 HTTP requests, requests go only to `endoflife.date`, and requests stop at `max_requests_per_sweep`

### Requirement: Report output
`devops research releases` SHALL print a table (and dry-run plan for `--dry-run`) and SHALL emit the serialized `ReleaseReport` for `--json` or `--format yaml`.

#### Scenario: JSON output
- **WHEN** `devops research releases --root <repository> --report <fixture> --json` runs on recorded inputs
- **THEN** stdout holds JSON for the typed `ReleaseReport` with Renovate rows, EOL rows, and request counters

### Requirement: End-of-life feeds the sweep
`is_actionable` and `run_sweep` SHALL treat an advisory finding whose component is marked past end-of-life in the release report as actionable regardless of advisory severity, filing an intake candidate and counting it in `devops_cli_research_open_findings`.

#### Scenario: End-of-life component with a low advisory
- **WHEN** the release report marks a component of a low-severity finding as `is_eol=True`
- **THEN** `run_sweep` files an intake candidate for that finding and `open_findings` counts it
