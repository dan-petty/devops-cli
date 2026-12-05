# monitoring-postmortems Specification

## Purpose
Versioned service postmortems documenting SLO budget breaches, pinned telemetry queries, retention gaps, and linked remediation issues.

## ADDED Requirements

### Requirement: Gateway postmortem records figures, data gap, and T10 tables
`docs/postmortems/2026-11-05-litellm-gateway-failures.md` SHALL use the eight SRE outline headings in order (`Summary`, `Impact`, `Timeline`, `Root Cause`, `Trigger`, `Detection`, `Resolution`, `Action Items`), include T10 columns for Timeline (`Time (UTC)`, `Event`) and Action Items (`Item`, `Type`, `Owner role`, `Issue`, `State`), pin Prometheus/Loki queries with `start=`, `end=`, and measurement time, state the aged-out `2026-10-24` to `2026-11-05` data gap without guessing a root cause, link `#8624`, omit private addresses or handles, and appear in `.nav.yml` for strict docs builds.

#### Scenario: Strict docs build and structure check
- **WHEN** `uv run devops docs site build --strict` and secret scanning run on the repository
- **THEN** the postmortem builds cleanly in navigation with zero secret findings and all required sections and tables present
