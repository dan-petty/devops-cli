# Tasks

## 1. Name the stage of the command in the refusal of a hook stage

- [ ] 1.1 In `tests/roadmap/refine/test_roadmap_refine_proof_commands.py`, add the three cases of the refusal text, each with the table `{"openspec-archived": frozenset({"manual"})}` passed as `hook_stages` to `unrunnable_commands`: `test_the_hook_stage_refusal_names_the_stage_of_the_command` reads `` `pre-commit run openspec-archived --hook-stage pre-push` `` and asserts `the hook does not run in the stage pre-push` and `--hook-stage manual` in the one line; `test_the_hook_stage_refusal_names_pre_commit_when_the_command_names_no_stage` reads `` `pre-commit run openspec-archived` `` and asserts `the hook does not run in the stage pre-commit`; `test_the_hook_stage_refusal_names_the_way_out_for_a_stage_that_the_change_adds` reads the same `pre-push` command and asserts `if the change adds the stage, use another command that proves the criterion, for example the command that CI runs` in the line.
  Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_proof_commands.py`
- [ ] 1.2 In `src/devops_cli/lang/en/messages.py`, add the placeholder `{stage}` to `refine_command_hook_stage` in place of the literal `pre-commit`, and add the sentence `or, if the change adds the stage, use another command that proves the criterion, for example the command that CI runs` after `Add {choices}`.
  Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_proof_commands.py`
- [ ] 1.3 In `src/devops_cli/roadmap/refine/proof_commands.py`, pass `stage=stage` to `texts.refine_command_hook_stage.format(...)` in `_precommit_findings`, with the `stage` that `_precommit_hook` returns at line 223. Keep the stage check and the `choices` of the stages of the hook as they are.
  Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_proof_commands.py`
- [ ] 1.4 Regenerate the documentation of the message catalog, because the text under `src/devops_cli/lang/` changed.
  Verification: `$ uv run devops docs generate`
- [ ] 1.5 Confirm that the change passes the static checks.
  Verification: `$ make lint`

## 2. Describe the refusal text in the refine document

- [ ] 2.1 In `docs/roadmap/refine.md`, in the sentence of the list item for `unrunnable_command` that describes a `pre-commit run <id>` command, state that the failure names the stage of the command and the stages of the hook, and that a change which adds the stage uses another command that proves the criterion, for example the command that CI runs.
  Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: run the proof-command tests after the merge with `uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_proof_commands.py`, and post in one comment on the item that the three cases of the refusal text pass; the comment holds the line `<!-- devops-roadmap-agent-result -->`.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
