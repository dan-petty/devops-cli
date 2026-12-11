# Design

## Decisions
- Fix the exit code at its source: the indexer errors that are transient carry exit 75, so `devops ai rag index` and the pass agree.
- Use only the typed classes and the flag `is_transient`. `is_transient_embedding_error` also accepts each `OSError`, so a defect of the code could exit 75.
- A pass exits 75 only when each failed repository failed transiently. One other failure makes a retry useless, so the pass exits 1.

## Rejected alternatives
- A retry loop in `run_ingest_pass`: Argo already retries and waits.
- Retry exit 1 in the template: a defect or a refusal would retry three times.
