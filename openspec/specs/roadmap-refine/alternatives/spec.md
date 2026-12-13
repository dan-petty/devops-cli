# roadmap-refine/alternatives Specification

## Purpose
How refine uses the recorded check for alternatives: the request key, the covers question that the refine model decides with a review of options, and the replies that answer it.

## Requirements

### Requirement: The request holds the recorded check for alternatives
The proposal request and the investigation request of an item SHALL hold the key `alternatives`. For an item whose body holds the job's block and whose job record holds a verdict, it SHALL hold the verdict, the tool URL or null, the block (the result), and the job's latest comment whole (the evidence). Otherwise it SHALL be null. The comment of the job SHALL NOT be one of the `replies`. The prompts SHALL tell the model to cite the block and not to restate it.

#### Scenario: A partly check
- **WHEN** refine plans an item whose job record holds the verdict `partly` and a tool, with the block in its body
- **THEN** the proposal request holds `alternatives` with that verdict, that tool and the text of the job's comment, and the `replies` hold no comment of the job

#### Scenario: A long comment of the job
- **WHEN** the block of an item holds the reason and the lacks, and the latest comment of the job lists more sources than `CONST_ROADMAP_REFINE_MAX_REPLY_TOKENS` tokens hold
- **THEN** the request holds the block with the reason and the lacks, and the comment whole

#### Scenario: A check of an older form
- **WHEN** the block of an item holds no `Lacks:` list, and the latest comment of the job lists what the tool lacks
- **THEN** the request holds that comment with the lacks

#### Scenario: No check
- **WHEN** refine plans an item with no block in its body
- **THEN** the request holds `alternatives` null

#### Scenario: A block that a person deleted
- **WHEN** the job record holds a verdict and the body holds no block
- **THEN** the request holds `alternatives` null

### Requirement: A reply to a covers question is answered by the proposal
A person comment where no later alternatives comment names no tool or another tool than `check.tool`, or a trusted reply after the linked frame on the frame item, SHALL answer the `covers` question: the request carries it, and the model decides with it. A roadmap job, bot, or `actor` comment SHALL NOT answer it. Only a review of options closes it; `person` retries.

#### Scenario: The job left no comment
- **WHEN** the item holds a `covers` record and block, no comment of the job, and a person replied
- **THEN** the question is answered, and a `decision` with a review of options that names it closes the question

#### Scenario: A reply survives a new comment for the same tool
- **WHEN** `covers_question` reads an alternatives comment, a person reply, and a newer alternatives comment whose prior tool matches the current `covers` tool
- **THEN** the result has `answered` true and holds the reply in `answers`

#### Scenario: A new tool discards an old reply
- **WHEN** a later alternatives comment or the current check names another tool (or no prior tool) after a person reply
- **THEN** `covers_question` discards the old reply (`answered` false and `answers` empty when no newer reply exists)

#### Scenario: A comment of another job
- **WHEN** only a comment of the stage job or of intake, a bot, or `actor` follows the cutoff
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

### Requirement: CoversQuestion and docs state the same-tool rule
`CoversQuestion` and `docs/roadmap/alternatives.md` SHALL state that a reply stays an answer while each later alternatives comment and the current check name the same tool.

#### Scenario: Docstring and docs state the same-tool rule
- **WHEN** a test checks `CoversQuestion.__doc__` and `docs/roadmap/alternatives.md`
- **THEN** both state the same-tool rule and `docs check` exits 0

### Requirement: The request carries the replies that answer a covers question
The `alternatives` key SHALL hold `answers`: for a `covers` check, the replies of persons since the check (the newest `CONST_ROADMAP_REFINE_MAX_REPLIES`, each cut to `CONST_ROADMAP_REFINE_MAX_REPLY_TOKENS`), and for any other check an empty list.

#### Scenario: Refine commented after the reply
- **WHEN** a person answered the `covers` question, refine commented again, and a person made a later comment
- **THEN** the request holds the first reply in `alternatives.answers` and only the later comment in `replies`, and a `decision` answer closes the question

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

### Requirement: A rejected or in-use check adds no question
When the recorded check of an item has the verdict `rejected` or `in-use`, refine SHALL add no question, SHALL NOT set the next step `PERSON` because of the check, and SHALL NOT record `refine.alternatives_asked`. The request SHALL hold the verdict, the tool URL, the block and the job's latest comment of that check under the key `alternatives`, as for any check.

#### Scenario: A rejected check
- **WHEN** refine plans a New item whose recorded check has the verdict `rejected` and a tool, and the item otherwise meets every rule of the Ready check
- **THEN** the item has no open question and refine sets it Ready

#### Scenario: An in-use check
- **WHEN** refine plans a New item whose recorded check has the verdict `in-use` and a tool, and the item otherwise meets every rule of the Ready check
- **THEN** the item has no open question and refine sets it Ready

#### Scenario: The request
- **WHEN** refine plans an item whose recorded check has the verdict `rejected`
- **THEN** the proposal request holds `alternatives` with the verdict `rejected`, the tool URL and the text of the job's comment

### Requirement: A recorded verdict gates Ready
Refine SHALL set `status/ready` on an item only when its job record holds an `alternatives.verdict`, or when the alternatives check is off for the repository, and SHALL leave the item in `status/new` with the event line `Next step: the alternatives check records a verdict.` when the record holds no verdict and the check is on.

#### Scenario: An item with no verdict stays New
- **WHEN** Refine runs on an item whose job record holds no `alternatives.verdict` while the alternatives check is on for the repository
- **THEN** The item keeps `status/new` and refine writes the event line `Next step: the alternatives check records a verdict.`

#### Scenario: An item with a recorded verdict becomes Ready
- **WHEN** Refine runs on an item whose `alternatives.verdict` is `none`, `not-applicable`, `rejected` or `in-use` and every other readiness rule passes
- **THEN** Refine sets the item to `status/ready`.

#### Scenario: A repository whose check is off is exempt
- **WHEN** The repository is private, or it has no search provider, and the item holds no `alternatives.verdict`
- **THEN** Refine sets the item to `status/ready` when every other readiness rule passes.

### Requirement: A person's Ready label stays through a round
Refine SHALL leave a `status/ready` label that a person set on an item whose record holds no verdict, and SHALL write no other Status label on that item.

#### Scenario: A person's Ready label survives a round
- **WHEN** A person sets `status/ready` on an item with no `alternatives.verdict` and refine runs on the item
- **THEN** The item keeps `status/ready` and refine writes no other Status label.

### Requirement: The wait for a verdict ends when the check writes one
Refine SHALL keep an item whose gate fails on the wait `alternatives` with no comment read, and SHALL take the item again in the round after the alternatives check records a verdict.

#### Scenario: The recorded verdict ends the wait
- **WHEN** The alternatives check records an `alternatives.verdict` on an item that refine left on the `alternatives` wait
- **THEN** The next refine round takes the item and sets `status/ready` when every other readiness rule passes.

#### Scenario: The report names the wait of the item
- **WHEN** A round leaves an item on the `alternatives` wait and prints its refinement plan
- **THEN** The plan holds the heading of the `alternatives` wait and the line of the item under it.

### Requirement: The workflow document names the gate
The workflow document SHALL name the alternatives-verdict gate in step 2 of its eight steps.

#### Scenario: Step 2 names the gate
- **WHEN** A reader reads step 2 of the eight steps of the workflow document
- **THEN** The step text names the rule that refine sets Ready only with an `alternatives.verdict` or on a repository whose check is off.

### Requirement: Refine skips the covers question when the item names the tool
`covers_question` SHALL use the shared `item_names_tool` helper and return `None` when the item's title or person text names the tool URL or block `tool_name` of a recorded `covers` check, while continuing to return the adopt-or-keep question when the item does not name the tool.

#### Scenario: Recorded covers check matches item tool name
- **WHEN** `covers_question` checks a `covers` record whose `tool` URL or block `Tool:` name appears in the item title or person text
- **THEN** `covers_question` returns `None`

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

### Requirement: Refine edit wait on active ADR conflict in mode on
When `roadmap.alternatives.adr_conflicts` is `on`, `refine` SHALL set `next_step` to `edit` and post a comment naming the ADR and rejected option whenever `alternatives.adr_conflict` matches the current body hash, clearing the wait after a body edit and clean recheck.

#### Scenario: Refine sets edit step and clears after body edit and recheck
- **WHEN** `refine` runs in mode `on` on an item holding a current-body `alternatives.adr_conflict`, and then the body changes and `alternatives` rechecks with no conflict
- **THEN** the first `refine` step is `edit` with a comment naming the ADR and option, and the second `refine` round does not return `edit`

### Requirement: A round waits for the check before it calls a model
Refine SHALL return the wait `alternatives` at the start of a round, with no read of the context and no model call, when the alternatives check is on for the repository and the job record of the item holds no recorded check, and SHALL write the event line of the wait once.

#### Scenario: An item with no check makes no model call
- **WHEN** Refine runs on an item that holds no recorded check while the alternatives check is on for the repository
- **THEN** the round makes no model call, the item keeps the step `alternatives`, and the next round selects no item for it

#### Scenario: A recorded check does not wait
- **WHEN** Refine runs on an item whose job record and body hold a check
- **THEN** the round proposes with the model as before

#### Scenario: A repository with the check off does not wait
- **WHEN** Refine runs on an item with no check in a private repository
- **THEN** the round proposes with the model as before

#### Scenario: A failed check keeps the wait until a verdict
- **WHEN** the check of an item failed and recorded no verdict
- **THEN** the item stays on the wait until the retry of the check records a verdict, and the next round after it proposes with the model

#### Scenario: A second run on the wait posts no comment
- **WHEN** Refine runs on an item whose record already holds the step `alternatives`
- **THEN** the round makes no model call and posts no second comment
