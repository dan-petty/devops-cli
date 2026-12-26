## ADDED Requirements

### Requirement: The user sweep sends a job proposal and a wrong flag
`ROADMAP_STATE_VALKEY_ACL_TEMPLATE` SHALL keep `sweep` without a selector on `roadmap:v1:brain-entries*`, `roadmap:v1:brain-pending-ws*` or `roadmap:v1:brain-pending-curator*`, and `sweep` SHALL send a job lesson proposal, 5 `wrong` flags of one run and the caps check of a repository with no `NOPERM`.

#### Scenario: Sweep job proposal on real Valkey
- **WHEN** a test replays the recorded replies of a real `valkey-server` 9.2.2 that loads `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` with test passwords, and runs, as `sweep`, `propose` with origin `job` for one lesson of `example/app`, then 5 `wrong` flags of one run and a 6th one, with a fixed clock, and the size read of the job digest hash of `example/app`
- **THEN** no command gives `NOPERM`, the lesson and the first 5 flags give `pending`, the 6th flag gives `refused_cap` with the rule `rate`, the size read is above 0, the record holds the exchanges of the scenario and the SHA-256 of `ROADMAP_STATE_VALKEY_ACL_TEMPLATE`
