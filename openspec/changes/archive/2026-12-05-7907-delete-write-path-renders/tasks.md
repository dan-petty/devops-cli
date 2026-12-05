# Tasks

## 1. Behavior

- [x] 1.1 Rewrite `tests/k8s/test_app_render.py` against `path_source_folder`, `render_path_source`, module exports, removed constants, and module docstring
  - Kind: behavior.
  - Verification: `$ uv run pytest -n 0 tests/k8s/test_app_render.py`
- [x] 1.2 Remove `write_path_renders`, its constants, and its unused imports from `src/devops_cli/k8s/app_render.py` and update its docstring and `__all__`
  - Kind: behavior.
  - Verification: `$ uv run ruff check --select F401 src/devops_cli/k8s/app_render.py && uv run pytest -n 0 tests/k8s/test_app_render.py tests/k8s/test_image_pins.py`
