# Tasks

## 1. Behavior

- [x] 1.1 Add failing invariant test comparing `roadmap-sweep` and `review-data` PVC clone paths
  - Verification: `$ uv run pytest -n 0 tests/k8s/test_review_data_clone_path.py`
- [x] 1.2 Update the clone glob in `k8s/devops/workflowtemplate-review-data.yaml` to `/home/devops/roadmap/*/*/clone`
  - Verification: `$ uv run pytest -n 0 tests/k8s/test_review_data_clone_path.py`

## 2. Documents

- [x] 2.1 Verify no doc update is needed; the header comment already names `/home/devops/.data/review-data` as the output path
  - Verification: `$ uv run devops docs check`
