# browser-relay Specification

## Purpose

The TCP relay in namespace `devops` (`k8s/devops/browser-relay/`) and workstation Playwright MCP client configuration (`.agents/playwright-mcp.json`, `.mcp.json`, `kilo.jsonc`, `.vscode/settings.json`) that connect agent sessions and workstation scripts to the gVisor Playwright browser server in namespace `research`.

## ADDED Requirements

### Requirement: Relay manifests pass the schema and lint checks
The relay manifests in `k8s/devops/browser-relay/` SHALL pass the kubeconform schema check and the kube-linter check.

#### Scenario: Relay manifest checks
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files` and `uv run pre-commit run kube-linter --hook-stage manual --all-files` run
- **THEN** both commands exit 0 and report no finding for the relay files

### Requirement: Relay pod security
The `browser-relay` Deployment MUST run as a non-root user with a read-only root filesystem, every capability dropped, the `RuntimeDefault` seccomp profile, no mounted service account token, no service links, and small CPU and memory requests and limits.

#### Scenario: Relay pod security check
- **WHEN** `uv run pre-commit run kube-linter --hook-stage manual --all-files` runs
- **THEN** the command exits 0 and reports no run-as-non-root, no privilege and no read-only-root finding for the relay files

### Requirement: Relay network policy
The relay MUST remain selected by `devops-default-perimeter-ingress`, MUST leave `devops-default-perimeter-egress`, MUST carry the pod label `browser-client: "true"`, and MUST get the policy `browser-relay-client` with CoreDNS only.

#### Scenario: Relay policy check
- **WHEN** `uv run pytest tests/k8s/test_browser_relay.py` runs
- **THEN** the test verifies `browser-relay` is absent from `devops-default-perimeter-ingress` NotIn, present in `devops-default-perimeter-egress` NotIn, labelled `browser-client: "true"`, and granted CoreDNS only by `browser-relay-client`

### Requirement: Devops stack lists the relay
`k8s/devops/kustomization.yaml` SHALL name `browser-relay` in its `resources` list.

#### Scenario: Kustomization check
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files` runs
- **THEN** Kustomize builds `k8s/devops` including `browser-relay` and passes schema validation

### Requirement: Committed MCP config
The committed `.agents/playwright-mcp.json` MUST hold the relay endpoint `ws://127.0.0.1:13000/?browser=chromium`, the three preview ports `127.0.0.1:8821`, `127.0.0.1:8822`, and `127.0.0.1:8823` in `exposeNetwork`, connect timeout `30000`, `browser.isolated: true`, output directory `.data/agent/browser`, idle timeout `300000`, and only the three loopback preview origins plus `https://fonts.googleapis.com` and `https://fonts.gstatic.com` in `network.allowedOrigins`.

#### Scenario: MCP config validator
- **WHEN** `uv run pytest tests/k8s/test_browser_relay.py` runs
- **THEN** the test confirms every field of `.agents/playwright-mcp.json` matches the required loopback and font-host bounds

### Requirement: MCP entry scope
The `browser` stdio entry (`uv run playwright mcp --config .agents/playwright-mcp.json`) MUST be in `.mcp.json` and `kilo.jsonc` only, and no devcontainer template under `src/devops_cli/templates` MUST hold it.

#### Scenario: Entry scope validator
- **WHEN** `uv run pytest tests/k8s/test_browser_relay.py` runs
- **THEN** `.mcp.json` and `kilo.jsonc` both define the pinned `browser` command and `src/devops_cli/templates` has no `playwright mcp` reference

### Requirement: Kilo built-in browser off
`.vscode/settings.json` MUST set `kilo-code.new.browserAutomation.enabled` to `false`.

#### Scenario: Kilo setting validator
- **WHEN** `uv run pytest tests/k8s/test_browser_relay.py` runs
- **THEN** `.vscode/settings.json` has `kilo-code.new.browserAutomation.enabled` equal to `false`

### Requirement: Agent docs name the relay
The agent docs (`docs/CLUSTER.md`, `CONTRIBUTING.md`, `k8s/README.md`, and `src/devops_cli/lang/en/help.py`) MUST name `deploy/browser-relay`, the preview port rule, HTTP 428 recovery, and one `connect()` example, MUST correct the `Access` bullet of the Browser server section to the labelled pods, and MUST remove stale `port-forward -n research svc/browser` commands.

#### Scenario: Docs check and snapshot check
- **WHEN** `uv run devops docs check` and `uv run pytest tests/ai/mcp/test_mcp_tool_listing.py` run
- **THEN** both pass and no file under `src`, `docs`, `tests`, or `CONTRIBUTING.md` contains `port-forward -n research svc/browser`
