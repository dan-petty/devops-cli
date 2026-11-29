# Design: #5905

## Decisions
- Add `proposal_body_hash` and `log_judge_result` in `refine_judge.py`; include a SHA-256 `body_hash` name field on each `refine_judge` result line from `judge_body` + serialized proposal so changes in either the issue body or the proposal produce a new hash.
- Add `src/devops_cli/roadmap/judge_verdict.py` to parse `refine_judge` log lines from Loki `/loki/api/v1/query_range`, fetch `status/planned` and `status/new` issue timeline events through `GraphQLReads`, resolve outcomes deterministically (`resolve_judge_outcomes`), and summarize counts (`summarize_judge_verdicts`).
- Query Loki log lines and GraphQL timelines from `grade_report` only when `COUNTS` shows `refine_judge` attempts in the window, keeping existing 15-query metric plans unchanged when `refine_judge` did not run.
- Add optional `ratio_attempts` to `measure_grade` in `job_grade.py` so open verdicts leave the success ratio denominator while still counting toward `MIN_ATTEMPTS`.
- Store `JudgeVerdictSummary` on `WorkflowGrade.judge_verdicts` and render `approved=N, refused=M` in `render_grade_report`.
