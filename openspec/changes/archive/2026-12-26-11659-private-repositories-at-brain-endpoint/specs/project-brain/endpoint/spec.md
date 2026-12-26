# Spec Delta

## ADDED Requirements

### Requirement: The brain endpoint reads each repository of service.repos and no other
The brain endpoint SHALL give the durable entries, the pending proposals, the digest and the brain index of each repository of `service.repos`, also of a private one, by the rule of `allowed_visibility`. A call for another repository SHALL give an empty answer, and a private scope outside the list and the owner scope SHALL open nothing. The docs tier SHALL give documents of a public repository only.

#### Scenario: Private repository of the service
- **WHEN** `service.repos` names a private repository and a workstation session of it calls `search`, `show`, `list` and `digest`
- **THEN** the answers hold the entries of the repository and of the owner scope, and no document of the repository

#### Scenario: Repository outside the service
- **WHEN** a call names a repository that `service.repos` does not hold, with any visibility
- **THEN** the answer holds no entry and no index hit

### Requirement: The store login makes a process the brain endpoint
A process SHALL count as the brain endpoint only when it logs in to `valkey-roadmap` as the ACL user `brainmcp`. Each entry that the role opens SHALL come from the store over that login. No argument, header or path of a call SHALL set the role. A refused login and a store that does not answer SHALL give no entry and no index hit.

#### Scenario: The name without the login
- **WHEN** a process names the user `brainmcp` and the store refuses the login or does not answer
- **THEN** a search gives no entry and no index hit of a private repository

#### Scenario: A caller of a job role names the user
- **WHEN** a call to the endpoint of a job role sends the user, the role or a private scope as an argument or a header
- **THEN** the server refuses the argument or ignores the header, and the answer holds no private entry

### Requirement: Only the brain role publishes the private scope
The tools `brain_search` and `brain_show` of the brain role SHALL publish the option `private_scope`. A job role SHALL NOT publish it and SHALL refuse a call that gives it. A process that is not the endpoint SHALL refuse the option.

#### Scenario: Job role
- **WHEN** a test lists the tools of the planning role and calls `brain_search` with `private_scope`
- **THEN** the schema holds no such option, and the call is refused before the command runs

### Requirement: An index entry of the endpoint names its scope and its visibility
The brain endpoint SHALL put the scope and the visibility of the repository on each record of the brain index. An unknown visibility SHALL count as private.

#### Scenario: Unknown visibility
- **WHEN** the RAG index does not know the visibility of a repository of `service.repos`
- **THEN** each index record of it says private, and its durable entries are the public ones only
