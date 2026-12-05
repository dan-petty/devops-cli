# roadmap-refine/review Specification Delta (#4867)

## ADDED Requirements

### Requirement: Judge refusals extend tries up to ceiling 5 while findings fall
From `CONST_ROADMAP_REFINE_MAX_TRIES` below `CONST_ROADMAP_REFINE_MAX_TRIES_CEILING` (5) on the same body, `judge_refused` SHALL set `refine.next_step` to `retry` when the prior failed round was `judge_refused` and open findings fall, and `refine.failure` SHALL name the extension and both counts.

#### Scenario: Falling judge findings extend tries limit and report both counts
- **WHEN** An item holds `refine.tries` `2` and `judge_refused` with 2 open findings on the same body, and the judge refuses again with 1 open finding.
- **THEN** `refine.next_step` is `retry`, `refine.tries` is `3`, and `refine.failure` names the extension along with counts `2` and `1`.

### Requirement: Flat counts, other checks, and ceiling 5 fail the job
Non-`judge_refused` checks, flat or rising finding counts at try 3 or 4, and `tries >= 5` SHALL set `refine.next_step` to `failed`.

#### Scenario: Flat findings or ceiling 5 ends retries
- **WHEN** Open findings stay flat at try 3, a form check fails at try 3, or tries reach 5 even with falling findings.
- **THEN** `refine.next_step` is `failed`.
