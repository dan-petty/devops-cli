# Tasks

## 1. The sweep names its repository

- [x] 1.1 Write `tests/commands/test_roadmap_request_scope.py`: run `devops roadmap sweep` over a `service.repos` of two repositories (`example/one` and `example/two`) with the fake GitHub client and one due row that sends a GitHub request in its runner, following the fixtures of `tests/commands/test_roadmap_sweep_clone.py`; assert that the points that `otlp.points(GITHUB_REQUESTS_TOTAL.name)` holds name each repository with the `row` of the row, and that a request of the pass outside a row names that repository with `row` `sweep`. Run the module and confirm it fails on the base, with `repo` `other`.
  Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_request_scope.py`
- [x] 1.2 Wrap the body of `_sweep_repository` in `src/devops_cli/commands/roadmap_jobs.py:1644`, from the store to the return, in `request_scope(repo=target, row="sweep")`, as `src/devops_cli/commands/roadmap_step_docs_audit.py:77` enters its scope, and leave the row scope of `src/devops_cli/roadmap/run.py:2029` inside it.
  Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_request_scope.py tests/commands/test_roadmap_sweep_clone.py`
- [x] 1.3 Confirm that no `request_scope` call in this group names no row.
  Verification: `$ uv run pre-commit run ast-grep-scan --all-files`

## 2. Implement, resolve and split name their repository and row

- [x] 2.1 Write `tests/commands/test_roadmap_row_commands_scope.py`: run `devops roadmap implement --repo example/one --item 1`, `devops roadmap implement --repo example/one --item 1 --phase prepare --work <dir>`, `devops roadmap resolve --repo example/one` and `devops roadmap split --repo example/one` with the fakes that the existing tests of those commands use, record `request_labels()` in the faked job of each, and assert `repo` `example/one` with the rows `implement`, `implement`, `resolve` and `split`. Also run the phases `prepare` and `publish` of `devops roadmap resolve` with the arguments of their pod, which name no repository, over two repositories, and assert that each selection, write and measure names its repository. Run the module and confirm it fails on the base with `repo` `other` and `row` `other`.
  Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_row_commands_scope.py`
- [x] 2.2 Enter `request_scope(repo=target, row="implement")` beside the `repo_scope(target)` of `_implement_job` (`src/devops_cli/commands/roadmap_jobs.py:1252`) and of `_implement_phase` (`:1293`).
- [x] 2.3 Enter `request_scope(repo=target, row="resolve")` in `resolve_cmd` (`src/devops_cli/commands/roadmap_jobs.py:677`) around `_run_resolve_phase`, in `_run_resolve_inline` (`:593`) around the pass of each target of the loop at `:625`, and in `src/devops_cli/roadmap/resolve_phases.py` around the work of each repository: the loop of `prepare_resolve`, each write of `_apply_capped_proposals` and the loop of `publish_resolve`. The pods run the phases with no `--repo`, so only the last three name their repository.
- [x] 2.4 Enter `request_scope(repo=target, row="split")` in `split_cmd` (`src/devops_cli/commands/roadmap_jobs.py:787`) around the pass of each target of its loop.
  Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_row_commands_scope.py tests/commands/test_roadmap_job_repo_scope.py tests/roadmap/test_roadmap_resolve_phases.py tests/commands/test_roadmap_implement_phases.py`

## 3. The step commands review, fix-checks, fix-conflict and infra-plan name their repository and row

- [x] 3.1 Write `tests/commands/test_roadmap_step_request_scope.py`: run `devops roadmap step review --repo example/one --pull 1`, `devops roadmap step fix-checks --repo example/one --pull 1`, `devops roadmap step fix-conflict --repo example/one --pull 1`, `devops roadmap step infra-plan --repo example/one --pull 1` and the phase `publish` of `devops roadmap step infra-apply --repo example/one --pull 1`, following the fixtures of `tests/commands/test_roadmap_step_review.py`, `test_roadmap_step_fix_checks.py`, `test_roadmap_step_fix_conflict.py`, `test_roadmap_step_infra_plan.py` and `test_roadmap_step_infra_apply.py`; record `request_labels()` inside the faked step of each and assert `repo` `example/one` with the rows `review`, `fix_checks`, `fix_conflict`, `infra_plan` and `infra_apply`. Run the module and confirm it fails on the base with `repo` `other` and `row` `other`.
  Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_step_request_scope.py`
- [x] 3.2 Enter `request_scope(repo=target, row="review")` beside the `repo_scope(target)` of `_run` in `src/devops_cli/commands/roadmap_step_review.py:142`.
- [x] 3.3 Enter `request_scope(repo=target, row="fix_checks")` beside the `repo_scope(target)` of `_run` in `src/devops_cli/commands/roadmap_step_fix_checks.py:129`.
- [x] 3.4 Enter `request_scope(repo=target, row="fix_conflict")` beside the `repo_scope(target)` of `_run` in `src/devops_cli/commands/roadmap_step_fix_conflict.py:115`.
- [x] 3.5 Enter `request_scope(repo=target, row="infra_plan")` in `_run_with_result_line` (`src/devops_cli/commands/roadmap_step_infra_plan.py:70`) around the call of `_run` at `:94`, which has no repository scope today.
- [x] 3.6 Enter `request_scope(repo=repo, row="infra_apply")` in `infra_apply_cmd` (`src/devops_cli/commands/roadmap_step_infra_apply.py`) around the run with no phase and around `_run_phase`.
  Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_step_request_scope.py tests/commands/test_roadmap_step_review.py tests/commands/test_roadmap_step_fix_checks.py tests/commands/test_roadmap_step_fix_conflict.py tests/commands/test_roadmap_step_infra_plan.py tests/commands/test_roadmap_step_infra_apply.py`

## 4. The project review and the RAG ingest name their repository and row

- [x] 4.1 Write `tests/commands/test_roadmap_review_due_scope.py`: run `devops roadmap review due --repo example/one` and `devops roadmap review due --repo example/two` with the fakes of the project review tests, and assert that the requests of each `collect_due_reviews` read name the repository with `row` `project_review`. Take the arguments of the child process that a due review and a version review start, run them, and assert that the review and the publish step of the child name `example/one` too; and so does the readiness report of `devops roadmap review run --ref`. Run the module and confirm it fails on the base with `repo` `other` and `row` `other`.
  Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_review_due_scope.py`
- [x] 4.2 Enter `request_scope(repo=<repository>, row="project_review")` in `_read` of `collect_due_reviews` (`src/devops_cli/roadmap/project_review/due.py:174`) around the reads of one repository, and in `run_cmd` (`src/devops_cli/commands/roadmap_review.py:61`) around `run_review`, `publish_review` and `evaluate_repository_readiness`. `devops roadmap review due` starts `devops roadmap review run` as a child process, and a context variable of the parent does not reach it.
  Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_review_due_scope.py tests/commands/test_roadmap_review.py tests/roadmap/project_review`
- [x] 4.3 Write `tests/ai/rag/test_rag_ingest_request_scope.py`: run `devops ai rag ingest` over a `service.repos` of two repositories with the fakes of the RAG ingest tests, record `request_labels()` in the faked GitHub read of each repository, and assert each read names its repository with `row` `rag_ingest`. Run the module and confirm it fails on the base with `repo` `other` and `row` `other`.
  Verification: `$ uv run pytest -n 4 tests/ai/rag/test_rag_ingest_request_scope.py`
- [x] 4.4 Add `request_scope(repo=repo, row="rag_ingest")` to the `with (repo_scope(repo), trace_span(...))` of the pass of each repository in `run_ingest_pass` (`src/devops_cli/ai/rag/ingest.py:454`).
  Verification: `$ uv run pytest -n 4 tests/ai/rag/test_rag_ingest_request_scope.py tests/ai/rag`
- [x] 4.5 In `tests/commands/test_repos_onboard.py`, run `devops repos onboard --all --plan` over two repositories and assert that each point of `devops_cli_github_requests_total` names its repository and the row `onboard`. Enter `request_scope(repo=target, row="onboard")` around `onboard_repository` in `_run_onboard_targets` (`src/devops_cli/commands/repos.py`).
  Verification: `$ uv run pytest -n 4 tests/commands/test_repos_onboard.py`

## 5. The guard over the commands of the pod templates

- [x] 5.1 Write `tests/k8s/test_pod_command_request_scope.py` with `_manifest_commands(root)`, which resolves the `devops` command of each container of the pod templates under a directory to a Click leaf command path as `tests/k8s/test_manifest_cli_options.py` resolves options, and with `_scoped(path)`, the `ast` walk of `src/devops_cli` from the Click callback of the command to a `request_scope(repo=..., row=<constant>)` call, as `design.md` section 4 says. Hold the table `_SCOPED_ROW` of the 17 paths and the rows of `design.md`, the table `_NOT_A_ROW_POD` of the 16 paths and the reasons of `design.md`, and assert that the commands of `k8s/devops/` are exactly the two tables and that `_scoped` gives the row of each path of `_SCOPED_ROW`. Add a second test that writes a manifest in `tmp_path` that starts `devops config show` and asserts `_manifest_commands` reports it as a command with no reason, so the walk is shown to catch a command that no scope wraps.
  Verification: `$ uv run pytest -n 4 tests/k8s/test_pod_command_request_scope.py`
- [x] 5.2 Run the guard over the whole tree and confirm that it names none of the 18 commands in `_SCOPED_ROW` as unscoped, and that `uv run devops k8s lint k8s/devops` passes.
  Verification: `$ uv run pytest -n 4 tests/k8s && uv run devops k8s lint k8s/devops`

## 6. The documentation of the requests that count as other

- [x] 6.1 Write `tests/docs/test_cluster_docs_other_requests.py`: read `docs/CLUSTER.md`, find the paragraph about `devops_cli_github_requests_total`, and assert that it states that a value that no scope names is `other` and that it names `devops roadmap metrics`, `devops roadmap brain daily`, `devops roadmap eval funnel`, `devops infra drift`, `devops research sweep`, `devops mcp serve` and `devops serve`. Run it and confirm it fails on the base.
- [x] 6.2 In the paragraph of `docs/CLUSTER.md:55`, write `the repo whose work sent it` for `the repo of the worker that sent it`, and replace the sentence "Only a request outside a worker counts as `other`, and the ast-grep rule `github-request-scope-row` refuses a `request_scope` that names no row." with the sentence that `design.md` section 5 gives. Correct the description of the metric in `src/devops_cli/telemetry/instruments.py`, and run `uv run devops docs generate` for `docs/TELEMETRY.md`.
  Verification: `$ uv run pytest -n 4 tests/docs/test_cluster_docs_other_requests.py && uv run devops docs check`

## Workflow follow-up

- The 7 pod commands that this issue leaves unscoped and that send GitHub requests (`devops roadmap metrics` of #11645, `devops roadmap brain daily`, `devops roadmap eval funnel`, `devops infra drift`, `devops research sweep`, `devops mcp serve` and `devops serve`) stay in the table `_NOT_A_ROW_POD` of the guard with a reason; intake files one follow-up issue for the six commands other than `devops roadmap metrics`.
- Pending an agent after the release: read `sum by (job, repo, row) (increase(devops_cli_github_requests_total{job=~"roadmap-sweep|roadmap-resolve|devops-cli-project-review"}[24h]))` 24 hours after the release, and post the share of `repo="other"` in one comment on the item. Before this change the share was 100 %.
- Pending an agent: after the merge, run `uv run pytest -n 4 tests/k8s/test_pod_command_request_scope.py tests/commands/test_roadmap_request_scope.py` on `main` and post the pass summary in one comment on the item.
- Pending a person: review the diff in tuicr (`tuicr -r <base>..HEAD`).
