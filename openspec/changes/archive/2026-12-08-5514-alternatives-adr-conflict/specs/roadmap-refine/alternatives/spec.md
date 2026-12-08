## ADDED Requirements

### Requirement: Refine edit wait on active ADR conflict in mode on
When `roadmap.alternatives.adr_conflicts` is `on`, `refine` SHALL set `next_step` to `edit` and post a comment naming the ADR and rejected option whenever `alternatives.adr_conflict` matches the current body hash, clearing the wait after a body edit and clean recheck.

#### Scenario: Refine sets edit step and clears after body edit and recheck
- **WHEN** `refine` runs in mode `on` on an item holding a current-body `alternatives.adr_conflict`, and then the body changes and `alternatives` rechecks with no conflict
- **THEN** the first `refine` step is `edit` with a comment naming the ADR and option, and the second `refine` round does not return `edit`
