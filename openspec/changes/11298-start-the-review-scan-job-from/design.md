# Design

## Context

Source at commit `3342cb62f`. The parts of the scan Job exist and nothing starts it:

- `ClusterReviewScanner` (`src/devops_cli/roadmap/steps/review.py:337-381`) starts one Job of template `PLANNER_TEMPLATE` (`devops-cli-scan-run`) per `(pull, head)`, returns `running=True` while it is active, and parses `DEVOPS_CLI_SCAN_FINDINGS=` from `pods/log` when it ended. `git grep -n 'ClusterReviewScanner(' -- src` prints 0 lines.
- `_scan_outcome` (`review.py:1074-1098`) turns a completed scan into a `Waiting`, a blocking `Judgement` (`needs fix` on `high`/`critical` on a changed line) or scan notes, and returns `None, ()` when the scanner is `None` (`:1078-1079`), so no note names the missing scan.
- `run_review` takes `scanner` (`review.py:1124-1153`); `src/devops_cli/commands/roadmap_step_review.py:174` calls it with no scanner.
- The cluster review runs in a runner Job of row `review`: the watch row calls `run_review_round` (`src/devops_cli/roadmap/watch_row.py:1697`) which launches one Job per due review (`review_row.py:124-174`) from CronJob `devops-cli-runner-fix-conflict` (`src/devops_cli/roadmap/implement/implement_size.py:42`). That CronJob has the three phase containers (`k8s/devops/runner-sizes/fix-conflict/kustomization.yaml`), so `build_job` gives each container `--phase <phase> --work /run/roadmap` (`src/devops_cli/k8s/cluster_job.py:778-781`) and the command takes the phase branch (`roadmap_step_review.py:163-181`). `review_phases.py` names no scanner, so the cluster review never reaches `run_review`.
- The review runner pod can create no Job and sees no claim: `k8s/devops/runner-sizes/base/cronjob-runner.yaml:51-52` sets `serviceAccountName: devops-cli` and `automountServiceAccountToken: false`; its `/home/devops` is `emptyDir` `prepare-home` (`:133`, `:343-345`); `build_job` adds cluster access only to row `infra-apply` through `_with_infra_access` (`cluster_job.py:884-893`), the precedent that switches the pod to a dedicated ServiceAccount, adds a projected token and a kubeconfig ConfigMap, and mounts both on one container. Role `roadmap-service-jobs` binds only ServiceAccount `roadmap-service` (`k8s/devops/roadmap-service/role.yaml:74-77`).
- Claim `roadmap-service-home` holds the sweep clones at `roadmap/<owner>/<name>/clone` relative to the claim root: the sweep Workflow mounts the claim at `/home/devops/.data` (`k8s/devops/workflowtemplate-roadmap-sweep.yaml:139`) with `DEVOPS_CLI_DATA_DIR=/home/devops/.data` (`:122-123`), `ensure_checkout` clones to `<data_dir>/roadmap/<owner>/<name>/clone` (`run.py:430-437`, `:521-550`) and `ensure_scan_worktree` puts the worktree beside it (`run.py:567-568`). The scan Job mounts the claim read-only at `/repo` (`k8s/devops/roadmap-service/cronjob-scan-run.yaml:104-106`) and suffix-mounts its args under `/repo` (`src/devops_cli/roadmap/job_launcher.py:243-249`). `ClusterReviewScanner` builds the relative path from `data_dir.parent` (`review.py:364`), which yields `.data/roadmap/...` and names no clone in the scan pod.
- The scan pod's own data env points into the claim at `.data/review-data` (`cronjob-scan-run.yaml:78-83`), which the daily `review-data` Workflow writes at `/home/devops/.data/review-data` with the claim at `/home/devops` (`k8s/devops/workflowtemplate-review-data.yaml:50`, `:94-95`, `:109-111`). That path needs no change.

## Goals / Non-Goals

**Goals:**

- A cluster review of a judged head starts one scan Job and uses its findings: `needs fix` on an admitted `high` or `critical` finding on a changed line, other findings in the COMMENT review.
- The scan Job reads a worktree that exists in the claim, beside the sweep clones.
- A failed scan Job and a scanner coverage gap appear in the review and are not a clean scan.
- A test starts at `devops roadmap step review` and fails when the command gives no scanner.
- No runner row other than `review`, and no container of that row other than `prepare`, gains cluster credentials or the claim.

**Non-Goals:**

- No change of the scan pod's isolation (root filesystem, capability drop, deny-all egress, no token, read-only `/repo`, `512 Mi` scratch volumes) or of its template.
- No change of the sweep clone folder or of `ensure_checkout` / `ensure_scan_worktree`.
- No change to the rule that a review inside the scan Job starts no scanner (`roadmap.review.in_scan_job`).
- No new option, setting or environment variable of the `devops roadmap step review` command.

## Decisions

### Give the scanner to the phase that already creates the state, and to `run_review` on the path without a phase

`prepare_phase` gets `scanner: ReviewScanner | None = None`. When `rule_judgement(facts)` is `None` it calls `_scan_outcome(call, scanner)` and writes the result into `state/state.json`:

- `Waiting` → `waiting_reason` (and `waiting_infra=False`), the same field a CI wait uses (`review_phases.py:376-400`), so `publish_phase` reports `WAIT` through `_wait` (`review.py:970-998`) and the watch row tries the head again.
- a blocking `Judgement` → `rule_judgement` (`ReviewJudgementData` gains `scan_notes`, `review_phases.py:100-127`), so `publish` writes `needs fix` and the review without calling a model.
- notes only → a new `ReviewState.scan_notes` field (`review_phases.py:129-149`), which `publish_phase` merges into the judgement the way `_deliver_verdict` does (`review.py:1108-1109`).

`agent_phase` reads no scan state: it runs with the model key and without the App key, and the scan result is already in the state file. `run_review` keeps its `scanner` parameter and the command passes the same scanner, so the non-phased path (`roadmap_step_review.py:163-174`) behaves as the issue asks.

### Build the scanner in the command when the process runs in a cluster pod

`_scanner()` in `roadmap_step_review.py` returns `ClusterReviewScanner()` when `runs_in_cluster()` (`src/devops_cli/core/caller.py:62-64`, which reads the `KUBERNETES_SERVICE_HOST` variable that a pod always holds) and `None` otherwise. Both the `run_review` call (`:174`) and the `prepare` call (`_phase`, `:193-216`) use it. A run of the command in a pod without cluster access fails its scan through `ClusterJobError`, and the failed scan is a note of the review (see below) rather than a silent "no findings". A run on a workstation starts no Job, which keeps `devops roadmap step review` and every test free of a jobs client.

### Make the scan row's access one helper beside the infra helper

Add `_with_review_scan_access(pod_spec, template)` in `src/devops_cli/k8s/cluster_job.py` next to `_with_infra_cluster_access` (`:831-882`), called from `_with_infra_access`'s caller (`:986`) for `determined_row == ServiceRow.REVIEW`. It does what the infra helper does, on `prepare` only:

- `pod_spec["serviceAccountName"] = REVIEW_SCAN_SERVICE_ACCOUNT` (`devops-cli-review`), keeping `automountServiceAccountToken: false`;
- volumes `review-token` (projected `serviceAccountToken` of 3600 s plus `kube-root-ca.crt` `ca.crt`) and `kubeconfig` (ConfigMap `devops-cli-review-kubeconfig`), mounted read only at `/var/run/secrets/kubernetes.io/review-token` and `/etc/devops-cli/kubeconfig`, with `KUBECONFIG=/etc/devops-cli/kubeconfig/config` on `prepare`;
- volume `review-claim` from claim `roadmap-service-home` mounted at `/home/devops/.data` on `prepare`, which is where `DEVOPS_CLI_DATA_DIR` already points (`k8s/devops/runner-sizes/base/cronjob-runner.yaml:76-77`).

The claim is mounted at `/home/devops/.data` and not at `/home/devops`, so the runner's own `prepare-home` emptyDir keeps `/home/devops/.config`, `/home/devops/.ssh` and the uv cache of the other rows and the other containers unchanged, and the data directory of the pod is the claim root, as it is for the sweep Workflows that write those clones. The three new names go beside `INFRA_APPLY_SERVICE_ACCOUNT` and the `INFRA_*` names (`cluster_job.py:177-185`), which tests import.

### Path relative to the data directory, not to its parent

`ClusterReviewScanner.check_or_start` computes `rel_path = worktree.relative_to(data_dir).as_posix()` (`review.py:364` today uses `data_dir.parent`). With `data_dir` the claim root, the path is `roadmap/<owner>/<name>/scan-worktrees/<short>`, `launch_scan` names it `/repo/roadmap/...` (`job_launcher.py:243-249`), and that path exists in the scan pod because the claim is mounted at `/repo`. It also reuses the clone the sweep keeps at `roadmap/<owner>/<name>/clone`, which is what the daily `review-data` loop reads for the lockfiles (`workflowtemplate-review-data.yaml:52`), so the osv-scanner database is fetched for the tree the scan reads.

### Report a failed Job and a gap as scan notes

`ScanStatus` gains `failed: bool = False`, `failure: str = ""` and `notes: tuple[str, ...] = ()`:

- a listed Job with `state is JobState.FAILED` (`src/devops_cli/k8s/cluster_job_api.py:113-118`) gives `failed=True` and the `reason` and `message` of its `Failed` condition (`:126-129`); the pod log is not read, because a failed Job may have no finding line at all;
- the scan pod prints one `DEVOPS_CLI_SCAN_STATES=` JSON line beside `DEVOPS_CLI_SCAN_FINDINGS=` (`src/devops_cli/commands/review.py:694-697`), built by a new `emit_scan_states_line(results)` from `ReviewResult.static_analyzers` (`src/devops_cli/ai/review_schema.py:1074`) and the reasons of the pipeline (`src/devops_cli/ai/review/runner.py:1367-1374` copies them from `orchestrator.static_analyzer_reasons` onto a new `ReviewResult.static_analyzer_reasons` field), for each analyzer whose state is not `ran` and not `no files`.

`parse_scan_findings_log` becomes `parse_scan_log(log_text) -> tuple[tuple[ScanFinding, ...], tuple[str, ...]]` and `_scan_outcome` turns `failed` and each note into a line of the scan notes, with the same `EVIDENCE_LINES` cut as `advisory` (`review.py:1085`). A failed Job or a gap is never an empty finding list that reads as a clean scan, because the note names the Job or the analyzer in the review text (`review.py:783-784` and `:811-812`).

## Rejected alternatives

- **Pass a scanner to `run_review` at `roadmap_step_review.py:174` only.** Rejected: it starts nothing in the cluster. The cluster Job runs the phases, because `build_job` appends `--phase` to each of the three containers (`cluster_job.py:778-781`) and `_run_in_scope` returns `prepare_phase` for `--phase prepare` (`roadmap_step_review.py:176-181`); `review_phases.py` holds no scanner (`git grep -in scanner src/devops_cli/roadmap/steps/review_phases.py` prints 0 lines).
- **Let the Service pod start the scan Job and pass the findings to the review Job.** Rejected: the Service pod and the review Job share no writable folder that carries the findings, and the Service has no channel to give them to the review other than a new command option, a new state file or ValKey. The living requirement places the launch in the `review` step ("Review step launches one scan Job per judged head and judges findings", `openspec/specs/k8s-planner-run-job/spec.md:135-140`), and `ClusterReviewScanner` already reads the Job it started.
- **Move the sweep clones below `.data/` in the claim.** Rejected: it changes the clone folder of every sweep row, of the daily `review-data` loop (`workflowtemplate-review-data.yaml:52`) and of the metrics Workflow (`workflowtemplate-roadmap-metrics.yaml`), for a path that one subtraction fixes.
- **Keep the relative path from `data_dir.parent` and mount the claim at `/home/devops` in the scan Job.** Rejected: the scan pod would then read the claim at `/repo` from a different root than the sweep, and the template already mounts `/repo` with the data env under `/repo/.data/review-data` (`cronjob-scan-run.yaml:78-83`) that `review-data` fills; the worktree is the only path that is wrong.
- **Treat a failed scan Job or a coverage gap as "no findings".** Rejected: the issue requires both to be shown; a failed scan with no finding line is otherwise indistinguishable from a clean scan (`review.py:1080-1098` returns `None, ()` for both today).
- **Remove the scanner, the template, the `review-data` Workflow and the requirement, and record an ADR.** Rejected: the living requirement (`openspec/specs/k8s-planner-run-job/spec.md:135-140`) and ADR 0076 ask for the scan, and the parts it needs exist; removal discards them to avoid one connection.

## Risks / Trade-offs

- [The review Job pod now holds a token that can create Jobs in namespace `devops`.] → The ServiceAccount is its own (`devops-cli-review`), the Role is namespace-scoped and limited to `create`/`get`/`list` of Jobs, `get` of CronJob `devops-cli-scan-run`, `list` of pods and `get` of `pods/log`; the token is mounted on `prepare` only, as `infra-apply` does for `agent`, and policy `roadmap-service-jobs` refuses it on every other row and container.
- [The claim `roadmap-service-home` is `ReadWriteOnce` and more pods now mount it (`k8s/devops/roadmap-service/pvc.yaml`).] → The sweep Workflows and the review Job already schedule on the node of the Service (ADR 0076 records this cost); the mount is on `prepare` only and the write is one clone fetch and one worktree.
- [The scan wait makes a head wait one more review round.] → `prepare` writes the wait in `waiting_reason`, the same field a CI wait uses, so the head is due again on the next watch round; a scan Job has `activeDeadlineSeconds: 120` (`cronjob-scan-run.yaml:33`), so the wait is short.
- [A reviewer of the diff may read the new `DEVOPS_CLI_SCAN_STATES=` line as a second protocol of the scanner.] → It sits beside `DEVOPS_CLI_SCAN_FINDINGS=` (`review.py:199`, `:281-308`) and is read in the same pod log, with the same JSON shape and the same `parse_scan_log`.

## Open Questions

- Should a failed scan Job hold the verdict, for example as `WAIT` or `FAILED`, instead of a note on the review? This change shows it as a note, because the issue asks only that the review shows it and not read it as no findings, and because a head that always fails its scan would otherwise stop for a reason the scan pod gives in its log. A later issue can raise it to a stop once the scan completes in the cluster.
- Should the `review` row keep 1 CPU and 512 Mi (`k8s/devops/runner-sizes/fix-conflict/kustomization.yaml`) after the claim mount? The scan is not measured in the cluster yet; a measurement after the merge can size the row.
