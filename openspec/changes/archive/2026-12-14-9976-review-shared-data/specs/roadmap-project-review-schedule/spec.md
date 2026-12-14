# roadmap-project-review-schedule Specification

## ADDED Requirements

### Requirement: A project review finds the data that other commands keep
Under the rule of `devops review`, a project review SHALL queue a store upload where `devops store sync` reads the queue, and SHALL read the listing snapshot where `devops roadmap intake` writes it, when the commands start in the same working directory.

#### Scenario: A git repository that is not devops-cli's own
- **WHEN** a test resolves the store upload queue and the listing snapshots in such a repository, inside a review and out
- **THEN** each resolves to one path under the user-level data root
