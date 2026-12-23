## RENAMED Requirements

- FROM: `### Requirement: Own-write issue deliveries refresh the cached issue without waking a lane`
- TO: `### Requirement: Own-write issue deliveries refresh the cached issue and create no Workflow`

- FROM: `### Requirement: The roadmap consumer writes the cached issue before it wakes the lane`
- TO: `### Requirement: The roadmap consumer writes the cached issue before it creates a Workflow`

## RENAMED Requirements

- FROM: `### Requirement: Own-write issue deliveries refresh the cached issue without waking a lane`
- TO: `### Requirement: Own-write issue deliveries refresh the cached issue and create no Workflow`

- FROM: `### Requirement: The roadmap consumer writes the cached issue before it wakes the lane`
- TO: `### Requirement: The roadmap consumer writes the cached issue before it creates a Workflow`

## MODIFIED Requirements

### Requirement: The payload holds the comment and the pull request marker
`GitHubWebhookPayload` SHALL parse an optional `comment` that holds `body` and `author_association`, and `WebhookIssue` SHALL parse an optional `pull_request` marker. A payload that holds neither SHALL validate as it did before.

#### Scenario: An issue comment payload
- **WHEN** a test validates an `issue_comment` payload that holds a comment and an `issue.pull_request` marker
- **THEN** the payload holds the comment body and its author association, and the issue holds the pull request marker

#### Scenario: A payload with no comment
- **WHEN** a test validates an `issues` payload that holds no comment
- **THEN** the payload holds no comment and the fields of the issue event validate as before

### Requirement: The roadmap consumer writes the cached issue before it creates a Workflow
The roadmap consumer MUST write the issue of a subscribed `issues` event into the project brain from the event payload before it creates the intake unit or the sweep of the delivery, and MUST send no GitHub request for that write. It MUST write nothing for a repository that the shared tier does not take from the process, and MUST create the Workflow as before.

#### Scenario: A labeled issue event writes the entry and creates a sweep
- **WHEN** The roadmap consumer receives an `issues` event with action `labeled` for an issue of a Service repository whose payload holds `private: false`.
- **THEN** The fake tier holds the new label set with the event time, and the fake cluster holds one `roadmap-sweep` Workflow.

### Requirement: The payload holds the release fields
The model `GitHubWebhookPayload` SHALL parse the optional `release` object of a `release` delivery into `WebhookRelease`, with the fields `draft`, `prerelease` and `published_at`. `published_at` SHALL be optional, so a delivery of a draft still validates and reaches the refusal instead of answering 400. The model SHALL ignore every other field of the release object.

#### Scenario: A published release payload parses
- **WHEN** a test validates a `release` payload with the action `published`, the two flags and the publication time
- **THEN** the payload release holds the publication time, and `draft` and `prerelease` are false

### Requirement: The consumer refuses an unwanted release delivery
The roadmap consumer SHALL refuse a `release` delivery before any GitHub request when its action is not `published`, when the release is a draft, when it is a prerelease, or when it carries no publication time. It SHALL answer each with `CONST_SERVICE_STATUS_RELEASE_REFUSED`, which counts as `ignored`, and SHALL create no Workflow.

#### Scenario: An unwanted release is refused
- **WHEN** a test sends a signed `release` delivery with the action `created`, one of a draft, one of a prerelease and one whose release holds no publication time
- **THEN** each delivery is answered with `CONST_SERVICE_STATUS_RELEASE_REFUSED`, no Workflow exists, and the fake GitHub client records no request

### Requirement: Own-write issue deliveries refresh the cached issue and create no Workflow
When `roadmap_consumer` refuses an `issues` delivery as an own write of the App bot, it SHALL refresh the cached issue from `payload.issue` when the shared tier takes the repository from the process and no entry exists, the stored entry has no `updated_at`, or `payload.issue.updated_at` is strictly greater than the stored one. It SHALL still return `CONST_SERVICE_STATUS_OWN_WRITE`, count outcome `self`, make no GitHub request, and create no Workflow.

#### Scenario: A newer own-write issue webhook updates the brain entry
- **WHEN** `valkey-devops` holds an issue of a public repository cached at `T0` with `Status: In Progress`, and an App-bot `issues` webhook arrives for that issue with `updated_at` at `T1 > T0` and `Status: In Review`
- **THEN** the route answers HTTP 200 with `{"status": "ignored_own_write"}`, counts outcome `self`, creates no Workflow, and updates `valkey-devops` to `Status: In Review`

#### Scenario: A stale or same-second own-write webhook does not clobber a fresher cached entry
- **WHEN** `valkey-devops` holds an issue of a public repository cached at `T1`, and an App-bot `issues` webhook arrives with `updated_at <= T1` (or with `comment` present or `pull_request` set)
- **THEN** the route answers HTTP 200 with `{"status": "ignored_own_write"}` and keeps the existing brain entry unchanged

### Requirement: A delivery gives the visibility of its repository
The model `WebhookRepository` SHALL parse the optional field `private` of the repository of a delivery. The roadmap consumer SHALL take the visibility of the repository from that field, else from the answer of the visibility check that the process holds, and SHALL take it as unknown when it has neither. It SHALL write the issue of a private repository only when the process sends the ACL user `sweep`, and SHALL send no GitHub request for the visibility.

#### Scenario: A delivery of a private repository writes no key
- **WHEN** the roadmap consumer receives a signed `issues` delivery whose payload holds `private: true`, and an own-write delivery of the same repository, and the process sends no ACL user
- **THEN** the first delivery is answered with HTTP 202 and creates a sweep, the `valkey_server` fake holds no key, and `devops_cli_brain_writes_total{store="issue",result="private"}` rises by two

#### Scenario: A delivery of a private repository under the sweep user
- **WHEN** the roadmap consumer receives a signed `issues` delivery whose payload holds `private: true`, and the process sends the `sweep` user
- **THEN** the `valkey_server` fake holds the key `valkey:roadmap:v1:issue:<owner>/<name>:<number>` of the issue

#### Scenario: A delivery with no visibility
- **WHEN** the roadmap consumer receives a signed `issues` delivery whose payload holds no `private`, first in a process that holds no visibility answer and then after a public answer of the visibility check
- **THEN** each delivery is answered with HTTP 202, the first writes no key and counts `devops_cli_brain_writes_total{store="issue",result="unknown"}`, and the second writes the key of the issue
