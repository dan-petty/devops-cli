# Tasks

## 1. The digest files

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_pull.py`, `src/devops_cli/roadmap/brain_memory_push.py`, `src/devops_cli/roadmap/brain_status.py`, `src/devops_cli/roadmap/brain_remote.py`, `src/devops_cli/config/defaults.py`, `src/devops_cli/commands/brain_memory.py`, `src/devops_cli/commands/brain.py`, `src/devops_cli/lang/en/help.py`, `tests/commands/test_brain_memory_pull.py`, `tests/commands/test_brain_memory_push.py`, `tests/roadmap/test_roadmap_limit_classes.py`.

- [x] 1.1 Write the tests of the header, the size, a purged entry, a refusal, an outage, a full disk, the limits, old files and a missing URL.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_memory_pull.py -k "not hook"`
- [x] 1.2 Write the files with `devops brain memory pull`.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_memory_pull.py tests/commands/test_brain_memory_push.py`

## 2. The start with the stdio server

Kind: behavior. Changes: `src/devops_cli/commands/mcp.py`, `src/devops_cli/roadmap/brain_push_runs.py`, `src/devops_cli/config/settings.py`, `src/devops_cli/lang/en/messages.py`, `tests/commands/test_mcp_serve_stdio_and_sse.py`.

- [x] 2.1 Write the tests of the start: with each server, none and no file with no URL, and none for the URL of a clone.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_mcp_serve_stdio_and_sse.py`
- [x] 2.2 Start the detached pull, and list it in the dry run of the server.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_mcp_serve_stdio_and_sse.py`

## 3. The session hooks

Kind: behavior. Changes: `.claude/settings.json`, `.agents/hooks.json`, `src/devops_cli/templates/claude_settings.json.j2`, `src/devops_cli/templates/agents_hooks.json.j2`, `src/devops_cli/devcontainer/agent_files.py`, `src/devops_cli/commands/devcontainer.py`, `src/devops_cli/config/constants.py`, `tests/commands/test_devcontainer.py`, `tests/commands/test_devcontainer_agent_files.py`.

- [x] 3.1 Write the tests that run the hook lines in a checkout, a worktree, another repository, a path that had another repository or origin before, and a folder with no repository.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_memory_pull.py -k hook`
- [x] 3.2 Add the two hooks and scaffold them, and keep the machine copy of the MCP file out of git.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_devcontainer.py tests/commands/test_devcontainer_agent_files.py`
  - Verification: `$ cmp .agents/hooks.json src/devops_cli/templates/agents_hooks.json.j2`

## 4. The documents

Kind: docs. Changes: `SECURITY.md`, `CONTRIBUTING.md`, `docs/DEVCONTAINER_USAGE.md`, `docs/CLUSTER.md`, `.agents/skills/project-brain/SKILL.md` and its copies, generated references.

- [x] 4.1 State what the files hold and who reads them, and regenerate the references.
  - Verification: `$ uv run devops docs check`
  - Verification: `$ cmp .agents/skills/project-brain/SKILL.md .claude/skills/project-brain/SKILL.md`
  - Verification: `$ cmp .agents/skills/project-brain/SKILL.md .kilocode/skills/project-brain/SKILL.md`

## Workflow follow-up

- Pending an agent: add the second SessionStart group to `.claude/settings.json` of each other repository, because the scaffold keeps an existing file.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
