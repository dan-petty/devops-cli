## MODIFIED Requirements

### Requirement: Refine writes at most two comments on one item in a day
Without `--item`, a refine round SHALL leave an item alone, with no model call and no comment, when refine wrote `CONST_ROADMAP_REFINE_MAX_COMMENTS_PER_ITEM` (2) comments that carry its marker on the item in the last 24 hours. For an item of `CONST_ROADMAP_URGENT_PRIORITIES`, it SHALL count only the comments that ask a person a question. The item SHALL wait on a person with the reason in the plan, and SHALL take no place under the round's limit. Comments older than 24 hours SHALL NOT count.

#### Scenario: Two refine comments within the day
- **WHEN** refine wrote two comments that ask a person no question on a P2 item 23 hours ago, another bot replied to each, and a round runs with `--confirm`
- **THEN** the round makes no model call and writes no comment, the item waits on a person with the reason, and one warning and one count name the cap

#### Scenario: Two refine questions within the day
- **WHEN** refine asked a person two questions on a P1 item 23 hours ago, and a round runs with `--confirm`
- **THEN** the round makes no model call and writes no comment, the item waits on a person with the reason that names the questions, and one warning and one count name the cap

#### Scenario: Two status comments on a P0 item
- **WHEN** refine wrote two status comments on a P0 item in the last hour, another bot replied to each, and a round runs with `--confirm`
- **THEN** the round refines the item and writes its comment, and it names no cap

#### Scenario: Two refine comments older than the day
- **WHEN** the two comments and the replies are 25 hours old
- **THEN** the round refines the item and writes its comment

#### Scenario: Items at the cap fill no place
- **WHEN** three P0 items each hold two refine questions of the last hour, a P1 item is New, and a round runs with a limit of 3
- **THEN** the round refines the P1 item with one model call, and the three P0 items wait on a person
