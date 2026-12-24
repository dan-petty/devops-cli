# Tasks

## 1. Set the sampling

- [x] 1.1 Add the two tests to `tests/k8s/test_k8s_configmap.py`. The DeepSeek test fails before task 1.2. The local-model test guards the present values: it fails when `alternatives` and `intake` do not set their own sampling.
- [x] 1.2 Set `ai.temperature` and `ai.top_p` in both ConfigMaps, set the present values for `alternatives` and `intake`, and correct the comments.
  Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_configmap.py`

## 2. Archive the change

- [x] 2.1 Archive the change in the last commit of the pull request.
  Verification: `$ grep -n 'sampling of the publisher' openspec/specs/deepseek-reasoning-budget/spec.md`

## Workflow follow-up

- Pending an agent: when the Service runs a release with this change, delete the block `ai` of the overrides in `k8s/argocd/apps/devops.yaml` of dan-petty/homelab (homelab#2152), and compare the resolved values before and after.
