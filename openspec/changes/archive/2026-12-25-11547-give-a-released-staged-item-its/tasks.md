# Tasks

## 1. Behavior: one work rule for a released staged item and the sweep

- [x] 1.1 In `tests/roadmap/test_roadmap_claim.py`, add a test beside `test_a_release_restores_the_status_of_an_agent_claim` (`:326-409`) for a staged Item: seed an Item with `status/ready`, seed an open plan draft on a branch that names the Item, record it in `StageRecordKey.PR` and `StageRecordKey.BRANCH` with `world.store.set_marks`, claim it as `Claimant.AGENT`, call `set_claimed_status`, then release the claim, and assert that the Item holds no owner and `status/ready` and that `require_startable` returns without raising. Add cases for the same staged Item with `status/planned` and `claim.replaced_status` Planned (assert `status/planned`), with a second open pull request whose branch names the Item (assert `status/in-progress`), and with a Ready Item whose Job stopped on the plan branch, recorded as `ImplementRecordKey.PR` and `ImplementRecordKey.BRANCH` (assert `status/ready`). Add a test for an Item that was In Progress on its plan branch before the claim (assert `status/in-progress`) a test for a run that yielded to the claim (assert `status/ready`) and a test for a stale `claim.replaced_status`. The cases run on both adapters of the `world` fixture.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_claim.py` (the staged Ready and staged Planned cases fail before task 1.3)
- [x] 1.2 In `tests/roadmap/test_roadmap_status_sync.py`, add a test for an unowned Item in In Progress whose record holds its Status and whose only open pull request is its recorded plan draft (`StageRecordKey.PR`, `StageRecordKey.BRANCH`): `released_facts` gives `pull_open` false for it, `sync_statuses` writes Ready, and with the change folder in `planned` it writes Planned. Add a case whose `ImplementRecordKey.BRANCH` is the plan branch: the sweep leaves In Progress when `ImplementRecordKey.RESULT` is empty or `drafted`, and writes Ready when it is `stopped`, `yielded` or `skipped`. Add a Ready and a Planned Item with that record: the sweep leaves both. Keep `test_a_sweep_leaves_a_staged_item_whose_plan_draft_is_open` (`:746-776`) as it is.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_status_sync.py` (the two repair cases fail before task 1.3)
- [x] 1.3 In `src/devops_cli/roadmap/status_sync.py`, rename `_work_is_open` (`:275-283`) to `work_is_open`, add the name to `__all__`, and replace the Status gate at `:278` with the condition that the recorded plan draft counts as work when the Status is In Review, or when it is In Progress, `ImplementRecordKey.BRANCH` is the branch of the plan and `ImplementRecordKey.RESULT` names no end without a delivery. Add the keyword `status` for the release. Update the call in `_sync_one` (`:293-298`), the docstring of the rule, and the module text at `:28-30`. Send no request from the rule.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_status_sync.py`
- [x] 1.4 In `src/devops_cli/roadmap/claim.py`, import `work_is_open` from `devops_cli.roadmap.status_sync` in the existing import (`:42`) and replace the `pull_open` expression of `released_facts` (`:180`) with `work_is_open(item, store.open_pulls(), status=replaced)`. Clear `claim.replaced_status` in `apply_claim` for a new agent claim. Keep the other facts of `released_facts` as they are, and name the shared rule in its docstring.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_claim.py tests/roadmap/test_roadmap_status_sync.py`

## 2. Documents: state the plan draft rule of the release

- [x] 2.1 In `docs/ROADMAP_WORKFLOW.md`, change the release row at `:138` and the sentence at `:143` so that they say an open pull request works on the Item by the rule of the Status sweep, and that the recorded plan draft of a staged Item is no work on the Item unless the Item holds In Review, or holds In Progress and its last implement run works on the plan branch or ended with its draft there. Write in ASD-STE100.
  - Verification: `$ uv run devops docs check`
- [x] 2.2 Run the Markdown linter over the edited document.
  - Verification: `$ uv run pre-commit run rumdl-check --all-files`
- [x] 2.3 Confirm that the change validates with the two spec deltas.
  - Verification: `$ openspec validate 11547-give-a-released-staged-item-its --strict`

## Workflow follow-up

- Archive the change after every task is ticked: `uv run devops openspec archive 11547-give-a-released-staged-item-its`.
- Pending an agent: run `uv run pytest -n 4 tests/roadmap/test_roadmap_claim.py tests/roadmap/test_roadmap_status_sync.py` and post in one comment on #11547 the result of the staged release tests and the sweep repair tests; all shall pass.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
