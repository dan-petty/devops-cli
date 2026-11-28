# Proposal: #7522

## Why
`devops roadmap plan-check <pr> --repo <owner/repo>` fails on cross-repository pull requests when run from another local checkout. It fetches from `origin`, resolves the base revision from `origin/<base_ref>`, and requires the check run name to equal `"Semantic PR title"` instead of accepting reusable-workflow caller prefixes such as `"PR title / Semantic PR title"`.

## What Changes
- Resolve the git fetch remote via `get_repo_origin_name(source)`: keep `"origin"` when `source`'s `origin` matches the target repository (case-insensitively), and otherwise fetch from `CONST_GITHUB_CLONE_URL.format(repo=repo)`.
- Skip `origin/{base_ref}` lookup in `_base_revision` when fetching from a non-`origin` target URL so `_base_revision` fetches the target repository's `base_sha`.
- Match both exact `"Semantic PR title"` and caller-prefixed check run names ending with `" / Semantic PR title"` in `_check_problems` and `_title_check_pending`.

## Capabilities
- `roadmap-plan-check`: Fetch from target repository URL across repositories and recognize reusable-workflow `Semantic PR title` check runs.

## Impact
- `src/devops_cli/roadmap/plan_check.py`: Cross-repo remote resolution, `_base_revision`, and title check matching.
- `tests/roadmap/test_roadmap_plan_check.py` and `tests/commands/test_roadmap_plan_check_cmd.py`: Unit and CLI regression tests.

## Feasibility
Confirmed in `src/devops_cli/roadmap/plan_check.py` lines 342, 366, 401-418, and 651.

## Existing Tool Considered
Reused `get_repo_origin_name` from `devops_cli.core.repo` and `CONST_GITHUB_CLONE_URL` from `devops_cli.config.constants`.
