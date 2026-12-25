# Tasks

## 1. Remove the scan from the review

- [x] 1.1 Change `tests/ai/review/test_review_runner_executor.py`. The executor choice has one input. A review in a runner pod starts no command and says so. Each other review keeps the sandbox. The test fails while `review_tool_executor` takes `in_scan_job`
- [x] 1.2 Pin the text of the posted reviews in `tests/roadmap/steps/test_roadmap_step_review.py`. It passes before and after the change
- [x] 1.3 Remove `ClusterReviewScanner`, the scan wait, the scan findings, `launch_scan`, `build_scan_job`, `ensure_scan_worktree`, `ReviewScannerMissingError` and the setting `roadmap.review.in_scan_job`
- [x] 1.4 Move Bandit, Semgrep, Pluto and golangci-lint to `NOT_IN_RUNNER`, with a test that reads the analyzer table of the review

## 2. Remove the manifests

- [x] 2.1 Add `tests/invariants/test_no_review_scan_job.py`. The policy refuses the scan Job and a runner Job with one part of it. No file outside the records names a removed part. The test fails on the old policy and on the old tree
- [x] 2.2 Test the rules of the token, of a Secret key and of `envFrom` on the runner Job. The removed tests checked them on the scan Job
- [x] 2.3 Remove the CronJob, its NetworkPolicy and the two `review-data` manifests. Remove the scan shape of the policy, the CronJob name in the Role and the exceptions of the perimeter
- [x] 2.4 Remove the entries of `.trivyignore.yaml` that name the pod

## 3. Record the decision

- [x] 3.1 Add ADR 0081 with the check of each scanner and the accepted gaps, and set ADR 0076 to `superseded`
- [x] 3.2 Correct `SECURITY.md`, `docs/CLUSTER.md`, `docs/SERVICE_PATTERNS.md`, `docs/guidelines/production-readiness.md` and `k8s/README.md`, and generate the settings, variable, error and ADR tables again
- [x] 3.3 Remove or change each requirement that names the parts, and move the requirements of ConfigMap `devops-cli-config-sandbox` to `devops-configmap-layering`
