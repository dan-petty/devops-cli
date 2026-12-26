# Proposal

## Why

Ten small parsers and lookup tables in devops-cli return a wrong value with no error, or drop good input because of one bad line. A wrong duration, a refused valid PromQL query, a cut diff path, a wrong model size or embedding dimension, and a silently dropped price file make commands and reviews report results that the input does not support (#11315). Each function must return the correct value, or raise or log a named error.

## What Changes

- `parse_duration` (`src/devops_cli/prometheus/client.py`) reads the Prometheus duration grammar: whole numbers with the units `y`, `w`, `d`, `h`, `m`, `s` and `ms`, in this order and each at most one time, or a plain number of seconds. `1h30m`, `500ms` and `1w` give 5400.0, 0.5 and 604800.0 seconds. The Grafana linter gives 0 for an invalid `timeFrom`, and an invalid panel window is shorter than one hour.
- **BREAKING**: a text that the grammar does not accept, such as `1M`, `2H`, `7D`, `1.5h`, `1m1h` or an empty text, raises `ValidationError` with the text in the message. Before, `1M` was one minute, `2H` was two hours, `7D` was seven days, and other text was 0.0. The options `--start` and `--end` of `devops prometheus` refuse an uppercase unit too, with exit code 2.
- `validate_promql` (`src/devops_cli/prometheus/promql.py`) ignores a `#` comment to the end of its line when it checks strings, brackets and durations. `up # it's fine`, `up # (todo` and a comment in a range selector are valid.
- `diff_file_names` and `extract_file_diff_hunks` (`src/devops_cli/review/diff.py`) take each path from the `+++ b/` line of its file block. A block with no such line takes the path of its `diff --git a/<old> b/<new>` header. A path with a space, such as `docs/my guide.md`, stays whole. A header in another form (a quoted path, `diff.noprefix`, `diff.mnemonicPrefix`) keeps the name of today.
- `_extract_param_size_b` (`src/devops_cli/ai/spend/pricing.py`) returns a float count in billions. `mixtral:8x22b` gives 176.0, `gemma3:270m` gives 0.27 and a name with no size gives `None`.
- `_compile` (`src/devops_cli/core/gitignore.py`) checks each line of an ignore file with `pathspec`, drops a bad line such as `!` or `[z-a]`, and compiles the valid lines.
- `_RE_RUST_START` (`src/devops_cli/sandbox/logs.py`) matches the panic header of Rust 1.73 and later, `thread 'main' panicked at src/main.rs:2:5:`, also with the thread id that Rust 1.91 adds, `thread 'main' (12345) panicked at src/main.rs:2:5:`. The two older forms, with a quoted and with an unquoted message, stay matched.
- `CONST_KNOWN_EMBEDDING_DIMENSIONS` and the dimension lookup in `src/devops_cli/ai/rag/embeddings.py` give the Qwen3-Embedding sizes: 1024 for `0.6B`, 2560 for `4B` and 4096 for `8B`.
- An OpenAI-compatible embedding request (`src/devops_cli/ai/rag/embeddings.py`) always names the configured model. **BREAKING**: a direct request never names `text-embedding-3-small` in place of `all-minilm` or `qwen3-embedding:0.6b`. A user with the provider `openai` or `copilot`, no gateway and the default embedding model must set `ai.tasks.embedding.model`, for example to `text-embedding-3-small`. Without it, the endpoint refuses the model and the error names the model.
- `_load_persisted_overrides` (`src/devops_cli/ai/spend/pricing.py`) keeps each valid price override and logs a warning for each bad entry. Today one bad entry drops each override with no message.
- The change alters results and errors that a user sees, so it has spec deltas for the capabilities below. It fits one pull request.

## Capabilities

### New Capabilities

- `prometheus-input-parsing`: the Prometheus duration grammar and PromQL comment handling used by the client checks before a request.
- `review-diff-paths`: the file names that review diff parsing gives to each file and its hunks.
- `ai-model-metadata`: the parameter size and the embedding dimension that an AI model name gives, and the model name of an embedding request.
- `sandbox-panic-detection`: the panic headers that the sandbox log detector recognises.

### Modified Capabilities

- `monitoring-api-commands`: the Prometheus time options refuse an uppercase unit, and the scenario no longer says that `parse_duration` stays unchanged.
- `core-gitignore-performance`: an ignore file with one invalid line keeps the valid lines.
- `ai-spend-pricing`: the price override file keeps the valid entries and warns for each bad entry.
- `embedding-disk-cache`: a direct OpenAI request now names the configured model, so the scenario of the direct request and the gateway changes. The provider in the key still makes the second run a miss.

## Impact

- `src/devops_cli/prometheus/client.py` (`_DURATION_UNITS`, `_RELATIVE_DURATION_RE`, `parse_duration`).
- `src/devops_cli/prometheus/promql.py` (`_strip_strings`, `_check_durations`, `validate_promql`).
- `src/devops_cli/grafana/linter.py` (`_github_time_from_seconds`) and `src/devops_cli/grafana/pipeline_dashboard.py` (`_window_at_least_one_hour`), which call `parse_duration` on text that can be invalid.
- `src/devops_cli/review/diff.py` (`_parse_diff_header_filename`, `_process_diff_segment_lines`, `diff_file_names`, `extract_file_diff_hunks`).
- `src/devops_cli/ai/spend/pricing.py` (`_extract_param_size_b`, `_load_persisted_overrides`), `src/devops_cli/ai/capability.py` (`evaluate_model_capability`, `validate_failover_capability`) and `src/devops_cli/exceptions/ai.py` (`CapabilityDegradationError`).
- `src/devops_cli/core/gitignore.py` (`_compile`).
- `src/devops_cli/sandbox/logs.py` (`_RE_RUST_START`, `_extract_rust_panic_message`).
- `src/devops_cli/config/constants.py` (`CONST_KNOWN_EMBEDDING_DIMENSIONS`) and `src/devops_cli/ai/rag/embeddings.py` (dimension lookup, `_embed_openai`, `_disk_cache_model`).
- `src/devops_cli/lang/en/errors.py` (`PrometheusErrorMessages.invalid_duration`). No generated document changes.
- Tests: `tests/prometheus/test_prometheus_client.py`, `tests/commands/test_prometheus.py`, `tests/grafana/test_grafana_dashboards.py`, `tests/prometheus/test_promql_analysis.py`, `tests/review/test_review_diff.py`, `tests/core/test_gitignore_evaluation.py`, `tests/commands/test_sandbox_logs.py`, `tests/ai/test_ai_capability.py`, `tests/ai/rag/test_embedding_dimension.py`, `tests/ai/rag/test_embedding_providers.py`, `tests/ai/rag/test_embedding_cache.py`, `tests/ai/rag/test_embedding_disk_cache.py`, `tests/ai/spend/test_pricing_registry_overrides.py`.
- No new dependency. `pathspec` is already a dependency (`pyproject.toml:31`).

## Feasibility

**Premise verdict:** holds

The tree at the branch point (`e5c0c2ad4`) holds all ten defects. A probe with `uv run python` in this checkout printed the wrong value for every row:

- `parse_duration("1h30m")`, `parse_duration("500ms")` and `parse_duration("1w")` printed `0.0`; `parse_duration("1M")` printed `60.0`. The cause is `src/devops_cli/prometheus/client.py:37` (`_DURATION_UNITS` has only `s`, `m`, `h`, `d`) and `:79-84` (the unreadable branch returns 0.0).
- `validate_promql("up # it's fine")` printed `False` with `Unterminated string literal opened with "'"`, and `validate_promql("up # (todo")` printed `False` with `Unclosed '(' at position 5`. `_strip_strings` (`src/devops_cli/prometheus/promql.py:96-108`) has no `#` comment handling, while `_TOKEN_REGEX` already names a comment token (`promql.py:51`).
- `diff_file_names` on a block with `diff --git a/docs/my guide.md b/docs/my guide.md` and `+++ b/docs/my guide.md` printed `['guide.md']`, and `extract_file_diff_hunks` printed `{'guide.md': [(1, 1)]}`. `src/devops_cli/review/diff.py:91-95` splits the header at spaces, and `:131-145` reads only that header.
- `_extract_param_size_b("mixtral:8x22b")` printed `22` and `_extract_param_size_b("gemma3:270m")` printed `None`. The regex at `src/devops_cli/ai/spend/pricing.py:262-267` reads only a `b` suffix and ignores the `8x` factor and `m`.
- `_compile(["*.log", "!"])` printed `None`, so `a.log` did not match. `src/devops_cli/core/gitignore.py:60-66` compiles the whole list in one try block and returns `None` on the first bad pattern; `pathspec.PathSpec.from_lines("gitignore", ["!"])` raises `pathspec.patterns.gitignore.base.GitIgnorePatternError`.
- `_RE_RUST_START.search("thread 'main' panicked at src/main.rs:2:5:")` had no match, while the old quoted line matched `('boom', None, 'src/main.rs:2:5')`. The pattern at `src/devops_cli/sandbox/logs.py:52-54` needs a message and a comma before the location.
- `CONST_KNOWN_EMBEDDING_DIMENSIONS.get("qwen3-embedding")` printed `1024` (`src/devops_cli/config/constants.py:3309`), and the lookup at `src/devops_cli/ai/rag/embeddings.py:820-823` strips the size suffix, so the 4B and 8B models cannot differ. The Qwen3-Embedding model card fetched on 2026-12-24 (https://huggingface.co/Qwen/Qwen3-Embedding-4B/raw/main/README.md) gives 1024 for 0.6B, 2560 for 4B and 4096 for 8B.
- `_openai_request_model` at `src/devops_cli/ai/rag/embeddings.py:1262-1267` returns `text-embedding-3-small` for `all-minilm` and `qwen3-embedding:0.6b` when no gateway is set.
- `_load_persisted_overrides` at `src/devops_cli/ai/spend/pricing.py:735-746` catches every exception and sets `self._overrides = {}` with no log record, so one bad entry discards all valid entries.

## Existing Tool Considered

The alternatives check of the item records `in-use` for `pathspec` (https://deps.dev/pypi/pathspec, MPL-2.0, maintained). `pathspec` is already a dependency at `pyproject.toml:31` and `src/devops_cli/core/gitignore.py:52-66` already calls `PathSpec.from_lines`, so the gitignore fix keeps that library and changes only how it compiles each line. The MPL-2.0 license note: `pathspec` is an existing separate dependency, not vendored or modified, so the license adds no obligation to this repository's code.

No open maintained tool covers the other nine rows: the alternatives check found no Prometheus duration parser, no PromQL validator and no model-name size or embedding-dimension handler. The change corrects the existing functions in place. Written cost: about 180 added and 120 deleted lines of source and 250 added lines of tests, about 12,000 tokens to write, keep and fix until a tool matches, and under 1 hour of elapsed time.

Internal code deleted:

- `parse_duration` in `client.py`: the parser of one unit and its 0.0 fallback.
- `_github_time_from_seconds` in `linter.py`: the second `w` parser and the check for an empty text.
- `diff.py`: `_process_diff_segment_lines` and the second header parser in `diff_file_names`.
- `embeddings.py`: `_openai_request_model`, `_resolve_openai_endpoint_and_model` and the lookup of the family name in `dimension`.
- `pricing.py`: the reset `self._overrides = {}` in `_load_persisted_overrides`.
