# Proposal

## Why

Ten small parsers and lookup tables in devops-cli return a wrong value with no error, or drop good input because of one bad line. A wrong duration, a refused valid PromQL query, a cut diff path, a wrong model size or embedding dimension, and a silently dropped price file make commands and reviews report results that the input does not support (#11315). Each function must return the correct value, or raise or log a named error.

## What Changes

- `parse_duration` (`src/devops_cli/prometheus/client.py`) reads the Prometheus duration grammar: whole numbers with the units `y`, `w`, `d`, `h`, `m`, `s` and `ms`, in this order and each at most one time, plus a plain number of seconds. `1h30m`, `500ms` and `1w` give 5400.0, 0.5 and 604800.0 seconds. **BREAKING**: text that the grammar does not accept, such as `1M`, `1.5h`, `1m1h` or an empty text, raises `ValidationError` naming the input instead of returning 0.0. Callers that accepted an invalid duration as 0 handle the error: the Grafana linter returns 0 for an invalid `timeFrom` and treats an invalid panel window as shorter than one hour.
- `validate_promql` (`src/devops_cli/prometheus/promql.py`) ignores a `#` comment to the end of the line when it checks strings, bracket balance and duration literals. `up # it's fine` and `up # (todo` are valid.
- `diff_file_names` and `extract_file_diff_hunks` (`src/devops_cli/review/diff.py`) take each file name from the `+++ b/` line of its file block, and parse the `diff --git` header without splitting at spaces for a block that has no `+++ b/` line. A path with a space, such as `docs/my guide.md`, stays whole.
- `_extract_param_size_b` (`src/devops_cli/ai/spend/pricing.py`) returns a float count in billions: it multiplies the two factors of an `NxM` name (`mixtral:8x22b` gives 176.0) and reads an `m` suffix as one thousandth of a billion (`gemma3:270m` gives 0.27). A name with no size gives `None`.
- `_compile` (`src/devops_cli/core/gitignore.py`) compiles each line of an ignore file on its own with `pathspec`. A bad line such as `!` is skipped, and the valid lines still apply.
- `_RE_RUST_START` (`src/devops_cli/sandbox/logs.py`) matches the panic header that Rust 1.73 and later print, `thread 'main' panicked at src/main.rs:2:5:`, and keeps the older quoted form.
- `CONST_KNOWN_EMBEDDING_DIMENSIONS` and the dimension lookup in `src/devops_cli/ai/rag/embeddings.py` give the Qwen3-Embedding sizes: 1024 for `0.6B`, 2560 for `4B` and 4096 for `8B`.
- `_openai_request_model` (`src/devops_cli/ai/rag/embeddings.py`) returns the configured model name for a direct OpenAI-compatible request with no gateway when the model has a known embedding dimension, and raises `ConfigurationError` naming the model otherwise. **BREAKING**: it never substitutes `text-embedding-3-small`.
- `_load_persisted_overrides` (`src/devops_cli/ai/spend/pricing.py`) keeps each valid price override and logs a warning that names each bad entry, instead of dropping every override with no message.
- The change alters parser results and error messages that a consumer observes, so it carries spec deltas for the capabilities below. The change fits one pull request.

## Capabilities

### New Capabilities

- `prometheus-input-parsing`: the Prometheus duration grammar and PromQL comment handling used by the client checks before a request.
- `review-diff-paths`: the file names that review diff parsing gives to each file and its hunks.
- `ai-model-metadata`: the parameter size, embedding dimensions and direct-request model name read from an AI model name.
- `sandbox-panic-detection`: the panic headers that the sandbox log detector recognises.

### Modified Capabilities

- `monitoring-api-commands`: the Prometheus range time-option requirement no longer says that `parse_duration` stays unchanged.
- `core-gitignore-performance`: an ignore file with one invalid line keeps the valid lines.
- `ai-spend-pricing`: the price override file keeps the valid entries and warns for each bad entry.
- `embedding-disk-cache`: a direct OpenAI request now names the configured model, so the scenario of the direct request and the gateway changes. The provider in the key still makes the second run a miss.

## Impact

- `src/devops_cli/prometheus/client.py` (`_DURATION_UNITS`, `parse_duration`).
- `src/devops_cli/prometheus/promql.py` (`_strip_strings`, `validate_promql`).
- `src/devops_cli/grafana/linter.py` (`_github_time_from_seconds`) and `src/devops_cli/grafana/pipeline_dashboard.py` (`_window_at_least_one_hour`), which call `parse_duration` on text that can be invalid.
- `src/devops_cli/review/diff.py` (`_parse_diff_header_filename`, `_process_diff_segment_lines`, `diff_file_names`, `extract_file_diff_hunks`).
- `src/devops_cli/ai/spend/pricing.py` (`_extract_param_size_b`, `_load_persisted_overrides`) and `src/devops_cli/ai/capability.py` (`evaluate_model_capability` return type).
- `src/devops_cli/core/gitignore.py` (`_compile`).
- `src/devops_cli/sandbox/logs.py` (`_RE_RUST_START`, `_extract_rust_panic_message`).
- `src/devops_cli/config/constants.py` (`CONST_KNOWN_EMBEDDING_DIMENSIONS`) and `src/devops_cli/ai/rag/embeddings.py` (dimension lookup, `_openai_request_model`).
- `src/devops_cli/lang/en/errors.py` (`PrometheusErrorMessages.invalid_duration`, `RAGErrorMessages.embedding_unknown_model`), with `uv run devops docs generate` run for the message change.
- Tests: `tests/prometheus/test_prometheus_client.py`, `tests/prometheus/test_promql_analysis.py`, `tests/review/test_review_diff.py`, `tests/core/test_gitignore_evaluation.py`, `tests/commands/test_sandbox_logs.py`, `tests/ai/test_ai_capability.py`, `tests/ai/rag/test_embedding_dimension.py`, `tests/ai/rag/test_embedding_providers.py`, `tests/ai/rag/test_embedding_cache.py`, `tests/ai/rag/test_embedding_disk_cache.py`, `tests/ai/spend/test_pricing_registry_overrides.py`.
- No new dependency. `pathspec` is already a dependency (`pyproject.toml:31`).

## Feasibility

**Premise verdict:** holds

The tree at the branch point (`e5c0c2ad4`) holds all ten defects. A probe with `uv run python` in this checkout printed the wrong value for every row:

- `parse_duration("1h30m")`, `parse_duration("500ms")` and `parse_duration("1w")` printed `0.0`; `parse_duration("1M")` printed `60.0`. The cause is `src/devops_cli/prometheus/client.py:37` (`_DURATION_UNITS` has only `s`, `m`, `h`, `d`) and `:79-84` (the unreadable branch returns 0.0).
- `validate_promql("up # it's fine")` printed `False` with `Unterminated string literal opened with "'"`, and `validate_promql("up # (todo")` printed `False` with `Unclosed '(' at position 5`. `_strip_strings` (`src/devops_cli/prometheus/promql.py:96-108`) has no `#` comment handling, while `_TOKEN_REGEX` already names a comment token (`promql.py:51`).
- `diff_file_names` on a block with `diff --git a/docs/my guide.md b/docs/my guide.md` and `+++ b/docs/my guide.md` printed `['guide.md']`, and `extract_file_diff_hunks` printed `{'guide.md': [(1, 1)]}`. `src/devops_cli/review/diff.py:91-95` splits the header at spaces, and `:131-145` reads only that header.
- `_extract_param_size_b("mixtral:8x22b")` printed `22` and `_extract_param_size_b("gemma3:270m")` printed `None`. The regex at `src/devops_cli/ai/spend/pricing.py:262-267` reads only a `b` suffix and ignores the `8x` factor and `m`.
- `_compile(["*.log", "!"])` printed `None`, so `a.log` did not match. `src/devops_cli/core/gitignore.py:60-66` compiles the whole list in one try block and returns `None` on the first bad pattern; `pathspec.PathSpec.from_lines("gitignore", ["!"])` raises `pathspec.patterns.gitignore.base.GitIgnorePatternError`.
- `_RE_RUST_START.search("thread 'main' panicked at src/main.rs:2:5:")` had no match, while the old quoted line matched `('boom', None, 'src/main.rs:2:5')`. The pattern at `src/devops_cli/sandbox/logs.py:52-54` requires a quoted message.
- `CONST_KNOWN_EMBEDDING_DIMENSIONS.get("qwen3-embedding")` printed `1024` (`src/devops_cli/config/constants.py:3309`), and the lookup at `src/devops_cli/ai/rag/embeddings.py:820-823` strips the size suffix, so the 4B and 8B models cannot differ. The Qwen3-Embedding model card fetched on 2026-12-24 (https://huggingface.co/Qwen/Qwen3-Embedding-4B/raw/main/README.md) gives 1024 for 0.6B, 2560 for 4B and 4096 for 8B.
- `_openai_request_model` at `src/devops_cli/ai/rag/embeddings.py:1262-1267` returns `text-embedding-3-small` for `all-minilm` and `qwen3-embedding:0.6b` when no gateway is set.
- `_load_persisted_overrides` at `src/devops_cli/ai/spend/pricing.py:735-746` catches every exception and sets `self._overrides = {}` with no log record, so one bad entry discards all valid entries.

## Existing Tool Considered

The alternatives check of the item records `in-use` for `pathspec` (https://deps.dev/pypi/pathspec, MPL-2.0, maintained). `pathspec` is already a dependency at `pyproject.toml:31` and `src/devops_cli/core/gitignore.py:52-66` already calls `PathSpec.from_lines`, so the gitignore fix keeps that library and changes only how it compiles each line. The MPL-2.0 license note: `pathspec` is an existing separate dependency, not vendored or modified, so the license adds no obligation to this repository's code.

No open maintained tool covers the other nine rows: the alternatives check found no Prometheus duration parser, no PromQL validator and no model-name size or embedding-dimension handler. The change corrects the existing functions in place. Written cost: about 4,000 tokens to write, keep and fix until a tool matches, and under 1 hour of elapsed time. Internal code deleted: the single-unit `_DURATION_UNITS` parser and its 0.0 fallback in `parse_duration` (`src/devops_cli/prometheus/client.py:37,77-86`), the duplicate `w` branch in `_github_time_from_seconds` (`src/devops_cli/grafana/linter.py:367-369`), the space-splitting header parse in `src/devops_cli/review/diff.py:92-95`, the `b`-only regex in `_extract_param_size_b` (`pricing.py:263-267`), the all-or-nothing try block in `_compile` (`gitignore.py:60-66`), the quoted-only `_RE_RUST_START` (`logs.py:52-54`), the `text-embedding-3-small` fallback in `_openai_request_model` (`embeddings.py:1265-1266`), and the silent `self._overrides = {}` reset in `_load_persisted_overrides` (`pricing.py:745-746`).
