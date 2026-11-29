# Tasks: Read the GPU family label as an architecture fallback

- [x] Add failing tests in `tests/k8s/test_gpu_thresholds.py` and `tests/commands/k8s/test_k8s_gpu_placement.py` for `nvidia.com/gpu.family` fallback, architecture precedence, and exact placement matching.
- [x] Add `CONST_K8S_GPU_FAMILY_LABEL` to `src/devops_cli/config/constants.py`.
- [x] Update `_newest_architecture` in `src/devops_cli/k8s/gpu_thresholds.py` to prefer `CONST_K8S_GPU_ARCHITECTURE_LABEL` and fall back to `CONST_K8S_GPU_FAMILY_LABEL`.
- [x] Update `openspec/specs/ai-gateway-routing/spec.md` and run `devops ci --check` and `devops ci fail-to-pass --base origin/main`.
