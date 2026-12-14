## MODIFIED Requirements

### Requirement: Explain names a refine failure wait
For a New item whose job record holds `refine.failed_at` younger than the wait of `refine.failed_class` and the Priority of the item, `devops roadmap explain <issue>` SHALL print that the refine job is `no`, and the reason SHALL name the time after which refine takes the item again.

#### Scenario: A held item
- **WHEN** a New P2 item's refine round failed with a `provider` error at 12:00 UTC and the clock reads 12:10
- **THEN** the refine job is `no` and the reason names 13:00

#### Scenario: A held P1 item
- **WHEN** a New P1 item's refine round failed with a `provider` error at 12:00 UTC and the clock reads 12:03
- **THEN** the refine job is `no` and the reason names 12:05

#### Scenario: A P1 item after the short wait
- **WHEN** a New P1 item's refine round failed with a `provider` error at 12:00 UTC and the clock reads 12:10
- **THEN** explain does not say that the wait holds the item
