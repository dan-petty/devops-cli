# Delta Specification: roadmap-checkout-recovery (#8937)

## MODIFIED Requirements

### Requirement: Poll frees stale units and keeps active or claimed items
The poll SHALL free check-outs for `gone`, `failed`, `deadline` (`deadline + 5m`), `evicted`, `oom`, and `succeeded` units while leaving running units, retried evicted Jobs, and `owner/human` claims unchanged, and SHALL send 0 HTTP requests under `--dry-run` while listing check-out and idle-claim reads.

#### Scenario: Gone unit freed by poll
- **WHEN** the poll reads a checked-out item whose unit has no Job or pod
- **THEN** the poll records class `gone`, clears the check-out, and releases `owner/service`

#### Scenario: Stage row leaves recovery to the poll
- **WHEN** `run_stage_round` runs on a repository with a stale `stage.job`
- **THEN** `run_stage_round` leaves `stage.job` unchanged and `recover_checkouts` frees it

#### Scenario: Implement check-out freed only after implement reporting settles failed or gone
- **WHEN** the poll reads an item with `implement.job` and no `implement.job_state`, versus an item with `implement.job_state` equal to `failed` or `gone`
- **THEN** the poll leaves the unreported `implement.job` unchanged and frees the settled `failed` or `gone` check-out

## ADDED Requirements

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
