# Design

## Decisions

- Amend ADR `0049` through a new ADR `0057` (`amends: ["0049"]`) rather than editing the hashed body of ADR `0049` or superseded ADR `0021` in place, following `docs/adr/README.md`.
- Update `AW-G3` in `docs/guidelines/agentic-jobs.md` using the agreed wording so agents see one consistent rule across `AGENTS.md`, `docs/guidelines/agentic-jobs.md`, `docs/adr/0057-*`, and `openspec/specs/roadmap-pr-review/spec.md`.
- Keep `openspec/specs/roadmap-pr-review/spec.md` unchanged.

## Rejected alternatives

- Editing ADR `0021` or ADR `0049` in place: rejected by the immutable body-hash rule in `docs/adr/README.md` and `tests/invariants/test_adr_records.py`.
- Changing `openspec/specs/roadmap-pr-review/spec.md`: rejected because the spec already matches `AGENTS.md` rule 6.
