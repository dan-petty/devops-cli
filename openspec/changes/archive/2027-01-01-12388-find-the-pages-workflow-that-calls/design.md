# Design

## Context

See proposal.md - Why. The current state that shapes the approach:

- `_WorkflowInfo` holds `uses_deploy_pages` (`src/devops_cli/roadmap/steps/pages_health.py:99`), set in `_discover_workflows` from `_DEPLOY_PAGES_ACTION in text` (`pages_health.py:319`). `_audit_pages_health` filters workflows on that field (`pages_health.py:866`).
- `_extract_push_paths` (`pages_health.py:254`) parses the workflow file with `yaml.safe_load`, reads `on.push.paths` and handles PyYAML's boolean key `True` for an unquoted `on:`.
- `_check_stale_deploy` (`pages_health.py:531`) uses the push paths of every deploy workflow when `deploy_workflows` is not empty, and otherwise uses `source_path` and `source_branch` (`pages_health.py:541` to `pages_health.py:546`). It receives no `build_type`.
- `_check_workflow_run_failures` (`pages_health.py:499`) reads `/repos/{repo}/actions/workflows/{wf.name}/runs?per_page=1` for each deploy workflow.
- The token of the step holds `contents: read` and `pages: read` for the repository that the step audits (`CONST_GITHUB_APP_PAGES_HEALTH_TOKEN_PERMISSIONS`, `src/devops_cli/config/constants.py:1856`), not a read of another repository.

## Goals / Non-Goals

**Goals:**

- Recognise a caller workflow from its own file, without a request to another repository.
- Keep the `source` fallback only for `build_type: legacy`.
- Cover all four acceptance criteria with one test per fault of the base.

**Non-Goals:**

- No read of a called shared workflow file.
- No handling of `paths-ignore`, `on.pull_request`, branch filters or other trigger forms that the check does not read today.
- No change to `_check_deploy_paths` beyond the wider set of deploy workflows.

## Decisions

### D1. Recognise a workflow by `actions/deploy-pages` or `pages: write`

`_discover_workflows` parses the workflow file once. The parsed document gives the push paths and a new predicate: a workflow is a deploy workflow when the text holds `actions/deploy-pages`, or when the mapping of its top-level `permissions` or the mapping of `permissions` of one of its `jobs` has `pages` equal to `write`. GitHub requires `pages: write` for a Pages deploy, and a caller workflow must grant it to the shared workflow (`https://github.com/actions/deploy-pages#security-considerations`). The field `uses_deploy_pages` of `_WorkflowInfo` becomes `deploys_pages`, because the caller does not name the action itself.

Sample source: https://github.com/actions/deploy-pages#security-considerations

The first test uses a job with `permissions: {pages: write, id-token: write}` and `uses: dan-petty/github-workflows/.github/workflows/pages.yml@abc1234`, with no `actions/deploy-pages` text in the file.

Rejected: read the called shared workflow file from its repository at the pinned commit and search it for `actions/deploy-pages`. It needs a read of a second repository through `GET /repos/{repo}/contents/...` (`pages_health.py:287`), while the step token asks for permissions on the audited repository only (`src/devops_cli/config/constants.py:1856`); the read also fails when the token cannot see the pinned commit, and the caller must still grant `pages: write` for the deploy to succeed.

Rejected: count a workflow as a caller when its jobs hold a `uses` key. A reusable workflow that does not deploy Pages has such a key too, so the check would read runs and push paths of unrelated callers.

### D2. The stale check ignores `source` for `build_type: workflow`

`_check_stale_deploy` takes `build_type`. When no deploy workflow is recognised, it returns `None` unless `build_type` is `legacy`; only then it uses `source_path` and `source_branch`. When deploy workflows exist, it uses their push paths as today. `_check_deploy_health` passes `build_type` through (`pages_health.py:597`).

Rejected: keep the `source` fallback for `build_type: workflow` and only suppress the finding when `source` is absent. With `build_type: workflow`, GitHub leaves `source` at its old value (`main` and `/`), so the false finding of `danielpetty.com` stays.

### D3. Failed runs of a caller workflow use the existing run check

`_check_workflow_run_failures` already reads `/repos/{repo}/actions/workflows/{wf.name}/runs?per_page=1` and reports `failed-deploy-workflow` at `wf.path`. A recognised caller enters `deploy_workflows`, so the existing loop reads its latest run with no second path. A failed run of the job with `uses:` is reported with the caller file path.

Rejected: list runs of the called workflow file. GitHub lists runs of a reusable workflow under its caller, and the run route of the caller holds the latest run of that workflow.

### D4. Tests exercise the public step with the existing GitHub fake

The four new tests in `tests/roadmap/steps/test_roadmap_step_pages_health.py` call `run_pages_health` with the `github_api` fake, `_route_workflows`, `_route_clean_site` and `_allow_lychee`. Each test routes the `commits?sha=main&per_page=5` read with a newer commit so that the base gives a stale finding, and asserts the `pages:deploy` group or its absence. No test imports a private helper.

## Risks / Trade-offs

- [A workflow grants `permissions: write-all`, which GitHub treats as write access to every scope including Pages] → The predicate reads only an explicit mapping `pages: write`, as the issue's rule states, so such a workflow stays unrecognised and keeps today's result. D5 tracks whether to widen it.
- [A top-level `permissions` of `pages: write` with a job that narrows `pages: none`] → The workflow still grants `pages: write` at top level and the caller action needs it; the conservative match can only add a workflow that names Pages permission, not drop a deploy workflow.
- [A malformed workflow YAML or a `permissions` value that is a string or list] → The parser guards each shape with `isinstance` and returns no grant, as `_extract_push_paths` returns no paths for invalid YAML.

## Open Questions

- Should a workflow with `permissions: write-all` count as a workflow that grants `pages: write`? GitHub documents `write-all` as write access to all scopes; the rule of the issue names only the explicit `pages: write` pair. Until a follow-up decides, such a workflow is not recognised.
