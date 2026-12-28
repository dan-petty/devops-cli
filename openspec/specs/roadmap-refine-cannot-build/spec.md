# roadmap-refine-cannot-build Specification

## Purpose

Ensure refine honors open `(a person decides)` questions before empty `acceptance_criteria` checks, handles typed `cannot_build` replies cleanly, and records diagnostic `stop_reason` and `acceptance_criteria` counts on failed form checks.

## Requirements

### Requirement: Person question precedes missing criterion
Refine SHALL record an open `(a person decides)` question as a person wait even when the proposal has an empty `acceptance_criteria` list.

#### Scenario: Open person question with no criterion
- **WHEN** a scripted model returns a proposal that fits one pull request with an empty `acceptance_criteria` list and a key question marked `(a person decides)`
- **THEN** the refine round posts the question comment and records no `form_check` failure and no retry

### Requirement: Cannot-build result
Refine SHALL accept a reply that states the item cannot be built as written, with a reason and evidence, and SHALL write no proposal for that reply. A reply that holds an ordered list of at most 10 commands SHALL record the `agent` route: `refine.next_step=agent`, the commands in order in `refine.agent_command`, `refine.agent_latest_start`, and no `refine.cannot_build`. A reply with no command SHALL record the person wait.

#### Scenario: Cannot-build reply
- **WHEN** a scripted model returns the cannot-build result with a reason and evidence instead of a proposal
- **THEN** refine posts one comment with the reason and evidence, records a person next step, and writes no proposal to the issue

#### Scenario: Cannot-build reply with two commands
- **WHEN** a scripted model returns the cannot-build result with a reason, evidence and an `agent_command` list of two commands
- **THEN** refine posts one comment that names both commands in order, records `refine.next_step=agent` with the two commands in order in `refine.agent_command`, and records no `refine.cannot_build`

### Requirement: No retry until the body changes or a trusted reply comes
Refine SHALL not retry a cannot-build result until the issue body changes or the owner, a member or a collaborator replies after the comment of the cannot-build round. A reply of an unknown account or of a bot SHALL not retry it.

#### Scenario: Same body after cannot-build
- **WHEN** the refine job runs again on the same issue body after a cannot-build result, with no trusted reply and with the present `refine.rules`
- **THEN** it makes no model call and posts no second comment

#### Scenario: A trusted reply after cannot-build
- **WHEN** the owner replies to an item after the comment of its cannot-build round
- **THEN** the next round refines the item again

### Requirement: Cannot-build result line
The result line of a cannot-build round MUST name the cannot-build result and MUST NOT name the class `form_check`.

#### Scenario: Result line of cannot-build round
- **WHEN** a refine round ends with the cannot-build result
- **THEN** the result line names `cannot_build` and holds no `class=form_check` and no `failed_1=acceptance_criteria`

### Requirement: Failed form-check record
A failed `acceptance_criteria` form check SHALL record the stop reason and the criterion count in its result line.

#### Scenario: Failed form-check with no saved reply
- **WHEN** a refine round fails the form check on `acceptance_criteria`
- **THEN** the result line names `stop_reason` and the count of `acceptance_criteria`

### Requirement: A cannot-build reply refuses more than 10 commands
A `cannot_build` reply MUST refuse an `agent_command` list that holds more than `CONST_ROADMAP_REFINE_MAX_AGENT_COMMANDS` commands, and MUST refuse a command that is an empty text, a placeholder or a text that holds a line break, because each command is one line of the record. The error for a long list MUST name the limit of 10 commands. A refused reply MUST make no write of the route: no comment of the route, no `refine.agent_command`, no `refine.next_step=agent` and no `refine.cannot_build`.

#### Scenario: A reply with 11 commands
- **WHEN** `CannotBuild` validates a reply whose `agent_command` list holds 11 commands
- **THEN** the validation fails with an error that names the limit of 10 commands, and the round makes no write of the route

#### Scenario: A reply with an empty command or a placeholder
- **WHEN** `CannotBuild` validates a reply whose `agent_command` list holds an empty text, or a reply whose list holds a placeholder
- **THEN** the validation fails in each case, and a reply with an empty list validates

#### Scenario: A reply with a command that holds a line break
- **WHEN** `CannotBuild` validates a reply whose `agent_command` list holds one command with a line break
- **THEN** the validation fails, so the stored value, which holds one command on each line, never reads back as more commands than the reply held

#### Scenario: A refused reply writes nothing
- **WHEN** the round receives a reply that the reply check refuses (11 commands, or a command with a line break)
- **THEN** the round records no `refine.agent_command`, no `refine.next_step=agent` and no `refine.cannot_build`, and posts no comment of the route

### Requirement: A no-file item returns cannot_build with its commands
The reply prompt and the proposal prompt MUST state that an item whose whole work is commands that an agent runs, and that changes no file, returns `cannot_build` with its commands and no proposal, so that the item takes the `agent` route and not the stage job.

#### Scenario: The prompts hold the no-file rule
- **WHEN** `git grep -n "changes no file" -- src/devops_cli/ai/tasks/roadmap_refine_reply.md src/devops_cli/ai/tasks/roadmap_refine_proposal.md` runs
- **THEN** the command finds the rule that an item that changes no file returns `cannot_build` with its commands and no proposal in both prompts

### Requirement: A cannot-build reply refuses a stub reason or evidence
`CannotBuild` SHALL refuse a `reason` or `evidence` that `is_placeholder` takes as a placeholder, with the error type `placeholder_text`. A refused reply SHALL go back to the model once. A second stub reply SHALL be a placeholder failure of the item: refine SHALL write no record mark, no comment and no body, and the record SHALL keep its next step.

#### Scenario: A reply with a stub reason and evidence
- **WHEN** `CannotBuild` validates `reason` `Placeholder reason.`, `evidence` `Placeholder evidence.` and `agent_command` `["echo test"]`
- **THEN** validation fails with the type `placeholder_text`, and the refine record keeps its previous next step

#### Scenario: Two stub cannot-build replies in a round
- **WHEN** the model returns that cannot-build reply twice for one item
- **THEN** the plan holds one placeholder failure of the item, the model got 2 calls, the item gets no comment and no job record write, and its recorded next step stays as it was

#### Scenario: A reason that names the word in a sentence
- **WHEN** `CannotBuild` validates `reason` `The placeholder of the template stays in the body.` and a real `evidence`
- **THEN** validation passes
