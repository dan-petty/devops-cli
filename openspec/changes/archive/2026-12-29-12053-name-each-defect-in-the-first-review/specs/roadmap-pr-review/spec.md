## ADDED Requirements

### Requirement: One reply holds the defects of the two runs
The reviewer of defects SHALL have one reply with the strongest verdict of its two runs, and with the reasons and the evidence of each run that does not answer mergeable. The evidence SHALL take turns between the runs up to 10 places. A discard with no evidence in the diff SHALL count as needs fix before the replies are joined. The reason of a run with no evidence SHALL be one line of the evidence.

#### Scenario: Each run names ten places
- **WHEN** each of the two runs answers needs fix with ten places, and the confirm run confirms them as blocking
- **THEN** the review for defects names the first five places of each run and the reason of both

#### Scenario: One run finds a defect
- **WHEN** one run answers mergeable and the other one answers needs fix, and the confirm run confirms its statement
- **THEN** the verdict is needs fix and the review for defects names the defect

#### Scenario: One run gives no place
- **WHEN** one run asks for a fix with a reason and no place, the other one names two places, and the confirm run calls only these two false
- **THEN** the verdict is needs fix, and the review for defects names the reason of the first run

#### Scenario: A discard does not use the evidence of the other run
- **WHEN** one run answers discard with no place in the diff and the other one answers needs fix with a place
- **THEN** the verdict is needs fix
