## ADDED Requirements

### Requirement: A retry with a fact finding runs the investigation
When the request of a refine round holds a finding of the type `false_premise` or `ignores_existing_code` in `judge_findings`, refine SHALL run the investigation for the item, with the read tools on the pinned commit, even when every decision has its source. A round whose `judge_findings` is empty, or holds findings of other types and the failure text of an earlier try only, SHALL make no investigation request for that reason. The limit of tries and the soft-cap extension SHALL stay unchanged.

#### Scenario: A retry after a false premise
- **WHEN** a round retries an item whose `refine.judge_findings` holds a `false_premise` finding, and the proposal has no open question
- **THEN** refine makes one investigation request, whose document holds the finding in `judge_findings`

#### Scenario: A round with no fact finding
- **WHEN** a round retries an item whose findings are of the type `spec_delta_wrong`, or a first round has no finding, and the proposal has no open question
- **THEN** refine makes no investigation request
