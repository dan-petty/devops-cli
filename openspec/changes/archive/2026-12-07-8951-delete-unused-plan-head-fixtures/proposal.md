# Delete the unused plan head fixtures and a node name

## Why

Closes #8951. AGENTS.md rule 10 and `SECURITY.md` (Repository Hygiene) forbid a machine name in a committed file. The machine name of the #3785 title is in 5 test files outside the records: 4 files of a plan head fixture folder, and two lines of `tests/roadmap/test_roadmap_incident.py`. No test reads `tests/fixtures/roadmap/plan_heads/` (7 heads, 40 files) now: #8404 deleted the last readers with the stage gates and the plan reader. Two texts still name the folder: a glob of `CONST_DOCS_INVENTORY` and row AW-J6 of `docs/ROADMAP_WORKFLOW.md`.

## What Changes

- Delete the folder `tests/fixtures/roadmap/plan_heads/`.
- Remove its glob from the `record` class of `CONST_DOCS_INVENTORY` in `src/devops_cli/config/constants.py`.
- Delete row AW-J6 of `docs/ROADMAP_WORKFLOW.md`. The rule stays in force through `docs/guidelines/agentic-jobs.md`, because a rule with no row applies as the guideline says.
- In `tests/roadmap/test_roadmap_incident.py`, use `worker-1` for the node label and in the assert.
- `CHANGELOG.md` and `openspec/changes/archive/` are records and stay as they are.

## Capabilities

None. The change deletes unread fixtures and edits text, so it carries no spec delta (`skip_specs`). The title type is `refactor` because the change edits a `.py` file under `src/`.

## Impact

No behavior changes. The machine name is gone from `tests`, `src` and `docs`.

## Feasibility

`git grep -n plan_heads -- ':!openspec/changes/archive'` finds nothing after the change, `git grep -l -i -w <name> -- tests src docs` finds nothing, and `uv run pytest tests/roadmap/test_roadmap_incident.py tests/docs` and `uv run devops docs check` pass.

## Existing Tool Considered

`git rm` and a text edit do the work. #6495 rejected an automatic node-name check, because a gitleaks custom rule must hold the name, and a public repository cannot hold it.
