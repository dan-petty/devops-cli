# Tasks

## 1. Pages of a long item (behavior)

- [x] 1.1 Add tests to `tests/roadmap/test_roadmap_task_github.py` that follow the calls of a cut answer for 5 forms of a long body: each part starts at its heading, the pages give the whole text, no page is over the limits, no page holds a piece of a secret, and an item that fits gives the same answer
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_roadmap_task_github.py`
- [x] 1.2 Add `start_line` to `read_issue` and `read_pull_request` in `src/devops_cli/roadmap/task_github.py`, and end a cut answer with the call of the next lines and of each part that it did not reach
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_roadmap_task_github.py`

## 2. Documents (docs)

- [x] 2.1 Say in `docs/roadmap/task.md` how the agent reads a long item
  - Verification: `$ uv run devops docs check`
