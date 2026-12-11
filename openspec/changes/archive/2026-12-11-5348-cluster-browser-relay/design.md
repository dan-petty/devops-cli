# Design: #5348

## Context
`deployment/browser` runs under RuntimeClass `gvisor` in namespace `research`, which refuses `kubectl port-forward` connections (#8122). Workstation sessions need a minimal, non-gVisor relay in namespace `devops` that carries `browser-client: "true"` and accepts only RBAC-authorized `kubectl port-forward`.

## Goals / Non-Goals
- **Goals**:
  - Provide a restricted-security TCP relay Deployment (`k8s/devops/browser-relay/`) that forwards TCP 3000 to `browser.research.svc.cluster.local:3000` with a 1-hour idle proxy timeout.
  - Configure the pinned Playwright MCP server in `.agents/playwright-mcp.json`, `.mcp.json`, and `kilo.jsonc` with loopback-only preview port exposure (`8821`, `8822`, `8823`) and bounded allowed origins.
  - Disable Kilo's built-in unpinned browser automation in `.vscode/settings.json`.
  - Replace all stale `port-forward -n research svc/browser` references in help text, docs, and snapshots.
- **Non-Goals**:
  - Installing Chromium in the devcontainer image.
  - Adding the `browser` MCP entry to `devops devcontainer` templates for arbitrary repositories.
  - Modifying `dan-petty/homelab` NetworkPolicies (existing `browser-clients` ingress policy already selects `browser-client: "true"` in namespace `devops`).

## Decisions
1. **Relay runtime & image**: Use `docker.io/library/nginx:1.28.3-alpine@sha256:a8b39bd9cf0f83869a2162827a0caf6137ddf759d50a171451b335cecc87d236` under the default runtime, running as UID/GID 10001 with `readOnlyRootFilesystem: true`, `emptyDir` mounts at `/tmp` and `/var/cache/nginx`, `-e /dev/stderr`, and `pid /tmp/nginx.pid`.
2. **Network isolation**: Keep `browser-relay` selected by `devops-default-perimeter-ingress` (zero pod ingress), exclude it from `devops-default-perimeter-egress`, give it `browser-client: "true"` (matching `browser-check-client` egress and `browser-clients` ingress on TCP 3000), and add `browser-relay-client` granting CoreDNS only.
3. **MCP config scope**: Commit `.agents/playwright-mcp.json` with loopback addresses and Google Fonts origins only; wire `browser` in `.mcp.json` and `kilo.jsonc` only.

## Risks / Trade-offs
- **Version drift**: Minor Playwright bumps require updating the cluster browser server (`dan-petty/infra` / `dan-petty/homelab`) alongside `pyproject.toml`; mismatches surface as HTTP 428 and are documented in `CONTRIBUTING.md` and `docs/CLUSTER.md`.
- **Relay pod restart**: Active `kubectl port-forward` sessions drop when the relay pod restarts and must be re-established.
