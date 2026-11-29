## Context

`_unreported` already filters out items carrying `implement.job_state`, and `_report` writes `implement.job_state` via `service_release` before calling `log_job_result`. However, `_report` also refreshes `item = _fresh(store, item.number, repo=repo)` after reading the pod log and end status and did not re-check `implement.job_state` there.

## Decisions

1. **Idempotent `_report` guard**:
   - After `item = _fresh(store, item.number, repo=repo)`, check `if _record(item, ImplementRecordKey.JOB_STATE): return`.
   - This makes `_report` safe when called twice on the same ended Job and closes the overlap window between rounds without changing token subtraction (`spend - counted`), which is preserved per `Counted spend`.
2. **Result line tests**:
   - Test `_report` idempotency, write ordering (`implement.job_state` written before `roadmap job result:` log emission), cumulative spend subtraction (`4000 - 1500 = 2500`), and `tokens=0` for a stopped Job without `implement.spend`.
