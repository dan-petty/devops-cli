# Tasks

## 1. Remove the stale active change folder

- [x] 1.1 Delete `openspec/changes/2162-mutation-runs-decide-which-of-the/` with `git rm -r`.
  - Verification: `$ test ! -e openspec/changes/2162-mutation-runs-decide-which-of-the`
- [x] 1.2 Validate the OpenSpec change folders, archived changes, and documentation checks.
  - Verification: `$ openspec validate --all --strict && uv run devops docs check`
