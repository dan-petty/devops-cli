# Proposal: #10640

## Why
`devops_cli_service_jobs_total` had the labels `repo`, `lane`, `row`, `result` and `severity`, so its daily errors could not be split by cause from metrics.

## What Changes
The counter gets the label `class`: the failure class of the error (`provider`, `network`, `ci_infra` and the other classes of `CLASS_BY_EXCEPTION`), and `none` for a success or a stop. `server/counter_series.py` seeds the label sets. `docs/TELEMETRY.md` names the label.

## Capabilities
Modified: `roadmap-service-counters`.

## Impact
A query can split `result="error"` by cause. A sum with no `class` matcher keeps its value. Each row has 12 seeded label sets instead of 5, inside the budget of 2,000 label sets for 9 repositories.

## Feasibility
Checked in source. A row that reports `success=true` in its `roadmap job result` line (retitle `fault`, refine `cannot_build`) returns normally, so `_count_job` counts it `success`: it is not counted as an error. A model call that the transport retries and then succeeds raises nothing, and the row counts `success`. The transport logs a retry at INFO (`http/retry.py`), so the row has severity `ok`, not `warning`. A refine item whose call failed after the retries fails its row through `raise_for_failed_items`, which is an error.

## Existing Tool Considered
`failure_class_of` and `CLASS_BY_EXCEPTION` (#4056) already give the class. The stage job counter uses the same label. No tool or library classifies exceptions into labels, so the change reuses the project taxonomy.
