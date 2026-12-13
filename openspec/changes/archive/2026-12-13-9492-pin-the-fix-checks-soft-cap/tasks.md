# Tasks

## 1. Give the fix-checks soft cap a setting of its own

Kind: behavior. Reads: `src/devops_cli/roadmap/soft_cap_defaults.py`, `src/devops_cli/roadmap/soft_cap_defaults.json`, `src/devops_cli/roadmap/steps/fix_checks.py`, `src/devops_cli/config/settings.py`, `src/devops_cli/config/defaults.py`, `src/devops_cli/roadmap/phases/agent.py`, `tests/roadmap/test_roadmap_soft_cap_points.py`, `tests/roadmap/steps/test_roadmap_step_fix_checks.py`, `tests/roadmap/phases/test_roadmap_phase_agent.py`, `tests/config/test_roadmap_research_settings.py`. Changes: `src/devops_cli/roadmap/soft_cap_defaults.py`, `src/devops_cli/roadmap/steps/fix_checks.py`, `src/devops_cli/config/settings.py`, `src/devops_cli/config/defaults.py`, `tests/roadmap/test_roadmap_soft_cap_points.py`, `tests/roadmap/steps/test_roadmap_step_fix_checks.py`, `tests/roadmap/phases/test_roadmap_phase_agent.py`, `tests/config/test_fix_checks_soft_cap_rounds.py` (new), `tests/roadmap/test_roadmap_limit_classes.py`, `tests/roadmap/test_roadmap_outcome_fit.py`, `tests/security/test_config_declarations.py`.

- [x] 1.1 Write the failing loader tests in `tests/roadmap/test_roadmap_soft_cap_points.py`. Change `test_a_pin_above_the_hard_cap_of_the_code_gives_the_hard_cap` (`:90`) so that it sets `roadmap.fix_checks.soft_cap_rounds` to 12 and asserts 5. Add `test_the_agent_repair_rounds_do_not_pin_the_fix_checks_cap`: `Settings(roadmap={"implement": {"repair_rounds": 6}})`, no value for the new setting, and `soft_cap_value("implement.repair_rounds", 5, settings=...)` gives 3. Add `test_the_new_setting_pins_the_fix_checks_cap`: `roadmap.fix_checks.soft_cap_rounds` 4 gives 4 on a file value of 3. Add `test_the_file_default_of_the_fix_checks_cap_is_the_setting_default`: `load_soft_cap_defaults().signals["implement.repair_rounds"].default` equals `DEFAULT_ROADMAP_FIX_CHECKS_SOFT_CAP_ROUNDS`. Run the command and confirm the new tests fail.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_soft_cap_points.py`
- [x] 1.2 Write the failing round tests in `tests/roadmap/steps/test_roadmap_step_fix_checks.py`, beside `test_an_extended_round_writes_a_decision_and_a_green_check_writes_its_outcome` (`:1242`) and with the fixture `world` (`:149`). `test_a_round_at_3_extends_while_the_agent_rounds_are_6` patches `devops_cli.roadmap.soft_cap_defaults.load_settings` with `Settings(roadmap={"implement": {"repair_rounds": 6}})`, runs `judge_round(world.store, client, REPO, pull, confirm=True)` under `caplog.at_level("INFO")` on a record of `{FixChecksRecordKey.ROUNDS: "3", FixChecksRecordKey.ERRORS: "3"}` and a log of `2 failed`, and asserts that `_decision_lines(caplog)` holds one `DecisionRecord` with the band `continue`. `test_the_new_setting_pins_the_round_that_asks_the_point` patches the same loader with `Settings(roadmap={"fix_checks": {"soft_cap_rounds": 4}})`: the round at 3 rounds writes no `decision` line, and the round at 4 rounds with a log of `2 failed` writes one `decision` line with the band `continue`. `test_the_new_setting_stops_the_round_at_its_value` runs the same setting on a record of `{FixChecksRecordKey.ROUNDS: "4", FixChecksRecordKey.ERRORS: "3"}` and a log of `3 failed`, and asserts that `judge_round` returns a `FixChecksReport` whose reason is `Soft cap reached (4 rounds) without error reduction` and that the run writes one `decision` line with the band `flag`. Run the command and confirm the new tests fail.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_fix_checks.py -k "agent_rounds_are_6 or new_setting"`
- [x] 1.3 Write the failing settings tests in the new module `tests/config/test_fix_checks_soft_cap_rounds.py`, after the shape of `tests/config/test_roadmap_research_settings.py`: `test_the_section_gives_the_default_of_3` asserts `Settings().roadmap.fix_checks.soft_cap_rounds == 3` and that the field is not in `model_fields_set`; `test_a_value_of_0_is_refused` calls `config({"roadmap": {"fix_checks": {"soft_cap_rounds": 0}}})` and asserts that `load_settings()` raises `ConfigurationError` with `roadmap.fix_checks.soft_cap_rounds` in the message; `test_the_variable_sets_the_value` sets `DEVOPS_CLI_ROADMAP_FIX_CHECKS_SOFT_CAP_ROUNDS` to 4, calls the fixture `config()`, and asserts `load_settings().roadmap.fix_checks.soft_cap_rounds == 4`. Run the command and confirm the new tests fail.
  - Verification: `$ uv run pytest -n 4 tests/config/test_fix_checks_soft_cap_rounds.py`
- [x] 1.4 Write the failing agent test in `tests/roadmap/phases/test_roadmap_phase_agent.py`, beside `test_the_run_stops_when_the_repair_rounds_are_spent` (`:191`): `test_the_agent_allows_six_hook_repair_rounds` calls `config({"roadmap": {"implement": {"repair_rounds": 6}, "fix_checks": {"soft_cap_rounds": 2}}})`, fails hooks 1 to 7, and gives the model 7 turns with a commit of each, and asserts `(report.repair_rounds, len(script.seen), report.failure) == (6, 7, FailureClass.LINT)`. This test is a regression guard: it passes before and after the change, because the agent already reads only `roadmap.implement.repair_rounds` and the model `RoadmapFixChecksConfig` ignores an unknown key. Run the command and confirm the test passes.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/phases/test_roadmap_phase_agent.py -k six_hook_repair_rounds`
- [x] 1.5 Add `DEFAULT_ROADMAP_FIX_CHECKS_SOFT_CAP_ROUNDS: int = 3` to `src/devops_cli/config/defaults.py` beside `DEFAULT_ROADMAP_FIX_CHECKS_MAX_WAIT_MINUTES` (`:1223`), and add `soft_cap_rounds: Annotated[int, Variable()] = Field(default=DEFAULT_ROADMAP_FIX_CHECKS_SOFT_CAP_ROUNDS, description=..., ge=1)` to `RoadmapFixChecksConfig` (`src/devops_cli/config/settings.py:2103`) beside `max_wait_minutes` (`:2116`). The description names the soft cap of the rounds of the step, the extension while the errors fall, and the hard cap of 5 rounds. Drop the sentence "It is also the soft cap of the rounds of the step fix-checks" from the description of `roadmap.implement.repair_rounds` (`:1652`).
  - Verification: `$ uv run pytest -n 4 tests/config/test_fix_checks_soft_cap_rounds.py`
- [x] 1.6 Change the entry `"implement.repair_rounds": ("implement", "repair_rounds")` of `_SETTING_OF` (`src/devops_cli/roadmap/soft_cap_defaults.py:29`) to `("fix_checks", "soft_cap_rounds")`, and say in the module docstring of the step (`src/devops_cli/roadmap/steps/fix_checks.py:9`) that the soft cap is `roadmap.fix_checks.soft_cap_rounds` rounds, 3 by default. Leave `src/devops_cli/roadmap/soft_cap_defaults.json` and the call `soft_cap_value("implement.repair_rounds", _HARD_CAP_ROUNDS)` (`:399`) unchanged: the signal keeps its name, its value of 3.0 and its ceiling of 12.0.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_soft_cap_points.py tests/roadmap/steps/test_roadmap_step_fix_checks.py`
- [x] 1.7 Name the new limit in the inventory of `tests/roadmap/test_roadmap_limit_classes.py`: add `"DEFAULT_ROADMAP_FIX_CHECKS_SOFT_CAP_ROUNDS": ("setting", "new (#9492); the soft cap of the rounds of the step fix-checks, in a setting of its own")` to `LIMITS` (`:100`) with the class `setting`, as the entry of `DEFAULT_ROADMAP_FIX_CHECKS_MAX_WAIT_MINUTES` does (`:812`).
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_limit_classes.py`
- [x] 1.8 Add `"DEVOPS_CLI_ROADMAP_FIX_CHECKS_SOFT_CAP_ROUNDS",  # #9492` to `_VARIABLES_OF_LATER_SETTINGS` in `tests/security/test_config_declarations.py` (`:137`), and point the assertion at `tests/roadmap/test_roadmap_outcome_fit.py:488` at `DEFAULT_ROADMAP_FIX_CHECKS_SOFT_CAP_ROUNDS` in place of `DEFAULT_ROADMAP_IMPLEMENT_REPAIR_ROUNDS`, because the file default of the signal is now the default of the new setting.
  - Verification: `$ uv run pytest -n 4 tests/security/test_config_declarations.py tests/roadmap/test_roadmap_outcome_fit.py`
- [x] 1.9 Run the test files that the change touches together and confirm every test passes.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_soft_cap_points.py tests/roadmap/steps/test_roadmap_step_fix_checks.py tests/roadmap/phases/test_roadmap_phase_agent.py tests/roadmap/test_roadmap_limit_classes.py tests/roadmap/test_roadmap_outcome_fit.py tests/config/test_fix_checks_soft_cap_rounds.py tests/security/test_config_declarations.py`

## 2. Name the setting in the cluster ConfigMap

Kind: manifests. Reads: `k8s/devops/configmap.yaml`. Changes: `k8s/devops/configmap.yaml`.

- [x] 2.1 Add a comment to the block `roadmap.fix_checks` (`k8s/devops/configmap.yaml:251`) that names `roadmap.fix_checks.soft_cap_rounds`, its default of 3 and its hard cap of 5, and sets no key in the block. Keep `roadmap.implement.repair_rounds: 6` (`:316`) for the agent.
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`
- [x] 2.2 Confirm that the block sets no value for the new setting.
  - Verification: `$ ! git grep -n -E '^ +soft_cap_rounds:' -- k8s/devops/configmap.yaml`
- [x] 2.3 Confirm that the file names the setting once, in the comment of the block.
  - Verification: `$ git grep -c -F 'roadmap.fix_checks.soft_cap_rounds' -- k8s/devops/configmap.yaml`
- [x] 2.4 Run the manifest checks of the repository over the rendered product base.
  - Verification: `$ uv run devops k8s lint k8s/devops`

## 3. Documents

Kind: documents. Reads: `docs/CONFIGURATION.md`, `docs/ENV_VARS.md`, `docs/roadmap/decision-points.md`. Changes: `docs/CONFIGURATION.md`, `docs/ENV_VARS.md`, `docs/roadmap/decision-points.md`.

- [x] 3.1 Run `uv run devops docs generate` after task 1.5, so that `docs/CONFIGURATION.md` and `docs/ENV_VARS.md` hold the row of `roadmap.fix_checks.soft_cap_rounds` with the default 3 and the variable `DEVOPS_CLI_ROADMAP_FIX_CHECKS_SOFT_CAP_ROUNDS`, and the row of `roadmap.implement.repair_rounds` loses the sentence about the soft cap. Commit the two pages.
  - Verification: `$ uv run devops docs check`
- [x] 3.2 Change the band line of the point `implement.repair_rounds` (`docs/roadmap/decision-points.md:83`) so that the count of the band `continue` is `roadmap.fix_checks.soft_cap_rounds`, and say in the `Questions` bullet (`:80`) that the rule is the soft cap of the step fix-checks.
  - Verification: `$ uv run devops docs check && uv run pre-commit run rumdl-check --hook-stage manual --files docs/roadmap/decision-points.md`

## 4. Run the repository checks

- [x] 4.1 Validate the change.
  - Verification: `$ uv run pre-commit run openspec-validate --all-files`
- [x] 4.2 Run the lint target and correct each finding.
  - Verification: `$ make lint`

## Workflow follow-up

- Archive the change as the last commit of the pull request, with `uv run devops openspec archive 9492-pin-the-fix-checks-soft-cap`.
- Pending an agent: run `uv run pytest -n 4 tests/roadmap/test_roadmap_soft_cap_points.py tests/roadmap/steps/test_roadmap_step_fix_checks.py -k "soft_cap or repair_rounds or agent_rounds_are_6 or new_setting"` on the merged tree and post the passed count in one comment on #9492. The run must give 27 passed tests (21 today, plus the 3 new loader tests and the 3 new round tests), and it holds `test_a_round_at_3_extends_while_the_agent_rounds_are_6` and `test_the_new_setting_pins_the_fix_checks_cap`.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`), because the change alters paths under `src/`.
