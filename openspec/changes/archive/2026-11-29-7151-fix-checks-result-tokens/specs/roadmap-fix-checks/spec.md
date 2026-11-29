# Delta for roadmap-fix-checks

## ADDED Requirements

### Requirement: Fix-checks result line carries repair tokens
The agent phase SHALL record `tokens` in `AgentOutcome.counts` when `model` returns a token count, `FixChecksReport.to_json` SHALL include `tokens` when set and omit it when `None`, and `fix_checks_row._report` SHALL log `tokens=<n>` on the `roadmap job result:` line when present so `devops roadmap eval grades` reports efficiency for `fix_checks`.

#### Scenario: Model repair logs tokens through phases, report, and grades
- **WHEN** a model repair ends with 123 tokens across `agent_phase`, `publish_phase`, and `fix_checks_row._report`
- **THEN** `FixChecksReport.to_json()` contains `"tokens": 123`, `log_job_result` logs `tokens=123` (and omits `tokens=` when `tokens` is `None`), and `grade_report` reports non-null `efficiency.tokens_p50` for `fix_checks`
