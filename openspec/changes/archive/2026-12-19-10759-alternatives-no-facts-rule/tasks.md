# Tasks

## 1. Behavior

- [x] 1.1 Prove that both ConfigMaps still load and that the sandbox file equals the base file without credentials
  - Verification: `$ uv run pytest tests/k8s/test_k8s_configmap.py -q`

## 2. Documents

- [x] 2.1 Add the `no_facts` limit to the comment of the task in both ConfigMaps
  - Verification: `$ uv run devops docs check`
