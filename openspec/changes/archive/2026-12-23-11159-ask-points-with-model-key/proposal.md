# Proposal: shadow decision points collect no data (#11159)

## Why

Two decision points of the alternatives check collect no answers in the cluster. The code asked both in the `publish` phase. That container holds the GitHub write token and no model key (ADR 0061), so each request gets HTTP 401 and gives the fallback. Also, the logger of the decision records is not in `_LINE_LOGGERS`, so no record of a Job pod reaches Loki.

## What Changes

- The `agent` phase asks `alternatives.adr_conflict_asked`. The `publish` phase confirms and records the conflict as before, and asks nothing.
- The `agent` phase of a `--job-item` run writes its job lines to stderr as JSON.
- `job_lines_to_stderr` writes the decision records and the outcome records.
- `brain.reference_relevance` stays `off` by default, and the documents say so with the reason. ADR 0071 item 7 gives the mode `shadow`, which waits for a phase with the model key. #10673 fits this point from the logged links.

## Capabilities

### Modified Capabilities

- `adr-conflict-decision-point`: the `agent` phase asks the point.
- `log-records`: a Job pod writes the decision records and the outcome records.
- `roadmap-alternatives/search`: the reference relevance point is `off` by default.

## Impact

- `src/devops_cli/roadmap/alternatives.py`, `alternatives_phases.py`, `job_result.py`, `src/devops_cli/commands/roadmap_jobs.py`, the setting text and the documents.
- No manifest, no key, no container and no dependency changes.
- The outcome-fit job gets the records of the 3 soft caps from the Job pods.

## Feasibility

- The inputs of the ADR conflict question (title, body, ADRs and the reply) are in the `agent` phase already.
- The inputs of the reference question are not. The step needs the reply of the model, and then the GitHub code search and file reads, so it can run only after `agent` and only with a GitHub token.

## Existing Tool Considered

None applies. The change moves one call and adds one logger name. It uses the resolver chain (ADR 0044) and the Python `logging` module.
