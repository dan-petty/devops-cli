## ADDED Requirements

### Requirement: A round takes every P0 item first
A refine round without `--item` SHALL take each refinable P0 item before any other item, in an open milestone or in the backlog. The order inside the P0 items, and the order of the other items, SHALL stay the order of the places: the open milestones, then the P0 and P1 items of the backlog, then the other New items of the backlog.

#### Scenario: A new P0 item in the backlog and a P3 item in a milestone
- **WHEN** an open milestone holds a New P3 item, the backlog holds a New P0 item, and the round has a limit of 1
- **THEN** the round takes the P0 item

#### Scenario: P0 items of a milestone and of the backlog
- **WHEN** an open milestone holds a New P0 item and a New P3 item, the backlog holds a New P0 item, and the round has a limit of 3
- **THEN** the round takes the P0 item of the milestone, the P0 item of the backlog and then the P3 item of the milestone
