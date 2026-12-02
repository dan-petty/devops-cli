# Proposal

## Why

The `Pending person:` line of `tasks.md` has no single split, so a pending-person criterion that holds a comma and no final full stop reads back cut and the stage read-back check fails the item with `plan_unreadable`. Two readers split that line in two ways. Issue #5956.

## What Changes

- The reader `read_criteria` in `src/devops_cli/roadmap/plan_read.py` becomes the one reader of the `## Criteria` section: it reads the text after `Pending person:` as one JSON object with the keys `criterion` and `reason`, and it reads the plain `{criterion}, {reason}` form when that text is no such object.
- The writer `criteria_section` in `src/devops_cli/roadmap/stage/stage_change.py` writes each pending-person criterion as `Pending person:` and one JSON object.
- The message `stage_criteria_pending` in `src/devops_cli/lang/en/messages.py` holds the new line form.
- The implement step in `src/devops_cli/roadmap/implement/implement_run.py` reads the criteria with `read_criteria` and drops `_parse_tasks_criteria`.
- The spec delta of `roadmap-stage/criteria` states the JSON bullet, the one reader and the round trip of a criterion that holds a comma.
- No document states the line form of a pending-person criterion, so the change updates no document.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-stage/criteria`: One reader reads the criteria of tasks.md, Criteria section in tasks.md, A criterion entry holds what its line holds

## Impact

- Code: `src/devops_cli/roadmap/plan_read.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/roadmap/stage/stage_change.py`, `src/devops_cli/roadmap/implement/implement_run.py`
- Tests: `tests/roadmap/test_roadmap_plan_read.py`, `tests/roadmap/stage/test_roadmap_stage_plan.py`, `tests/roadmap/implement/test_roadmap_implement_resplit.py`

## Feasibility

- The probes show that `tasks.md` is no file at the root of the staging commit: "The path `tasks.md` is no file at the root of the staging commit. These files of the commit are candidates: `openspec/changes/2162-mutation-runs-decide-which-of-the/tasks.md`, `openspec/changes/3253-map-all-issue-requirements-to-a/tasks.md`". So the issue names the criteria section of a change folder.
- The probes show that `e.g` and `json.loads` are text of a line and no deleted file: "The path `e.g` is no file of the staging commit. No commit in the history deleted or renamed it." and "The path `json.loads` is no file of the staging commit. No commit in the history deleted or renamed it." So no premise of the issue is false.
- `read_file` on `src/devops_cli/roadmap/plan_read.py` gives `def _criteria(text: str) -> list[StageCriterion]:`, and `read_file` on `src/devops_cli/roadmap/implement/implement_run.py` gives `def _parse_tasks_criteria(tasks_md: str) -> list[StageCriterion]:`, so both readers of the issue are at the staged commit.
- The first reader is `src/devops_cli/roadmap/plan_read.py:598:def _criteria(text: str) -> list[StageCriterion]:`: it takes the text after `src/devops_cli/roadmap/plan_read.py:127:_PENDING_PREFIX: Final[str] = "Pending person: "` and splits it at `src/devops_cli/roadmap/plan_read.py:604:if "., " in rest:`, else at `src/devops_cli/roadmap/plan_read.py:608:criterion, _, reason = rest.partition(", ")`.
- The second reader is `src/devops_cli/roadmap/implement/implement_run.py:502:def _parse_tasks_criteria(tasks_md: str) -> list[StageCriterion]:`, which splits at `src/devops_cli/roadmap/implement/implement_run.py:518:crit, _, reason = rest.partition(",")`, and its one call is `src/devops_cli/roadmap/implement/implement_run.py:1030:current_criteria = _parse_tasks_criteria(tasks_text)`.
- The two splits differ on the criterion of the issue: the criterion `A person runs the steps, and records the output` holds no `., `, so the plan reader cuts it to `A person runs the steps`.
- The writer is `src/devops_cli/roadmap/stage/stage_change.py:3509:def criteria_section(criteria: Sequence[StageCriterion]) -> str:`, which fills `src/devops_cli/roadmap/stage/stage_change.py:3518:texts.stage_criteria_pending.format(` from the template `src/devops_cli/lang/en/messages.py:5681:stage_criteria_pending: str = "Pending person: {criterion}, {reason}"`, whose value is `Pending person: {criterion}, {reason}`.
- The read-back check is `src/devops_cli/roadmap/plan_read.py:942:def read_back_problems(files: Mapping[str, str], proposal: StageProposal) -> list[str]:`, and the hiding of a cut entry is `src/devops_cli/roadmap/stage/stage_criteria.py:271:def _resolved(criteria: Sequence[StageCriterion], accepted: Sequence[str]) -> list[StageCriterion]:`.
- `search_code` for `Pending person` gives the old form in `tests/fixtures/roadmap/plan_heads/5182-5209df86045d/3785-find-the-source-of-the-hawk/tasks.md:24:- Pending person: Try an older kernel, and note the result.` and in `tests/roadmap/stage/test_roadmap_stage_plan.py:2746:- Pending person: Second criterion., A person decides.`, so the fallback is needed and that test must change.
- `search_code` for `_criteria(` over `src` gives only `src/devops_cli/roadmap/plan_read.py:598:def _criteria(text: str) -> list[StageCriterion]:` and `src/devops_cli/roadmap/plan_read.py:662:criteria = _criteria(files[f"{root}/{_TASKS}"])`, and no test calls it, so the rename to `read_criteria` touches one module.
- The test of group 3 drives the split of `_ItemRun`, whose body holds `store: ItemReader`, at `src/devops_cli/roadmap/implement/implement_run.py:546:class _ItemRun:`, so that call needs a checkout of a test repository as a precondition.
- Group 2 changes `src/devops_cli/roadmap/stage/stage_change.py`, which holds `class StageProposal(_Reply):` at `src/devops_cli/roadmap/stage/stage_change.py:704:class StageProposal(_Reply):` and `src/devops_cli/roadmap/stage/stage_change.py:2205:def content_problems(proposal: StageProposal, probes: Sequence[str] = ()) -> list[str]:`, so its test builds the plan's own `StageProposal` and asserts that `content_problems` gives no problem for it.
- Both commands run in the runner image: `pytest` and `devops` are runner tools of the image, so neither is `NOT_IN_RUNNER`; the pod sets `readOnlyRootFilesystem: true` and `runAsNonRoot: true`, so each run writes only under the temporary directory, and a failure of either command is the class `test`.
- The task of group 2 runs the live score `uv run devops roadmap eval stage --replay` with the score before and after the change, and this run did not check that score.
- This run called `read_file`, `search_code`, `read_issue`, `read_spec` and `list_files`, and each tool that this section names is one of those calls.

## Existing Tool Considered

No open tool covers the need: the alternatives check of the issue found no library that reads the repository's own `Pending person:` line, so the change builds its own reader and fallback at a cost of about 2k tokens to write, test and keep, and about 20 minutes of elapsed time. It deletes `_parse_tasks_criteria` at `src/devops_cli/roadmap/implement/implement_run.py:502:def _parse_tasks_criteria(tasks_md: str) -> list[StageCriterion]:`.

## Dependencies

None.
