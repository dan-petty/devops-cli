# Tasks

## 1. Wait after a refused key

- [x] 1.1 Add a test that holds a P2 item for 1 hour after a refused key and after a spent key. It fails on `origin/main`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_failure_class.py -k refused_key`
- [x] 1.2 Send the failure of a refused key through `RefineWriter.settle` in `refine.py` and `refine_phases.py`, and delete `refuse_key` and `finish_item`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/refine`
- [x] 1.3 Name the case in `docs/roadmap/refine.md`.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release, at the next refine result line with `class=spend_limit` or a refused key, read the time of the next refine unit of that item. Post on #12463 that it is 1 hour or later for a P2 or P3 item. That comment holds the line `<!-- devops-roadmap-agent-result -->`.
