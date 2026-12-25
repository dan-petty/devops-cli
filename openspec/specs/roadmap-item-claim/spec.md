# roadmap-item-claim Specification

## Purpose
How an agent, a person and the Service claim a roadmap Item with one `owner/*` label, how a claim is released, and how a claim by a person ends the Job of the Service without a pull request over the work.

## Requirements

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

### Requirement: A release clears the owner label
`devops roadmap release <issue>` SHALL remove every `owner/*` label of the Item. A release of an Item with no owner SHALL send no write.

#### Scenario: A held Item
- **WHEN** a person releases an Item that holds `owner/agent`
- **THEN** the Item holds no `owner/*` label

#### Scenario: A free Item
- **WHEN** a person releases an Item that holds no `owner/*` label
- **THEN** no write is sent and the command exits 0

### Requirement: The claim commands write only with confirm
Without `--confirm`, `claim` and `release` SHALL print the plan and change nothing. With `--dry-run`, they SHALL make no request and SHALL list the requests of a run.

#### Scenario: No confirm
- **WHEN** `claim 7 --as agent` runs without `--confirm`
- **THEN** the output says that nothing was written and the Item is unchanged

#### Scenario: A dry run
- **WHEN** `claim 7 --as agent --dry-run` runs
- **THEN** the store records no write and the output lists the issue read and the label write

### Requirement: The Service claims an Item for the Job it creates
The `implement` row of the Service SHALL set `owner/service` in the write that records the Job on the Item, and SHALL remove it in the write that records the state of the ended Job. When the creation of the Job fails, it SHALL remove the label with the record. It SHALL create no Job for an Item that another owner holds when the round writes the claim, and that round SHALL not fail. It SHALL remove no label of another owner.

#### Scenario: A Job is created
- **WHEN** the round creates a Job for an Item that holds no owner
- **THEN** the Item holds `owner/service` and its record names the Job

#### Scenario: The Job ends
- **WHEN** a later round reports that the Job of an Item that holds `owner/service` ended
- **THEN** the Item holds no `owner/*` label and its record holds the state of the Job

#### Scenario: The creation fails
- **WHEN** the Kubernetes API refuses the creation of the Job
- **THEN** the Item holds no `owner/*` label, its record names no Job, and the round raises the error

#### Scenario: A person claims before the Job exists
- **WHEN** a person claims the planned Item after the plan and before the write of the round
- **THEN** no Job is created, the Item keeps `owner/human`, the round does not fail, and the round logs that it left the Item

#### Scenario: A person holds the Item when the Job is reported
- **WHEN** the round reports a Job that ended and the Item holds `owner/human`
- **THEN** the Item keeps `owner/human`

### Requirement: A claim records the Status it replaces
The claim of an agent SHALL record the Status that the Item held before the claim under the record key `claim.replaced_status`, in the same write that sets In Progress. The write that sets `owner/agent` SHALL clear the value that an earlier claim recorded.

#### Scenario: A claim of a Planned Item
- **WHEN** An agent claims an open Item that holds `status/planned`, and the claim sets In Progress.
- **THEN** The job record holds `Planned` under `claim.replaced_status` and the Item holds `status/in-progress`.

#### Scenario: A claim of an Item with no Status
- **WHEN** An agent claims an open Item that holds no `status/*` label, and the claim sets In Progress.
- **THEN** The job record holds no `claim.replaced_status` and the Item holds `status/in-progress`.

#### Scenario: A claim of an Item that is already In Progress
- **WHEN** The record of an Item holds `Ready` under `claim.replaced_status` from an earlier claim, the Item holds `status/in-progress` with no owner, and an agent claims it.
- **THEN** The job record holds no value under `claim.replaced_status`, and a release judges the open pull requests of the Item by In Progress.

### Requirement: A release of an agent claim restores the Status
`devops roadmap release <issue>` SHALL write the Status that the facts of the Item give after it clears an `owner/agent` claim of an open Item whose Status label and job record both hold In Progress: Planned when `claim.replaced_status` is Planned, In Progress while a Job holds the Item or an open pull request works on it by the work rule of the Status sweep, New when `claim.replaced_status` is New with no active Job and no such pull request, and Ready otherwise.

#### Scenario: A released Planned Item
- **WHEN** An Item holds `status/planned` with no owner, no Job and no open pull request, an agent claims it and a person releases the claim.
- **THEN** The Item holds no `owner/*` label and `status/planned`, and the start check of `devops roadmap implement` returns without raising.

#### Scenario: A released Item with no merged plan
- **WHEN** An Item holds In Progress from an agent claim, its plan is not merged, no Job holds it and no open pull request names it, and a person releases the claim.
- **THEN** The Item holds `status/ready` and no `owner/*` label.

#### Scenario: A released New Item
- **WHEN** An Item holds `status/new`, an agent claims it so `claim.replaced_status` is `New` and the Status moves to In Progress, no Job holds it and no open pull request names it, and the claim is released.
- **THEN** The Item holds `status/new` and no `owner/*` label.

#### Scenario: A released Item with an open pull request
- **WHEN** An Item holds In Progress from an agent claim and an open pull request names it, and a person releases the claim.
- **THEN** The Item holds `status/in-progress` and no `owner/*` label.

#### Scenario: A released Item with a running Job
- **WHEN** An Item holds In Progress from an agent claim and a Job holds it, and a person releases the claim.
- **THEN** The Item holds `status/in-progress` and no `owner/*` label.

#### Scenario: A released staged Item in Ready
- **WHEN** A staged Item holds `status/ready`, its record names an open plan draft, an agent claims it so the Status moves to In Progress with `claim.replaced_status` Ready, and a person releases the claim.
- **THEN** The Item holds `status/ready` and no `owner/*` label, and the start check of `devops roadmap implement` returns without raising.

#### Scenario: A released staged Item in Planned
- **WHEN** A staged Item holds `status/planned`, its record names an open plan draft, an agent claims it so the Status moves to In Progress with `claim.replaced_status` Planned, no other pull request works on it and no Job holds it, and a person releases the claim.
- **THEN** The Item holds `status/planned` and no `owner/*` label.

#### Scenario: A released staged Item with another open pull request
- **WHEN** A staged Item holds In Progress from an agent claim, its record names an open plan draft, a second open pull request whose branch names the Item is open, and a person releases the claim.
- **THEN** The Item holds `status/in-progress` and no `owner/*` label.

#### Scenario: A released staged Item whose plan draft is its delivery pull request
- **WHEN** A staged Item holds In Progress before an agent claims it, `stage.branch` and `implement.branch` of its record hold the branch of its only open pull request, `implement.result` is empty or `drafted`, and a person releases the claim.
- **THEN** The Item holds `status/in-progress` and no `owner/*` label.

#### Scenario: A released staged Item whose run yielded to the claim
- **WHEN** A staged Item holds In Progress before an agent claims it, `stage.branch` and `implement.branch` of its record hold the branch of its only open pull request, its implement run ends with `implement.result` `yielded`, and a person releases the claim.
- **THEN** The Item holds `status/ready` and no `owner/*` label.

#### Scenario: A released waiting Item whose Job stopped on the plan branch
- **WHEN** A staged Item holds `status/ready`, `stage.branch` and `implement.branch` of its record hold the branch of its only open pull request, an agent claims it and a person releases the claim.
- **THEN** The Item holds `status/ready` and no `owner/*` label.

### Requirement: A release keeps a Status that a job did not set
`devops roadmap release <issue>` MUST NOT write the Status of a closed issue, of an Item whose label is not In Progress, or of an Item whose job record does not hold In Progress.

#### Scenario: A Blocked Item
- **WHEN** An Item holds `status/blocked` with a stop of the implement job on record and an `owner/agent` claim, and a person releases the claim.
- **THEN** The Item holds `status/blocked` and no `owner/*` label.

#### Scenario: A Status that a person set
- **WHEN** An Item holds `status/in-progress`, its job record holds no In Progress Status, and a person releases an `owner/agent` claim.
- **THEN** The Item holds `status/in-progress` and no `owner/*` label.

#### Scenario: A closed issue
- **WHEN** A closed issue holds a stray `owner/agent` label and `status/planned`, and a person releases it.
- **THEN** The issue holds no `owner/*` label, still holds `status/planned`, and the store records no Status write.

### Requirement: A claim of a person or an agent ends the Job before its push
The implement job SHALL read the Item in `prepare` before it clones, at the start of `publish`, and in `publish` right before the push (#3702). When the Item holds `owner/agent` or `owner/human`, the job SHALL end the Item at once: it SHALL push nothing, open no pull request, comment the owner and the boundary, and change neither the Status nor the owner. The round that reports the Job SHALL NOT set such an Item Blocked or record `implement.stopped`.

#### Scenario: A claim before the run
- **WHEN** the Item holds `owner/agent` when `prepare` starts
- **THEN** the job runs no step, pushes nothing and comments that an agent claimed the Item

#### Scenario: A person claims while the agent runs
- **WHEN** the Item holds `owner/human` when `publish` starts
- **THEN** the job pushes nothing, opens no pull request, sets no Status, and comments that a person claimed the Item

#### Scenario: A claim while a group runs and fails
- **WHEN** the Item holds `owner/human` when `publish` gets the stop of a group
- **THEN** the job pushes nothing at the stop, opens no pull request, sets no Status, records no `implement.stopped`, and comments that a person claimed the Item

#### Scenario: A claim right before the push
- **WHEN** a person claims the Item after `publish` starts and before its push
- **THEN** the claim check before the push ends the run, and `origin` holds no new commit

#### Scenario: The Service holds the Item
- **WHEN** the Item holds `owner/service` for the whole run
- **THEN** the job runs every group and ends as before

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
