## ADDED Requirements

### Requirement: A failed read ends the list
When the read of the Applications from Argo CD fails, `devops argo cd applications list` without `--watch` SHALL print the error, SHALL print no table and SHALL exit with a non-zero status.

#### Scenario: Argo CD refuses the stored token
- **WHEN** Argo CD answers HTTP 401 to the stored token and no admin password is stored
- **THEN** the command prints the message that names `argocd.token`, prints no table, and exits 1

### Requirement: A failed refresh of the watch shows the error
When a refresh of `devops argo cd applications list --watch` fails, the view SHALL show the error in place of the table, and the watch SHALL read Argo CD again at the next refresh.

#### Scenario: Argo CD refuses one refresh
- **WHEN** Argo CD refuses the first read, accepts the second read and refuses the third read, and the person then stops the watch
- **THEN** the command sends three reads, the last view shows the error and no table, and the command exits 0

#### Scenario: The table names a role style
- **WHEN** the watch shows a table whose header style is the role `heading` of `roles.ini`
- **THEN** the watch shows the table and does not stop with `MissingStyle`
