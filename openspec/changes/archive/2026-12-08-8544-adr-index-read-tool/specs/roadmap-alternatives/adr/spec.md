## MODIFIED Requirements

### Requirement: The request holds the decisions of the ADRs
The request of an item SHALL hold the key `decisions`. It SHALL hold the newest ADRs in force in full (number as four digits, title, `Amended by` line, and `Considered Options`) up to `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS`, followed by one `ADR NNNN: <title>` index line for every other ADR in force within the token cap. No warning SHALL be logged for an ADR retained in the index. A repository with no `docs/adr/` SHALL send no `decisions` key.

#### Scenario: Two ADRs
- **WHEN** the repository holds ADR 0006 with `amended-by: ["9001"]`, ADR 0007, and ADR 9001 with `supersedes: ["0007"]` and `amends: ["0006"]`
- **THEN** `decisions` holds the entry of ADR 9001, then the entry of ADR 0006, and no entry of ADR 0007
- **AND** the entry of ADR 0006 holds the line `Amended by ADR 9001.` and its options

#### Scenario: The decisions are cut to the cap
- **WHEN** the entries of the ADRs hold more tokens than `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS`
- **THEN** `decisions` holds whole newest entries first followed by `ADR NNNN: <title>` index lines for the remaining ADRs in force, holds no more tokens than the cap, and logs no warning for indexed ADRs

#### Scenario: Five ADRs with a cap of 500 tokens
- **WHEN** a test builds the request with five ADRs in force and a cap of 500 tokens
- **THEN** `decisions` starts with the whole entries that fit, holds the line `ADR NNNN: <title>` for each other ADR in force, holds at most 500 tokens, and logs no warning about a record that the index holds

#### Scenario: A repository with no ADR directory
- **WHEN** the repository has no `docs/adr/`
- **THEN** the request holds no `decisions` key, and the verdict is the one that the reply gives

## ADDED Requirements

### Requirement: The read tool gives an indexed entry
The toolset of the check MUST give the full entry of one ADR in force by its number.

#### Scenario: Read an indexed ADR
- **WHEN** the model calls the ADR read tool with the number of an ADR that the index holds
- **THEN** the tool returns that ADR's full entry, and the first line of the entry is the index line of that ADR

### Requirement: The read tool refuses a number that is not in force
The ADR read tool MUST return a tool error for a number that no ADR in force holds.

#### Scenario: Read a superseded ADR
- **WHEN** the model calls the ADR read tool with the number of a superseded ADR
- **THEN** the tool returns an error that names the number, and it returns no entry

### Requirement: The check confirms a rejection by an indexed ADR
`_confirmed_adr` MUST confirm the ADR of a reply against all ADRs in force.

#### Scenario: A reply names a tool that an indexed ADR rejects
- **WHEN** the reply names a tool, and an ADR that the index holds rejects that tool
- **THEN** the check records the verdict `rejected` and the number of that ADR

### Requirement: The ADR hash covers all ADRs in force
`adr_hash` MUST change when any ADR in force changes, in full or in the index.

#### Scenario: An indexed ADR changes
- **WHEN** a test computes `adr_hash_of` over two tuples of ADRs in force that differ only in an ADR that the index holds
- **THEN** the two hashes differ
