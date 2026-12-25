# Proposal: #11370

## Why

`.agents/mcp_config.json` was a tracked file with the absolute path of one checkout (#11370). In a clone at another path, the `devops-cli` server of that file started in a folder that did not exist. `devops devcontainer post-start` then wrote the path of the clone, so `git status` showed a changed file that nobody edited.

## What Changes

- Git ignores `.agents/mcp_config.json`. Each container start writes it with the path of its own clone, as before.

No source code changes. The change fits one pull request, together with #11373, which changes the same step of `post-start`.

## Capabilities

### Modified Capabilities

- `devcontainer-agent-config`: a start of a clone changes no tracked file.

## Impact

- `.agents/mcp_config.json` leaves the index, and `.gitignore` names it.
- A checkout whose copy has another path than the committed one refuses the pull of this change. `git restore .agents/mcp_config.json` before the pull clears it, and the next start writes the file again.

## Feasibility

**Premise verdict:** holds

On `origin/main` `d5f4360cf`, `git grep -n '/workspaces/devops-cli' -- .agents` prints 2 lines. With the file in the index, the test `test_a_start_of_a_clone_at_another_path_changes_no_tracked_file` fails with ` M .agents/mcp_config.json`.

## Existing Tool Considered

`.gitignore` is the tool of git for a generated file. The change adds no code.
