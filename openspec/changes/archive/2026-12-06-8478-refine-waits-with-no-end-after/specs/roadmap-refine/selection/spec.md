## ADDED Requirements

### Requirement: A changed refine section is input for the next round
`devops roadmap refine` SHALL take an open New item with no other wait when its refine section does not hash as `refine.section_hash`, also when the record holds no `refine.section_hash` and the body holds a section. The round SHALL read that section with the body, plan the item again, write its new section and record the hash of the new section in `refine.section_hash`. A changed section SHALL be no wait, and `--item` SHALL refine such an item.

#### Scenario: A changed section gives a round
- **WHEN** an open New item records the hash of a refine section that a person then changed, and no other wait applies
- **THEN** the round takes the item, makes one model call, writes a new section, and `refine.section_hash` holds the hash of the section that the round wrote

#### Scenario: A section that refine has no record of
- **WHEN** the body of an open New item holds a refine section and its job record holds no `refine.section_hash`
- **THEN** the round takes the item, makes one model call and writes a new section

#### Scenario: A changed section under --item
- **WHEN** refine runs with `--item <number>` for an open New item whose refine section does not hash as `refine.section_hash`
- **THEN** the round makes one model call and writes a new section

#### Scenario: An item that another wait holds
- **WHEN** an open New item whose refine section does not hash as `refine.section_hash` is a tracker, or waits on an open blocker
- **THEN** the round takes no model call for the item, and the wait of the item stays
