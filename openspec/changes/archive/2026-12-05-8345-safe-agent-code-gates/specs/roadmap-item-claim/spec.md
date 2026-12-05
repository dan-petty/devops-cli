## MODIFIED Requirements

### Requirement: A claim sets the owner label of one owner
`devops roadmap claim <issue> --as agent|human` SHALL set `owner/agent` or `owner/human`, remove other `owner/*` labels, leave matching owners unchanged, allow `human` or work-free `agent` claims on `owner/service`, and raise `RoadmapClaimError` naming any blocking owner.

#### Scenario: A free Item
- **WHEN** an agent claims an Item that holds no `owner/*` label
- **THEN** the Item holds `owner/agent` and no other `owner/*` label

#### Scenario: Agent claims a free service item
- **WHEN** An agent runs `devops roadmap claim 42 --as agent --confirm` on an item with `owner/service`, no open pull request, no branch of the Service, and no passed `publish` Job
- **THEN** the Item holds `owner/agent` and not `owner/service`

#### Scenario: A person takes an Item from the Service
- **WHEN** a person claims an Item that holds `owner/service`
- **THEN** the Item holds `owner/human` and not `owner/service`

#### Scenario: A second owner
- **WHEN** an agent claims an Item that holds `owner/human`, or a person claims an Item that holds `owner/agent`
- **THEN** the command exits 1, the message names the owner that holds the Item, and the labels do not change

#### Scenario: The same owner twice
- **WHEN** an agent claims an Item that holds `owner/agent`
- **THEN** no write is sent and the command exits 0

#### Scenario: A candidate
- **WHEN** a claim names an issue that holds no `priority/*` label
- **THEN** the command exits 1 and names the issue as no Item of the roadmap

#### Scenario: A closed issue
- **WHEN** a claim names a closed issue
- **THEN** the command exits 1 and says that the issue is closed, and a release of a closed issue clears its `owner/*` label

## ADDED Requirements

### Requirement: Agent claim stops on Service work
The claim command MUST refuse an agent claim when the Item has an open pull request or a branch whose head name holds the issue number.

#### Scenario: Service branch exists
- **WHEN** The item holds `owner/service` and has a branch `feat/42-slug` and an agent runs `devops roadmap claim 42 --as agent --confirm`
- **THEN** the command exits 1 and sends no label write

### Requirement: Agent claim stops on a passed publish Job
The claim command MUST refuse an agent claim when the Item holds a Job record that passed `publish`.

#### Scenario: A Job passed publish
- **WHEN** The item holds a passed `publish` Job record and an agent runs `devops roadmap claim 42 --as agent --confirm`
- **THEN** the command exits 1 and sends no label write

### Requirement: Claim refusal text names the agent path
The message `claim_held` and the help of `devops roadmap claim` SHALL name the agent and the person as the actors that may take an item from the Service.

#### Scenario: A person holds the item and an agent claims it
- **WHEN** The item holds `owner/human` and an agent runs `devops roadmap claim 42 --as agent --confirm`
- **THEN** the refusal message does not contain `Only a person can take an item from the Service.`
