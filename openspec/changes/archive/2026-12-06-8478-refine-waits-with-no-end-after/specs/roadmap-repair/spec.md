## MODIFIED Requirements

### Requirement: The pass leaves an Item that a person set
The pass SHALL NOT list or change an Item whose Status label differs from the Status in the job record, an Item that holds an `owner/*` label of an agent or a person, an Item that a runner Job holds, an Item that is closed, an Item with a comment of a person after the newest comment of the job, and an Item whose refine section does not hash as `refine.section_hash`, because the write of the pass removes that section and refine has not read it yet.

#### Scenario: A person set the Status
- **WHEN** a person set Status New on an Item whose record holds Ready, and the newest comment is a filler return
- **THEN** the list does not name the Item

#### Scenario: A person replied
- **WHEN** a person commented after a filler return
- **THEN** the list does not name the Item

#### Scenario: A person replied before a comment of another job
- **WHEN** a person replied to the question of refine and the alternatives check commented after the reply
- **THEN** the list does not name the Item

#### Scenario: A person edited the section
- **WHEN** the hash of the refine section differs from `refine.section_hash`
- **THEN** the list does not name the Item, and the next refine round reads the section

#### Scenario: A person owns the Item
- **WHEN** an Item has the label `owner/human`
- **THEN** the list does not name the Item
