# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for `render_path_source` and `collect_image_pins` with `kustomize.images`
  - Verification: `$ uv run pytest -n 0 -q tests/k8s/test_app_render.py tests/k8s/test_image_pins.py -k kustomize_images`
- [x] 1.2 Apply `kustomize.images` in `render_path_source` and wire `_write_application_sources` through it
  - Verification: `$ uv run pytest -n 0 -q tests/k8s/test_app_render.py tests/k8s/test_image_pins.py tests/argo/test_image_pins.py`

## 2. Documents

- [x] 2.1 Update `docs/CLUSTER.md`, command help, regenerated `docs/commands/k8s.md`, and `k8s-image-pins` spec
  - Verification: `$ uv run devops docs check`
