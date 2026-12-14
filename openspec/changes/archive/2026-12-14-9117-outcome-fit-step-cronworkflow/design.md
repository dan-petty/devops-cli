## Context

Phase B outcome fitting (`run_weekly_outcome_fit`) tunes soft-cap values and decision-point cuts only for jobs holding an 80%+ grade. Previously it checked a single window (`is_job_held`) and had no command or cluster schedule.

## Goals / Non-Goals

- **Goals:**
  - Use `evaluate_held_grade` (3 daily checks in a row with >= 30 attempts and ratio >= 0.80) in place of `is_job_held`.
  - Expose `devops roadmap step outcome-fit` mirroring `devops roadmap step grade-check` (`@dry_run_class("request-plan")`, `--confirm` required to write/open a draft PR, `--skip-if-paused` for maintenance windows).
  - Schedule weekly runs every Monday at 06:30 UTC (`30 6 * * 1`) after the daily 05:15 UTC `grade-check`, with `concurrencyPolicy: Forbid` and mutex `outcome-fit`.
- **Non-Goals:**
  - Modifying the `logging` namespace ingress policy in `dan-petty/homelab` (tracked in `dan-petty/homelab#1478`).

## Decisions

- **Reuse `evaluate_held_grade` and `fetch_daily_snapshots`**: Single source of truth for the 3-day 80% hold rule shared between `grade-check` and `outcome-fit`.
- **Keep `--confirm` false strictly read-only**: `run_weekly_outcome_fit(..., write_files=confirm)` prevents plan runs from mutating JSON files on disk.

## Risks / Trade-offs

- Until `dan-petty/homelab#1478` admits `outcome-fit` pods into namespace `logging`, live cluster runs cannot reach Loki; the manifests and step remain fully testable and validated locally.
