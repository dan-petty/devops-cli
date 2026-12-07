# Proposal: #8537

## Why
[ADR 0027](docs/adr/0027-dependency-updates-come-from-self-hosted-renovate.md) describes Renovate as a `k8s/devops` CronJob and rejects the Renovate Helm chart, even though Renovate moved to `dan-petty/homelab` on the upstream Helm chart (`#6938`, [ADR 0032](docs/adr/0032-infrastructure-templates-live-in-four-homes.md)). [ADR 0040](docs/adr/0040-renovate-pins-product-refs-to-release-tags.md) keeps Argo CD Image Updater write-back, which the owner retired on 2026-12-04 in favor of Renovate pinning both tags and digests in git. Both records therefore contradict the live system and block the alternatives check on the Renovate Helm chart.

## What Changes
- Add `docs/adr/0060-self-hosted-renovate-updates-each-pin-in-its-manifest.md` (`kind: tool`, `supersedes: ["0027", "0040"]`, plain `Leaving the Tool` labels, omitting the retired `DEFAULT_PYTHON_VERSION` consequence).
- Mark `docs/adr/0027-dependency-updates-come-from-self-hosted-renovate.md` and `docs/adr/0040-renovate-pins-product-refs-to-release-tags.md` as `status: superseded` with `superseded-by: ["0060"]` and `Status History` entries.
- Move citations from ADR 0027 to ADR 0060 in `CONTRIBUTING.md`, `docs/CLUSTER.md`, and `docs/SERVICE_PATTERNS.md`, and regenerate `docs/adr/README.md`.
- Add census test cases for ADR 0060 in `tests/roadmap/test_roadmap_adr.py` and update the count/token comment on `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` in `src/devops_cli/config/constants.py`.

## Capabilities
### New Capabilities
- `adr-0060-renovate-pins`: Consolidates self-hosted Renovate chart exception, permissions, merge rules, and git digest pinning into ADR 0060 and retires ADRs 0027 and 0040.

## Impact
- `docs/adr/0060-self-hosted-renovate-updates-each-pin-in-its-manifest.md`, `docs/adr/0027-dependency-updates-come-from-self-hosted-renovate.md`, `docs/adr/0040-renovate-pins-product-refs-to-release-tags.md`, `docs/adr/README.md`
- `CONTRIBUTING.md`, `docs/CLUSTER.md`, `docs/SERVICE_PATTERNS.md`
- `src/devops_cli/config/constants.py`, `tests/roadmap/test_roadmap_adr.py`

## Feasibility
Confirmed in `docs/adr/0027-...md`, `docs/adr/0040-...md`, `docs/adr/README.md`, `src/devops_cli/config/constants.py:3949`, and `docs/adr/0059-...md`. Next free ADR number on `origin/main` is `0060`.

## Existing Tool Considered
No external tool applies to a documentation-only ADR supersession; validates with existing `rumdl` (`rumdl-adr-template`), `devops docs`, `tests/invariants/test_adr_records.py`, and `tests/roadmap/test_roadmap_adr.py`. Zero build cost.
