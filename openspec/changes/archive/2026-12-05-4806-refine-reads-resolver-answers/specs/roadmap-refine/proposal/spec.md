## ADDED Requirements

### Requirement: Resolve record in the refine request
Refine SHALL add a `resolved` key to its request dict that holds the resolve record and the latest resolve comment.

#### Scenario: Resolve record and comment in the request
- **WHEN** A test builds the refine request of an item whose record block holds a resolve record and whose comments hold a newer comment with the resolve marker
- **THEN** The request dict holds a `resolved` key whose value holds that record and that marked comment

### Requirement: Answered question is not asked
Refine SHALL treat each question hash in `resolve.answers` as answered and SHALL NOT ask that question again.

#### Scenario: Answered hash is not asked
- **WHEN** A test gives refine a key question whose hash `resolve.answers` holds
- **THEN** The proposal holds no question for that hash

### Requirement: P_STEP answer becomes a criterion
Refine SHALL turn a `P_STEP` resolve answer into the acceptance criterion named 'Pending a person after the merge' and SHALL NOT hold the item from Ready.

#### Scenario: P_STEP criterion does not hold the item
- **WHEN** A test gives refine a `P_STEP` resolve answer for each open question of an item
- **THEN** The proposal holds the criterion 'Pending a person after the merge' and the round sets the item Ready

### Requirement: OWNER frame closes its question
Refine SHALL link an `OWNER` frame to the key question of its hash and SHALL NOT ask that question again.

#### Scenario: OWNER frame closes the question
- **WHEN** A test gives a resolve record with an `OWNER` frame for a key question
- **THEN** The request carries the frame's answer in the owner answer input and the proposal holds no person question for that question

### Requirement: Owner decision needs a verified quote
Refine SHALL write the '(owner decision)' mark and the 'Owner decisions' heading only for an answer whose exact quote matches a tracked document or a comment of a trusted author.

#### Scenario: Answer with no verified quote
- **WHEN** A test gives a resolve answer that carries no exact quote
- **THEN** The proposal marks the answer '(proposed, by the rule of #N)' and writes neither the mark nor the heading

### Requirement: Verified quote writes an owner decision
Refine SHALL mark an answer '(owner decision)' and cite the source of its exact quote when the quote matches a tracked document.

#### Scenario: Verified quote
- **WHEN** A test gives a resolve answer with an exact quote from a tracked document
- **THEN** The proposal marks the answer '(owner decision)' and its sources name the path of the quoted document

### Requirement: Ready from resolve answers alone
Refine SHALL reach Ready from resolve answers alone when each key question has an answer.

#### Scenario: Resolve answer for every key question
- **WHEN** A test in `tests/roadmap/refine/` gives refine an item with a resolve answer for each key question and no person reply
- **THEN** The proposal holds no person question and the round sets the item Ready
