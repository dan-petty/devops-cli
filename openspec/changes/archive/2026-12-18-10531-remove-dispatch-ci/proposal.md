# Proposal: #10531

## Why
`devops pr update-branch --dispatch-ci` has no caller. It served `update-prs.yml`, which updated branches with `GITHUB_TOKEN` (#984). #1217 removed that workflow. No file on `main` passes the option.

## What Changes
Remove the `--dispatch-ci` option, `build_dispatch_ci_cmd`, the poll and dispatch code, their messages, help text and tests, and the two poll constants. Regenerate the generated documents.

## Capabilities
Modified capability: `pr-update` (new in this change).

## Impact
Users of `devops pr update-branch` lose an option that no caller passes. The MCP tool `pr_update_branch` loses the `dispatch_ci` input.

## Feasibility
`git grep -- '--dispatch-ci' .github` finds no caller. `src/devops_cli/commands/pr.py` and `src/devops_cli/github/branch_update.py` held the code.

## Existing Tool Considered
None. The change deletes code.
