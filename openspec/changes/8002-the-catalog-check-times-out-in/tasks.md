# Tasks

## 1. Add the render worker count helper

Kind: behavior. Reads: `src/devops_cli/k8s/catalog.py`, `tests/commands/k8s/test_k8s.py`. Changes: `src/devops_cli/k8s/workers.py` (new), `tests/k8s/test_workers.py` (new).
Adds: `render_worker_count`

- [x] 1.1 Write `tests/k8s/test_workers.py` first. Each test calls `render_worker_count(cgroup_root=tmp_path)` and covers one scenario of the requirements of `k8s-render-workers`: A 1 CPU cgroup v2 quota (`100000 100000` in `cpu.max`), A cgroup v2 quota of max (`max 100000` in `cpu.max`), A 1 CPU cgroup v1 quota (`cpu/cpu.cfs_quota_us` and `cpu/cpu.cfs_period_us`), A cgroup v1 quota of -1, No cgroup quota, No process CPU count (`os.process_cpu_count` returns `None`), and High and zero CPU counts (64 and 0)
  - Verification: `$ uv run devops ci test tests/k8s/test_workers.py` fails on the base
- [x] 1.2 Create `src/devops_cli/k8s/workers.py` with `render_worker_count(cgroup_root=Path('/sys/fs/cgroup'))`. Read `cpu.max` first. When it holds a number, use the ceiling of quota divided by period. Else read `cpu/cpu.cfs_quota_us` and `cpu/cpu.cfs_period_us`, and treat -1 as no quota. Without a quota, use `os.process_cpu_count()`, and 1 when it is `None`. Bound the result to 1 through 8. Treat an unreadable or malformed file as no quota. Follow the module style of `src/devops_cli/k8s/catalog.py`
  - Verification: `$ uv run devops ci test tests/k8s/test_workers.py` passes

## 2. Use the worker count in the catalog build

Kind: behavior. Reads: `src/devops_cli/k8s/workers.py`, `tests/k8s/test_k8s_catalog.py`, `tests/commands/k8s/test_k8s.py`. Changes: `src/devops_cli/k8s/catalog.py`, `tests/k8s/test_k8s_catalog.py`.

- [x] 2.1 Add a test to `tests/k8s/test_k8s_catalog.py` for the scenario Catalog pool size: it patches `devops_cli.k8s.catalog.render_worker_count` to return 2 and a fake `ThreadPoolExecutor`, runs `build_catalog`, and asserts `max_workers=2`. It also asserts that the module has no attribute `_WORKERS`
  - Verification: `$ uv run devops ci test tests/k8s/test_k8s_catalog.py` fails on the base
- [x] 2.2 In `src/devops_cli/k8s/catalog.py`, import `render_worker_count` from `devops_cli.k8s.workers`. Call it for `max_workers` in `build_catalog`. Delete the `_WORKERS` constant
  - Verification: `$ uv run devops ci test tests/k8s/test_k8s_catalog.py` passes

## 3. Use the worker count in the other render pools

Kind: behavior. Reads: `src/devops_cli/k8s/workers.py`, `src/devops_cli/k8s/app_render.py`, `src/devops_cli/k8s/image_pins.py`, `tests/k8s/test_app_render.py`, `tests/k8s/test_image_pins.py`, `tests/argo/test_image_pins.py`, `tests/commands/k8s/test_k8s.py`, `tests/k8s/test_k8s_catalog.py`. Changes: `src/devops_cli/k8s/app_render.py`, `src/devops_cli/k8s/image_pins.py`, `tests/k8s/test_app_render.py`, `tests/k8s/test_image_pins.py`.

- [x] 3.1 Add tests for the scenarios App render pool size, Image pin pool size and Fixed constant removed. The first goes in `tests/k8s/test_app_render.py` and patches `devops_cli.k8s.app_render.render_worker_count`. The second goes in `tests/k8s/test_image_pins.py` and patches `devops_cli.k8s.image_pins.render_worker_count`. Each patches `ThreadPoolExecutor` and asserts `max_workers=2`. The third asserts that none of the three modules has `_WORKERS`
  - Verification: `$ uv run devops ci test tests/k8s/test_app_render.py tests/k8s/test_image_pins.py tests/k8s/test_k8s_catalog.py` fails on the base
- [x] 3.2 In `src/devops_cli/k8s/app_render.py` and `src/devops_cli/k8s/image_pins.py`, import `render_worker_count` and call it for `max_workers` in each pool: one in `write_path_renders` and three in `image_pins.py`. Delete both `_WORKERS` constants
  - Verification: `$ uv run devops ci test tests/k8s/test_app_render.py tests/k8s/test_image_pins.py tests/k8s/test_k8s_catalog.py` passes

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
