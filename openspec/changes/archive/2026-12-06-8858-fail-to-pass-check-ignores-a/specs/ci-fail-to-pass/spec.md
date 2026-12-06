## MODIFIED Requirements

### Requirement: A fix that changes no source code needs no failing proof
`devops test fail-to-pass` SHALL pass with no replay when the fix changes no source code. A `.py` file under `src/` outside the knowledge base is source code only when its syntax tree differs between the merge base and the head, so a change of comments or layout needs no failing test. A file that is new, a file that does not parse and a change of a docstring count as a change.

#### Scenario: A fix of documents
- **WHEN** a fix changes only documents
- **THEN** the command exits 0 and names no replay

#### Scenario: A fix of comments
- **WHEN** a fix changes only comments or layout of `.py` files under `src/`
- **THEN** the command exits 0 and names no replay

#### Scenario: A fix of code with no test
- **WHEN** a fix changes the code of a `.py` file under `src/` and changes no test
- **THEN** the command exits 1
