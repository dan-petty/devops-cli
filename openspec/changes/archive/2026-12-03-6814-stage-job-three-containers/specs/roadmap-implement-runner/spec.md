## MODIFIED Requirements

### Requirement: The policy pins the image and the account of a Job of the Service
The policy SHALL refuse a runner Job unless it has the init containers `prepare` and `agent` and the container `publish`, on a `CREATE` and on an `UPDATE`. A stage Job SHALL have them on a `CREATE`, and the one container of the old template only on an `UPDATE`. A planner run Job SHALL have one container. Each container SHALL run `ghcr.io/dan-petty/devops-cli/runner` or an image of that name with a tag or digest, and the pod SHALL use ServiceAccount `devops-cli` with no token.

#### Scenario: A Job with another image or account
- **WHEN** the Job from the template changes in one way: another repository, an image that only starts with the repository name, a second container, a third init container, another image of an init container, another ServiceAccount, or a token that mounts or is not set
- **THEN** the policy refuses the Job and names the rule

#### Scenario: The Job of the old template
- **WHEN** the policy checks a runner Job of one container `runner` that holds both keys
- **THEN** it refuses the `CREATE` and the `UPDATE`
