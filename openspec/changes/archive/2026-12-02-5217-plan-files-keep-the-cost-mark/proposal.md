# Proposal

## Why

A read plan loses the cost mark and the line estimates that the stage writer held (#5217). The plan reader gives `builds_own` false and one line for each created path, so the plan-check, plan-recheck and implement jobs judge a plan with less cost than the writer recorded. The cost rule of AGENTS.md rule 3 and the size measure can then pass a plan that failed at write time.

## What Changes

- Write `This change builds its own tool.` as the last line of `## Existing Tool Considered` of the proposal when the plan sets `builds_own` to true.
- Write one `New lines:` line under the files line of each group that creates a path, with each created path in a code span and its line estimate.
- Read `builds_own` from that last line, and remove the line from `existing_tool`.
- Read `creates_lines` from the `New lines:` line, and give the value 1 to a created path that has no entry.
- Keep both fields in `file_facts`: remove its fixed `builds_own` false, and hold `FIELDS_NOT_IN_FILES` to `summary`, `pull_request_body` and `weakened_checks`.
- Compare each reader test with the group that the test rendered, because the reader now gives the written estimate.
- State in `docs/roadmap/plan-check.md` that the figure of the plan check equals the figure of the stage job for the same group.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-stage/task-groups`: A created path line holds its estimate
- `roadmap-stage/plan-text`: The existing tool section ends with the builds-own sentence
- `roadmap-plan-check`: Write, then read, keeps each fact of the files, Plan-check measures each task group

## Impact

- Code: `src/devops_cli/lang/en/messages.py`, `src/devops_cli/roadmap/stage/stage_change.py`, `src/devops_cli/roadmap/plan_read.py`, `src/devops_cli/roadmap/plan_check.py`
- Documents: `docs/roadmap/plan-check.md`
- Tests: `tests/roadmap/stage/test_roadmap_stage_plan.py`, `tests/roadmap/stage/test_roadmap_stage_content.py`, `tests/roadmap/stage/__snapshots__/test_roadmap_stage_plan.ambr`, `tests/roadmap/test_roadmap_plan_read.py`, `tests/roadmap/test_roadmap_plan_check.py`

## Feasibility

- The probes confirm the premise, word for word: The path `src/devops_cli/roadmap/plan_read.py` is a file of the staging commit. The reader gives each created path one line, as `creates_lines={path: 1 for path in files.creates},` at `src/devops_cli/roadmap/plan_read.py:558:creates_lines={path: 1 for path in files.creates},` shows.
- The probes confirm the premise of the writer, word for word: The path `src/devops_cli/roadmap/stage/stage_change.py` is a file of the staging commit. The writer holds the default `builds_own: bool = False` at `src/devops_cli/roadmap/stage/stage_change.py:725:builds_own: bool = False`.
- read_file `src/devops_cli/roadmap/plan_read.py:558:creates_lines={path: 1 for path in files.creates},` and `src/devops_cli/roadmap/plan_read.py:575:creates_lines={path: 1 for path in files.creates},` showed that the reader gives one line to each created path.
- read_file `src/devops_cli/roadmap/plan_read.py:694:"creates_lines": dict.fromkeys(creates, 1),` showed that `_group_facts` also gives one line to each created path, so `file_facts` drops a written estimate today.
- read_file `src/devops_cli/roadmap/plan_read.py:712:"builds_own": False,` showed that `file_facts` gives a read plan the fixed value false. The review finding is a defect: this group removes that fixed entry, so `file_facts` keeps the builds-own value of the proposal.
- read_file `tests/roadmap/test_roadmap_plan_read.py:873:"builds_own": draw(st.booleans()),` showed that the property test `test_no_fact_is_lost` draws both values of `builds_own`, so the fixed false of line 712 fails that test and the golden plan 3247 reads false.
- read_file `src/devops_cli/roadmap/plan_read.py:140:FIELDS_NOT_IN_FILES: Final[frozenset[str]] = frozenset(` showed the set of five names: summary, pull_request_body, builds_own, creates_lines and weakened_checks.
- read_file `src/devops_cli/roadmap/plan_read.py:110:_READS: Final[re.Pattern[str]] = re.compile(` showed that the pattern matches the Reads and Changes line only, so a new line below it changes no parse.
- read_file `src/devops_cli/roadmap/stage/stage_change.py:3488:def group_text(index: int, group: StageGroup) -> str:` and `src/devops_cli/roadmap/stage/stage_change.py:3496:files = texts.stage_group_files.format(` showed that the writer writes no `New lines:` line under the files line of a group.
- read_file `src/devops_cli/roadmap/stage/stage_change.py:3386:{proposal.existing_tool.strip()}` showed that the section body is the stripped existing tool only, so the writer writes no builds-own sentence.
- read_file `src/devops_cli/roadmap/stage/stage_change.py:566:def _creates_have_line_estimates(self) -> Self:` showed that the writer refuses a created path with no estimate, so the writer holds a value for each created path.
- read_file `src/devops_cli/roadmap/stage/stage_change.py:144:CREATED_LINE_TOKENS: Final[int] = 32` and `src/devops_cli/roadmap/stage/stage_change.py:3727:+ sum(group.creates_lines.values()) * CREATED_LINE_TOKENS` showed the token count of each estimated line of a created path.
- read_file `src/devops_cli/roadmap/stage/stage_change.py:290:GATE_DEFECT_PATHS: Final[tuple[str, ...]] = (` holds the path of that module at its line 292, and `src/devops_cli/roadmap/stage/stage_change.py:215:_SELF_ACCEPTANCE_MARKS: Final[tuple[str, ...]] = (` holds the three marks that judge this plan itself.
- Group 1 answers both rules: its test task holds the three marks that the constant at `src/devops_cli/roadmap/stage/stage_change.py:215:_SELF_ACCEPTANCE_MARKS: Final[tuple[str, ...]] = (` names, and it holds the words fails on the base with the span `New lines:` that this feasibility quotes.
- read_file `src/devops_cli/lang/en/messages.py:5892:stage_group_files: str = "Kind: {kind}. Reads: {reads}. Changes: {changes}."` and `src/devops_cli/lang/en/messages.py:5895:stage_group_new: str = " (new)"` showed the two texts that the writer keeps.
- search_code `New lines:` found no match in the staged tree, so the new label collides with no existing text.
- search_code gave `tests/fixtures/roadmap_eval/stage/3247-a-plan-that-changes-security-md/plan.json:13:"builds_own": true,`, the golden plan 3247 that the third criterion names.
- list_files `tests/fixtures/roadmap/plan_heads` gave seven plan-head folders, and the reader test reads them offline with no network.
- search_code gave `docs/roadmap/plan-check.md:72:holds no estimate of the lines of a created file, so the command counts one line for each.` and `src/devops_cli/roadmap/plan_check.py:564:The plan holds no estimate of the lines of a created file, so a created`, the two texts that this change corrects.
- search_code `_same_group` over `tests/roadmap/test_roadmap_plan_read.py` gave the helper at line 51 and its three uses at lines 67, 160 and 529, so the review finding is a defect and group 2 corrects it: `tests/roadmap/test_roadmap_plan_read.py:def _same_group` goes away, and each of the three assertions compares with the rendered group, because `src/devops_cli/roadmap/plan_read.py:def _group_facts` now keeps the written estimate.
- The plan calls no function whose arguments need a checkout, a client or a network: read_change, render_change, group_text and file_facts take text, a set and a date.
- The replay `uv run devops roadmap eval stage --replay` needs a checkout of the repository; it sends no request.
- The verify commands add no program: `uv run devops ci test` runs the pytest and the uv of the runner image, and `uv run devops ci docs` runs the devops command. A failed run is the failure class test, which the implement job repairs. The pod sets readOnlyRootFilesystem to true and runAsNonRoot to true.
- The plan changes the stage writer, so group 1 writes the test that builds the plan's own stage proposal and asserts that the stage content check returns no problem for it.
- The Dependencies section names #5216, and the body says that it is closed as not planned and that this item no longer waits for it, so this plan needs no change from that item.

## Existing Tool Considered

The alternatives check of 2026-11-27 found no open tool that persists a builds-own cost mark or a per-path line estimate in a plan document; OpenSpec and spec-kit write their own formats. The change builds the two fields in the plan Markdown of this project: 600k tokens to build, 2 hours elapsed, and about 100k tokens to fix. Cost to keep: no work.

## Dependencies

- #5216: the Dependencies section of the item names it; the body says that it is closed as not planned and that this item no longer waits for it, so this plan needs no change from that item.
