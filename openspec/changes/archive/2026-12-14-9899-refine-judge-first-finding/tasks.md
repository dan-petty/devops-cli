## 1. Test and Implementation

- [x] 1.1 Add failing unit tests asserting `refine_judge` refusal lines carry `finding=<first open finding type>` and approved lines omit `finding`.
- [x] 1.2 Add optional `finding: str | None = None` to `log_judge_result` and pass `findings[0].type.value if findings else None` from `judge`.
- [x] 1.3 Update `JobResultContract` for `REFINE_JUDGE` and regenerate `docs/roadmap/job-success.md`.
- [x] 1.4 Verify unit tests, ruff, mypy, docs checks, and OpenSpec validation pass.
