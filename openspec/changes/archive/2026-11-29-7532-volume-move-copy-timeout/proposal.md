# Proposal: #7532

## Why
`devops k8s volume move` hardcodes `DEFAULT_K8S_VOLUME_MOVE_COPY_TIMEOUT_SECONDS` (3600 s) for the step 5 `pv-migrate` copy, so moving a claim with many small files over NFS times out at 3600 s with no way for an operator to raise the limit without changing code.

## What Changes
- Add `volume_move_copy_timeout_seconds` (positive float defaulting to `DEFAULT_K8S_VOLUME_MOVE_COPY_TIMEOUT_SECONDS`) to `KubernetesConfig` (`k8s.volume_move_copy_timeout_seconds`).
- Read `load_settings().k8s.volume_move_copy_timeout_seconds` for the step 5 `pv-migrate` timeout in `src/devops_cli/k8s/volume_move.py`.
- Document `k8s.volume_move_copy_timeout_seconds` in `devops k8s volume move --help`.

## Capabilities
- `local-path-volume-placement`: configurable step 5 copy timeout bound via `k8s.volume_move_copy_timeout_seconds`.

## Impact
- Modified: `src/devops_cli/config/settings.py`, `src/devops_cli/k8s/volume_move.py`, `src/devops_cli/lang/en/help.py`, `tests/k8s/test_k8s_volume_move.py`.

## Feasibility
Confirmed against `src/devops_cli/config/defaults.py:1371`, `src/devops_cli/config/settings.py:688`, `src/devops_cli/k8s/volume_move.py:1289`, and `src/devops_cli/lang/en/help.py:619`.

## Existing Tool Considered
`utkuozdemir/pv-migrate` (verdict `in-use`, Apache-2.0) already executes the step 5 copy; this change wires its timeout bound to `k8s.volume_move_copy_timeout_seconds`.
