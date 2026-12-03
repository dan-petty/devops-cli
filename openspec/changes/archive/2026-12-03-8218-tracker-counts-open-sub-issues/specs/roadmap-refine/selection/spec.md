## MODIFIED Requirements

### Requirement: Refine leaves out a tracker
The refine job SHALL leave out an open item whose open sub-issues count is above zero or that holds the label `type/epic`, whether a round selects it or `--item` names it. The open sub-issues count is the total of sub-issues minus the closed ones. It SHALL make no model call, write no body, no mark, no Status and no comment for the item. Its reason SHALL be the text of `refine_left_tracker`, and `devops roadmap explain` SHALL print that text.

#### Scenario: A round leaves out an item with sub-issues
- **WHEN** a refine round selects an open New item with two open sub-issues
- **THEN** the item waits with the tracker text of refine, and the round makes no model call and writes no body, no mark, no Status and no comment for it

#### Scenario: A round leaves out an item with the epic label
- **WHEN** a refine round selects an open New item with the label type/epic and no sub-issues
- **THEN** the item waits with the tracker text of refine, and the round makes no model call and writes no body, no mark, no Status and no comment for it

#### Scenario: A named tracker is left out
- **WHEN** `devops roadmap refine --item` names an open New item with one open sub-issue
- **THEN** the round takes no item, makes no model call, and lists the item as waiting with the tracker text of refine

#### Scenario: Explain gives the tracker reason
- **WHEN** `devops roadmap explain` reads an open New item with two open sub-issues and no refine record
- **THEN** the refine verdict is false with the tracker text, and the command writes nothing

#### Scenario: A plain item still refines
- **WHEN** a refine round selects an open New item with no sub-issues and no epic label
- **THEN** the round makes one model call, writes the item and posts one comment

#### Scenario: Only closed sub-issues
- **WHEN** a refine round selects an open New item whose sub-issues are all closed
- **THEN** the round makes one model call, writes the item and posts one comment
