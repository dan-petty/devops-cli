# Proposal

## Why

The `review` step must start one scan Job for each judged head and judge its findings (ADR 0076; requirement "Review step launches one scan Job per judged head and judges findings" of `openspec/specs/k8s-planner-run-job/spec.md`). `ClusterReviewScanner` exists at `src/devops_cli/roadmap/steps/review.py:337` and its test passes, but no code of `src/` constructs it, so a cluster review runs no static scan and the review text does not name the missing scan (#11298). #8730 closed as completed built the scanner, the scan Job template and the `review-data` Workflow; #11119 closed as completed fixed the offline database fetch of the sweep clones. This change connects the parts.

## What Changes

- The review step constructs `ClusterReviewScanner` when it runs in a cluster pod (`runs_in_cluster()`), and gives it to the review path that runs there: the `prepare` phase of `devops roadmap step review --phase`, and `run_review` on the path with no phase. Outside a cluster pod the review keeps `scanner=None`, so a workstation run starts no Job.
- The cluster review runs on the three phase containers (`src/devops_cli/k8s/cluster_job.py:778-781` adds `--phase`), so the scanner serves the `prepare` phase, which stores the scan wait, the scan judgement or the scan notes in `state/state.json`, and `publish` delivers them. The `agent` phase reads no scan state and starts no Job.
- `ClusterReviewScanner` reports a failed scan Job and the scanner states that are not a clean run: a Job with condition `Failed` is a failure with the reason of its condition, and the scan pod prints one `DEVOPS_CLI_SCAN_STATES=` line with the analyzers that did not run clean (`coverage_gap`, `analyzer_failed`, `not_installed`) and their reasons. The review shows each as a scan note and never as "no findings".
- `ClusterReviewScanner` computes the worktree path relative to the data directory, so the scan Job reads `/repo/roadmap/<owner>/<name>/scan-worktrees/<short>` where the sweep clones live on claim `roadmap-service-home`, and not a path below `.data/` that no clone has.
- The review runner Job of row `review` gets scoped Kubernetes API access on its `prepare` container and mounts claim `roadmap-service-home` at `/home/devops/.data`, where `DEVOPS_CLI_DATA_DIR` points: ServiceAccount `devops-cli-review` with a Role that creates, lists and gets scan Jobs, gets CronJob `devops-cli-scan-run`, lists pods and gets `pods/log`, a projected token, kubeconfig ConfigMap `devops-cli-review-kubeconfig`, and the claim. `agent` and `publish` hold neither the token nor the claim. `ValidatingAdmissionPolicy roadmap-service-jobs` admits that shape and no other.
- `docs/CLUSTER.md` and the status history of ADR 0076 record the new worktree path and which pod starts the scan Job.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `k8s-planner-run-job`: six requirements are added for the scan Job that the review step starts: the review command gives a scanner in a cluster pod, the review phases carry the scan wait, judgement and notes, a failed scan Job or a coverage gap is a note of the review, the scan worktree path fits the sweep clones of claim `roadmap-service-home`, the review Job of row `review` holds the scanner access and the claim, and the admission policy admits that access on `prepare` alone. The existing requirement "Review step launches one scan Job per judged head and judges findings" keeps its text.

## Impact

- Code: `src/devops_cli/roadmap/steps/review.py`, `src/devops_cli/roadmap/steps/review_phases.py`, `src/devops_cli/commands/roadmap_step_review.py`, `src/devops_cli/commands/review.py`, `src/devops_cli/k8s/cluster_job.py`, `src/devops_cli/ai/review_schema.py`, `src/devops_cli/ai/review/runner.py`.
- Manifests: new `k8s/devops/review-scan-rbac.yaml` and `k8s/devops/configmap-review-kubeconfig.yaml`, listed in `k8s/devops/kustomization.yaml`; new rules in `k8s/devops/roadmap-service/admissionpolicy.yaml`.
- Documents: `docs/CLUSTER.md`; a Status History line in `docs/adr/0076-review-scanners-run-in-a-scan-job.md` (the accepted body stays as it is).
- Tests: `tests/roadmap/steps/test_roadmap_step_review.py`, `tests/commands/test_roadmap_step_review.py`, `tests/roadmap/test_roadmap_review_phases.py`, `tests/roadmap/test_roadmap_run_job.py`, `tests/commands/test_review.py`.

The change fits one pull request. It touches no dependency: the scan pod, the Role row and the ConfigMap use the Kubernetes API that the repository already calls (`src/devops_cli/k8s/cluster_job_api.py`).

## Feasibility

**Premise verdict:** holds

The premise was confirmed on the source at commit `3342cb62f` with `git grep -n 'ClusterReviewScanner(' -- src`, which prints 0 lines: the class is defined at `src/devops_cli/roadmap/steps/review.py:337` and named in its `__all__` at `:1213`, and only `tests/roadmap/steps/test_roadmap_step_review.py:1695` constructs it. `_scan_outcome` returns `None, ()` when the scanner is `None` (`review.py:1078-1079`), so a cluster review shows no scan and no note. Nothing merged has wired the scanner: the last commits that touch `review.py` are `9a133effb` and `2d3a4dc31` on 2026-12-23.

Three side details of the issue are stale and the change follows the tree:

1. The cluster review does not call `run_review`. The Service launches the row as a runner Job (`src/devops_cli/roadmap/review_row.py:152`), `build_job` gives each of the three phase containers `--phase <phase> --work /run/roadmap` (`src/devops_cli/k8s/cluster_job.py:778-781`), and `_run_in_scope` sends a run with a phase to `prepare_phase`, `agent_phase` or `publish_phase` (`src/devops_cli/commands/roadmap_step_review.py:163-181`). `review_phases.py` names no scanner (`git grep -n scanner src/devops_cli/roadmap/steps/review_phases.py` prints 0 lines). A change that only passes a scanner to `run_review` at `roadmap_step_review.py:174` would still start no scan Job in the cluster. `run_review` is wired too, because the command has that path outside the phases and the issue asks for it.
2. A review runner pod holds no Kubernetes token and no claim. `k8s/devops/runner-sizes/base/cronjob-runner.yaml:51-52` sets `serviceAccountName: devops-cli` and `automountServiceAccountToken: false`, the `/home/devops` mount there is `emptyDir` `prepare-home` (`:133`, `:343-345`), and `build_job` adds cluster credentials only to the row `infra-apply` (`src/devops_cli/k8s/cluster_job.py:884-893`). The Role that allows creating the scan Job and reading `pods/log` binds only ServiceAccount `roadmap-service` (`k8s/devops/roadmap-service/role.yaml:74-77`). The command therefore gets a jobs client and the claim only after the review Job carries them.
3. The lock-fetch side of #11119 closed as completed changed the `review-data` clone loop to `/home/devops/roadmap/*/*/clone` (`k8s/devops/workflowtemplate-review-data.yaml:52`), which is the sweep clone folder inside the claim. The claim holds the sweep clones at `roadmap/<owner>/<name>/clone` (`k8s/devops/workflowtemplate-roadmap-sweep.yaml:139` mounts the claim at `/home/devops/.data`) and the scan Job mounts the claim at `/repo` (`k8s/devops/roadmap-service/cronjob-scan-run.yaml:104-106`), while `ClusterReviewScanner` builds its path from `data_dir.parent` (`review.py:364`) and so names `/repo/.data/roadmap/...`, a path with no clone. The issue states this and it holds.

The core premise holds: the class, the scan Job template and the data Workflow exist and nothing connects them.

## Existing Tool Considered

No open tool covers this. It is internal wiring of an existing class to the review command, the review phases and the cluster access of one runner row; the alternatives check of 2026-12-24 in the issue body records the verdict `none`.

The cost of the change is about 900 tokens of new code and manifests (the scanner notes, the phase handoff, the review row access and the admission rule), and about 6 hours to write, run against the offline fakes and repair until the probes of the admission policy and the review tests pass. A Kubernetes Job client library would replace the existing `ClusterJobs` calls at `review.py:356-380`, not this wiring, so no dependency is added. The change deletes no internal code; it adds a producer for `ClusterReviewScanner`, `emit_scan_states_line`, the review-row access helper of `cluster_job.py`, and one `Role` and one `ConfigMap`.
