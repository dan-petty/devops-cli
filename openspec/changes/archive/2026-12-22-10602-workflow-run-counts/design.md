# Design

## Decisions
- Use `default: ""` on the `counts` output parameter so early exits and skipped/failed pods do not fail on a missing `/tmp/counts.json`.
- Reuse `RunCounts.model_validate_json` in `run_record._end_fields` for both Jobs (termination message) and Workflows (`counts` output parameter).

## Rejected alternatives
- Parsing free-form Workflow logs: fragile and risks leaking prompt/tool text.
