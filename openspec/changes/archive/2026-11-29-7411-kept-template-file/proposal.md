# Proposal: #7411

## Why

`devops repos onboard` previously kept any template file whose default-branch content differed from the rendered template while still adding `.copier-answers.yml`. Because Copier treats kept files as template-managed at the recorded commit, later `copier update` runs from Renovate attempt a 3-way merge against stale content and fail with conflict markers.

## What Changes

- Update `template_row` and `_template_changes` in `src/devops_cli/github/onboard/template_pr.py` to write rendered baseline text for both missing files and differing existing files on `ci/repository-template`, returning `()` for kept file paths.
- Open the template pull request even when no files are missing if one or more files differ from the rendered baseline.
- Record `copier` in `NOT_IN_RUNNER` (`src/devops_cli/roadmap/runner_tools.py`), update tests in `tests/github/onboard/`, and add a Copier update integration test in `tests/github/test_onboard_copier_update.py`.
- Amend `docs/repos/onboard.md` and `openspec/specs/repos-onboard/spec.md` (including the OpenSpec files and Service onboard write pass requirements).

This change fits in one pull request.

## Capabilities

- `repos-onboard`: Template pull request row overwrites differing files with rendered baseline text and opens when any file differs.

## Impact

- `src/devops_cli/github/onboard/template_pr.py`, `src/devops_cli/roadmap/runner_tools.py`
- `docs/repos/onboard.md`
- `openspec/specs/repos-onboard/spec.md`
- `tests/github/onboard/test_onboard_rows.py`, `tests/github/onboard/test_onboard_openspec.py`, `tests/github/onboard/test_service_onboard.py`, `tests/github/test_onboard_copier_update.py`

## Feasibility

Verified against `src/devops_cli/github/onboard/template_pr.py`, `baseline.py` (#7309 answer derivation from `.github/labels.yml` is in place), and Copier 9.19.1 in the workspace.

## Existing Tool Considered

Uses Copier (`https://github.com/copier-org/copier`) already in use by onboarding; no separate exclusion mechanism exists in Copier for kept template files during 3-way update merges. No internal code is deleted.
