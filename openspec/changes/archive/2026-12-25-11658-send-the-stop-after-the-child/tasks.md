# Tasks

## 1. Test

- [x] 1.1 Give the child of the test one line of input, and let it read the line before it writes its pids.
  - Verification: `$ uv run pytest -n 0 --no-cov -q tests/core/test_process.py -k thread_that_waits`
- [x] 1.2 Run the test with a record of the child that is 1 second late. The old test fails after 65 s with `TimeoutExpired`, and the new test passes in 6 s.
  - Verification: `$ t=$(mktemp -d) && printf 'import time\nimport pytest\nfrom devops_cli.core import process\n\n\n@pytest.fixture(autouse=True)\ndef _late(monkeypatch):\n    real = process._record_child\n\n    def late(child):\n        end = time.monotonic() + 1\n        while time.monotonic() < end:\n            pass\n        real(child)\n\n    monkeypatch.setattr(process, "_record_child", late)\n' > $t/late_record.py && PYTHONPATH=$t uv run pytest -p late_record -n 0 --no-cov -q tests/core/test_process.py -k thread_that_waits`
- [x] 1.3 Prove that the test still finds the fault that it guards: with `captured_grace = False` in `src/devops_cli/core/process.py`, the output goes to a pipe that nobody reads, and the test fails.
