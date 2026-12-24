# Tasks

## 2. The review command gives a scanner to the review in a cluster pod

### 2.1 Behavior: the command gives a scanner in a cluster pod

- [ ] 2.1.1 Failing test in `tests/commands/test_roadmap_step_review.py`: run `devops roadmap step review --repo example/project --pull 42` with `runs_in_cluster` patched to `True` and `run_review` replaced by a spy, and assert the spy's `scanner` is a `ClusterReviewScanner` whose jobs client is the one the scanner builds; a second test with `runs_in_cluster` patched to `False` asserts `scanner is None`; a third runs `--phase prepare` and `--phase publish` with `runs_in_cluster` true and asserts `prepare_phase` gets a `ClusterReviewScanner` and `publish_phase` gets none. Run it and see it fail on the spy's `None`.
- [ ] 2.1.2 In `src/devops_cli/commands/roadmap_step_review.py` add `_scanner() -> ClusterReviewScanner | None` that returns `ClusterReviewScanner()` when `runs_in_cluster()` (`src/devops_cli/core/caller.py:62-64`) and `None` otherwise; pass it as `scanner=` to `run_review` at `:174` and to `prepare_phase` in `_phase` at `:193-216`.
- [ ] 2.1.3 In `src/devops_cli/roadmap/steps/review_phases.py` add `scanner: ReviewScanner | None = None` to `prepare_phase`, `publish_phase` and the `_run_phase` dispatcher that the command calls, and thread it through the command's `_phase` call.
- [ ] 2.1.4 Run `uv run pytest -n 4 tests/commands/test_roadmap_step_review.py`; it passes.
- [ ] 2.1.5 Run `uv run devops docs generate` and commit any regenerated document under `docs/`.

### 2.2 Behavior: the phases carry the scan wait, the judgement and the notes

- [ ] 2.2.1 Failing tests in `tests/roadmap/test_roadmap_review_phases.py`: `prepare_phase` with a fake scanner that returns a running scan Job writes a `waiting_reason` that names the scan Job and `publish_phase` reports `WAIT` with no verdict; `prepare_phase` with a fake scanner that returns a `HIGH` finding on a changed line writes the rule judgement `needs fix` and `publish_phase` writes that verdict; `prepare_phase` with a fake scanner that returns an advisory finding, an agent verdict and `publish_phase` show the finding under the scan findings of the COMMENT review. Run them and see them fail.
- [ ] 2.2.2 In `src/devops_cli/roadmap/steps/review_phases.py`: add `scan_notes: tuple[str, ...] = ()` to `ReviewJudgementData` and `ReviewState`; in `prepare_phase`, when `rule_judgement(facts)` is `None` and the scanner is not `None`, call `_scan_outcome(call, scanner)` from `review.py` and store a `Waiting` in `waiting_reason`, a `Judgement` in `rule_judgement` with its `scan_notes`, or notes in `state.scan_notes`; in `publish_phase`, merge `state.scan_notes` into the judgement the way `_deliver_verdict` does (`review.py:1108-1109`).
- [ ] 2.2.3 Run `uv run pytest -n 4 tests/roadmap/test_roadmap_review_phases.py tests/commands/test_roadmap_step_review.py`, then `uv run pytest -n 4 && uv run ruff check src tests`.

## 3. A failed scan Job and a scanner coverage gap are notes of the review

### 3.1 Behavior: a failed Job and a gap are scan notes

- [ ] 3.1.1 Failing tests in `tests/roadmap/steps/test_roadmap_step_review.py`: `ClusterReviewScanner.check_or_start` on a listed Job with condition `Failed` and reason `DeadlineExceeded` returns `failed=True` with that reason and no findings; `_scan_outcome` turns it into a note that names the Job and `DeadlineExceeded`; `parse_scan_log` reads `DEVOPS_CLI_SCAN_STATES=` with `osv-scanner` at `coverage_gap` and reason `no osv database` into a note that names both; `emit_scan_states_line` prints the gap and omits an analyzer whose state is `ran`. Run them and see them fail.
- [ ] 3.1.2 In `src/devops_cli/roadmap/steps/review.py`: add `failed: bool = False`, `failure: str = ""` and `notes: tuple[str, ...] = ()` to `ScanStatus`; in `ClusterReviewScanner.check_or_start` (`:352-381`) set `failed` and `failure` from `JobState.FAILED` and the reason and message of the Job's `Failed` condition (`src/devops_cli/k8s/cluster_job_api.py:113-129`) without reading the pod log; replace `parse_scan_findings_log` by `parse_scan_log` returning findings and notes; add `emit_scan_states_line(results)`; in `_scan_outcome` (`:1074-1098`) add the failure line and each note to the scan notes with the `EVIDENCE_LINES` cut.
- [ ] 3.1.3 In `src/devops_cli/ai/review_schema.py` add `static_analyzer_reasons: dict[str, str]` to `ReviewResult` next to `static_analyzers` (`:1074`); in `src/devops_cli/ai/review/runner.py` (`:1367-1374`) fill it from `orchestrator.static_analyzer_reasons`; in `src/devops_cli/commands/review.py` (`:694-697`) call `emit_scan_states_line(results)` beside `emit_scan_findings_line` in the static-scan-only path.
- [ ] 3.1.4 Run `uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_review.py tests/commands/test_review.py tests/ai/review`, then `uv run pytest -n 4 && uv run ruff check src tests`.

## 4. The review Job holds the scanner access and the claim

### 4.1 Behavior: `build_job` gives the review row its token, kubeconfig and claim

- [ ] 4.1.1 Failing test `tests/k8s/test_review_scan_access.py`, modelled on `tests/k8s/test_infra_apply_access.py`: the Job that `build_job` makes for row `review` has `serviceAccountName` `devops-cli-review`, `automountServiceAccountToken: false`, on `prepare` a projected token volume, the kubeconfig ConfigMap volume, their read-only mounts, `KUBECONFIG`, and claim `roadmap-service-home` at `/home/devops/.data`, and `agent` and `publish` hold none of them; the existing exclusion test in `tests/k8s/test_infra_apply_access.py` no longer iterates row `review` with no access. Run it and see it fail.
- [ ] 4.1.2 In `src/devops_cli/k8s/cluster_job.py` add the names `REVIEW_SCAN_SERVICE_ACCOUNT`, `REVIEW_SCAN_TOKEN_VOLUME`, `REVIEW_SCAN_KUBECONFIG_VOLUME`, `REVIEW_SCAN_CLAIM_VOLUME` beside `INFRA_APPLY_SERVICE_ACCOUNT` (`:177-185`), and `_with_review_scan_access(pod_spec, template)` beside `_with_infra_cluster_access` (`:831-882`); call it from `build_job` (`:986`) when `determined_row is ServiceRow.REVIEW`. Do not add it to any other row.
- [ ] 4.1.3 Update the row parametrisation of `tests/k8s/test_infra_apply_access.py:190-200` so that only row `infra-apply` keeps cluster access and only row `review` gains the review access.
- [ ] 4.1.4 Run `uv run pytest -n 4 tests/k8s/test_review_scan_access.py tests/k8s/test_infra_apply_access.py tests/k8s/test_k8s_cluster_job.py`, then `uv run pytest -n 4 && uv run ruff check src tests`.

### 4.2 Manifests: the access of the review row and the policy that admits it

- [ ] 4.2.1 Add `k8s/devops/review-scan-rbac.yaml` with ServiceAccount `devops-cli-review` (`automountServiceAccountToken: false`), Role `devops-cli-review` that allows `create`, `get` and `list` of `jobs.batch`, `get` of the CronJob `devops-cli-scan-run`, `list` of pods and `get` of `pods/log`, and RoleBinding `devops-cli-review` to that account in namespace `devops`.
- [ ] 4.2.2 Add `k8s/devops/configmap-review-kubeconfig.yaml` modelled on `k8s/devops/configmap-infra-kubeconfig.yaml`, naming the token file `/var/run/secrets/kubernetes.io/review-token/token`, the CA `/var/run/secrets/kubernetes.io/review-token/ca.crt` and the server of the cluster.
- [ ] 4.2.3 List both files in `k8s/devops/kustomization.yaml`.
- [ ] 4.2.4 Extend `k8s/devops/roadmap-service/admissionpolicy.yaml` (`roadmap-service-jobs`) so that it admits `serviceAccountName: devops-cli-review`, the volumes `review-token` and `kubeconfig`, the mounts at `/var/run/secrets/kubernetes.io/review-token` and `/etc/devops-cli/kubeconfig`, `KUBECONFIG=/etc/devops-cli/kubeconfig/config`, and the volume `review-claim` from claim `roadmap-service-home` at `/home/devops/.data`, on the `prepare` container of a Job of row `review` only; keep the existing rule that refuses the token volume on `agent` and `publish` and on every other row. Follow the shape of the infra cases at `:376-395` and extend `tests/roadmap/test_roadmap_run_job.py` where it evaluates the policy.
- [ ] 4.2.5 Verification: each of `uv run devops kustomize build k8s/devops | yq -e 'select(.kind == "ServiceAccount" and .metadata.name == "devops-cli-review")'`, the same command with kind `Role`, with kind `RoleBinding`, and with kind `ConfigMap` and name `devops-cli-review-kubeconfig` prints its object and exits 0, and exits 1 on the tree before the change. Then `uv run devops k8s lint k8s/devops && uv run pre-commit run kubeconform --hook-stage manual --all-files` passes, `uv run pytest -n 4 tests/roadmap/test_roadmap_run_job.py` passes with the policy cases, then `uv run pytest -n 4 && uv run ruff check src tests`.

## 5. The worktree path fits the sweep clones of the claim

### 5.1 Behavior: the scan Job path is relative to the data directory

- [ ] 5.1.1 Failing test in `tests/roadmap/steps/test_roadmap_step_review.py` (next to the existing scanner case at `:1695`): with `data_dir` `tmp_path/.data`, the clone at `tmp_path/.data/roadmap/example/project/clone` and the worktree at `tmp_path/.data/roadmap/example/project/scan-worktrees/abcdef123456`, the `ScanUnit` of the Job started by `ClusterReviewScanner.check_or_start` holds `worktree_rel` `roadmap/example/project/scan-worktrees/abcdef123456` and the Job args name `--repo /repo/roadmap/example/project/scan-worktrees/abcdef123456`. Run it and see it fail with `.data/roadmap/...`.
- [ ] 5.1.2 In `src/devops_cli/roadmap/steps/review.py:364` compute `rel_path = worktree.relative_to(data_dir).as_posix()` instead of `data_dir.parent`; keep `ensure_scan_worktree` and the template untouched.
- [ ] 5.1.3 Run `uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_review.py`, then `uv run pytest -n 4 && uv run ruff check src tests`.

## 6. Documents

### 6.1 Documents group

- [ ] 6.1.1 `docs/CLUSTER.md` (lines 118-127): the scan pod reads its worktree at `/repo/roadmap/<owner>/<name>/scan-worktrees/<short>`, and the review row's `prepare` container holds ServiceAccount `devops-cli-review`, the review kubeconfig and claim `roadmap-service-home` at `/home/devops/.data`.
- [ ] 6.1.2 Add one Status History line to `docs/adr/0076-review-scanners-run-in-a-scan-job.md` under the rules of `docs/adr/README.md`: a date no later than the commit date and at most 30 words after it, saying the face is out of date because the `prepare` container of the review Job starts the scan Job and creates the worktree (#11298). Do not change the accepted body.
- [ ] 6.1.3 Verification: `uv run pre-commit run markdownlint-cli2 --hook-stage manual --all-files` passes.

## 7. Post-merge check

- [ ] 7.1 Pending an agent: after the merge, run `kubectl get jobs -n devops -l app.kubernetes.io/name=devops-cli-scan-run --sort-by=.metadata.creationTimestamp` and post in one comment the command output and the name of the scan Job whose `status.succeeded` is 1 for a real pull request review, or the reason no scan Job appeared. The command runs within 24 hours of the first real pull request review after the release.
