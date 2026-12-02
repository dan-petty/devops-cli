# Proposal: #7969

## Why
`_chart_command` in `src/devops_cli/k8s/image_pins.py` passed only `helm.valueFiles` to `helm template`, ignoring `helm.values`, `helm.valuesObject`, and `helm.parameters` on Argo CD Applications (#7969). As a result, `devops k8s image-pins` and `devops k8s lint` rendered chart Applications without inline Helm overrides and failed to recognize image tags named in inline values or parameters.

## What Changes
- Update `_chart_command` in `src/devops_cli/k8s/image_pins.py` (via `_append_inline_values` and `_append_helm_parameters`) to write `helm.values` or `helm.valuesObject` to `<render-dir>/values.yaml` after `valueFiles`, pass `--values <path>`, and append `helm.parameters` after inline values with `--set-string` (`forceString: true`) or `--set`.
- Reject Applications whose chart source sets both `helm.values` and `helm.valuesObject` (or malformed inline fields) with `ImagePinError` naming the Application and key.
- Extend `_value_file_texts` to read values from `--set` / `--set-string` in addition to `--values` files so inline tags count as named.
- Update `_kustomize_stream` to create `workdir` with `exist_ok=True` when sharing `<render-dir>` with `values.yaml`.
- Document inline value and parameter handling in `docs/CLUSTER.md`.

## Capabilities
### Modified Capabilities
- `k8s-image-pins`: Chart source rendering includes inline `helm.values` / `helm.valuesObject` and `helm.parameters` in Argo CD's override order, rejects simultaneous `values` and `valuesObject`, and counts inline/parameter tags as named.

## Impact
- `src/devops_cli/k8s/image_pins.py` (`_value_file_texts`, `_append_inline_values`, `_append_helm_parameters`, `_chart_command`, `_kustomize_stream`, `application_chart_commands`, `_write_application_sources`, `application_renders`).
- `docs/CLUSTER.md` (`Image Pins` section).
- `tests/k8s/test_image_pins.py`.

## Feasibility
Confirmed against `src/devops_cli/k8s/image_pins.py`, `src/devops_cli/k8s/catalog.py`, and `helm template` flags (`--values`, `--set`, `--set-string`). Fits in one pull request.

## Existing Tool Considered
Helm (`https://github.com/helm/helm`, in-use): `--values`, `--set`, and `--set-string` already supply the required precedence when passed in Argo CD's order (`valueFiles` -> inline `values.yaml` -> `parameters`), avoiding `--set-json` which Helm applies after `--set`. No internal code is deleted.
