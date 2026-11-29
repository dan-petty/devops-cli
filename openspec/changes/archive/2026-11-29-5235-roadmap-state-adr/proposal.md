# Proposal: #5235

## Why

ADR 0001 and ADR 0016 conflict with the repository on three points: labels hold Item fields rather than project boards, milestones are planning buckets rather than releases, and no command renders `docs/ROADMAP.md`. Consolidating both records and the live rules carried from ADR 0002 and ADR 0013 into one canonical roadmap-state record keeps the active decision set accurate within the alternatives token budget.

## What Changes

- Create `docs/adr/0042-issues-labels-and-body-records-hold-roadmap-state.md` superseding ADR `0001` and ADR `0016` while restating the live never-revert rule (ADR `0002`), planner deletion (ADR `0013`), D4 no-new-label rule (`#5482`), single-PATCH write gap, and ADR `0021` rules 2-4.
- Mark `docs/adr/0001-github-is-the-roadmap-source.md` and `docs/adr/0016-labels-hold-the-roadmap-items-fields.md` as `superseded` with `superseded-by: ["0042"]` and dated `Status History` lines.
- Update active citations in `src/`, `tests/`, and hand-written `docs/` to cite ADR `0042`, skip frozen historical `tests/fixtures` in `tests/invariants/test_adr_superseded_citations.py`, and regenerate `docs/adr/README.md`.

## Capabilities

### Modified Capabilities

- `adr-records`: Add the consolidated roadmap-state ADR `0042`, mark ADR `0001` and ADR `0016` superseded, and enforce active citation updates.

## Impact

- Records in force stay under the ADR alternatives token cap because ADR `0042` uses fewer option tokens than ADR `0001` and ADR `0016` combined.
- Issue-field exploration remains deferred and already tracked by `#6160`.
- Owner approval merges this ADR pull request.

## Feasibility

Verified against `docs/adr/0001-github-is-the-roadmap-source.md`, `docs/adr/0002-roadmap-jobs-act-as-a-machine-account.md`, `docs/adr/0013-releases-use-release-please-as-it-ships-and-agents-stay-out.md`, `docs/adr/0016-labels-hold-the-roadmap-items-fields.md`, `src/devops_cli/docs/adr_records.py`, and `tests/invariants/test_adr_superseded_citations.py`. Dependency `#5225` is closed and the issue-field spike is already filed as `#6160`.

## Existing Tool Considered

Uses the repository's MADR 4 validator (`src/devops_cli/docs/adr_records.py`), citation invariant (`tests/invariants/test_adr_superseded_citations.py`), and `devops docs generate` index writer with no new tooling needed.
