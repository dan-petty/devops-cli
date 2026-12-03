# Design

## Decisions

- **One writer.** The session calls `log_job_result` from `execute_review_workflow` through the context manager `_logged_session`, which also opens the attempt context, so the session tallies its model calls, tokens, cost and GitHub requests.
- **Result from the report and the files.** The block that returns the report is `completed`. A session whose orchestrator holds an errored file is `partial`. A block that raises is `failed` and the error goes on.
- **Class from the cause.** The orchestrator keeps the error of each file whose payload failed (`errored_causes`). A project error gives its class with `failure_class_of`. Any other reason is classified from its text. The line holds the class only and no message.
- **Repository and item.** `repo` is the argument of the caller, else the origin of the target directory, a local read. A pull request target gives `item` from its number.
- **A review without file or with a summary.** A `--summary` run is no session and writes no line. A review of routed files only is a session with `files=0`.

## Rejected alternatives

- **The name `review`.** `RoadmapJob.REVIEW` holds the results `judged` and `failed` of the verdict step (`src/devops_cli/roadmap/job_result.py`, `SUCCESS_RESULTS[RoadmapJob.REVIEW]`).
- **A review-specific writer.** It copies the schema, and `devops roadmap eval grades` cannot read it.
- **`chunk_retries` and `fallbacks` now.** `grep -rniE "retry|retries|fallback" src/devops_cli/ai/review` finds no chunk retry and no model fallback (`runner.py:387`, `ast_imports.py:16`), so the line would carry a count that no code measures.
