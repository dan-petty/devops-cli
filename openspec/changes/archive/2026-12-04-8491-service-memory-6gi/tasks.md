# Tasks

## 1. Manifest

- [x] 1.1 Set the memory request to `1536Mi` and the memory limit to `6Gi` in `k8s/devops/roadmap-service/deployment.yaml`, and update the comment above `resources`
  - Verification: `$ git grep -nE 'memory: (1536Mi|6Gi)' k8s/devops/roadmap-service/deployment.yaml`

## 2. Documents

- [x] 2.1 Give the new numbers in `docs/CLUSTER.md`
  - Verification: `$ uv run devops ci docs`
