# Proposal: #10723

## Why
An agent that works an item with `type/task` (#10722) has no defined access. The default run mode gives too much (a write token that can push code) or too little (no way to post a finding).

## What Changes
- `CONST_GITHUB_APP_TASK_TOKEN_PERMISSIONS` holds `contents: read`, `issues: write` and `pull_requests: write`, and `SERVICE_PERMISSION_SETS` lists it.
- `docs/roadmap/implement.md` names the profile.

## Capabilities
- `task-run-profile` (new).

## Impact
No behavior change until #10722 selects the profile for a `type/task` run. No App grant changes.

## Feasibility
Each level of the set is within the grant that the publish set already uses (`src/devops_cli/config/constants.py`). `token_permissions_scope` in `src/devops_cli/core/process.py` selects a set for the tokens that a scope mints. A task run pushes no file: a report is a comment or an object-store artifact (#10725).

## Existing Tool Considered
`token_permissions_scope`, the App permission sets and the checked fetch of `devops_cli.http.entry`. No new tool.
