# Tasks

## 1. Tests that fail when the behavior breaks

- [x] 1.1 Seed an orphan key and drop `or True` in the test of the brain task metrics
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_brain_daily.py`
- [x] 1.2 Compare the exit code and the output of the pipeline errors
  - Verification: `$ uv run pytest -n 4 tests/commands/test_load_and_pipeline.py`
- [x] 1.3 Compare the request plan of the two Cosign dry runs
  - Verification: `$ uv run pytest -n 4 tests/commands/test_docker_cosign.py`
- [x] 1.4 Compare the node of the TypeScript file
  - Verification: `$ uv run pytest -n 4 tests/ai/test_repomap.py`
- [x] 1.5 Look for the section headings of the configuration document
  - Verification: `$ uv run pytest -n 4 tests/docs/test_docs.py`

## 2. Lint rules

- [x] 2.1 Write the good and the bad examples of the ast-grep rule and see the bad ones fail
  - Verification: `$ uv run ast-grep test --skip-snapshot-tests`
- [x] 2.2 Refuse a bound name that the test does not read, and scan all files
  - Verification: `$ uv run ast-grep scan --error=unused-suppression --error=no-suppress-all`
- [x] 2.3 Select `SIM222` and check all files
  - Verification: `$ uv run ruff check --config pyproject.toml .`

## 3. Documents

- [x] 3.1 Describe the two rules in `docs/TESTING.md` and name `SIM222` in the knowledge base page of Ruff
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
