# Proposal: #12280

## Why

The weekly project review page can show a different set of subsystems in the chart `chart-si-config-limits` when the page is made again from the same data. `_si_config_limit_charts` in `src/devops_cli/roadmap/project_review/page.py:757-760` sorts the set union of subsystem prefixes by the number of checked settings alone, so subsystems with the same count keep the order of the set, which follows `PYTHONHASHSEED`, and the cut at 12 rows takes different ones. The review of #12276 found this.

## What Changes

- Sort the subsystem prefixes of chart `chart-si-config-limits` by the number of checked settings, and by the subsystem name when the counts are equal, in `src/devops_cli/roadmap/project_review/page.py`. The chart then holds the same labels and datasets for the same data in every process, and the 12-row cut takes the same subsystems.
- Add tests that prove the name order of tied subsystems and that two processes with a different `PYTHONHASHSEED` make the same chart.
- No other chart, no collector, no command, no option and no document changes. No document describes the row order of this chart: `grep -rn "Checked settings by subsystem" docs` returns no match.
- The chart output is what a reader of the page observes, so the change has a spec delta on the existing capability `roadmap-project-review-page`.
- Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-project-review-page`: the chart `chart-si-config-limits` orders subsystems with equal counts by name, and the same data gives the same chart across processes with a different hash seed.

## Impact

- Changed source: `src/devops_cli/roadmap/project_review/page.py`.
- Tests: `tests/roadmap/project_review/test_review_page.py`.
- No change to any collector, any other chart, any command, any document, any manifest or any dependency.
- No new egress: the new test runs Python subprocesses of the same module with `PYTHONHASHSEED` set and reaches no network.

## Feasibility

**Premise verdict:** holds

- The premise is confirmed in the source: `src/devops_cli/roadmap/project_review/page.py:757-760` sorts `set(prefix_default) | set(prefix_overridden)` with one key, `-(prefix_default[p] + prefix_overridden[p])`, and cuts `[:12]` (`:760`). The labels of the chart come straight from that list (`:771`).
- The premise is confirmed by a probe of the plan run. Each run called `_si_config_limit_charts` with rows of 12 subsystems of the same count in one subprocess with a different seed:

  ```text
  PYTHONHASHSEED=1 -> ['roadmap.other_d', 'roadmap.big', 'roadmap.review', 'roadmap.other_c', 'roadmap.fix_conflict', 'roadmap.other_a', 'roadmap.refine', 'roadmap.fix_checks', 'roadmap.intake']
  PYTHONHASHSEED=2 -> ['roadmap.other_d', 'roadmap.review', 'roadmap.intake', 'roadmap.big', 'roadmap.other_b', 'roadmap.alternatives', 'roadmap.finding_issues', 'roadmap.other_c', 'roadmap.fix_conflict']
  PYTHONHASHSEED=3 -> ['roadmap.alternatives', 'roadmap.fix_checks', 'roadmap.other_d', 'roadmap.big', 'roadmap.other_b', 'roadmap.intake', 'roadmap.finding_issues', 'roadmap.other_a', 'roadmap.review']
  ```

  The three lists differ, so the fault is real and a test can make it fail on the base.
- The table of the issue for week 2026-W50 is issue data. This plan does not re-read the week 2026-W50 facts; it does not need them, because the fault is in the sort of the chart builder.
- One pull request; no dependency.

## Existing Tool Considered

The alternatives check in the issue body records verdict `none` with no tool. Python's standard library `sorted`, which the code already uses at `src/devops_cli/roadmap/project_review/page.py:757`, covers the need when the name is the second key of the tuple. No library or tool covers a tie-break of an internal chart sort. This change builds nothing new: it adds one tuple element to the existing `key`. Cost: about 2,000 tokens to build, 1,000 tokens to keep and fix, and 15 minutes elapsed. Internal code deleted: none.
