# Proposal: #11874

## Why

The check `claims` of `docs-audit` finds six specs that name a path which this repository does not hold. The job files at most three tickets a run, so #11867, #11868 and #11871 are only the first half. Two of the paths are out of date. Three are correct, but the sentence does not say that the file is not a tracked file of this repository.

Two causes are larger than a path:

- The spec `searxng-service` is out of date as a whole. SearXNG moved to namespace `research` on 2026-11-29 (#7816). Since then dan-petty/infra holds the manifests and dan-petty/homelab the settings, and 13 requirements here describe files of other repositories.
- Two specs and `docs/TELEMETRY.md` name a check of the metric rules. #8127 deleted that check with `tests/gate/`, so nothing fails when a change breaks one of these rules.

## What Changes

- `ai-gateway-routing` and `roadmap-pr-review` name the new path of the runner manifest. The audit does not report the second one, because it skips scenarios.
- `metric-instruments` and `project-metrics-dashboard` keep their rules and name no deleted check. Each scenario now says what a person sees, most of them with a command. The rule on range functions covers the project dashboard only: other dashboards read a gauge with `timestamp(` or with no range.
- `docs/TELEMETRY.md` loses the sentence on the deleted check.
- `devcontainer-agent-config`, `docs-site` and `research-inventory` say which tree holds the file.
- **BREAKING for the spec tree only:** `searxng-service` and `searxng-renovate-updates` go away. Each removed requirement names its new home, or says that nothing keeps it.
- `k8s-network-policies` gets the egress to SearXNG, the one part that is still a rule of this repository. The old text named three clients. There are four: `roadmap-task` was missing.
- The section "SearXNG" of `docs/CLUSTER.md` says that Renovate merges a new image by itself and that `devops k8s searxng-check` runs after the rollout. It gives the memory and CPU values of today.

## Capabilities

### Modified Capabilities

- `ai-gateway-routing`, `devcontainer-agent-config`, `docs-site`, `k8s-network-policies`, `metric-instruments`, `project-metrics-dashboard`, `research-inventory`, `roadmap-pr-review`

### Removed Capabilities

- `searxng-service`, `searxng-renovate-updates`

## Impact

- Specs, two documents, the text that `devops docs generate` writes, and the module texts of `src/devops_cli/k8s/searxng_check.py` and `src/devops_cli/telemetry/instruments.py`. No behavior, manifest or setting changes.
