# Tasks

## 1. Each container of a phased runner Job accepts the args of its unit

Kind: behavior. Reads: `src/devops_cli/k8s/cluster_job.py`, `src/devops_cli/roadmap/job_launcher.py`, `src/devops_cli/ai/mcp/generator.py`. Changes: `tests/support/job_templates.py`, `tests/roadmap/test_runner_unit_args.py`, `tests/roadmap/implement/test_roadmap_implement_submit.py`.

- [x] 1.1 Add `parsed_phases` to `tests/support/job_templates.py`: it resolves the leaf command of the args of each container with `resolve_click_command` and parses the rest with `make_context` and no `resilient_parsing`. Write `test_each_container_of_a_phased_runner_job_accepts_its_args` in `tests/roadmap/test_runner_unit_args.py` for the units of `docs_audit_unit`, `fix_unit` and `fix_conflict_unit`, built with `runner_job` from `phase_cronjob_template(RUNNER_TEMPLATE)`. On the base, the docs-audit cases fail with `NoSuchOption: No such option: --phase`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_runner_unit_args.py`
- [x] 1.2 Write `test_each_container_of_the_job_of_a_round_on_the_phases_accepts_its_args` in `tests/roadmap/implement/test_roadmap_implement_submit.py`: a round of the implement row on the phased CronJob makes a Job whose three containers parse their args.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/implement/test_roadmap_implement_submit.py -k phases_accepts`

## 2. The docs-audit step runs on the phases

Kind: behavior. Reads: `src/devops_cli/roadmap/phases/files.py`, `src/devops_cli/roadmap/phases/guard.py`. Changes: `src/devops_cli/roadmap/steps/docs_audit.py`, `src/devops_cli/commands/roadmap_step_docs_audit.py`, `src/devops_cli/core/process_hardening.py`, `src/devops_cli/roadmap/phases/names.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/messages.py`, `tests/commands/test_roadmap_step_docs_audit.py`, `tests/roadmap/steps/test_roadmap_step_docs_audit.py`, `docs/commands/roadmap.md`.

- [x] 2.1 Write the failing tests `test_docs_audit_phases_on_one_run_folder_give_the_result_of_one_run`, `test_a_docs_audit_phase_needs_a_run_folder` and `test_the_docs_audit_agent_phase_refuses_a_github_token` in `tests/commands/test_roadmap_step_docs_audit.py`, and `test_publish_refuses_groups_that_are_not_docs_audit_groups_of_the_repository`, `test_the_phases_in_mode_off_clone_nothing_check_nothing_and_print_the_skip` and `test_publish_reads_the_groups_of_a_large_repository` in `tests/roadmap/steps/test_roadmap_step_docs_audit.py`. The phases test checks that `prepare` starts only `git clone` and that the agent phase clears its dumpable flag.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_step_docs_audit.py tests/roadmap/steps/test_roadmap_step_docs_audit.py`
- [x] 2.2 Split `run_docs_audit` into `_collect_groups` and `_reconcile`, and add `prepare_docs_audit`, `collect_docs_audit` and `publish_docs_audit` with the groups file `CONST_ROADMAP_DOCS_AUDIT_GROUPS_FILE`, as decisions 2, 5 and 6 of design.md write them. Give the command `--phase` (`StagePhase | None`) and `--work`, with `deny_environment_reads` (which loads the C library with `ctypes.CDLL(None)`) and `require_agent_runner` before the agent phase, the groups limit `CONST_ROADMAP_DOCS_AUDIT_GROUPS_MAX_BYTES`, the help texts `step_docs_audit_phase` and `step_docs_audit_work`, and the message `docs_audit_phase_needs_work`. Name docs-audit in the docstring of `StagePhase`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_runner_unit_args.py tests/commands/test_roadmap_step_docs_audit.py tests/roadmap/steps/test_roadmap_step_docs_audit.py tests/core/test_process_hardening.py`
- [x] 2.3 Regenerate the generated documentation of the changed command.
  - Verification: `$ uv run devops docs generate && uv run devops docs check`

## 3. Documents

Kind: other. Changes: `docs/ROUTINE_TASKS.md`, `SECURITY.md`.

- [x] 3.1 Name the three phases of the docs-audit runner Job in section 6 of `docs/ROUTINE_TASKS.md`, and name docs-audit with the phased steps of `SECURITY.md` (The roadmap Jobs).
  - Verification: `$ git grep -n "implement, fix-checks, fix-conflict and docs-audit steps run on these phases" SECURITY.md`
  - Verification: `$ git diff --exit-code --stat origin/main -- k8s/devops/roadmap-service/`

## Workflow follow-up

- The infra-plan and infra-apply rows get their phases, checkout and key in #9286.
- Pending an agent: after the release-please release, confirm that the homelab Renovate group and Argo CD moved the image tag of CronJob `devops-cli-runner` to the release (`kubectl -n devops get cronjob devops-cli-runner -o jsonpath='{.spec.jobTemplate.spec.template.spec.containers[0].image}'`), and post the tag in one comment on #9270.
- Pending an agent: at the earliest 1 h and at the latest 7 days after the sync, in a 24 h window that starts after the sync and holds at least one docs-audit Job, run the Loki query `sum(count_over_time({service_name="devops-cli-job"} |= "No such option: --phase" [24h]))`, which must give no result (0), and the Prometheus query `count(max_over_time(kube_job_status_succeeded{namespace="devops", job_name=~"devops-cli-docs-audit-.*"}[24h]) == 1)`, which must be 1 or more. If it is 0, read `kubectl -n devops logs job/<name> -c prepare` and `-c agent` of each failed Job: `prepare` must exit 0, and `agent` must fail only on the missing `rumdl` that #8889 tracks. Post both results in one comment on #9270; a second agent checks the result. If no docs-audit Job runs in the 7 days after the sync, comment that evidence on #9270: `kubectl -n devops get jobs --sort-by=.status.startTime | grep devops-cli-docs-audit-`.
- Pending a person: review the diff in tuicr (`tuicr -r <base>..HEAD`).
