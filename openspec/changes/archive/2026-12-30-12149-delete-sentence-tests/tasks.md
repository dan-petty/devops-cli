# Tasks

## 1. Delete the listed tests

Kind: other. Reads: the list in the first comment of #12149. Changes: `tests/`.

- [x] 1.1 Delete each test that the list names for deletion, and each test file that has no test left
  - Verification: `$ ! git grep -nE "test_(sdlc_pages|no_removed_lane_names|pr_lifecycle_docs|gateway_rollup_runbook|roadmap_stage_docs_cleanup_rules|cluster_docs_other_requests|roadmap_coder_prompts_folders)" -- tests ":!tests/module_durations.json"`

## 2. Trim the listed tests

Kind: other. Reads: the list in the first comment of #12149. Changes: `tests/`.

- [x] 2.1 Remove the asserts that the list names, and keep the asserts that find a fault
  - Verification: `$ uv run pytest -n 2 tests/invariants/test_adr_superseded_citations.py tests/invariants/test_agents_md.py tests/docs/test_docs_job_result_bounds.py tests/docs/test_vue_pages.py`

## 3. Remove the unused helpers

Kind: other. Reads: the changed test files. Changes: `tests/`.

- [x] 3.1 Remove each helper, constant, fixture and import that only a deleted test used
  - Verification: `$ uv run ruff check tests`

## 4. Correct the specs

Kind: other. Reads: `openspec/specs/`, `openspec/config.yaml`. Changes: `openspec/`.

- [x] 4.1 Remove each requirement that demands only a deleted check, and keep the behavior of each other one
  - Verification: `$ uv run pre-commit run openspec-validate --all-files`

## 5. Run the checks

Kind: other. Reads: `tests/`, `docs/`, `openspec/`. Changes: none.

- [x] 5.1 Run the checks of the documents and of the test files
  - Verification: `$ uv run devops docs check && uv run ruff format --check tests`
