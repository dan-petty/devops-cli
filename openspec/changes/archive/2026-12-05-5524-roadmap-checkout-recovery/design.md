# Design

## Decisions
- Store check-outs directly in the issue job-record block under `<job>.job`, `<job>.job_at`, `<job>.job_deadline`, and `<job>.job_result`.
- Clear a check-out and record `<job>.job_result` only when a fresh issue read confirms `<job>.job` matches the caller's unit identifier.
- Run poll recovery in the `recover` Service row (`DEFAULT_ROADMAP_RECOVER_INTERVAL_MINUTES = 3`, prime) before `metrics`, `implement`, `watch`, and `stage`, and expose `devops roadmap step recover` with zero-request `--dry-run` support.
- Classify units without a Job or pod as `gone`, Failed Jobs as `failed` or `deadline`, overrun units past `deadline + 5m` as `deadline`, Evicted pods without an active replacement pod as `evicted`, OOMKilled containers as `oom`, and Completed Jobs without check-in as `succeeded`.
- Leave `owner/human` and `owner/agent` claims untouched.
- Remove inline `_recover` from `run_stage_round` and route stage check-outs through `recover_stage_checkout` in poll recovery to keep eviction counters, stage job metrics, and plan-defect split limits intact.
- Recover `implement.job` check-outs in poll only once `implement.job_state` is `failed` or `gone`, leaving unreported `implement` Jobs to `run_implement_round` so status, comments, metrics, and continuations run normally.

## Rejected alternatives
- Adding per-job Kubernetes Leases: rejected by ADR 0047.
- Keeping stage recovery inside `run_stage_round`: rejected because `stage` runs only on its cadence and leaves stale `stage.job` check-outs stuck between rounds.
