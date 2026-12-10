# Tasks

## 1. Run the review through the investigation

Kind: behavior. Reads: `src/devops_cli/roadmap/refine/refine_judge.py`, `src/devops_cli/roadmap/refine/refine_investigation.py`. Changes: those files, `src/devops_cli/config/constants.py`, `src/devops_cli/roadmap/page_fetch.py`, `src/devops_cli/lang/en/messages.py`, `tests/roadmap/refine/test_roadmap_refine_judge_limits.py`.

- [x] 1.1 Tests for the stop at the judge limit, the `tool_calls` of the result line with the toolset `judge`, and the spend labels fail first.
  - Verification: `$ uv run pytest tests/roadmap/refine/test_roadmap_refine_judge_limits.py -q`
- [x] 1.2 The judge runs through `investigate()` with its own limits; `investigate()` takes `request_type` and `stage`.
  - Verification: `$ uv run pytest tests/roadmap/refine -q -n 4`

## 2. Documents

- [x] 2.1 The docstring, the refine page and the review spec say how the review runs.
  - Verification: `$ uv run devops docs check`
