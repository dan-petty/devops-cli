# Design

## Decisions

- **Dedicated scan Job via launcher seam**: The Service creates one scan Job per judged head from `PLANNER_TEMPLATE` (`devops-cli-scan-run`) via `src/devops_cli/roadmap/job_launcher.py` (`launch_scan`). The `review` step waits with no verdict while the Job runs, then reads admitted findings from `pods/log` (`DEVOPS_CLI_SCAN_FINDINGS=` marker line). High or critical findings on changed lines yield `needs fix`; other admitted findings appear in the COMMENT review.
- **Read-only worktree with relative gitdir paths**: `ensure_scan_worktree` uses `git worktree add --detach --relative-paths` on `roadmap-service-home` so the clone stays on its default branch and `.git` resolves identically at `/home/devops` (Service) and read-only `/repo` (scan Job).
- **Offline scanner data via `review-data` CronWorkflow**: Daily `CronWorkflow review-data` runs `devops review fetch-databases` on each Service clone and `devops review rules fetch` with no Secret, writing into `.data/review-data/{osv,trivy,semgrep}` on `roadmap-service-home`. Scan Jobs mount the claim read-only at `/repo` and read caches via `OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY`, `TRIVY_CACHE_DIR`, and `DEVOPS_CLI_USER_DATA_ROOT`.
- **Direct executor exclusivity**: `review_tool_executor` returns `DirectToolExecutor` only when `roadmap.review.in_scan_job` is true. `RunnerPodRefusedToolExecutor` refuses execution in runner pods without starting any binary. `ValidatingAdmissionPolicy roadmap-service-jobs` refuses `DEVOPS_CLI_ROADMAP_REVIEW_IN_SCAN_JOB` on every non-scan Job and WorkflowTemplate.

## Rejected alternatives

- **Direct executor in runner pods (ADR 0031)**: Superseded by owner decision of 2026-12-04; mixes static branch scanning with runner pod execution.
- **Bake scanner databases into runner image**: Databases age between releases and Semgrep flags stale rulesets after one day.
- **Allow egress from the scan pod**: Breaks deny-all egress and opens public network access from untrusted branch scans.
- **Separate claim or artifact store for checkouts**: Adds unnecessary volume or network egress complexity for a 120 s scan Job.
