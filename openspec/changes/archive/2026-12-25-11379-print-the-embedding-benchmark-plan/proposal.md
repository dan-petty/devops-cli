# Proposal: #11379

## Why

A dry run of the embedding benchmark prints invented scores, such as recall 100 and score 95 (#11379, part of #11311). It saves them in `.data/benchmarks/<session>/`, beside the real reports, and in the file of `--output`.

## What Changes

- A dry run of the embedding benchmark prints its planned requests. It prints no score, saves no report and writes no file of `--output`. It reads the corpus as the run does, so a `--code` folder that gives no query stops the dry run too.
- The JSON format of that dry run holds the keys `is_dry_run` and `requests`, as the dry run of the chat benchmark does, and nothing stands before the JSON.
- The plan holds the requests that the run sends. On an Ollama server this is `POST /api/embed`. On the gateway or an OpenAI-compatible server it is `POST /v1/embeddings`. A `model@endpoint` entry is only on its endpoint, with the plain model name.
- `EmbeddingBenchmarkRunner` takes no `is_dry_run`, and `EmbeddingBenchmarkReport` has no such field: only a run makes a report.

The change fits one pull request, together with #11385, which changes another command of the scope `ai`.

## Capabilities

### Modified Capabilities

- `ai-benchmark`: the dry run of the embedding benchmark.
- `configured-service-urls`: the Ollama path that the gateway plan does not hold.

## Impact

- `src/devops_cli/ai/benchmark/embedding_runner.py`, `src/devops_cli/ai/benchmark/execution.py`, `src/devops_cli/ai/benchmark/model_spec.py`, `src/devops_cli/ai/ai_plans.py`, `src/devops_cli/models/benchmark.py` and `src/devops_cli/config/defaults.py`. The change deletes 11 constants `DEFAULT_DRY_RUN_EMBEDDING_*`. `DEFAULT_DRY_RUN_EMBEDDING_DIMENSION` stays, because `src/devops_cli/ai/rag/embeddings.py` and `src/devops_cli/ai/rag/indexer.py` read it.
- The plan of the chat benchmark also gives a `model@endpoint` entry only on its endpoint, because both plans use one list of targets.

## Feasibility

Checked on `origin/main` e3fa57555.

- `devops ai benchmark --type embedding --dry-run --output report.json` printed a leaderboard with a score of 95.0% for each model. It wrote `report.json` and `.data/benchmarks/<session>/embedding_report.json`.
- The same dry run with the model `m2@http://example.com:11434` and two servers planned `m2@http://example.com:11434` as the model name on both servers. `EmbeddingBenchmarkRunner.run` sends `m2` to the endpoint only.
- The Ollama plan named `/api/embeddings`. `_ollama_embed_endpoint` in `src/devops_cli/ai/rag/embeddings.py` posts to `/api/embed`.
- With `--provider openai --servers https://example.com/v1` the plan named an Ollama path on that server. The run posts to `https://example.com/v1/embeddings`.

## Existing Tool Considered

None: the change corrects the output of the project's own command. The plan uses `render_request_plan` and `plan_ai_benchmark`, which the project has.
