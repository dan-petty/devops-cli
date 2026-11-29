## ADDED Requirements

### Requirement: Client ID read from the template repository
When `github.release_app_client_id` is not set, `devops repos onboard` SHALL read `RELEASE_APP_CLIENT_ID` from the `release` environment of `github.template_repository`, name that source on row 5, and emit the client ID person step only when that read finds no value.

#### Scenario: Setting absent and template repository holds the variable
- **WHEN** `github.release_app_client_id` is unset and the fake GitHub API returns `RELEASE_APP_CLIENT_ID` for `github.template_repository` on a matching repository
- **THEN** row 5 shows `present`, names the template repository as source, and adds no client ID person step

### Requirement: Once-only steps print one time per run
When running over more than one repository, `devops repos onboard` SHALL print each once-only person step once after the last report with the waiting repository count, and the private key step MUST state that one command serves each later repository.

#### Scenario: Two repositories wait for once-only steps
- **WHEN** `devops repos onboard --all --plan` runs over two repositories lacking both `RELEASE_APP_CLIENT_ID` and `RELEASE_APP_PRIVATE_KEY`
- **THEN** the output prints each once-only step once after the last report with count 2 and states one command serves each later repository
