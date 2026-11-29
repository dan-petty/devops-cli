## ADDED Requirements

### Requirement: Accept the template branch in the hook
The `branch-name` pre-commit hook MUST accept exact branch name `ci/repository-template` alongside `<type>/<issue>-<slug>` and `copilot/<slug>`, and state all three in its name and comment.

#### Scenario: Template branch passes the hook
- **WHEN** `.pre-commit-config.yaml` checks `ci/repository-template` against `ci/other`
- **THEN** the hook `--pattern` accepts `ci/repository-template` and refuses `ci/other`
