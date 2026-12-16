# Proposal: the infra-plan publish phase writes a result line (#10277)

## Why

Issue #10277 reports the first `infra-plan` Job of dan-petty/homelab, made for pull 1547. The init containers `prepare` and `agent` end with exit code 0 and the container `publish` ends with exit code 1 after 9 seconds. Its log holds nothing: no `roadmap job result:` line, no error text, no `class=`. Loki holds no line of that pod but the Kubernetes events. `infra-plan` runs again on the next head of its pull request (`docs/CLUSTER.md:97`), with the same blind end, and an operator reads a Job that Failed with nothing to act on.

The cause is that the step writes no result line on any path. `infra_plan_cmd` never imports `log_job_result` or `job_lines_to_stderr` (`git grep -n "log_job_result\|job_lines_to_stderr" -- src/devops_cli/commands/roadmap_step_infra_plan.py` prints no line, exit 1), and `RoadmapJob` has no `infra_plan` member (`src/devops_cli/roadmap/job_result.py:84-109`). The CLI configures no log handler of its own (`git grep -n basicConfig -- src/devops_cli` prints no line), so an `INFO` record reaches the log of a pod only inside `job_lines_to_stderr` (`src/devops_cli/roadmap/job_result.py:650-683`), which every other step command that writes a result line enters (`src/devops_cli/commands/roadmap_step_docs_audit.py:76`).

Two paths of the publish phase exit non-zero today, and neither writes a result line:

- `publish_infra_plan` returns 1 when the plan of the agent phase has the status `failed` (`src/devops_cli/roadmap/steps/infra_plan.py:237`), and the command turns that code into `typer.Exit(1)` with no output (`src/devops_cli/commands/roadmap_step_infra_plan.py:64-65`).
- A typed `DevOpsCLIError` of the phase, such as `PhaseOutputError` for a plan of another repository (`src/devops_cli/roadmap/phases/infra.py:101`), is printed to stdout (`src/devops_cli/commands/roadmap_step_infra_plan.py:61-63`; `print_error` writes to stdout, `src/devops_cli/output/console.py:472-479`) and exits 1 with no result line.

The issue reports an empty publish log. Of the two paths, only the first writes nothing to any stream, so the recorded Job ended on the `return 1` of a plan with the status `failed`. That reading of the issue is not proven until a re-run names the class.

## What Changes

- The `publish` phase of `devops roadmap step infra-plan`, and the one-run form that posts the same comment, write one `roadmap job result: job=infra_plan` line to stderr inside `job_lines_to_stderr`: `result=planned success=true class=none` when the command exits 0, and `result=failed success=false` with a non-empty `class=` when it exits non-zero or an error stops the phase. The line names the playbook in `playbook=`.
- The class is the class of a typed `DevOpsCLIError` (`failure_class_of`, `src/devops_cli/roadmap/failure.py:254-259`), and the new fallback class `infra_plan_publish` for a failure with no typed class, which includes the `return 1` of a plan with the status `failed`.
- The wrapper sits at the command boundary, as it does for `docs-audit` (`src/devops_cli/commands/roadmap_step_docs_audit.py:88-111`). One wrapper covers the one-run form and the publish phase, so a new branch of the publish phase cannot exit without a line.
- `prepare`, `agent`, a phase below the agent access level of the repository (`src/devops_cli/commands/roadmap_step_infra_plan.py:81-82`) and `--dry-run` write no line, because they post no comment.
- `infra_plan` joins the result contract: the `RoadmapJob` member, the outcome enum `InfraPlanResult` (`planned`, `failed`), its entry in `SUCCESS_RESULTS`, a `JOB_RESULTS` row with the name `playbook`, and the class `infra_plan_publish` with the action `wait` in `ACTION_BY_CLASS` (`src/devops_cli/roadmap/failure.py:154-181`).
- `docs/roadmap/job-success.md` is regenerated with `uv run devops docs generate`; the prose of that page names the infra-plan Job, and the failure class table of `docs/ROADMAP_WORKFLOW.md` gains the row of `infra_plan_publish`.
- The pull request names the cause of the recorded exit 1 in its body, and the issue stays open until the next homelab `infra-plan` Job is read.

- The runner image gets a passwd entry for user 10001. The plan comment of dan-petty/homelab pull 1564 gives the cause of the failed plans: on each host, `Failed to connect to the host via ssh: No user exists for uid 10001`. A runner Job runs as that user since #9385, and the image had an entry for user 1000 only.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `infra-plan`: a new requirement says that the publish phase and the one-run form write one result line for each comment that they post, and no line for a phase that posts none; another says that a publish that exits non-zero names its class.
- `workload-user`: a new requirement gives the runner image a passwd entry for the user of the runner Jobs.
- `roadmap-failure-taxonomy`: the class list and the table of one default action for each class gain `infra_plan_publish` with the action `wait`, so the taxonomy holds 25 classes.

## Impact

- Changed source: `src/devops_cli/commands/roadmap_step_infra_plan.py`, `src/devops_cli/roadmap/job_result.py`, `src/devops_cli/roadmap/failure.py`.
- Changed tests: `tests/commands/test_roadmap_step_infra_plan.py`, `tests/roadmap/test_job_result.py`, `tests/commands/test_roadmap_eval_grades.py`, `tests/roadmap/test_job_grade_report.py` and its snapshot `tests/roadmap/__snapshots__/test_job_grade_report.ambr`.
- Changed documents: `docs/roadmap/job-success.md` (generated block and prose), `docs/ROADMAP_WORKFLOW.md` (class table).
- No setting, no option, no manifest, no Secret and no dependency changes. The args of the three containers of the Job do not change, so the admission policy of the cluster (`docs/CLUSTER.md:91`) does not change.
- Each `infra-plan` publish writes one new stderr line into the container `publish`. The Loki selector of the dashboard already reads that container (`docs/roadmap/job-success.md:79`), so no query or dashboard changes.
- `devops roadmap eval grades` gains the row `infra_plan`, `too few` until the Job has 30 attempts with no infrastructure cut.
- The Service reads no class of the new job, so no Service code changes.
- The last acceptance criterion of the issue is a read of the next homelab `infra-plan` Job after the release. An agent does it as the workflow follow-up of the tasks.

## Existing Tool Considered

The alternatives check in the issue body (2026-12-16) has the verdict `none` and names no tool: the searches found no external tool for a missing failure-class result line, and the defect is in the project's own publish phase code. The `logging` module of the standard library gives the handler, the JSON formatter and the logger that the fix uses (`job_result.py:650-683`), and Argo Workflows exit handlers need an external pod that cannot supply the class of the step. The fix stays in the step. The written cost to build and keep it is about 20,000 tokens and 2 hours. Internal code deleted: none. A new dependency: none.

## Feasibility

- The premise is confirmed in the repository. The step command writes no result line: `git grep -n "log_job_result\|job_lines_to_stderr" -- src/devops_cli/commands/roadmap_step_infra_plan.py` prints no line and exits 1. `RoadmapJob` holds 16 members and none is `infra_plan` (`src/devops_cli/roadmap/job_result.py:94-109`). `publish_infra_plan` returns 1 for a plan with the status `failed` (`src/devops_cli/roadmap/steps/infra_plan.py:224-237`) and the command raises `typer.Exit(code)` with no output (`src/devops_cli/commands/roadmap_step_infra_plan.py:64-65`).
- The mechanism of the missing line is confirmed. No `basicConfig` call exists under `src/devops_cli` (`git grep -n basicConfig -- src/devops_cli` prints no line), and `job_lines_to_stderr` is the only place that adds a stderr handler to the loggers of `_LINE_LOGGERS` (`src/devops_cli/roadmap/job_result.py:62-67`, `650-683`). `docs-audit` writes its line from the same kind of command through that block (`src/devops_cli/commands/roadmap_step_docs_audit.py:76`), and its tests read the line from stderr (`tests/support/roadmap_job_result.py:35-49`).
- The Job runs the three containers with the args that end `--phase <name> --work /run/roadmap` (`docs/CLUSTER.md:91`), so the line of the publish container reaches the pod log of a container that the dashboard selector reads (`docs/roadmap/job-success.md:79`).
- The cause of the recorded Job is not proven here. The issue's empty log excludes the path that prints to stdout (`src/devops_cli/commands/roadmap_step_infra_plan.py:62`) and leaves the `return 1` of a plan with the status `failed`. The tasks name that path and the class in the pull request body.
- A new `RoadmapJob` member and a new `FailureClass` member are both held by tests: `tests/docs/test_docs_job_result_bounds.py:24` holds `[entry.job for entry in JOB_RESULTS] == list(RoadmapJob)`, `tests/roadmap/test_job_result.py:131-158` holds that each intended result is a result of its job, and `tests/roadmap/test_roadmap_failure.py:524` holds that `ACTION_BY_CLASS` covers every `FailureClass`. The tasks change each of them.
- The repository's own setup commands (`make install`, then `make lint` and `make test`) need the network and the cluster, and this planning checkout has neither (`uv run` failed: no package of `uv.lock` to install offline). The proofs above are read-only: `git grep`, `path:line`, `openspec validate` and `openspec status`. The implementer runs the tests of the tasks on a checkout with the environment installed.
- Tool versions used for this plan: `devops-cli 0.371.2`, `openspec 2.4.1`, on branch `main` at `b6f7fdfcf`.

## Dependencies

None.
