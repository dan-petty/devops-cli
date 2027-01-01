# roadmap-retitle Specification

## Purpose
How `devops roadmap step retitle` and the guards around it keep the title summary of roadmap items within the limit of 60 characters, so that the stage job and the implement job do not leave out an item for its title.

## Requirements

### Requirement: Intake refuses a long summary
`devops roadmap intake --title` SHALL refuse a new candidate whose title has a Conventional Commit type and a summary longer than `SUMMARY_MAX_CHARS`, and SHALL write no issue.

#### Scenario: Intake with an over-limit summary
- **WHEN** a new candidate has a title with a summary of 61 characters
- **THEN** the command exits 1 with a message that names 61 and 60, and no issue is created

### Requirement: A person's edit is kept
The repair pass MUST NOT change a title whose last change on the timeline a person made. A change made by an App or another bot is no person's edit, and the comments of the jobs do not decide it. The pass SHALL make no model request for such an item.

#### Scenario: Rename after the last job comment
- **WHEN** a person renames an item after the last job comment on it
- **THEN** the pass leaves the title and reports that it skipped the item

#### Scenario: Rename, then a job comment
- **WHEN** a person renames an item, a job comments on it afterwards, and the pass runs
- **THEN** the pass leaves the title and reports that it skipped the item

#### Scenario: Rename, then a refine comment and a body edit
- **WHEN** a person renames an item, a refine next-step comment is posted, the body is edited, and the pass runs
- **THEN** the pass leaves the title, writes `retitle.skipped`, and reports that it skipped the item

#### Scenario: Rename by the App
- **WHEN** the App `devops-cli-service` made the last title change, which the timeline records with the actor type `Bot`, and the title has an unlisted type
- **THEN** the pass does not keep the title as a person's edit, and it writes `retitle.fault`

### Requirement: A run is bounded
The repair pass SHALL examine at most `--limit` items, the lowest numbers first, and SHALL report how many items with a long title or an unlisted type wait.

#### Scenario: Limit of one
- **WHEN** two items have a long title and the limit is 1
- **THEN** the pass changes the lower-numbered item and the report counts one more item

### Requirement: Planned long title stops before model work
The implement job SHALL leave out a Planned item whose title summary is longer than `SUMMARY_MAX_CHARS`, before it reads the plan or makes a model request.

#### Scenario: Planned item with a long title
- **WHEN** the implement job judges a Planned item with a 70-character summary
- **THEN** the item is left out with the reason of the stage job, and no request is made

### Requirement: Inbox lists a long-titled item
`devops roadmap inbox` SHALL list a blocked open item even when its title summary is longer than `SUMMARY_MAX_CHARS`.

#### Scenario: Inbox with an over-limit title
- **WHEN** an open item has the status Blocked and a 70-character summary
- **THEN** the inbox output includes the item

### Requirement: Skip mark
When the repair pass leaves an item with a long title or an unlisted title type, it SHALL write the mark `retitle.skipped` in the job record of the item, once, with one write. The value SHALL be a hash of the title, the text of a person in the body and the `stage.pr` mark that the decision read. The pass SHALL write no mark for an item that it retitles.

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

### Requirement: A skipped item is not selected again
The selection of the repair pass SHALL leave out an open item whose `retitle.skipped` equals the hash of its current title, the text of a person in its body and its `stage.pr` mark. It SHALL select the item again when its title, that text or its `stage.pr` mark changes. A comment on the item SHALL NOT select it again. A skipped item SHALL NOT hold a place of `--limit`.

#### Scenario: Next round after a skip
- **WHEN** the pass skipped an item and runs again with no change to the item
- **THEN** the selection does not hold the item, and a later item with a long title takes the place of the limit

#### Scenario: The item changes
- **WHEN** the title, the text of a person in the body or the `stage.pr` mark of a skipped item changes
- **THEN** the selection holds the item again

### Requirement: A skipped item costs one write once
A skipped item SHALL cost one write in the round that skips it. In a later round with no change to the item, it SHALL cost no read of its comments, no read of its title changes, no read of a pull request title and no model request.

#### Scenario: Two rounds
- **WHEN** the pass runs twice with `--confirm` on one item that it cannot shorten
- **THEN** the first round makes one write of the mark and the second round makes no write, no read of the item and no model request

### Requirement: Dry run lists the write of the mark
The dry run of the repair pass SHALL list the write of the mark `retitle.skipped` with the condition under which it runs.

#### Scenario: Preview of the writes
- **WHEN** the repair pass runs with `--dry-run`
- **THEN** the planned writes hold one write of the body of an item with a condition for a skipped item

### Requirement: Retitle logs each skip once
For each item it leaves, the retitle job SHALL write one log line that names the item and a reason key: `invalid-title-type` for an unlisted type, else `long-title`. The skip mark SHALL keep a later round from a second line while the title, the text of a person in the body and the plan mark stay the same.

#### Scenario: Two rounds over a type with no correction
- **WHEN** the job runs twice with `--confirm` on an item titled `wip(cli): finish the half-done work`
- **THEN** the log holds one line for the item, and the line holds `invalid-title-type`

### Requirement: Intake keeps a candidate with an unlisted title type
`devops roadmap intake --title` SHALL NOT refuse a new candidate because its title type is not in `CONST_BRANCH_TYPES`, also when its summary is over `SUMMARY_MAX_CHARS`. The retitle job corrects the type of the new item.

#### Scenario: Intake with a long security title
- **WHEN** a new candidate has the title `security(zsh): <summary of 80 characters>`
- **THEN** the title check of intake refuses nothing

### Requirement: The stage reason names the unlisted title type
For a title whose type is not in `CONST_BRANCH_TYPES`, the reason of the stage job and of the implement job SHALL name the type and `devops roadmap step retitle`, with the corrected title when the type has a correction. For a title with no type, the reason SHALL say that the title has no Conventional Commit type so the branch has no type, and SHALL NOT name the retitle job.

#### Scenario: A security title
- **WHEN** the stage job leaves out an item titled `security(ssh): verify node host keys`
- **THEN** the report line names `security` and `fix(security): verify node host keys`

#### Scenario: A type with no correction
- **WHEN** the stage job leaves out an item titled `wip: no type`
- **THEN** the report line names `wip` and says that `devops roadmap step retitle` marks the title as a fault

#### Scenario: A title with no type
- **WHEN** the stage job leaves out an item titled `The board is slow`
- **THEN** the report line says "The title has no Conventional Commit type, so the branch has no type." and does not name the retitle job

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

### Requirement: Rule faults
The `retitle` sweep step SHALL evaluate open items against title-length (`title_length`), unlisted-type (`unlisted_type`), missing-type (`missing_type`), and `.github/ISSUE_TEMPLATE/` required-section (`missing_section:<label>`) rules with no model call and no pod, SHALL record `retitle.fault` for items breaking rules, SHALL clear `retitle.fault` when clean, SHALL write `retitle.skipped` on person-edited titles (#4620), and SHALL log `fault`, `clear`, or `skipped` under `RoadmapJob.RETITLE`.

#### Scenario: Table of rule cases
- **WHEN** `run_retitle_step` evaluates items with an over-60-character summary, an unlisted type, an untyped title, a missing required issue-form section, and a valid item
- **THEN** the first four receive `retitle.fault` naming each broken rule, the untyped title receives `missing_type`, and the valid item receives no fault

### Requirement: Intake rewrites title faults
Intake SHALL include `retitle_fault` on triage requests when title rules are marked in `retitle.fault`, SHALL apply `corrected_title` and validated `title_summary` to both candidates and open placed items with title faults, SHALL clear `retitle.fault`, and SHALL emit `devops_cli_roadmap_retitle_fixes_total` and `devops_cli_roadmap_retitle_fix_lag_seconds`.

#### Scenario: Title rewrite during intake
- **WHEN** `plan_intake` and `apply_intake` process a candidate and a placed item with title-rule `retitle.fault` marks alongside a body-only fault item and a clean item
- **THEN** only the two title-faulted items receive rewritten titles and cleared `retitle.fault` marks, and the fixes counter increments by 2

### Requirement: Intake rewrites a placed title only from a current mark
Intake SHALL rewrite the title of an open placed item from its `retitle.fault` mark only when the mark `retitle.checked` equals the hash of the title, the text of a person in the body and the `stage.pr` mark that intake reads. Otherwise intake SHALL leave the title and the mark, and the next pass of the retitle step checks the item again.

#### Scenario: A mark of an older title
- **WHEN** a person renamed a placed item after the pass wrote `retitle.fault` for its older title, and intake runs for that item
- **THEN** the title stays, and the mark `retitle.fault` stays

#### Scenario: A mark of the current title
- **WHEN** the pass wrote `retitle.fault` for the current title, and intake runs for that item
- **THEN** intake rewrites the title from the mark

### Requirement: A round of another job leaves the check as it was
The retitle step SHALL hash and check the text of a person, that is, the body without the refine section and the alternatives block. It SHALL check an item again only when its title, that text or its `stage.pr` mark changes.

#### Scenario: A refine round changes only the checked-at line
- **WHEN** the step checks an item, refine rewrites its section with a new `checked-at` line, and the step runs again
- **THEN** the second run writes no mark, and `retitle.checked` keeps its value

#### Scenario: A heading only in the refine section
- **WHEN** the refine section holds the heading of a required section and the text of a person does not
- **THEN** the step writes the fault `missing_section:<label>`

#### Scenario: A new title or a new text
- **WHEN** a person changes the title, or the text, of a checked item
- **THEN** the next run writes a new `retitle.checked` mark

### Requirement: The step reads the issue forms only for a due item, once an hour
The retitle step SHALL read the issue forms of a repository only when an item is due, and SHALL hold the parsed forms for 1 hour (`CONST_ROADMAP_RETITLE_FORMS_CACHE_SECONDS`). A failed read SHALL hold nothing.

#### Scenario: No item is due
- **WHEN** the step runs and no open item needs a check
- **THEN** the run lists no template folder

#### Scenario: Two runs inside the hour
- **WHEN** the step runs twice with a due item each time, less than 1 hour apart
- **THEN** the store lists the template folder once, and it lists it again after the hour

### Requirement: Retitle row with no model and a dry run with no request
`NO_MODEL_ROWS` SHALL include `retitle`, `MODEL_ROWS` SHALL omit `retitle`, and `devops roadmap step retitle --dry-run` SHALL send 0 requests and emit one JSON result line.

#### Scenario: Dry run
- **WHEN** `devops roadmap step retitle --dry-run` runs
- **THEN** `--dry-run` sends 0 GitHub or model requests

### Requirement: Retitle records missing_type for an untyped title
The `retitle` sweep step SHALL record the fault `missing_type` for an open item whose title has no Conventional Commit type and no word in the position of a type.

#### Scenario: Open item with an untyped title
- **WHEN** a test runs the `retitle` step on an open item titled `The effects table shows an issue number as 7,001`
- **THEN** the item record holds the fault `missing_type`

### Requirement: Retitle ignores an unlisted type word
The `retitle` sweep step SHALL NOT record the fault `missing_type` when the title has a word in the position of a type, including a type that `CONST_BRANCH_TYPES` does not list.

#### Scenario: Title with an unlisted type word
- **WHEN** a test runs the `retitle` step on an open item titled `security(ssh): rotate the host key`
- **THEN** the item record holds `unlisted_type` and no `missing_type`

### Requirement: Retitle keeps a person's title for a missing type
The `retitle` sweep step SHALL NOT record the fault `missing_type` and SHALL keep the title when the last change to the title was by a person.

#### Scenario: Person-edited untyped title
- **WHEN** a test runs the `retitle` step on an open item whose untyped title matches the skip hash of a person edit
- **THEN** the title stays unchanged, the result is `skipped`, and the record holds no `missing_type` fault

### Requirement: Retitle keeps a parent tracker
The `retitle` sweep step SHALL NOT record the fault `missing_type` and SHALL keep the title for a parent tracker.

#### Scenario: Parent tracker with an untyped title
- **WHEN** a test runs the `retitle` step on an open parent tracker with an untyped title and on another open item with an untyped title
- **THEN** the parent tracker keeps its title and holds no `missing_type` fault, and the other item holds the `missing_type` fault

### Requirement: An untyped title makes the retitle job due
The due-job rules and `devops roadmap explain` SHALL name the `retitle` job as due for an open item whose title has no Conventional Commit type and no word in the position of a type, unless its skip mark matches its current state.

#### Scenario: Due job for an untyped title
- **WHEN** the due jobs are evaluated for an open item titled `The effects table shows an issue number as 7,001` with no skip mark
- **THEN** `retitle` is one of the due jobs

### Requirement: Intake rewrites a missing-type title from labels
Intake SHALL write a title for a placed open item with the `missing_type` fault, using the `type/*` label for the type and the `scope/*` label for the scope. The labels `type/bug`, `type/feature` and `type/infra` SHALL give `fix`, `feat` and `build`. The summary SHALL be the old title when it has at most `SUMMARY_MAX_CHARS` characters.

#### Scenario: Bug item with a scope and a short title
- **WHEN** a test runs intake on a placed open item with the `missing_type` fault, label `type/bug`, label `scope/roadmap`, and the title `The effects table shows an issue number as 7,001`
- **THEN** intake sets the title to `fix(roadmap): the effects table shows an issue number as 7,001`

### Requirement: Intake lowercases the first word of a missing-type summary
When the first word of the old title has one capital letter at its start and at least two letters, intake SHALL write the first letter of the summary in lower case. Intake SHALL keep a word such as `SLO`, `GitHub` or `A11y` as it is.

#### Scenario: A first word with one capital letter
- **WHEN** a test runs intake on a placed open item with the `missing_type` fault, label `type/bug`, and the title `The effects table is slow`
- **THEN** intake sets the title to `fix: the effects table is slow`

#### Scenario: A first word with more than one capital letter or a digit
- **WHEN** a test runs intake on a placed open item with the `missing_type` fault, label `type/bug`, and the title `A11y labels are wrong`
- **THEN** intake sets the title to `fix: A11y labels are wrong`

### Requirement: Intake maps a feature label and writes no empty scope
Intake SHALL map the `type/feature` label to `feat` and SHALL write no scope when the item has no `scope/*` label.

#### Scenario: Feature item with no scope label
- **WHEN** a test runs intake on a placed open item with the `missing_type` fault, label `type/feature`, no `scope/*` label, and the title `add the new report`
- **THEN** intake sets the title to `feat: add the new report` with no scope

### Requirement: Intake keeps a title with no type label
Intake SHALL keep the title and the `missing_type` fault when the placed item has no `type/*` label.

#### Scenario: Item with no type label
- **WHEN** a test runs intake on a placed open item with the `missing_type` fault and no `type/*` label, beside a placed item with the fault and label `type/bug`
- **THEN** the item without a type label keeps its title and the `missing_type` fault, and the item with label `type/bug` receives a rewritten title

### Requirement: Intake uses the triage summary for a long title
When the old title has more than `SUMMARY_MAX_CHARS` characters, intake SHALL use the `title_summary` from its triage call as the summary.

#### Scenario: Long missing-type title
- **WHEN** a test runs intake on a placed open item with the `missing_type` fault, a title longer than 60 characters, label `type/bug`, and a triage reply with `title_summary` `short summary`
- **THEN** intake sets the title to `fix: short summary`

### Requirement: Stage job accepts the rewritten title after one sweep
After one sweep of `retitle` and intake, the stage job SHALL take an item whose title was the reproduction title.

#### Scenario: Sweep fixes an item with the reproduction title
- **WHEN** a test runs the `retitle` step and intake on an open Ready item titled `The effects table shows an issue number as 7,001` with label `type/bug`, then checks the stage job title guard
- **THEN** the title gains the `fix` type, which the stage job accepts, and the stage selection does not leave the item out for its title type
