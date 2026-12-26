## ADDED Requirements

### Requirement: One rule says that the alternatives check is due
`due_jobs` and the round of the alternatives check SHALL use one function to decide that the check of an item is due. The check is due when the item has none, when it is older than `roadmap.alternatives.recheck_days`, when the text of a person changed, or when the ADRs in force changed for an item of no skip class. `devops roadmap explain <number>` SHALL read the ADRs from its clone and SHALL send no request for them, and its dry run SHALL list that read.

#### Scenario: Both answers for one item
- **WHEN** a test gives an item with an old check, with other ADRs, with another text, with no check, or of a skip class with other ADRs to the round and to `due_jobs`
- **THEN** both take the item in the first four cases, and neither takes it in the last case

#### Scenario: The ADRs of the clone
- **WHEN** the check of a New item read the ADR of the default branch, and `explain_item` reads the item after a change of that ADR
- **THEN** `Explanation.due_jobs` holds `alternatives`, and the store gets no read of `docs/adr`
