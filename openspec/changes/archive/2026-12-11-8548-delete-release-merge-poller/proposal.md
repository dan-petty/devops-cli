## Why

Two paths armed auto-merge on the release pull request: `.github/workflows/release.yml` (push-triggered reusable workflow from `dan-petty/github-workflows`) and `.github/workflows/release-merge.yml` (scheduled poller running `devops_cli.release.merge_candidate`). Because `release.yml` arms auto-merge on every push first and already enforces `hold-release` (since `dan-petty/github-workflows` `v0.8.17`; `.copier-answers.yml` pins `v0.12.0`), the scheduled poller guarded nothing while maintaining duplicate code. Also closes `#8343` because both items update the same sections of `RELEASE_CYCLE.md`.

## What Changes

- Update `hold-release` label description via `copier update --vcs-ref=:current:` in `.copier-answers.yml` and `.github/labels.yml`.
- Move `RELEASE_FILES`, `release_file_refusals`, and their helpers from `src/devops_cli/release/merge_candidate.py` into `src/devops_cli/release/release_files.py`, and move the file-guard unit tests into `tests/release/test_release_files.py`.
- Delete `.github/workflows/release-merge.yml`, `src/devops_cli/release/merge_candidate.py`, `tests/release/test_release_merge_guards.py`, `tests/release/test_release_merge_pick.py`, and unused `ReleaseMessages` fields in `src/devops_cli/lang/en/messages.py`.
- Add ADR 0067 superseding ADR 0050, update ADR 0050 status and citations (`.github/workflows/publish.yml`, `src/devops_cli/roadmap/owner_steps.py`, `RELEASE_CYCLE.md`), regenerate `docs/adr/README.md`, and update `RELEASE_CYCLE.md`, `ARCHITECTURE.md`, `CONTEXT.md`, `SECURITY.md`, `docs/ROADMAP_WORKFLOW.md`, `docs/ROUTINE_TASKS.md`, `docs/SDLC.md`, and `docs/roadmap/service-mentions-and-reviews.md`.

## Capabilities

### Modified Capabilities

- `release-scheduled-merge`: Remove the deleted `release-merge.yml` and `merge_candidate` requirements; update `hold-release` and `RELEASE_FILES` requirements to reflect the single shared `release.yml` auto-merge path and `devops_cli.release.release_files`.

## Impact

- `.copier-answers.yml`, `.github/labels.yml`, `.github/workflows/publish.yml`, `.github/workflows/release-merge.yml` (deleted)
- `src/devops_cli/release/release_files.py`, `src/devops_cli/release/merge_candidate.py` (deleted), `src/devops_cli/lang/en/messages.py`, `src/devops_cli/roadmap/owner_steps.py`, `src/devops_cli/config/constants.py`
- `tests/release/test_release_files.py`, `tests/release/test_release_merge_guards.py` (deleted), `tests/release/test_release_merge_pick.py` (deleted)
- `docs/adr/0067-release-please-arms-auto-merge-without-a-poller.md`, `docs/adr/0050-release-please-drafts-and-auto-merges-releases.md`, `docs/adr/README.md`, `RELEASE_CYCLE.md`, `ARCHITECTURE.md`, `CONTEXT.md`, `SECURITY.md`, `docs/ROADMAP_WORKFLOW.md`, `docs/ROUTINE_TASKS.md`, `docs/SDLC.md`, `docs/roadmap/service-mentions-and-reviews.md`

## Premise Check

Verified locally on `origin/main` before edits:
- `.copier-answers.yml` pins `_commit: v0.12.0` (`>= v0.8.17`), so the shared `release.yml` workflow natively honors `hold-release`.
- `copier update --vcs-ref=:current: --skip-answered --defaults --data-file ...` cleanly updated `.copier-answers.yml` and `.github/labels.yml`.

## Existing Tool Considered

Uses the pinned `dan-petty/github-workflows` reusable release workflow (`release-please-action`) and GitHub auto-merge. Removes the custom scheduled poller instead of maintaining duplicate release logic (AGENTS.md rule 3).
