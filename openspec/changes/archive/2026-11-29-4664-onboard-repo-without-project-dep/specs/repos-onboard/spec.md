## ADDED Requirements

### Requirement: Onboard row runs for each managed repository
The Service SHALL provide an `onboard` row on `STATUS_LANE_ROWS` (`needs_clone=False`) that runs `service_onboard` for a managed repository, and `run_onboard_managed_repos` SHALL run the check pass once for each repository in `service.repos`.

#### Scenario: A round with two managed repositories
- **WHEN** `run_onboard_managed_repos` runs with `service.repos` set to two repositories over the HTTP and process fakes
- **THEN** it runs once per repository and returns one `OnboardServiceResult` for each repository.

### Requirement: Check pass reports missing project files without modifying settings
The `onboard` row SHALL run the read-only check pass of `onboard_repository` (`confirm=False`, `wait_for_checks=False`) and record missing dependencies such as `openspec/config.yaml` without sending any `PATCH /repos/{repo}`, ruleset write, or merge mutation.

#### Scenario: A default branch with no openspec/config.yaml
- **WHEN** `run_onboard_for_repo` runs against a fake repository whose default branch lacks `openspec/config.yaml` and whose baseline settings and ruleset differ
- **THEN** the result lists `openspec/config.yaml` as a missing dependency and sends zero `PATCH /repos/{repo}`, ruleset, or merge requests.

### Requirement: Write pass creates missing labels and one draft template PR without polling checks
The `onboard` row SHALL run `onboard_repository` with `confirm=True`, `only=frozenset({8, 9})`, and `wait_for_checks=False` when Labels or Template pull request has pending changes, keeping differing existing files untouched and never polling `/check-runs` or commit statuses.

#### Scenario: A repository with missing labels, differing AGENTS.md, and no template PR
- **WHEN** `run_onboard_for_repo` runs over the HTTP and process fakes
- **THEN** fake GitHub receives `POST /repos/{repo}/labels` for missing labels, one `POST /repos/{repo}/pulls` with `draft: true`, preserves `AGENTS.md` without overwriting it, and sends zero requests to `/check-runs` or `/statuses`.

### Requirement: Marker-identified onboarding issue is idempotent and redacted
When missing dependencies or person steps remain, the `onboard` row SHALL open one issue holding `CONST_ROADMAP_ONBOARD_ISSUE_MARKER`, update that existing open issue when its rendered body changes, send zero writes when unchanged or when every row is present, keep `not readable` states non-failing with zero writes, and redact any secrets with `mask_secrets`.

#### Scenario: Idempotent second round and updated round
- **WHEN** `run_onboard_for_repo` runs on an un-onboarded repo, runs a second time unchanged, and then runs after the repository's missing rows change
- **THEN** round 1 creates 1 issue via `POST /repos/{repo}/issues`, round 2 sends zero write requests, and round 3 sends 1 `PATCH /repos/{repo}/issues/{number}` with zero second `POST /repos/{repo}/issues`.

#### Scenario: Unreadable baseline due to missing copier binary
- **WHEN** `copier` is unavailable on `PATH` during `run_onboard_for_repo`
- **THEN** no exception fails the row, no label or PR write is sent, and the onboarding issue lists the `not readable` status and `uv tool install copier` person step without secret values.
