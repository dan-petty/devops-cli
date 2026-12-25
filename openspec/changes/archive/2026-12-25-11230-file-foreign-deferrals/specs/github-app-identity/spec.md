## ADDED Requirements

### Requirement: A repository scope names the repository of a token
Inside `token_repository_scope` with an `owner/name`, each request and each `gh` child SHALL have a token that names only that repository, from the installation of its owner. A scope of None SHALL give the token of the setting. The process SHALL keep one token for each repository.

#### Scenario: A scope of another repository
- **WHEN** the setting holds `example-org/app`, and the process sends a request outside a scope, in the scope of `example-org/infra`, in the scope of `other-org/web` and outside a scope again
- **THEN** the requests have the tokens of `app`, `infra`, `web` and `app`, and the process sends three token requests

## MODIFIED Requirements

### Requirement: A Job's installation token names one repository
When the setting `service.github_app.token_repository` holds `owner/name`, the installation token request outside a repository scope SHALL send `repositories` with the one entry `name` besides the permissions. With the setting empty, the request SHALL send no `repositories`. The setting SHALL have the variable `DEVOPS_CLI_SERVICE_GITHUB_APP_TOKEN_REPOSITORY`, and a value that is not `owner/name` SHALL be refused.

#### Scenario: A runner Job
- **WHEN** the setting holds `example/project` and the process mints a token
- **THEN** the request body is `{"permissions": {...}, "repositories": ["project"]}`

#### Scenario: The Service
- **WHEN** the setting is empty and the process mints a token
- **THEN** the request body holds `permissions` and no `repositories`

#### Scenario: A bad value
- **WHEN** the setting holds `project`
- **THEN** the settings refuse it
