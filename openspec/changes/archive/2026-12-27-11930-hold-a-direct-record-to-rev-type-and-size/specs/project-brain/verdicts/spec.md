## MODIFIED Requirements

### Requirement: One verdict applies once
The writer SHALL apply a verdict only while its pending field exists, and SHALL delete the field in the transaction that writes the entries. An approval op SHALL need the state `active` and `review_state` `pending_review`, a lifecycle op SHALL need a state that it can change, and a label op SHALL need two active entries and a label that is new on one of them.

#### Scenario: Two runs hold one verdict
- **WHEN** a test gives one pending verdict of each op to `write_entries` two times
- **THEN** the first call gives `written`, the second gives `skipped`, and the entries and the revision counter are as after the first call

#### Scenario: A verdict on a reviewed entry
- **WHEN** a test refuses an entry and then sends `publish` for it with the same rev
- **THEN** the decision is `refused` with the rule `reviewed`, and the entry stays refused

#### Scenario: An approval of an entry that ended
- **WHEN** a test sends `approve`, `publish` and `refuse` with the right rev for an entry that a tombstone retired
- **THEN** each decision is `refused` with the rule `state`, and the entry stays private and retired
