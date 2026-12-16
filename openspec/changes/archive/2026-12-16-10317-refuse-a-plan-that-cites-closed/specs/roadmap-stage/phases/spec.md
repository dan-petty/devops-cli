## RENAMED Requirements

- FROM: `### Requirement: The one plan check is openspec validate`
- TO: `### Requirement: The one check of the plan form is openspec validate`

## MODIFIED Requirements

### Requirement: The one check of the plan form is openspec validate
The stage job SHALL check the form of a plan with `openspec validate <change> --strict` and the refusals of publish, and with no other plan-shape check. An INFO finding SHALL count as a refusal. The text checks SHALL require no part of a plan beyond the lines that their requirements name. The plan pull request title SHALL be `docs(spec): plan #N <summary>` and its body SHALL hold `Plans #N` and `Change: <folder>` with no closing keyword.

#### Scenario: A neutral plan
- **WHEN** a test publishes a plan with a delta, a proposal and tasks that run `make test`, with no `design.md` and no `Reads` or `Changes` lines
- **THEN** publish accepts the plan, pushes the branch with the lease, and the recorded commands hold the branch check, `pre-commit --version` and `openspec validate --strict` and no other plan check

#### Scenario: An INFO-only finding
- **WHEN** a test publishes a plan for which the tool exits 0 and prints an INFO line
- **THEN** publish refuses the plan

## ADDED Requirements

### Requirement: Publish refuses a plan that builds on closed work
`publish` SHALL read, once for each number, the state of each issue and pull request that the proposal, the design and the tasks cite. It SHALL refuse as `plan_defect`, naming the number, a plan that cites a pull request closed with no merge or an issue closed as not done, or that calls a closed issue the tracker, with no statement next to the number that it is closed. A failed read SHALL be `ci_infra`. The stage prompt SHALL tell the writer to cite the open item.

#### Scenario: A plan builds on an issue closed as not planned
- **WHEN** the design of a plan assumes the build of an issue that GitHub closed as not planned
- **THEN** `publish` records `plan_defect` whose detail names the number, and pushes no branch

#### Scenario: A plan calls a completed issue the tracker
- **WHEN** a plan says that `#10043 tracks the cause`, and #10043 is closed
- **THEN** `publish` records `plan_defect` whose detail names `#10043`

#### Scenario: A plan that names the state
- **WHEN** a plan says `#10053 closed as not planned` and cites the number again
- **THEN** `publish` reads the number once and pushes the branch of the plan

#### Scenario: A failed read
- **WHEN** GitHub refuses the read of a cited number
- **THEN** `publish` records `ci_infra`, pushes no branch and exits 75
