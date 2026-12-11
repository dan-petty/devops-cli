## MODIFIED Requirements

### Requirement: The users router and sweep reach the coordination keys
`router` SHALL hold `brain-*`, `limits:*`, `hold:*`, `halt:*`, `delivery:*`, `sentinel`, `roadmap:pause`, `sched:*`, `intake:*`, `release:*`, and `failures:*` under `roadmap:v1:` with `+@all -@dangerous`. `sweep` SHALL hold `limits:*`, `hold:*`, `halt:*`, `intake:*`, and `failures:*`, plus read-only `sentinel` and `brain-*`, with `+@all -@dangerous`. Neither user SHALL hold `~roadmap:v1:*` (#4565).

#### Scenario: The lines of the two users
- **WHEN** a test plans the push of `devops/valkey-roadmap-auth` on the fake cluster with an empty keyring
- **THEN** the fifth and the sixth line of `users.acl` are the `user router on` line and the `user sweep on` line with these patterns and `+@all -@dangerous`, and neither holds `~roadmap:v1:*`

#### Scenario: The sweep user writes no sentinel
- **WHEN** after the push an agent runs `kubectl -n devops exec deploy/valkey-roadmap -c valkey -- valkey-cli --user sweep --pass <password> --no-auth-warning SET roadmap:v1:sentinel x` with the password of key `sweep`
- **THEN** the command prints an error that starts with `NOPERM`
