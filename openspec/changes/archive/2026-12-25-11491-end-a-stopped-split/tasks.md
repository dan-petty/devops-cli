# Tasks

## 1. End a stopped split

Kind: behavior.

- [x] 1.1 Write failing tests in `tests/roadmap/split/test_roadmap_split.py`: a stop before and after each write, a part that closes after the stop, a changed parent, a quoted marker, a marker and a plan of an outside account, the bound of the day, a failed link and a refused title
  - Verification: `$ uv run pytest -n 4 tests/roadmap/split/test_roadmap_split.py`
- [x] 1.2 Let the store fakes fail `add_sub_issue` and count a closed sub-issue on its parent, with a contract test
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stores/test_roadmap_store_contract.py`
- [x] 1.3 Record `split.plan`, put a marker into each part, and end a split that has a part in `src/devops_cli/roadmap/split/split.py`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/split/test_roadmap_split.py`

## 2. Correct the documents

Kind: other.

- [x] 2.1 Describe the resume in `docs/roadmap/jobs.md` and in the help of `devops roadmap split`, generate the command documents, and add the facts that are out of date to the `Status History` of ADR 0021
  - Verification: `$ uv run devops docs check`
