# Spec Delta

## MODIFIED Requirements

### Requirement: The gold set records the item of each case
The gold set SHALL record the title and the body of each item that its cases name. A body SHALL hold no refine block, no job record and no gold answer of its cases.

#### Scenario: Every case names an item with a title and a body
- **WHEN** a test reads the items of the gold set and the cases that name each item
- **THEN** each item has a title, and no case names an item that the gold set does not record

#### Scenario: No body gives an answer away
- **WHEN** a test looks in the body of each item for the gold answer of its cases and for the markers of the refine block and the job record
- **THEN** it finds none

#### Scenario: An item with an empty body
- **WHEN** a test loads a gold set whose item for an answer case holds an empty body
- **THEN** the gold set loads, and the answer case receives an item with that empty body
