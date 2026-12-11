# Proposal: #5348

## Why
Agents in Claude Code and Kilo on a workstation cannot take browser screenshots or load local HTML previews through the cluster browser server (`deployment/browser` in namespace `research`). The devcontainer carries no Chromium, `.claude/settings.json` disables the unpinned Playwright Claude plugin, and `kubectl port-forward` directly to `deployment/browser` fails under RuntimeClass `gvisor` (#8122).

## What Changes
- Add a minimal nginx TCP stream relay under `k8s/devops/browser-relay/` (Deployment, ConfigMap, Kustomization) running under the default container runtime as non-root UID 10001 with a read-only root filesystem, pinned by tag and digest (`docker.io/library/nginx:1.28.3-alpine@sha256:a8b39bd9cf0f83869a2162827a0caf6137ddf759d50a171451b335cecc87d236`).
- Exclude `browser-relay` from `devops-default-perimeter-egress` (`k8s/devops/networkpolicy.yaml`) while keeping it under `devops-default-perimeter-ingress`, label it `browser-client: "true"`, and add `browser-relay-client` (CoreDNS only) in `k8s/devops/networkpolicy-research.yaml`. Add `browser-relay` to `k8s/devops/kustomization.yaml`.
- Commit `.agents/playwright-mcp.json` pointing to `ws://127.0.0.1:13000/?browser=chromium`, exposing only loopback preview ports `8821`, `8822`, and `8823`, writing to `.data/agent/browser`, setting a 300000 ms idle timeout, and allowing only the three loopback preview origins plus `https://fonts.googleapis.com` and `https://fonts.gstatic.com`.
- Add the pinned `browser` stdio MCP entry (`uv run playwright mcp --config .agents/playwright-mcp.json`) to `.mcp.json` and `kilo.jsonc` only (not devcontainer templates).
- Set `kilo-code.new.browserAutomation.enabled` to `false` in `.vscode/settings.json`.
- Update `docs/CLUSTER.md`, `CONTRIBUTING.md`, `k8s/README.md`, and `src/devops_cli/lang/en/help.py` to name `kubectl port-forward -n devops deploy/browser-relay 13000:3000`, document preview ports and HTTP 428 recovery, regenerate CLI/MCP docs, update the MCP tool listing snapshot, and add static verification tests in `tests/k8s/test_browser_relay.py`.

## Capabilities

### New Capabilities
- `browser-relay`: In-cluster TCP relay in namespace `devops` and repo-scoped Playwright MCP client configuration for workstation agent browser sessions.

## Impact
- **Users & Agents**: Workstation agents can run `kubectl port-forward -n devops deploy/browser-relay 13000:3000` to reach the cluster browser server through `devops ai fetch-page`, `ai_fetch_page`, Python `connect()`, or the `browser` MCP server.
- **Cluster Security**: `browser-relay` accepts no pod ingress (only RBAC-gated `pods/portforward`) and reaches only CoreDNS and TCP 3000 in namespace `research`.
- **Documentation**: `docs/CLUSTER.md`, `CONTRIBUTING.md`, `k8s/README.md`, generated CLI/MCP docs, and the MCP tool listing snapshot are updated together.

## Feasibility
Verified before building:
- `docker run --rm ... nginx -V` on `docker.io/library/nginx:1.28.3-alpine@sha256:a8b39bd9cf0f83869a2162827a0caf6137ddf759d50a171451b335cecc87d236` lists `--with-stream`; `id nginx` is UID 101; `nginx -t -c /tmp/nginx.conf -e /dev/stderr` passes as `--user 101:101 --read-only` with tmpfs on `/tmp` and `/var/cache/nginx`.
- `uv run playwright mcp --help` on the pinned wheel lists `--config`, `--endpoint`, `--isolated`, `--output-dir`, `--idle-timeout`, and `--allowed-origins`; `coreBundle.js` confirms `browser.remoteEndpoint`, `exposeNetwork`, `outputDir`, `timeouts`, `PLAYWRIGHT_MCP_ALLOWED_ORIGINS`, and `x-playwright-browser`.
- `uv run playwright mcp --isolated </dev/null` exits 0 when stdin closes.

## Existing Tool Considered
The alternatives check of 2026-12-10 recorded verdict `in-use` for `playwright` (Apache-2.0, pinned in `pyproject.toml`), which ships both the stdio MCP server and Python `connect()` API. The Docker Official Image `nginx` (BSD-2-Clause) with its built-in `stream` module provides the TCP relay with zero custom proxy code. HAProxy and socat were rejected under the strong-copyleft license rule (`CONTRIBUTING.md`).
