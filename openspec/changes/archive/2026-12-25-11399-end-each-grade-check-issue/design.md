# Design

## Context

Each run of the step reads 14 daily checks. Each check counts the attempts of 7 days, so one missed first pass stays in the checks of 7 days. The step keeps no state between two runs: the grade issue and its marker are its only memory. See `proposal.md` for the defect.

## Goals / Non-Goals

**Goals:**

- Each grade issue has one defined end.
- The step does not file a grade-100 issue again in the period that a person or an agent checked.

**Non-Goals:**

- The trigger for a drop, and a second issue for the same efficiency rise after a close.
- The mode `on` (#8866).

## Decisions

### The close time of the issue marks the grade-100 period

`_index_closed_measure_checks` gives the newest `closed_at` of the grade-100 issues of each workflow key. The step files a new grade-100 issue only when the workflow left grade `100` in a daily check after that time. Two facts show this:

- a daily check after the close misses a first pass;
- the check before the newest one holds another grade. This is the return from `too few`, where no attempt missed a first pass.

A run on the day of the return files the issue. The daily checks before the entry are no proof: when the entry days leave the 14 checks, each workflow that holds `100` seems to enter late.

### `too few` closes the issue

The step posts one comment that names the grade and closes the issue as completed. In this project, `not planned` keeps an issue off the roadmap (`docs/roadmap/intake.md`), and a later drop must be able to file a new issue.

## Rejected alternatives

- **A start date of the period in the issue marker.** GitHub already gives `closed_at` in the search that the step sends (`IssueSearchHit` in `src/devops_cli/github/client.py`).
- **A create only on the day when the workflow enters grade `100`.** The two workflows that hold `100` now would get no issue when the mode becomes `on`.
- **Data for `stable_100_days`.** No recorded series gives the changes of a first-pass rule, and a person or an agent closes the issue after the check.

## Risks / Trade-offs

- A workflow with few attempts can move between `too few` and `100`. It gets one new issue for each return to `100`.
