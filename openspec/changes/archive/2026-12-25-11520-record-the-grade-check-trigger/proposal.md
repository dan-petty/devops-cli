# Proposal: #11520

## Why

`devops roadmap step grade-check` files one issue for three triggers: a drop, grade `100`, and a rise of tokens, seconds or cost (`perf`). The marker of the issue holds the grade and the failure classes, and not the trigger (#11520). In mode `on` this gives two defects for a `perf` issue:

- The issue comes back after each close. A run returns the efficiency trigger while the median stays over its limit, and it reads no closed `perf` issue.
- The issue closes with no proof. A run with no baseline has no efficiency trigger, so 7 daily checks at grade `80` close the issue.

## What Changes

- The marker holds the trigger.
- A closed `perf` issue stops a new one for its resource while the median stays over the limit at each daily check.
- An open `perf` issue closes only when the records show that the median of its resource is not over the limit. A run with no baseline changes no `perf` issue.
- The step reads the recorded baselines of its 14 daily checks with one range query, in place of the instant query for the newest one.

The change fits one pull request.

## Capabilities

### Modified Capabilities

- `roadmap-grade-check`: the marker and the end of an efficiency issue.

## Impact

- Source: `src/devops_cli/roadmap/steps/grade_check.py` and `src/devops_cli/roadmap/job_grade_report.py`.
- Document: `docs/roadmap/job-success.md`.
- The mode of the step stays `plan`. #8866 sets it to `on`.

## Feasibility

**Premise verdict:** holds. On the base, the plan of a workflow at 84% with a 7-day median 30% above the 28-day median gives the same create with the `perf` issue closed, and gives a close with the issue open and no baseline. The new tests hold the two cases.

The live Prometheus answers the range query: on 2026-12-25 each of the 14 workflows of dan-petty/devops-cli and of dan-petty/homelab with a record had one at the time of the run, with the same limits as the instant query, and up to 8 daily checks before it.

A search for the marker in the issues of dan-petty/devops-cli, dan-petty/homelab and dan-petty/infra on 2026-12-25 finds no issue that the step filed, because the step ran in mode `plan` only.

## Existing Tool Considered

No tool applies: the rules read the marker and the records of this project. Prometheus already gives the daily values through `query_range`, and the client of this project has that call. The cost is about 150k tokens and 3 hours with the checks.
