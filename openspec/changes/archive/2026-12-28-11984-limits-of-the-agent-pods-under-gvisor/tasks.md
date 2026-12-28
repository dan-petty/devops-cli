# Tasks

## 1. Check

- [x] 1.1 Add the kube-linter check `gvisor-pod-limits`, and see it name `roadmap-stage` and `roadmap-implement` before the fix
  - Verification: `$ uv run pre-commit run kube-linter --hook-stage manual --all-files`

## 2. Templates

- [x] 2.1 Give `supervisor` limits and requests in the `podSpecPatch` of the two templates
  - Verification: `$ uv run pre-commit run kube-linter --hook-stage manual --all-files`
- [x] 2.2 Give `prepare` of `roadmap-implement` the new request of the pod `agent`
  - Verification: `$ uv run pytest tests/k8s/test_k8s_cluster_job.py -k room_of_the_agent_pod`

## 3. Documents

- [x] 3.1 Describe the limits, the check and an out-of-memory kill in `docs/CLUSTER.md`
  - Verification: `$ uv run devops docs check`
