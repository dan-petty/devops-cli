## MODIFIED Requirements

### Requirement: Intake rewrites a placed title only from a current mark
Intake SHALL rewrite the title of an open placed item from its `retitle.fault` mark only when the mark `retitle.checked` equals the hash of the title, the text of a person in the body and the `stage.pr` mark that intake reads. Otherwise intake SHALL leave the title and the mark, and the next pass of the retitle step checks the item again.

#### Scenario: A mark of an older title
- **WHEN** a person renamed a placed item after the pass wrote `retitle.fault` for its older title, and intake runs for that item
- **THEN** the title stays, and the mark `retitle.fault` stays

#### Scenario: A mark of the current title
- **WHEN** the pass wrote `retitle.fault` for the current title, and intake runs for that item
- **THEN** intake rewrites the title from the mark

## ADDED Requirements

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
