## MODIFIED Requirements

### Requirement: Confirmed repair keeps type and scope
With `--confirm`, the repair pass SHALL replace only the summary of a title whose type is in `CONST_BRANCH_TYPES`, keep that type and the scope, and write a one-line title in the form `<type>(<scope>): <summary>` whose summary passes the rules of an issue title summary. It SHALL write one comment with the marker of the job. A title with an unlisted type gets the type of "Retitle corrects an unlisted title type".

#### Scenario: Confirmed repair
- **WHEN** the repair pass runs with `--confirm` on an item titled `fix(roadmap): ...` with a 68-character summary
- **THEN** the new title starts with `fix(roadmap): `, its summary has at most 60 characters, and the summary rules find no problem

### Requirement: Item without a plan uses the model
For an item that is not Planned, the repair pass SHALL ask the model for a summary, SHALL ask once more with the faults of a reply that breaks the issue title rules, and SHALL write only a title that passes them.

#### Scenario: Valid reply after one fault
- **WHEN** the first reply of the model is longer than the limit and the second reply is valid
- **THEN** the new title uses the second reply and the model records two requests

#### Scenario: Two faulty replies
- **WHEN** both replies break the issue title rules
- **THEN** the pass leaves the item and writes no comment

### Requirement: The row plans and applies the retitle job
The `retitle` row SHALL call `plan_retitle` with the model of the retitle job and `limit=DEFAULT_ROADMAP_RETITLE_LIMIT`, then call `apply_retitle` with the plan it got, and SHALL need no clone.

#### Scenario: Row run
- **WHEN** the row runs on a store with an open item whose title summary is longer than 60 characters.
- **THEN** the item gets a title whose summary passes the issue title rules, and the schedule records the success of `retitle`.

### Requirement: Skip mark
When the repair pass leaves an item with a long title or an unlisted title type, it SHALL write the mark `retitle.skipped` in the job record of the item, once, with one write. The value SHALL be a hash of the title, the body and the `stage.pr` mark that the decision read. The pass SHALL write no mark for an item that it retitles.

#### Scenario: The model gives no usable summary
- **WHEN** both replies of the model break the issue title rules and the pass runs with `--confirm`
- **THEN** the job record of the item holds `retitle.skipped`, and the pass wrote that mark once

#### Scenario: A person changed the title
- **WHEN** a person renamed an item after the last job comment and the pass runs with `--confirm`
- **THEN** the job record of the item holds `retitle.skipped`

#### Scenario: The title is changed
- **WHEN** the pass retitles an item
- **THEN** the pass writes no `retitle.skipped` for it

### Requirement: Skip mark covers every left item
The mark SHALL cover an item whose title a person changed, a Planned item without a usable plan title, and an item for which the model gave no summary that passes the issue title rules in two tries.

#### Scenario: A person-edit item is covered
- **WHEN** a person renamed an item after the last job comment and the pass runs with `--confirm`
- **THEN** the job record of the item holds `retitle.skipped`

## ADDED Requirements

### Requirement: The summary of an issue title that retitle writes
`summary_problems` SHALL refuse a summary that has more than 60 UTF-16 code units, that ends with `...` or `…`, that is a placeholder, or that holds `<word> #<number>` where the text after the number starts with that word or holds that number again.

#### Scenario: A repeated leading word
- **WHEN** the summary is `plan #2950 plan alternatives coverage telemetry`
- **THEN** the rules find one problem, and its text names the word `plan`

#### Scenario: A later use of the word
- **WHEN** the summary is `plan #3200 Refuse placeholder and cut plan text`
- **THEN** the rules find no problem

#### Scenario: A summary over the limit
- **WHEN** the summary has 61 characters
- **THEN** the rules find one problem, and its text names the limit 60
