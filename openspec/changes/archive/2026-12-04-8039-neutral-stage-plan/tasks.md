# Tasks

Every stage ends with the proofs of its last task: the import check, `mypy --strict` on `src`, the generated documents and the tests of `tests/docs`. Rebase on the default branch at the start and at the end of each stage.

## 1. Neutral agent phase and ready workspace

Kind: behavior

- [x] 1.1 Write failing tests of the agent workspace over real temporary git repositories: the branch check, `pre-commit --version`, the hook install from the trusted configuration, the Makefile warning, the same environment for the install and the agent shell, the one check pattern, and a snapshot of the agent instructions and the task text.
  - Verification: `$ uv run devops ci test tests/roadmap/stage/test_roadmap_stage_agent_workspace.py`
- [x] 1.2 Replace `roadmap_stage_coder.md` with a neutral prompt that names `AGENTS.md`, `README.md` and `CONTRIBUTING.md`, and make the agent phase run the workspace setup, the task text and the one check `openspec validate <change> --strict`. Drop the candidate file `PLAN_PULL_REQUEST.md` for a fixed plan title and body.
  - Verification: `$ uv run devops ci test tests/roadmap/stage/test_roadmap_stage_agent_workspace.py tests/roadmap/stage/test_roadmap_stage_agent.py tests/roadmap/stage/test_roadmap_stage_agent_phase.py tests/roadmap/phases`
- [x] 1.3 Check that the prompt names no devops-cli command, path or module.
  - Verification: `$ ! git grep -n -E 'uv run devops|src/devops_cli|devops openspec check|plan-recheck' -- src/devops_cli/ai/tasks/roadmap_stage_coder.md`
- [x] 1.4 Run the import check of the stage.
  - Verification: `$ uv run python -c "import devops_cli.roadmap.run, devops_cli.commands.roadmap_jobs, devops_cli.commands.roadmap"`
- [x] 1.5 Run the type check of the stage.
  - Verification: `$ uv run mypy --python-version 3.14 --strict src`
- [x] 1.6 Regenerate and check the documents of the stage.
  - Verification: `$ uv run devops docs generate && git diff --exit-code && uv run devops docs check`

## 2. Delete fix-plan, plan drift, the label and the legacy planner

Kind: behavior

- [x] 2.1 Delete the `STAGE_EVAL` blocker and `STAGE_CHANGE_TRIGGER_PATHS` of `devops pr ready` with their tests, as the first commit of the stage.
  - Verification: `$ ! git grep -n -E 'STAGE_EVAL|STAGE_CHANGE_TRIGGER_PATHS' -- src tests ':!tests/fixtures'`
- [x] 2.2 Write failing tests: `devops roadmap stage` takes only `--job-item`, `--phase prepare|agent|publish` and `--work`; a plan pull request with a failed check or a conflict gets `fix-checks` or `fix-conflict` and never `fix-plan`; a stored record with `fix_plan` keys, a `fix-plan` row name and a `fix_plan` job result is read without an error.
  - Verification: `$ uv run devops ci test tests/commands/test_roadmap_stage_options.py tests/commands/test_roadmap_step_fix_checks.py tests/commands/test_roadmap_step_fix_conflict.py tests/roadmap/test_roadmap_fix_checks_row.py tests/roadmap/test_roadmap_watch_fix_conflict.py tests/roadmap/stores/test_roadmap_store_removed_rows.py tests/roadmap/test_job_result.py`
- [x] 2.3 Delete the row and step `fix-plan`, the row `plan_drift`, the label `verdict/fix-plan` and every reader of it, and the dead `stage_ready.py`.
  - Verification: `$ ! git grep -n -E 'plan_drift|FIX_PLAN_LABEL|RoadmapFixPlanConfig|steps.fix_plan' -- src/devops_cli/roadmap tests/roadmap tests/commands .github k8s`
- [x] 2.4 Delete the legacy planner of `stage.py`, the round mode and `--phase all` of `devops roadmap stage`, `run_stage_job`, the toolbox, the stage tools, the stage evals with their golden set, the decision point `stage.verify_screen` and the modules and tests that only they reach. Delete a module only after `git grep` finds no importer.
  - Verification: `$ ! git grep -n -E 'plan_stage|_Planner|run_stage_job|revise_plan|build_roadmap_mcp_toolset|stage_toolbox|stage_split|stage_jev_screen|roadmap_stage_change|STAGE_EVAL' -- src tests ':!tests/fixtures' .github k8s`
- [x] 2.5 Run the import check of the stage.
  - Verification: `$ uv run python -c "import devops_cli.roadmap.run, devops_cli.commands.roadmap_jobs, devops_cli.commands.roadmap"`
- [x] 2.6 Run the type check of the stage.
  - Verification: `$ uv run mypy --python-version 3.14 --strict src`
- [x] 2.7 Regenerate and check the documents of the stage.
  - Verification: `$ uv run devops docs generate && git diff --exit-code && uv run devops docs check`
- [x] 2.8 Run the scoped tests of the stage.
  - Verification: `$ uv run devops ci test tests/roadmap tests/commands tests/config tests/review tests/github tests/docs`

## 3. Prepare, publish and the held check use only the security controls and openspec validate

Kind: behavior

- [x] 3.1 Write failing tests: a neutral plan (a delta, a proposal, tasks with `make test`, no `design.md`, no `Reads` or `Changes` lines) is accepted and pushed with the lease; the recorded commands of one Job are the branch check, `pre-commit --version` and `openspec validate --strict`; the plan that the tool refuses is refused, also for an INFO line only; prepare commits only `.openspec.yaml`; the result line carries no group, finding, trace or gate fields; the held check reads no plan.
  - Verification: `$ uv run devops ci test tests/roadmap/stage tests/roadmap/phases`
- [x] 3.2 Delete the scaffold files, the issue listing, the group measure, the budget stop, the gate, recheck and openspec checks of publish, the removal reference check and the plan problems of the held check. Keep the path, mode, UTF-8, secret, date, link and workflow refusals.
  - Verification: `$ ! git grep -n -E 'check_recheck|check_gate\b|recheck_plans|_check_removal_references|measure_groups|_BudgetStop|CONST_ROADMAP_STAGE_CANDIDATE' -- src`
- [x] 3.3 Run the import check of the stage.
  - Verification: `$ uv run python -c "import devops_cli.roadmap.run, devops_cli.commands.roadmap_jobs, devops_cli.commands.roadmap"`
- [x] 3.4 Run the type check of the stage.
  - Verification: `$ uv run mypy --python-version 3.14 --strict src`
- [x] 3.5 Regenerate and check the documents of the stage.
  - Verification: `$ uv run devops docs generate && git diff --exit-code && uv run devops docs check`

## 4. Delete every reader that rejects a plan that passes openspec validate

Kind: behavior

- [x] 4.1 Write failing tests: the implement judge accepts a plan with no `design.md`, no `Reads` or `Changes` lines and `make test` tasks; `implement_parallel` runs a plan with no `Changes` line alone; the draft readiness rule reads no group title; the workflow contract tests and fixtures name no `Plan Check`.
  - Verification: `$ uv run devops ci test tests/roadmap/implement tests/invariants tests/release`
- [x] 4.2 Delete the job `Plan Check`, `plan_check.py`, `plan_phrases.py`, `plan_recheck.py`, `plan_branches.py`, `plan_rewrite.py`, the commands `plan-check` and `plan-recheck`, the check of change folders, the group branch of `implement_parallel`, the functions `measure_groups` and `recheck_plans`, the message `plan_recheck_gate`, and the Prometheus rule lines on deleted series.
  - Verification: `$ ! git grep -n -E 'plan_recheck|plan_branches|plan_rewrite|plan_phrases|roadmap[./ ]plan[_-]check|plan-recheck|Plan Check' -- src tests .github ':!tests/fixtures/roadmap_eval'`
- [x] 4.3 Run the import check of the stage.
  - Verification: `$ uv run python -c "import devops_cli.roadmap.run, devops_cli.commands.roadmap_jobs, devops_cli.commands.roadmap"`
- [x] 4.4 Run the type check of the stage.
  - Verification: `$ uv run mypy --python-version 3.14 --strict src`
- [x] 4.5 Regenerate and check the documents of the stage.
  - Verification: `$ uv run devops docs generate && git diff --exit-code && uv run devops docs check`

## 5. Delete the 18 gates, stage_form.py and the plan reader

Kind: behavior

- [x] 5.1 Write a failing test that runs the real `openspec` binary on a temporary repository: a change with a delta and `make test` verification passes, and a change with a long requirement or with no scenario returns a problem.
  - Verification: `$ uv run devops ci test tests/roadmap/stage/test_roadmap_stage_validate.py`
- [x] 5.2 Delete `check_gates`, `ProposalGate`, the 18 gates and their helpers, `check_proposal`, `stage_form.py` and the plan reader that only they use. Delete `plan_defect_limit` if no reader remains.
  - Verification: `$ ! git grep -n -w -E 'check_gates|check_proposal|form_problems|is_valid_verify|_manifest_verify_problems|stage_form|read_change|ProposalGate|plan_check_folder_none|plan_check_folder_many' -- src tests ':!tests/fixtures/roadmap_eval'`
- [x] 5.3 Run the import check of the stage.
  - Verification: `$ uv run python -c "import devops_cli.roadmap.run, devops_cli.commands.roadmap_jobs, devops_cli.commands.roadmap"`
- [x] 5.4 Run the type check of the stage.
  - Verification: `$ uv run mypy --python-version 3.14 --strict src`
- [x] 5.5 Regenerate and check the documents of the stage.
  - Verification: `$ uv run devops docs generate && git diff --exit-code && uv run devops docs check`

## 6. Settings, manifests, texts, specs, documents and archive

Kind: other

- [x] 6.1 Remove the 13 legacy fields of the stage settings, the removed task and decision point, and the dashboards and instruments of `fix_plan` and the stage gates. Correct the stale command lines of `openspec/config.yaml`. The setting `step_tokens` stays, because both live ConfigMaps still hold `step_tokens: 64000` (AW-T7); this change removes the key from the committed ConfigMaps, and a later change deletes the setting.
  - Verification: `$ ! git grep -n -E 'gate_returns|verify_repair_rounds|stage_review|stage\.verify_screen' -- src k8s docs ':!docs/adr'`
  - Exception: the body text of ADR 0020 keeps the old names in its history.
- [x] 6.2 Write the REMOVED and MODIFIED lists of the spec delta with a scratch script, and delete the change folders of closed issues that hold stage deltas.
  - Verification: `$ uv run devops openspec check`
- [x] 6.3 Rewrite the documents that name a deleted command, row, gate, label or setting: the stage, roadmap workflow, cluster, job success, tools, implement and agentic jobs pages, the telemetry, errors, testing and contributing documents, `CONTEXT.md`, and the status history of the ADRs that the change touches. Rewrite the living specs that name the deleted `plan-check` command, the job `Plan Check` or the plan check, such as `openspec-check`, `pull-request-form`, `pr-grounding`, `roadmap-plan-check` and `roadmap-plan-recheck`. Stage 4 already deleted the `plan-check` and `plan-recheck` pages.
  - Verification: `$ ! git grep -n -E 'check_gates|plan_stage|fix-plan|plan-check|plan-recheck|Plan Check' -- src tests docs k8s .github openspec/specs CONTEXT.md ':!docs/adr' ':!tests/fixtures' ':!tests/roadmap/stores/test_roadmap_store_removed_rows.py' ':!src/devops_cli/config/constants.py'`
  - Exceptions: the ADR bodies 0018, 0021 and 0022 and their status history, two recorded eval fixtures, the marker `CONST_ROADMAP_FIX_PLAN_COMMENT_MARKER`, which finds old comments, and the test of removed rows.
- [x] 6.4 Regenerate and check the generated documents.
  - Verification: `$ uv run devops docs generate && git diff --exit-code && uv run devops docs check`
- [x] 6.5 Validate every specification and change.
  - Verification: `$ openspec validate --all --strict`
- [x] 6.6 Run the scoped tests of config, k8s, telemetry and docs, and the import check and the type check.
  - Verification: `$ uv run devops ci test tests/config tests/k8s tests/telemetry tests/docs`

- [x] 6.7 Archive the change in the last commit, after every task above is ticked.
  - Verification: `$ ! test -d openspec/changes/8039-neutral-stage-plan`

## Workflow follow-up

- Follow-up issue #8433: the planner sandbox (`cronjob-planner-run.yaml`, its network policy, the planner variable of the admission policy, `PLANNER_TEMPLATE`, ADR 0018, the spec `k8s-planner-run-job`) after this change rolls.
- Follow-up issue #8434: dead code outside this scope (`recorded_check_in`).
- Follow-up issue #8435: the stage holders of the tool registry.
- Follow-up issue #8431: delete the setting `roadmap.stage.step_tokens` after the live ConfigMaps hold no `step_tokens` key.
- After the merge: close the issues that this change covers (#6846, #5218, #7946, #7231) and comment on the open issues that name the removed `fix-plan` step.

- Pending a person: merge the change 8217, wait for the roll, and check that the ConfigMap grep of the Rollout section of the proposal prints 0 before this pull request leaves draft.
- Pending a person: decide the merged and open plan changes of the old form (the folder of #7971 and the open plan pull request).
- Pending a person: run one stage Job by hand for an item of a repository that is not devops-cli, read the pod logs and the plan pull request, and check that the required checks pass on the first push and that no `fix-checks` Job starts for 30 minutes.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
