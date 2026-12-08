# adr-0060-renovate-pins Specification

## Purpose
Consolidation of self-hosted Renovate chart rules, repository preset/merge automation, security perimeter, and git image digest pinning into ADR 0060, superseding ADR 0027 and ADR 0040.

## ADDED Requirements

### Requirement: ADR 0060 supersedes ADRs 0027 and 0040
`docs/adr/0060-self-hosted-renovate-updates-each-pin-in-its-manifest.md` SHALL supersede ADRs `0027` and `0040` bidirectionally, hold `kind: tool` with plain `Leaving the Tool` labels, and preserve `rejects()` verdicts for rejected alternatives (`argocd-image-updater`, `Mend Renovate`, `renovate-operator`, `Dependabot`) while admitting `Renovate` and `Renovate Helm chart`.

#### Scenario: Census replay and invariant checks pass with ADR 0060 in force
- **WHEN** `tests/invariants/test_adr_records.py`, `tests/invariants/test_adr_superseded_citations.py`, and `tests/roadmap/test_roadmap_adr.py` run
- **THEN** all invariants, census cases, and headroom checks pass with updated citations in `CONTRIBUTING.md`, `docs/CLUSTER.md`, `docs/SERVICE_PATTERNS.md`, and `src/devops_cli/config/constants.py`
