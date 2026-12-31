# Design

## Context

See `proposal.md` - Why. `_collect_grade_rows` (`src/devops_cli/roadmap/project_review/self_improvement.py:513-579`) builds the grade rows, the efficiency rows and the failure modes of the self-improvement section from one grade report. The page renders the efficiency rows as the table "Efficiency at job grade 80 or better" and as the bar charts of `_si_efficiency_charts` (`src/devops_cli/roadmap/project_review/page.py:943-947`). The grade of a job is a `JobGrade` text: `100`, `90`, `80`, `70`, `60`, `<60` or `too few` (`src/devops_cli/roadmap/job_grade.py:26-35`). `_EFFICIENCY_MIN_GRADE` is 80 (`self_improvement.py:92`).

## Goals / Non-Goals

**Goals:**

- Keep a job whose grade is a number below 80, such as `<60` or `60`, out of the efficiency rows.
- Keep a job graded `too few` out of the efficiency rows with no grade check of its own.
- Keep the grade rows and the failure modes unchanged.

**Non-Goals:**

- Change the grade report, the labels of a grade or `_EFFICIENCY_MIN_GRADE`.
- Change the page template, the chart builder or the caption of a chart.
- Change the efficiency table of `devops roadmap grade-check`, which tests membership in `_EIGHTY_OR_BETTER` (`src/devops_cli/roadmap/steps/grade_check.py:431`) and does not have this fault.

## Decisions

### D1: Accept only a numeric grade of at least 80

Replace the efficiency-row condition at `self_improvement.py:557-559` with `cur.grade.value.isdigit() and int(cur.grade.value) >= _EFFICIENCY_MIN_GRADE`. The `cur.grade is not JobGrade.TOO_FEW` guard goes with it, because `"too few".isdigit()` is false. That guard is the only use of `JobGrade` in the file (`self_improvement.py:21,557`), so the import at `self_improvement.py:21` drops the name and keeps `GradeWindow`; otherwise the `F` rule family reports `F401` (`pyproject.toml:213-232`). A probe of the base tree with a stub grade report and a stub Loki reply shows the current condition keeps the jobs graded `<60`, `80`, `90` and `100`, and drops `too few` and `60`. The new condition keeps only `80`, `90` and `100`.

The grade rows table keeps every workflow (`self_improvement.py:540-556`), so the person still sees the grade of a job below 60 in that table. Only the efficiency table and its charts change.

### D2: Filter at row collection, not in the page

The efficiency rows go to the table and to the charts from one list (`page.py:943-947`). `_si_efficiency_charts` filters a row only on a positive number of tokens or seconds (`page.py:654-660`), and it holds no grade. A filter in the page would need the grade in each row and would run on rebuilds of old data as well. The change keeps the row list as the one place that decides which jobs have an efficiency row, as the issue asks.

Existing stored review data of a past week keeps its efficiency rows until a rebuild collects them again. The change adds no migration of stored data.

## Rejected alternatives

- **Keep the `too few` guard and add `cur.grade.value != JobGrade.COIN_FLIP`.** That allows a non-numeric grade other than the two known ones. `JobGrade` is a text enum (`src/devops_cli/roadmap/job_grade.py:26-35`), and the guard would fail again for the next label that is no number. The `isdigit()` test decides a number and a non-number in one place.
- **Filter the rows in `_si_efficiency_charts` and in the table call.** The table reads `si.efficiency_rows` directly (`page.py:943-947`), and the rows hold no grade, so the page would need the grade added to each row and would drop the check from the place that knows the grade.
- **Change the caption "(grade >= 80)" to name another grade.** The caption is correct; the row of a job graded `<60` breaks the rule. A caption change hides the fault and keeps a job below 60 in the chart.

## Risks / Trade-offs

- The efficiency rows of an old stored review keep a job below 60 until the review runs again. The review rebuild command renders the stored data, so a reader who rebuilds an old week sees the old rows. No migration is in scope.
- No new read, setting or dependency. The change adds no network call and no cost in the budget of 60 queries.

## Open Questions

None.
