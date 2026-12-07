# Tasks

## 1. The tracker rule (behavior)

- [x] 1.1 Write the failing tests: `is_stalled` is false for a tracker with the label `type/epic` and for one with an open sub-issue, with and without a refine wait, and true for a parent with only closed sub-issues; the stalled gauge of an old tracker is 0.
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_phase.py tests/github/test_github_metrics.py -q`
- [x] 1.2 Return false from `is_stalled` for a tracker.
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_phase.py tests/github/test_github_metrics.py -q`

## 2. The documents (documents)

- [x] 2.1 Say in the description of `devops_cli_roadmap_stalled_items` that a tracker is never stalled, and regenerate `docs/TELEMETRY.md`.
  - Verification: `$ uv run devops docs check`
- [x] 2.2 Validate the change artifacts.
  - Verification: `$ uv run devops openspec validate 6478-no-tracker-stalled --strict`
