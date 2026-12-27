## ADDED Requirements

### Requirement: Refine checks the assembled body before the Ready mark
Before it marks an item Ready, the refine job SHALL run the `redact_text` equality check that stage selection uses on the assembled body, with the existing body text and the new section. When the check fails, the refine job SHALL keep the item not Ready, SHALL set the next step `edit`, and SHALL post a comment that holds the first changed line number and the mask label from `find_secret`.

#### Scenario: A masked value in existing body text prevents the Ready mark
- **WHEN** A refine test gives an issue whose existing body text differs after `redact_text` and a design reply that passes the reply check.
- **THEN** The refine job keeps the item not Ready, returns the item with next step `edit`, and posts a comment with the first changed line number and mask label from `find_secret`.

### Requirement: An item with a masked title waits for its correction
While `redact_text` changes the title of an item, refine SHALL make no model call for it and SHALL report the wait with the mask label.

#### Scenario: A masked title waits for its correction
- **WHEN** `redact_text` changes the title of a New item, and a person then corrects the title
- **THEN** the round before the correction makes no model call and names the title in the wait, and the first round after the correction refines the item

### Requirement: A Ready item passes the stage secret check
The refine job SHALL mark an item Ready only when `redact_text` leaves the issue title and body that it writes unchanged, the predicate of stage selection.

#### Scenario: A Ready item is readable by the stage secret check
- **WHEN** Refine finishes with an accepted design and marks the item Ready.
- **THEN** A test confirms that `redact_text` leaves the written issue title and body unchanged.

### Requirement: A Ready item with a masked body gets a new round
The refine job SHALL take a Ready item whose body `redact_text` changes, unless the tries on that body ended with the step `failed`. The round SHALL give the item a design that passes the check, or SHALL return it to New.

#### Scenario: A Ready item with a masked design
- **WHEN** a Ready item holds a design section that `redact_text` changes, and the new design reply passes the check
- **THEN** the round writes the new design, the item stays Ready, and the next round makes no model call for it
