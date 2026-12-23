# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/roadmap/test_roadmap_task_publish.py` and `tests/roadmap/test_roadmap_repair.py`
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_roadmap_task_publish.py -k stale_brain_copy`
- [x] 1.2 Pass `fresh=True` in `task_publish.py` and `repair.py`
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_roadmap_task_publish.py tests/roadmap/test_roadmap_repair.py`
