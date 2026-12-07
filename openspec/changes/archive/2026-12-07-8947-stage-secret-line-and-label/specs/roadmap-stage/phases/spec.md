## MODIFIED Requirements

### Requirement: Publish checks the plan files in its one push
`publish` SHALL push once: the writer SHALL call `publish_patch`, with the checks in `before_push`. The checks SHALL refuse a secret and a `created` date that is not the date of `prepare`. They SHALL run `openspec validate --strict` on the new tree. When `check_content` refuses a file for text that `redact_text` changes, the failure detail SHALL name the file path, the 1-based line number of the first finding, and the `<masked-...>` label without exposing the secret value or line text.

#### Scenario: An ended outcome with a refused folder
- **WHEN** the outcome holds the end `ended` and `openspec validate --strict` refuses the change folder of the new tree
- **THEN** `publish` records `plan_defect`, exits 1 and pushes no branch

#### Scenario: A plan file holds text that looks like a secret
- **WHEN** `check_content` inspects a plan file containing a secret pattern recognized by `redact_text`
- **THEN** `publish` records `plan_defect` whose `stage.failed_detail` names the file path, the 1-based line number, and the `<masked-...>` label, and omits the secret value
