## MODIFIED Requirements

### Requirement: Check pass reports missing project files without modifying settings
The `onboard` row SHALL run the read-only check pass of `onboard_repository` (`confirm=False`, `wait_for_checks=False`) and record missing dependencies such as `openspec/config.yaml` without sending any `PATCH /repos/{repo}`, ruleset write, or merge mutation.

#### Scenario: A default branch with no openspec/config.yaml
- **WHEN** `run_onboard_for_repo` runs against a fake repository whose default branch lacks `openspec/config.yaml` and which has immutable releases off and no ruleset `quality`
- **THEN** the result lists `openspec/config.yaml` as a missing dependency and sends zero `PATCH /repos/{repo}`, `immutable-releases`, ruleset, or merge writes.

### Requirement: Row 9 evaluates the latest run of each check
When the head of the template pull request holds multiple check runs for the same check, row 9 SHALL keep only the latest run of each check when it decides whether the checks ended, passed or failed.

#### Scenario: Newer success replaces an older cancelled run
- **WHEN** the head commit holds an older completed check run with conclusion `cancelled` and a newer completed run of the same check with conclusion `success`
- **THEN** row 9 treats the check as passed and lets row 11 continue

#### Scenario: Newer failure replaces an older passed run
- **WHEN** the head commit holds an older completed check run with conclusion `success` and a newer completed run of the same check with conclusion `failure`
- **THEN** row 9 fails and names the check as failed

### Requirement: The Service round sends no Qdrant request
The `onboard` row of the Service SHALL check rows 3, 4, 6 to 10, 12 and 16 (`ONBOARD_CHECK_ROWS`). It SHALL NOT check row 15 (RAG), because the Service holds no Qdrant key (#6518). The check pass, the write pass and the re-read of a round SHALL send no Qdrant request. `devops repos onboard` SHALL keep row 15 for a caller that holds the key.

#### Scenario: A round that needs the write pass
- **WHEN** the fake Qdrant client of the Qdrant seam is in place, and `run_onboard_for_repo` runs on a repository that needs the write pass
- **AND** the round runs the check pass, the write pass and the re-read
- **THEN** the round opens one draft template pull request, and the fake Qdrant client records no call

## REMOVED Requirements

### Requirement: Wait for and read template PR checks with gh
**Reason**: Row 9 records no check name for row 10. It polls the checks and starts no `--watch` child (#10921).
**Migration**: The requirement "Row 9 reads the checks until they end".

### Requirement: Unavailable security toggles report not available
**Reason**: The OpenTofu root holds the vulnerability alerts, so row 3 reads no toggle with an empty answer.
**Migration**: The requirement "A security toggle that the plan lacks is not available".

### Requirement: Row 10 reports required check entry differences
**Reason**: Row 10 writes no `main` ruleset, so it compares no rule of it. The plan of the root names each entry that differs.
**Migration**: The requirement "An OpenTofu root holds each setting that the provider can hold" of `github-settings-opentofu`.

## ADDED Requirements

### Requirement: Row 9 reads the checks until they end
Row 9 SHALL read all checks with `gh pr checks <number> --repo <repo> --json`, without `--required`. In a confirmed run it SHALL read them again while a check is pending, for at most `_CHECKS_WAIT_SECONDS`, and SHALL start no `--watch` child.

#### Scenario: A confirmed run waits and reads every check
- **WHEN** the first read of `gh pr checks --json` returns a pending check, a later one returns it as passed, and `--confirm` runs
- **THEN** each recorded `gh pr checks` call is the `--json` read, with no `--watch` and no `--required`, and row 9 reports the passed checks

#### Scenario: A non-required check fails
- **WHEN** `gh pr checks --json` reports `Trivy` with bucket `fail`
- **THEN** row 9 is `failed` naming `Trivy` and no `gh pr merge` call starts

#### Scenario: Pending or no checks leaves row 9 waiting
- **WHEN** each read of `gh pr checks --json` until the end of the wait returns bucket `pending`, or exits 1 with `no checks reported`
- **THEN** row 9 is `waiting` and no `gh pr merge` call starts

### Requirement: A security toggle that the plan lacks is not available
Row 3 SHALL treat HTTP `403` and `404` responses of `private_vulnerability_reporting` and `immutable_releases` as `not available on this plan` instead of `pending` drift.

#### Scenario: Private vulnerability reporting returns 404 while other settings match
- **WHEN** the fake GitHub returns `404` for `private-vulnerability-reporting` and matching states for the other row 3 settings on an onboarded repository
- **THEN** row 3 is `present` with reason `not available on this plan: private_vulnerability_reporting`, sends no `PUT` to `private-vulnerability-reporting`, and the drift count is 0
