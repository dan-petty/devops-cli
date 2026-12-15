## Context

ADR 0049 delegates the roadmap step-job table to `docs/roadmap/jobs.md`, while ADR 0021 is superseded and frozen.

## Goals / Non-Goals

- **Goals:** Record the `review` step job in `docs/roadmap/jobs.md` with its Job name pattern, CronJob template, due trigger, mode setting, and detail link.
- **Non-Goals:** Modifying frozen ADRs or changing review job runtime behavior.

## Decisions

- Match the existing table column structure in `docs/roadmap/jobs.md` with an unquoted `review` cell so `git grep -n '^| review ' -- docs/roadmap/jobs.md` finds the row cleanly.
