# Design: Read the GPU family label as an architecture fallback

## Context

`src/devops_cli/k8s/gpu_thresholds.py` selects each tier's newest accepted GPU architecture from `requiredDuringSchedulingIgnoredDuringExecution.nodeSelectorTerms`. `src/devops_cli/k8s/gpu_placement.py` checks actual node labels against each tier's `matchExpressions` using exact label key matching.

## Decisions

1. **Fallback order in `_newest_architecture`**: Extract `_architecture_values(required, key)` to collect match expression values for a given key across `nodeSelectorTerms`. Query `CONST_K8S_GPU_ARCHITECTURE_LABEL` first; only if that list is empty, query `CONST_K8S_GPU_FAMILY_LABEL`. This keeps explicit architecture expressions authoritative when both keys are present.
2. **Exact label matching in placement**: Leave `gpu_placement.py` unchanged so Kubernetes node scheduling semantics remain exact: a node with only `nvidia.com/gpu.family` does not satisfy a DaemonSet that requires `nvidia.com/gpu.architecture`.
