# Design

## Decisions
- **Write `helm.values` or `helm.valuesObject` to `<render-dir>/values.yaml` after `valueFiles`**: Passing inline values via a single `--values` file after `valueFiles` preserves nested YAML maps, keeps commas/dots intact, respects Helm's `--values` override order, and ensures `_value_file_texts` reads all inline scalars uniformly. Using `<render-dir>` provided by callers keeps dry runs side-effect-free outside temporary directories and avoids modifying read-only source checkouts.
- **Pass `helm.parameters` after `--values` using `--set-string` / `--set`**: Append `--set-string <name>=<value>` when `forceString` is truthy and `--set <name>=<value>` otherwise so parameters override inline values just as in Argo CD. Using `--set-json` for `valuesObject` was rejected because Helm applies `--set-json` after `--set`, inverting Argo CD precedence.
- **Count `--set` / `--set-string` values in `_value_file_texts`**: Extract parameter values alongside `--values` scalars so an image tag set via inline parameters is still treated as named and requires a digest pin.
- **Raise `ImagePinError` when both `values` and `valuesObject` are set**: Match Argo CD's mutual exclusion and fail with the Application name and `valuesObject`.

## Rejected alternatives
- **Using `--set-json` for `helm.valuesObject`**: Rejected because Helm applies `--set-json` after `--set`, making `valuesObject` override `helm.parameters` (reverse of Argo CD) and bypassing `_value_file_texts` in `src/devops_cli/k8s/image_pins.py`.
- **Creating an ad-hoc `TemporaryDirectory` inside `_chart_command`**: Rejected because the file would need cleanup hooks beyond `_chart_command`'s return lifetime in `src/devops_cli/k8s/image_pins.py` or leak into system temp storage.
