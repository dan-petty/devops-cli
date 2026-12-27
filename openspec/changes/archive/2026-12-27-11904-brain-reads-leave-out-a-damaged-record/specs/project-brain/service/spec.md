## ADDED Requirements

### Requirement: A damaged pending record costs a read that record only
Search, show, `brain list --own-ids` and the start digest SHALL read each pending proposal in the strict form that the accept step reads. They SHALL leave out a damaged record, raise nothing and write no log line for it. They SHALL show no field that `propose` does not write.

#### Scenario: A damaged record beside a good one
- **WHEN** the pending hash of `ws-1` holds a good record and one with a `provenance` of `7`, with `marks` of `7`, with half of a surrogate pair in `valid_from`, or with no JSON object, and `ws-1` searches, lists its ids and reads its start digest
- **THEN** each answer holds the good proposal only, and nothing is raised

#### Scenario: A field that propose does not write
- **WHEN** a pending record in the right form also has `links` of `7`, the `visibility` `public` and a docs line
- **THEN** the hit has no link, the visibility `private` and the mark `claim, not a rule; possibly replaced`

#### Scenario: A record of a newer schema
- **WHEN** a pending record has a newer schema and each field that this release reads
- **THEN** each read gives it as before
