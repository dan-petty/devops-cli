# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for planned fetch printing in `devops k8s image-pins --dry-run`
  - Verification: `$ uv run pytest tests/k8s/test_image_pins.py -k dry_run`
- [x] 1.2 Add `ImagePins.fetches` and print `pins.fetches` with `print_dry_run_command` in `k8s_image_pins`
  - Verification: `$ uv run devops ci test tests/k8s/test_image_pins.py`

## 2. Documents

- [x] 2.1 Update `ImagePins` docstring and OpenSpec delta for `k8s-image-pins`
  - Verification: `$ uv run devops openspec check 7372-image-pins-dry-run-planned`
