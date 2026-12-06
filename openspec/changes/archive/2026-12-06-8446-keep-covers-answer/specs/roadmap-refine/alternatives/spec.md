## MODIFIED Requirements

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
