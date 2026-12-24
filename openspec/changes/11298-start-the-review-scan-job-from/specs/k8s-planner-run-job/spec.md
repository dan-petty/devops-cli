## ADDED Requirements

### Requirement: The review command gives a scan scanner to the review in a cluster pod
`devops roadmap step review` SHALL pass a `ClusterReviewScanner` built on the cluster jobs client to `run_review` when the process runs in a cluster pod and the command has no phase. With `--phase`, the command SHALL give the scanner to `prepare_phase` only, and `agent_phase` and `publish_phase` SHALL start no scan Job. Outside a cluster pod the command SHALL pass no scanner, so a run on a workstation starts no scan Job.

#### Scenario: A cluster run without a phase gets a scanner
- **WHEN** `tests/commands/test_roadmap_step_review.py` runs `devops roadmap step review --repo example/project --pull 42` with `runs_in_cluster()` true and `run_review` replaced by a spy
- **THEN** the spy receives a `ClusterReviewScanner` and the test fails when the spy receives `None`
- **AND** a test of the same file with `runs_in_cluster()` false asserts that the spy receives `None`

#### Scenario: A cluster run of a phase gives the scanner to prepare only
- **WHEN** `tests/commands/test_roadmap_step_review.py` runs `devops roadmap step review --phase prepare --work <dir>` and `--phase publish --work <dir>` with `runs_in_cluster()` true
- **THEN** `prepare_phase` receives a `ClusterReviewScanner` and `publish_phase` receives no scanner

### Requirement: The review phases carry the scan wait, the scan judgement and the scan notes
The `prepare` phase SHALL run or inspect the scan Job of a head with no rule verdict. While the scan Job runs, `prepare` SHALL store the scan wait reason in `state/state.json` and `publish` SHALL report `WAIT` with no verdict. A completed scan with an admitted `high` or `critical` finding on a changed line SHALL become the rule judgement of the head. Other admitted findings, a failed scan Job and a scanner gap SHALL reach the COMMENT review of the head.

#### Scenario: A running scan Job waits with no verdict
- **WHEN** `tests/roadmap/test_roadmap_review_phases.py` runs `prepare_phase` with a scanner that returns a running scan Job, and then `publish_phase` on that state
- **THEN** the state holds a wait reason that names the scan Job and `publish` reports the result `WAIT` with no verdict label

#### Scenario: A scan blocker becomes the judgement of the head
- **WHEN** `tests/roadmap/test_roadmap_review_phases.py` runs `prepare_phase` with a scanner that returns a `HIGH` finding on a changed line, and then `publish_phase` on that state
- **THEN** the state holds the rule judgement `needs fix` and `publish` writes that verdict

#### Scenario: Scan notes reach the review of the model judgement
- **WHEN** `tests/roadmap/test_roadmap_review_phases.py` runs `prepare_phase` with a scanner that returns an advisory finding and the agent phase writes a `mergeable` verdict, and then `publish_phase` on that state
- **THEN** the COMMENT review of the head lists the advisory finding under the scan findings

### Requirement: A failed scan Job and a scanner coverage gap are notes of the review
`ClusterReviewScanner` SHALL report a scan Job whose condition is `Failed` as a failure with the reason of its condition, and SHALL read the scanner states line of the scan pod log for each analyzer that did not run clean, with its reason. The review SHALL show a failed scan Job and a scanner coverage gap as scan notes that name the Job or the analyzer, and MUST NOT read a failed scan Job or a gap as a scan with no findings.

#### Scenario: A failed scan Job is named in the review
- **WHEN** `tests/roadmap/steps/test_roadmap_step_review.py` runs `run_review` with a scanner whose scan Job ended `Failed` with the reason `DeadlineExceeded`
- **THEN** the review holds a scan note that names the scan Job and `DeadlineExceeded`, and the review reports no clean scan

#### Scenario: A coverage gap of a scanner is named in the review
- **WHEN** `tests/roadmap/steps/test_roadmap_step_review.py` runs `run_review` with a scanner whose completed scan Job log line holds `osv-scanner` with the state `coverage_gap` and the reason `no osv database`
- **THEN** the review holds a scan note that names `osv-scanner` and `no osv database`, and the review reports no clean scan

#### Scenario: The scan pod prints the states that are not a clean run
- **WHEN** `tests/roadmap/steps/test_roadmap_step_review.py` runs `emit_scan_states_line` on a review result whose `static_analyzers` holds `osv-scanner` as `coverage_gap` with its reason and `Trivy` as `ran`
- **THEN** the printed `DEVOPS_CLI_SCAN_STATES=` line holds `osv-scanner` with its state and reason and holds no `Trivy` entry

### Requirement: The scan worktree path fits the sweep clones of the claim
`ClusterReviewScanner` SHALL put the clone and the detached worktree under the data directory and SHALL give the scan Job the worktree path relative to the data directory, so the scan Job reads `/repo/roadmap/<owner>/<name>/scan-worktrees/<short>` on claim `roadmap-service-home`, where the sweep clones live.

#### Scenario: The scan Job path names no `.data` component
- **WHEN** `tests/roadmap/steps/test_roadmap_step_review.py` runs `ClusterReviewScanner.check_or_start` with the data directory `tmp_path/.data` and a clone of the sweep at `tmp_path/.data/roadmap/example/project/clone`
- **THEN** the `ScanUnit` of the started Job holds `worktree_rel` `roadmap/example/project/scan-worktrees/<short>` and the Job args name `--repo /repo/roadmap/example/project/scan-worktrees/<short>`

### Requirement: The review Job of the review row holds the scanner access and the claim
A runner Job of row `review` SHALL use ServiceAccount `devops-cli-review`, and its `prepare` container SHALL mount that account's projected token, its kubeconfig ConfigMap `devops-cli-review-kubeconfig` read only with `KUBECONFIG`, and claim `roadmap-service-home` at `/home/devops/.data`. `agent` and `publish` SHALL hold neither the token, the kubeconfig nor the claim.

#### Scenario: The render of the stack holds the review access objects
- **WHEN** `uv run devops kustomize build k8s/devops | yq -e 'select(.kind == "ServiceAccount" and .metadata.name == "devops-cli-review")'` runs, and the same command runs with kind `Role`, with kind `RoleBinding`, and with kind `ConfigMap` and name `devops-cli-review-kubeconfig`, and `uv run devops k8s lint k8s/devops && uv run pre-commit run kubeconform --hook-stage manual --all-files` validates `k8s/devops/`
- **THEN** each `yq -e` command prints its object and exits 0, and exits 1 when the object is absent from `k8s/devops/kustomization.yaml`, and the lint and kubeconform commands exit 0

### Requirement: The admission policy admits the review access on prepare alone
`ValidatingAdmissionPolicy roadmap-service-jobs` SHALL admit ServiceAccount `devops-cli-review`, its token and kubeconfig volumes, `KUBECONFIG` and claim `roadmap-service-home` at `/home/devops/.data` on the `prepare` container of a Job of row `review` only. It SHALL refuse the same account, volumes, variable and claim on `agent`, on `publish` and on every other row.

#### Scenario: The policy admits the review Job and refuses the access elsewhere
- **WHEN** `tests/k8s/test_review_scan_access.py` evaluates `roadmap-service-jobs` against the Job that `build_job` makes for row `review`, against the same Job with `prepare`'s token on `publish`, and against an `implement` Job with the review claim mount
- **THEN** the review Job passes with no refusal and both other Jobs are refused
- **AND** a second review Job with the token and kubeconfig on `agent` is refused
