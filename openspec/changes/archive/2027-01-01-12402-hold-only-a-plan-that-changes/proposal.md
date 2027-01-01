# Proposal

## Why

Issue #12402: `workflow_paths` (`src/devops_cli/roadmap/phases/publish.py:94`) gives the workflow files that the text of a `tasks.md` names by taking each code span of the whole document that is a path under `.github/workflows/` (`document_code_spans`, `src/devops_cli/roadmap/step_files.py:92`). A plan that only reads a workflow file, or names one in a task sentence or in test data, therefore holds the item at G1 and gives `publish` the right to write that file (#9265).

The reproduction of the issue prints the CI workflow for a plan whose one group changes `.pre-commit-config.yaml`:

```
from devops_cli.roadmap.phases.publish import workflow_paths
workflow_paths(tasks)  # ('.github/workflows/ci.yml',)
```

The plan format already carries the line that answers the question. A numbered group can have the line `Kind: ... Reads: ... Changes: ...`, and `group_files` (`src/devops_cli/roadmap/plan_read.py:72`) already reads it. The line is optional and no rule asks for it. The issue reports two items of 2027-01-01 that are held for this reason: item #12226 (its tasks name the CI workflow as a file to read and as a file that the change touches in no way) and item #12388 (its groups have no such line, which the new rule of `tasks` prevents for new plans).

## What Changes

- `workflow_paths` takes the workflow files of a plan from the `Changes:` part of the `Reads: ... Changes: ...` line of each numbered group, with `group_files` of `src/devops_cli/roadmap/plan_read.py`. A group that has no such line, and a plan with no numbered group, keep the rule of today: each code span of that text counts.
- Text outside the numbered groups counts only for a plan that has no numbered group. `parse_task_groups` (`step_files.py:193`) gives the text of the numbered `## <n>.` sections only, so the intro, the sections `## Criteria` and `## Workflow follow-up` of a plan with groups no longer name a file.
- The gate of the item and the right of `publish` keep this one function: the implement hold (`src/devops_cli/roadmap/implement/implement.py:498`), the watch row (`src/devops_cli/roadmap/watch_row.py:1354`), `plan_workflows` and `_refusals` (`publish.py:214`) read it unchanged. The right of `publish` gets smaller or stays equal, never larger.
- `openspec/config.yaml` gains a rule of `tasks`: a group that names a workflow file has the `Reads: ... Changes: ...` line, with `Changes:` for the files that the group changes and `Reads:` for the others.
- Two documents that say when a plan names a workflow file, `docs/ROADMAP_WORKFLOW.md` and `docs/roadmap/implement.md`, state what counts.
- Five tests in `tests/roadmap/phases/test_roadmap_phase_publish.py` and one in `tests/roadmap/implement/test_roadmap_implement_selection.py`. The fixture `WORKFLOW_TASKS` (`tests/roadmap/implement/test_roadmap_implement_selection.py:688`) names the workflow file in the task sentence of a group that has the line, so it moves the file into the `Changes:` part of that line. The other texts of the tests that name a workflow file have no numbered group (`tests/roadmap/implement/test_roadmap_implement_phases.py:605`, `tests/roadmap/implement/test_roadmap_implement_phases.py:639`), so the code-span rule still gives the file and they stay as they are.

No test covers the new rule of `openspec/config.yaml`: no program reads its text back, and a test of it would assert the text of a config file (docs/TESTING.md, "Which change gets a test"). Its proof is the output of `uv run openspec instructions tasks --change <name>`. No test covers the sentences of the two documents either; their proof is `uv run devops docs check`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-implement-job/selection`: the new requirements "Workflow files of a plan follow the Changes line" and "A group with no Changes line keeps its code spans", and the requirements "The job leaves out an item whose open plan names a workflow file" and "Publish reads the workflow files of the merged plan", which now state that they read that one rule and that `publish` refuses a patch that changes a workflow file named only in a `Reads:` part.
- `roadmap-watch-row`: the requirement "The watch row sends a plan that names a workflow file to G1" states that the row reads the workflow files by that one rule.
- `roadmap-due-jobs`: the requirement "A Staged plan that names a workflow file takes the G1 path" states that the fact `plan_names_workflow` follows that one rule.
- `github-app-identity`: the requirements "Publish token omits workflows write for a plan with no workflow file" and "Publish token asks workflows write for a workflow file" state that the plan names its workflow files by that one rule.
- `roadmap-phases`: the scenario "A workflow file that the plan names" of the requirement "Publish applies one patch as one commit of the bot" states that the merged `tasks.md` names the workflow file by that one rule.
- `roadmap-fix-checks`: the scenario "The workflow files of the plan" of the requirement "The repair runs as the phases prepare, agent and publish" states that the merged `tasks.md` names the workflow file by that one rule.

## Impact

- `src/devops_cli/roadmap/phases/publish.py`: `workflow_paths` and the docstrings of `workflow_paths` and `plan_workflows`.
- `openspec/config.yaml`: one more rule of `tasks`.
- `docs/ROADMAP_WORKFLOW.md` and `docs/roadmap/implement.md`: the sentences that say when a plan names a workflow file.
- `tests/roadmap/phases/test_roadmap_phase_publish.py`, `tests/roadmap/implement/test_roadmap_implement_selection.py` and `tests/roadmap/implement/test_roadmap_implement_phases.py`.
- No command, option or setting changes. The App keeps the permission set that it has, and a run asks for `workflows: write` in fewer cases.
- A plan whose groups all have the line and change no workflow file is no longer held at G1 by a workflow path in a `Reads:` part, a task sentence or a verification line. A plan whose groups have no line is decided as it was.

## Feasibility

**Premise verdict:** holds

- The reproduction of the issue runs on `main` at the scaffold commit: the snippet of the issue prints `('.github/workflows/ci.yml',)` with `uv run python`. `workflow_paths` (`publish.py:97`) reads `document_code_spans` of the whole `tasks.md`, so the code spans of the `Reads:` part and of the task sentence give the same file as the code spans of a change.
- `group_files` (`plan_read.py:72`) reads the line of a group as it is: `uv run python` on the line `Kind: behavior. Reads: \`CONTEXT.md\`, \`.github/workflows/example.yml\`. Changes: \`src/a.py\` (new), \`.github/workflows/other.yml\`.` gives `changes=['src/a.py', '.github/workflows/other.yml']` and `creates=['src/a.py']`, so the `(new)` mark needs no new parser. `_spans` (`plan_read.py:53`) reads the mark after the code span, so `changes` holds the bare path.
- `group_files` raises `PlanReadError` (`plan_read.py:34`, a `ValueError`) for a group with no such line, so the fallback needs no second regular expression.
- `parse_task_groups` (`step_files.py:193`) gives the text of each numbered `## <n>.` group only; `_headings(tokens, "h2")` gives headings at the top level, and the loop skips a heading that does not start with `<n>. `.
- The one function feeds the gate and the right of `publish`: `plan_workflows` (`publish.py:117`) and the hold of the implement job (`implement.py:498`) call `workflow_paths`, and the watch row calls `plan_workflows` (`watch_row.py:1354`). Its result reaches `PublishTarget.workflow_paths` (`implement_phases.py:973`) and `_refusals` (`publish.py:214`), which refuses each workflow path that the tuple does not name.
- `publish.py` can import `plan_read` without a cycle: `plan_read` imports `clone_git` and `step_files` only, and `uv run python -c "import devops_cli.roadmap.phases.publish"` loads both modules.
- Fit: one pull request.

## Existing Tool Considered

None. The alternatives check of the issue gives the verdict `none`: searches found Markdown and plan parsers, but no tool reads the `Reads:` and `Changes:` line of this repository's plan format to decide a hold. The change edits `workflow_paths`, a function of this repository. Cost to build and keep: about 4,000 tokens and under 2 hours.

Internal code that this change deletes: none. `workflow_paths` keeps `document_code_spans` for a group without the line and for a plan with no group, and `group_files`, whose one caller today is `src/devops_cli/roadmap/stage/stage_size.py:90`, gains a second caller.
