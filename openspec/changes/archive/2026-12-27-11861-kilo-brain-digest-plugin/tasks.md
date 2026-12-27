# Tasks

## 1. The file and the plugin of Kilo

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_pull.py`, `src/devops_cli/templates/kilo_brain_digest.js.j2`, `src/devops_cli/templates/claude_settings.json.j2`, `src/devops_cli/templates/agents_hooks.json.j2`, `.claude/settings.json`, `.agents/hooks.json`, `tests/commands/test_brain_memory_pull.py`, `tests/commands/test_brain_memory_push.py`.

- [x] 1.1 Run the cases of the session hooks for the shell command of the plugin.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_memory_pull.py -k hook`
- [x] 1.2 Write `kilo.md` with the pull, and write the plugin.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_memory_pull.py`

- [x] 1.3 Run each hook with `GIT_DIR`, `GIT_WORK_TREE` and `GIT_COMMON_DIR` of another repository, and drop these variables in the three commands.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_memory_pull.py -k environment`
  - Verification: `$ cmp .agents/hooks.json src/devops_cli/templates/agents_hooks.json.j2`

## 2. The install command

Kind: behavior. Changes: `src/devops_cli/commands/brain_hooks.py`, `src/devops_cli/commands/brain.py`, `src/devops_cli/lang/en/help.py`, `tests/commands/test_brain_hooks.py`.

- [x] 2.1 Write the tests of the install, a second run, an older file, a file of the user, the removal and the dry run.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_hooks.py`
- [x] 2.2 Add `devops brain hooks install --harness kilo`.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_hooks.py`

## 3. The contract test

Kind: behavior. Changes: `tests/commands/test_brain_hooks_kilo.py`, `tests/conftest.py`, `tests/support/live_marks.py`, `pyproject.toml`, `Makefile`, `.github/workflows/ci.yml`, `src/devops_cli/roadmap/runner_tools.py`, `tests/roadmap/test_roadmap_runner_tools.py`.

- [x] 3.1 Run the plugin in the Kilo of the devtools image.
  - Verification: `$ make test-openspec`

## 4. The documents

Kind: docs. Changes: `docs/DEVCONTAINER_USAGE.md`, `docs/TESTING.md`, `SECURITY.md`, `.agents/skills/project-brain/SKILL.md` and its copies, generated references.

- [x] 4.1 Tell how to install and remove the plugin, what Kilo writes and who gets the text, and regenerate the references.
  - Verification: `$ uv run devops docs check`
  - Verification: `$ cmp .agents/skills/project-brain/SKILL.md .claude/skills/project-brain/SKILL.md`
  - Verification: `$ cmp .agents/skills/project-brain/SKILL.md .kilocode/skills/project-brain/SKILL.md`

## Workflow follow-up

- Pending a person: run `devops brain hooks install --harness kilo` on each workstation that uses Kilo, after the release.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
