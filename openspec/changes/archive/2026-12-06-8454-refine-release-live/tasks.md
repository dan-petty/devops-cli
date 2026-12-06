# Tasks

## 1. Behavior

- [x] 1.1 Add failing release-wait tests in `tests/roadmap/refine/test_roadmap_refine_release_wait.py`
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/refine/test_roadmap_refine_release_wait.py`
- [x] 1.2 Implement live-release checks, caching, `RefineRecordKey.RELEASE_TAG`, and `NextStep.BLOCKED` wait handling in `store.py`, `constants.py`, and `refine.py`
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/refine/`

## 2. Documents

- [x] 2.1 Update `docs/roadmap/refine.md` and `roadmap-refine/waits` spec
  - Verification: `$ uv run devops docs check && uv run devops openspec validate --all --strict`
