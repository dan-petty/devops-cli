## REMOVED Requirements

### Requirement: The title has a type, a declared scope and a short summary
**Reason**: commitizen holds the form of a title (`commit-message-form`).
**Migration**: The rules of the summary of an issue title are in `roadmap-retitle`.

### Requirement: The body ends with Closes and the Change line
**Reason**: No rule judges the text of a delivery body.
**Migration**: The pull request template gives `Closes #<issue>`, and the item rules of `pr-merge-readiness` hold the closing issue and the archived change.

### Requirement: The body closes one issue and holds no stand-in text
**Reason**: No rule judges the text of a delivery body.
**Migration**: "The delivery body builder refuses a second closing reference" keeps the guard of a model-written text.

### Requirement: The rules cut no text
**Reason**: The builders judge no form of a title or a delivery body.
**Migration**: "The delivery body builder refuses a second closing reference" and "devops pr describe refuses an input that gives no pull request".

### Requirement: devops pr describe prints the title and the body
**Reason**: `devops pr create` no longer checks the output.
**Migration**: "devops pr describe prints the pull request of an issue".

### Requirement: devops pr describe refuses and prints nothing
**Reason**: The title and body rules of its refusals are gone.
**Migration**: "devops pr describe refuses an input that gives no pull request".

### Requirement: devops pr create refuses a pull request that breaks the form
**Reason**: The hooks and CI check the form.
**Migration**: "devops pr create checks no title and no delivery body".

### Requirement: devops pr create checks the body only in a repository with OpenSpec
**Reason**: Only a plan body has a check.
**Migration**: "devops pr create checks a plan body in a repository with OpenSpec".

### Requirement: A dry run checks the form without a request
**Reason**: A dry run checks only a plan body.
**Migration**: "A dry run checks a plan body without a request".

### Requirement: The workflow and the module hold the same rule
**Reason**: One configuration of commitizen holds the rule, and there is no scope list.
**Migration**: `commit-message-form`.

### Requirement: A plan body has the Plans line and no closing keyword
**Reason**: A delivery body has no `Closes` rule.
**Migration**: "A plan body holds its Plans line and closes nothing".

### Requirement: A title repeats no word and no issue number
**Reason**: No rule judges the words of a pull request title.
**Migration**: The rules of the summary of an issue title are in `roadmap-retitle`.

### Requirement: devops pr edit refuses a title that the title check refuses
**Reason**: CI checks the title of each edit.
**Migration**: `commit-message-form`.

### Requirement: A dry run checks the scope against the checkout labels
**Reason**: A title needs no scope label.
**Migration**: none.

### Requirement: A body text that ends with a cut mark is refused
**Reason**: A delivery body has no cut mark rule.
**Migration**: "A plan text that ends with a cut mark is refused".

### Requirement: The open step and the ready check measure one text
**Reason**: The open step and the ready check measure no body.
**Migration**: "The plan checks measure one text".

### Requirement: PR create form checks apply to file bodies
**Reason**: A delivery body has no length rule.
**Migration**: "devops pr create checks a plan body in a repository with OpenSpec" reads the body of `--body-file` too.

## MODIFIED Requirements

### Requirement: Each reader takes the marker line by one rule
The plan form check, the measure of the body limit, the plan check and the grounding of a plan SHALL take a line as the `Plans` line by one rule. The rule takes a line that is `Plans #<issue>` when the whitespace at its ends is removed. The issue SHALL have ASCII digits only, because GitHub links no other digit. The form check SHALL count each line that the rule takes, so a second such line is a problem.

#### Scenario: A padded Plans line above the Plans line
- **WHEN** a plan body has a text of 58 characters, then `Plans #5020` with a space at its end, a text of 2,000 characters, the line `Plans #5020` and the `Change:` line
- **THEN** the plan form check finds one problem, and its text names the single line `Plans #5020`

#### Scenario: A Plans line with whitespace at its ends
- **WHEN** a plan body has the line `Plans #3215` with a space at its end, or with a tab at its start
- **THEN** the plan form check, the plan check, the grounding of a plan and the measure each take that line as the `Plans` line

#### Scenario: A Plans line with digits that are not ASCII
- **WHEN** a plan body has the line `Plans #` with the full-width digits of 3215
- **THEN** no reader takes that line as the `Plans` line, and the plan form check finds the problem of the missing `Plans` line

## ADDED Requirements

### Requirement: The delivery body builder refuses a second closing reference
`build_body` SHALL return the why, the line `Closes #<issue>`, the line `Change:` when a change folder is given, and each attribution paragraph, with no text cut. It SHALL raise `ValidationError` when the why or an attribution paragraph holds a closing keyword before an issue reference.

#### Scenario: A body with its parts
- **WHEN** a body is built from a text, an issue, a folder and two attribution paragraphs
- **THEN** the body is the text, `Closes #<issue>`, the `Change:` line and the two paragraphs, each after a blank line

#### Scenario: A body with no change folder
- **WHEN** a body is built with no folder
- **THEN** the body is the text and `Closes #<issue>`

#### Scenario: A text that closes another issue
- **WHEN** the why or an attribution paragraph holds `fixes #1` and the issue is 3198
- **THEN** the builder raises `ValidationError`, and its message says that the body closes 2 issues

### Requirement: devops pr describe prints the pull request of an issue
`devops pr describe <issue> --summary <text>` SHALL print a title, a blank line and a body. The title SHALL have the type and scope of the issue title and `<text>`, with no scope when it is over 72 characters. The body SHALL be `--why` or the `Why` of the proposal, `Closes #<issue>`, the `Change:` line with the archive folder (today when not archived) and each `--attribution`.

#### Scenario: A change that is not archived
- **WHEN** issue 1 is an item titled `feat(pr): build the form` and its change folder `openspec/changes/1-form/` has a section `Why`
- **THEN** the output is `feat(pr): <summary>`, a blank line, the why, `Closes #1`, and the `Change:` line with `openspec/changes/archive/<today>-1-form/`
- **AND** stderr names the date of today

#### Scenario: An archived change
- **WHEN** the change of issue 1 is in `openspec/changes/archive/2026-11-02-1-form/`
- **THEN** the `Change:` line names that folder, and stderr is empty

#### Scenario: The why option
- **WHEN** `--why "A shorter reason, here."` is given
- **THEN** the body holds that text and not the section of the proposal

#### Scenario: Attribution paragraphs
- **WHEN** `--attribution` is given twice
- **THEN** the output ends with the `Change:` line, a blank line, the first value, a blank line and the second value

#### Scenario: A dry run of describe
- **WHEN** `devops pr describe 1 --summary "a summary" --dry-run` runs
- **THEN** the output lists a read of `repos/<repo>/issues/1`, and the command opened no roadmap store

### Requirement: devops pr describe refuses an input that gives no pull request
`devops pr describe` SHALL exit 1, print the reason to stderr and print nothing to stdout when: the summary gives no title on one line of at most 72 characters; the issue title has no Conventional Commit type; the proposal has no section `Why`; the text of the proposal holds a closing keyword for an issue other than the delivered issue; the issue has no change folder, or more than one; or the number is no item of the roadmap.

#### Scenario: A summary that is too long
- **WHEN** the summary gives a title over 72 characters with no scope too
- **THEN** the exit status is 1, stdout is empty, and stderr names the limit 72

#### Scenario: A proposal with no why
- **WHEN** the proposal has no section `Why`
- **THEN** the exit status is 1 and stderr names the proposal and the option `--why`

#### Scenario: A why that closes an issue
- **WHEN** the section `Why` says `This closes #7` for issue 1
- **THEN** the exit status is 1 and stderr names the closing keyword

#### Scenario: No change folder
- **WHEN** the issue has no folder under `openspec/changes/` and none in the archive
- **THEN** the exit status is 1 and stderr names the issue

#### Scenario: Not an item
- **WHEN** the number is no item of the roadmap
- **THEN** the exit status is 1 and stderr says that the issue is no item

### Requirement: devops pr create checks no title and no delivery body
`devops pr create` and `devops pr edit` SHALL send the title as given. `devops pr create` SHALL open each pull request whose title is no plan title as a draft, whatever its body is.

#### Scenario: A delivery with any text
- **WHEN** `devops pr create` is given the title `A plain title` and an empty body
- **THEN** it sends the create request with `--draft`, and stderr is empty

### Requirement: devops pr create checks a plan body in a repository with OpenSpec
Where the base branch of the target repository holds `openspec/config.yaml`, `devops pr create` SHALL judge the body of a pull request whose title is a plan title with the plan form, and exit 1 on a problem before it opens anything. A read of the file that fails for another reason than a missing file SHALL stop the command with exit 1 and the error.

#### Scenario: A repository without OpenSpec
- **WHEN** the default branch of the repository that `--repo` names has no `openspec/config.yaml`, and a plan body has no `Plans` line
- **THEN** the command sends the create request with `--draft` and the body as given

#### Scenario: A repository with OpenSpec
- **WHEN** the default branch holds `openspec/config.yaml`, and a plan body has no `Plans` line and no `Change:` line
- **THEN** the exit status is 1, no create request is sent, and stderr names both lines

### Requirement: A dry run checks a plan body without a request
`devops pr create --dry-run` SHALL judge a plan body only when `--repo` is not given and the checkout holds `openspec/config.yaml`, and SHALL send no request and open no roadmap store.

#### Scenario: A dry run of a refused plan
- **WHEN** a dry run in a checkout with `openspec/config.yaml` has a plan title and a body with no `Plans` line
- **THEN** the exit status is 1, and the command opened no roadmap store

### Requirement: A plan body holds its Plans line and closes nothing
The plan form SHALL be: the text, exactly one line `Plans #<issue>` that names the issue of the title, no closing reference, and a `Change:` line with the active change folder of the same issue. The form SHALL ask a plan body for no `Closes` line.

#### Scenario: A plan body in the form opens a draft
- **WHEN** the title is `docs(spec): plan #3236 revise scope` and the body has the line `Plans #3236` and the line `Change: \`openspec/changes/3236-x/\``
- **THEN** the command opens a draft pull request

#### Scenario: A plan body that closes its issue opens nothing
- **WHEN** the body of that plan has the lines `Plans #3236` and `Closes #3236`
- **THEN** the command prints that a plan closes no issue and opens nothing

### Requirement: A plan text that ends with a cut mark is refused
`plan_body_problems` SHALL name a problem when the text above `Plans` ends with `...` or `…`, and `build_plan_body` SHALL raise `ValidationError` that names it. The rule SHALL read the text as given and SHALL cut nothing.

#### Scenario: A cut plan text
- **WHEN** a plan body is built with a text that ends with `...`
- **THEN** `build_plan_body` raises `ValidationError` with no body returned

### Requirement: The plan checks measure one text
The plan form check and the plan check SHALL give the body limit the text of one function. That text SHALL end at the first line that is `Plans #<issue>` when the whitespace at the ends of that line is removed. The whitespace at the start and at the end of the text SHALL NOT count.

#### Scenario: A plan body that starts with a blank line
- **WHEN** a plan body starts with a blank line, then a text of 1,000 characters, the `Plans` line and the `Change:` line
- **THEN** the plan form check and the plan check find no problem of the length

#### Scenario: A Plans line with a space at its end
- **WHEN** a plan body has a text of 1,000 characters, then the line `Plans #<issue>` with a space at its end, and the `Change:` line
- **THEN** the plan check finds no problem of the length, and the measured text is the text of 1,000 characters
