## REMOVED Requirements

### Requirement: The roadmap consumer writes the cached issue before it creates a Workflow
**Reason**: The consumer built the cached record from `WebhookIssue`, which holds 8 fields of the
payload, so each other field of the record took a default that looks like a real value: 0 comments,
no milestone, no parent, no author and no creation time (#11307). The requirement "The roadmap
consumer removes the cached issue of a delivery" replaces it.
**Migration**: None. A delivery removes the entry, and the next read of the issue reads GitHub.

### Requirement: Own-write issue deliveries refresh the cached issue and create no Workflow
**Reason**: The own-write delivery wrote the same incomplete record from the payload. The
requirement "Own-write deliveries remove the cached issue and create no Workflow" replaces it.
**Migration**: None. The own-write delivery removes the entry, and the next read reads GitHub.

## ADDED Requirements

### Requirement: The roadmap consumer removes the cached issue of a delivery
For each delivery that it takes and whose payload carries an issue with a number, the roadmap
consumer MUST remove the cached issue entry of that issue before it creates the intake unit or the sweep of the delivery, and
MUST write no cached issue record from the payload. It MUST send no GitHub request for the removal,
MUST write nothing for a repository that the shared tier does not take from the process, and MUST
create the Workflow as before.

#### Scenario: A labeled issue event removes the entry and creates a sweep
- **WHEN** The roadmap consumer receives an `issues` event with action `labeled` for an issue of a
  Service repository whose payload holds `private: false`, and the shared tier holds a complete
  entry of that issue.
- **THEN** The fake tier holds no entry of that issue when the Service submits the sweep, the fake
  GitHub client records no request, and the fake cluster holds one `roadmap-sweep` Workflow.

#### Scenario: A comment delivery removes the entry of its issue
- **WHEN** The roadmap consumer receives an `issue_comment` event with action `created` from a
  person with write access, whose payload carries an issue that the shared tier holds.
- **THEN** The route answers 202, the fake tier holds no entry of that issue, and the fake cluster
  holds one `roadmap-sweep` Workflow.

### Requirement: Own-write deliveries remove the cached issue and create no Workflow
When `roadmap_consumer` refuses a delivery as an own write of the App bot, it SHALL remove the
cached issue entry of the issue of the payload when the payload carries an issue with a number, and
SHALL write no cached issue record from the payload. It SHALL still return
`CONST_SERVICE_STATUS_OWN_WRITE`, count outcome `self`, make no GitHub request, and create no
Workflow.

#### Scenario: A newer own-write issue webhook removes the brain entry
- **WHEN** `valkey-devops` holds a complete entry of an issue of a public repository, and an
  App-bot `issues` webhook arrives for that issue with a newer `updated_at`
- **THEN** the route answers HTTP 200 with `{"status": "ignored_own_write"}`, counts outcome
  `self`, creates no Workflow, and `valkey-devops` holds no entry of that issue

#### Scenario: An own-write comment webhook removes the brain entry
- **WHEN** `valkey-devops` holds an entry of an issue of a public repository, and an App-bot
  `issue_comment` webhook arrives for that issue
- **THEN** the route answers HTTP 200 with `{"status": "ignored_own_write"}`, creates no Workflow,
  and `valkey-devops` holds no entry of that issue

#### Scenario: An own-write webhook that carries no issue
- **WHEN** `valkey-devops` holds an entry of an issue of a public repository, and an App-bot
  `pull_request` webhook arrives whose payload holds no issue
- **THEN** the route answers HTTP 200 with `{"status": "ignored_own_write"}`, creates no Workflow,
  and `valkey-devops` keeps the entry

## MODIFIED Requirements

### Requirement: A delivery gives the visibility of its repository
`WebhookRepository` SHALL parse the optional `private` field of a delivery. The roadmap consumer
SHALL take visibility from that field, else the held answer of the visibility check, else unknown.
It SHALL remove the cached issue entry for a public repository or a private repository under the ACL
user `sweep`. For a private repository without `sweep`, it SHALL remove existing repository keys once
per private answer. It SHALL remove nothing for an unknown visibility, and send no GitHub request.

#### Scenario: A delivery of a private repository writes no key
- **WHEN** the roadmap consumer receives a signed `issues` delivery whose payload holds
  `private: true` and an own-write `issues` delivery of the same repository, the process sends no
  ACL user, and the `valkey_server` fake holds a complete entry of the issue
- **THEN** the first delivery is answered with HTTP 202 and creates a sweep, the `valkey_server`
  fake holds no key, and no sample of `devops_cli_brain_writes_total{store="issue"}` with the
  result `private` or `unknown` rises

#### Scenario: A delivery of a private repository under the sweep user
- **WHEN** the `valkey_server` fake holds the key
  `valkey:roadmap:v1:issue:<owner>/<name>:<number>` of an issue of a repository whose payload holds
  `private: true`, the process sends the `sweep` user, and a signed `issues` delivery arrives for
  that issue
- **THEN** the fake holds no key of that issue after the delivery

#### Scenario: A delivery with no visibility
- **WHEN** a signed `issues` delivery whose payload holds no `private` arrives for an issue, first in
  a process that holds no visibility answer and then after a public answer of the visibility check
  that holds an entry of the issue
- **THEN** each delivery is answered with HTTP 202, the fake keeps the key of the issue after the
  first delivery and holds no key of the issue after the second delivery, and no sample of
  `devops_cli_brain_writes_total{store="issue"}` with the result `unknown` rises
