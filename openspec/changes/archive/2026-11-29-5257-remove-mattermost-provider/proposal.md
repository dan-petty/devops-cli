# Proposal: #5257

## Why
The Service still declares a `mattermost` webhook provider, a `/roadmap` slash-command responder, the `devops_cli_service_chat_commands_total` counter, `mattermost.command_token`, the `DEVOPS_CLI_MATTERMOST_COMMAND_TOKEN` Deployment variable, and rule 3 of `roadmap-service-ingress`. ADR 0021 records the owner decision of 2026-11-11 to delete the Mattermost provider and its `/roadmap` command after 0 uses in 7 days (still 0 uses on 2026-11-26).

## What Changes
- Remove `WebhookProviderName.MATTERMOST`, `WEBHOOK_PROVIDERS[WebhookProviderName.MATTERMOST]`, `AuthorizationToken`, `mattermost_roadmap_responder`, `_count_chat_command`, `_format_lane_status`, and the `command_token` setting plumbing from `src/devops_cli/server/`.
- Remove `mattermost.command_token` from `CREDENTIALS`, `CLUSTER_SECRETS` (`devops/devops-cli`), constants, and `MESSAGES.serve`.
- Remove `_ensure_slash_command`, `command_token` keyring writes, and `devops/devops-cli` secret push target from `devops k8s bootstrap-mattermost` and its dry-run plan while keeping team, channel, alerts webhook, and deploys webhook steps.
- Remove `DEVOPS_CLI_MATTERMOST_COMMAND_TOKEN` from `k8s/devops/roadmap-service/deployment.yaml`, ingress rule 3 from `k8s/devops/roadmap-service/networkpolicy.yaml`, and panel `Chat: chat commands in the range` from `k8s/devops/dashboards/roadmap-service-telemetry.json`.
- Update `docs/CLUSTER.md`, `k8s/README.md`, and generated command/config/env docs, and append one Status History line to ADR 0009 and ADR 0021.
- Remove `mattermost-roadmap-slash-command`, update `mattermost-bootstrap`, and drop the chat-command label set from `roadmap-service-counters`.

## Capabilities
- Removed capability: `mattermost-roadmap-slash-command`
- Modified capabilities: `mattermost-bootstrap`, `roadmap-service-counters`

## Impact
The Service serves only `POST /webhooks/github` and accepts no `/webhooks/mattermost` requests. Starting the Service when `DEVOPS_CLI_MATTERMOST_COMMAND_TOKEN` remains in the environment still succeeds and omits `/webhooks/mattermost`. Follow-up `#6587` deletes the live `/roadmap` command in Mattermost and updates `#4575` after this pull request merges.

## Feasibility
Confirmed against source (`src/devops_cli/server/routes/webhooks.py`, `src/devops_cli/server/service.py`, `src/devops_cli/commands/k8s/mattermost_bootstrap.py`), manifests (`k8s/devops/roadmap-service/`), dashboard (`k8s/devops/dashboards/roadmap-service-telemetry.json`), and ADR 0009 / ADR 0021 (`docs/adr/`).

## Existing Tool Considered
Alternatives check on `#5257` records `not-applicable` (`Class: refactor, no model call`, `Tool: none found`). `bootstrap-mattermost` keeps `mmctl` over `kubectl exec` for team, channel, and webhook setup because `mmctl` has no declarative apply. Removing dead code builds no new tool and adds zero build or keep cost.
