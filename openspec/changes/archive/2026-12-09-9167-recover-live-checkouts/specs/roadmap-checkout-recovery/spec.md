## MODIFIED Requirements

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
