## MODIFIED Requirements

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

## ADDED Requirements

### Requirement: Intake rewrites a placed title only from a current mark
Intake SHALL rewrite the title of an open placed item from its `retitle.fault` mark only when the mark `retitle.checked` equals the hash of the title, the body and the `stage.pr` mark that intake reads. Otherwise intake SHALL leave the title and the mark, and the next pass of the retitle step checks the item again.

#### Scenario: A mark of an older title
- **WHEN** a person renamed a placed item after the pass wrote `retitle.fault` for its older title, and intake runs for that item
- **THEN** the title stays, and the mark `retitle.fault` stays

#### Scenario: A mark of the current title
- **WHEN** the pass wrote `retitle.fault` for the current title, and intake runs for that item
- **THEN** intake rewrites the title from the mark
