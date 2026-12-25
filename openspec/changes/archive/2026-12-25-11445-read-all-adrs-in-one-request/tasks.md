# Tasks

## 1. The ADRs come from one request

Kind: behavior. Changes: `src/devops_cli/roadmap/stores/github_store.py`, `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/roadmap/adr.py`, `src/devops_cli/roadmap/alternatives_eval.py`, `tests/support/fakes/roadmap_store.py` and the tests.

- [x] 1.1 Write `test_the_texts_of_a_directory_come_from_one_request`, `test_a_file_whose_text_the_answer_cuts_is_read_from_the_contents`, `test_a_binary_file_beside_the_adrs_is_not_read`, `test_the_texts_of_a_missing_directory_and_of_a_failed_read_raise` and `test_all_adrs_come_from_one_read`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stores/test_roadmap_github_store_files.py tests/roadmap/test_roadmap_adr.py` (each new test fails on the base)
- [x] 1.2 Add `repository_file_texts` to the store, and use it in `read_adrs`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stores tests/roadmap/test_roadmap_adr.py tests/roadmap/test_roadmap_alternatives.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap`

## 2. The dry run lists the one request

Kind: behavior. Changes: `src/devops_cli/roadmap/request_plan.py`, `src/devops_cli/lang/en/messages.py`, `tests/roadmap/test_roadmap_dry_runs.py`.

- [x] 2.1 Change `test_the_alternatives_dry_run_lists_the_reads_of_the_adrs_and_of_the_tools_in_use` to one request for the ADRs, and give the request plan the same arguments as the store.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_dry_runs.py`
