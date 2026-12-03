## ADDED Requirements

### Requirement: Fixed-before candidates
Intake SHALL add the issues closed as completed and the pull requests merged in the last 90 days to the candidates of the duplicate search, with the same embeddings as the items.

#### Scenario: The window is 90 days
- **WHEN** a pull request merged 89 days ago, a pull request merged 91 days ago, an issue closed as completed 89 days ago and one 91 days ago exist, and intake runs
- **THEN** the shortlist holds the first and the third and holds neither of the others

### Requirement: A fix that landed before flags the item
Intake SHALL record the flag `intake.duplicate_of`, with the number and the time, in the same write as the Priority when the model names a fixed-before candidate as the same change. A merged pull request SHALL flag only when it changed a path that the title or the body of the candidate names.

#### Scenario: A merged pull request changed the same path
- **WHEN** the model names a merged pull request as the same change and the pull request changed a path that the candidate names
- **THEN** the item holds the flag with the number of the pull request and intake sends no close request

#### Scenario: A shared path alone does not flag
- **WHEN** a merged pull request changed a path that the candidate names and the model names no duplicate, or the named pull request changed no path of the candidate
- **THEN** the item holds no flag
