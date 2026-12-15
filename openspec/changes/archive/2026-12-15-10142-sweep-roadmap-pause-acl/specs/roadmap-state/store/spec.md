## ADDED Requirements

### Requirement: The user sweep reads the maintenance pause without write permission
`ROADMAP_STATE_VALKEY_ACL_TEMPLATE` SHALL include `%R~roadmap:pause` on the `user sweep` line so scheduled sweep jobs passing `--skip-if-paused` (such as `roadmap-resolve`) read `roadmap:pause` while writes to `roadmap:pause` are refused with `NOPERM`.

#### Scenario: sweep reads the pause and writes no part of it
- **WHEN** a test replays the recorded replies of a real `valkey-server` that loads `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` with test passwords and runs `read_pause_for_scheduled_run` and `SET roadmap:pause x` as `sweep`
- **THEN** `read_pause_for_scheduled_run` returns the pause end time (and `None` when absent) and `SET` fails with `NoPermissionError`
