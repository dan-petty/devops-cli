# Proposal: #5500

## Why
`roadmap job result:` log lines do not report the pipeline version or the execution unit name, preventing LogQL queries from comparing job success across pipeline changes or pod units. Existing `attempt`, `class`, and `extensions` keys already hold distinct meanings and remain untouched (deferred to #6260, #7077, #7078, #7079).

## What Changes
- Define `PIPELINE_VERSION` constant in `src/devops_cli/roadmap/job_result.py` independent of `devops_cli.__version__`.
- Add optional `unit: str | None = None` to `log_job_result`, defaulting empty/omitted text values to `-`.
- Emit `pipeline=<PIPELINE_VERSION>` and `unit=<unit|->` on every `roadmap job result:` line before `version=<__version__>`.
- Update `docs/roadmap/job-success.md`, `openspec/specs/roadmap-service-logs/spec.md`, and `tests/roadmap/test_job_result.py` for the updated line format.

## Capabilities
- `roadmap-service-logs`: Emit `pipeline` and `unit` fields on every `roadmap job result:` line.

## Impact
- Loki LogQL queries and dashboards can slice attempt results by `pipeline` and `unit` cleanly without breaking existing `FailureClass` or `FIRST_PASS` metrics.

## Feasibility
- Confirmed against `src/devops_cli/roadmap/job_result.py`, `docs/roadmap/job-success.md`, `tests/roadmap/test_job_result.py`, and `tests/roadmap/test_roadmap_attempt_context.py`.

## Existing Tool Considered
- Alternatives check recorded `none`; extends existing `log_job_result` writer in `src/devops_cli/roadmap/job_result.py` (original full-set estimate: 100k-250k tokens, 0.5 day; scoped `pipeline` + `unit` subset fits in one PR).
