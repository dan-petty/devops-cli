## REMOVED Requirements

### Requirement: A plan body puts its text above the Plans line
**Reason**: A delivery body has no form, so no message names `Closes` for a short text.
**Migration**: "A short plan text names the Plans line".

## MODIFIED Requirements

### Requirement: A staged item gets a draft pull request
The job SHALL open a draft pull request whose title is `docs(spec): plan #<issue> <summary>` and whose body starts with `Plans #<issue>` and holds no closing keyword. The part of the title after the colon SHALL have at most 60 characters, and the job SHALL NOT cut it: the schema keeps a summary short enough for an issue number of up to 6 digits, and a longer number stops that item with an error. The job SHALL NOT mark the pull request ready: the row `stage_ready` of the Service does.

#### Scenario: The draft opens
- **WHEN** the job stages a Ready bug
- **THEN** a draft pull request opens with a body that starts with `Plans #<issue>`

#### Scenario: The body names no closing keyword
- **WHEN** the plan of the model holds the text `Closes #12` in its description of the change
- **THEN** the job stops that item with a failure that names the closing keyword, and pushes nothing

#### Scenario: The title of a bug and of a feature
- **WHEN** the job stages item 12, a bug, and item 13, a feature
- **THEN** the title of each draft starts with `docs(spec): plan #12` and `docs(spec): plan #13` (each followed by a space), and the branch of each keeps the type of its issue

#### Scenario: A summary at the limit
- **WHEN** the model gives a summary of the most characters that the schema accepts (47: the room after `plan #<issue>` followed by a space for an issue number of 6 digits) for item 7 and for item 3249
- **THEN** the title holds the whole summary, ends with no `...`, has at most 72 characters, and the planner prompt names the same limit

#### Scenario: A long summary
- **WHEN** the model gives a summary that has more than 47 characters as the title shows it, such as 48 characters, or 47 characters with a handle that gets a code span
- **THEN** the schema refuses the reply, the reply goes back to the model with the count and the limit, and a second refusal stops that item only

#### Scenario: Spare whitespace costs nothing
- **WHEN** the model gives a summary of 47 characters followed by a new line
- **THEN** the schema accepts the reply, because the title shows the text on one line

#### Scenario: A number of 7 digits
- **WHEN** the job builds the title of item 1000000 for a summary of 47 characters
- **THEN** the job stops that item with an error that names the limit, and the title is not cut

#### Scenario: An emoji counts as two
- **WHEN** the model gives a summary of 24 emoji, which are 24 characters and 48 UTF-16 code units
- **THEN** the schema refuses the reply, because it counts 48 units

#### Scenario: A blank summary
- **WHEN** the model gives a summary of spaces and new lines only
- **THEN** the schema refuses the reply, because the title would show no summary

## ADDED Requirements

### Requirement: A short plan text names the Plans line
`plan_body_problems` SHALL read the plan text above the `Plans #<issue>` line. A plan body with too little text SHALL be refused with a message that names `Plans`, states that the text goes above it, and gives the minimum of 20 characters. `build_plan_body` SHALL write the text, then `Plans`, then `Change:`.

#### Scenario: Text above Plans
- **WHEN** a plan body holds the text, then `Plans #<issue>`, then the `Change:` line of the active folder of the same issue
- **THEN** `plan_body_problems` returns an empty list

#### Scenario: A short plan text
- **WHEN** a plan body holds fewer than 20 characters above `Plans`
- **THEN** the message names `Plans`, says that the text goes above it, and gives the minimum of 20 characters
