# Roadmap Checkout Recovery Specification

## Purpose

Shared check-out, check-in, and poll recovery protocol keeping Service item claims consistent when units crash, get evicted, OOM, time out, or check in concurrently (#5524).

## ADDED Requirements

### Requirement: Check-out before work
A job SHALL write `<job>.job`, `<job>.job_at`, and `<job>.job_deadline` to the item record before its first write of work.

#### Scenario: Job starts with no check-out
- **WHEN** `refine`, `intake`, `alternatives`, or `stage` starts work on an item with no check-out record
- **THEN** the job writes `<job>.job`, `<job>.job_at`, and `<job>.job_deadline` before any work mark

### Requirement: Check-in only for own unit
A check-in SHALL write `<job>.job_result` and clear `<job>.job*` in one write only when `<job>.job` names the job's own unit.

#### Scenario: Check-in with another unit
- **WHEN** a job reaches its end write and `<job>.job` names a different unit
- **THEN** the end write writes no `<job>.job_result` and leaves the check-out unchanged

### Requirement: Poll frees stale units and keeps active or claimed items
The poll SHALL free check-outs for `gone`, `failed`, `deadline` (`deadline + 5m`), `evicted`, `oom`, and `succeeded` units while leaving running units, retried evicted Jobs, `owner/human`, and `owner/agent` claims unchanged, and sending 0 HTTP requests under `--dry-run`.

#### Scenario: Gone unit freed by poll
- **WHEN** the poll reads a checked-out item whose unit has no Job or pod
- **THEN** the poll records class `gone`, clears the check-out, and releases `owner/service`

#### Scenario: Stage row leaves recovery to the poll
- **WHEN** `run_stage_round` runs on a repository with a stale `stage.job`
- **THEN** `run_stage_round` leaves `stage.job` unchanged and `recover_checkouts` frees it

#### Scenario: Implement check-out freed only after implement reporting settles failed or gone
- **WHEN** the poll reads an item with `implement.job` and no `implement.job_state`, versus an item with `implement.job_state` equal to `failed` or `gone`
- **THEN** the poll leaves the unreported `implement.job` unchanged and frees the settled `failed` or `gone` check-out
