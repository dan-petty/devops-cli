# Proposal: #8856

## Why
The rag-ingest Workflow failed on about every 3-minute run. The process exited 1 with the line "RAG ingestion failed for repositories: <all>" and no reason. The reason was only in the telemetry export: the GitHub App has installations for several owners, and the ingest pass ran with no repository in scope. `configured_app` then could not choose an installation. The exit code 1 does not match the retry expression (exit code 75 only), so each run failed at once.

## What Changes
- `run_ingest_pass` runs the work of each repository inside `repo_scope(repo)`.
- The `RagIngestError` message names the reason of each failed repository.
- The spec "Failed repository isolation" holds both rules.

## Capabilities
Modified: `rag-ingest` (Failed repository isolation).

## Impact
The rag-ingest CronWorkflow can read the visibility and the head of each repository again. A failure of one repository shows its cause in the pod log. The schedule and the retry strategy stay as they are: exit code 1 is a defect that must fail at once (JB4 of docs/SERVICE_PATTERNS.md).

## Feasibility
Confirmed on 2026-12-06: `kubectl -n devops get workflows` shows rag-ingest Failed with "retryStrategy.expression evaluated to false"; the pod log ends with the bare line; Loki shows "GitHub App ... has multiple owners configured ... and no repository or owner is in scope" for each repository. `repo_scope` is the way the Job commands already set the scope (src/devops_cli/commands/roadmap_jobs.py).

## Existing Tool Considered
`repo_scope` of devops_cli.telemetry.repo_context covers the need; no new code or library. Cost to build another: more than 20k tokens and 1 hour, with no gain.
