# Tasks

## 1. Implement prompt rules

Kind: behavior.

- [x] 1.1 Add failing tests to `tests/roadmap/phases/test_roadmap_implement_prompt.py` that assert the implement prompt forbids unmeasured values and tells the agent to leave the box empty, skip archive and name the command and error when a task needs an unreachable service
  - Verification: `$ uv run pytest -n 4 tests/roadmap/phases/test_roadmap_implement_prompt.py`
- [x] 1.2 Add the two rules to `src/devops_cli/ai/tasks/roadmap_implement.md`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/phases/test_roadmap_implement_prompt.py`

## 2. Stage prompt rules

Kind: behavior.

- [x] 2.1 Add failing tests to `tests/roadmap/stage/test_roadmap_stage_agent_workspace.py` that assert the stage prompt names the checkout, the package index and the model gateway as reachable, forbids a plan task that needs the cluster, a metric store or a provider account, requires a post-merge read as a `Pending an agent:` bullet, and returns the item when the wanted result is a live read
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_agent_workspace.py`
- [x] 2.2 Add those rules to `src/devops_cli/ai/tasks/roadmap_stage_coder.md`, then regenerate the stage prompt snapshot with `uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_agent_workspace.py --snapshot-update`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_agent_workspace.py`

## 3. Documents

Kind: other.

- [x] 3.1 Confirm the changed prompt files pass the documentation check
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: run `uv run pytest -n 4 tests/roadmap/phases/test_roadmap_implement_prompt.py tests/roadmap/stage/test_roadmap_stage_agent_workspace.py` on the merged tree and post the test result in one comment on #11561.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
