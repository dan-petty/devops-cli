# Tasks

## 1. Redact the error text of a failed peer evaluation (behavior)

- [x] Add a test to `tests/ai/benchmark/test_ai_benchmark.py` that makes a mock model client raise `RuntimeError` with a synthetic GitHub token in its text, calls `BenchmarkRunner._evaluate_response` with that client, and asserts that the log record and the `feedback` of the returned `PeerGrade` hold `<masked-github-token>` and no part of the token value.
  Verification: `$ uv run pytest -n 4 tests/ai/benchmark/test_ai_benchmark.py -k redact`
- [x] In the `except Exception as exc` handler of `BenchmarkRunner._evaluate_response` in `src/devops_cli/ai/benchmark/runner.py`, set the error text to `redact_text(str(exc))` and pass that text to the `logger.warning` call and to `PeerGrade.feedback`.
  Verification: `$ uv run pytest -n 4 tests/ai/benchmark/test_ai_benchmark.py`

## 2. Redact the embedding failure reason before its cut (behavior)

- [x] Add a test to `tests/ai/benchmark/test_embedding_benchmark.py` that calls `_failure_reason` of `src/devops_cli/ai/benchmark/embedding_runner.py` with an exception whose text holds a synthetic GitHub token and is longer than `CONST_MAX_ERROR_DETAIL_LENGTH`, with the token placed so the cut would fall inside it, and asserts that the returned reason holds `<masked-github-token>` and no part of the token value.
  Verification: `$ uv run pytest -n 4 tests/ai/benchmark/test_embedding_benchmark.py -k failure_reason`
- [x] Import `redact_text` from `devops_cli.security.sanitizer` in `src/devops_cli/ai/benchmark/embedding_runner.py` and call it on the whole reason in `_failure_reason` before the slice to `CONST_MAX_ERROR_DETAIL_LENGTH`.
  Verification: `$ uv run pytest -n 4 tests/ai/benchmark/test_embedding_benchmark.py`

## Workflow follow-up

- Pending an agent: after the merge, run `uv run pytest -n 4 tests/ai/benchmark/test_ai_benchmark.py tests/ai/benchmark/test_embedding_benchmark.py -k redact` and post one comment on #12197 with the result; the tests pass when the fix holds.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
