# Tasks

## 1. Add the render worker count helper

Kind: behavior. Reads: `src/devops_cli/k8s/catalog.py`. Changes: `src/devops_cli/k8s/workers.py` (new), `typings/loky.pyi` (new), `pyproject.toml`, `uv.lock`, `tests/support/fakes/host_cpus.py` (new), `tests/k8s/test_workers.py` (new).
Adds: `render_worker_count`

- [x] 1.1 Write `tests/k8s/test_workers.py` first: it patches `loky.cpu_count` to return 1, 2, 8 and 64, and asserts 1, 2, 8 and 8 from `render_worker_count()`
  - Verification: `$ uv run devops ci test tests/k8s/test_workers.py` fails on the base
- [x] 1.2 Add the dependency `loky`, its type stub, and `render_worker_count()` in `src/devops_cli/k8s/workers.py`. Fake `loky.cpu_count` in `tests/support/fakes/host_cpus.py`
  - Verification: `$ uv run devops ci test tests/k8s/test_workers.py` passes

## 2. Use the worker count in the catalog build

Kind: behavior. Reads: `src/devops_cli/k8s/workers.py`, `tests/k8s/test_k8s_catalog.py`. Changes: `src/devops_cli/k8s/catalog.py`, `tests/k8s/test_k8s_catalog.py`.

- [x] 2.1 Add a test to `tests/k8s/test_k8s_catalog.py` for the scenario Catalog pool size: it patches `devops_cli.k8s.catalog.render_worker_count` to return 2, records the size of the thread pool, runs `build_catalog`, and asserts 2
  - Verification: `$ uv run devops ci test tests/k8s/test_k8s_catalog.py` fails on the base
- [x] 2.2 In `src/devops_cli/k8s/catalog.py`, call `render_worker_count()` for `max_workers` in `build_catalog`. Delete the `_WORKERS` constant
  - Verification: `$ uv run devops ci test tests/k8s/test_k8s_catalog.py` passes

## 3. Use the worker count in the other render pools

Kind: behavior. Reads: `src/devops_cli/k8s/workers.py`, `src/devops_cli/k8s/app_render.py`, `src/devops_cli/k8s/image_pins.py`. Changes: `src/devops_cli/k8s/app_render.py`, `src/devops_cli/k8s/image_pins.py`, `tests/k8s/test_app_render.py`, `tests/k8s/test_image_pins.py`.

- [x] 3.1 Add tests for the scenarios App render pool size and Image pin pool sizes. The first goes in `tests/k8s/test_app_render.py`. The second goes in `tests/k8s/test_image_pins.py` and asserts 2 for each render pool and 8 for the resolve pool
  - Verification: `$ uv run devops ci test tests/k8s/test_app_render.py tests/k8s/test_image_pins.py` fails on the base
- [x] 3.2 Call `render_worker_count()` for `max_workers` in `write_path_renders`, `write_application_renders` and `collect_image_pins`. Replace `_WORKERS` of `src/devops_cli/k8s/image_pins.py` with `_RESOLVE_WORKERS` for `resolve_image_pins`. Delete the `_WORKERS` constant of `src/devops_cli/k8s/app_render.py`
  - Verification: `$ uv run devops ci test tests/k8s/test_app_render.py tests/k8s/test_image_pins.py tests/k8s/test_empty_environment_tree.py` passes

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
