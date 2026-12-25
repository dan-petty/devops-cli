# Design

## Context

`pyproject.toml:295` gives every pytest run `-n logical`. pytest-xdist resolves that to the logical CPU count, and the runner Jobs set `PYTEST_XDIST_AUTO_NUM_WORKERS` to their CPU limit (`src/devops_cli/roadmap/implement/implement_size.py:37`). No hook in `tests/conftest.py` bounds a workstation run by memory, and the dev container has no memory limit (`.devcontainer/devcontainer.json:122-126`).

The 2026-12-24 measurement in #11400 gives 1.7 GiB per worker on average and 3.0 GiB at the largest for a 22-worker sample over two runs. A complete 16-worker run needs about 27 GiB. With no swap, the kernel kills processes of other programs when the machine runs out of memory.

Sample source: `head -n 5 /proc/meminfo` on this host prints `MemTotal:       65565916 kB`, `MemFree:        11710864 kB`, `MemAvailable:   24558348 kB`, `Buffers:         1890456 kB` and `Cached:         12650596 kB`; the first test writes these five lines to a temporary file and expects `read_mem_available` to return `24558348 * 1024`.

## Goals / Non-Goals

**Goals:**

- Bound the worker count of `-n logical` and `-n auto` by logical CPU count and by free memory, with at least one worker.
- Use the cgroup headroom of the process's own cgroup, and of its ancestors, when the process has a numeric cgroup memory limit.
- Keep the value of `PYTEST_XDIST_AUTO_NUM_WORKERS` for the runner Jobs, and report a value that is not an integer.
- Keep the current logical CPU count on a host without `/proc/meminfo`.
- State the rule and the override in the testing guide, and remove the claim that every run starts one worker for each CPU.

**Non-Goals:**

- Do not restore a queue or gate slot for concurrent runs. That is a separate decision and #4525 closed as completed.
- Do not size workers after they start. Workers grow after they start, and two runs that start in the same minute read the same free memory.
- Do not parse cgroup v1 files under `/sys/fs/cgroup/memory/`. The issue names the cgroup v2 files `/sys/fs/cgroup/memory.max` and `/sys/fs/cgroup/memory.current`.
- Do not use physical core count for `-n auto`. The repository uses `-n logical` in `pyproject.toml:295`, and `psutil` is banned outside `src/devops_cli/core/process.py` (`pyproject.toml:258`).

## Decisions

### The worker rule is a pure function

`tests/support/pytest_workers.py` holds these names:

- `_GIB = 1024**3`, `_RESERVE_BYTES = 4 * _GIB` and `_PER_WORKER_BYTES = 2 * _GIB`.
- `worker_count(cpu_count: int, mem_available: int | None, cgroup_headroom: int | None, env_value: str | None) -> int`.
  - If `env_value` is not `None`, it parses the value with `int()`. A parsed value is returned as it is, whatever the other arguments are. A value that `int()` refuses gives a `UserWarning` that names `PYTEST_XDIST_AUTO_NUM_WORKERS` and the value, as xdist warns (`xdist/plugin.py:21-30`), and the rule continues with the memory rule.
  - If `mem_available` is `None`, it returns `max(1, cpu_count)`.
  - It sets `free = mem_available` when `cgroup_headroom` is `None`, else `free = min(mem_available, cgroup_headroom)`.
  - It returns `max(1, min(cpu_count, (free - _RESERVE_BYTES) // _PER_WORKER_BYTES))`.
- `read_mem_available(path: Path = Path("/proc/meminfo")) -> int | None`. It reads the file as UTF-8, finds the line that starts with `MemAvailable:`, and returns the value in the second field times 1024. It returns `None` when the file is unreadable, the line is absent, or the value is not an integer.
- `read_cgroup_headroom(cgroup_path: Path = Path("/proc/self/cgroup"), cgroup_root: Path = Path("/sys/fs/cgroup")) -> int | None`. It reads `cgroup_path` as UTF-8 and finds the line that starts with `0::`. The rest of that line is the cgroup v2 path of the process, such as `/user.slice/user-1000.slice/session-1.scope`. It resolves that path under `cgroup_root`, then visits each directory from there up to `cgroup_root`, including both. At each directory, it reads `memory.max` and `memory.current` as UTF-8. It skips a directory when either file is unreadable, `memory.max` holds `max`, or a value is not an integer. For each other directory, it computes `headroom = max(0, limit - current)`, and it returns the smallest `headroom`. It returns `None` when `cgroup_path` is unreadable, holds no line that starts with `0::`, or no directory gives a headroom. The walk covers a process in a nested cgroup and the limit of an ancestor of that cgroup.

The 4 GiB reserve leaves memory for the host and its containers. The 2 GiB per worker is above the measured average of 1.7 GiB per worker and close to the measured largest worker of 3.0 GiB. The cap gives 16, 8 and 1 workers for 16 logical CPUs and 64, 20 and 3 GiB free; it gives 4 workers for 16 logical CPUs with 12 GiB cgroup headroom; and it gives 6 workers with `PYTEST_XDIST_AUTO_NUM_WORKERS=6`.

### The hook composes the readers and the rule

`tests/conftest.py` adds `pytest_xdist_auto_num_workers()` below `pytest_plugins`. It imports `read_cgroup_headroom`, `read_mem_available` and `worker_count` from `tests.support.pytest_workers` inside the function body, because the module docstring requires `tests/conftest.py` to import no `tests.support` module at its top level. It passes:

- `os.process_cpu_count() or os.cpu_count() or 1` as `cpu_count`. `os.process_cpu_count()` is the count that xdist uses for `-n logical` (`xdist/plugin.py:64-79`) and follows `PYTHON_CPU_COUNT` and `-X cpu_count`.
- `read_mem_available()` as `mem_available`.
- `read_cgroup_headroom()` as `cgroup_headroom`.
- `os.environ.get("PYTEST_XDIST_AUTO_NUM_WORKERS")` as `env_value`.

The hook takes no argument beyond the hook implementation signature, because it does not read the pytest configuration. pytest-xdist declares the hook `firstresult` (`xdist/newhooks.py:102-103`), and the probe in the proposal confirms that the root conftest hook runs before the xdist hook.

### The helper module is a plain support helper

`tests/support/pytest_workers.py` imports only standard-library modules and defines no `pytest_*` name and no fixture. So `tests/support/bootstrap.py` leaves it unimported at start-up, and its top level holds only imports, constants and defs, as the package rules require. The hook in `tests/conftest.py` imports it only when xdist asks for the worker count.

`read_mem_available` and `read_cgroup_headroom` take their paths as arguments, so tests give them files under `tmp_path` and never read `/proc/meminfo`, `/proc/self/cgroup` or `/sys/fs/cgroup` of the test host. The default paths are used only by the hook before tests run.

### The GitHub Actions test job keeps four workers

`.github/workflows/ci.yml:258-323` runs `make test SHARD=<k> SHARDS=6` on `ubuntu-26.04`. The GitHub-hosted runner reference lists 4 CPUs and 16 GB of memory for `ubuntu-26.04` in a public repository (https://docs.github.com/en/actions/reference/runners/github-hosted-runners). With 4 logical CPUs and at least 12 GiB free, `(16 - 4) // 2 = 6` is above the CPU count, so the hook returns 4 workers, the same as before the change. The GitHub Actions job sets no `PYTEST_XDIST_AUTO_NUM_WORKERS`, so the CPU cap decides. The post-merge check in [tasks.md](tasks.md) reads the worker line of the first run on `main`.

### The documents state the rule and the override

- `pyproject.toml:284` changes its comment above `addopts` from logical cores alone to logical cores limited by free memory.
- `docs/TESTING.md` adds a bullet under `### Run time` with the formula, `MemAvailable`, the `memory.max` and `memory.current` files of the process's cgroup from `/proc/self/cgroup`, and `PYTEST_XDIST_AUTO_NUM_WORKERS=<n>`. It changes the next sentence at `:201` to say that a local `make test` starts up to one worker for each logical CPU, limited by the rule.
- `CONTRIBUTING.md:132` changes "starts one pytest worker for each CPU" to "starts up to one pytest worker for each CPU, limited by free memory".
- `src/devops_cli/ai/knowledge_base/devops_cli/tasks/ci_quality_gate.md:75` changes "runs the full suite on every logical CPU" to the same bounded rule.

## Rejected alternatives

- **Set a fixed `-n 6` in `addopts`.** `pyproject.toml:295` sets `-n logical`. A fixed count slows a 16-CPU host with 64 GiB free to 6 workers and still starts 6 workers with 3 GiB free, against the measured maximum of 3.0 GiB for one worker.
- **Read memory with `psutil`.** `pyproject.toml:258` refuses `psutil` outside `src/devops_cli/core/process.py` with rule `TID251`, and `psutil` does not read the cgroup headroom `memory.max - memory.current`. The hook reads `/proc/meminfo` and the cgroup files directly.
- **Add `--memory` to `runArgs` of `.devcontainer/devcontainer.json`.** `runArgs` at `.devcontainer/devcontainer.json:122-126` is one file shared by hosts of all sizes. A run that passes a fixed container limit is killed instead of sized, and the host still needs a rule for runs outside the container.
- **Call the default hook of pytest-xdist and cap its result.** The hook is `firstresult` (`xdist/newhooks.py:102-103`) and the probe shows a root conftest hook takes the call first. Calling xdist's private `_auto_num_workers_*` helpers would rely on its internal source and use `psutil` from `xdist/plugin.py:82-92`. The hook reads the variable and the files directly instead.
- **Return 1 when `/proc/meminfo` is not readable.** That makes every macOS run serial with no memory signal. The CPU count keeps the current behavior of `-n logical`.

## Risks / Trade-offs

- [Workers grow after they start, and two runs that start together read the same free memory.] → The hook bounds the start of one run only. A hard memory limit for the machine is a host setting and is outside this change.
- [A Linux host with only cgroup v1 files gets `MemAvailable` of the host when the cgroup has no v2 `memory.max`.] → `read_cgroup_headroom` returns `None`, and the runner Jobs keep their CPU-bound value from `PYTEST_XDIST_AUTO_NUM_WORKERS`. The repository's workstations and CI runners use cgroup v2.
- [`-n auto` now uses the logical CPU count, where xdist uses physical cores through `psutil` with `logical=False` (`xdist/plugin.py:82-92`).] → `pyproject.toml:295` uses `-n logical`, no current repository file uses `-n auto`, and explicit `-n <number>` runs call no hook.
- [A non-numeric `PYTEST_XDIST_AUTO_NUM_WORKERS` falls back to the memory rule after a warning.] → The variable has an integer in every repository manifest that sets it, and the test asserts the warning and the fallback. A person sees the warning when a typo reaches a run.
