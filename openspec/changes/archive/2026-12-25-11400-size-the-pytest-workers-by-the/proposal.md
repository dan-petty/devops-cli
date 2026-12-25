# Proposal

## Why

Issue #11400 reports that `make test` starts one pytest worker for each logical CPU and ignores the free memory. On 2026-12-24, two full runs on a workstation with 16 logical CPUs, 62.5 GiB of memory and no swap started 22 workers together. They held 37.6 GiB, the free memory fell to 1.0 GiB, and the kernel killed 273 processes. A 16-worker run needs about 27 GiB, and one run can take most of the memory of a host without swap. The runner Jobs already set `PYTEST_XDIST_AUTO_NUM_WORKERS` to their CPU limit (`src/devops_cli/roadmap/implement/implement_size.py:37`), but no setting on a workstation bounds the worker count by memory.

## What Changes

- Add the pytest-xdist hook `pytest_xdist_auto_num_workers` to `tests/conftest.py`. It returns `max(1, min(logical CPUs, (free memory - 4 GiB) // 2 GiB))`.
- Read free memory as `MemAvailable` of `/proc/meminfo`. When the cgroup of the process has a numeric `memory.max`, use the smaller of `MemAvailable` and the least `memory.max` minus `memory.current` headroom over the process's cgroup from `/proc/self/cgroup` and its ancestors. Read these files directly, because `pyproject.toml:258` allows `psutil` only in `src/devops_cli/core/process.py`.
- Return the logical CPU count when `/proc/meminfo` is not readable, as on macOS.
- Report a non-numeric `PYTEST_XDIST_AUTO_NUM_WORKERS` with a warning, and then continue with the CPU and memory rule. Return the integer value of `PYTEST_XDIST_AUTO_NUM_WORKERS` first, before the CPU and memory rule, so the runner Jobs keep their CPU-bound count. A project hook takes the call before the hook of pytest-xdist.
- Put the pure rule `worker_count` and the readers of the two memory sources in `tests/support/pytest_workers.py`, and test them in `tests/invariants/test_test_settings.py`.
- Change the worker comment above `addopts` in `pyproject.toml`, add the rule and the override to `docs/TESTING.md`, and change the statement at `CONTRIBUTING.md:132` and `src/devops_cli/ai/knowledge_base/devops_cli/tasks/ci_quality_gate.md:75` that the suite starts one worker for each CPU.
- No `devops` command, option, message, manifest or service behavior changes. This is a test-suite and document change, so the change carries no spec delta and sets `skip_specs: true` in `.openspec.yaml`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None.

## Impact

- Tests: `tests/conftest.py`, `tests/support/pytest_workers.py` (new), `tests/invariants/test_test_settings.py`.
- Documents and config: `pyproject.toml`, `docs/TESTING.md`, `CONTRIBUTING.md`, `src/devops_cli/ai/knowledge_base/devops_cli/tasks/ci_quality_gate.md`.
- No new dependency, no new or changed command, option or manifest, and no deleted internal code. The change fits one pull request.

## Feasibility

**Premise verdict:** holds

The checkout confirms each statement of the task at HEAD `667d3ffd3`:

- `pyproject.toml:295` has `addopts = "-n logical --dist worksteal -p no:logfire -p no:pytest_logfire -p no:randomly --hypothesis-profile=ci"`. `grep -rn pytest_xdist_auto_num_workers tests/ src/` prints 0 lines.
- No workstation setting bounds the workers: `grep -rn PYTEST_XDIST_AUTO_NUM_WORKERS pyproject.toml .github/workflows/ci.yml` prints 0 lines. The runner Jobs set the variable (`src/devops_cli/roadmap/implement/implement_size.py:37`, `k8s/devops/roadmap-service/admissionpolicy.yaml:542-546`), and the subprocess environment keeps it (`src/devops_cli/core/process.py:144`).
- The dev container sets no memory limit: `runArgs` at `.devcontainer/devcontainer.json:122-126` holds `--gpus all`, `--pids-limit=8192` and `--sysctl=net.ipv4.ping_group_range=1000 1000`.
- Three files say that the test suite uses every logical CPU: `CONTRIBUTING.md:132`, `docs/TESTING.md:201` and `src/devops_cli/ai/knowledge_base/devops_cli/tasks/ci_quality_gate.md:75`. The task names the first two, and the change corrects all three.
- pytest-xdist 3.9.0 and pytest 9.2.0 are installed in `.venv`. Its hook is `firstresult` (`xdist/newhooks.py:102-103`), and its default reads `PYTEST_XDIST_AUTO_NUM_WORKERS` first (`xdist/plugin.py:21-30`). A probe with a temporary root conftest that returns 2 and `PYTEST_XDIST_AUTO_NUM_WORKERS=3` printed `created: 2/2 workers`. So a project hook takes the call before the plugin hook, and the hook must read the variable itself.
- In this container `/proc/self/cgroup` holds `0::/`, `/sys/fs/cgroup/memory.max` is a number (`24696061952`) and `/proc/meminfo` has a `MemAvailable` line, so the new readers run the cgroup branch here as well as the procfs branch. The repository does not record the kernel log of the 2026-12-24 workstation; the code facts that cause the defect are present in the checkout.

## Existing Tool Considered

pytest-xdist 3.9.0 (MIT, maintained, https://deps.dev/pypi/pytest-xdist) is already in `pyproject.toml:119` and supplies the hook `pytest_xdist_auto_num_workers` for `-n logical` and `-n auto`. The change adds no dependency and deletes no internal code. The alternatives check in #11400 records the same verdict, `in-use`.
