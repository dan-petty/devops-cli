## MODIFIED Requirements

### Requirement: A delivery that says that an issue left removes its entry
For a delivery `issues` with the action `transferred` or `deleted`, the roadmap consumer of the webhook route SHALL remove the brain entry of the issue of the delivery before it creates the sweep of the delivery, and SHALL write no entry from the payload of the delivery. For such a delivery whose sender is the bot of the App, the route SHALL remove the entry, SHALL write none and SHALL create no Workflow.

#### Scenario: A transferred issue and a deleted issue
- **WHEN** a signed delivery `issues` with the action `labeled` wrote the entry of issue 42 of a public repository, and a signed delivery `issues` with the action `transferred`, or with the action `deleted`, comes for issue 42
- **THEN** the route answers 202, the shared tier holds no entry of issue 42 when the Service creates the sweep and after

#### Scenario: A delivery of the App itself
- **WHEN** a signed delivery `issues` with the action `transferred`, or with the action `deleted`, whose sender is the bot of the App comes for issue 42, one time while the shared tier holds no entry of issue 42 and one time while it holds one
- **THEN** the route answers 200 each time, the shared tier holds no entry of issue 42 after each delivery, and no Workflow exists

### Requirement: Signed pull request deliveries cache state under a separate key namespace
The webhook route MUST write the pull request state (`number`, `title`, `state`, `draft`, `head_ref`, `head_sha`, `labels`, `updated_at`) of a signed `pull_request` delivery under `valkey:roadmap:v1:pull_request:<owner>/<name>:<number>` before it creates the sweep, MUST NOT replace an entry when the delivery's `updated_at` is not newer, and MUST write nothing for a private or unknown repository.

#### Scenario: Signed pull request delivery writes before the sweep and respects newest-wins
- **WHEN** a signed `pull_request` delivery arrives for a public repository, followed by a delivery with an older `updated_at`
- **THEN** the brain holds the pull request entry before the Service creates the sweep, under `valkey:roadmap:v1:pull_request:<owner>/<name>:<number>`, and the older delivery leaves the stored entry unchanged
