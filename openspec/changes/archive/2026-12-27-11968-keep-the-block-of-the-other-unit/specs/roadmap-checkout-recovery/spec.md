# roadmap-checkout-recovery Specification Delta

## ADDED Requirements

### Requirement: A refused end write frees the unit
The store can refuse the end write of a refine or alternatives unit with `RoadmapItemChangedError`. Then the unit SHALL check in with the result `changed` in a write of its own. That write SHALL hold no other mark and no body. The error SHALL go on to the job.

#### Scenario: Another job writes the body before the end write
- **WHEN** a unit holds the check-out of an item, another job writes the body, and the unit sends its end write
- **THEN** the record holds `<job>.job_result` with the result `changed` and no `<job>.job`, and the next round can check the item out at once
