# Design

## Decisions

1. **Separate linked evaluation log line (`roadmap job evaluation:`)**: Emits `job`, `repo`, `item`, and `attempt` plus `outcome`, run facts, and bounded sanitized names (`[A-Za-z0-9_.-]{1,64}`, else `other`), leaving the fixed `roadmap job result:` format untouched.
2. **Direct `ai.decision_model` structured response**: Calls the configured decision model with closed per-question choice schemas and short run-fact digests without registering an ADR 0044 gating decision point or altering workflow control flow.
3. **Observer-only isolation**: Catches all evaluation and model errors after end writes complete, emitting `outcome=unavailable` and never changing job exit codes, records, issues, or branches.
4. **Per-job settings with strict validator**: `roadmap.<job>.evaluate` defaults to `off` (`off | failures | sample | all`), `roadmap.<job>.evaluate_sample` defaults to `0.1`, and `sample` uses a stable SHA-256 hash of `(job, repo, item, attempt)`.
5. **Integrated `eval grades` cause shares**: Adds a `GradeQueryKind.EVALUATION_CAUSES` (`causes`) LogQL instant metric query to `job_grade_report.py` and prints cause shares only for jobs with 5 or more evaluated attempts.

## Rejected alternatives

- **Inline fields on `roadmap job result:`**: Rejected because variable per-job answers break fixed result-line parsing and `count_over_time` queries.
- **ADR 0044 gating decision points**: Rejected because gating points return fixed continue/review/flag bands rather than per-option probability maps over cause rubrics.
- **Global evaluation toggle**: Rejected because jobs differ in trace shape and model cost; each job keeps its own `evaluate` and `evaluate_sample` settings.
