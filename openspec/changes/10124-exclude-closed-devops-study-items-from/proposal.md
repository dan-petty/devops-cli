# Proposal: #10124

## Why

`_collect_owner_decisions` in `src/devops_cli/roadmap/project_review/self_improvement.py:272-290` adds every `devops-study` record returned by `study_lines(snapshot)` (`src/devops_cli/roadmap/project_review/readers.py:389-398`) to `Open owner decisions` without checking `issue.state == "open"` (#10124). `ListingSnapshot` retains closed issues, so closed and merged items with a `devops-study` comment stay in section `Open owner decisions` of the project review. Issue `#5219` specifies `devops-study` lines of open items only for section N.8, matching `_collect_open_issue_decisions` (`self_improvement.py:242-269`).

## What Changes

- Extract `_collect_open_study_decisions(snapshot)` in `src/devops_cli/roadmap/project_review/self_improvement.py` to filter `study_lines(snapshot)` to open non-pull-request issues (`issue.state == "open"`) and call it from `_collect_owner_decisions`.
- Keep `study_lines(snapshot)` in `src/devops_cli/roadmap/project_review/readers.py` unchanged so it still returns study lines for every issue in `snapshot` per `openspec/specs/roadmap-study-lines/spec.md:23-28`.
- Add a regression test in `tests/roadmap/project_review/test_review_budget.py` proving that `evaluate_self_improvement` includes `devops-study` rows for open issues and omits closed issues and pull requests.
- This change alters observable project-review `owner_decisions` output, so it carries a spec delta for `roadmap-self-improvement`.
- The change touches one source module, one test module, and one spec capability, and fits in one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-self-improvement`: Add a requirement that `owner_decisions` includes `devops-study` rows only for open issues in the listing snapshot.

## Impact

- `src/devops_cli/roadmap/project_review/self_improvement.py`: filter `devops-study` rows in `_collect_owner_decisions` to open issues via `_collect_open_study_decisions`.
- `tests/roadmap/project_review/test_review_budget.py`: add offline regression test for open vs closed `devops-study` items.
- No CLI command, configuration setting, dependency, manifest, or workflow changes.

## Feasibility

Confirmed in this checkout at `427cf450a` on 2026-12-15 with zero network calls:

- `src/devops_cli/roadmap/project_review/self_improvement.py:242-290` checks `issue.state == "open"` in `_collect_open_issue_decisions` (`:247`, `:259`) but iterates over all items returned by `study_lines(snapshot)` (`:280-289`).
- `src/devops_cli/roadmap/project_review/readers.py:389-398` skips pull requests (`if issue.pull_request: continue`) and parses all remaining issues in `snapshot.issues` without checking `issue.state`.
- `uv run pytest -n 4 tests/roadmap/project_review/test_review_budget.py` runs offline against recorded `ListingSnapshot` objects and fake Prometheus/Loki doubles.

## Existing Tool Considered

No external open tool covers filtering an internal `ListingSnapshot` consumer in `self_improvement.py`. The change reuses the existing `study_lines` reader (`readers.py:389-398`) and `markdown-it-py` parser (`signal_link.py:76`). Cost to implement and test the filter in existing code: under 0.05 M tokens and 15 minutes elapsed. No internal code is deleted because `study_lines` remains required by `openspec/specs/roadmap-study-lines/spec.md`.
