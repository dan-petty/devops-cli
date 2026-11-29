# Proposal: Read the GPU family label as an architecture fallback

## Issue

Closes #7640.

## Why

`_newest_architecture` in `src/devops_cli/k8s/gpu_thresholds.py` reads only `nvidia.com/gpu.architecture` from DaemonSet `nodeSelectorTerms`. Environment manifests must copy `nvidia.com/gpu.family` to `nvidia.com/gpu.architecture` only so threshold rendering can find an architecture value.

## What Changes

- Add `CONST_K8S_GPU_FAMILY_LABEL` (`nvidia.com/gpu.family`) to `src/devops_cli/config/constants.py` next to `CONST_K8S_GPU_ARCHITECTURE_LABEL`.
- Update `_newest_architecture` in `src/devops_cli/k8s/gpu_thresholds.py` to read `CONST_K8S_GPU_ARCHITECTURE_LABEL` first and fall back to `CONST_K8S_GPU_FAMILY_LABEL` when no architecture expression is present.
- Keep exact Kubernetes label matching in `src/devops_cli/k8s/gpu_placement.py`.
- Add unit tests in `tests/k8s/test_gpu_thresholds.py` and `tests/commands/k8s/test_k8s_gpu_placement.py`.

## Capabilities

### Modified Capabilities

- `ai-gateway-routing`: Read `nvidia.com/gpu.architecture` first and fall back to `nvidia.com/gpu.family` when selecting a tier's newest GPU architecture.

## Impact

- `src/devops_cli/config/constants.py`
- `src/devops_cli/k8s/gpu_thresholds.py`
- `tests/k8s/test_gpu_thresholds.py`
- `tests/commands/k8s/test_k8s_gpu_placement.py`
- `openspec/specs/ai-gateway-routing/spec.md`
