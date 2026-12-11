# Proposal: #5011

## Why

`promtool check rules` and `tests/prometheus/test_k8s_monitoring_alerting.py` verify alert rule syntax and fixture firing, but do not run pint's PromQL, label, and annotation template checks on `k8s/devops/monitoring/prometheus-rules-values.yaml`. The live Prometheus series checks (`dan-petty/homelab#363`, `#364`) are delivered; this change adds the offline `pint` lint hook to local checks and the `Static Analysis` CI job.

## What Changes

- Add `.pint.hcl` with a relaxed parser rule matching `k8s/devops/monitoring/prometheus-rules-values.yaml` and no `prometheus` block (offline mode).
- Add the `repo: local` manual pre-commit hook `pint` to `.pre-commit-config.yaml` running `pint --offline lint k8s/devops/monitoring/prometheus-rules-values.yaml`.
- Copy `/usr/local/bin/pint` in the `devtools-bin` stage of `.devcontainer/Dockerfile`.
- Add `pint` to the `commands` list of the `Copy the tools of the devtools image` step in `.github/workflows/ci.yml`.

## Capabilities

- `check-definitions`: Add offline `pint` alert rule linting as a manual pre-commit hook backed by the pinned devtools image.

## Impact

- `.pint.hcl`, `.pre-commit-config.yaml`, `.devcontainer/Dockerfile`, `.github/workflows/ci.yml`, `openspec/specs/check-definitions/spec.md`.

## Feasibility

Verified `/usr/local/bin/pint` (`0.90.0`) is present in the pinned devtools image (`dan-petty/devtools#240` closed) and `pint --offline lint k8s/devops/monitoring/prometheus-rules-values.yaml` reads all 190 rules in place and exits 0.

## Existing Tool Considered

Uses `pint` (`https://github.com/cloudflare/pint`, Apache-2.0) in offline mode from the pinned devtools image. No custom linter is built.
