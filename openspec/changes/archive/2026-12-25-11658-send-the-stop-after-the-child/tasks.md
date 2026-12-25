# Tasks

## 1. Test

- [x] 1.1 Give the child of the test one line of input, and let it read the line before it writes its pids.
  - Verification: `$ uv run pytest -n 0 --no-cov -q tests/core/test_process.py -k thread_that_waits`
- [x] 1.2 Run the test with a record of the child that is 1 second late. The old test fails after 65 s with `TimeoutExpired`, and the new test passes in 6 s.
  - Verification: `$ t=$(mktemp -d) && printf 'import time\nimport pytest\nfrom devops_cli.core import process\n\n\n@pytest.fixture(autouse=True)\ndef _late(monkeypatch):\n    real = process._record_child\n\n    def late(child):\n        end = time.monotonic() + 1\n        while time.monotonic() < end:\n            pass\n        real(child)\n\n    monkeypatch.setattr(process, "_record_child", late)\n' > $t/late_record.py && PYTHONPATH=$t uv run pytest -p late_record -n 0 --no-cov -q tests/core/test_process.py -k thread_that_waits`
- [x] 1.3 Prove that the test still finds the fault that it guards. The output goes to pipes that nobody reads during the stop, and the test fails after 30 s with `(['int'], -9)`.
  - Verification: `$ t=$(mktemp -d) && printf 'import pytest\nfrom devops_cli.core import process\n\n\n@pytest.fixture(autouse=True)\ndef _pipes(monkeypatch):\n    real = process._output_files\n    monkeypatch.setattr(process, "_output_files", lambda enabled, *, text: real(False, text=text))\n' > $t/to_pipes.py && PYTHONPATH=$t uv run pytest -p to_pipes -n 0 --no-cov -q tests/core/test_process.py -k thread_that_waits`
- [x] 1.4 Give the child of `test_a_signal_stop_keeps_the_output_when_a_lost_grandchild_holds_the_pipe` one line of input too. With a child start that returns 1 second late, the old test loses the output, and the new test passes.
  - Verification: `$ t=$(mktemp -d) && printf 'import subprocess\nimport time\nimport pytest\n\n\n@pytest.fixture(autouse=True)\ndef _late(monkeypatch):\n    real = subprocess.Popen._execute_child\n\n    def late(self, *args, **kwargs):\n        real(self, *args, **kwargs)\n        end = time.monotonic() + 1\n        while time.monotonic() < end:\n            pass\n\n    monkeypatch.setattr(subprocess.Popen, "_execute_child", late)\n' > $t/late_child.py && PYTHONPATH=$t uv run pytest -p late_child -n 0 --no-cov -q tests/core/test_process.py -k lost_grandchild`
