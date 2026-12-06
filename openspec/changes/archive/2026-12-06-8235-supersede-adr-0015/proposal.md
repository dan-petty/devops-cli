# Proposal: #8235

## Why

In `#8235`, ADR 0015 (`docs/adr/0015-roadmap-jobs-act-as-a-github-app-on-the-personal-account.md`) has six amendments and three out-of-date facts contradicting the code in force. Per `docs/adr/README.md`, after the third amendment or when the body contradicts code, the next change supersedes the record rather than amending it again.

## What Changes

- Add ADR 0058 (`docs/adr/0058-github-app-token-sets-and-write-guards.md`) with `supersedes: ["0015"]` recording the six token permission sets in force, reasons for Administration writes in drift and onboard sets, write guards (`RouteWriter`, `--confirm`, `--plan`), webhook secret and sender-refusal rules, private-key storage rules, and restated decisions and rejected options from ADR 0015.
- Update ADR 0015 to `status: superseded` with `superseded-by: ["0058"]` and a dated `2026-12-06: Superseded by ADR 0058.` Status History line.
- Replace citations of ADR 0015 in `src/` and `tests/` with ADR 0058.
- Extend `tests/invariants/test_adr_records.py` with content assertions covering ADR 0058.
- Regenerate `docs/adr/README.md` (`uv run devops docs generate`) and update `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` and its comment if needed.

## Capabilities

No observable CLI or service behavior changes (`skip_specs: true`).

## Impact

- Documentation & ADRs: `docs/adr/0058-github-app-token-sets-and-write-guards.md`, `docs/adr/0015-roadmap-jobs-act-as-a-github-app-on-the-personal-account.md`, `docs/adr/README.md`.
- Citation comments/docstrings in `src/` and `tests/`.
- Invariant tests: `tests/invariants/test_adr_records.py`.

Does this change fit one pull request? Yes, superseding one ADR and moving its active citations is one atomic change.

## Feasibility

Verified directly against `docs/adr/0015-roadmap-jobs-act-as-a-github-app-on-the-personal-account.md`, `src/devops_cli/config/constants.py:1671-1744`, `src/devops_cli/github/onboard/routes.py:421`, `tests/invariants/test_adr_records.py`, and `tests/invariants/test_adr_superseded_citations.py`.

## Existing Tool Considered

Uses the MADR 4 format, `devops_cli.docs.adr_records.body_hash`, `uv run devops docs generate`, `tests/invariants/test_adr_records.py`, and `tests/invariants/test_adr_superseded_citations.py` rather than new tooling (zero build cost).
