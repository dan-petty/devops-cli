# Tasks

## 1. Leave out an item whose split ended

Kind: behavior.

- [x] 1.1 Write failing tests in `tests/roadmap/split/test_roadmap_split.py`: closed parts with no change, with a new label, a new stop, a refine section, a new title, a ticked box, evidence and a changed criterion, 2 such items before a due item, a stop at the last record, a plan that no run can read, and a second split with `--item`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/split/test_roadmap_split.py`
- [x] 1.2 Report such an item as `parts_closed` with the ways on, and split it again only with `--item`, in `src/devops_cli/roadmap/split/split.py`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/split/test_roadmap_split.py`

## 2. Correct the documents

Kind: other.

- [x] 2.1 Say when an item is split again in `docs/roadmap/jobs.md` and in the help of `devops roadmap split` and `--item`, generate the command documents, and add the fact that is out of date to the `Status History` of ADR 0021
  - Verification: `$ uv run devops docs check`
