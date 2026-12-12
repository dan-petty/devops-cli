# Spec delta

## MODIFIED Requirements

### Requirement: Live release comments resolve release waits without asking a person
Refine SHALL read `release_comments` comments at most once per closed issue named in a suspected block (never for open ones), hold unlive release waits in `NextStep.BLOCKED` without an owner question, clear live release waits with the release tag recorded in `refine.release_tag` and passed to the model, and keep `NextStep.PERSON` when the block names no issue that holds the item back.

#### Scenario: Named issue closed and live ends the wait and records the tag
- **WHEN** a refine round evaluates a suspected block naming own-repository issue `#N` that is closed with a `Live since` comment, or when `#N` receives a `Live since` comment after the item started waiting
- **THEN** refine reads closed named issues at most once per round (and zero times for open ones), passes the tag and live time to the model, posts no owner question, and records the release tag in `refine.release_tag`

#### Scenario: Open or unlive named issue waits without owner question
- **WHEN** a refine round evaluates a suspected block naming an open own-repository issue or a closed one without a `Live since` comment
- **THEN** refine posts no owner question, sets `NextStep.BLOCKED` with `refine.blocked_by` naming the issue, and keeps `NextStep.PERSON` when the block names no issue that holds the item back

## ADDED Requirements

### Requirement: A suspected block that names an open service-repository issue records a blocker
Refine SHALL read the issue references of a suspected block, and when one names an issue of another `service.repos` repository that is open, the round SHALL record it in `refine.blocked_by` as `owner/name#<n>` and set the next step `blocked` with no owner question. A closed issue, and a reference to a repository outside `service.repos`, SHALL name no blocker, and the round SHALL send no request for it.

#### Scenario: An open issue of a service repository in the suspected block
- **WHEN** a round evaluates a suspected block that names `dan-petty/homelab#306`, `dan-petty/homelab` is in `service.repos`, and a fake store shows that issue open
- **THEN** the next step is `blocked`, `refine.blocked_by` holds `dan-petty/homelab#306`, and the record holds no `owner_question.hash`

#### Scenario: A closed issue of a service repository
- **WHEN** the suspected block names `dan-petty/homelab#306` and the fake store of `dan-petty/homelab` shows that issue closed
- **THEN** the next step is `person`, and `refine.blocked_by` holds no reference

#### Scenario: A reference to a repository outside service.repos
- **WHEN** the suspected block names `acme/other#9`, `acme/other` is absent from `service.repos`, and the round runs against a fake store that counts its calls
- **THEN** the next step is `person`, and the fake store records no call for `acme/other`

### Requirement: A cited path does not end a cross-repository block wait
An item with the next step `blocked` that holds a blocker of another `service.repos` repository SHALL wait while that issue is open. A change of a path that the wait text of the item cites, which is not the block, SHALL NOT give the item a new look, and the round SHALL keep the wait with no model call. The close of that issue SHALL give the item a new look.

#### Scenario: A cited path of the wait text changes
- **WHEN** an item waits with `refine.blocked_by` holding `dan-petty/homelab#306` and `refine.wait_refs` holding `dan-petty/homelab#306,CONTEXT.md`, a commit after `refine.read_at` changes `CONTEXT.md`, and that issue is open
- **THEN** the round leaves the item in its wait with no model call and records no new comment

#### Scenario: The recorded blocker closes
- **WHEN** `dan-petty/homelab#306` closes while the item holds it in `refine.blocked_by`
- **THEN** the next round refines the item again
