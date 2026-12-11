## Tasks

- [x] 1.1 Verify `.copier-answers.yml` pins `>= v0.8.17` (`v0.12.0`) and update `hold-release` label description via `copier update`.
- [x] 1.2 Move `RELEASE_FILES` and `release_file_refusals` into `src/devops_cli/release/release_files.py`, move file-guard tests into `tests/release/test_release_files.py`, and delete `.github/workflows/release-merge.yml`, `merge_candidate.py`, its two test files, and unused `ReleaseMessages` fields.
- [x] 1.3 Write ADR 0067 superseding ADR 0050, update citations and ADR index/token comment, and update release documentation (`RELEASE_CYCLE.md`, `ARCHITECTURE.md`, `CONTEXT.md`, `SECURITY.md`, `docs/ROADMAP_WORKFLOW.md`, `docs/ROUTINE_TASKS.md`, `docs/SDLC.md`, `docs/roadmap/service-mentions-and-reviews.md`).
- [x] 1.4 Update `release-scheduled-merge` spec, archive change, and pass release, ADR, workflow contract, and docs checks.
