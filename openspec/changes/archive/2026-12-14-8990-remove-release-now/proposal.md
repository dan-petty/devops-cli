# Remove the dead release-now urgent-fix rule

## Why

The living spec `release-urgent-merge` still requires the `release-now` label and an urgent-fix rule in `RELEASE_CYCLE.md`, but no workflow reads those labels because the shared release workflow turns on GitHub auto-merge for each release pull request (#8990).

## What Changes

- Remove `release-now` from `.copier-answers.yml` and `.github/labels.yml` through `copier update`, while keeping `hold-release` and `scope/security`.
- Remove the requirement `The urgent-fix rule is declared and documented` from `openspec/specs/release-urgent-merge/spec.md`.
- Remove `release-now|` from the `releases` owner-only pattern in `src/devops_cli/roadmap/owner_steps.py`.
- Update `REL-2` in `docs/guidelines/production-readiness.md` to name GitHub auto-merge turned on by the release workflow.
- Add a `Fact out of date` line to the Status History of ADR 0038 without editing its body.

## Existing Tool Considered

Copier renders `.github/labels.yml` from `.copier-answers.yml`, OpenSpec removes the dead requirement via a REMOVED delta, and `devops gh api` deletes the live label after merge. This change removes dead text and builds no new code.

## Impact

- `.copier-answers.yml`, `.github/labels.yml`
- `openspec/specs/release-urgent-merge/spec.md`
- `src/devops_cli/roadmap/owner_steps.py`
- `docs/guidelines/production-readiness.md`
- `docs/adr/0038-owner-decisions-on-what-agents-may-do.md`
