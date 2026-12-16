# Spec Delta

## ADDED Requirements

### Requirement: The runner image has a passwd entry for user 10001
The runner image SHALL hold a passwd entry for user ID 10001 with the home `/home/devops`, because a runner Job runs as that user and OpenSSH refuses a user ID with no passwd entry. The `runner-smoke` stage of `smoke.Dockerfile` SHALL fail without it.

#### Scenario: OpenSSH starts as user 10001
- **WHEN** the `runner-smoke` stage runs `ssh -G localhost` as user 10001 on the built runner image
- **THEN** the step exits 0, and `getent passwd 10001` gives the home `/home/devops`
