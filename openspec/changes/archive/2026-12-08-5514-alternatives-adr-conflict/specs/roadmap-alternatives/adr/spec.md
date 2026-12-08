## ADDED Requirements

### Requirement: Confirmed ADR conflict detection against rejected options and item prose
`alternatives` SHALL accept an optional `adr_conflict` (`adr`, `option`, `quote`) on `AlternativesReply`, confirm in code that `adr` is in `decisions`, `option` names a non-chosen rejected option of that ADR, and `quote` appears in `title` or body text outside both job blocks, drop unconfirmed proposals, and make no extra calls for repositories lacking `docs/adr/`.

#### Scenario: Confirmed vs unconfirmed ADR conflict and no-ADR repository
- **WHEN** the fake model proposes `adr_conflict` for a rejected option quoted in item text, for an ADR absent from `decisions`, for a chosen option, or for a missing quote, and when a repository has no `docs/adr/`
- **THEN** only the confirmed proposal is kept, unconfirmed proposals produce no `alternatives.adr_conflict`, and repositories without `docs/adr/` issue the same number of model calls as baseline
