# Proposal: run the docs-audit Job in phases

## Why
Issue #9270. Each runner Job of the docs-audit row fails in its first container, so the step does no work. CronJob `devops-cli-runner` runs the init containers `prepare` and `agent` and the container `publish` (#3700, ADR 0061), and `build_job` adds `--phase <phase> --work /run/roadmap` to the args of each container (`src/devops_cli/k8s/cluster_job.py:290`). `devops roadmap step docs-audit` has only `--repo`, `--confirm` and `--dry-run`, so `prepare` exits 2 with `No such option: --phase`, and the Job fails before `agent` starts. On 2026-12-10, 17 of 17 docs-audit Jobs in namespace `devops` had failed, and no docs finding of a push got to an issue.

## What Changes
- `devops roadmap step docs-audit` gets the options `--phase prepare|agent|publish` and `--work <folder>`:
  - `prepare` makes the run folder and clones the repository into its `work/`. It runs no code of the clone.
  - `agent` runs the checks on the clone and writes the finding groups to `out/groups.json`. It makes no GitHub request, and it refuses to start when its environment holds the App key or a GitHub token (`require_agent_runner`). It clears its dumpable flag first (`deny_environment_reads`), so a check cannot read the model key in its `/proc` environment.
  - `publish` reads the groups as data, with a size limit of 16 MiB, refuses a group that is not a docs-audit group of the repository, and reconciles the finding issues as one run does.
- With no `--phase`, one process runs the three parts, as the CronWorkflow `roadmap-docs-audit` runs the step now.
- `--phase` has no value `all`, in the form that #8540 sets for a phased step.
- A test builds the Job of each runner unit from the phased CronJob and parses the args of each container, so a row whose command does not take `--phase` fails a test and not a Job.
- The change adds options to a command, which a consumer sees, so it has a spec delta.
- The infra-plan and infra-apply rows are not in this change. Their Jobs need a checkout, an SSH key and a change of the admission policy. #9286 holds them.

## Acceptance criteria (from #9270)
- A test builds the Job of each `RunnerUnit` with `runner_job` from the phased CronJob (`phase_cronjob_template(RUNNER_TEMPLATE)`). The units are those of `docs_audit_unit`, `fix_unit` and `fix_conflict_unit` (`src/devops_cli/roadmap/fix_checks_row.py`), and the unit that `_create` makes (`src/devops_cli/roadmap/implement/implement_submit.py:685`). For each of the three containers, the test gets the leaf click command of the args with `resolve_click_command` (`src/devops_cli/ai/mcp/generator.py:465`) and parses the rest of the args with `make_context`. It does not set `resilient_parsing`, because that setting ignores an unknown option. On main now, the test fails with `NoSuchOption` for `--phase` on docs-audit. After the fix, it passes. #9286 adds `infra_plan_unit` and `infra_apply_unit` to the test.
- A test runs `devops roadmap step docs-audit` with `--phase prepare`, then `--phase agent`, then `--phase publish` on one `--work` folder. It gets the same findings and the same issue plan as one run with no `--phase`. The run with `--phase agent` makes no GitHub request, because the container `agent` has no App key.
- The pull request changes no file of `k8s/devops/roadmap-service/`: `git diff --stat origin/main -- k8s/devops/roadmap-service/` is empty.
- Live check, after the release and the Argo CD sync of the runner image, at the earliest 1 h and at the latest 7 days after the sync: in a 24 h window that starts after the sync and has at least one docs-audit Job, `sum(count_over_time({service_name="devops-cli-job"} |= "No such option: --phase" [24h]))` gives no result (0).
- Live check, in the same window: `count(max_over_time(kube_job_status_succeeded{namespace="devops", job_name=~"devops-cli-docs-audit-.*"}[24h]) == 1)` is 1 or more. Or each docs-audit Job that fails has a `prepare` container that exits 0, and fails only on the missing tool that #8889 tracks.

## Capabilities
- Modified: `roadmap-docs-audit` (two ADDED requirements).

## Impact
- Code: `src/devops_cli/commands/roadmap_step_docs_audit.py`, `src/devops_cli/roadmap/steps/docs_audit.py`, `src/devops_cli/core/process_hardening.py` (loads the C library with no program), `src/devops_cli/roadmap/phases/names.py` (docstring), `src/devops_cli/config/constants.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/messages.py`.
- Documents: `docs/commands/roadmap.md` (generated), `docs/ROUTINE_TASKS.md`, `SECURITY.md`.
- No manifest changes. No file of `k8s/devops/roadmap-service/` changes: the Job keeps the shape that the admission policy admits now.
- After the release, the docs-audit push Jobs get past `prepare`. The `agent` phase can still fail on the missing `rumdl` of the runner image, which #8889 tracks. The Jobs write no issue until #8889 adds `--confirm`.
- The change fits one pull request.

## Feasibility
- Read at origin/main 69f7238d3: `src/devops_cli/commands/roadmap_step_docs_audit.py:27-35` declares only `--repo`, `--confirm` and `--dry-run`. `src/devops_cli/k8s/cluster_job.py:290` adds the phase args. `src/devops_cli/roadmap/job_launcher.py:96` gives each unit `RUNNER_TEMPLATE`.
- Live, 2026-12-10: 17 docs-audit Jobs, all `failed=1`. CronJob `devops-cli-runner` runs `runner:v0.323.4`. The `prepare` log of the latest Job: `Error: No such option: --phase (Possible options: --confirm, --dry-run, --repo)`.
- Probe: `parsed_phases(runner_job(phase_cronjob_template(RUNNER_TEMPLATE), docs_audit_unit(...)))` raises `NoSuchOption: No such option: --phase` for each of the three containers. The same probe passes for the fix-checks and fix-conflict units.
- A smoke run of the three phases on the public repository `dan-petty/github-workflows`, with a read-only run folder for `publish`, gave the same 6 groups and the same result line as one run with no `--phase`.
- The infra premise fails for this item: `run_plan` (`src/devops_cli/infra/plan.py:593-668`) and the apply (`src/devops_cli/infra/apply.py:547`) need a checkout and an SSH key, and the admission policy admits no SSH key (`k8s/devops/roadmap-service/admissionpolicy.yaml:184-196`). #9286 holds that part.

## Existing Tool Considered
- No open, maintained tool covers the phase split of one roadmap step. Written cost of the phase routing that the change builds, from #9270: about 40k tokens and about 4 hours elapsed.
- Pydantic `TypeAdapter` writes and validates the groups file, with `extra="forbid"`. No hand-written JSON code.
- The phase framework of the project (`src/devops_cli/roadmap/phases/`) gives the run folder (`RunFolders`), the read as data (`read_output`) and the guard of the agent phase (`require_agent_runner`). `deny_environment_reads` of `src/devops_cli/core/process_hardening.py` clears the dumpable flag.
- Click `make_context` parses the args of each container in the test, as the CLI does.
- The change deletes no internal code. It splits `run_docs_audit` into the parts that the phases share, so one run and the phases run the same code.
