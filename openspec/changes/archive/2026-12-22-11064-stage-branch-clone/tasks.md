# Tasks

## 1. Behavior

- [x] 1.1 Migrate `stage_phases.push_plan` from `write_patch`/`publish_patch` to branch commit + `publish_branch`
  - Verification: `pytest -n 0 tests/roadmap/stage/ -q`
- [x] 1.2 Migrate `stage_job_phases._Publish.push` onto `publish_branch` and diff against `refs/remotes/origin/<default>`
  - Verification: `pytest -n 0 tests/roadmap/stage/ -q`

## 2. Checks

- [x] 2.1 Run `ruff`, `mypy`, and archive OpenSpec change
  - Verification: `ruff check`, `mypy`, and `devops openspec archive 11064-stage-branch-clone --yes` succeed
