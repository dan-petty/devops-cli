# Design

## Decisions
- Run `daily` in a single Argo pod (`WorkflowTemplate` `roadmap-brain`) triggered at `30 2 * * *` UTC (`CronWorkflow` `brain-daily`) with mutex `brain` and retry on exit code `75`.
- Start `roadmap.brain.mode` at `plan` (ADR 0048) and enforce `daily_cap_usd <= 0.10` in settings validation and task execution (`result=partial` on cap hit).
- Keep all mutations inside atomic per-change `WATCH/MULTI/EXEC` transactions or temporary-key `RENAME` operations so `SIGTERM` or crash recovery leaves consistent state, with run records and cursors written last.
- Register `brain.merge_same_need` and `brain.entry_quality` in `REGISTRY` and `FIT_BAR_POINTS` with start cuts files so `shadow` runs cleanly while `on` remains blocked until fitted.
- Record zero insights from tracker comments and write zero hidden blocks in run comments (`valkey-roadmap` AOF + k8up hold insights).

## Rejected alternatives
- Loop inside the Roadmap Service pod (rejected per ADR 0049 and owner direction).
- Hidden blocks in tracker comments for insight durability (rejected per ADR 0047).
- Writing due marks (`brain-consolidate`) in Valkey (rejected per ADR 0047 and agentic-jobs guideline).
