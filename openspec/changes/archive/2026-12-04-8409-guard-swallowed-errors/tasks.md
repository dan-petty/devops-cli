# Tasks

## 1. Ruff configuration

- [x] 1.1 Select `BLE001`, `S110`, `S112`, `LOG`, `G004`, `PLE1205` and `PLE1206` in `[tool.ruff.lint]` of `pyproject.toml`, list each file with a hit in `[tool.ruff.lint.per-file-ignores]`, and remove the comment that names #423
  - Verification: `$ uv run pre-commit run ruff-check --all-files`
- [x] 1.2 Delete `tests/fixtures/swallowed_failures_ceilings.json`
  - Verification: `$ ! git grep -n swallowed_failures_ceilings -- src tests pyproject.toml`
- [x] 1.3 Say in the comment of `.bandit` that Ruff's `S110` and `S112` hold the rule of B110 and B112
  - Verification: `$ uv run pre-commit run bandit-src --all-files --hook-stage manual`

## 2. Documents

- [x] 2.1 Name the new rules in `CONTRIBUTING.md`, `docs/SDLC.md` and `docs/TESTING.md`, and remove `test_swallowed_failures_check.py` from the list of invariant tests
  - Verification: `$ uv run pre-commit run rumdl-check --files CONTRIBUTING.md docs/SDLC.md docs/TESTING.md`
- [x] 2.2 Add the requirements of the Ruff rules to the capability `check-definitions`
  - Verification: `$ uv run pre-commit run openspec-validate --all-files`
