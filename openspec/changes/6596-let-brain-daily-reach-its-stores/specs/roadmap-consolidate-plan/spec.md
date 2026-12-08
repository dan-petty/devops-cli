## MODIFIED Requirements

### Requirement: The plan is written after each shortlist
The run SHALL save the model output of each shortlist as soon as that shortlist is done, and SHALL write the final plan file only when every shortlist is done. It SHALL keep each judgement in `valkey-roadmap` under the digest of its case with a TTL, and SHALL read it there before a model call. A rerun over a shortlist with the same hash SHALL make no model call.

#### Scenario: A rerun makes no model call
- **WHEN** a test runs consolidate twice over the same board
- **THEN** the second run makes no judge call, and every group of its plan is marked as carried over from the earlier plan, so it proposes no new group

#### Scenario: A run in a folder with no plan and no progress file
- **WHEN** a test runs consolidate over a fake `valkey-roadmap`, removes the plan file and the progress file, and runs it again
- **THEN** the second run makes no judge call for a case that the first run judged, and it reads each judgement from the fake store

#### Scenario: Each judgement key has a TTL
- **WHEN** a test runs consolidate over a fake `valkey-roadmap` with 2 shortlists that have no judge result
- **THEN** the fake holds 2 keys under `roadmap:v1:brain-judged:<repo>:`, and the TTL of each of them is above 0

#### Scenario: A run by hand reads the judgements of the daily run
- **WHEN** a test runs `devops roadmap brain daily --confirm` with `roadmap.brain.mode` at `on` and then `devops roadmap consolidate`, with the plan file and the progress file of the daily run removed, over the same fake store and the same fake `valkey-roadmap`
- **THEN** the second run makes no judge call for a case that the daily run judged

## ADDED Requirements

### Requirement: A run stops at its USD cap
The run SHALL take a cap in USD and the price of one judge call, and SHALL stop before the next judge call would pass the cap. The plan SHALL hold the USD that the judge calls of the run cost in `spent_usd`, SHALL set `spend_exceeded` when the cap stopped the run, and SHALL hold the count of shortlists that it leaves in `unjudged`.

#### Scenario: A cap of 0.05 USD at 0.01 USD a call
- **WHEN** a test runs the job with 12 shortlists that have no judge result, a judge that costs 0.01 USD a call and a cap of 0.05 USD
- **THEN** the judge gets 5 calls, `spent_usd` is 0.05, `spend_exceeded` is true and `unjudged` is 7

#### Scenario: A run with no cap
- **WHEN** a test runs `devops roadmap consolidate` with no cap over 12 shortlists that have no judge result
- **THEN** the judge gets 10 calls, `spent_usd` is 0.10, `spend_exceeded` is false and `unjudged` is 2
