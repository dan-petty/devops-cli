# Design: Group-to-tool map for pass-through proposals (#7622)

## Context

`usage_error_report.py` classifies `unknown_command` groups as `passthrough_candidate` when the command path matches a `devops_paths` entry in `devops_cli.core.passthrough.REGISTRY` and is not excluded by `NEVER_WRAPPED`. Eight command groups mirror external tools without per-verb `REGISTRY` entries.

## Decisions

- **Single mapping in the registry module**: Define `GROUP_TOOLS: Final[dict[str, str]]` in `src/devops_cli/core/passthrough.py` next to `REGISTRY` and export it in `__all__`. `usage_error_report.py` reads `passthrough.GROUP_TOOLS` at call time and keeps no second list.
- **Covered groups**: Map `k8s -> kubectl`, `kustomize -> kustomize`, `tf -> tofu`, `uv -> uv`, `test -> pytest`, `pipeline -> dagger`, `docker sign -> cosign`, and `docker verify -> cosign`. Leave out `devops ci` (scheduled for deletion in #8042), `lint`/`format`, and `tui` (no external tool).
- **Ranking behavior**: When an `unknown_command` row does not match `REGISTRY` and matches a key prefix in `GROUP_TOOLS` (longest prefix wins, not excluded by `NEVER_WRAPPED`), assign `ProposalClass.PASSTHROUGH_CANDIDATE` and set `suggestion` to the mapped tool name. Threshold checks (`usage_errors_min_count`, `usage_errors_min_days`) remain unchanged, so 5 errors on 3 days sets `is_proposal = True` and 4 errors on 3 days keeps `is_proposal = False` while keeping the row in ranked output. Unmapped groups keep their existing classification and suggestion.
- **Verification**: Assert in `tests/core/test_passthrough.py` that every key in `GROUP_TOOLS` resolves via `resolve_devops_argv` and maps to a non-empty tool name. Parametrize `tests/telemetry/test_usage_error_report.py` across all eight mapped groups, a sentinel mutation of `GROUP_TOOLS["k8s"]`, an unmapped group (`tui`), and an `unknown_option` control.
