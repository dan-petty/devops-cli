# Spec Delta

## ADDED Requirements

### Requirement: The users agent and brain read the maintenance pause
`ROADMAP_STATE_VALKEY_ACL_TEMPLATE` SHALL give `agent` the read selector `%R~roadmap:pause` in its line and `brain` the read selector `%R~roadmap:pause` in its line, so each reads the pause and neither writes it. `agent` SHALL keep its read-only patterns, and `brain` SHALL keep its write on `roadmap:v1:brain-*`.

#### Scenario: The lines of the two users
- **WHEN** a test plans the push of `devops/valkey-roadmap-auth` on the fake cluster with an empty keyring
- **THEN** the second line of `users.acl` holds `%R~roadmap:pause` and `~roadmap:v1:brain-*`, the third line holds `%R~roadmap:pause` and `%R~roadmap:v1:brain-*`, and neither holds `~roadmap:pause` without `%R`

#### Scenario: agent reads the pause and writes no part of it
- **WHEN** a test replays the recorded replies of a real `valkey-server` that loads `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` with test passwords, and sends `GET roadmap:pause` and `PTTL roadmap:pause` as `agent`, then `SET roadmap:pause x` as `agent`
- **THEN** the server answers the value and the TTL, and refuses the `SET` with `NOPERM`
