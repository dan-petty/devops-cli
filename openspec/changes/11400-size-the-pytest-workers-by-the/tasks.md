# Tasks

## 1. Behavior: bound the pytest worker count by free memory

Kind: behavior. Changes: `tests/invariants/test_test_settings.py`, `tests/support/pytest_workers.py` (new), `tests/conftest.py`.

- [ ] 1.1 Add the tests below to `tests/invariants/test_test_settings.py`. Import `read_cgroup_headroom`, `read_mem_available` and `worker_count` from `tests.support.pytest_workers` at the top level, and define `GIB = 1024**3` in the test module.
  - `test_read_mem_available_reads_the_sample_of_proc_meminfo`: write the five sample lines of [design.md](design.md#context) to `tmp_path / "meminfo"` and assert that `read_mem_available(path)` is `24558348 * 1024`. Add `test_read_mem_available_returns_none_without_a_meminfo_file` for a path that does not exist.
  - `test_read_cgroup_headroom_subtracts_memory_current_from_memory_max`: write `16 GiB` to `memory.max` and `4 GiB` to `memory.current` in files under `tmp_path`, and assert that `read_cgroup_headroom(max_path, current_path)` is `12 * GIB`. Add `test_read_cgroup_headroom_is_none_when_memory_max_is_unlimited` for `max` in `memory.max` and for a missing file.
  - `test_worker_count_caps_workers_by_free_memory`: parametrize `mem_gib, expected` over `(64, 16)`, `(20, 8)` and `(3, 1)`, and assert that `worker_count(16, mem_gib * GIB, None, None)` is `expected`.
  - `test_worker_count_caps_workers_by_cgroup_headroom`: write `16 GiB` to `memory.max` and `4 GiB` to `memory.current` in its own files under `tmp_path`, because pytest gives each test a different `tmp_path`, call `read_cgroup_headroom(max_path, current_path)`, and assert that `worker_count(16, 64 * GIB, headroom, None)` is `4`.
  - `test_worker_count_follows_environment_variable`: assert that `worker_count(16, 64 * GIB, None, "6")` and `worker_count(8, 3 * GIB, None, "6")` are both `6`. Add `test_worker_count_ignores_a_non_numeric_environment_variable`: `worker_count(16, 20 * GIB, None, "six")` is `8`.
  - `test_worker_count_without_proc_meminfo_returns_cpu_count`: `worker_count(8, None, None, None)` is `8`.
  - Verification: `$ uv run pytest -n 4 tests/invariants/test_test_settings.py` (fails before task 1.2 because `tests.support.pytest_workers` does not exist)
- [ ] 1.2 Add `tests/support/pytest_workers.py` with the constants, `worker_count`, `read_mem_available` and `read_cgroup_headroom` that [design.md](design.md#the-worker-rule-is-a-pure-function) gives. Import only standard-library modules and define no `pytest_*` name, so `tests/support/bootstrap.py` treats the module as a plain helper. In `tests/conftest.py`, add `pytest_xdist_auto_num_workers()` below `pytest_plugins`, import the three names inside the function body, and give it `os.process_cpu_count() or os.cpu_count() or 1`, `read_mem_available()`, `read_cgroup_headroom()` and `os.environ.get("PYTEST_XDIST_AUTO_NUM_WORKERS")`. Do not import `psutil`.
  - Verification: `$ uv run pytest -n 4 tests/invariants/test_test_settings.py && uv run ruff check tests/conftest.py tests/support/pytest_workers.py tests/invariants/test_test_settings.py && uv run ruff format --check tests/conftest.py tests/support/pytest_workers.py tests/invariants/test_test_settings.py`

## 2. Documents: state the worker rule and the override

Kind: other. Changes: `pyproject.toml`, `docs/TESTING.md`, `CONTRIBUTING.md`, `src/devops_cli/ai/knowledge_base/devops_cli/tasks/ci_quality_gate.md`.

- [ ] 2.1 Change the comment above `addopts` in `pyproject.toml` to state that the logical CPU count is limited by free memory. In `docs/TESTING.md`, add a bullet under `### Run time` with the formula `max(1, min(logical CPUs, (free memory - 4 GiB) // 2 GiB))`, the `MemAvailable` and cgroup sources, the fallback to the logical CPU count without `/proc/meminfo`, and the override `PYTEST_XDIST_AUTO_NUM_WORKERS=<n>` (for example `PYTEST_XDIST_AUTO_NUM_WORKERS=4 make test`). Change the sentence at `docs/TESTING.md:201` and the sentence at `CONTRIBUTING.md:132` to say "up to one pytest worker for each CPU, limited by free memory". Change the sentence at `src/devops_cli/ai/knowledge_base/devops_cli/tasks/ci_quality_gate.md:75` in the same way.
  - Verification: `$ uv run devops docs check && uv run vale docs/TESTING.md CONTRIBUTING.md src/devops_cli/ai/knowledge_base/devops_cli/tasks/ci_quality_gate.md && uv run pre-commit run rumdl-check --all-files && uv run pre-commit run check-toml --all-files`

## Workflow follow-up

- Archive the change after every task is ticked: `uv run devops openspec archive 11400-size-the-pytest-workers-by-the`.
- Pending an agent: after the merge, run `uv run pytest -n 4 tests/invariants/test_test_settings.py` on `origin/main`, and with the run id from `uv run devops gh run list --workflow ci.yml --branch main --limit 1`, read `uv run devops gh run view <run_id> --log` for the `created: <n>/<n> workers` line of shard 1; post one comment on #11400 with the exit status and passed count of the tests and the worker count, which shall be 4.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
