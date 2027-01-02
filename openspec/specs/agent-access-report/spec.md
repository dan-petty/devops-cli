# agent-access-report Specification

## Purpose

The command `devops scan agents` reads GitHub repositories and reports who can change the files that AI agents obey, and what those agents can then do. It sends only read requests, and it says what it could not see.

## Requirements

### Requirement: The approval of each agent file
The report SHALL give, for each file that a coding agent reads by itself, whose approval a change needs: nobody's with a direct push, nobody's with a pull request, anyone's or an owner's. It SHALL apply the rulesets and the classic protection of the default branch together, and the CODEOWNERS file that GitHub reads. A CODEOWNERS file with no rule that requires a review from code owners SHALL NOT count as an approval.

#### Scenario: A branch that takes a direct push
- **WHEN** the default branch of a sample repository has no rule, and the repository holds `AGENTS.md`
- **THEN** the report gives one AGT001 finding with the severity HIGH

#### Scenario: A pull request with no approval
- **WHEN** the rules require a pull request and no approval, and CODEOWNERS names an owner
- **THEN** the report gives one AGT001 finding with the severity MEDIUM

#### Scenario: A review from code owners is required
- **WHEN** a rule requires a review from code owners, and CODEOWNERS names an owner for each agent file
- **THEN** the report gives no finding

### Requirement: The join with the workflows
The report SHALL raise the severity of an agent file with no approval to HIGH when a workflow runs an agent whose token can write. It SHALL raise it to CRITICAL when a person with no rights in the repository can start that agent and neither a condition nor the action of the agent limits who starts it.

#### Scenario: An agent that answers comments
- **WHEN** agent files need no approval, and a workflow runs an agent on `issue_comment` with `contents: write`
- **THEN** the worst finding is AGT001 with the severity CRITICAL, and it names the workflow

#### Scenario: An action that refuses outsiders
- **WHEN** the same workflow uses an action that starts only for people with write access
- **THEN** the worst finding has the severity HIGH, and the workflow has a LOW finding

### Requirement: The report says what it could not see
The report SHALL name each rule, tool or file that it could not read, and SHALL NOT give a finding or a clean result for it. Rules that only an administrator can read SHALL make the approval unknown, unless a rule that the report read already requires one.

#### Scenario: Classic protection that GitHub hides
- **WHEN** the branch has classic protection and GitHub refuses its settings
- **THEN** the report gives no AGT001 finding, and says that the approval is unknown

#### Scenario: A workflow scan that fails
- **WHEN** zizmor does not run
- **THEN** the report says that the workflow scan did not run, with the reason

### Requirement: The command only reads
`devops scan agents` SHALL send only GET requests, clone no repository and run no file of one. Under dry run it SHALL print its requests and send none.

#### Scenario: Dry run
- **WHEN** a test runs `devops scan agents example/open --dry-run`
- **THEN** the command prints the planned reads, and the session of the test gets no request

### Requirement: One report over several repositories
The report SHALL list the findings of all repositories together, worst first. The command SHALL exit 1 when it could not read a repository, after it prints the report of the others.

#### Scenario: One repository cannot be read
- **WHEN** a test runs the command on a sample repository and on a name that GitHub does not know
- **THEN** the report holds the sample, the command names the other one, and it exits 1

### Requirement: The check in any repository
`.github/workflows/agent-safety-check.yml` SHALL write the report on the repository that runs it to the page of the run, from the published runner image pinned by its digest. Its job SHALL have read access to the contents and no other, SHALL make no checkout, and SHALL give the container no folder of the runner and no Linux capability. The guide `docs/AGENT_SAFETY_CHECK.md` SHALL give the same file, so that another repository runs it with no change.

#### Scenario: The guide and the workflow
- **WHEN** a test reads the file in the guide and the workflow
- **THEN** the two are equal

#### Scenario: The report of a run
- **WHEN** a test runs the step of the job with a stand-in for `docker` that prints a report
- **THEN** the page of the run holds the report, and the stand-in got the token only by the name of its variable

#### Scenario: A repository that the check cannot read
- **WHEN** the stand-in prints a report and exits 1
- **THEN** the page of the run holds the report, and the step fails
