# Design

## Decisions
- Add `embedding_order: int = 1` to `GpuThresholds` with a Pydantic validator (rejecting booleans and values `< 1`) instead of changing the constant or adding a CLI flag, so each environment declares its fallback order in `llm/profiles/gpu-thresholds.yaml`.
- Remove `_EMBEDDING_ONLY_ORDER` and pass `thresholds.embedding_order` directly to `_embedding_route`.

## Rejected alternatives
- **Changing `_EMBEDDING_ONLY_ORDER` from `1` to `2`:** Rejected because it hardcodes one environment's routing priority (`dan-petty/homelab#286`) in `devops-cli` (`src/devops_cli/k8s/gpu_thresholds.py:57`).
- **Allowing `extra="allow"` on `GpuThresholds`:** Rejected because typos in `gpu-thresholds.yaml` would be silently ignored instead of failing `load_gpu_thresholds`.
