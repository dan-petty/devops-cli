# Tasks

## 1. Name the failed hooks in the log line

Kind: behavior. Changes: `tests/roadmap/phases/test_roadmap_phase_agent.py`,
`src/devops_cli/roadmap/phases/agent.py`, `src/devops_cli/lang/en/messages.py`.

- [ ] 1.1 Add two failing tests in `tests/roadmap/phases/test_roadmap_phase_agent.py`. Both use the
  `Hooks` fake with `_run()`, and read the printed lines with `capsys`. Give the fake the parameter
  `passing_output: str = ""`, which is the output of a run with the status 0.
  - `test_a_failed_hook_line_names_each_failed_hook` has one failed run for each case. It asserts the
    complete printed line `agent: the hooks of the stage pre-commit exited 1<list>`. It also asserts
    that the repair request ends with the last 3000 characters of the output, and holds no more of
    it. The cases are:
    - one passed hook and two failed hooks: `: hook-first (1), hook-second (2)`
    - a first failed hook with more than 3000 characters of output, and a second failed hook: both
      names
    - a hook that only changed files, with the hook output `- exit code: 2`:
      `: hook-modified (files modified)`
    - a failed hook with the lines `- hook id: hook-output` and `- exit code: 7` in its output:
      `: hook-first (1)`
    - a failed block with the id `mypy[strict]`, a `- duration:` line and the exit code -9:
      `: mypy[strict] (-9)`
    - an output with no failed block: no list
  - `test_a_passing_hook_line_names_no_hook` gives each run the status 0 and a complete failed block
    as output. It asserts that the lines are `agent: the hooks of the stage pre-commit exited 0` and
    `agent: the hooks of the stage pre-push exited 0`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/phases/test_roadmap_phase_agent.py -k hook_line` (fails before task 1.2)
- [ ] 1.2 Implement D1, D2 and D3 of the design. Then run `uv run devops docs generate` and commit a
  changed document.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/phases/test_roadmap_phase_agent.py tests/roadmap/stage/test_roadmap_stage_agent_workspace.py`
  - Verification: `$ uv run mypy --python-version 3.15 --strict src/devops_cli/roadmap/phases/agent.py`
  - Verification: `$ uv run devops docs check`

## 2. State the two facts of the gate in the repair request

Kind: behavior. Changes: `tests/roadmap/phases/test_roadmap_phase_agent.py`,
`src/devops_cli/lang/en/messages.py`.

- [ ] 2.1 Add the failing test `test_the_repair_request_states_the_two_facts_of_the_gate` in
  `tests/roadmap/phases/test_roadmap_phase_agent.py`. It runs one failed hook with a repair round
  left, as `test_a_failed_hook_goes_back_to_the_same_conversation` does, and reads
  `_prompts(script)`. It asserts that the request holds these parts of D4:
  - "reads `.pre-commit-config.yaml` from the default branch" and "does not repair the failure"
  - "`git reset --hard`", "`root-untracked-files`" and "remove the file from the checkout"
  - Verification: `$ uv run pytest -n 4 tests/roadmap/phases/test_roadmap_phase_agent.py -k repair_request` (fails before task 2.2)
- [ ] 2.2 Put the sentences of D4 in `agent_repair_request`. Then run `uv run devops docs generate`
  and commit a changed document.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/phases/test_roadmap_phase_agent.py`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 11296-name-the-failed-hook-of-an` after you tick each task and the checks pass.
- Pending an agent: less than 7 days after the release that holds this change, read its time with `uv run devops gh api repos/dan-petty/devops-cli/releases/tags/<tag> --jq .published_at`. Then run `uv run devops k8s logs --query '{namespace="devops", container="agent"} |= "agent: the hooks of the stage pre-commit"' --since <minutes>m --limit 1000`, where `<minutes>` is the number of full minutes since the release. Post in one comment on #11296 that each line with a status that is not 0 names a hook. Do not count a line of a pod with an older image. List a line with the status 124 separately: that run reached its time limit, and pre-commit gave no output.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
