## ADDED Requirements

### Requirement: A local thread or process start failure is an infrastructure stop
The stop classifier SHALL give `ci_infra` to a stop whose error text names a failed thread or process start of a local command, such as `unable to create threaded lstat`, `fork failed` or `cannot fork`, and SHALL NOT give `provider` to such a stop. Its rule SHALL come before the provider rule, because the message of a refused thread start holds `temporarily unavailable`, and SHALL NOT match the bare words `Resource temporarily unavailable`.

#### Scenario: The git thread start failure is an infrastructure stop
- **WHEN** a test calls `classify_failure` with the text `git add -A failed: unable to create threaded lstat: Resource temporarily unavailable`
- **THEN** the class is `ci_infra`

#### Scenario: A fork failure is an infrastructure stop
- **WHEN** a test calls `classify_failure` with the text `git add -A failed: fork failed: Resource temporarily unavailable`
- **THEN** the class is `ci_infra`

#### Scenario: A cannot fork failure is an infrastructure stop
- **WHEN** a test calls `classify_failure` with the text `git add -A failed: cannot fork: Resource temporarily unavailable`
- **THEN** the class is `ci_infra`

#### Scenario: A provider fault stays a provider stop
- **WHEN** a test calls `classify_failure` with the text `provider returned 429: temporarily unavailable`
- **THEN** the class is `provider`
