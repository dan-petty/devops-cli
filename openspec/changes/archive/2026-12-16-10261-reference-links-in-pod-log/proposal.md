# Proposal: log the reference links of each alternatives pod (#10261)

## Why

Issue #10261 reports that no line `The reference step of #<n> verified <url> (<provider>, mode plan: not written).` reaches Loki since the alternatives check runs in its own Workflow pod (#9917, #9947). The relevance measure of #8896 reads these lines from Loki to take a sample of links, so it cannot start. In mode `plan`, the default of `roadmap.alternatives.references`, the lines are the only place where a verified URL is visible: the result line of the job holds the count `references=<n>` and no URL.

The cause is one list. The `publish` container of `k8s/devops/workflowtemplate-roadmap-alternatives.yaml` runs `devops roadmap alternatives --job-item <n> --phase publish`. The command enters `job_lines_to_stderr` for a `--job-item` run (`src/devops_cli/commands/roadmap_jobs.py:314-318`) and then runs `publish_alternatives`, which runs the reference step. `job_lines_to_stderr` adds a stderr handler to the loggers of `_LINE_LOGGERS` only (`src/devops_cli/roadmap/job_result.py:58-62`): `attempt_evaluation`, `round_log` and `job_result`. The link line is an `INFO` record of the logger `devops_cli.roadmap.references.step`, which is not in the list, so the pod drops it. The Service has `devops_cli` at `INFO` with a JSON handler (`src/devops_cli/server/json_logs.py`, `service_log_config`), so the Service wrote the lines until the move.

## What Changes

- The link line of `ReferenceStep._log_plan` moves to its own logger, `devops_cli.roadmap.references.links`. The text of the line does not change.
- `_LINE_LOGGERS` of `job_result.py` lists that logger, so `job_lines_to_stderr` writes the link line to stderr as one JSON line with `time`, `level`, `logger` and `message`, as it does for the round lines and the result line.
- The name of the logger is the constant `CONST_REFERENCE_LINKS_LOGGER` in `config/constants.py`, because `job_result.py` and `references/step.py` read it.
- No other `INFO` line of the step reaches stderr. The logger of the step stays out of `_LINE_LOGGERS` (see `design.md`).
- The change is observable (a Job pod writes a line that it did not write), so it carries a spec delta in `log-records`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `log-records`: a new requirement says that a Job pod writes each verified link of the reference step to stderr in mode `plan`, and no other `INFO` line of the step.

## Impact

- `src/devops_cli/roadmap/job_result.py`, `src/devops_cli/roadmap/references/step.py`, `src/devops_cli/config/constants.py`, `tests/roadmap/references/test_reference_step.py`, `docs/roadmap/alternatives.md`.
- No setting, no command, no manifest and no dependency changes.
- After the release, each alternatives pod in mode `plan` adds one stderr line for each verified link, at most 6 for an item (3 permalinks and 3 documentation links). The result lines of the 7 days before the issue hold 50 verified links in 53 pods, so the added volume is about 7 lines a day.

## Feasibility

The premise is confirmed against the code and the live system.

- Code: `job_result.py:58-62` lists three loggers, and `job_lines_to_stderr` (`job_result.py:645-680`) adds its handler to those loggers only. `step.py` logs the link with `logger.info` in `ReferenceStep._log_plan`, with `logger = logging.getLogger(__name__)`, that is `devops_cli.roadmap.references.step`. `roadmap_jobs.py:314-318` enters `job_lines_to_stderr()` when `--job-item` is set, which the `publish` container passes, and the phase then calls `publish_alternatives` and `open_reference_step`.
- Live system, read-only: a Loki query `{namespace="devops"} |= "The reference step of"` from 2026-12-14T13:51Z to 2026-12-16 returns 0 lines. The query `{namespace="devops"} |= "roadmap job result: job=alternatives"` for the same range returns 53 lines. Their `references=` values add up to 50, and 28 lines have a value above 0. From 2026-12-10 to 2026-12-14T13:51Z the first query returns 644 lines, 624 of them `verified`, and the last one comes from the pod `roadmap-service`, at 2026-12-14T13:49:24Z.
- Test: the new test of the group 1 runs the step in mode `plan` inside `job_lines_to_stderr` and finds no link line on stderr on the base commit.

The premise holds, and the fix needs no compensating code.

## Existing Tool Considered

No outside tool applies: the defect is one entry that is missing from a list of loggers of our own code. The Python `logging` module gives the handler and the logger hierarchy that the fix uses. The change adds one constant, one logger and one list entry (about 10 lines), and deletes no code. The cost is about 40k tokens and 2 hours. The whole change fits one pull request.
