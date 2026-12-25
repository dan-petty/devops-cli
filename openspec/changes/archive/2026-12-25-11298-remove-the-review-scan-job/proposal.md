# Remove the review scan Job that never ran

## Why

ADR 0076 decided that the `review` step of the Service starts one scan Job for each judged head. #8730 built the scanner class, the Job template, the admission rules and a daily Workflow for the scanner data. No code of `src/` makes `ClusterReviewScanner`, so no scan Job ever ran (#11298).

A start of the Job costs a second shape in the admission policy, a claim mount and a wait in the review. From the review pod, it also costs a new account that creates Jobs. The required check `Static Analysis` already runs five of the eight scanners on each pull request. The owner decided to remove the parts. ADR 0081 records this and supersedes ADR 0076.

## What Changes

- The `review` step has no scanner: `ClusterReviewScanner`, the scan wait, the scan findings and their launcher leave `src/`.
- `review_tool_executor` takes only `in_runner`. A review in a runner pod starts no scanner and says so, and each other review keeps the sandbox. The setting `roadmap.review.in_scan_job` and `ReviewScannerMissingError` leave.
- CronJob and NetworkPolicy `devops-cli-scan-run`, and WorkflowTemplate and CronWorkflow `review-data`, leave `k8s/devops`. The two perimeter policies select each pod with that label again.
- `ValidatingAdmissionPolicy roadmap-service-jobs` admits only the runner Job of three containers. Role `roadmap-service-jobs` loses `get` on CronJob `devops-cli-scan-run`.
- `RUNNER_TOOLS` names a scanner only when a step of the gate runs it. Bandit, Semgrep, Pluto and golangci-lint move to `NOT_IN_RUNNER`.
- ConfigMap `devops-cli-config-sandbox` stays, and no pod of the stack mounts it.

The change fits one pull request.

## Capabilities

### Modified Capabilities

- `k8s-planner-run-job` and `review-data-refresh`: each requirement leaves, so the two capabilities end.
- `devops-configmap-layering`: takes the seven requirements of ConfigMap `devops-cli-config-sandbox` from `k8s-planner-run-job`.
- `review-tool-sandbox`: a review runs its tools in the sandbox or not at all.
- `roadmap-implement-runner`: the policy has one shape of a Job, the Role reads four CronJobs, and the tools table follows the gate.
- `k8s-network-policies`, `security-controls-policy` and `workload-user`: name the removed pod no more.

## Impact

- A review of the Service posts the same text as before, because no scan ever added a line to it.
- A repository that installs `k8s/devops` as a base removes its own names of the CronJob, of the NetworkPolicy and of the Workflow. The folder `.data/review-data` on claim `roadmap-service-home` has no writer and no reader.
- No check of a pull request runs Semgrep, Pluto or golangci-lint. ADR 0081 accepts this gap.

## Feasibility

The premise holds on the source and on the cluster:

- `git grep -n 'ClusterReviewScanner(' -- src` prints only the line of the class, so no code makes the scanner.
- `kubectl -n devops get cronjob devops-cli-scan-run -o jsonpath='{.status}'` prints `{}`, and no Job has its label.
- `git grep` of `OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY`, `TRIVY_CACHE_DIR` and `DEVOPS_CLI_USER_DATA_ROOT` in `k8s/` finds only the two removed templates, so no other pod reads the data of the Workflow.

## Existing Tool Considered

The change builds nothing. The checks of the pull request already run Gitleaks, osv-scanner, Trivy, Kube-linter and the Bandit rules of Ruff.
