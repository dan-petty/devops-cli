# Proposal

## Why

#8002: `devops k8s catalog --check` renders in a fixed pool of 8 threads. In a container with a limit of 1 CPU, the renders slow each other down and a remote base fetch can pass the 27 s git limit of kustomize. The command then fails, and an implement job spends all its repair rounds. The worker count must follow the CPU quota of the container.

## What Changes

- Add `src/devops_cli/k8s/workers.py` with `render_worker_count(cgroup_root=...)`. It reads the cgroup v2 `cpu.max` file, then the cgroup v1 quota and period files, then `os.process_cpu_count()`. It returns a whole number from 1 through 8.
- Use `render_worker_count()` as `max_workers` of the thread pool in `src/devops_cli/k8s/catalog.py:def build_catalog`.
- Use `render_worker_count()` for the pool of `src/devops_cli/k8s/app_render.py:def write_path_renders` and for the three pools of `src/devops_cli/k8s/image_pins.py`. Remove the three fixed `_WORKERS` constants.
- Add spec requirements to the new capability `k8s-render-workers`, to `k8s-service-catalog` and to `k8s-image-pins`.
- Leave the pod template unchanged. The helper reads the cgroup quota, so no `PYTHON_CPU_COUNT` variable and no manifest change are needed.
- The change fits one pull request.

## Capabilities

### New Capabilities

- `k8s-render-workers`: A cgroup v2 quota sets the render workers, A cgroup v1 quota sets the render workers, The process CPU count is the fallback, The worker count stays between 1 and 8

### Modified Capabilities

- `k8s-image-pins`: The image pin pools follow the worker count
- `k8s-service-catalog`: The render pools follow the worker count

## Impact

- Code: `src/devops_cli/k8s/workers.py`, `src/devops_cli/k8s/catalog.py`, `src/devops_cli/k8s/app_render.py`, `src/devops_cli/k8s/image_pins.py`
- Tests: `tests/k8s/test_workers.py`, `tests/k8s/test_k8s_catalog.py`, `tests/k8s/test_app_render.py`, `tests/k8s/test_image_pins.py`

## Feasibility

- Tool call `search_code({"text":"_WORKERS","path":"src/devops_cli/k8s"})` showed the fixed pool in three modules: src/devops_cli/k8s/app_render.py:43:`_WORKERS: Final[int] = 8`, src/devops_cli/k8s/catalog.py:58:`_WORKERS: Final[int] = 8` and src/devops_cli/k8s/image_pins.py:88:`_WORKERS = 8`. The staged value of `_WORKERS` is 8 in each module.
- The same search showed the pools that use it: src/devops_cli/k8s/app_render.py:98:`with ThreadPoolExecutor(max_workers=_WORKERS) as pool:`, src/devops_cli/k8s/catalog.py:1026:`with ThreadPoolExecutor(max_workers=_WORKERS) as pool:`, and three pools in src/devops_cli/k8s/image_pins.py at lines 494, 584 and 697, such as src/devops_cli/k8s/image_pins.py:494:`with ThreadPoolExecutor(max_workers=_WORKERS) as pool:`. That is five pools in three modules.
- Tool call `search_code({"text":"def ","path":"src/devops_cli/k8s/app_render.py"})` showed src/devops_cli/k8s/app_render.py:73:`def write_path_renders(`, which holds the app render pool.
- Probe line: `The path `src/devops_cli/k8s/catalog.py` is a file of the staging commit.` Probe line: `The path `cpu.max` is no file of the staging commit. No commit in the history deleted or renamed it.` The cgroup names are file names inside a cgroup root, not repository paths. `src/devops_cli/k8s/workers.py` is a new file that the issue asks to create.
- The catalog imports image pins, so image pins cannot import the catalog: src/devops_cli/k8s/catalog.py:`from devops_cli.k8s.image_pins import application_chart_commands, application_renders`. This is why the helper needs its own module.
- The project requires a Python that has `os.process_cpu_count()`. This is read from the earlier stage run of this item, and it is not checked again in this run: not checked.
- The tests of the three modules sit in `tests/k8s/test_app_render.py`, `tests/k8s/test_image_pins.py` and `tests/k8s/test_k8s_catalog.py`. The context shows `Defined at: src/devops_cli/k8s/catalog.py:1012` for `build_catalog`, and the test `tests/k8s/test_k8s_catalog.py`. The new module `tests/k8s/test_workers.py` mirrors the package `src/devops_cli/k8s/`. The change keeps the signature of `build_catalog`, so no caller changes.
- Precondition of `render_worker_count`: it needs no checkout, no client and no network. It reads files under `cgroup_root`, so a test uses `tmp_path` and patches `os.process_cpu_count`.
- No new program or command runs. The `verify` commands use `uv run devops ci test`, which the runner image has through `uv` and `pytest`. No failure class or pod setting is new. The helper only reads files under `/sys/fs/cgroup`, which a read-only root filesystem allows.
- The full effect on a 1 CPU pod is not checked: no tool of this run can render a kustomize remote base, and `kustomize` is NOT_IN_RUNNER. The first live check is `uv run devops k8s catalog --check --k8s-dir k8s`. It needs a checkout of the environment repository and a network, and a person runs it.

## Existing Tool Considered

No open, maintained library reads the cgroup v2 `cpu.max` quota or the cgroup v1 quota files. The alternatives check in the issue body records verdict none, and psutil and joblib give only the CPU count or affinity. The change builds `src/devops_cli/k8s/workers.py`. Cost: about 60 lines, 3,000 tokens to build, 1,000 tokens to keep and fix, and 30 minutes. The change deletes the three `_WORKERS` constants.

## Dependencies

None.
