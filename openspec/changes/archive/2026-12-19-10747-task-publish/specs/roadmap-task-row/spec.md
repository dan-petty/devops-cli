## ADDED Requirements

### Requirement: Code publishes the reply
In the mode `on`, code SHALL make every write of a reply, with the token of the permission set `CONST_GITHUB_APP_TASK_TOKEN_PERMISSIONS`, after it masks the finding, the sources and each action text. It SHALL write one evidence comment with the job marker, then each action up to `roadmap.task.max_actions`, then close the item when the verdict is `answered` or return it to New when the verdict is `partly` or `cannot_answer`. A stop SHALL write nothing.

#### Scenario: An answered reply
- **WHEN** the reply has the verdict `answered`
- **THEN** the item holds one evidence comment and is closed as completed

#### Scenario: A partly answered reply
- **WHEN** the reply has the verdict `partly`
- **THEN** the item holds one evidence comment, is open and has the Status New

#### Scenario: A rerun after a partial write
- **WHEN** the step runs again after the comment and the actions were written
- **THEN** it adds no second comment and files no second issue

#### Scenario: A large report
- **WHEN** the text is over the comment limit
- **THEN** the full text goes to `publish_artifact` and the comment holds the key, or the comment says that the text is cut while artifacts are off
