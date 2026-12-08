---
status: accepted
date: 2026-12-08
decision-makers: [owner]
issue: 9121
amends: ["0032", "0041", "0046", "0060"]
body-hash: d7600dc86f1704794f8be26fbcd79321dacbc8cde2b423e444fd0c0ffec711b2
---

# Five repositories form a strict dependency DAG

## Context and Problem Statement

Five repositories hold the toolchain, workflows, templates, product and cluster configuration: `dan-petty/devtools`, `dan-petty/github-workflows`, `dan-petty/infra`, `dan-petty/devops-cli` and `dan-petty/homelab`. Three earlier decisions left circular dependencies and duplicate Renovate updates across them. [ADR 0032](0032-infrastructure-templates-live-in-four-homes.md) and [ADR 0060](0060-self-hosted-renovate-updates-each-pin-in-its-manifest.md) keep shared Renovate presets in `dan-petty/infra`, while `dan-petty/infra` calls `dan-petty/github-workflows` and `dan-petty/devtools` extends both. [ADR 0041](0041-opentofu-holds-the-repository-settings.md) and [ADR 0046](0046-an-agent-applies-the-github-settings-root-after-the-merge.md) place the live account OpenTofu root `tf/github/dan-petty` inside public `dan-petty/infra`. Meanwhile `infra/helm/*/test-chart/Chart.yaml` pins the same upstream Helm charts as `dan-petty/homelab`, opening duplicate Renovate pull requests for every chart release. On 2026-12-08 the owner approved a strict five-layer DAG.

## Decision Drivers

- Remove every circular dependency across the five repositories.
- Eliminate duplicate Renovate pull requests for Helm charts and daily workflow release cascades.
- Keep `dan-petty/infra` a pure, stateless public IaC template repository with no live account state.
- Keep `dan-petty/homelab` limited to environment-specific configuration and live account roots.

## Considered Options

- **Move Renovate presets to `dan-petty/github-workflows`, make `dan-petty/devtools` a self-contained leaf, float `infra` test-charts with Renovate disabled, and move `tf/github/dan-petty` to `dan-petty/homelab`**: chosen.
- **Create a sixth `renovate-config` leaf repository**: rejected, because `dan-petty/github-workflows` already owns shared CI workflows and the Copier repository template.
- **Keep Renovate presets in `dan-petty/infra`**: rejected, because it preserves the cycle between `dan-petty/infra` and `dan-petty/github-workflows`.
- **Group `infra/helm/*/test-chart/` updates into a scheduled Renovate pull request**: rejected, because floating test-charts validated against the latest upstream chart in CI remove test-chart Renovate churn completely.
- **Wrap upstream Helm charts as umbrella charts in `dan-petty/infra`**: rejected, because multi-source Argo CD keeps per-application chart version rollbacks independent in `dan-petty/homelab`.
- **Keep live `tf/github/dan-petty` inside `dan-petty/infra` or move it to a new `github-config` repository**: rejected, because `dan-petty/homelab` already holds live private account roots and keeping live state in `dan-petty/infra` breaks pure-template boundaries.

## Decision Outcome

Chosen option: "Move Renovate presets to `dan-petty/github-workflows`, make `dan-petty/devtools` a self-contained leaf, float `infra` test-charts with Renovate disabled, and move `tf/github/dan-petty` to `dan-petty/homelab`", because every dependency points strictly downward through five acyclic layers.

**Strict five-layer DAG.** Dependencies flow strictly downward from higher layers to lower layers:

- **Layer 0 (`dan-petty/devtools`)**: self-contained leaf container image with no Copier template, no reusable workflow callers, and a standalone `.github/renovate.json`.
- **Layer 1 (`dan-petty/github-workflows`)**: reusable CI workflows, Copier repository template, and shared Renovate presets (`renovate/base.json`, `renovate/k8s.json`). Non-security `devtools` updates batch weekly on Monday.
- **Layer 2 (`dan-petty/infra`)**: pure public IaC template library (Helm values templates, Kustomize bases and components, Ansible collection `dan_petty.infra`, OpenTofu modules and generic examples). No live account state.
- **Layer 3 (`dan-petty/devops-cli`)**: CLI, Service, and `k8s/devops` product base. Product code configures `tf converge` roots via `tf.converge_roots` instead of hardcoding `dan-petty/infra`.
- **Layer 4 (`dan-petty/homelab`)**: private environment configuration, environment overrides over `dan-petty/infra` templates, and live account OpenTofu roots (`tf/github/dan-petty` and `tf/github/dan-petty-private`).

**Floating test-charts in `dan-petty/infra`.** Each `helm/<chart>/test-chart/Chart.yaml` in `dan-petty/infra` uses a floating dependency constraint (`"*"`) with no committed `Chart.lock`. `infra/.github/renovate.json` disables Renovate on `helm/*/test-chart/**`. `scripts/k8s-validate.sh` in `dan-petty/github-workflows` resolves floating test-charts with `helm dependency update --skip-refresh`, verifies repository index digests, and removes the temporary `Chart.lock`.

**Live `tf/github/dan-petty` moves to `dan-petty/homelab`.** This amends ADR 0032 section 8, ADR 0041 section 1, and ADR 0046. Both `tf/github/dan-petty` and `tf/github/dan-petty-private` live under `dan-petty/homelab/tf/github/` and call `tf/modules/github-repository` at a release tag of `dan-petty/infra`. Because agents merge pull requests in `dan-petty/homelab`, both roots require the two-run saved-plan SHA-256 review gate of `devops tf converge`.

### Consequences

- Good, because all circular repository dependencies disappear and every dependency edge is acyclic.
- Good, because duplicate Helm chart Renovate pull requests and daily `devtools` release cascades stop.
- Good, because `dan-petty/infra` holds only stateless, reusable IaC templates.
- Bad, because `dan-petty/devtools` maintains its own inline `pr-title.yml`, `release.yml` and `.github/renovate.json`.
- Bad, because a breaking upstream Helm chart release can fail `infra` CI on a later unrelated pull request until the template adapts.

### Confirmation

- `tests/invariants/test_adr_records.py` checks this record and its reciprocal amendment links.
- `tests/tf/test_converge.py` checks configurable `tf.converge_roots` and saved-plan review gating for `tf/github/dan-petty` in `dan-petty/homelab`.
- `tests/test-renovate-presets.sh` and `tests/test-k8s-validate.sh` in `dan-petty/github-workflows` verify preset rules and floating test-chart resolution.
- `tests/test-k8s-bases.sh` in `dan-petty/infra` fails if any `helm/*/test-chart/` pins a version or commits `Chart.lock`.

## More Information

- Issues: `dan-petty/devtools#273`, `dan-petty/github-workflows#196`, `dan-petty/infra#477`, `dan-petty/infra#478`, `#9121`, `dan-petty/homelab#1102`, `dan-petty/homelab#1103`.
- Amended records: [ADR 0032](0032-infrastructure-templates-live-in-four-homes.md), [ADR 0041](0041-opentofu-holds-the-repository-settings.md), [ADR 0046](0046-an-agent-applies-the-github-settings-root-after-the-merge.md), [ADR 0060](0060-self-hosted-renovate-updates-each-pin-in-its-manifest.md).

## Status History

- 2026-12-08: Accepted by owner decision on the five-repository DAG and Renovate deduplication (#9121).
