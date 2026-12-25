# Tasks

## 1. Prometheus durations read the Prometheus grammar and name bad input

Kind: behavior. Reads: `src/devops_cli/prometheus/client.py`, `src/devops_cli/grafana/linter.py`, `src/devops_cli/grafana/pipeline_dashboard.py`, `src/devops_cli/lang/en/errors.py`, `tests/prometheus/test_prometheus_client.py`, `tests/grafana/test_grafana_dashboards.py`. Changes: `src/devops_cli/prometheus/client.py`, `src/devops_cli/grafana/linter.py`, `src/devops_cli/grafana/pipeline_dashboard.py`, `src/devops_cli/lang/en/errors.py`, `tests/prometheus/test_prometheus_client.py`.

- [ ] 1.1 Write the failing tests in `tests/prometheus/test_prometheus_client.py`. In the parametrization of `test_a_relative_duration_is_read_as_seconds` (`:234-246`), delete the `("", 0.0)` and `("invalid", 0.0)` cases and add `("1h30m", 5400.0)`, `("500ms", 0.5)` and `("1w", 604800.0)`; keep `90` and the `365d` / `DurationTooLongError` test. Add `test_an_invalid_duration_raises_and_names_the_input`, parametrized over `1M`, `""` and `"soon"`, which asserts `pytest.raises(ValidationError)` with the input text in `str(raised.value)`. Import `ValidationError` from `devops_cli.exceptions`. The new cases fail on the base, where `1h30m`, `500ms` and `1w` return `0.0` and `1M` returns `60.0`.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_prometheus_client.py`
- [ ] 1.2 Implement the grammar in `src/devops_cli/prometheus/client.py`. Replace `_DURATION_UNITS` (`:37`) with `{"ms": 0.001, "s": 1.0, "m": 60.0, "h": 3600.0, "d": 86400.0, "w": 604800.0, "y": 31536000.0}`. In `parse_duration` (`:70-88`), match the whole text as one or more `<number><unit>` components (number `\d+(?:\.\d+)?`, unit `ms|[smhdwy]`, case-sensitive) or as a plain decimal number of seconds; sum `float(number) * _DURATION_UNITS[unit]`; for any other text raise `ValidationError(ERRORS.prometheus.invalid_duration.format(value=text))`; keep the `> MAX_DURATION_SECONDS` `DurationTooLongError`. Update the docstring. Add `invalid_duration` to `PrometheusErrorMessages` in `src/devops_cli/lang/en/errors.py:546-553` with the text "Invalid Prometheus duration '{value}'. Use one or more <number><unit> components with units ms, s, m, h, d, w or y, or a number of seconds." In `src/devops_cli/grafana/linter.py:361-373` delete the duplicate `w` branch in `_github_time_from_seconds`, catch `ValidationError` and return `0.0`, and catch `DurationTooLongError` and return `_MAX_GITHUB_WORKFLOW_RUNS_WINDOW_SECONDS + 1.0`; update its docstring. In `src/devops_cli/grafana/pipeline_dashboard.py:102-110` catch `ValidationError` in `_window_at_least_one_hour` and return `False` for an invalid window. Leave `parse_time_option`'s accepted options unchanged.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_prometheus_client.py tests/grafana/test_grafana_dashboards.py`
  - Verification: `$ uv run mypy src/devops_cli/prometheus/client.py src/devops_cli/grafana/linter.py src/devops_cli/grafana/pipeline_dashboard.py`
  - Verification: `$ uv run devops docs generate`
  - Verification: `$ uv run devops docs check`

## 2. PromQL validation ignores hash comments

Kind: behavior. Reads: `src/devops_cli/prometheus/promql.py`, `tests/prometheus/test_promql_analysis.py`. Changes: `src/devops_cli/prometheus/promql.py`, `tests/prometheus/test_promql_analysis.py`.

- [ ] 2.1 Write `test_hash_comments_are_ignored` in `tests/prometheus/test_promql_analysis.py`: assert `validate_promql("up # it's fine").valid is True` and `validate_promql("up # (todo").valid is True`. The test fails on the base with `Unterminated string literal` and `Unclosed '('`.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_promql_analysis.py -k hash_comments`
- [ ] 2.2 In `src/devops_cli/prometheus/promql.py`, extend `_strip_strings` (`:79-110`): when no quote is open and the character is `#`, append a space for each character up to the next newline (keep the newline) and continue; keep the existing string handling, so a `#` inside a string stays string content. Update the docstring to mention comments. The `_TOKEN_REGEX` comment group and `_tokens` need no change.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_promql_analysis.py`
  - Verification: `$ uv run mypy src/devops_cli/prometheus/promql.py`

## 3. Diff file names and hunks keep spaces in paths

Kind: behavior. Reads: `src/devops_cli/review/diff.py`, `tests/review/test_review_diff.py`. Changes: `src/devops_cli/review/diff.py`, `tests/review/test_review_diff.py`.

- [ ] 3.1 Write the failing tests in `tests/review/test_review_diff.py` next to `test_extract_file_diff_hunks` (`:39`) and `test_diff_file_names` (`:101`): `test_a_path_with_a_space_is_kept_whole` uses a block with `diff --git a/docs/my guide.md b/docs/my guide.md`, `--- a/docs/my guide.md`, `+++ b/docs/my guide.md` and a hunk `@@ -1 +1 @@`; assert `diff_file_names(block) == ["docs/my guide.md"]` and `extract_file_diff_hunks([block]) == {"docs/my guide.md": [(1, 1)]}`. Add `test_a_header_without_a_target_line_keeps_the_header_target` for `diff --git a/old.py b/renamed.py` (no `+++` line), asserting `diff_file_names` gives `["renamed.py"]` and `extract_file_diff_hunks` keys `renamed.py`. Add `test_a_deleted_file_keeps_the_header_target` for `diff --git a/old.py b/old.py` with `+++ /dev/null`, asserting both functions keep `old.py`. The space and deleted-file cases fail on the base.
  - Verification: `$ uv run pytest -n 4 tests/review/test_review_diff.py`
- [ ] 3.2 In `src/devops_cli/review/diff.py`, add `_DIFF_GIT_HEADER = re.compile(r"^diff --git a/(?P<old>.+) b/(?P<new>.+)$")` and `_target_from_plus_line(line)` returning `line[6:].strip()` for `+++ b/` and `None` for `+++ /dev/null`. Change `_parse_diff_header_filename` (`:90-99`) to return `match["new"]` from the regex for `diff --git` and keep the `### File: ` parse. In `diff_file_names` (`:131-145`) and `extract_file_diff_hunks` / `_process_diff_segment_lines` (`:102-128`), track the target of the current `diff --git` header, replace it with the `+++ b/` target when that line appears in the block (moving the still-empty hunk list key), keep the header target for `+++ /dev/null`, and keep `### File: ` names; `dict.fromkeys` preserves first occurrence. Update `_resolve_diff_path` (`:147-155`) to use the helpers.
  - Verification: `$ uv run pytest -n 4 tests/review/test_review_diff.py`
  - Verification: `$ uv run mypy src/devops_cli/review/diff.py`

## 4. One bad ignore line keeps the valid lines

Kind: behavior. Reads: `src/devops_cli/core/gitignore.py`, `tests/core/test_gitignore_evaluation.py`. Changes: `src/devops_cli/core/gitignore.py`, `tests/core/test_gitignore_evaluation.py`.

- [ ] 4.1 Write `test_a_bad_ignore_line_keeps_the_valid_patterns` in `tests/core/test_gitignore_evaluation.py` next to `test_a_malformed_ignore_file_does_not_break_evaluation` (`:186`): a repository with `.gitignore` text `"*.log\n!\n"` and files `a.log` and `a.py`; assert `GitignoreIndex(repo_root=repo).is_ignored(repo / "a.log", is_dir=False) is True` and the same for `a.py` is `False`. The test fails on the base, where `_compile` returns `None` for the list and `a.log` is not ignored.
  - Verification: `$ uv run pytest -n 4 tests/core/test_gitignore_evaluation.py -k bad_ignore_line`
- [ ] 4.2 In `src/devops_cli/core/gitignore.py:53-66`, change `_compile` to compile each line separately: inside `_compile` import `pathspec` and `GitIgnorePatternError` from `pathspec.patterns.gitignore`; for each line call `pathspec.PathSpec.from_lines(CONST_GITIGNORE_PATTERN_STYLE, [line])` in a per-line `try`; on `GitIgnorePatternError` log `logger.debug("Skipping invalid ignore pattern %r: %s", line, exc)` and continue; combine valid specs with `result = line_spec if result is None else result + line_spec`; return `result` (`None` when no pattern compiled). Keep the `"gitignore"` style comment and update the docstring.
  - Verification: `$ uv run pytest -n 4 tests/core/test_gitignore_evaluation.py tests/core/test_gitignore_performance.py`
  - Verification: `$ uv run mypy src/devops_cli/core/gitignore.py`

## 5. Rust 1.73 panic headers are detected

Kind: behavior. Reads: `src/devops_cli/sandbox/logs.py`, `tests/commands/test_sandbox_logs.py`. Changes: `src/devops_cli/sandbox/logs.py`, `tests/commands/test_sandbox_logs.py`.

- [ ] 5.1 Write `test_detect_rust_panic_new_header_format` in `tests/commands/test_sandbox_logs.py` next to `test_detect_rust_panic` (`:169`). Use the capture from the issue: lines `["thread 'main' panicked at src/main.rs:2:5:", "stack backtrace:", "   0: rust_begin_unwind"]`, and a second capture with a source path that has a space: lines `["thread 'main' panicked at src/my file.rs:2:5:", "stack backtrace:"]`. Assert one incident for each with `panic_type == PanicType.RUST_PANIC`, `"src/main.rs:2:5" in incident.stacktrace[0]`, `"src/my file.rs:2:5" in incident.stacktrace[0]`, and the old quoted test still passes. Add `test_detect_rust_panic_old_header_keeps_message_and_location` with the lines `["thread 'main' panicked at 'assertion failed', src/lib.rs:10:5", "stack backtrace:"]`: assert one incident with `panic_type == PanicType.RUST_PANIC`, `incident.message == "assertion failed"`, and `"src/lib.rs:10:5" in incident.stacktrace[0]`, so a change of the group numbers cannot give an old quoted header the location as its message. The new-header cases fail on the base, where `src/main.rs:2:5:` matches no panic start, and the old-header case passes on the base and must still pass after the change.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_sandbox_logs.py -k rust_panic`
- [ ] 5.2 In `src/devops_cli/sandbox/logs.py:52-54`, set `_RE_RUST_START` to `r"^thread '.*' panicked at (?:'(?P<old_message>.*)', (?P<old_location>.*)|(?P<new_location>.+?:\d+:\d+):(?:\s*(?P<new_message>.*))?)$"`. In `_extract_rust_panic_message` (`:192-194`) return `(match["old_message"] or match["new_message"] or raw).strip()`. `_extract_rust_panic_message` is the only reader of a group of `_RE_RUST_START`, so no other call site is changed; read the groups by name because the pattern moves the old location to the second group. Update the docstring or comment that names the new and old header forms.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_sandbox_logs.py -k rust_panic`
  - Verification: `$ uv run mypy src/devops_cli/sandbox/logs.py`

## 6. Model parameter size reads NxM and m suffixes

Kind: behavior. Reads: `src/devops_cli/ai/spend/pricing.py`, `src/devops_cli/ai/capability.py`, `tests/ai/test_ai_capability.py`. Changes: `src/devops_cli/ai/spend/pricing.py`, `src/devops_cli/ai/capability.py`, `tests/ai/test_ai_capability.py`.

- [ ] 6.1 Update `test_evaluate_model_capability_local_and_cloud` in `tests/ai/test_ai_capability.py:62-88` so `evaluate_model_capability("qwen2.5-coder:1.5b")` expects `1.5` instead of `1`, and add `test_parameter_size_reads_mixture_and_millions`: assert `evaluate_model_capability("mixtral:8x22b") == 176.0`, `evaluate_model_capability("gemma3:270m") == 0.27`, and `evaluate_model_capability("completely-unknown-model") is None`. Do not import the private parser; the public `evaluate_model_capability` reaches it. The new assertions fail on the base (`22`, `None`, `1`).
  - Verification: `$ uv run pytest -n 4 tests/ai/test_ai_capability.py`
- [ ] 6.2 In `src/devops_cli/ai/spend/pricing.py:261-268`, change `_extract_param_size_b` to return `float | None` and use `re.search(r"(?:^|[-_:a-z])(?:(\d+)x)?(\d+(?:\.\d+)?)([bm])(?:\b|[-_:])", model.lower())`; when the factor group is present multiply it by the number; unit `b` gives the number in billions and unit `m` gives the number divided by `1000.0`; return `None` for no match. Update the docstring and the `evaluate_model_capability` return annotation in `src/devops_cli/ai/capability.py:83` to `float | None`.
  - Verification: `$ uv run pytest -n 4 tests/ai/test_ai_capability.py`
  - Verification: `$ uv run mypy src/devops_cli/ai/spend/pricing.py src/devops_cli/ai/capability.py`

## 7. Qwen3 embedding dimensions include the 4B and 8B sizes

Kind: behavior. Reads: `src/devops_cli/config/constants.py`, `src/devops_cli/ai/rag/embeddings.py`, `tests/ai/rag/test_embedding_dimension.py`. Changes: `src/devops_cli/config/constants.py`, `src/devops_cli/ai/rag/embeddings.py`, `tests/ai/rag/test_embedding_dimension.py`.

- [ ] 7.1 Add `test_qwen3_embedding_sizes_have_their_dimensions` in `tests/ai/rag/test_embedding_dimension.py` next to `test_qwen3_embedding_dimension_pinned` (`:93`): assert `CONST_KNOWN_EMBEDDING_DIMENSIONS["qwen3-embedding-0.6b"] == 1024`, `CONST_KNOWN_EMBEDDING_DIMENSIONS["qwen3-embedding-4b"] == 2560`, `CONST_KNOWN_EMBEDDING_DIMENSIONS["qwen3-embedding-8b"] == 4096`, and the bare `"qwen3-embedding"` key is still `1024`. Also assert that an `EmbeddingsEngine` built from `AIConfig(provider="ollama", ollama_urls=[], allow_private_network=True)` with `tasks.embedding.model` set to `qwen3-embedding:0.6b`, `qwen3-embedding:4b`, `qwen3-embedding:8b` and `Qwen3-Embedding-8B` gives `.dimension` 1024, 2560, 4096 and 4096. The new keys fail with `KeyError` on the base, and the engine assertions fail on the base, where `dimension` splits at `:` and gives 1024 for 4b and 8b.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_embedding_dimension.py`
- [ ] 7.2 In `src/devops_cli/config/constants.py:3299-3311`, add `"qwen3-embedding-0.6b": 1024`, `"qwen3-embedding-4b": 2560` and `"qwen3-embedding-8b": 4096`, keep `"qwen3-embedding": 1024` as the bare family default, and add a comment that the values are from the Qwen3-Embedding model cards (0.6B 1024, 4B 2560, 8B 4096). In `src/devops_cli/ai/rag/embeddings.py`, add `_known_embedding_dimension(model: str) -> int | None`: normalize to lower case and replace `:`, `_`, `/` with `-`, then return the value of the longest key of `CONST_KNOWN_EMBEDDING_DIMENSIONS` that is a substring of the normalized name. Use the helper in `EmbeddingsEngine.dimension` (`:808-826`) in place of splitting at `:` and checking the bare family key, and document the helper.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_embedding_dimension.py`
  - Verification: `$ uv run mypy src/devops_cli/ai/rag/embeddings.py src/devops_cli/config/constants.py`

## 8. Direct OpenAI-compatible embedding requests never substitute a model

Kind: behavior. Reads: `src/devops_cli/ai/rag/embeddings.py`, `src/devops_cli/lang/en/errors.py`, `tests/ai/rag/test_embedding_providers.py`, `tests/ai/rag/test_embedding_cache.py`, `tests/ai/rag/test_embedding_disk_cache.py`. Changes: `src/devops_cli/ai/rag/embeddings.py`, `src/devops_cli/lang/en/errors.py`, `tests/ai/rag/test_embedding_providers.py`, `tests/ai/rag/test_embedding_cache.py`, `tests/ai/rag/test_embedding_disk_cache.py`.

- [ ] 8.1 Write the failing tests in `tests/ai/rag/test_embedding_providers.py`: `test_a_direct_openai_request_sends_the_configured_model_with_a_known_dimension` is parametrized over `qwen3-embedding:0.6b` and `all-minilm`, builds `AIConfig(provider="openai", api_base_url="http://example.com:1234/v1", allow_private_network=True)` with `tasks.embedding.model` set to the case, calls `EmbeddingsEngine(ai_cfg, api_key="sk-test").embed_texts(["hello"])` with `capture_embedding_posts(web)`, and asserts the posted JSON model is the configured model and never `text-embedding-3-small`. Add `test_a_direct_openai_request_of_an_unknown_model_raises_naming_it`: model `unknown-openai-model`, `pytest.raises(ConfigurationError)` (import from `devops_cli.exceptions`) with the model in the message and no posted request. Update the direct-request expectation in `tests/ai/rag/test_embedding_cache.py:284-303` and `tests/ai/rag/test_embedding_disk_cache.py:225-242` from `text-embedding-3-small` to `qwen3-embedding:0.6b` and correct their docstrings. These tests fail on the base, which sends `text-embedding-3-small` for both models and does not raise for the unknown one.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_embedding_providers.py tests/ai/rag/test_embedding_cache.py tests/ai/rag/test_embedding_disk_cache.py`
- [ ] 8.2 In `src/devops_cli/ai/rag/embeddings.py:1262-1267`, make `_openai_request_model` return `model` for a gateway request; for a request with no gateway return `model` when `_known_embedding_dimension(model)` is not `None`, and otherwise raise `ConfigurationError(ERRORS.rag.embedding_unknown_model.format(model=model), key="ai.tasks.embedding.model")`; delete the `text-embedding-3-small` branch. Add `embedding_unknown_model` to `RAGErrorMessages` in `src/devops_cli/lang/en/errors.py:599-607` with the text "Embedding model {model} has no known vector dimension, so a direct OpenAI-compatible request cannot name it. Set ai.tasks.embedding.model or use the AI gateway." Update the method docstring.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_embedding_providers.py tests/ai/rag/test_embedding_cache.py tests/ai/rag/test_embedding_disk_cache.py`
  - Verification: `$ uv run mypy src/devops_cli/ai/rag/embeddings.py`
  - Verification: `$ uv run devops docs generate`
  - Verification: `$ uv run devops docs check`

## 9. Price override file keeps valid entries and warns for bad ones

Kind: behavior. Reads: `src/devops_cli/ai/spend/pricing.py`, `tests/ai/spend/test_pricing_registry_overrides.py`. Changes: `src/devops_cli/ai/spend/pricing.py`, `tests/ai/spend/test_pricing_registry_overrides.py`.

- [ ] 9.1 Write `test_a_bad_override_entry_keeps_the_valid_entries_and_warns` in `tests/ai/spend/test_pricing_registry_overrides.py`. Write `tmp_path / "ai" / "pricing_overrides.json"` by hand with one valid entry `good-model` (`prompt_usd_per_million` 1.0, `completion_usd_per_million` 2.0), one bad scalar entry `bad-model` with `prompt_usd_per_million` `"not-a-number"`, and one non-object entry `bad-shape` with a string value. Construct `PricingRegistry(data_dir=tmp_path, settings=_settings())` under `caplog.at_level(logging.WARNING)`; assert `registry.get_pricing("good-model", provider="openai").prompt_usd_per_million == 1.0`, `"bad-model"` and `"bad-shape"` are in `caplog.text`, and `list_all_pricing()` holds `good-model` and not the bad names. The test fails on the base, which resets `_overrides` to `{}` with no warning.
  - Verification: `$ uv run pytest -n 4 tests/ai/spend/test_pricing_registry_overrides.py -k bad_override`
- [ ] 9.2 In `src/devops_cli/ai/spend/pricing.py:735-746`, change `_load_persisted_overrides` to keep `self._overrides`: read and parse the JSON in a `try` that catches `(OSError, json.JSONDecodeError, UnicodeDecodeError)`, logs `logger.warning("Ignoring pricing overrides file %s: %s", self.overrides_path, exc)` and returns; if the parsed value is not a dict, log a warning naming the file and return. For each `name, value`, log a warning naming the entry and file and continue when `value` is not a dict; catch `ValueError` around `ModelPricing.model_validate(value)`, log a warning naming the entry and file with the cause, and continue; store each valid entry at `str(name).lower()`. Update the docstring.
  - Verification: `$ uv run pytest -n 4 tests/ai/spend/test_pricing_registry_overrides.py tests/ai/spend/test_ai_spend_pricing.py`
  - Verification: `$ uv run mypy src/devops_cli/ai/spend/pricing.py`

## Workflow follow-up

- Archive the change when every task is ticked: `uv run devops openspec archive 11315-correct-parsers-that-return-a-wrong`.
- Pending an agent: run `uv run pytest -n 4 tests/prometheus/test_prometheus_client.py tests/prometheus/test_promql_analysis.py tests/review/test_review_diff.py tests/core/test_gitignore_evaluation.py tests/commands/test_sandbox_logs.py tests/ai/test_ai_capability.py tests/ai/rag/test_embedding_dimension.py tests/ai/rag/test_embedding_providers.py tests/ai/rag/test_embedding_cache.py tests/ai/rag/test_embedding_disk_cache.py tests/ai/spend/test_pricing_registry_overrides.py` on `origin/main` after the merge and post one comment on the item with the result of each file and the count of passed tests.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
