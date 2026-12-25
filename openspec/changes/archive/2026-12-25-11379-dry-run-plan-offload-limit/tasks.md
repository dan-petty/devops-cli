# Tasks

## 1. The dry run of the embedding benchmark (#11379)

Kind: behavior.

- [x] 1.1 Write the tests of the dry run in the three formats, and the test that compares the JSON plan with the requests of the run.
  - Verification: `$ uv run pytest -n 4 tests/ai/benchmark/test_embedding_benchmark.py`
- [x] 1.2 Print the plan in `execute_embedding_benchmark`, remove the dry run of `EmbeddingBenchmarkRunner` with its constants and tests, and plan the requests that the run sends.
  - Verification: `$ uv run pytest -n 4 tests/ai/benchmark tests/ai/test_ai_plans_configured_urls.py tests/commands/test_ai_model_gateway_dry_run.py`

## 2. The limit of a harness search (#11385)

Kind: behavior.

- [x] 2.1 Write the tests of a tree past the limit, of a tree of exactly the limit and of a missing folder, for each search.
  - Verification: `$ uv run pytest -n 4 tests/ai/harness/test_harness_slots.py`
- [x] 2.2 Report the status `incomplete` with the limit, and exit 1 in `src/devops_cli/commands/ai_harness.py`.
  - Verification: `$ uv run pytest -n 4 tests/ai/harness/test_harness_slots.py`

## 3. Documents

- [x] 3.1 Regenerate the command and MCP references, and the snapshot of the MCP tool listing, which holds the description of `ai_harness_offload`.
  - Verification: `$ uv run devops docs check`

- Pending a person: review the diff in tuicr (`tuicr -r <base>..HEAD`).
