# Tasks

## 1. Name the failed hooks in the log line (behavior)

Kind: behavior. Reads: `src/devops_cli/roadmap/phases/agent.py`,
`src/devops_cli/lang/en/messages.py`, `tests/roadmap/phases/test_roadmap_phase_agent.py`. Changes:
`tests/roadmap/phases/test_roadmap_phase_agent.py`,
`src/devops_cli/roadmap/phases/agent.py`, `src/devops_cli/lang/en/messages.py`.

- [ ] 1.1 Add the failing tests in `tests/roadmap/phases/test_roadmap_phase_agent.py`.
  `test_a_failed_hook_line_names_each_failed_hook_and_its_exit_code` gives `_hooks_failure` the
  `Hooks` fake with `failing=(1,)` and the sample output of design D1 (the passing line and the
  two failed `- hook id:` / `- exit code:` blocks), and asserts that the printed line is
  `agent: the hooks of the stage pre-commit exited 1: hook-first (1), hook-second (1)` and holds
  neither `hook-pass` nor any other hook output text.
  `test_a_passing_hook_line_is_unchanged` calls `_hooks_failure` with passing hooks and asserts that
  the printed lines are `agent: the hooks of the stage pre-commit exited 0` and
  `agent: the hooks of the stage pre-push exited 0`; it also asserts that `_failed_hooks` returns no
  pair for a verbose passed hook output that holds `- hook id: hook-pass` and no `- exit code:`
  line. On the base, the failed line has no hook list and `_failed_hooks` does not exist.
  `test_a_modified_files_hook_does_not_take_an_exit_code_from_hook_output` gives `_failed_hooks`
  the output of a modified-files hook (`- hook id: hook-modified`,
  `- files were modified by this hook`, an empty line, then hook output that starts with
  `- exit code: 2`) and asserts that it returns no pair. It also checks that a `- duration:` line
  between `- hook id:` and `- exit code:` still gives the pair.
  `test_a_hook_output_that_prints_hook_lines_adds_no_hook` gives `_failed_hooks` a failed hook
  block for `hook-first` with exit code 1, a blank line, then hook output that holds
  `- hook id: hook-output` and `- exit code: 7`, and asserts that it returns
  `(("hook-first", 1),)`. It also gives the output of a modified-files hook whose hook output holds
  the same two lines and asserts that it returns no pair.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/phases/test_roadmap_phase_agent.py`
- [ ] 1.2 Implement design D1 and D2. Add `_failed_hooks()` to
  `src/devops_cli/roadmap/phases/agent.py` with the failed status line anchor of D1, compute the
  suffix in `_hooks_failure()` at line 354, and change `agent_hooks_ran` at
  `src/devops_cli/lang/en/messages.py:3746` to hold `{hooks}`. Run
  `uv run devops docs generate` and commit any regenerated documentation.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/phases/test_roadmap_phase_agent.py`
  - Verification: `$ uv run mypy --python-version 3.15 --strict src/devops_cli/roadmap/phases/agent.py`
  - Verification: `$ uv run devops docs generate && uv run devops docs check`

## 2. State the gate facts in the repair request (behavior)

Kind: behavior. Reads: `src/devops_cli/lang/en/messages.py`,
`tests/roadmap/phases/test_roadmap_phase_agent.py`. Changes:
`tests/roadmap/phases/test_roadmap_phase_agent.py`, `src/devops_cli/lang/en/messages.py`.

- [ ] 2.1 Add the failing test
  `test_the_repair_request_names_the_default_branch_config_and_the_untracked_file_cause` in
  `tests/roadmap/phases/test_roadmap_phase_agent.py`. It runs one failed hook with a repair round
  left, as `test_a_failed_hook_goes_back_to_the_same_conversation` does, reads `_prompts(script)`,
  and asserts that the request names `.pre-commit-config.yaml`, the default branch and that an edit
  of the file does not repair the failure, and that it names `git reset --hard`,
  `root-untracked-files` and the instruction to remove a file that no commit holds when a hook
  names it. On the base, the request lacks both facts.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/phases/test_roadmap_phase_agent.py`
- [ ] 2.2 Change `agent_repair_request` at `src/devops_cli/lang/en/messages.py:3752-3755` to the
  text of design D3. Run `uv run devops docs generate` and commit any regenerated documentation.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/phases/test_roadmap_phase_agent.py`
  - Verification: `$ uv run devops docs generate && uv run devops docs check`

## 3. Integration checks

Kind: other. Reads: the changed files. Changes: none.

- [ ] 3.1 Run the focused tests, the lint target and the strict OpenSpec validation.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/phases/test_roadmap_phase_agent.py`
  - Verification: `$ make lint`
  - Verification: `$ openspec validate 11296-name-the-failed-hook-of-an --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 11296-name-the-failed-hook-of-an` after every task is ticked and the checks pass.
- Pending an agent: after the merge and release, run `uv run devops k8s logs --query '{namespace="devops", container="agent"} |= "agent: the hooks of the stage pre-commit"' --since 7d --limit 1000` (the Loki query of #11296 in the 7-day retention window) and post in one comment on #11296 that each returned line for the stage `pre-commit` with a status that is not 0 names a failed hook and its exit code.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
