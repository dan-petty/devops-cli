# Proposal: #11379

## Why

Two commands of the scope `ai` print a result that they did not get (#11311).

- #11379: a dry run of the embedding benchmark prints invented scores, such as recall 100 and score 95. It saves them in `.data/benchmarks/<session>/`, beside the real reports, and in the file of `--output`.
- #11385: `devops ai harness offload` reports "Found 0 match(es)" with the status `success` when it read only the first 100 Python files. A symbol in a file past the limit shows as absent.

## What Changes

- A dry run of the embedding benchmark prints its planned requests. It prints no score, saves no report and writes no file of `--output`. It reads the corpus as the run does, so a `--code` folder that gives no query stops the dry run too.
- The JSON format of that dry run holds the keys `is_dry_run` and `requests`, as the dry run of the chat benchmark does, and nothing stands before the JSON.
- The plan holds the requests that the run sends: `POST /api/embed` on an Ollama server, and a `model@endpoint` entry only on its endpoint, with the plain model name.
- `EmbeddingBenchmarkRunner` takes no `is_dry_run`, and `EmbeddingBenchmarkReport` has no such field: only a run makes a report.
- A harness search that stops at its limit has the status `incomplete`, and its output names the limit. This is one rule for the symbol search, the file search and the symbol catalog.
- `devops ai harness offload` and `devops ai harness run` exit 1 when the search is incomplete or failed.

The change fits one pull request. It closes #11379 and #11385.

## Capabilities

### New Capabilities

- `ai-harness`: what the local searches of the agent harness report.

### Modified Capabilities

- `ai-benchmark`: the dry run of the embedding benchmark.

## Impact

- `src/devops_cli/ai/benchmark/embedding_runner.py`, `src/devops_cli/ai/benchmark/execution.py`, `src/devops_cli/ai/ai_plans.py`, `src/devops_cli/models/benchmark.py` and `src/devops_cli/config/defaults.py`. The change deletes 11 constants `DEFAULT_DRY_RUN_EMBEDDING_*`. `DEFAULT_DRY_RUN_EMBEDDING_DIMENSION` stays, because `src/devops_cli/ai/rag/embeddings.py` and `src/devops_cli/ai/rag/indexer.py` read it.
- `src/devops_cli/ai/harness/slots.py` and `src/devops_cli/commands/ai_harness.py`.
- The MCP tool `ai_harness_offload` gives an incomplete search as a tool error, which holds the output.

## Feasibility

Checked on `origin/main` e3fa57555.

- `devops ai benchmark --type embedding --dry-run --output report.json` printed a leaderboard with a score of 95.0% for each model. It wrote `report.json` and `.data/benchmarks/<session>/embedding_report.json`.
- The same dry run with the model `m2@http://example.com:11434` and two servers planned `m2@http://example.com:11434` as the model name on both servers. `EmbeddingBenchmarkRunner.run` sends `m2` to the endpoint only.
- The Ollama plan named `/api/embeddings`. `_ollama_embed_endpoint` in `src/devops_cli/ai/rag/embeddings.py` posts to `/api/embed`.
- A tree of 101 Python files gave 100 files scanned, the status `success` and exit 0.

## Existing Tool Considered

None: both items correct the output of the project's own commands. The plan uses `render_request_plan` and `plan_ai_benchmark`, which the project has.
