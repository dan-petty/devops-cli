# Delta Specification: `argo-cd-apps-list`

## MODIFIED Requirements

### Requirement: Help states which source the Repo column shows
The help of `devops argo cd applications list` SHALL state that the Repo column shows the first source of an Application that has several sources.

#### Scenario: Help of the list command
- **WHEN** the user runs `devops argo cd applications list --help`
- **THEN** the output says that the Repo column shows the first source of an Application with several sources
