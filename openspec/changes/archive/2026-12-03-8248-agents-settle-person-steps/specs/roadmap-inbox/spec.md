## MODIFIED Requirements

### Requirement: The inbox lists each unapplied split and each alternatives question
`devops roadmap inbox` SHALL list one line for each open New item whose `refine.next_step` is `split`, and one line for each open New item whose `refine.alternatives_asked` is set. The split line SHALL show the step that clears it, which is to split the item as the refine comment proposes. The alternatives line SHALL name the covering tool that refine decided on, and ask no answer of a person. An item MAY have one line of each class.

#### Scenario: An unapplied split
- **WHEN** an open New item records `refine.next_step` as `split`
- **THEN** the output lists one line for it, in the section of the split class, with the step that clears it

#### Scenario: An alternatives question
- **WHEN** an open New item records `refine.alternatives_asked` as the URL of a covering tool
- **THEN** the output lists one line for it that names the URL of the tool, and the step names the refine section of the item

#### Scenario: A closed item with a split
- **WHEN** a closed item records `refine.next_step` as `split`
- **THEN** the output lists no split line for it
