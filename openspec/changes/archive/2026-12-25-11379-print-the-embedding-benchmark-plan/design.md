# Design

## Decisions

- **The command owns the dry run.** `execute_embedding_benchmark` prints the plan and returns before `EmbeddingBenchmarkRunner.run`, which prints a header and progress lines on standard output. The runner has no dry-run state, so no code path makes a report without a measurement.
- **The dry run reads the corpus.** `EmbeddingBenchmarkRunner.load_corpus` reads local files only and raises the error of a folder with no symbol to query by. The table and Markdown formats show its summary line after the requests.
- **The key is `is_dry_run`.** `devops ai benchmark --type auto` selects the chat or the embedding benchmark, and the JSON of the chat dry run has the keys `is_dry_run` and `requests` (`render_tasks_dry_run`).
- **The plan and the run choose the API of a server with one function.** `configured_provider` in `src/devops_cli/ai/benchmark/model_spec.py` gives the provider of the configured server with the origin of an endpoint. `EmbeddingBenchmarkRunner` and `plan_ai_benchmark` both call it, and both use the provider of the run for each other endpoint.

## Rejected alternatives

- **A dry run in the runner that returns an empty report.** `run` prints a header before the results (`src/devops_cli/ai/benchmark/embedding_runner.py`), so the JSON format would not parse: `json.loads` of the output failed with `Expecting value: line 2 column 1`.
- **Print the plan with no change to `plan_ai_benchmark`.** The plan is all that the dry run prints. For 2 models, one with an endpoint, and 2 servers it held 4 requests where the run has 3 targets, and the path `/api/embeddings`, which the run does not use.
- **Plan the path from the provider alone.** With `--provider gateway` and an endpoint in `ai.ollama_urls`, the plan held `/v1/embeddings` where the run posts to `/api/embed`.
