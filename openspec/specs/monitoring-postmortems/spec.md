# monitoring-postmortems Specification

## Purpose

Versioned service postmortems documenting SLO budget breaches, pinned telemetry queries, retention gaps, and linked remediation issues.

## Requirements

### Requirement: Gateway postmortem records figures, data gap, and T10 tables
`docs/postmortems/2026-11-05-litellm-gateway-failures.md` SHALL use the eight SRE outline headings and T10 tables, pin queries with `start=`/`end=` and measurement time, state the aged-out data gap without guessing a root cause, link `#8624`, omit private addresses or handles, and appear in `.nav.yml`.

#### Scenario: Strict docs build and structure check
- **WHEN** `uv run devops docs site build --strict` and secret scanning run on the repository
- **THEN** the postmortem builds cleanly in navigation with zero secret findings and all required sections and tables present
