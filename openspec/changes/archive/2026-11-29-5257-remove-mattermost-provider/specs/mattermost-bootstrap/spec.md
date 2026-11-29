## RENAMED Requirements
- FROM: `### Requirement: mattermost-bootstrap-webhooks-and-slash-command`
- TO: `### Requirement: mattermost-bootstrap-webhooks`

## MODIFIED Requirements

### Requirement: mattermost-bootstrap-webhooks
The command SHALL ensure that incoming webhooks for `Alertmanager` (locked to `alerts`) and `Argo CD` (locked to `deploys`) exist, and SHALL create no slash command.

#### Scenario: Webhooks and command created
- **WHEN** incoming webhooks for `alerts` or `deploys` are not present
- **THEN** the command creates them via `mmctl --local`, extracts their authentication tokens, and issues no `mmctl command create` call

### Requirement: mattermost-bootstrap-keyring-and-secrets
The command SHALL store the extracted webhook tokens into the workstation OS keyring (`mattermost.alerts_hook`, `mattermost.deploys_hook`). When `--push-secrets` is enabled, it SHALL read the Secret table of the environment tree, of `--k8s-dir` when given, before it changes anything, and SHALL push `monitoring/alertmanager-mattermost` and `argocd/argocd-notifications-secret` from that tree.

#### Scenario: Keyring and secret push
- **WHEN** `bootstrap-mattermost` successfully provisions integrations with `--push-secrets`
- **THEN** webhook tokens are stored in the OS keyring and secret push is executed for `monitoring/alertmanager-mattermost` and `argocd/argocd-notifications-secret`

#### Scenario: The tree that the option gives
- **WHEN** `devops k8s bootstrap-mattermost --k8s-dir <tree>` runs from a repository with no environment tree
- **THEN** it reads the Secret table of `<tree>` and goes on to the cluster

#### Scenario: A tree with no Secret table
- **WHEN** `devops k8s bootstrap-mattermost --dry-run` runs with a push on a tree with no `cluster-secrets.toml`
- **THEN** it exits non-zero and names `cluster-secrets.toml` and `--k8s-dir`
