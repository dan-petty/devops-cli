## MODIFIED Requirements

### Requirement: Publish refuses a plan that builds on closed work
`publish` SHALL read, once for each number, each issue and pull request that a dependency claim or a tracker claim of the plan names. It SHALL refuse as `plan_defect`, naming the number, a claimed pull request closed with no merge or issue closed as not done, and a completed issue that the plan says tracks work, when no clause of the plan says that it is closed. A failed read SHALL be `ci_infra`. The stage prompt SHALL tell the writer to cite the open item.

#### Scenario: A plan builds on an issue closed as not planned
- **WHEN** the design of a plan assumes the build of an issue that GitHub closed as not planned
- **THEN** `publish` records `plan_defect` whose detail names the number, and pushes no branch

#### Scenario: A plan calls a completed issue the tracker
- **WHEN** a plan says that `#10043 tracks the cause`, and #10043 is closed
- **THEN** `publish` records `plan_defect` whose detail names `#10043`

#### Scenario: A plan that names the state
- **WHEN** a plan depends on #10053 and says `Closed as not planned: #9001, #10053.`
- **THEN** `publish` reads each number once and pushes the branch of the plan

#### Scenario: A failed read
- **WHEN** GitHub refuses the read of a claimed number
- **THEN** `publish` records `ci_infra`, pushes no branch and exits 75

### Requirement: A plan that finds its premise false returns the item
`publish` SHALL return the item to New, open no plan pull request and record `refine.next_step` as `edit` when a line of the `## Feasibility` section of the proposal is the verdict `Premise verdict: false`, with any text after it. It SHALL read the premise from no other text, and a code block or a quote is no verdict. The comment SHALL hold that line with each secret masked. The stage prompt SHALL ask for one line `Premise verdict: holds` or `Premise verdict: false`.

#### Scenario: A plan that says the alert of the issue no longer exists
- **WHEN** the Feasibility section holds `**Premise verdict:** false. The alert of the issue no longer exists.`
- **THEN** the item is New, the comment holds that line, and `publish` pushes no branch and opens no pull request

#### Scenario: A plan that confirms its premise
- **WHEN** `publish` reads a proposal with the verdict `Premise verdict: holds`
- **THEN** `publish` pushes the branch of the plan

#### Scenario: Prose speaks of a false premise
- **WHEN** the verdict is `holds` and the section says `The alert is replaced by a recording rule in this change.`
- **THEN** `publish` pushes the branch of the plan

#### Scenario: A change with only a proposal
- **WHEN** the verdict is `false` and the change holds only `proposal.md` and `.openspec.yaml` with `skip_specs: true`
- **THEN** `publish` returns the item to New

### Requirement: A plan of an alert issue names its cause
`publish` SHALL refuse as `plan_defect` the plan of an incident issue of an alert when the proposal, the design and the tasks hold no line `Cause:` that names a cause. A line that says `unknown`, `none`, `n/a`, `tbd` or `not yet known`, bold or not, SHALL name none.

#### Scenario: A plan that only ends a failed run `Succeeded`
- **WHEN** the plan of an alert issue has no line `Cause:`, or the line `**Cause:** unknown`
- **THEN** `publish` records `plan_defect` with a detail that names the line, and pushes no branch

#### Scenario: A plan that names its cause
- **WHEN** the plan of an alert issue has the line `Cause:` with a cause
- **THEN** `publish` pushes the branch of the plan

### Requirement: A plan that parses outside output names its sample
`publish` SHALL refuse as `plan_defect` a plan with no `Sample source:` line when one line says that the code parses or decodes output and holds a command, of a tool other than `devops` and `openspec`, that asks for JSON. A section of rejected alternatives and the section `Existing Tool Considered` SHALL not count.

#### Scenario: A plan parses the output of an outside command with no sample
- **WHEN** a design says that the adapter runs `kilo run --format json` and decodes each line, with no `Sample source:` line
- **THEN** `publish` records `plan_defect` whose detail names `Sample source`, and pushes no branch

#### Scenario: The prompt asks for the line
- **WHEN** the stage agent reads its prompt
- **THEN** the prompt asks a plan that parses the output of a tool that the repository does not own for a line `Sample source:` with the capture command or the schema link

#### Scenario: A test of the repository is the source
- **WHEN** the line `Sample source:` names only a test file of the repository
- **THEN** `publish` records `plan_defect`

#### Scenario: A capture command or a schema link
- **WHEN** the line `Sample source:` holds a command of the parsed tool in a code span, or the link of a schema
- **THEN** `publish` pushes the branch of the plan

#### Scenario: A verification line parses nothing
- **WHEN** the only such command is in a `Verification:` line
- **THEN** `publish` pushes the branch of the plan

#### Scenario: A test fixture is no parser
- **WHEN** a design says that the test fixtures of `kubectl get pods -o json` move to another folder
- **THEN** `publish` pushes the branch of the plan

## ADDED Requirements

### Requirement: A claim of a cited item is an explicit statement
A claim SHALL be a number after `depends on`, `builds on`, `blocked by`, `waits for`, `assumes the build of` or `tracker`, in `after #N merges` or in a `## Dependencies` section not starting `None`. The plan says that an item tracks work with `tracked in`, `open tracker`, `cause tracker is`, `#N tracks` or `#N is the open tracker`. A code block, a quote, a quoted or code span, a negated claim and another repository's number SHALL be no claim.

#### Scenario: A citation of history
- **WHEN** a plan says `#10053 named this first`, and #10053 is closed as not planned
- **THEN** `publish` does not read #10053 and pushes the branch of the plan

#### Scenario: A number of another repository
- **WHEN** a plan says `depends on dan-petty/homelab#294 and #10053`
- **THEN** `publish` reads neither number

#### Scenario: A Dependencies section
- **WHEN** the `## Dependencies` section of a design names an issue closed as not planned
- **THEN** `publish` records `plan_defect`

### Requirement: The next run of a refused plan holds the findings
When the last plan of an item was refused as `plan_defect` and the body of the item did not change since, the task of the agent SHALL hold the findings of that refusal as data.

#### Scenario: A plan refused for closed work
- **WHEN** `publish` refuses a plan that depends on #10053, and `prepare` runs again for the item
- **THEN** the task holds the finding that names #10053

### Requirement: A sample source is a schema link or a capture command
`publish` SHALL refuse as `plan_defect` a `Sample source:` line with no schema link and no capture command of the parsed tool in a code span. A test of the repository, a link into the repository and a link of an issue or a pull request SHALL be no source. The stage prompt SHALL ask a plan that parses the output of a tool that the repository does not own for that line.

#### Scenario: Text in a code span
- **WHEN** the line says `Sample source:` and then only the words `the shape of the event` in a code span
- **THEN** `publish` records `plan_defect`

#### Scenario: A link into the repository
- **WHEN** the line holds only a link to a file of the repository
- **THEN** `publish` records `plan_defect`

### Requirement: A proposal states its premise verdict
`publish` SHALL refuse as `plan_defect`, and SHALL NOT return, the plan of a proposal whose `## Feasibility` section holds no line `Premise verdict:`, or a line whose value is neither `holds` nor `false`.

#### Scenario: A proposal with no verdict line
- **WHEN** the Feasibility section holds prose and no verdict line
- **THEN** `publish` records `plan_defect` that names the line, pushes no branch and leaves the item Ready
