# Proposal: Start the review step as a phased runner Job (#7426)

## Why
`devops roadmap step review` currently runs in one process that holds both the GitHub App key and the model key. No Job starts the step, and the admission policy `roadmap-service-jobs` rejects any runner Job without the three containers `prepare`, `agent`, and `publish`. Splitting the step into three phases and adding the review launcher lets the watch row start one isolated runner Job for each due review.

## What Changes
- Add `--phase` (`prepare`, `agent`, `publish`, `all`) and `--work <dir>` options to `devops roadmap step review`.
- Split the review step into `prepare` (App key only: read facts/case, clone repo, write input and state), `agent` (model key only, no App key: run `ReviewJudge`, write verdict), and `publish` (App key only, read-only run folder: read verdict/state, write verdict label, COMMENT review, next action, and discard branch delete).
- Stop outside a runner with exit 1 and one JSON result line naming the stop of `require_runner`.
- Add `ServiceRow.REVIEW`, its `ROW_TOKEN_PERMISSIONS`, `REVIEW_COMPONENT` in `MODEL_COMPONENTS`, and its probe unit in `job_probe`.
- Add the review launcher (`review_row.py`) that reads due reviews from `WatchRoundResult.review_due`, creates one runner Job (`review-<pull>-<head>`) per due review through `job_launcher`, obeys `roadmap.review.mode` (`on`, `plan`, `off`), treats 409 as started, and records started heads in `WatchLedgerEntry.review_head` in mode `plan`.

## Impact
- `src/devops_cli/commands/roadmap_step_review.py`, `src/devops_cli/roadmap/steps/review_phases.py`, `src/devops_cli/roadmap/review_row.py`, `src/devops_cli/roadmap/watch_row.py`, `src/devops_cli/github/repo_ref.py`, `src/devops_cli/github/app_installation.py`, `src/devops_cli/k8s/cluster_job.py`, `src/devops_cli/roadmap/job_probe.py`, `src/devops_cli/lang/en/help.py`.
- `tests/roadmap/steps/test_roadmap_review_phases.py`, `tests/roadmap/test_roadmap_review_row.py`, `tests/commands/test_roadmap_step_review.py`, `tests/roadmap/test_roadmap_job_probe.py`, `tests/k8s/test_roadmap_service_jobs_policy_size.py`.
- No ADR changes (`#9128` tracks the ADR update; `#9129` tracks the closed-pull-request case).
