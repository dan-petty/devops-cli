# Proposal: Prose-Only Claim Decision Point (#8648)

## Why

The deterministic claims audit in `docs-audit` checks only lines containing inline code spans, skipping prose-only feature claims in `README.md`, guides, ADRs, and OpenSpec requirements. Routing prose-only claims through a registered decision point adds bounded, reviewable coverage without bypassing ADR 0044.

## What Changes

- Add decision point `docs.prose_claim` with bands `continue`, `review`, and `flag` and 0-case start cuts in `src/devops_cli/roadmap/steps/docs_audit_prose_claim.py` and `docs_audit_prose_claim_cuts.json`.
- Register `docs.prose_claim` in `REGISTRY`, `POINT_CUTS`, `FIT_BAR_POINTS`, and `docs/roadmap/decision-points.md`.
- Add `roadmap.docs_audit.prose_claim_limit` (default `50`) and rotate the evaluated prose-only claim window each ISO week.
- Emit one `possible missing implementation` group only when `docs.prose_claim` runs in mode `on` and returns band `flag`.
- Regenerate settings documentation and add offline tests in `tests/roadmap/steps/test_roadmap_step_docs_audit.py` and `tests/config/test_decision_point_settings.py`.
