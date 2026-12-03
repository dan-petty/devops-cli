## REMOVED Requirements

### Requirement: A covers verdict is a question that only a person answers
**Reason**: The owner decision of 2026-12-03 (#8248, `SECURITY.md` Agent Steps) gives the project step of a `covers` verdict to an agent: the refine model decides it with a review of options.
**Migration**: The requirement "The refine model decides a covers verdict with a review of options" closes the question. `CONST_ROADMAP_REFINE_RULES_SINCE` gives each old person wait on the question one new round.

## ADDED Requirements

### Requirement: The refine model decides a covers verdict with a review of options
A `covers` verdict SHALL add the numbered question to adopt the tool or to keep the item with a reason. Only a `decision` that names it, compares at least `CONST_ROADMAP_REFINE_MIN_OPTIONS` (2) options with exactly 1 chosen, and cites 1 verified source SHALL close it. Any other answer SHALL leave it open with no person mark, as a job failure that a later round tries again. A comment of a roadmap job is no comment of a person. A `partly` or `none` check SHALL add no question.

#### Scenario: No reply and a review of options
- **WHEN** refine plans a New item with a `covers` check and no comment of a person after the job's comment, and the model decides the question with 2 options, 1 of them chosen, and a verified source
- **THEN** the question is closed, the refine section shows the options, the item does not wait on a person, and refine sets the item Ready when every other rule holds

#### Scenario: An answer without the review of options
- **WHEN** the model gives no answer to the question, or a `decision` with 1 option, with no chosen option or with no verified source, or an answer of kind `person`
- **THEN** the question is open with no "(a person decides)" mark, the next step is `retry`, and the item stays New

#### Scenario: A reply and an answer
- **WHEN** a person replied after the job's comment and the proposal decides the question with a review of options
- **THEN** the question is closed and refine sets the item Ready when every other rule holds

#### Scenario: A partly check
- **WHEN** refine plans an item with a `partly` check that otherwise meets every rule of the Ready check
- **THEN** refine sets the item Ready

## MODIFIED Requirements

### Requirement: A reply to a covers question is answered by the proposal
A comment of a person after the job's latest comment, or a reply of a trusted person after the shared owner-question frame on the frame item named by `OwnerQuestion.link_comment`, SHALL answer the `covers` question: the request carries it, and the model decides with it. The question SHALL be open until a review of options names its number, and an answer of kind `person` SHALL leave it open as a job failure. Replies from a bot or the job account on the frame item SHALL NOT answer the question.

#### Scenario: The job left no comment
- **WHEN** the item holds a `covers` record and block, no comment of the job, and a person replied
- **THEN** the question is answered, and a `decision` with a review of options that names it closes the question

#### Scenario: A comment of another job
- **WHEN** only a comment of the stage job or of intake follows the job's comment
- **THEN** the question is not answered, the request holds no reply in `alternatives.answers`, and a `decision` with a review of options closes the question

#### Scenario: A person answer
- **WHEN** a person replied after the job's comment and the model gives an answer of kind `person` that names the question
- **THEN** the question is open and the next step is `retry`

#### Scenario: Person answers on the shared frame item
- **WHEN** a linked item holds `OwnerQuestion.link_comment` pointing to a frame item, and a trusted person replies on the frame item after the frame
- **THEN** `covers_question` returns `answered=True` with that reply in `answers`

#### Scenario: Bot or job account replies on the frame item
- **WHEN** only a bot or the job account replies on the frame item after the shared frame
- **THEN** `covers_question` returns `answered=False` and no reply in `answers`

### Requirement: A new covering tool brings an item back to refine
Refine SHALL record the URL of the covering tool that a round decided on as `refine.alternatives_asked`, and SHALL clear the key when the recorded check does not cover. An open New or Ready item whose job record holds a `covers` verdict with a tool URL that differs from the key SHALL be selected in the next round, though its body is unchanged, and without a read of its comments. A Ready item so selected SHALL go back to New when the question stays open.

#### Scenario: A Ready item gets a covers check
- **WHEN** a Ready item that refine refined earlier gets a `covers` check, and the model decides the question with a review of options
- **THEN** the next round selects it, records the tool, and the item stays Ready

#### Scenario: A Ready item whose question stays open
- **WHEN** a Ready item that refine refined earlier gets a `covers` check, and the model gives no answer to the question
- **THEN** the round is a job failure with the next step `retry`, the item goes back to New, and the record holds no `refine.alternatives_asked`

#### Scenario: The same tool is found again
- **WHEN** a re-check finds the same covering tool and refine decided on it
- **THEN** a Ready item is not selected and a waiting item keeps its wait

#### Scenario: A waiting item and a new tool
- **WHEN** a New item waits on a person, no person replied, and a re-check records another covering tool
- **THEN** the next round refines the item
