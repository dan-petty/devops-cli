## ADDED Requirements

### Requirement: An isolated child gets the proxy address without a credential
An isolated child SHALL get `HTTPS_PROXY` and `NO_PROXY` of the environment. A proxy URL that holds user information SHALL NOT reach the child. The shell of a phase agent SHALL get the same two variables, and SHALL NOT get `DEVOPS_CLI_EGRESS_PROXY_URL`.

#### Scenario: A proxy address
- **WHEN** the environment holds `HTTPS_PROXY=http://proxy.example.com:3128` and devops-cli starts a child
- **THEN** the child gets the variable

#### Scenario: A proxy address with a password
- **WHEN** the environment holds `HTTPS_PROXY` with a user name and a password in the URL
- **THEN** the child gets no `HTTPS_PROXY`
