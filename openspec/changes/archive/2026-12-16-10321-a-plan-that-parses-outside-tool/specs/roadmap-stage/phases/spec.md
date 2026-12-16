## ADDED Requirements

### Requirement: A plan that parses outside output names its sample
`publish` SHALL refuse as `plan_defect` a `Sample source:` line with no link and no command in a code span, a command that names a test being none. It SHALL refuse in the same way a plan with no such line when one paragraph says that the code parses output and holds a command, of a tool other than `devops` and `openspec`, that asks for JSON.

#### Scenario: A plan parses the output of an outside command with no sample
- **WHEN** a design says that the adapter runs `kilo run --format json` and decodes each line, with no `Sample source:` line
- **THEN** `publish` records `plan_defect` whose detail names `Sample source`, and pushes no branch

#### Scenario: The prompt asks for the line
- **WHEN** the stage agent reads its prompt
- **THEN** the prompt asks a plan that parses the output of a tool that the repository does not own for a line `Sample source:` with the capture command or the schema link

#### Scenario: A verification line parses nothing
- **WHEN** the only such command is in a `Verification:` line
- **THEN** `publish` pushes the branch of the plan

#### Scenario: A test of the repository is the source
- **WHEN** the line `Sample source:` names only a test file of the repository
- **THEN** `publish` records `plan_defect`

#### Scenario: A capture command or a schema link
- **WHEN** the line `Sample source:` holds a command in a code span or a link
- **THEN** `publish` pushes the branch of the plan
