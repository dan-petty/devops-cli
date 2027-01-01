# Design

## Context

See proposal.md - Why. The current state that shapes the approach:

- `workflow_paths` (`src/devops_cli/roadmap/phases/publish.py:94`) normalises each code span of the whole `tasks.md` that `document_code_spans` (`src/devops_cli/roadmap/step_files.py:92`) gives and keeps the paths under `.github/workflows/`. `document_code_spans` skips a code block and reads every other inline code span of the document: a `Reads:` part, a task sentence, a `Verification:` line.
- `group_files` (`src/devops_cli/roadmap/plan_read.py:72`) reads the line `Reads: ... Changes: ...` of a group with `_READS` (`plan_read.py:27`), raises `PlanReadError` (`plan_read.py:34`) for a group with no such line, and returns `changes` as bare paths: `_spans` (`plan_read.py:53`) reads the `(new)` mark from the text after the code span.
- `parse_task_groups` (`src/devops_cli/roadmap/step_files.py:193`) gives the text of each numbered `## <n>.` section only. Text before the first group and a section that is no group, such as `## Workflow follow-up`, is in no group text.
- The one function feeds the gate of the item and the right of `publish`: `workflow_paths(read.get(tasks, ""))` at `src/devops_cli/roadmap/implement/implement.py:498`, `plan_workflows` at `src/devops_cli/roadmap/phases/publish.py:101` for `PublishTarget.workflow_paths` (`implement_phases.py:973`) and for the watch row (`watch_row.py:1354`), and `_refusals` (`publish.py:198`) for the refusal of a workflow file that the tuple does not name.

## Goals / Non-Goals

**Goals:**

- The workflow files of a plan are the files that the plan changes, and `publish` may write no other workflow file.
- One parser of the plan format: `group_files`, which the stage already reads (`src/devops_cli/roadmap/stage/stage_size.py:90`).
- The same result for a plan whose groups have no `Reads: ... Changes: ...` line, so the meaning of an older plan stays as it is.

**Non-Goals:**

- No change to `plan_workflows`, to `_refusals`, to `PublishTarget`, or to the token sets of the App.
- No new gate: the stage check keeps refusing the plans that it refuses, and this change adds no refusal for a plan whose groups have no line.
- No change of `group_files` or of `_READS`.
- No migration of the plans that exist.

## Decisions

### D1. A group with the line gives its `Changes:` part; a group without it keeps its code spans

`workflow_paths` walks the numbered groups of the plan and, for each group, takes `group_files(group.text).changes` when the line is there, and `document_code_spans(group.text)` when `group_files` raises `PlanReadError`. It normalises each candidate with `posixpath.normpath` and keeps the paths under `.github/workflows/`, as it does now.

Proof that the parser fits: `uv run python` on the line `Kind: behavior. Reads: \`CONTEXT.md\`, \`.github/workflows/example.yml\`. Changes: \`src/a.py\` (new), \`.github/workflows/other.yml\`.` gives `GroupFiles(reads=['CONTEXT.md', '.github/workflows/example.yml'], changes=['src/a.py', '.github/workflows/other.yml'], creates=['src/a.py'])`, so the `(new)` mark changes nothing.

Rejected: keep `document_code_spans` and subtract the code spans of the `Reads:` part. It reads the same line twice with two parsers, and a workflow path in a task sentence or in a verification line would still give the file, which is the fault of the issue.

Rejected: `group_files` only, with no fallback. The census of the issue (its data, not a count of this change) gives 16 of the 35 plans that name a workflow file from 2026-12-11 to 2027-01-01 with no `Reads: ... Changes: ...` line, and 14 of those 16 changed a workflow file. Dropping the fallback removes `workflows: write` for those merged plans, so `publish` refuses a change that the plan names, and no merge unblocks it.

### D2. Text outside the numbered groups names a file only for a plan that has no group

`parse_task_groups` gives only the numbered `## <n>.` sections, so the intro of a `tasks.md`, `## Criteria` and `## Workflow follow-up` fall out of the walk. When the plan has no numbered group at all, `workflow_paths` reads `document_code_spans(tasks)`, which is the rule of today.

Rejected: count the text outside the groups with the code-span rule also when the plan has groups. Then a plan whose groups all have the line and change no workflow file still names a workflow file when its `## Workflow follow-up` or its intro holds a code span, against the first acceptance criterion of the issue. The consequence for an older plan is smaller or equal: its named workflow files can only go away, never grow.

### D3. The right of `publish` stays with the one function and never grows

The hold of the item, the G1 mark of the watch row, the token request and the refusal of `_refusals` (`publish.py:214`) all read `workflow_paths`. The change edits that one function and leaves each caller as it is, so the gate and the right move together and a patch that changes a workflow file which the merged plan does not name is still refused.

`Changes:` is the only source of a group with the line, so a plan that reads a workflow file gives no `workflows: write` and no permission to write the file. A plan whose groups have no line gives what it gives today.

### D4. The rule of the plan format goes to `rules.tasks` of `openspec/config.yaml`

`openspec instructions tasks` prints the rules of `openspec/config.yaml` (`uv run openspec instructions tasks --change <name>` shows them), so a plan writer reads the new rule in the same place that already asks for a `Kind:` line and a `Verification:` line. The rule asks for the line in a group that names a workflow file: `Changes:` names the files that the group changes, `Reads:` names the others.

No spec delta and no test cover that text: no program reads it back and no test asserts the text of a config file (docs/TESTING.md, "Which change gets a test"). The proof is the output of that command.

### D5. Where the rule is stated elsewhere

The six capabilities that say "names a workflow file" name the rule once, in the two new requirements "Workflow files of a plan follow the Changes line" and "A group with no Changes line keeps its code spans" of `roadmap-implement-job/selection`, and point to them. `roadmap-due-jobs` and `github-app-identity` read the fact `plan_names_workflow` and `PublishTarget.workflow_paths`, so their clause names the function that gives the fact (`openspec/specs/github-app-identity/spec.md:214`). `roadmap-phases` and `roadmap-fix-checks` keep one scenario each that says a code span of the merged `tasks.md` names a workflow file; the change modifies each scenario to read by that one rule.

The two documents that explain the hold, `docs/ROADMAP_WORKFLOW.md` (the note on the table, the row of step 3, the list of gates and the bullet of the staged rule) and `docs/roadmap/implement.md` (the paragraph of the job that leaves an item out, and step 3 of the job), state the same rule in one sentence each. `docs/adr/0049-roadmap-jobs-run-in-pods-and-due-jobs-names-due-work.md:93` is a dated fact of an ADR record and stays as it is.

### D6. The tests double only the process edge

`workflow_paths` is a pure function, so the four tests of the scenario table call it with the text of a `tasks.md` and assert the tuple. The test of the refusal of `publish` uses the existing `StageRepo` of `tests/support/roadmap_stage.py` and the fake GitHub client of `tests/roadmap/phases/test_roadmap_phase_publish.py` (`test_the_plan_names_the_workflow_files_that_publish_may_write`, line 303), with a merged plan whose every group names the workflow file in its `Reads:` part, and asserts `PublishRefusedError` with the reason `is a workflow file that the plan does not name`. The test of the implement hold uses `store` and `staged_repo` of `tests/roadmap/implement/test_roadmap_implement_selection.py` (`test_an_open_plan_that_names_a_workflow_file_waits_for_its_merge`, line 695). No test reaches a network.

Texts of the tests that name a workflow file:

- `WORKFLOW_TASKS` (`tests/roadmap/implement/test_roadmap_implement_selection.py:688`) replaces a task sentence of group 1, and the `tasks.md` of the fixture has the line at group 1 (`TASKS`, `tests/support/roadmap_implement.py:82`). The workflow file moves into the `Changes:` part of that line, so the two tests that read the fixture keep their fault.
- The texts of `tests/roadmap/implement/test_roadmap_implement_phases.py:605` and `:639` have no numbered group, so `parse_task_groups` gives no group, the code-span rule gives the file and both stay as they are. The existing test of `tests/roadmap/phases/test_roadmap_phase_publish.py:303` has no numbered group either.

## Risks / Trade-offs

- [A group whose line is quoted inside a code block, and which has no line of its own, is read by `group_files`] → `_READS` searches the text of the group and a code block is part of that text, so such a group names the files of the quoted line. A plan that quotes the line of another plan in a code block and has no line of its own is rare, and the rule of D4 asks for the line. A limit of `group_files` to the text outside a code block is a change of `plan_read.py` that this issue does not ask for; it is the open question below.
- [A plan that a person writes without the line still gets a hold from a code span] → It keeps the rule of today, by the acceptance criterion of the issue. The rule of D4 asks for the line, so the next plan of the Service carries it.

## Open Questions

- Should `_READS` of `plan_read.py` skip a fenced code block, so that a quoted line names no file? No plan of the Service quotes such a line today; the change keeps `group_files` as it is.
- Should the stage check refuse a plan that names a workflow file and has no `Reads: ... Changes: ...` line? The issue asks only for the rule of `openspec/config.yaml`; the 26 plans of 2026-12-26 to 2027-01-01 with no line keep the code-span rule, and a check would hold a plan of a person.
