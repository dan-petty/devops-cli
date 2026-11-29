# Proposal: #5171 Each Jev Decision Writes a Job Result Line

## Why
TypeSafe Jev answers workflow decision points and `ask-jev`, failing open on timeouts, provider errors, or unparseable replies. Without a `roadmap job result:` line for each Jev request, the shared Loki grade report (`devops roadmap eval grades`) cannot compute a grade or infrastructure-cut ratio for `jev`.

## What Changes
- Add `RoadmapJob.JEV = "jev"` to `src/devops_cli/roadmap/job_result.py`, with `decided` in `SUCCESS_RESULTS` and `CountLimit("retries", 0)` in `FIRST_PASS` and `FIRST_PASS_LIMITS`.
- Add `JevResult` (`decided`, `failed_open`) and emit one `jev` result line per Jev request in `ResolverChain._resolve` / `_aresolve` (`src/devops_cli/roadmap/decision_point.py`) and `ask_jev` (`src/devops_cli/ai/jev_ask.py`) using `FailureClass` (`timeout`, `provider`, `parser`, `ci_infra`) from `src/devops_cli/roadmap/failure.py`.
- Document `jev` in `docs/roadmap/job-success.md` and add unit tests covering decision-point success/failures, `ask-jev`, secret/text exclusion, and grade-report rows.

## Capabilities
### New Capabilities
- `jev-job-result-line`: Emit structured `roadmap job result:` entries for `jev` requests and score them in the job grade report.

## Impact
- Adds `jev` row to `RoadmapJob`, grade reports, and log output. Existing fail-open and CLI exception behavior remains unchanged.

## Feasibility
- Confirmed `log_job_result`, `FIRST_PASS_LIMITS`, `ResolverChain`, `ask_jev`, and `build_grade_report` already handle `repo=none`, `item=none`, and dynamic `RoadmapJob` ordering.

## Existing Tool Considered
- None; extends existing `log_job_result` writer read by Loki and `devops roadmap eval grades`.
