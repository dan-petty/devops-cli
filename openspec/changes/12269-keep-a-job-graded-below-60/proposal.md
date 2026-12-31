# Proposal: #12269

## Why

The weekly project review shows a job with a grade below 60 in the section "Efficiency at job grade 80 or better". On the page of 2026-W50 the chart "Tokens per successful job" shows `refine_judge` (58.2 % success) with the caption "(grade >= 80)". The filter in `_collect_grade_rows` (`src/devops_cli/roadmap/project_review/self_improvement.py:557-559`) accepts every grade whose text is not a number, and the grade `<60` is not a number: `"<60".isdigit()` is false, so `not cur.grade.value.isdigit()` is true (#12269). The review of #12268 (an open pull request that changes the quality line of the same week) found this.

## What Changes

- In `_collect_grade_rows`, an efficiency row SHALL hold a job only when its grade is a number of `_EFFICIENCY_MIN_GRADE` (80) or more. The condition becomes `cur.grade.value.isdigit() and int(cur.grade.value) >= _EFFICIENCY_MIN_GRADE`.
- The grade `too few` then meets no condition of its own, so its separate `cur.grade is not JobGrade.TOO_FEW` check goes. Its text is no number, so the filter excludes it. That check is the only use of `JobGrade` in the module, so the import drops the name and keeps `GradeWindow`.
- The grade rows table and the failure-mode rows keep every workflow as today. No other output changes.
- Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-self-improvement`: the efficiency rows of the project review include a job only when its grade is a number of 80 or more.

## Impact

- Changed source: `src/devops_cli/roadmap/project_review/self_improvement.py` (`_collect_grade_rows` and its `JobGrade` import).
- Tests: a new `tests/roadmap/project_review/test_self_improvement_grade_rows.py`.
- No change to the grade report, the grade rows table, the failure modes, the page template, the chart builder (`_si_efficiency_charts` in `src/devops_cli/roadmap/project_review/page.py`) or the grade check step.
- No new dependency, setting, token or network access.

## Feasibility

**Premise verdict:** holds

- Source read: `src/devops_cli/roadmap/project_review/self_improvement.py:557-559` holds `cur.grade is not JobGrade.TOO_FEW and (not cur.grade.value.isdigit() or int(cur.grade.value) >= _EFFICIENCY_MIN_GRADE)`. `JobGrade.COIN_FLIP` is `<60` and `JobGrade.TOO_FEW` is `too few` (`src/devops_cli/roadmap/job_grade.py:34-35`), so both texts fail `isdigit()`.
- Probe of the base tree: a stub grade report with the grades `<60`, `too few`, `80`, `90`, `100`, `60` and a stub Loki reply for the 33 planned queries gives the efficiency jobs `<60`, `80`, `90`, `100`. The job graded `<60` has a row on the base, which is the fault that the issue names.
- The stored page and chart of 2026-W50 in the issue body are issue data; this checkout holds no cluster or Loki read. The premise comes from the source line and the probe above.
- One pull request. #12265 (open) changes the state and the text of the quality line and not this filter, so the two changes touch different code.

## Existing Tool Considered

The alternatives check of 2026-12-31 in the issue gives verdict `none` and no tool. Its one search found a Python list-filtering page, not a library. No open tool covers a filter of one internal function. This change corrects one existing condition. Cost: about 2,000 tokens to build, 1,000 tokens to keep and fix, and 15 minutes elapsed. Internal code deleted: the `cur.grade is not JobGrade.TOO_FEW` branch of the condition in `_collect_grade_rows`.
