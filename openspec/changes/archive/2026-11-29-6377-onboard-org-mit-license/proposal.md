# Change: Create organization repositories and set MIT license in devops repos onboard

## Why

`devops repos onboard --create` currently refuses repository creation when the repository owner differs from the session login (`POST /user/repos` only) and omits `license_template: "mit"` from new repositories. Projects created under an organization or needing an MIT license therefore miss both during onboarding.

## What Changes

- **Organization repository endpoint**: Allow `POST /orgs/{org}/repos` via a new `create-org-repository` route in `ROUTES`, and route `create_row` to `POST /orgs/{org}/repos` when `repo.owner` differs case-insensitively from `session.login`.
- **MIT license on create only**: Include `"license_template": "mit"` in the `POST` create payload for both user and organization repositories, without sending `license_template` in `PATCH /repos/{repo}`.
- **Docs and route-ownership invariant**: Update `route-ownership` test to allow `/orgs/{org}/repos` while continuing to forbid organization settings routes belonging to OpenTofu, update `HELP.repos.onboard_create`, and update `openspec/specs/repos-onboard/spec.md`.

## Impact

- Affected specs: `repos-onboard`
- Affected code: `src/devops_cli/github/onboard/routes.py`, `src/devops_cli/github/onboard/settings_rows.py`, `src/devops_cli/github/onboard/run.py`, `src/devops_cli/lang/en/help.py`
- Affected tests: `tests/github/onboard/test_onboard_rows.py`, `tests/github/onboard/test_onboard_routes.py`, `tests/support/github_repository.py`
- Affected docs: `docs/commands/repos.md`
