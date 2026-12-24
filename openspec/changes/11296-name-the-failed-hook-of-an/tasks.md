# Tasks

## 1. Name the failed hooks in the log line

Kind: behavior. Changes: `tests/roadmap/phases/test_roadmap_phase_agent.py`,
`src/devops_cli/roadmap/phases/agent.py`, `src/devops_cli/lang/en/messages.py`,
`src/devops_cli/config/constants.py` (one comment).

- [ ] 1.1 Add two tests in `tests/roadmap/phases/test_roadmap_phase_agent.py`. The first test fails
  before task 1.2. The second test is a guard: it passes before and after task 1.2. Both use the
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
  - Verification: `$ uv run pytest -n 4 tests/roadmap/phases/test_roadmap_phase_agent.py -k hook_line` (the first test fails before task 1.2)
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
- Pending an agent: at the earliest 1 day after the release that holds this change, run `uv run devops k8s logs --query '{namespace="devops", container="agent"} |= "agent: the hooks of the stage pre-commit" != "exited 0"' --since 7d --limit 1000 --format json`. Post in one comment on #11296 the lines of the failed runs, and that each line names a hook. For a line that names no hook, read the runner version in `image_spec` with `uv run devops prometheus query 'last_over_time(kube_pod_init_container_info{namespace="devops",container="agent",pod="<pod>"}[7d])' --format json`, where `<pod>` is the `pod` of the line. Do not count the line when that version is older than the release. List a line with the status 124 separately: that run reached its time limit, and pre-commit gave no output.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
