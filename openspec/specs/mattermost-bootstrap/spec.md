# mattermost-bootstrap Specification

## Purpose
The automated bootstrapping and onboarding of Mattermost in Kubernetes clusters, configuring primary teams, notification channels, locked webhooks, slash commands, OS keyring credentials, and cluster secrets.

## Requirements

### Requirement: mattermost-bootstrap-cluster-workload
When `devops k8s bootstrap-mattermost` runs, it SHALL verify that the Mattermost pod in namespace `mattermost` is ready before attempting configuration operations.

#### Scenario: Mattermost pod not found
- **WHEN** no running Mattermost pod exists in namespace `mattermost`
- **THEN** the command exits with an error indicating Mattermost workload is unavailable

### Requirement: mattermost-bootstrap-team-and-channels
The command SHALL ensure that the specified team exists (`--team`, defaulting to the setting `mattermost.team`, whose default is `homelab`) and that public channels `alerts` and `deploys` exist in the team.

#### Scenario: Target team and channels exist
- **WHEN** team `homelab` and channels `alerts` and `deploys` already exist
- **THEN** existing IDs are reused without creating duplicates

#### Scenario: Channels missing
- **WHEN** channels `alerts` or `deploys` are missing
- **THEN** the command creates the missing channels via `mmctl --local channel create`

#### Scenario: The team of the settings
- **WHEN** `mattermost.team` is `example-team` and the command runs with `--dry-run` and no `--team`
- **THEN** the plan names the team `example-team`

### Requirement: mattermost-bootstrap-webhooks-and-slash-command
The command SHALL ensure that incoming webhooks for `Alertmanager` (locked to `alerts`) and `Argo CD` (locked to `deploys`) exist, and that custom slash command `/roadmap` exists pointing to the in-cluster roadmap service webhook URL.

#### Scenario: Webhooks and command created
- **WHEN** incoming webhooks or slash command `/roadmap` are not present
- **THEN** the command creates them via `mmctl --local` and extracts their authentication tokens

### Requirement: mattermost-bootstrap-keyring-and-secrets
The command SHALL store the extracted webhook tokens and slash command token into the workstation OS keyring (`mattermost.alerts_hook`, `mattermost.deploys_hook`, `mattermost.command_token`). When `--push-secrets` is enabled, it SHALL read the Secret table of the environment tree, of `--k8s-dir` when given, before it changes anything, and SHALL push `monitoring/alertmanager-mattermost`, `argocd/argocd-notifications-secret` and `devops/devops-cli` from that tree.

#### Scenario: Keyring and secret push
- **WHEN** `bootstrap-mattermost` successfully provisions integrations with `--push-secrets`
- **THEN** tokens are stored in the OS keyring and secret push is executed

#### Scenario: The tree that the option gives
- **WHEN** `devops k8s bootstrap-mattermost --k8s-dir <tree>` runs from a repository with no environment tree
- **THEN** it reads the Secret table of `<tree>` and goes on to the cluster

#### Scenario: A tree with no Secret table
- **WHEN** `devops k8s bootstrap-mattermost --dry-run` runs with a push on a tree with no `cluster-secrets.toml`
- **THEN** it exits non-zero and names `cluster-secrets.toml` and `--k8s-dir`

### Requirement: mattermost-bootstrap-dry-run
The command SHALL carry the `request-plan` dry-run class. In dry-run mode, it SHALL make zero external or cluster exec requests and print planned actions.

#### Scenario: Dry-run execution
- **WHEN** user executes `devops k8s bootstrap-mattermost --dry-run`
- **THEN** no kubectl exec or keyring mutation is made and planned steps are rendered

### Requirement: Running phase filter on pod lookups
Each `kubectl get pods` lookup in Mattermost bootstrap dry-run plans (`plan_k8s_bootstrap_mattermost`) and live pod resolution (`_resolve_mattermost_pod`) MUST pass `--field-selector=status.phase=Running`, and `_first_running_pod` SHALL skip `Succeeded` and `Failed` pods when selecting a `Running` pod.

#### Scenario: Dry-run plan and live resolution select a Running pod
- **WHEN** `plan_k8s_bootstrap_mattermost` plans pod discovery or `_first_running_pod` inspects a list starting with `Succeeded` or `Failed` pods followed by a `Running` pod
- **THEN** the planned argv includes `--field-selector=status.phase=Running` and `_first_running_pod` returns the `Running` pod name
