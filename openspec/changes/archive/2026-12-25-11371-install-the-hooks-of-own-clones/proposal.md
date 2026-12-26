# Proposal: #11371

## Why

A clone under `repos/` got no git hooks (#11371). `devops devcontainer post-start` installed them only in the workspace folder. So a clone committed and pushed with none of the pre-commit, commit-msg and pre-push checks until a person installed the hooks, and nothing reported it.

## What Changes

- `post-start` runs its hook step also for each own clone under `repos.base_dir` that lacks a hook type of its `default_install_hook_types`.
- A clone is own when its origin is in `github.default_org` or in `pr.merge.agent_repositories`. The output names each other clone with a `.pre-commit-config.yaml` as skipped.
- A clone that fails gives a warning with its name, and the step goes on.

The change fits one pull request.

## Capabilities

### New Capabilities

- `workspace-clone-hooks`: the git hooks of the clones of a workspace.

## Impact

- Source: the new module `src/devops_cli/devcontainer/own_clones.py`, `src/devops_cli/commands/devcontainer.py` and the plan of `post-start --dry-run`.
- `devops repos clone` does not change. A new clone gets its hooks at the next container start.

## Feasibility

**Premise verdict:** holds

- On `origin/main` `d5f4360cf`, step 6 of `_run_post_start_lifecycle` runs `uv run pre-commit install` with the workspace folder as its only working directory.
- In a test workspace with its own home folder, `post-start` gave two own clones their three hooks, gave a clone of another owner none, and named it.

## Existing Tool Considered

`pre-commit init-templatedir` with the git setting `init.templateDir` gives each new clone a hook. It is a global setting, so it applies also to a clone of another owner, whose hooks run its code on each commit. The step for the workspace folder exists, so the cost is the choice of the clones: about 100 lines of source.
