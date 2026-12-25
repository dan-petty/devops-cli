# Design

## Decisions

- **The server starts `devops` with no path.** The image puts `/opt/devops-cli/.venv/bin` on `PATH` (`ENV PATH` of `.devcontainer/Dockerfile`). A path in the file would be wrong in a container of another image, as the path of #11370 was wrong in another clone.
- **The server has the name `devops-cli`.** In a project, the server has the name of the project. A repos workspace has no project of its own, and the server is the one of the image.
- **The origin of a clone names it.** An agent follows the text of a skill. The folder of a clone can have any name, so `get_repo_origin_name` decides: `dan-petty/devops-cli`, or the fork in `github.default_org`.
- **The links are relative.** They hold when the workspace has another path in the next container.
- **The links depend on the clones, not on `pyproject.toml`.** The folder of #11373 got a `pyproject.toml` later, and the 11 links that a person made there were broken after the clone moved. The `pyproject.toml` selects only the MCP server.
- **A git checkout gets no link.** Git ignores the clones under `repos/`. A new link shows as `?? .claude/skills/` in `git status` of the checkout, and after a commit it is broken in each other checkout. A checkout of devops-cli has the skills itself.
- **A table names the skills.** `CONST_WORKSPACE_SKILLS` holds 11 of the 12 skills of `.claude/skills`. `test_each_claude_skill_is_for_each_workspace_or_only_for_this_repository` fails for a new skill that is in neither group.
- **A repos workspace gets the files of Claude Code only.** The templates for VS Code and Kilo Code start `uv run`, which needs a project.

## Rejected alternatives

- **The path `/opt/devops-cli/.venv/bin/devops` in the file.** Rejected: `init --image` accepts an image that does not have it.
- **Copies of the skills.** Rejected: a copy stays old after a pull of the clone.
- **Each skill that the clone holds.** Rejected: `new-scaffold` writes only files of `src/devops_cli`.

## Risks / Trade-offs

- A workspace that is a git repository gets the settings and the MCP file, and no skill. Its owner can add the links and the ignore rule.
