## ADDED Requirements

### Requirement: Refine checks a design reply before it writes the section
The refine job SHALL run `find_secret`, which compares `redact_text` with its input, on the rendered `Proposed design` section of a design reply before it writes that section to an issue. When `redact_text` changes the rendered text, the refine job SHALL reject the reply and SHALL NOT write the changed text to the issue.

#### Scenario: A design reply with a masked example is rejected before write
- **WHEN** A refine test supplies a design reply whose rendered section differs after `redact_text`.
- **THEN** The refine write path rejects that reply and writes no section that holds the changed text.

### Requirement: Refine asks for one replacement design reply
When `redact_text` changes the rendered section of a design reply, the refine job MUST ask the proposal model one more time, in the same `draft_round` call, for a design whose rendered section `redact_text` leaves unchanged. The replacement request MUST hold the first changed line number and mask label from `find_secret` and MUST NOT hold the changed text. A design reply passes only after at most one replacement request.

#### Scenario: A masked first reply is replaced by a readable reply
- **WHEN** The first design reply differs after `redact_text` and the second design reply is unchanged by `redact_text`.
- **THEN** The refine job writes the second design and does not write the first design.

### Requirement: Refine returns an item after repeated masked design replies
When every design reply in the bounded retry differs after `redact_text`, the refine job MUST write no design section, MUST set the item's next step to `edit`, MUST NOT mark the item Ready, and MUST post a comment that holds the first changed line number and the mask label from `find_secret`.

#### Scenario: A repeated masked reply returns the item with a line comment
- **WHEN** Every design reply in the bounded retry differs after `redact_text`.
- **THEN** The refine job writes no design section, posts a comment with the first changed line number and mask label from `find_secret`, sets the next step `edit`, and does not mark the item Ready.

### Requirement: An item with repeated masked replies waits for an answer
After a round in which every design reply differs after `redact_text`, refine MUST make no model call for the item until its body or the answers of resolve change. For an item that a person set to Ready, a trusted comment SHALL also end the wait.

#### Scenario: A person set the item to Ready
- **WHEN** every design reply for an item that a person set to Ready differs after `redact_text`, and nobody edits the body
- **THEN** the item stays Ready with the next step `edit`, and the next round makes no model call for it

#### Scenario: A person answers in a comment
- **WHEN** a Ready item waits with the next step `edit`, and a trusted person then comments on it
- **THEN** the next round refines the item one time
