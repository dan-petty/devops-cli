# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/k8s/test_image_pins.py` for `helm.valuesObject`, `helm.values`, `helm.parameters` ordering and flags, mutual exclusion error, and named inline tags
  - Verification: `$ uv run devops ci test tests/k8s/test_image_pins.py`
- [x] 1.2 Implement inline `helm.values`, `helm.valuesObject`, and `helm.parameters` rendering and tag detection in `src/devops_cli/k8s/image_pins.py`
  - Verification: `$ uv run devops ci test tests/k8s/test_image_pins.py tests/k8s/test_k8s_catalog.py`

## 2. Documents

- [x] 2.1 Update `docs/CLUSTER.md` `Image Pins` documentation for inline Helm values and parameters
  - Verification: `$ uv run devops ci docs`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
