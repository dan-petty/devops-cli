## ADDED Requirements

### Requirement: Body hash on judge verdict
The `refine_judge` result line SHALL record the `body_hash` of the proposal that the judge reviewed.

#### Scenario: Judge result line holds body hash
- **WHEN** a test builds the `refine_judge` result line for a proposal body
- **THEN** the result line holds `body_hash` equal to the SHA-256 of the proposal body

### Requirement: Outcome resolution from records
The job grade report SHALL resolve each `refine_judge` verdict in the window to `held`, `not_held`, or `open` from later roadmap records of its item, with no model call.

#### Scenario: Verdict with no later record
- **WHEN** a `refine_judge` verdict for item 5905 has no later roadmap record of item 5905
- **THEN** the report marks the verdict `open`

#### Scenario: Resolver runs with no model
- **WHEN** a test runs the outcome resolver on a fixed result-line set
- **THEN** the resolver makes no model call and returns the fixed outcomes

### Requirement: Approval held or not held by records
The report SHALL mark an approved verdict `held` when a later `status/planned` label event follows it first, and `not_held` when a later `status/new` label event or different-body refusal precedes `status/planned`.

#### Scenario: Planned label after approval
- **WHEN** an approved verdict for item 5905 precedes a `status/planned` label event of item 5905
- **THEN** the report marks the approved verdict `held`

#### Scenario: Return after approval
- **WHEN** an approved verdict for item 5905 with body hash H precedes a `status/new` label event of item 5905 and no `status/planned` event
- **THEN** the report marks the approved verdict `not_held`

### Requirement: Refusal held or not held by records
The report SHALL mark a refused verdict `held` when a later `status/new` label event or different-body approval follows it, and `not_held` when a later approval reviews the same body hash.

#### Scenario: Person returns the item
- **WHEN** a refused verdict for item 5905 precedes a `status/new` label event of item 5905
- **THEN** the report marks the refused verdict `held`

#### Scenario: Later changed proposal is approved
- **WHEN** a refused verdict for item 5905 with body hash H precedes an approved verdict for item 5905 with body hash H2
- **THEN** the report marks the first refused verdict `held`

#### Scenario: Same proposal is approved later
- **WHEN** a refused verdict for item 5905 with body hash H precedes an approved verdict for item 5905 with body hash H
- **THEN** the report marks the refused verdict `not_held`

### Requirement: Judge success ratio and counts
The report SHALL count held verdicts over closed verdicts (`held + not_held`), exclude open verdicts from the ratio while keeping attempts, and show `approved=` and `refused=` counts beside `refine_judge`.

#### Scenario: Held and open verdicts set the ratio
- **WHEN** the window holds one held verdict, one `not_held` verdict, and two open verdicts
- **THEN** the `refine_judge` success ratio is `0.5`

#### Scenario: Counts in the report
- **WHEN** the window holds three approved and two refused verdicts
- **THEN** the report shows `approved=3` and `refused=2`

### Requirement: Job success page row
The `refine_judge` row of `docs/roadmap/job-success.md` SHALL name a verdict that holds as the intended result.

#### Scenario: Docs test reads the row
- **WHEN** a test reads the `refine_judge` row of `docs/roadmap/job-success.md`
- **THEN** the intended result column names a held verdict
