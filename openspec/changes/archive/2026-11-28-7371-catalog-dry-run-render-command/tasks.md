# Tasks

## 1. Behavior

- [x] 1.1 Write failing test comparing `devops k8s catalog --dry-run` output against `application_renders` for HTTP and OCI charts
  - Verification: `$ uv run pytest tests/k8s/test_k8s_catalog.py -k render_command`
- [x] 1.2 Share `_chart_command` through `application_chart_commands` and emit `chart.argv` in `collect_catalog_charts` and `_render_dry_run`
  - Verification: `$ uv run devops ci test tests/k8s/test_k8s_catalog.py tests/k8s/test_image_pins.py`

## 2. Documents

- [x] 2.1 Update OpenSpec `k8s-service-catalog` delta specification
  - Verification: `$ uv run devops openspec check`
