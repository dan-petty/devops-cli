## REMOVED Requirements

### Requirement: Token authorization on slash command endpoint
**Reason**: The Mattermost `/roadmap` slash command provider is removed (#5257).
**Migration**: Follow-up `#6587` deletes the live slash command in Mattermost.

### Requirement: Form urlencoded payload and responder execution
**Reason**: The Mattermost webhook provider and `/roadmap` responder are removed (#5257).
**Migration**: None.

### Requirement: Roadmap slash command parsing and status reply
**Reason**: The `/roadmap` Mattermost slash command is removed (#5257).
**Migration**: Inspect service state in Grafana dashboards and Kubernetes logs.

### Requirement: Chat command metrics
**Reason**: `devops_cli_service_chat_commands_total` is removed with `/roadmap` (#5257).
**Migration**: None.

### Requirement: Mattermost internal connection and network policies
**Reason**: Mattermost no longer calls `roadmap-service` on port 8000 (#5257).
**Migration**: Follow-up `dan-petty/homelab#295` updates Mattermost-side environment manifests.
