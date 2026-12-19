# Proposal: #10723

## Why
An agent that works an item with `type/task` (#10722) has no defined access. The default run mode gives too much (a write token that can push code) or too little (no way to post a finding).

## What Changes
- `CONST_GITHUB_APP_TASK_TOKEN_PERMISSIONS` holds `contents: read`, `issues: write` and `pull_requests: write`, and `SERVICE_PERMISSION_SETS` lists it.
- `CONST_TASK_WRITE_PATHS` lists the path prefixes where a task run may add a Markdown report. It starts with `docs/research/`.
- `task_push_refused_paths` lists the paths of a push that a task run may not write.
- `docs/roadmap/implement.md` names the profile.

## Capabilities
- `task-run-profile` (new).

## Impact
No behavior change until #10722 selects the profile for a `type/task` run. No App grant changes.

## Feasibility
Each level of the set is within the grant that the publish set already uses (`src/devops_cli/config/constants.py`). `token_permissions_scope` in `src/devops_cli/core/process.py` selects a set for the tokens that a scope mints. A push of a report file needs `contents: write`, which the issue does not give the token: #10722 decides how a report file is pushed.

## Existing Tool Considered
`token_permissions_scope`, the App permission sets and the checked fetch of `devops_cli.http.entry`. No new tool.
