# roadmap-service-limits Delta

## MODIFIED Requirements

### Requirement: A refused identity stops the Service
When a round fails because GitHub refused the Service's identity, the Service SHALL start no round for any repository of the installation, also in a new pod, until its halt is removed with `devops roadmap halt --clear --confirm`, SHALL send no later job of the failed round, and SHALL report the refusal once with one error log line that names the identity. A round is the work of one repository in a run of `devops roadmap sweep` or `devops roadmap metrics`.

#### Scenario: A suspended account
- **WHEN** a job fails with `gh: Sorry. Your account was suspended. (HTTP 403)` and triggers keep arriving for every repository
- **THEN** no other job starts, and exactly one error line names the account

#### Scenario: Another failure
- **WHEN** a round fails for a reason that is not a refused identity
- **THEN** the Service starts later rounds as usual
