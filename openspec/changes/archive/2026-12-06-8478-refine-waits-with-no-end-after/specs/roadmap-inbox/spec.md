## MODIFIED Requirements

### Requirement: The inbox lists each New item that waits on a person in refine
`devops roadmap inbox` SHALL list one line for each open New item whose `refine.next_step` is `person`, and for each one whose `refine.returned_body_hash` equals its `refine.body_hash`. The line SHALL show the number, the age, the cause and the step that clears it. It SHALL list no line when the record holds `refine.section_hash` and the refine section does not hash as it, because the next round reads that section. The read SHALL use the job record and the body of the open issues only.

#### Scenario: A question for a person
- **WHEN** an open New item records `refine.next_step` as `person`
- **THEN** the output lists one line for it, in the section "New items that wait on a person in refine"

#### Scenario: Two returns on the same body
- **WHEN** an open New item records `refine.returned_body_hash` equal to `refine.body_hash`
- **THEN** the output lists one line that says that the stage job returned it twice on the same body

#### Scenario: A refine section that refine has not read
- **WHEN** an open New item records `refine.next_step` as `person`, and the hash of its refine section differs from `refine.section_hash`
- **THEN** the output lists no refine line for it

#### Scenario: An item that waits on nothing in refine
- **WHEN** an item records `refine.next_step` as `ready` or `blocked`, is Ready, or is closed
- **THEN** the output lists no refine line for it
