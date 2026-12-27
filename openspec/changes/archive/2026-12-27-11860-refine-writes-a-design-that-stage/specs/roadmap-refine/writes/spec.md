## ADDED Requirements

### Requirement: Refine checks the assembled title and body before the Ready mark
Before it marks an item Ready, the refine job SHALL run the `redact_text` equality check that stage selection uses on the issue title and the assembled body, with the existing body text and the new section. When the check fails, the refine job SHALL keep the item not Ready, SHALL set the next step `edit`, and SHALL post a comment that holds the first changed line number and the mask label from `find_secret`.

#### Scenario: A masked value in existing body text prevents the Ready mark
- **WHEN** A refine test gives an issue whose existing body text differs after `redact_text` and a design reply that passes the reply check.
- **THEN** The refine job keeps the item not Ready, returns the item with next step `edit`, and posts a comment with the first changed line number and mask label from `find_secret`.

### Requirement: A Ready item passes the stage secret check
The refine job SHALL mark an item Ready only when `redact_text` leaves the issue title and body that it writes unchanged, the predicate of stage selection.

#### Scenario: A Ready item is readable by the stage secret check
- **WHEN** Refine finishes with an accepted design and marks the item Ready.
- **THEN** A test confirms that `redact_text` leaves the written issue title and body unchanged.
