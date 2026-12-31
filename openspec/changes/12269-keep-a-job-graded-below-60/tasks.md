# Tasks

## 1. Keep a job graded below 80 out of the efficiency rows

Kind: behavior. Reads: `src/devops_cli/roadmap/project_review/self_improvement.py`, `src/devops_cli/roadmap/job_grade.py`, `src/devops_cli/roadmap/job_grade_report.py`, `tests/roadmap/project_review/test_self_improvement_probe_errors.py`. Changes: `tests/roadmap/project_review/test_self_improvement_grade_rows.py`, `src/devops_cli/roadmap/project_review/self_improvement.py`.

- [ ] 1.1 Write the failing tests first in a new `tests/roadmap/project_review/test_self_improvement_grade_rows.py`. Follow the imports and the `ReviewWindow` of `tests/roadmap/project_review/test_self_improvement_probe_errors.py`. Build one `WorkflowGrade` stub for each job and grade, with a `GradeMeasure` whose `grade` is a `JobGrade`, and a `GradeReport` with those workflows. Patch `build_grade_report` on `devops_cli.roadmap.project_review.self_improvement` with `monkeypatch.setattr` to return the report, and pass a stub `query_loki` that returns one empty `PrometheusQueryResult` for each expression of `plan_grade_queries(GradeWindow.D7, ...)` (33 expressions on the base). Call `_collect_grade_rows` with `loki_url` set, `RepoRef("dan-petty/devops-cli")`, `repo` `dan-petty/devops-cli`, the window, `"604800s"`, a `Reads()` and the stub. Assert that the efficiency rows carry the jobs graded `80`, `90` and `100`, and carry no job graded `<60`, `60` or `too few`; also assert that the grade rows still hold every job. On the base the test of the grade `<60` fails, because the efficiency rows hold that job.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_self_improvement_grade_rows.py` (fails before 1.2, passes after)
- [ ] 1.2 Change the efficiency-row condition in `_collect_grade_rows` (`src/devops_cli/roadmap/project_review/self_improvement.py:557-559`) to `if cur.grade.value.isdigit() and int(cur.grade.value) >= _EFFICIENCY_MIN_GRADE:`. Remove the `cur.grade is not JobGrade.TOO_FEW` guard, because the `too few` text is no number. Then drop `JobGrade` from the import at `self_improvement.py:21` so the line reads `from devops_cli.roadmap.job_grade import GradeWindow`: that line is the only use of the name in the file, and the `F` rule family reports `F401` for it (`pyproject.toml:213-232`). Leave the grade rows, the failure modes, the page, the chart builder and `_EFFICIENCY_MIN_GRADE` unchanged.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_self_improvement_grade_rows.py`
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/project_review/self_improvement.py tests/roadmap/project_review/test_self_improvement_grade_rows.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/project_review/self_improvement.py`

## 2. Integration checks

Kind: other. Reads: `src/devops_cli/roadmap/project_review/self_improvement.py`. Changes: none.

- [ ] 2.1 Run the project review tests of the section and of the page.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_self_improvement_grade_rows.py tests/roadmap/project_review/test_self_improvement_probe_errors.py tests/roadmap/project_review/test_self_improvement_config_changes.py tests/roadmap/project_review/test_review_page.py`
- [ ] 2.2 Prove that the change folder is valid. This passes on the base too.
  - Verification (regression guard): `$ uv run devops openspec validate 12269-keep-a-job-graded-below-60 --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 12269-keep-a-job-graded-below-60` after every task is ticked and the checks pass.
- Pending an agent: after the next weekly project review is stored, run `uv run devops roadmap review rebuild <data_file>` on the saved data file of that review and post in one comment on #12269 the jobs of the section "Efficiency at job grade 80 or better"; the section should hold no job with a grade below 60.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
