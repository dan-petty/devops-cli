# Tasks

## 1. The policy

- [x] 1.1 Add the test that compares the annotations of the policy with the constants, and the test of the patch that ends an unschedulable Workflow. The two fail on the base. Then name `roadmap.devops-cli/unschedulable` in the policy
  - Verification: `$ uv run pytest tests/k8s/test_k8s_cluster_job.py -q`

## 2. The lanes and the size

- [x] 2.1 Add the test of the lanes and change the test of the stage size, which fail on the base. Then set the keys `implement` and `agent` to 1, take the key `implement` in the implement template, and set the stage agent to 12Gi
  - Verification: `$ uv run pytest tests/k8s/test_k8s_cluster_job.py tests/commands/k8s/test_k8s_devops_stack.py -q`
- [x] 2.2 Check the manifests
  - Verification: `$ uv run pre-commit run argo-lint --hook-stage manual --all-files && uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files`

## 3. The refused patch

- [x] 3.1 Add the test of a round in which the API refuses the patch of one of 2 Workflows, which fails on the base. Then log the refused patch as a warning of its item
  - Verification: `$ uv run pytest tests/roadmap/implement/test_roadmap_implement_deadline.py -q`

## 4. Documents

- [x] 4.1 Write the lanes, the size and the refused patch in the documents
  - Verification: `$ uv run devops docs check`
