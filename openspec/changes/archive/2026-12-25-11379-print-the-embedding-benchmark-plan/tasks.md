# Tasks

## 1. The dry run of the embedding benchmark (#11379)

Kind: behavior.

- [x] 1.1 Write the tests of the dry run in the three formats, and the test that compares the JSON plan with the requests of the run.
  - Verification: `$ uv run pytest -n 4 tests/ai/benchmark/test_embedding_benchmark.py`
- [x] 1.2 Print the plan in `execute_embedding_benchmark`, remove the dry run of `EmbeddingBenchmarkRunner` with its constants and tests, and plan the requests that the run sends.
  - Verification: `$ uv run pytest -n 4 tests/ai/benchmark tests/ai/test_ai_plans_configured_urls.py tests/commands/test_ai_model_gateway_dry_run.py`

- Pending a person: review the diff in tuicr (`tuicr -r <base>..HEAD`).
