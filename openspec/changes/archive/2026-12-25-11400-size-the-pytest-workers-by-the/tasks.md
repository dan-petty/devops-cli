# Tasks

## 1. Behavior: bound the pytest worker count by free memory

Kind: behavior. Changes: `tests/invariants/test_test_settings.py`, `tests/support/pytest_workers.py` (new), `tests/conftest.py`.

- [x] 1.1 Add the tests below to `tests/invariants/test_test_settings.py`, with the sample of `/proc/meminfo` of [design.md](design.md#context).
  - `test_the_free_memory_limits_the_workers`: 16 CPUs with 64, 20 and 3 GiB free give 16, 8 and 1.
  - `test_the_smaller_of_the_machine_and_the_cgroup_limits_the_workers`: 64 GiB free with a headroom of 12 GiB gives 4, 12 GiB free with a headroom of 64 GiB gives 4, and 3 GiB free with a headroom of 64 GiB gives 1. The last two fail when the rule ignores `MemAvailable`.
  - `test_the_variable_of_xdist_sets_the_workers`, `test_a_variable_that_is_no_number_gives_a_warning_and_the_memory_rule` and `test_the_cpus_limit_the_workers_when_the_free_memory_is_not_known`.
  - `test_the_free_memory_comes_from_meminfo`: the sample, and a file that does not exist.
  - `test_the_smallest_headroom_of_the_cgroup_and_its_ancestors_counts`: three cases, in which the smallest headroom is the one of the own cgroup, of its parent and of the root. The last two fail when the reader skips an ancestor.
  - `test_a_cgroup_with_no_limit_gives_no_headroom`: no `cgroup` file, no `0::` line, no `memory.max` and the value `max`.
  - `test_the_hook_of_the_suite_uses_the_free_memory`: asks the hook through `request.config.hook`, with replaced readers. It fails with no project hook, because the hook of pytest-xdist then gives the count of the CPUs.
  - Verification: `$ uv run pytest -n 4 tests/invariants/test_test_settings.py` (fails before task 1.2 because `tests.support.pytest_workers` does not exist)
- [x] 1.2 Add `tests/support/pytest_workers.py` with the constants, `worker_count`, `read_mem_available` and `read_cgroup_headroom` that [design.md](design.md#the-worker-rule-is-a-pure-function) gives. `read_cgroup_headroom` reads the cgroup v2 path of the process from `/proc/self/cgroup` and checks that directory and its ancestors under `/sys/fs/cgroup`. `worker_count` warns before it continues the rule for a non-numeric `PYTEST_XDIST_AUTO_NUM_WORKERS`. Import only standard-library modules and define no `pytest_*` name, so `tests/support/bootstrap.py` treats the module as a plain helper. In `tests/conftest.py`, add `pytest_xdist_auto_num_workers()` below `pytest_plugins`, import the module inside the function body, and give it `os.process_cpu_count() or os.cpu_count() or 1`, `read_mem_available()`, `read_cgroup_headroom()` and `os.environ.get("PYTEST_XDIST_AUTO_NUM_WORKERS")`. Do not import `psutil`.
  - Verification: `$ uv run pytest -n 4 tests/invariants/test_test_settings.py && uv run ruff check tests/conftest.py tests/support/pytest_workers.py tests/invariants/test_test_settings.py && uv run ruff format --check tests/conftest.py tests/support/pytest_workers.py tests/invariants/test_test_settings.py`

## 2. Documents: state the worker rule and the override

Kind: other. Changes: `pyproject.toml`, `docs/TESTING.md`, `CONTRIBUTING.md`, `src/devops_cli/ai/knowledge_base/devops_cli/tasks/ci_quality_gate.md`.

- [x] 2.1 Change the comment above `addopts` in `pyproject.toml` to state that the logical CPU count is limited by free memory. In `docs/TESTING.md`, add a bullet under `### Run time` with the formula `max(1, min(logical CPUs, (free memory - 4 GiB) // 2 GiB))`, the `MemAvailable` and cgroup sources, the fact that the cgroup files are those of the process's cgroup from `/proc/self/cgroup` and its ancestors, the fallback to the logical CPU count without `/proc/meminfo`, and the override `PYTEST_XDIST_AUTO_NUM_WORKERS=<n>` (for example `PYTEST_XDIST_AUTO_NUM_WORKERS=4 make test`). Change the sentence at `docs/TESTING.md:201` and the sentence at `CONTRIBUTING.md:132` to say "up to one pytest worker for each CPU, limited by free memory". Change the sentence at `src/devops_cli/ai/knowledge_base/devops_cli/tasks/ci_quality_gate.md:75` in the same way.
  - Verification: `$ uv run devops docs check && uv run vale docs/TESTING.md CONTRIBUTING.md src/devops_cli/ai/knowledge_base/devops_cli/tasks/ci_quality_gate.md && uv run pre-commit run rumdl-check --all-files && uv run pre-commit run check-toml --all-files`

## Workflow follow-up

- Archive the change after every task is ticked: `uv run devops openspec archive 11400-size-the-pytest-workers-by-the`.
- Pending an agent: after the merge, run `uv run pytest -n 4 tests/invariants/test_test_settings.py` on `origin/main`, and with the run id from `uv run devops gh run list --workflow ci.yml --branch main --limit 1`, read `uv run devops gh run view <run_id> --log` for the `created: <n>/<n> workers` line of shard 1; post one comment on #11400 with the exit status and passed count of the tests and the worker count, which shall be 4.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
