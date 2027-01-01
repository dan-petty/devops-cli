# Tasks

## 1. Default call timeout of an intake proposal (behavior)

- [x] 1.1 Change the expected defaults in `tests/roadmap/intake/test_roadmap_intake_model_reply.py`: in `test_intake_time_limit_defaults` (line 211) the expected tuple becomes `(110, 2, 2, 120)` and its docstring names `call_timeout_s=110`. The test fails in this step because `DEFAULT_ROADMAP_INTAKE_CALL_TIMEOUT_S` is still 45.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/intake/test_roadmap_intake_model_reply.py` fails only in `test_intake_time_limit_defaults`
- [x] 1.2 Set `DEFAULT_ROADMAP_INTAKE_CALL_TIMEOUT_S: int = 110` in `src/devops_cli/config/defaults.py` (line 941), and write the reason in the comment above it: the limit is for a call that hangs, and not for a slow answer of the slower local model server, which needs up to 110 seconds. Leave `DEFAULT_ROADMAP_INTAKE_TOTAL_TIMEOUT_S` at 120 and `RoadmapIntakeConfig.call_timeout_s` in `src/devops_cli/config/settings.py` unchanged, which takes its default from the constant.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/intake/test_roadmap_intake_model_reply.py`
- [x] 1.3 Confirm that a timed-out proposal still fails with the error that names `propose` and makes no second call, by the test that already proves it: `test_proposal_timeout_names_propose_phase` in the same file (line 245) asserts `propose` in the message and one client call. Change no code for it.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/intake/test_roadmap_intake_model_reply.py -k timeout`

## 2. Settings reference (documents)

- [x] 2.1 Regenerate the generated documents so `docs/CONFIGURATION.md` and `docs/ENV_VARS.md` show `intake.call_timeout_s` with the default 110 and `intake.total_timeout_s` with 120. No group edits `CHANGELOG.md`.
  - Verification: `$ uv run devops docs generate`
  - Verification: `$ uv run devops docs check`
- [x] 2.2 Check the two rows of the settings reference by hand: `git grep -n -E 'intake\.(call|total)_timeout_s' -- docs/CONFIGURATION.md` shows 110 and 120.
  - Verification: `$ uv run pre-commit run docs-check --hook-stage manual --all-files`

## Workflow follow-up

- After every task is ticked, archive the change with `uv run devops openspec archive 12389-let-intake-wait-for-the-slower`, so the requirement "Intake call and run time limits" in `openspec/specs/roadmap-intake-timing/spec.md` names 110.
- Pending an agent: run `git grep -n -E 'call_timeout_s|total_timeout_s' -- openspec/specs/roadmap-intake-timing/spec.md docs/CONFIGURATION.md` after the merge and post the lines that show `call_timeout_s` 110 and `total_timeout_s` 120 in one comment on the item, with the line `<!-- devops-roadmap-agent-result -->`.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
