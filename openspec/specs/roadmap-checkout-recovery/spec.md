# roadmap-checkout-recovery Specification

## Purpose

Shared check-out, check-in, and poll recovery protocol keeping Service item claims consistent when units crash, get evicted, OOM, time out, or check in concurrently (#5524).

## Requirements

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
The poll SHALL free check-outs for `gone`, `failed`, `deadline` (`deadline + 5m`), `evicted`, `oom`, and `succeeded` units while leaving running units, retried evicted Jobs, and `owner/human` claims unchanged, and SHALL send 0 HTTP requests under `--dry-run` while listing check-out and idle-claim reads. A refine, intake or alternatives unit runs inside the Service and has no Job or pod, so the poll SHALL free such a unit as `gone` only after its deadline has passed.

#### Scenario: Gone unit freed by poll
- **WHEN** the poll reads a checked-out stage or implement item whose unit has no Job or pod, or a refine, intake or alternatives item whose unit has no Job or pod and whose deadline has passed
- **THEN** the poll records class `gone`, clears the check-out, and releases `owner/service`

#### Scenario: In-process unit kept until its deadline
- **WHEN** the poll reads a refine, intake or alternatives check-out that has no Job or pod and whose deadline has not passed
- **THEN** the poll leaves the check-out unchanged and writes no result line, because the round of the Service still holds the unit

#### Scenario: Stage row leaves recovery to the poll
- **WHEN** `run_stage_round` runs on a repository with a stale `stage.job`
- **THEN** `run_stage_round` leaves `stage.job` unchanged and `recover_checkouts` frees it

#### Scenario: Implement check-out freed only after implement reporting settles failed or gone
- **WHEN** the poll reads an item with `implement.job` and no `implement.job_state`, versus an item with `implement.job_state` equal to `failed` or `gone`
- **THEN** the poll leaves the unreported `implement.job` unchanged and frees the settled `failed` or `gone` check-out

### Requirement: Poll releases idle agent claims and stale unmerged PR branches
The poll SHALL release up to 20 (`CONST_ROADMAP_RECOVER_MAX_CLAIM_RELEASES`) idle `owner/agent` claims per run when no open pull request, active Job, or branch commit within `CONST_ROADMAP_INBOX_CLAIM_DAYS` days holds the Item and the claim age exceeds that limit.

#### Scenario: Idle agent claim released and stale branch deleted
- **WHEN** `recover_checkouts` finds an open `owner/agent` item whose claim is older than `CONST_ROADMAP_INBOX_CLAIM_DAYS` days with no open pull request, no active Job, and no branch commit within that limit, and a branch head matches a closed unmerged pull request head
- **THEN** the pass releases `owner/agent`, writes the derived Status, deletes the matching closed-unmerged pull request branch (keeping other branches), and posts one comment naming the claim time, the last closed pull request and its close time, and each branch with its last commit time

#### Scenario: Active or recent agent claim kept
- **WHEN** an `owner/agent` item has an open pull request, an active Job, a branch commit within `CONST_ROADMAP_INBOX_CLAIM_DAYS` days, or a claim within that limit
- **THEN** the poll keeps the `owner/agent` claim unchanged

#### Scenario: Idle claim release cap
- **WHEN** more than 20 `owner/agent` items qualify as idle in one run
- **THEN** the pass releases at most 20 claims in that run

### Requirement: Checkout recovery passes only roadmap items to idle-claim recovery
`recover_checkouts` SHALL filter open repository issues through `select_items(issues)` before calling `recover_idle_claims`, so non-roadmap issues such as `<!-- devops roadmap onboard -->` with an aged `owner/agent` label do not raise `RoadmapClaimError`.

#### Scenario: Onboard issue with aged agent claim does not fail recover_checkouts
- **WHEN** `recover_checkouts` runs against a repository containing an open `<!-- devops roadmap onboard -->` issue with an aged `owner/agent` label and `claim.at` timestamp
- **THEN** `recover_checkouts` skips the non-roadmap issue and returns without raising `RoadmapClaimError`

### Requirement: A refused end write frees the unit
The store can refuse the end write of a refine or alternatives unit with `RoadmapItemChangedError`. Then the unit SHALL check in with the result `changed` in a write of its own. That write SHALL hold no other mark and no body. The error SHALL go on to the job.

#### Scenario: Another job writes the body before the end write
- **WHEN** a unit holds the check-out of an item, another job writes the body, and the unit sends its end write
- **THEN** the record holds `<job>.job_result` with the result `changed` and no `<job>.job`, and the next round can check the item out at once
