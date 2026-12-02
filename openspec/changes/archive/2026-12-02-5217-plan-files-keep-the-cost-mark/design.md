# Design

## Decisions

- **Write the builds-own mark as a fixed sentence, the last line of `## Existing Tool Considered`.**: The reader already parses that section with its existing-tool section read, and the absence of the line gives false with no new marker.
- **Write one `New lines:` line under the files line of a group that creates a path.**: It keeps the files line and its `(new)` mark unchanged for the other parsers of the mark, such as created_paths and group_files.
- **Give the value 1 to a created path that has no `New lines:` entry.**: It keeps each plan written before this change readable and matches the reader of today, which gives one line for each created path.
- **Remove the fixed `"builds_own": False,` entry of `file_facts`, and change `_group_facts` to keep each written estimate.**: The plan files now hold both values, so the fixed false of `src/devops_cli/roadmap/plan_read.py:712:"builds_own": False,` makes `test_no_fact_is_lost` fail for a true value and reads plan 3247 false.
- **Remove the test helper `_same_group` with its three uses.**: After the reader takes the `New lines:` line, a rendered group reads back with the written estimate, so each reader test compares against the group that the test rendered.
- **Take both fields out of `FIELDS_NOT_IN_FILES`.**: The plan files now hold both values, so the reader reports no loss for them.
- **Keep the builds-own sentence and the `New lines:` label as message constants of `src/devops_cli/lang/en/messages.py`, beside `stage_group_files`.**: The writer and the reader take one source for each text, as the files line does today.
- **Give the plan's own stage proposal a test that asserts that the stage content check returns no problem for it.**: The plan changes a gate file, so the stage check judges the plan itself and refuses it without that test.
- **State in group 1 that its writer tests fail on the base and quote the `New lines:` label as the defective text.**: The gate-defect rule of the stage writer needs a group test that states the failure on the base and holds a code span that the feasibility quotes.
- **Show that the stored plan heads still read with an offline test over the fixtures under `tests/fixtures/roadmap/plan_heads/`.**: The test runs with no network and no GitHub, so it can be a criterion of the pull request.

## Rejected alternatives

- **Keep the fixed `builds_own` false in `file_facts`.**: The property test draws both values of `builds_own` at `tests/roadmap/test_roadmap_plan_read.py:873:"builds_own": draw(st.booleans()),`, so the round trip fails for a true value and the golden plan 3247 reads false.
- **A hidden HTML comment marker for the builds-own value.**: It adds a second marker and hides the cost mark from the proposal text; the reader takes the section body as it is, as `src/devops_cli/roadmap/stage/stage_change.py:3386:{proposal.existing_tool.strip()}` shows.
- **A key in the YAML of the change folder.**: It changes the schema of the change folder and each reader of that file, which holds only the line `schema: spec-driven`.
- **The line count inside the `(new)` mark.**: It changes each parser that matches the mark: `src/devops_cli/roadmap/plan_read.py:387:def created_paths(tasks_md: str) -> list[str]:`, `src/devops_cli/roadmap/plan_read.py:400:def group_files(text: str) -> GroupFiles:` and open_plan_creates.
- **A block of front matter for each group.**: It changes the task format and needs a new parser beside the reader that takes the files of a group from one line.
- **Refuse a created path with no `New lines:` entry now.**: It refuses each plan written before this change; the reader gives the value 1 today, as `src/devops_cli/roadmap/plan_read.py:558:creates_lines={path: 1 for path in files.creates},` shows.
- **Write the value 1 into each old plan in this item.**: That migration belongs to #5218 and to the form edit of the plan rewrite module.
- **Keep both fields in `FIELDS_NOT_IN_FILES`.**: The reader would still report a loss for two values that the plan files hold, and the set holds five names today at `src/devops_cli/roadmap/plan_read.py:140:FIELDS_NOT_IN_FILES: Final[frozenset[str]] = frozenset(`.
- **An inline literal for each text in the two modules.**: Two literals can drift and break the reader; the reader already takes its mark from the message table at `src/devops_cli/lang/en/messages.py:5895:stage_group_new: str = " (new)"`.
- **Keep the helper `_same_group` in the reader test.**: The reader now gives the written estimate, so `tests/roadmap/test_roadmap_plan_read.py:def _same_group` would make `test_a_rendered_change_reads_back` fail; the estimate of 40 lines at `src/devops_cli/roadmap/plan_read.py:694:"creates_lines": dict.fromkeys(creates, 1),` shows the value that the helper drops today.
- **Read the head of each open and each recently closed plan pull request as a criterion.**: It needs live GitHub data and a person, so it cannot be an offline criterion; the stored heads live under `tests/fixtures/roadmap/plan_heads/`.
