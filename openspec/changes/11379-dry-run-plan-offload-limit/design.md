# Design

## Decisions

- **The command owns the dry run.** `execute_embedding_benchmark` prints the plan and returns before `EmbeddingBenchmarkRunner.run`, which prints a header and progress lines on standard output. The runner has no dry-run state, so no code path makes a report without a measurement.
- **The dry run reads the corpus.** `EmbeddingBenchmarkRunner.load_corpus` reads local files only and raises the error of a folder with no symbol to query by. The table and Markdown formats show its summary line after the requests.
- **The key is `is_dry_run`.** `devops ai benchmark --type auto` selects the chat or the embedding benchmark, and the JSON of the chat dry run has the keys `is_dry_run` and `requests` (`render_tasks_dry_run`).
- **A walk reports what it left out.** `_walk_python_files` and `_scout_files` stop at the first file past the limit and return that fact. A tree of exactly the limit is read to its end, so it is a success.
- **One function builds the result of a search.** `SubAgentSlot._search_result` sets the status, the note in `output` and the same note in `error`. The note comes first, because `_bound_text_lines` in `src/devops_cli/ai/mcp/server.py` cuts long output at its end.
- **`ai harness run` follows the same rule.** `_evaluate_tiered_status` gave `failed` for each status other than `success`, so an incomplete search would show as "Search failed".

## Rejected alternatives

- **A dry run in the runner that returns an empty report.** `run` prints a header before the results (`src/devops_cli/ai/benchmark/embedding_runner.py`), so the JSON format would not parse: `json.loads` of the output failed with `Expecting value: line 2 column 1`.
- **Print the plan with no change to `plan_ai_benchmark`.** The plan is all that the dry run prints. For 2 models, one with an endpoint, and 2 servers it held 4 requests where the run has 3 targets, and the path `/api/embeddings`, which the run does not use.
- **Remove the limits of the harness searches.** The decision of #11385 keeps the command and the limit.
- **Report the limit when the count of files equals it.** A tree of exactly 100 files is read in full, and an acceptance criterion of #11385 asks for `success`.
