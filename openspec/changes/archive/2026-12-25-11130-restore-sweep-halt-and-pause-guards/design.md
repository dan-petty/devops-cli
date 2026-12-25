# Design

## Context

A sweep pod runs `devops roadmap sweep` for each repository of `service.repos`, and `keep_going` already ends a run at a refused identity (#11128). See `proposal.md` for the three guards.

## Goals / Non-Goals

**Goals:**

- A refused identity stops the GitHub requests of each later run until the halt is removed.
- A pause that starts during a sweep stops the units of the next row.
- One sweep at a time works on the clone of a repository.

**Non-Goals:**

- The GraphQL hold. Nothing wrote it before #10978.
- The webhook router. It creates the sweep of an event during a halt, and that sweep sends no GitHub request.
- `RoundPause` in `server/service.py`. The change does not use it, because a sweep pod runs no Service.

## Decisions

### The halt is written around the work of one repository

`halt_on_refusal` stands around the work of one repository, so a refusal in a row, in the orphan check and in the metrics writes the same record. A halt belongs to an installation. A run with a halt still sweeps a repository of another installation.

A run with a halt ends with status 0. A nonzero status would keep one failed Workflow for each 5 minutes for 8 days. `RoadmapSweepStalled` fires after 40 minutes, because a halted sweep sends no success time.

`devops roadmap metrics` still reads the status pages of GitHub and Cloudflare during a halt. The pages are public, and the read uses no identity.

### `--skip-if-paused` marks a run that no person starts

The issue proposes to remove the option from the two templates. The sweep keeps it: the option is the one difference between a scheduled sweep and a manual one, and a manual sweep creates its units during a pause. An event cannot be that mark, because a scheduled sweep has none. The template does not change, so an old image and a new template agree.

The sweep reads the pause at its start and fails closed when the store gives no answer, as before. `service_poll_context` then makes each submitter read the pause again.

### A paused sweep is a complete sweep

It runs each row, so it sends its success time. The clause of `RoadmapSweepStalled` for a paused sweep had no series after that, and it hid a sweep that fails during a pause. The rule loses it. `devops_cli_roadmap_run_last_paused_timestamp_seconds` stays for the commands that the pause stops.

### A lost lock is a failed part

The sweep did not do all its rows, so it ends with status 1, sends no success time and names the lock and the row. The next repository has its own lock and gets its work. `owned` asks the store, because the renewal can fail with no loss of the key, and another sweep can take the key.

## Rejected alternatives

- **Stop the full sweep during a pause, and record it as the decision.** No run would then read the end of a unit or enforce a deadline.
- **Let the renewal thread set a flag.** It sees a lost lock up to 60 seconds late.
