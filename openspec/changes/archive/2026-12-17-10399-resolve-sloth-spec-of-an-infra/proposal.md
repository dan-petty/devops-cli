# Proposal: #10399

## Why

A service table of an infra repository cannot name a Sloth spec of devops-cli. `sloth_spec` resolves from the folder of `services.toml`, else from the current folder. The infra repository holds no `k8s/devops`, so `devops k8s catalog` and `devops grafana dashboards generate` fail with `sloth_spec file not found`.

## What Changes

- The package of devops-cli ships the folder `k8s/devops/monitoring/slos` as `devops_cli/data/slos`.
- A relative `sloth_spec` under `k8s/devops/monitoring/slos/` that neither folder holds reads the spec that the running release ships.
- Each image stage that builds the package copies the folder.

## Capabilities

### Modified Capabilities

- `service-dashboard-template`: the source of a Sloth spec of the product.

## Impact

- The catalog and the generator give the spec of the devops-cli release that runs. They do not read the pin of the environment tree. dan-petty/homelab builds its dashboards with the devops-cli of the pinned release, as its README says.
- A spec that the folder of the table or the current folder holds wins, as before.

## Feasibility

- The premise is confirmed: `_resolve_sloth_path` of `origin/main` read two folders.
- The wheel already ships a file of the checkout this way (`.gitleaks.toml`, `force-include` of `pyproject.toml`).

## Existing Tool Considered

Hatch `force-include` and `importlib.resources` do the work. A fetch of the product at the pin of the Argo CD Application was the other design: about 80 lines and 30,000 tokens, a network read in `devops grafana dashboards generate`, which makes no external request today, and a new dry-run plan.
