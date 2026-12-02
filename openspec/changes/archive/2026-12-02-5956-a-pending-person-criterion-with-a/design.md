# Design

## Decisions

- **Write each pending-person criterion as one JSON object after `Pending person: `, with the keys `criterion` and `reason`**: The standard library quotes each comma, so the criterion and the reason keep their exact text with no escape rule of our own, and the plain line has no single split.
- **Read the criteria with one public reader, `read_criteria`, and make `read_change` call it**: Two readers split the line in two ways; the implement step then reads the same entries as the plan reader, and no private name crosses a module.
- **Keep a pending-person bullet in the plain `{criterion}, {reason}` form readable**: The recorded plan-head fixtures and the live change folders hold plain bullets, so old plans must still read with no migration.
- **Change the value of `stage_criteria_pending` in `src/devops_cli/lang/en/messages.py`, at `src/devops_cli/lang/en/messages.py:5681:stage_criteria_pending: str = "Pending person: {criterion}, {reason}"`, and keep its name**: The template has one use, in `criteria_section`, so the change touches one call site and adds no second name for the same line.
- **Stop the implement step with the class `plan_defect` and the action `wait` when `read_criteria` refuses a criteria line**: The plan is at fault, as the job treats a plan that it cannot read; a person repairs the plan and the item waits.
- **Put the reader `read_criteria` in `src/devops_cli/roadmap/plan_read.py` next to `read_change`, at `src/devops_cli/roadmap/plan_read.py:647:def read_change(files: Mapping[str, str]) -> StageProposal:`, and not in a new module**: That module reads every other section of the change folder, and a new module adds a layer and an import for one small reader.

## Rejected alternatives

- **Escape the comma in the criterion and keep one delimiter**: `src/devops_cli/roadmap/plan_read.py:604:if "., " in rest:` and `src/devops_cli/roadmap/implement/implement_run.py:518:crit, _, reason = rest.partition(",")` must then hold the same escape rule, and a text that holds the escape character needs a second rule.
- **Prefix each field with its length**: A person reads the line in the plan, and `src/devops_cli/roadmap/plan_read.py:164:def _section(text: str, title: str) -> str:` reads the criteria section as text.
- **Import the private `_criteria` in the implement step**: `src/devops_cli/roadmap/plan_read.py:598:def _criteria(text: str) -> list[StageCriterion]:` is private and has one caller, at `src/devops_cli/roadmap/plan_read.py:662:criteria = _criteria(files[f"{root}/{_TASKS}"])`, so a rename of it breaks the implement step with no test.
- **Refuse a pending-person bullet in the plain form**: `tests/fixtures/roadmap/plan_heads/5182-5209df86045d/3785-find-the-source-of-the-hawk/tasks.md:24:- Pending person: Try an older kernel, and note the result.` holds the plain form, and `tests/roadmap/test_roadmap_plan_read.py` reads the recorded plan heads.
- **Migrate the recorded plans to the JSON form once**: The plans are the record of merged pull requests and of `openspec/changes/archive/`, and `src/devops_cli/roadmap/plan_read.py:647:def read_change(files: Mapping[str, str]) -> StageProposal:` reads both forms.
- **Put the reader in a new module**: `src/devops_cli/roadmap/plan_read.py:647:def read_change(files: Mapping[str, str]) -> StageProposal:` already reads every other section of the change folder, so a new module adds a layer for one small reader.
