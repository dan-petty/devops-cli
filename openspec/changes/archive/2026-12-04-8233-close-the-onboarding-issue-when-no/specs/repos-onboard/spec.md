## MODIFIED Requirements

### Requirement: Marker-identified onboarding issue is idempotent and redacted
When missing dependencies or person steps remain, the `onboard` row SHALL keep one open issue with `CONST_ROADMAP_ONBOARD_ISSUE_MARKER`. It SHALL compare its rendered text with the body up to the first job block, without the record, and write only if they differ. A write SHALL replace that text and keep the job blocks and the record. The row SHALL send zero writes when every row is present and no marked issue is open, keep `not readable` rows non-failing, and redact secrets with `mask_secrets`.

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

## ADDED Requirements

### Requirement: A round with no actionable row closes the marked issue
When a round finds no actionable row and no person step, and one open issue of the repository holds `CONST_ROADMAP_ONBOARD_ISSUE_MARKER`, the `onboard` row SHALL post one comment on that issue and then close it with the state reason `completed`.

#### Scenario: A clean round closes the open issue
- **WHEN** a test in `tests/github/onboard/test_service_onboard.py` runs `run_onboard_for_repo` over the fake GitHub for a repository whose checked rows are all `present` and whose open onboarding issue holds the marker
- **THEN** the fake records one `PATCH /repos/{repo}/issues/{number}` whose body holds `state: closed` and `state_reason: completed`, and the result holds the number of that issue and the action `closed`

#### Scenario: The comment comes before the close
- **WHEN** the round closes the open onboarding issue
- **THEN** the fake records one `POST /repos/{repo}/issues/{number}/comments` with the body `The Service onboarding round found no missing row and no person step.` before the close `PATCH`, and no other comment request

#### Scenario: The round after the close sends no write
- **WHEN** the round that closed the issue runs again over the fake GitHub and no row is actionable
- **THEN** the fake records no `PATCH` and no `POST` on an issue route, the result holds `issue_number` `None` and `issue_action` `none`, and the issue stays closed with its one comment

#### Scenario: An actionable row keeps the issue open
- **WHEN** the round finds a missing dependency and the open onboarding issue holds the marker
- **THEN** the round sends one `PATCH` of the issue body, no comment and no `state: closed`, and the issue stays open

#### Scenario: A person step keeps the issue open
- **WHEN** a test in `tests/github/onboard/test_service_onboard.py` runs a round that finds a person step and an open onboarding issue that holds the marker
- **THEN** no request body holds `state: closed`, and the issue stays open

#### Scenario: An open issue without the marker stays open
- **WHEN** the only open issue of the repository holds no marker and the round finds no actionable row and no person step
- **THEN** the fake records no `PATCH` and no comment `POST` on that issue, and the issue stays open
