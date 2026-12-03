## MODIFIED Requirements

### Requirement: Marker-identified onboarding issue is idempotent and redacted
When missing dependencies or person steps remain, the `onboard` row SHALL keep one open issue with `CONST_ROADMAP_ONBOARD_ISSUE_MARKER`. It SHALL compare its rendered text with the body up to the first job block, without the roadmap record, and write only if they differ. A write SHALL replace that text and keep the job blocks and the record. The row SHALL send zero writes when every row is present, keep `not readable` states non-failing with zero writes, and redact secrets with `mask_secrets`.

#### Scenario: Idempotent second round and updated round
- **WHEN** `run_onboard_for_repo` runs on an un-onboarded repo, runs a second time unchanged, and then runs after the repository's missing rows change
- **THEN** round 1 creates 1 issue via `POST /repos/{repo}/issues`, round 2 sends zero write requests, and round 3 sends 1 `PATCH /repos/{repo}/issues/{number}` with zero second `POST /repos/{repo}/issues`.

#### Scenario: Unreadable baseline due to missing copier binary
- **WHEN** `copier` is unavailable on `PATH` during `run_onboard_for_repo`
- **THEN** no exception fails the row, no label or PR write is sent, and the onboarding issue lists the `not readable` status and `uv tool install copier` person step without secret values.

#### Scenario: An unchanged round after other jobs wrote in the issue
- **WHEN** the onboarding issue of the fake repository holds the text of the row and a roadmap record, with or without a section of refine, and `run_onboard_for_repo` runs with no change of the repository
- **THEN** the round sends zero write requests.

#### Scenario: A changed round keeps the section of refine and the record
- **WHEN** the onboarding issue of the fake repository holds an old text of the row and a roadmap record, with or without a section of refine, and `run_onboard_for_repo` runs after the missing rows of the repository change
- **THEN** the round sends 1 `PATCH /repos/{repo}/issues/{number}`, and the body holds the new text of the row once, the roadmap record once, and the section of refine once when the issue held one.
