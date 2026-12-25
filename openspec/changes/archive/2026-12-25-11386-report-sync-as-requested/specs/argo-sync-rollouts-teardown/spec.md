## ADDED Requirements

### Requirement: A sync command reports the request and not the end of the sync
When Argo CD accepts the sync request of `devops argo cd fleet sync`, or of `devops argo cd gitops sync` in the mode `api`, the command SHALL give the status `Sync requested` in its table and in its JSON output, and SHALL not say `Synced`. The `status` label of `devops_cli_argo_target_sync_duration_seconds` and `devops_cli_argo_gitops_sync_total` SHALL hold the same words. When Argo CD refuses the request, the status SHALL be `Failed` and the command SHALL exit with status 1.

#### Scenario: Argo CD accepts the requests of a fleet sync
- **WHEN** `devops argo cd fleet sync web --clusters dev,staging` runs and Argo CD answers each sync request with HTTP 200
- **THEN** the command exits with status 0, the table and the JSON output give `Sync requested` for each cluster, and the JSON output counts them in `total_requested`

#### Scenario: Argo CD accepts the request of a GitOps sync
- **WHEN** `devops argo cd gitops sync --app-name root-app` runs and Argo CD answers the sync request with HTTP 200
- **THEN** the command exits with status 0 and gives `Sync requested`, and `devops_cli_argo_gitops_sync_total` counts 1 with the `status` label `Sync requested`

#### Scenario: Argo CD refuses the request
- **WHEN** one of the two commands runs and Argo CD answers the sync request with HTTP 403
- **THEN** the command gives the status `Failed` and exits with status 1

### Requirement: A fleet sync touches only the clusters that a person names
`devops argo cd fleet sync` SHALL have no default for `--clusters`. When the option is absent or holds no cluster name, a run and a dry run SHALL exit with status 2, name the option in the error, and send no request.

#### Scenario: No cluster is named
- **WHEN** `devops argo cd fleet sync` runs for the application `web` with no `--clusters`, with `--clusters ""` or with `--clusters ,`, with and without `--dry-run`
- **THEN** the command exits with status 2, the error names `--clusters`, and Argo CD gets no request
