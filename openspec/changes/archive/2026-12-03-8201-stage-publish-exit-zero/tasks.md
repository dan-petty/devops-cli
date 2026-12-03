# Tasks

## 1. Behavior

Kind: behavior. Code.

- [x] 1.1 Write a test that ends a run in `prepare` with exit 0 and expects exit 0 from `publish`
  - Verification: `$ uv run pytest tests/roadmap/stage/test_roadmap_stage_publish.py -k keeps_the_exit_code`
- [x] 1.2 Read the recorded exit code of `prepare` with `is None`
  - Verification: `$ uv run pytest tests/roadmap/stage/test_roadmap_stage_publish.py tests/roadmap/stage/test_roadmap_stage_prepare.py`

## 2. Live proof

Kind: other. Manifests.

- [ ] 2.1 After the sync, run one stage Job on a Ready item and read its three containers
  - Verification: `$ uv run devops k8s run-job --template stage --repo dan-petty/devops-cli --item <n> -- roadmap stage --repo dan-petty/devops-cli --job-item <n> --confirm`
