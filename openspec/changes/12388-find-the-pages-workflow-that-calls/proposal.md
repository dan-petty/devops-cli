# Proposal

## Why

Issue #12388: the daily `pages-health` check does not recognise a GitHub Pages workflow that calls a shared workflow. `_discover_workflows` (`src/devops_cli/roadmap/steps/pages_health.py:319`) marks a workflow as a deploy workflow only when its file holds the text `actions/deploy-pages`. A caller workflow holds one job with `uses: dan-petty/github-workflows/.github/workflows/pages.yml@<commit>`; the deploy action is in the shared file. Four of the five repositories that the issue read from GitHub on 2027-01-01 hold their Pages workflow in this form and none of them is recognised.

Two faults follow:

- **False stale finding.** With no deploy workflow, `_check_stale_deploy` (`pages_health.py:541`) falls back to the `source` field of the Pages settings. That field has no effect when `build_type` is `workflow`, so the newest commit of `main` counts as a site commit and the step reports `stale-pages-deploy` for a current site, as it did for `danielpetty.com` on 2027-01-01.
- **Missed failed deploy.** `_check_workflow_run_failures` (`pages_health.py:499`) reads the latest run of each recognised deploy workflow only. With no recognised workflow it reads nothing, so a failed deploy gives no `failed-deploy-workflow` finding.

## What Changes

- Count a workflow as a deploy workflow when its file holds `actions/deploy-pages`, or when its top level or one of its jobs grants `pages: write`. GitHub requires that permission for the deploy, and a caller workflow must grant it to the shared workflow.
- With `build_type: workflow`, never use the `source` field of the Pages settings. When no deploy workflow is recognised, give no stale finding. With `build_type: legacy` and no deploy workflow, keep the `source` branch and path.
- Compare the live build with the newest commit of each path filter of a recognised caller workflow, and read the latest run of a recognised caller workflow.
- No command, option, setting or message changes. No dependency is added; PyYAML (`yaml.safe_load`, `pages_health.py:258`) already parses each workflow file.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `github-pages`: the deploy-workflow discovery rule counts a caller workflow with `pages: write`, and the stale and failed-run checks cover caller workflows and the `workflow` build type.

## Impact

- `src/devops_cli/roadmap/steps/pages_health.py`.
- `tests/roadmap/steps/test_roadmap_step_pages_health.py`.
- A repository whose Pages workflow calls a shared workflow now yields `pages:deploy` findings for a failed or stale deploy, and no longer yields a `stale-pages-deploy` finding only because its default branch moved outside the path filter.

## Feasibility

**Premise verdict:** holds

- Confirmed in the source with `uv run devops --version` (`devops-cli 0.461.10`) and line reads at commit `bd9dc9846`. `_discover_workflows` sets `uses_deploy_pages=_DEPLOY_PAGES_ACTION in text` (`src/devops_cli/roadmap/steps/pages_health.py:319`) and `_DEPLOY_PAGES_ACTION` is `actions/deploy-pages` (`pages_health.py:73`). `_audit_pages_health` filters deploy workflows on that one field (`pages_health.py:866`).
- `_check_stale_deploy` (`pages_health.py:531`) chooses `source_path` and `source_branch` whenever `deploy_workflows` is empty (`pages_health.py:541` to `pages_health.py:546`), with no test of `build_type`. `_check_workflow_run_failures` (`pages_health.py:499`) loops over `deploy_workflows` only.
- PyYAML is imported at `pages_health.py:32`, and `_extract_push_paths` (`pages_health.py:254`) already parses a workflow file with `yaml.safe_load`, including the boolean key that PyYAML gives to `on`.
- The GitHub state of 2027-01-01 in the issue body records four caller workflows that `pages-health` did not recognise and two false `stale-pages-deploy` findings. The acceptance criteria are reachable offline with the existing `github_api` fake and `run_pages_health`; no cluster, metric store or provider account is needed.
- Fit: one pull request.

## Existing Tool Considered

The alternatives check of 2027-01-01 in the issue body records the verdict `none`: no open, maintained tool or library covers detection of a GitHub Actions caller workflow for Pages. The fix is about 30 changed lines in the project's own rule, and PyYAML already parses each workflow file there, so no dependency and no tool are added. Cost to build and keep: about 1,500 tokens and under 1 hour.

Internal code that this change deletes: none. The change adds helpers in `pages_health.py` and adds a `build_type` argument to `_check_stale_deploy`.

Tests left out: a new test for `build_type: legacy` with the `source` branch, because the existing test `test_legacy_only_build_reads_pages_builds_and_uses_source_path` (`tests/roadmap/steps/test_roadmap_step_pages_health.py:220`) already covers it and no fault of the base makes a second test fail. The tasks run that test with the new tests.
