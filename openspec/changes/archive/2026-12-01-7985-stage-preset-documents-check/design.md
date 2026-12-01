# Design

## Decisions

- **The default branch decides the preset**: each writer and each gate reads `resolve_profile` at the staged commit, the base of a recheck or the default branch of a plan check, as the implement job does. An edit of the plan branch changes no rule.
- **One function judges a command**: the form check, the plan check and the amendment rule call `undeclared_docs_checks`, the function of the stop rule of #7983. A gate and the stop rule thus judge a command in the same way.
- **The recheck from a base reads each `Verification:` line**: a `StageProposal` holds the command of a group only. The stage agent writes `tasks.md` itself, so a documents task can hold the line, and only a check of the file finds it. The rule is on the run with a base, which judges new plans only: on an open plan, the step `fix-plan` renders the same proposal again and could not clear such a finding.
- **The selection of the implement job keeps its gates**: `_plan_reason` of `src/devops_cli/roadmap/implement/implement.py` passes no preset. The run stops an item with such a command (#7983), and a selection that leaves the item out would change that rule.
- **A parameter with the default `DEVOPS_CLI_PRESET`**: the writers and the gates take `preset`. The default keeps the callers that hold a plan of this repository, such as the replay of the stage cases. Each job path passes the resolved preset, and a test covers each writer.
- **The golden set gives its preset**: a stage case holds a commit of this repository that can be older than `.devops/roadmap.toml`, so `plan_item` takes `preset` and the case run passes `DEVOPS_CLI_PRESET`.
- **The reader keeps the documents text**: the reader cut an inline `verify that ... passes` from a documents task with no `Verification:` line. The writer puts no command in that text, so the reader takes it whole.

## Rejected alternatives

- **Remove the line from an existing plan in the mechanical rewrite**: `rewrite_plan` of `src/devops_cli/roadmap/plan_rewrite.py` writes merged plans and plan branches. A removal there makes the implement job skip a check of a merged plan, which the owner has not decided (#7985).
- **A neutral special case in the writer**: `src/devops_cli/roadmap/toolchains.py:79` already says that `neutral` has no check, and `python` and `shell` have none too.
- **Refuse each `uv run devops` command in another preset**: `is_valid_verify` of `src/devops_cli/roadmap/stage/stage_form.py` still asks for that prefix. A wider rule changes which commands a plan can hold and needs its own item.
- **Change the stop rule of #7983**: `_prove_docs_checks` of `src/devops_cli/roadmap/implement/implement_run.py` stays as it is. The stop rule is the proof for a plan that a person edits.
