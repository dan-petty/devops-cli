# Tasks

Each test of a task fails on the base, unless the task says that it is a guard. A guard passes on the base and must stay green.

## 1. Prometheus durations read the Prometheus grammar and name bad input

Kind: behavior. Reads: `src/devops_cli/prometheus/client.py`, `src/devops_cli/prometheus/dashboard_queries.py`, `src/devops_cli/grafana/linter.py`, `src/devops_cli/grafana/pipeline_dashboard.py`, `src/devops_cli/lang/en/errors.py`. Changes: `src/devops_cli/prometheus/client.py`, `src/devops_cli/grafana/linter.py`, `src/devops_cli/grafana/pipeline_dashboard.py`, `src/devops_cli/lang/en/errors.py`, `tests/prometheus/test_prometheus_client.py`, `tests/commands/test_prometheus.py`, `tests/grafana/test_grafana_dashboards.py`.

- [ ] 1.1 Write the tests.
  - `tests/prometheus/test_prometheus_client.py`, `test_a_relative_duration_is_read_as_seconds`: delete the cases `("", 0.0)` and `("invalid", 0.0)`, add `("1h30m", 5400.0)`, `("500ms", 0.5)` and `("1w", 604_800.0)`, and correct the docstring.
  - The same file, new `test_an_invalid_duration_raises_and_names_the_input` over `1M`, `2H`, `1.5h`, `1m1h`, `1h1h`, `""` and `soon`: `pytest.raises(ValidationError, match=f"'{text}'")`.
  - `tests/commands/test_prometheus.py`, `test_invalid_time_option_stops_before_request`: add the cases `("query-range", "--start", "1M")` and `("query-range", "--start", "2H")`.
  - `tests/grafana/test_grafana_dashboards.py`, new `test_the_window_of_a_snapshot_gauge_is_a_duration_of_one_hour_or_more` after `test_pipeline_dashboard_bare_gauge_selector_fails_and_names_panel_and_query`: the panel `Time in a phase` reads `last_over_time(devops_cli_roadmap_item_age_seconds{job=~"$job",repo=~"$repo"}[<window>])`. `validate_roadmap_pipeline_dashboard` gives no error for `1h30m` and `53w`, and one error for `1.5h`. The windows `90m` (no error) and `30m` (one error) are guards, and so is `1.5h`.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_prometheus_client.py tests/commands/test_prometheus.py tests/grafana/test_grafana_dashboards.py` (the new cases fail)
- [ ] 1.2 Write the code of `design.md` decision 1.
  - `src/devops_cli/prometheus/client.py`: `_DURATION_UNITS` with seven units, `_DURATION_RE`, and `parse_duration` with its docstring. Delete `re.IGNORECASE` from `_RELATIVE_DURATION_RE`.
  - `src/devops_cli/lang/en/errors.py`: add `PrometheusErrorMessages.invalid_duration` with the text of the design.
  - `src/devops_cli/grafana/linter.py`, `_github_time_from_seconds`: delete the check for an empty text and the `w` branch, and return 0.0 for a `ValidationError`. The branch for `DurationTooLongError` stays.
  - `src/devops_cli/grafana/pipeline_dashboard.py`: add `_is_one_hour_or_more(window)` and call it in `_window_at_least_one_hour`.
  - Verification: `$ uv run pytest -n 4 tests/prometheus tests/commands/test_prometheus.py tests/grafana/test_grafana_dashboards.py`
  - Verification: `$ uv run mypy src/devops_cli/prometheus src/devops_cli/grafana/linter.py src/devops_cli/grafana/pipeline_dashboard.py`
  - Verification: `$ uv run devops docs check`

## 2. PromQL validation ignores hash comments

Kind: behavior. Reads: `src/devops_cli/prometheus/promql.py`. Changes: `src/devops_cli/prometheus/promql.py`, `tests/prometheus/test_promql_analysis.py`.

- [ ] 2.1 Write the tests in `tests/prometheus/test_promql_analysis.py`. `test_a_comment_is_no_part_of_the_checked_query` asserts `validate_promql(query).errors == []` for `up # it's fine`, `up # (todo` and `rate(up[5m # window\n])`, and for the guard `up{msg="# x"}`. The guard `test_a_comment_hides_no_error_of_the_next_line` asserts that `sum( # total\nup` is not valid. In each text, `\n` is a newline.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_promql_analysis.py -k comment` (the three first cases fail)
- [ ] 2.2 In `src/devops_cli/prometheus/promql.py`, make `_strip_strings` mask a comment up to its newline, and make `_check_durations` read the content of the range selector from the masked text. Delete the parameter `expression` of `_check_durations`. Change the docstring of `_strip_strings`.
  - Verification: `$ uv run pytest -n 4 tests/prometheus tests/grafana`
  - Verification: `$ uv run mypy src/devops_cli/prometheus/promql.py`

## 3. Diff file names and hunks keep spaces in paths

Kind: behavior. Reads: `src/devops_cli/review/diff.py`, `src/devops_cli/ai/review/runner.py`. Changes: `src/devops_cli/review/diff.py`, `tests/review/test_review_diff.py`.

- [ ] 3.1 Write the tests in `tests/review/test_review_diff.py`. `test_each_file_block_gives_its_path_and_its_hunks` puts a block of `mod1.py` with the hunk `@@ -1 +1 @@` before a second block with the hunk `@@ -1 +2 @@`. It asserts `diff_file_names(diff) == ["mod1.py", path]` and `extract_file_diff_hunks([diff]) == {"mod1.py": [(1, 1)], path: [(2, 2)]}` for these second blocks:
  - `docs/my guide.md` in the header, and in the `---` and `+++` lines with a tab at the end, as Git writes them;
  - the header `diff --git a/old.py b/my b/file.py` with `+++ b/my b/file.py`, which gives `my b/file.py`;
  - the header `diff --git a/old.py b/new name.py` with no `+++` line, which gives `new name.py`;
  - guards: a deleted file (`+++ /dev/null`) gives `old.py`; `diff --git "a/caf\303\251.md" "b/caf\303\251.md"` gives `"b/caf\303\251.md"` with its quotes; `diff --git one.py one.py` gives `one.py`; `diff --git i/one.py w/one.py` gives `w/one.py`.

  Add `test_the_added_lines_of_a_path_with_a_space_keep_the_path` for `extract_added_diff_lines` with the header `diff --git a/my guide.md b/my guide.md` and no `+++` line. Add the guard `test_an_added_line_that_reads_like_a_target_line_does_not_rename_its_file`: the text `+++ b/x` after the first hunk header changes no name.
  - Verification: `$ uv run pytest -n 4 tests/review/test_review_diff.py` (the three first blocks and the added lines fail)
- [ ] 3.2 In `src/devops_cli/review/diff.py`, write `_DIFF_GIT_HEADER`, the fallback in `_parse_diff_header_filename`, and `_file_blocks` with a small dataclass for a block, as in `design.md` decision 3. Write `diff_file_names` and `extract_file_diff_hunks` with `_file_blocks`, and delete `_process_diff_segment_lines`.
  - Verification: `$ uv run pytest -n 4 tests/review tests/ai/review`
  - Verification: `$ uv run mypy src/devops_cli/review/diff.py`

## 4. One bad ignore line keeps the valid lines

Kind: behavior. Reads: `src/devops_cli/core/gitignore.py`. Changes: `src/devops_cli/core/gitignore.py`, `tests/core/test_gitignore_evaluation.py`.

- [ ] 4.1 Write `test_a_bad_ignore_line_keeps_the_valid_patterns` in `tests/core/test_gitignore_evaluation.py`, over the bad lines `!`, `[z-a]` and `[[:digit:]]`. The `.gitignore` holds `*.log`, the bad line and `!keep.log`. The test asserts that `is_ignored` gives `True` for `a.log`, and `False` for `keep.log` and `a.py`. In the same file, write the guard `test_an_ignore_file_that_the_engine_refuses_keeps_the_parent_rules`: the root `.gitignore` holds `*.foo`, `d/.gitignore` holds 6,000 lines `file<number>.txt`, and `is_ignored` gives `True` for `d/a.foo`. It passes before the change and after it.
  - Verification: `$ uv run pytest -n 4 tests/core/test_gitignore_evaluation.py -k bad_ignore_line` (each case fails)
- [ ] 4.2 In `src/devops_cli/core/gitignore.py`, make `_compile` check each line, log a debug record for a line that raises, and compile the valid lines one time, as in `design.md` decision 5. When this last compile raises, log a debug record and return `None`. Keep `except Exception` with `# noqa: BLE001`.
  - Verification: `$ uv run pytest -n 4 tests/core/test_gitignore_evaluation.py tests/core/test_gitignore_performance.py`
  - Verification: `$ uv run mypy src/devops_cli/core/gitignore.py`

## 5. Rust 1.73 panic headers are detected

Kind: behavior. Reads: `src/devops_cli/sandbox/logs.py`. Changes: `src/devops_cli/sandbox/logs.py`, `tests/commands/test_sandbox_logs.py`.

- [ ] 5.1 Write `test_each_rust_panic_header_gives_one_incident` in `tests/commands/test_sandbox_logs.py`. Each case is a log of `Starting`, the header and `stack backtrace:`. The test asserts one incident with `PanicType.RUST_PANIC`, its message, and the header as `stacktrace[0]`:
  - `thread 'main' panicked at src/main.rs:2:5:`, `thread 'main' (12345) panicked at src/main.rs:2:5:` and `thread 'main' panicked at src/my file.rs:2:5:` have the header as their message;
  - guards: `thread 'main' panicked at 'assertion failed', src/lib.rs:10:5` has the message `assertion failed`, and `thread 'main' panicked at explicit panic, src/main.rs:2:5` has the message `explicit panic`.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_sandbox_logs.py -k rust_panic` (the three first headers fail)
- [ ] 5.2 In `src/devops_cli/sandbox/logs.py`, write `_RE_RUST_START` and `_extract_rust_panic_message` as in `design.md` decision 6, with a comment that names the header forms and their Rust releases.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_sandbox_logs.py`
  - Verification: `$ uv run mypy src/devops_cli/sandbox/logs.py`

## 6. Model parameter size reads NxM and m suffixes

Kind: behavior. Reads: `src/devops_cli/ai/spend/pricing.py`, `src/devops_cli/ai/capability.py`, `src/devops_cli/exceptions/ai.py`. Changes: `src/devops_cli/ai/spend/pricing.py`, `src/devops_cli/ai/capability.py`, `src/devops_cli/exceptions/ai.py`, `tests/ai/test_ai_capability.py`.

- [ ] 6.1 In `tests/ai/test_ai_capability.py`, change the result of `qwen2.5-coder:1.5b` in `test_evaluate_model_capability_local_and_cloud` from 1 to 1.5. Add `test_the_parameter_size_of_a_model_name` on `evaluate_model_capability`: `mixtral:8x22b` 176.0, `gemma3:270m` 0.27 and `phi3:3.8b-mini-4k` 3.8, and the guards `glm-4-9b-chat-1m` 9.0, `glm-1m-9b` 9.0, `qwen2.5-turbo-1m` `None` and `bge-m3:latest` `None`.
  - Verification: `$ uv run pytest -n 4 tests/ai/test_ai_capability.py` (the changed result and the three first names fail)
- [ ] 6.2 Write the code of `design.md` decision 4: `_PARAM_SIZE_RE` and `_extract_param_size_b` in `src/devops_cli/ai/spend/pricing.py`, the return type `float | None` of `evaluate_model_capability` and `{candidate_b:g}` in the failover error in `src/devops_cli/ai/capability.py`, and `candidate_tier_b: float | None` in `src/devops_cli/exceptions/ai.py`.
  - Verification: `$ uv run pytest -n 4 tests/ai/test_ai_capability.py tests/ai/mcp/test_ai_gateway.py`
  - Verification: `$ uv run mypy src/devops_cli/ai/spend/pricing.py src/devops_cli/ai/capability.py src/devops_cli/exceptions/ai.py`

## 7. Qwen3 embedding dimensions include the 4B and 8B sizes

Kind: behavior. Reads: `src/devops_cli/config/constants.py`, `src/devops_cli/ai/rag/embeddings.py`. Changes: `src/devops_cli/config/constants.py`, `src/devops_cli/ai/rag/embeddings.py`, `tests/ai/rag/test_embedding_dimension.py`.

- [ ] 7.1 Write `test_the_dimension_of_a_known_model_follows_its_size` in `tests/ai/rag/test_embedding_dimension.py`, with an engine of `AIConfig(provider="ollama", ollama_urls=[], allow_private_network=True)`: `qwen3-embedding:4b` 2560, `qwen3-embedding:8b` 4096 and `Qwen/Qwen3-Embedding-8B` 4096, and the guards `qwen3-embedding` 1024, `qwen3-embedding:0.6b` 1024 and `text-embedding-3-large` 3072.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_embedding_dimension.py` (the three first names fail)
- [ ] 7.2 Add the three keys with a comment to `CONST_KNOWN_EMBEDDING_DIMENSIONS` in `src/devops_cli/config/constants.py`. In `src/devops_cli/ai/rag/embeddings.py`, add `_known_embedding_dimension` and use it in `EmbeddingsEngine.dimension`, as in `design.md` decision 7.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_embedding_dimension.py`
  - Verification: `$ uv run mypy src/devops_cli/ai/rag/embeddings.py src/devops_cli/config/constants.py`

## 8. An embedding request never names another model

Kind: behavior. Reads: `src/devops_cli/ai/rag/embeddings.py`. Changes: `src/devops_cli/ai/rag/embeddings.py`, `tests/ai/rag/test_embedding_providers.py`, `tests/ai/rag/test_embedding_cache.py`, `tests/ai/rag/test_embedding_disk_cache.py`.

- [ ] 8.1 Write the tests.
  - `tests/ai/rag/test_embedding_providers.py`, new `test_a_direct_openai_request_names_the_configured_model` over `qwen3-embedding:0.6b`, `all-minilm` and the guard `my-own-model`: an engine of `AIConfig(provider="openai", api_base_url="http://example.com:1234/v1", allow_private_network=True)` embeds one text, and the one request names the configured model.
  - `test_a_direct_openai_key_is_no_hit_for_the_gateway` in `tests/ai/rag/test_embedding_cache.py`, and the test of the direct request and the gateway in `tests/ai/rag/test_embedding_disk_cache.py`: both requests name `qwen3-embedding:0.6b`. Change the docstrings, because the provider in the key now keeps the vectors apart. Rename the second test to `test_a_vector_of_a_direct_openai_request_is_a_miss_at_the_gateway`.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_embedding_providers.py tests/ai/rag/test_embedding_cache.py tests/ai/rag/test_embedding_disk_cache.py` (four tests fail)
- [ ] 8.2 In `src/devops_cli/ai/rag/embeddings.py`, delete `_openai_request_model` and `_resolve_openai_endpoint_and_model`. `_embed_openai` builds the endpoint and names `self.model`. `_disk_cache_model` gives `<provider>/<model>` for each provider. Change the docstrings of `_disk_cache_model` and `_valkey_key`: a direct request and the gateway can answer one name with different models.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag tests/ai/benchmark/test_embedding_benchmark.py`
  - Verification: `$ uv run mypy src/devops_cli/ai/rag/embeddings.py`

## 9. Price override file keeps valid entries and warns for bad ones

Kind: behavior. Reads: `src/devops_cli/ai/spend/pricing.py`. Changes: `src/devops_cli/ai/spend/pricing.py`, `tests/ai/spend/test_pricing_registry_overrides.py`.

- [ ] 9.1 Write the tests in `tests/ai/spend/test_pricing_registry_overrides.py`, with a `pricing_overrides.json` that each test writes.
  - `test_a_bad_override_entry_keeps_the_valid_entries_and_warns`: the file holds `bad-model` (prompt price `"not-a-number"`), `bad-shape` (the string `"1.0"`) and `good-model`. The test asserts one warning for each bad entry, in this order, and the prompt price of `good-model` from `get_pricing`.
  - `test_an_unreadable_override_file_gets_a_warning_that_names_it` over the contents `{`, `[]` and the byte `\xff`: `PricingRegistry` starts, and the path of the file is in `caplog.text`.
  - Verification: `$ uv run pytest -n 4 tests/ai/spend/test_pricing_registry_overrides.py -k "bad_override or unreadable"` (each case fails)
- [ ] 9.2 Write `_load_persisted_overrides` in `src/devops_cli/ai/spend/pricing.py` as in `design.md` decision 8.
  - Verification: `$ uv run pytest -n 4 tests/ai/spend/test_pricing_registry_overrides.py tests/ai/spend/test_ai_spend_pricing.py`
  - Verification: `$ uv run mypy src/devops_cli/ai/spend/pricing.py`

## Workflow follow-up

- Archive the change when every task is ticked: `uv run devops openspec archive 11315-correct-parsers-that-return-a-wrong`.
- Pending an agent: run the test files that this change edits on `origin/main` after the merge, and post one comment on the item with the count of passed tests.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
