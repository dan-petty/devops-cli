# Proposal: #5170

## Why

`devops review` writes no job result line (#5170), so its sessions get no grade, and no measure says how many sessions end complete or what a session costs. `devops review stats` gives the precision of the findings and no session outcome.

## What Changes

- The job `code_review` joins `RoadmapJob` with the results `completed`, `partial` and `failed`. Only `completed` is a success. A first pass has no chunk retry and no fallback.
- `execute_review_workflow` writes one line for each session, with `files`, `findings` and the attempt counts. A pull request target sets `item`.
- The name is `code_review` and not `review`: `RoadmapJob.REVIEW` is the verdict step of #5969.
- `chunk_retries` and `fallbacks` are not produced: no review code retries a chunk or falls back to another model. The first-pass rule reads them when code writes them.
- A command, a result line and a grade report row are observable, so the change carries a spec delta.

## Capabilities

- New: `review-session-result-line`.

## Impact

`docs/roadmap/job-success.md` lists the job. The grade report lists it with no change to its code. The live proof of the issue (a session on an open bot pull request, with its result line) is an agent step after the release.

## Feasibility

Checked on the code of origin/main: `grep -rn code_review src docs tests` found no match. `RoadmapJob` has no `code_review`. `execute_review_workflow` writes no `log_job_result`. `grep -rniE "retry|retries|fallback" src/devops_cli/ai/review` finds only a regex fallback and a branch fallback, and no chunk retry or model fallback. The file units that fail are recorded as `errored_files` of the orchestrator, which the report prints as coverage gaps. This change fits one pull request.

## Existing Tool Considered

OpenTelemetry logs cover one structured line for each attempt and its export. The project already exports its result lines this way (#5169). The roadmap job schema (the job set, the intended results, the first-pass rules) is the project's own, so the change extends `log_job_result` and builds no second writer. Cost: about 200,000 tokens and 5 hours.
