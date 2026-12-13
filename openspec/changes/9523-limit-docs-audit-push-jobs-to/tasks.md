# Tasks

## 1. Name the docs-audit push Job by the repository only

Kind: behavior. Reads: `src/devops_cli/roadmap/steps/docs_audit.py`,
`src/devops_cli/server/routes/webhooks.py`, `src/devops_cli/roadmap/job_probe.py`,
`src/devops_cli/github/repo_ref.py`, `tests/roadmap/steps/test_roadmap_step_docs_audit.py`,
`tests/server/test_server_docs_audit_push.py`, `tests/roadmap/test_roadmap_job_probe.py`.
Changes: `src/devops_cli/roadmap/steps/docs_audit.py`,
`src/devops_cli/server/routes/webhooks.py`, `src/devops_cli/roadmap/job_probe.py`,
`tests/roadmap/steps/test_roadmap_step_docs_audit.py`,
`tests/server/test_server_docs_audit_push.py`, `tests/roadmap/test_roadmap_job_probe.py`.

- [ ] 1.1 Add the failing tests. In `tests/roadmap/steps/test_roadmap_step_docs_audit.py`, import
  `RepoRef` and `ServiceRow` from `devops_cli.github.repo_ref`, and assert that
  `docs_audit_module.docs_audit_unit(REPO).name` equals
  `RepoRef(REPO).unit_name(ServiceRow.DOCS_AUDIT, "push")`, and that
  `docs_audit_module.docs_audit_unit(REPO, head="abcdef1234567890")` raises `TypeError`. In
  `tests/server/test_server_docs_audit_push.py`, import `ClusterJobs` from
  `devops_cli.k8s.cluster_job_api`, `launch_docs_audit` from
  `devops_cli.roadmap.steps.docs_audit`, and `RepoRef` from `devops_cli.github.repo_ref`, add a
  `head: str = "abcdef1234567890"` parameter to `_post_push` and use it as `commits[0]["id"]`,
  post two default-branch pushes for `REPO` with different delivery IDs and different heads, and
  assert that the fake cluster holds one Job whose name is
  `RepoRef(REPO).unit_name(ServiceRow.DOCS_AUDIT, "push")`. Add a test that calls
  `launch_docs_audit(REPO, jobs=ClusterJobs())` twice, and assert that both calls return that
  name and the fake cluster holds one Job.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_docs_audit.py tests/server/test_server_docs_audit_push.py tests/roadmap/test_roadmap_job_probe.py`
- [ ] 1.2 Add `_PUSH_INPUT_KEY: Final[str] = "push"` near `_JOB_NAME` in
  `src/devops_cli/roadmap/steps/docs_audit.py`. Change `docs_audit_unit` to
  `docs_audit_unit(repo: str)` and set `name=ref.unit_name(ServiceRow.DOCS_AUDIT,
  _PUSH_INPUT_KEY)`. Change `launch_docs_audit` to `launch_docs_audit(repo: str, *, jobs: Any =
  None)` and set `unit = docs_audit_unit(repo)`. In
  `src/devops_cli/server/routes/webhooks.py`, delete the `head` local and call
  `launch_docs_audit(repo)`. In `src/devops_cli/roadmap/job_probe.py`, import `replace` from
  `dataclasses` and set `units[ServiceRow.DOCS_AUDIT] = replace(docs_audit_unit(repo),
  name=ref.unit_name(ServiceRow.DOCS_AUDIT, PROBE_KEY))`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_docs_audit.py tests/server/test_server_docs_audit_push.py tests/roadmap/test_roadmap_job_probe.py tests/roadmap/test_runner_unit_args.py`

## 2. Describe the push limit in the routine task page

Kind: documents. Reads: `docs/ROUTINE_TASKS.md`. Changes: `docs/ROUTINE_TASKS.md`.

- [ ] 2.1 In section 6 "Scheduled Docs Audit & Pages Health Workflows" of
  `docs/ROUTINE_TASKS.md`, state that the webhook starts a docs-audit Job only when no Job of the
  repository exists, because the Job name depends on the repository alone, and that the weekly
  CronWorkflow covers a skipped push. Keep the `--confirm` sentence.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Archive the change as the last commit of the pull request, with
  `uv run devops openspec archive 9523-limit-docs-audit-push-jobs-to`.
- Pending an agent: run `uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_docs_audit.py tests/server/test_server_docs_audit_push.py` after the merge and post the pass count, or the failing test id and its assertion, in one comment on #9523.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`), because the change
  alters paths under `src/`.
