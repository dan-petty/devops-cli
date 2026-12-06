# Design

## Decisions
- Set the scope in `run_ingest_pass`, in the same `with` statement as the span, so each call of `ingest_repository` for a repository runs in scope for the CLI and for `service_rows.py`.
- Put the reason into the exception message, not only into the log: the command output is what the Argo pod log holds, because the root logger has only the telemetry handler.
- Format of the message: `RAG ingestion failed for repositories: <repo>: <reason>; <repo>: <reason>`. The start of the old message stays, so each reader of it keeps working.

## Rejected alternatives
- Add a stderr handler for the log records: it changes the log of every command.
- Change the retry expression: the process exits 1 for a defect, and a defect must not retry.
- Change the schedule: the 3-minute poll is by design (rag-ingest spec, "Schedule follows the poll interval").
