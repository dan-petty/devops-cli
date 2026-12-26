# Spec Delta

## ADDED Requirements

### Requirement: A defects record holds the draft
`draft_readiness` SHALL answer refuse, with a reason that names the lens, for a draft pull request whose current head has an open `defects` review record.

#### Scenario: Draft readiness of a head with a defects record
- **WHEN** a test calls `draft_readiness` for a complete implement draft whose current head has a `defects` review record of the lens `challenger`
- **THEN** `draft_readiness` answers refuse, and the reason names `challenger`

### Requirement: An older record does not hold the draft
`draft_readiness` SHALL ignore a review record whose head is not the current head of the draft.

#### Scenario: Draft readiness of a head with only a stale defects record
- **WHEN** a test calls `draft_readiness` for a complete implement draft whose only `defects` review record names an older head
- **THEN** `draft_readiness` answers ready, as it does for a draft with no review record

### Requirement: A later clean record removes the hold
`draft_readiness` SHALL remove the hold when the same lens has a later `clean` review record for the current head than its latest `defects` record.

#### Scenario: Draft readiness after a clean record of the same lens and head
- **WHEN** a test calls `draft_readiness` for a draft whose current head has a `defects` record of a lens and a later `clean` record of the same lens
- **THEN** `draft_readiness` answers ready

### Requirement: No review record keeps today's readiness
`draft_readiness` SHALL answer ready for a complete implement draft whose head has no review record.

#### Scenario: Draft readiness with no review record
- **WHEN** a test calls `draft_readiness` for a complete implement draft whose head has no review record
- **THEN** `draft_readiness` answers ready
