---
status: superseded
date: 2026-12-15
decision-makers: [owner]
issue: 8730
supersedes: ["0031"]
superseded-by: ["0081"]
body-hash: "e46256eb46c5890b25fa2e02ede9211c68f9f1b46a0a1812529a4b1776dc6a7e"
---

# Review scanners run in a scan Job

## Context and Problem Statement

[ADR 0031](0031-review-scanners-run-in-the-runner-pod.md) allowed `DirectToolExecutor` inside runner Job pods because `RuntimeDefault` seccomp blocks the user namespace required by `bubblewrap`. Running static scanners inside the runner pod mixes untrusted branch inspection with agent execution. The owner decided on 2026-12-04 to move cluster review scanners into a dedicated, credential-free Kubernetes scan Job with a read-only checkout and deny-all egress, superseding ADR 0031.

## Decision Drivers

- Keep static scanners isolated from runner pods, credentials, and network egress.
- Preserve offline scanner execution with up-to-date advisory databases and Semgrep rulesets.
- Fail closed when the scan image lacks a required scanner.

## Considered Options

- **Dedicated credential-free scan Job started by the Service**: chosen.
- **Direct executor in the runner Job pod**: rejected, because scanners must not run in the shell of the runner pod.
- **`bubblewrap` inside the scan or runner pod**: rejected, because `RuntimeDefault` seccomp refuses the `unshare` call that user namespaces require.
- **Rootless container runtime inside the pod**: rejected, because cluster Job pods hold no container engine.
- **Bake scanner databases into the runner image or grant scan pod egress**: rejected, because baked data ages quickly and scan pod egress opens public network access.

## Decision Outcome

Chosen option: "Dedicated credential-free scan Job started by the Service", because the scan pod provides a stronger isolation boundary with zero credentials, zero egress, and read-only checkout and data mounts.

- **Scan Job launcher and review step.** The roadmap Service starts one scan Job per judged head through `src/devops_cli/roadmap/job_launcher.py` from suspended CronJob `devops-cli-scan-run` (`120 s` deadline, `1 CPU`, `2 GiB`, `backoffLimit: 0`). The `review` step waits while the scan Job runs and reads admitted findings from `pods/log` on a later round. Any admitted `high` or `critical` finding on a changed line produces verdict `needs fix`; other admitted findings appear in the COMMENT review.
- **Read-only checkout and offline scanner data.** The Service creates a detached worktree with `--relative-paths` on claim `roadmap-service-home` while keeping its clone on the default branch. A daily CronWorkflow `review-data` runs `devops review fetch-databases` and `devops review rules fetch` with no Secret and writes caches onto the claim. The scan Job mounts the claim read-only at `/repo` with deny-all egress (`NetworkPolicy devops-cli-scan-run`), no ServiceAccount token, no Secret, read-only root, and `512 Mi` `emptyDir` scratch volumes.
- **Direct executor exclusivity.** `review_tool_executor` returns `DirectToolExecutor` only when `roadmap.review.in_scan_job` (`DEVOPS_CLI_ROADMAP_REVIEW_IN_SCAN_JOB`) is true. Only CronJob `devops-cli-scan-run` sets it, and `ValidatingAdmissionPolicy roadmap-service-jobs` refuses that variable on every other pod. A review in a runner pod starts no scanner and reports each scanner as not run. Workstations and the Service pod keep `SandboxToolExecutor`.
- **Runner image scanner contract.** As in ADR 0031, the runner image supplies Gitleaks, Pluto, osv-scanner, golangci-lint, and Semgrep from `ghcr.io/dan-petty/devtools` (`RUNNER_TOOLS` with `ToolSource.DEVTOOLS`). A review in the scan Job fails closed (`ReviewScannerMissingError`) when a needed scanner is missing.

### Consequences

- Good, because static scanners run with no credential, no network egress, and a read-only checkout outside runner pods.
- Good, because `review-data` refreshes offline databases and rulesets daily without baking them into images.
- Bad, because the scan Job shares the `ReadWriteOnce` `roadmap-service-home` claim and therefore schedules onto the Service node.

### Confirmation

- `tests/ai/review/test_review_runner_executor.py` verifies `DirectToolExecutor` only in the scan Job and zero scanner runs in runner pods.
- `tests/roadmap/test_roadmap_run_job.py` evaluates `ValidatingAdmissionPolicy roadmap-service-jobs` with CEL against valid and violating scan and runner Jobs.
- `tests/roadmap/steps/test_roadmap_step_review.py` verifies start/wait behavior and `needs fix` verdicts on high/critical changed-line findings.
- `kubeconform`, `kube-linter`, and `argo-lint` validate `cronjob-scan-run.yaml`, `networkpolicy-scan-run.yaml`, `workflowtemplate-review-data.yaml`, and `cronworkflow-review-data.yaml`.

## More Information

- [ADR 0031](0031-review-scanners-run-in-the-runner-pod.md): superseded runner-pod scanner exception.
- [ADR 0053](0053-review-findings-come-from-tools-sandbox-checked-facts.md): review findings come from tools, sandbox, and checked facts.
- [CLUSTER.md](../CLUSTER.md) and [SECURITY.md](../../SECURITY.md): scan Job isolation controls and `review-data` workflow.

## Status History

- 2026-12-15: Supersedes ADR 0031 (#8730).
- 2026-12-24: Superseded by ADR 0081.
