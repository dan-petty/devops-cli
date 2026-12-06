## ADDED Requirements

### Requirement: Live release comments resolve release waits without asking a person
Refine SHALL read `release_comments` comments at most once per closed issue named in a suspected block (never for open ones), hold unlive release waits in `NextStep.BLOCKED` without an owner question, clear live release waits with the release tag recorded in `refine.release_tag` and passed to the model, and keep `NextStep.PERSON` when no own-repository issue is named.

#### Scenario: Named issue closed and live ends the wait and records the tag
- **WHEN** a refine round evaluates a suspected block naming own-repository issue `#N` that is closed with a `Live since` comment, or when `#N` receives a `Live since` comment after the item started waiting
- **THEN** refine reads closed named issues at most once per round (and zero times for open ones), passes the tag and live time to the model, posts no owner question, and records the release tag in `refine.release_tag`

#### Scenario: Open or unlive named issue waits without owner question
- **WHEN** a refine round evaluates a suspected block naming an open own-repository issue or a closed one without a `Live since` comment
- **THEN** refine posts no owner question, sets `NextStep.BLOCKED` with `refine.blocked_by` naming the issue, and keeps `NextStep.PERSON` when the block names no own-repository issue
