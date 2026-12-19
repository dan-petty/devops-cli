## MODIFIED Requirements

### Requirement: The job refuses a reply with a source no tool returned
The job SHALL refuse a reply whose `sources` or `tool_url` cite a URL that no tool returned in this run, and a `covers` or `partly` verdict with no tool, or with a tool whose facts no tool read. It SHALL skip that item and write no check for it, write the checks of the other items, record the failure of the skipped item, and then fail with an error that names each skipped item and its reason only when it wrote no check and a failure is not a refused result with no infrastructure cut.

#### Scenario: A made-up URL
- **WHEN** a reply cites `https://example.com/invented` and no tool returned that URL, and the check of another item succeeds
- **THEN** the item is skipped, no check is written for it, the other item is written, and the run does not fail

#### Scenario: Not-applicable after a tool ran
- **WHEN** a reply gives the verdict `not-applicable` and the run made a search or a fact read
- **THEN** the item is skipped with a named reason and no check is written for it

#### Scenario: A model call fails
- **WHEN** the model call of one item fails and the call of another item succeeds
- **THEN** the run writes the second item and does not fail

#### Scenario: Rejected credentials
- **WHEN** the model refuses the key on the first item
- **THEN** the run stops at that item and writes nothing

#### Scenario: Every check fails
- **WHEN** the model call of each item fails
- **THEN** the run writes no check, and then fails with an error that names each item and its reason
