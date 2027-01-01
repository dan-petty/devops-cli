# Tasks

## 1. Write the failing tests for caller workflows and the workflow build type

Kind: behavior.

- [x] 1.1 In `tests/roadmap/steps/test_roadmap_step_pages_health.py`, add four tests that call `run_pages_health` with `mode="plan"`, `now=NOW` and the existing `github_api` fake, `_route_workflows`, `_route_clean_site` and `_allow_lychee`, and that fail on the base commit:
  - `test_caller_workflow_with_a_path_filter_gives_no_stale_finding`: `build_type: workflow`, `source` branch `main` and path `/`, a caller `pages.yml` with a job that holds `permissions: {pages: write, id-token: write}`, `uses: dan-petty/github-workflows/.github/workflows/pages.yml@abc1234` and `on.push.paths: ['site/**']`, and no `actions/deploy-pages` text. Route `GET /repos/REPO/actions/workflows/pages.yml/runs?per_page=1` with a `success` run, route `GET /repos/REPO/commits?path=site&per_page=5` with the live commit and an old timestamp, route `GET /repos/REPO/commits?sha=main&per_page=5` with a commit one hour before `NOW` and route `GET /repos/REPO/commits/oldsha1` with a timestamp 30 hours before `NOW`. Assert `result.groups == ()`; the base reports `pages:deploy` with `stale-pages-deploy` from the `main` read.
  - `test_caller_workflow_with_a_new_site_commit_gives_a_stale_finding`: `build_type: workflow` with no `source`, a caller `pages.yml` with top-level `permissions: {pages: write}` and `on.push.paths: ['site/**']`, a `success` run, `GET /repos/REPO/commits?path=site&per_page=5` with a commit 26 hours after the live commit, and `GET /repos/REPO/commits/oldsha1` 30 hours before `NOW`. Assert one `pages:deploy` group with one finding whose rule is `stale-pages-deploy`.
  - `test_a_failed_run_of_a_caller_workflow_gives_a_finding`: `build_type: workflow` with no `source`, a caller `pages.yml` with a job `permissions: {pages: write}`, `on.push.paths: ['site/**']` and a latest run with conclusion `failure`, and `GET /repos/REPO/commits?path=site&per_page=5` answering `[]`. Assert one `pages:deploy` group with a finding whose rule is `failed-deploy-workflow` and whose location is `.github/workflows/pages.yml`.
  - `test_workflow_build_type_without_a_deploy_workflow_gives_no_stale_finding`: `build_type: workflow`, `source` branch `main` and path `/`, a `ci.yml` workflow with neither `actions/deploy-pages` nor `pages: write`, `GET /repos/REPO/commits?sha=main&per_page=5` with a commit one hour before `NOW`, and `GET /repos/REPO/commits/oldsha1` 30 hours before `NOW`. Assert `result.groups == ()` and that no request target holds `/commits`.
  Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_pages_health.py -k "caller_workflow or workflow_build_type_without_a_deploy_workflow"`

## 2. Recognise caller workflows and stop using source for a workflow build type

Kind: behavior.

- [x] 2.1 In `src/devops_cli/roadmap/steps/pages_health.py`, add `_parse_workflow_document(workflow_text: str) -> dict[str, Any] | None` that wraps `yaml.safe_load` with the current `yaml.YAMLError` and `isinstance(parsed, dict)` guards, and make `_extract_push_paths` use it. Add `_permissions_grant_pages_write(block: Any) -> bool`, which is true when `block` is a mapping with `pages` equal to `write`, and `_grants_pages_write(parsed: dict[str, Any]) -> bool`, which is true when the top-level `permissions` or the `permissions` of any job mapping in `jobs` grants `pages: write`, with `isinstance` guards on `jobs` and each job. Rename `_WorkflowInfo.uses_deploy_pages` to `deploys_pages` and set it in `_discover_workflows` from one parsed document as `_DEPLOY_PAGES_ACTION in text or _grants_pages_write(parsed)`. Update the filter in `_audit_pages_health` to `wf.deploys_pages`.
  Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_pages_health.py -k "caller_workflow"`
- [x] 2.2 In `src/devops_cli/roadmap/steps/pages_health.py`, add a `build_type: str | None` keyword argument to `_check_stale_deploy` and pass `build_type=build_type` from `_check_deploy_health`. When `deploy_workflows` is empty, return `None` unless `build_type == _BUILD_TYPE_LEGACY`; for `legacy` keep the `source_path` and `source_branch` fallback. When deploy workflows exist, keep the current push-path comparison with no branch parameter.
  Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_pages_health.py`

## 3. Run the tests and the lint checks of the changed files

Kind: other.

- [x] 3.1 Run the pages-health test file and the static checks over the two changed files.
  Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_pages_health.py`
  Verification: `$ uv run pre-commit run --files src/devops_cli/roadmap/steps/pages_health.py tests/roadmap/steps/test_roadmap_step_pages_health.py`

## Workflow follow-up

- Pending an agent: after the merge, run `uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_pages_health.py` on `origin/main` and post the pytest summary line in one comment on #12388 that holds the line `<!-- devops-roadmap-agent-result -->`.
- Pending an agent: after the merge, run the read `uv run devops roadmap step pages-health -R dan-petty/danielpetty.com` with no `--confirm`, and post the `groups` keys in one comment on #12388 that holds the line `<!-- devops-roadmap-agent-result -->`: a current site whose newest commit is outside the path filter has no `pages:deploy` group.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
