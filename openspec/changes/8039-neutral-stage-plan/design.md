# Design

## Decisions

- One plan check. `validate_change` (`stage_validate.py`) runs `openspec validate <change> --strict` and stays as it is. An INFO finding counts as a problem on purpose, and the agent prompt says so.
- One stage agent path. The phased `Coder` path stays with one neutral prompt in the form of `roadmap_implement.md`. The agent is not moved into `run_agent`, because that function is specific to the implement job and the stage container sits at 96 percent of its memory limit.
- The agent phase prepares the workspace: branch check, `pre-commit --version`, hook install from the trusted copy of the configuration with the environment that the agent shell uses (`_environment`, `_trusted_config` and `_pre_commit` of `phases/agent.py` become public), and the `repository_warnings` text in the log and in the task text. Only the agent container installs hooks, because git gives its token to a hook that it starts. Publish runs `pre-commit --version` only.
- Plan title and body are fixed text built by `plan_summary` and the issue number. A test asserts that the body holds no closing keyword and that the title passes the semantic title rule.
- Stages run in this order, because the groups import each other and a whole group cannot go first: (1) the agent phase, (2) the row `fix-plan`, the row `plan_drift` and the label, then the planner, (3) prepare, publish and the held check, (4) the readers (`Plan Check`, `plan-check`, `plan-recheck`, `implement_parallel`), (5) the gates and `stage_form.py`, (6) settings, manifests, texts, specs, documents, generated files and the archive.
- Each stage ends with the same proofs: the import check of `run.py` and the roadmap commands, `mypy --strict` on `src`, `devops docs generate` with no diff and `devops docs check`, the tests of `tests/docs`, the scoped tests of the stage, and `ruff check --select F401,F811`.
- A module goes only after a per-module importer scan (`git grep`) finds no importer. Stays: `stage_pull_files.py`, the used part of `stage_findings.py` (`round_log.py` imports it), `stage_verify.py` and its prompts (the refine judge reads them), `stage_run_allowlist`, `plan_summary` and the other shared helpers.
- The `STAGE_EVAL` blocker and `STAGE_CHANGE_TRIGGER_PATHS` of `github/merge_readiness.py` go in the first commit of stage 2, because this change edits every file that they list.
- The decision point `stage.verify_screen` goes with `stage_jev_screen.py` and `decision_registry.py`. The tests that fit on it (`tests/config/test_decision_point_settings.py`, `test_config_file_yaml_1_2.py`) use another decision point or lose the cases.
- Old records stay readable: the removed enum members do not crash a stored job record, a comment record of the row, or a `fix_plan.*` key.
- Settings leave the strict sections only after the ConfigMaps hold none (change 8217). The 13 legacy `roadmap.stage` fields leave in stage 6.
- Resources of the stage agent container stay as they are. A separate commit raises them only if the live proof shows an out-of-memory kill.
- The step budget (`step_tokens`, the over-budget owner question) leaves with the group measure, and `CONTEXT.md` changes the term Step.
- `devops openspec check` stays as a command, a row of `devops ci` and a `pre-commit` hook. Only the stage job stops calling it.

## Rejected alternatives

- Keep the legacy planner and change only its prompt. The phased prompt `roadmap_stage_coder.md` keeps its devops-cli commands and paths, and `_Planner` (`stage.py:1412-2893`, about 1 480 lines) holds a second copy of the gates. Two prompts and two gate sets stay.
- Run the phased path in the one container of the old CronJob. `_refuse_credentials` (`stage_job_phases.py:610`) refuses the agent phase in a process that holds a GitHub credential (the credential rules of #6705 and #3700).
- Build a neutral plan linter. `openspec validate --strict` already checks the plan format, and a second checker is code to keep. The 18 gates and `stage_form.py` hold 2 288 and 326 lines of the old form.
- Use only the exit code of `openspec validate`. OpenSpec reports a delta that archive refuses as INFO with exit 0 (`stage_validate.py:6-9`, #3482), so the plan would fail at the closing pull request.
- `openspec validate --strict` in the implement judge. The plain form passed all 26 active changes at the time of #8040, and strict refuses a long requirement text that a plan of another repository can hold.
- Delete the row `fix-plan` with no replacement. A plan pull request keeps a repair: `fix-checks` runs on an open plan pull request today (a Job of the `fix-checks` template on its head), and `fix-conflict` handles a conflict.
- Call `resolve_profile` in the stage job. The project profile holds the repository type and layout, not make targets. `repository_warnings` already reads the one constant list `CONST_ROADMAP_IMPLEMENT_MAKE_TARGETS`.
- Hardcode setup commands in the prompt. A repository with another layout fails them. The documents of the repository name its setup.
- Delete the ConfigMap keys inside the main pull request. The order between the Argo CD roll of the image and of the ConfigMap is not under our control (self-heal is on, and a hand edit reverts), so a pod could read a ConfigMap with keys that its image no longer declares.
- Delete the planner sandbox in this change. It is cluster policy with a spec (`k8s-planner-run-job`) and an ADR (0018), so a separate issue decides it after this change rolls.
- Screen the secret false positive on code spans in `check_content`. The false positive is out of scope. The change adds no screen.
