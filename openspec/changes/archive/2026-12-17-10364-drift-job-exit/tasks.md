# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests of `--exit-zero`
  - Verification: `$ uv run pytest tests/commands/test_repos_onboard.py -k exit_zero`
- [x] 1.2 Add the option and pass it in the CronJob manifest
  - Verification: `$ uv run pytest tests/commands/test_repos_onboard.py`

## 2. Documents

- [x] 2.1 Update `docs/repos/onboard.md`, `docs/CLUSTER.md` and the generated command docs
  - Verification: `$ uv run devops docs check`
