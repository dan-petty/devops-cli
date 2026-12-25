# Design

## Context

See proposal.md for the motivation and the ten wrong values. The affected functions are small and local: a duration parser and a PromQL validator in `devops_cli.prometheus`, diff name and hunk extraction in `devops_cli.review.diff`, one price and size parser in `devops_cli.ai.spend.pricing`, the ignore compiler in `devops_cli.core.gitignore`, the Rust panic pattern in `devops_cli.sandbox.logs`, the embedding dimension table and request model in `devops_cli.ai.rag.embeddings` with `devops_cli.config.constants`, and the persisted price override loader in `pricing.py`.

## Goals / Non-Goals

**Goals:**

- Each of the ten functions returns the correct value for the input of the issue table, or raises or logs an error that names the input or entry.
- Tests use the public interface of each module, so a test never imports a private name (`docs/TESTING.md`).
- Existing valid behavior stays: `parse_time_option` with a lowercase unit, `duration_seconds`, `validate_promql` selector analysis, gitignore verdicts, old Rust panic lines, old `diff --git` blocks and gateway embedding requests.

**Non-Goals:**

- No new dependency, no new command and no new option.
- No change to `parse_time_option`'s own code or to the gateway request model rule. An uppercase unit is an error there too, because `parse_duration` reads the text.
- No change to the Qdrant search model check or the other model metadata in `CONST_KNOWN_EMBEDDING_DIMENSIONS`.
- No change to the panic frame-continuation pattern; this change handles the panic header only.

## Decisions

### 1. Prometheus duration grammar

`parse_duration` uses the Prometheus duration units `ms`, `s`, `m`, `h`, `d`, `w` and `y`, case-sensitive, in `_DURATION_UNITS = {"ms": 0.001, "s": 1.0, "m": 60.0, "h": 3600.0, "d": 86400.0, "w": 604800.0, "y": 31536000.0}`. The grammar of Prometheus (`ParseDuration` of `prometheus/common`, `model/time.go`) takes whole numbers only, takes each unit at most one time, and takes the units only in the order `y`, `w`, `d`, `h`, `m`, `s`, `ms`. One regex holds these rules: `(?:(?P<y>\d+)y)?(?:(?P<w>\d+)w)?(?:(?P<d>\d+)d)?(?:(?P<h>\d+)h)?(?:(?P<m>\d+)m)?(?:(?P<s>\d+)s)?(?:(?P<ms>\d+)ms)?`, read with `fullmatch` on a text that is not empty. The text must match it (for example `1h30m`, `500ms`, `1w`) or be a plain decimal number of seconds (for example `90`). The value is the sum of `int(number) * _DURATION_UNITS[unit]` of the groups that matched. Any other text, including the empty text, `1M`, the decimal component `1.5h` and the wrong unit order `1m1h`, raises `ValidationError(ERRORS.prometheus.invalid_duration.format(value=text))`, which is a `ValueError` and names the input. The existing `DurationTooLongError` stays for a readable duration above `MAX_DURATION_SECONDS` (365 days). The docstring states the grammar and the error.

The callers that formerly relied on the 0.0 return handle the new error explicitly:

- `src/devops_cli/grafana/linter.py:361-373` (`_github_time_from_seconds`) catches `ValidationError` and returns 0.0 (invalid input), catches `DurationTooLongError` and returns `_MAX_GITHUB_WORKFLOW_RUNS_WINDOW_SECONDS + 1.0`, and deletes its duplicate `w` branch because `parse_duration` now reads `1w`.
- `src/devops_cli/grafana/pipeline_dashboard.py:102-110` (`_window_at_least_one_hour`) catches `ValidationError` and returns `False`, so an invalid window is reported as shorter than one hour instead of raising through the linter.
- `src/devops_cli/prometheus/dashboard_queries.py:34-38` lets the `ValidationError` from `parse_duration` propagate; its caller already maps a bad duration to `ValidationError`.
- `parse_time_option` keeps its existing regex guard (`src/devops_cli/prometheus/client.py:39,107-110`). The guard ignores the case, so a text such as `1M` or `2H` goes to `parse_duration`, which now raises `ValidationError` naming the text. Before, `--start 1M` gave one minute and `--start 2H` gave two hours.

Add `PrometheusErrorMessages.invalid_duration` beside `invalid_time_option` in `src/devops_cli/lang/en/errors.py:546-553`, in ASD-STE100: "Invalid Prometheus duration '{value}'. Use whole numbers with the units y, w, d, h, m, s and ms in this order, such as 1h30m, or a number of seconds."

### 2. PromQL comments

`_strip_strings` (`src/devops_cli/prometheus/promql.py:79-110`) already masks string literals and keeps the string length. Extend the same loop: when no quote is open and the character is `#`, append a space for every character from the `#` to the end of that line (not including the newline), preserving positions and newlines. A `#` inside an open string stays masked as string content, so `up{msg="# x"}` still works. `_TOKEN_REGEX` (`promql.py:41-54`) already has a `comment` group and `_tokens` drops comment tokens, so the selector scan needs no change. Verify with `up # it's fine` and `up # (todo` returning `valid=True`.

### 3. Diff file names and hunks

Give `src/devops_cli/review/diff.py` two small helpers:

- `_DIFF_GIT_HEADER = re.compile(r"^diff --git a/(?P<old>.+) b/(?P<new>.+)$")`. `_parse_diff_header_filename` returns `match["new"]` for a `diff --git` line instead of `line.split()[3]`, and keeps the `### File: ` parse unchanged.
- `_target_from_plus_line(line)` returns `line[6:].strip()` when the line starts with `+++ b/`, and `None` otherwise, so `+++ /dev/null` returns `None` and does not replace the header target.

`diff_file_names` walks the segment, tracks the target of the current `diff --git` header, replaces it when a `+++ b/` line appears in the same block, flush-appends the pending target when the next block starts or the segment ends, and appends `### File: ` names as before; `dict.fromkeys` keeps the first occurrence. `extract_file_diff_hunks` does the same block move for its key: on `diff --git` it sets the header target and `setdefault`s the key; on `+++ b/` it moves the (still empty) hunk list from the header key to the target key; hunks after the header lines append to the final target key. For a deleted file (`+++ /dev/null`) the header key stays. `_resolve_diff_path` (`diff.py:147-155`) uses the same helpers so `extract_added_diff_lines` also keeps a spaced path.

### 4. Model parameter size

`_extract_param_size_b` (`src/devops_cli/ai/spend/pricing.py:261-268`) returns `float | None` and uses `re.search(r"(?:^|[-_:a-z])(?:(\d+)x)?(\d+(?:\.\d+)?)([bm])(?:\b|[-_:])", model.lower())`. When the match has a factor, multiply the factor by the number; unit `b` gives that many billions and unit `m` divides by 1000.0. Thus `mixtral:8x22b` gives 176.0, `gemma3:270m` gives 0.27, `qwen2.5-coder:1.5b` gives 1.5 and a name with no size gives `None`. Update the docstring and `evaluate_model_capability`'s return annotation in `src/devops_cli/ai/capability.py:83` to `float | None`; the tier comparisons keep the same result, and the existing `1.5b` expectation in `tests/ai/test_ai_capability.py:65-88` becomes 1.5. Tests reach the parser through `evaluate_model_capability` because the parser is private.

### 5. Gitignore per-line compilation

`_compile` (`src/devops_cli/core/gitignore.py:53-66`) returns `None` only when there are no patterns. It imports `pathspec` and `GitIgnorePatternError` from `pathspec.patterns.gitignore` inside the function, then for each pattern line calls `pathspec.PathSpec.from_lines(CONST_GITIGNORE_PATTERN_STYLE, [line])` in a per-line `try`. A `GitIgnorePatternError` logs `logger.debug("Skipping invalid ignore pattern %r: %s", line, exc)` and continues; otherwise the line's spec is added with `result = line_spec if result is None else result + line_spec` (`PathSpec.__add__` concatenates patterns). `pathspec` is already a dependency and its `from_lines` is the existing parser (`src/devops_cli/core/gitignore.py:58-61`).

### 6. Rust panic header

`_RE_RUST_START` (`src/devops_cli/sandbox/logs.py:52-54`) becomes:

`^thread '.*' panicked at (?:'(?P<old_message>.*)', (?P<old_location>.*)|(?P<new_location>.+?:\d+:\d+):(?:\s*(?P<new_message>.*))?)$`

Each group has a name. The alternation moves the old location from group 3 of the pattern today to the second group, so a positional read of it gives another text. The names keep the old message, the old location, the new location and the message of the new header line readable, and no reader of the match depends on a group number.

`_extract_rust_panic_message` (`logs.py:192-194`) is the only reader of a group of `_RE_RUST_START`. It returns `(match["old_message"] or match["new_message"] or raw).strip()`. An old quoted header keeps its message, and its location stays in `incident.stacktrace[0]`, which holds the header line. A new header keeps the header line as its message. The `new_location` pattern uses `.+?` and not `[^\s]+`, so a source path with a space such as `src/my file.rs:2:5` matches. The new form is the header that Rust 1.73 and later print (`thread 'main' panicked at src/main.rs:2:5:`); the old quoted form stays matched.

Sample source: https://github.com/rust-lang/rust/blob/1.73.0/library/std/src/panicking.rs is the Rust 1.73 panic header source, and the issue capture is `thread 'main' panicked at src/main.rs:2:5:` with the panic message on the next line. The first test of the Rust group uses that capture and a capture with a source path that has a space. A second test proves that an old quoted header keeps its message and its location, and the existing old-form test stays.

### 7. Embedding dimensions and request model

In `src/devops_cli/config/constants.py:3299-3311`, add `"qwen3-embedding-0.6b": 1024`, `"qwen3-embedding-4b": 2560` and `"qwen3-embedding-8b": 4096`, keep `"qwen3-embedding": 1024` as the bare family default, and add a comment that the values are from the Qwen3-Embedding model cards (0.6B 1024, 4B 2560, 8B 4096).

Add a private helper `_known_embedding_dimension(model: str) -> int | None` in `src/devops_cli/ai/rag/embeddings.py`: normalize with `model.strip().lower().replace(":", "-").replace("_", "-").replace("/", "-")`, then return the value of the longest key of `CONST_KNOWN_EMBEDDING_DIMENSIONS` that is a substring of the normalized model. `EmbeddingsEngine.dimension` (`embeddings.py:808-826`) calls this helper on `self.model` before falling back to `DEFAULT_DRY_RUN_EMBEDDING_DIMENSION`, instead of splitting at `:` and checking the bare family name. This makes `qwen3-embedding:4b` and `Qwen3-Embedding-8B` resolve to 2560 and 4096, while `qwen3-embedding:0.6b` stays 1024 and other model names keep their current lookups.

`_openai_request_model` (`embeddings.py:1262-1267`) keeps the configured model for a gateway. For a request with no gateway it returns `model` when `_known_embedding_dimension(model)` is not `None`; otherwise it raises `ConfigurationError(ERRORS.rag.embedding_unknown_model.format(model=model), key="ai.tasks.embedding.model")`. Delete the `text-embedding-3-small` branch. Add `RAGErrorMessages.embedding_unknown_model` in `src/devops_cli/lang/en/errors.py:599-607` in ASD-STE100: "Embedding model {model} has no known vector dimension, so a direct OpenAI-compatible request cannot name it. Set ai.tasks.embedding.model or use the AI gateway." Update the two direct-request cache tests (`tests/ai/rag/test_embedding_cache.py:284-303` and `tests/ai/rag/test_embedding_disk_cache.py:225-242`) to expect `qwen3-embedding:0.6b` instead of `text-embedding-3-small`; the provider in the cache key (`openai` and `gateway`, `_disk_cache_model`, `embeddings.py:1103-1114`) still makes the vector a miss. The docstrings of `_disk_cache_model` and `_valkey_key` give the other request name as the reason of the miss, so they change to the provider. The living requirement "The disk cache key holds the provider, the model and the text" of `embedding-disk-cache` has a scenario whose direct request names `text-embedding-3-small`; the delta changes that scenario.

### 8. Persisted price overrides

`_load_persisted_overrides` (`src/devops_cli/ai/spend/pricing.py:735-746`) keeps `self._overrides` intact on a fault. Read and parse the JSON in a `try` that catches `(OSError, json.JSONDecodeError, UnicodeDecodeError)`, logs `logger.warning("Ignoring pricing overrides file %s: %s", self.overrides_path, exc)` and returns. If the JSON is not an object, log a warning naming the file and return. For each `name, value` in the object: a value that is not an object logs `logger.warning("Ignoring pricing override %r in %s: value is not an object", name, self.overrides_path)`; a value that fails `ModelPricing.model_validate` (its `ValidationError` subclasses `ValueError`, while the module's `ValidationError` import is the devops-cli class) is caught as `ValueError`, logs `logger.warning("Ignoring pricing override %r in %s: %s", name, self.overrides_path, exc)`, and continues; a valid entry is stored as `self._overrides[str(name).lower()] = pricing`. The warning names the entry and the file, and valid entries stay. Tests use `PricingRegistry` and `get_pricing`, not the private loader.

## Risks / Trade-offs

- `parse_duration` now raises for invalid text that silently became 0.0; the Grafana call sites that intentionally want 0 or "too long" catch the error and keep their current validation messages.
- A direct OpenAI-compatible request with an unknown model now fails before HTTP with `ConfigurationError`; callers must use a known model or the gateway. The gateway path is unchanged.
- A broad `ValueError` catch around `ModelPricing.model_validate` handles pydantic's validation error without adding a second pydantic import name; the tests cover an invalid numeric field and a non-object entry.
- The new Qwen3 keys keep the bare `qwen3-embedding` default at 1024, so existing configurations that name only the family still work as before.
- The diff header regex is a fallback for blocks with no `+++ b/` line; the target line is authoritative when present.

## Rejected alternatives

- **Extend the single-unit parser only with `ms` and `w`.** Rejected because it still returns 0.0 for `1h30m` (`src/devops_cli/prometheus/client.py:37,79-84`; the probe printed `0.0` for `1h30m`), and it keeps `1M` at 60.0. The Prometheus grammar is about ten lines in `parse_duration`.
- **Keep the `diff --git` space split and parse only the header.** Rejected because the probe on the issue block printed `['guide.md']` and `src/devops_cli/review/diff.py:91-95` splits at the space; the `+++ b/` line holds the whole target and is the diff parser's target statement.
- **Return `None` for an `NxM` model name.** Rejected because the probe printed `22` for `mixtral:8x22b` (`src/devops_cli/ai/spend/pricing.py:263-267`), and the issue table gives 176 as the correct value.
- **Keep `text-embedding-3-small` for `all-minilm` and `qwen3-embedding:0.6b`.** Rejected because `src/devops_cli/ai/rag/embeddings.py:1265-1266` names another model than the configured one, and the vectors do not match the configured model.
- **Keep the whole-list compile in `_compile`.** Rejected because the probe printed `None` for `_compile(["*.log", "!"])` and `src/devops_cli/core/gitignore.py:60-66` drops every valid pattern with the bad one; `pathspec.PathSpec.from_lines("gitignore", ["!"])` raises `GitIgnorePatternError`.
- **Keep one `"qwen3-embedding": 1024` entry.** Rejected because `src/devops_cli/config/constants.py:3309` and `embeddings.py:820-823` cannot distinguish 4B and 8B; the Qwen3-Embedding model card gives 2560 and 4096.
- **Keep the reset `self._overrides = {}` on a bad price entry.** Rejected because `src/devops_cli/ai/spend/pricing.py:739-746` drops good entries with no warning; the issue asks that good entries stay and a warning name the bad entry.
- **Match only the quoted Rust panic form.** Rejected because `src/devops_cli/sandbox/logs.py:52-54` has no match for `thread 'main' panicked at src/main.rs:2:5:`, the format that Rust 1.73 and later print.

## Open Questions

None. The Qwen3-Embedding dimensions were checked on the model card, and the issue gives the chosen inputs and results for the other nine rows.
