# Design

## Decisions

- **Single consolidated record (`ADR 0042`):** Create `docs/adr/0042-issues-labels-and-body-records-hold-roadmap-state.md` (50-character slug, 8-word title, under 1,000 body words) with `supersedes: ["0001", "0016"]`, `issue: 5235`, `tracker: 5233`, concise `Considered Options` bullets staying well within the 638 entry tokens freed by ADR `0001` and ADR `0016`, and restating the never-revert rule, planner deletion, single-PATCH write gap, ADR `0021` rules 2-4, and owner decision D4 (`#5482`).
- **Preserve accepted ADR body hashes:** On `0001` and `0016`, update only front matter (`status: superseded`, `superseded-by: ["0042"]`) and append the dated `Superseded by ADR 0042.` line to `## Status History` without altering existing body tokens.
- **Skip frozen fixtures in citation invariant:** Exclude historical `tests/fixtures/` snapshots/eval fixtures alongside `openspec/changes/archive`, `CHANGELOG.md`, and `docs/adr` in `tests/invariants/test_adr_superseded_citations.py`, while updating every active code, test, KB, and doc citation to `ADR 0042`.

## Rejected alternatives

- **Editing frozen `tests/fixtures/roadmap_eval/` eval cases:** Rejected because eval fixtures record historical model inputs/outputs under replay checks rather than live code guidance.
- **Adding a `needs-owner` label in this pull request:** Rejected per owner decision D4 (`#5482`), which keeps derived inbox states in code and leaves label cleanup in `#5503`.
