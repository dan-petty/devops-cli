# Tasks: #5348

## 1. Cluster Browser Relay Manifests
- [x] 1.1 Add `k8s/devops/browser-relay/` (`kustomization.yaml`, `configmap.yaml`, `deployment.yaml`) and reference it in `k8s/devops/kustomization.yaml`.
- [x] 1.2 Exclude `browser-relay` from `devops-default-perimeter-egress` in `k8s/devops/networkpolicy.yaml` and add `browser-relay-client` (CoreDNS only) in `k8s/devops/networkpolicy-research.yaml`.

## 2. Workstation MCP Configuration
- [x] 2.1 Commit `.agents/playwright-mcp.json` with loopback relay endpoint, preview ports `8821-8823`, `.data/agent/browser`, 300000 ms idle timeout, and bounded allowed origins.
- [x] 2.2 Add the `browser` stdio MCP entry to `.mcp.json` and `kilo.jsonc` only, and set `kilo-code.new.browserAutomation.enabled` to `false` in `.vscode/settings.json`.

## 3. Documentation, Snapshot, and Verification
- [x] 3.1 Update `src/devops_cli/lang/en/help.py`, `docs/CLUSTER.md`, `CONTRIBUTING.md`, and `k8s/README.md`, regenerate docs, and update the MCP tool listing snapshot.
- [x] 3.2 Add `tests/k8s/test_browser_relay.py` and verify `kubeconform`, `kube-linter`, `devops docs check`, and `pytest`.
