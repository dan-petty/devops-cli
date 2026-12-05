## ADDED Requirements

### Requirement: Agent step for the services entry
The onboard report SHALL list the services entry of the environment repository as an agent step with its command, its limit and its review, and MUST NOT list it as a person step.

#### Scenario: A new service repository
- **WHEN** A test builds the report of devops repos onboard --service from a fixed new-repository input.
- **THEN** The report lists the services entry under agent steps, and no person step names the services entry.

### Requirement: Agent step for the deploy steps
The onboard report SHALL list each deploy step of the environment tree as an agent step with its command, its limit and its review, and MUST NOT list a deploy step as a person step.

#### Scenario: The deploy steps of a new service repository
- **WHEN** A test builds the report of devops repos onboard --service from a fixed new-repository input.
- **THEN** The report lists each deploy step under agent steps, and no person step names a deploy step.

### Requirement: Agent step for the overrides file
The onboard report SHALL list the devops-cli-config-overrides file of row 13 as an agent step with its command, its limit and its review, and MUST NOT list it as a person step.

#### Scenario: The overrides file of row 13
- **WHEN** A test builds the report of devops repos onboard --service from a fixed new-repository input.
- **THEN** The report lists the overrides file under agent steps, and no person step names the overrides file.

### Requirement: Agent step for the copier install
The onboard report SHALL list the install of copier as an agent step that names the devtools image, and MUST NOT list it as a person step.

#### Scenario: The copier install of a new repository
- **WHEN** A test builds the report of devops repos onboard --service from a fixed new-repository input.
- **THEN** The report lists the install of copier under agent steps with the devtools image, and no person step names the install of copier.

### Requirement: Person steps that stay with a person
The onboard report SHALL keep the App install, a token scope, the App webhook URL, a paid plan for rulesets and the merge of the template pull request under person steps.

#### Scenario: The steps that GitHub keeps for a person
- **WHEN** A test builds the report of devops repos onboard --service from a fixed new-repository input.
- **THEN** Each of the five steps stays under person steps.

### Requirement: Each agent step names its limit and its review
Each agent step SHALL name its action, the command when the step runs one, its limit and the review by a second agent, and MUST NOT name a merge of a pull request.

#### Scenario: The words of each agent step
- **WHEN** A test reads each agent step of the report of devops repos onboard --service.
- **THEN** Each step names an action, its command when it has one, a limit and a review by a second agent, and no step names a merge of a pull request.

### Requirement: Agent steps section before person steps
The onboard report SHALL put the agent steps in an Agent steps section before the Person steps section.

#### Scenario: The order of the report sections
- **WHEN** A test builds the report of devops repos onboard --service from a fixed new-repository input.
- **THEN** The Agent steps section comes before the Person steps section.
