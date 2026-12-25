# Design

## Context

See proposal.md for the motivation and the ten wrong values. The affected functions are small and local: a duration parser and a PromQL validator in `devops_cli.prometheus`, diff name and hunk extraction in `devops_cli.review.diff`, one price and size parser in `devops_cli.ai.spend.pricing`, the ignore compiler in `devops_cli.core.gitignore`, the Rust panic pattern in `devops_cli.sandbox.logs`, the embedding dimension table and request model in `devops_cli.ai.rag.embeddings` with `devops_cli.config.constants`, and the persisted price override loader in `pricing.py`.

## Goals / Non-Goals

**Goals:**

- Each of the ten functions returns the correct value for the input of the issue table, or raises or logs an error that names the input or entry.
- Tests use the public interface of each module, so a test never imports a private name (`docs/TESTING.md`).
- Existing valid behavior stays: `parse_time_option` with a lowercase unit, `duration_seconds`, the selector analysis of `validate_promql`, gitignore verdicts, old Rust panic lines, the name of each `diff --git` header with no space, and gateway embedding requests.

**Non-Goals:**

- No new dependency, no new command and no new option.
- `--start` and `--end` stay with one whole number and the units `s`, `m`, `h` and `d`. A compound such as `1h30m` is still an error there.
- No change to the Qdrant search model check or the other model metadata in `CONST_KNOWN_EMBEDDING_DIMENSIONS`.
- No change to the pattern of the panic frames. Rust 1.73 and later print the message on the line after the header. That line ends the incident as today, and the incident keeps the header as its message.

## Decisions

### 1. Prometheus duration grammar

The grammar is `ParseDuration` of `prometheus/common` (`model/time.go`): whole numbers, the units `y`, `w`, `d`, `h`, `m`, `s` and `ms` in this order, each at most one time, case-sensitive. One regex holds these rules. It uses `[0-9]`, because `\d` also matches the digits of other scripts:

`(?:(?P<y>[0-9]+)y)?(?:(?P<w>[0-9]+)w)?(?:(?P<d>[0-9]+)d)?(?:(?P<h>[0-9]+)h)?(?:(?P<m>[0-9]+)m)?(?:(?P<s>[0-9]+)s)?(?:(?P<ms>[0-9]+)ms)?`

`parse_duration` reads a text that is not empty with `fullmatch` and adds `int(number) * _DURATION_UNITS[unit]` for each group that matched. A text that `_UNIX_TIMESTAMP_RE` matches in full, such as `90` or `1.5`, is a number of seconds. Any other text raises `ValidationError(ERRORS.prometheus.invalid_duration.format(value=text))`, which is a `ValueError`. A readable duration over `MAX_DURATION_SECONDS` (365 days) still raises `DurationTooLongError`. That class is a `ValueError` and no `ValidationError`, so a caller handles both.

The callers:

- `_github_time_from_seconds` (`src/devops_cli/grafana/linter.py`) returns 0.0 for a `ValidationError`, which also covers the empty text. Its branch for `DurationTooLongError` stays. Its own `w` parser goes away.
- `_window_at_least_one_hour` (`src/devops_cli/grafana/pipeline_dashboard.py`) reads each window with a new helper `_is_one_hour_or_more(window)`: `False` for a `ValidationError`, `True` for a `DurationTooLongError`. Today a window over 365 days, such as `[53w]`, is 0 seconds.
- `duration_seconds` (`src/devops_cli/prometheus/dashboard_queries.py`) lets the `ValidationError` go up. It raises the same class for a duration of 0.
- `parse_time_option`: `_RELATIVE_DURATION_RE` loses `re.IGNORECASE`. `--start 1M` and `--start 2H` then get the message of the option, which names the forms that the option takes. Without this edit the user gets the message of `parse_duration`, which names `1h30m`, a form that the option refuses.

The text of `PrometheusErrorMessages.invalid_duration`: "Invalid Prometheus duration '{value}'. Use whole numbers with the units y, w, d, h, m, s and ms in this order, such as 1h30m, or a number of seconds."

### 2. PromQL comments

`_strip_strings` (`src/devops_cli/prometheus/promql.py`) masks string literals and keeps the length of the text. The same loop now masks a comment: with no open quote, a `#` and each character after it become a space, up to the newline. A `#` in a string stays a part of the string.

`_check_durations` finds the range selectors in the masked text but reads their content from the raw text, so `rate(up[5m # window` with `])` on the next line stays an error. It now reads the masked text and loses its parameter `expression`. A range selector that holds only a string is still an error, with the message for an empty selector. `_TOKEN_REGEX` already has a group for comments, so the selector scan stays as it is.

### 3. Diff file names and hunks

One helper of `src/devops_cli/review/diff.py`, `_file_blocks(segment)`, gives the file blocks of a segment: each block has a path and its hunk ranges. The first block has the path `None` and holds the lines before the first header.

- `_parse_diff_header_filename` opens a block. For a `diff --git` line it gives the `new` group of `^diff --git a/.+ b/(?P<new>.+)$`, or the fourth word as today when the line has another form. The `### File: ` form stays.
- A `+++ b/` line before the first hunk of the block replaces the path. Git writes a tab after a name with a space, so the helper strips the line. After the first hunk the same text is an added line.
- `+++ /dev/null` and each other `+++` line keep the path of the header.

`diff_file_names` gives the unique paths of the blocks. `extract_file_diff_hunks` adds the hunks of each block to its path, and a block with no path belongs to the last file of the segment before it. A header with no hunk still gives a key with an empty list. `_resolve_diff_path` calls the same header parser, so `extract_added_diff_lines` keeps a path with a space.

The fallback to the fourth word is necessary. `src/devops_cli/ai/review/runner.py` builds the file list of a review from these names. With the regex alone, a quoted path (`diff --git "a/caf\303\251.md" "b/caf\303\251.md"`) or a diff with `diff.noprefix` or `diff.mnemonicPrefix` loses its file, and its hunks go to the file before it.

### 4. Model parameter size

`_extract_param_size_b` (`src/devops_cli/ai/spend/pricing.py`) returns `float | None` from one regex, `_PARAM_SIZE_RE`:

`(?:^|[-_:a-z])(?:(?P<factor>\d+)x)?(?:(?P<billions>\d+(?:\.\d+)?)b|(?P<millions>\d{2,})m)(?:\b|[-_:])`

The factor multiplies the size, `b` is billions, and `m` is one thousandth of a billion. The `m` needs two digits or more: `glm-4-9b-chat-1m` and `qwen2.5-turbo-1m` name a context length of one million tokens. A model with less than ten million parameters then has no size, as today.

`evaluate_model_capability` (`src/devops_cli/ai/capability.py`) returns `float | None`, and `candidate_tier_b` of `CapabilityDegradationError` (`src/devops_cli/exceptions/ai.py`) takes a float, or `mypy` fails. The failover error formats the size with `:g`, so it still shows `7B` and not `7.0B`. The warning of `--force` keeps `%s`, because its value can be `unknown`, and shows `7.0B`. The tests use `evaluate_model_capability`, because the parser is private.

### 5. Gitignore lines

`_compile` (`src/devops_cli/core/gitignore.py`) calls `pathspec.PathSpec.from_lines(CONST_GITIGNORE_PATTERN_STYLE, [line])` for each line, logs a debug record for a line that raises, and then compiles the valid lines one time. It returns `None` when no line is valid.

- The last compile has the same `except Exception`. The regex engine can refuse the whole list although each line is valid alone: `re2` raises `failed to compile Set` from about 2,850 lines, dependent on the patterns. `_compile` then logs a debug record and returns `None`, as today. Without this `except`, `_cached_spec` stores nothing: each file compiles the list again, and the rules of the parent folders are lost.
- The `except` catches `Exception` with `# noqa: BLE001`, as the code of today does. `!` raises `GitIgnorePatternError`, `[z-a]` raises `re.PatternError` and `[[:digit:]]` raises the error of the regex engine that `pathspec` loads. With a narrow `except`, one such line stops `is_ignored` with an error.
- One compile of the valid lines is linear. `PathSpec.__add__` for each line is quadratic: 1,000 lines took 3.3 s, against 0.1 s with one compile. The base takes 0.05 s.

### 6. Rust panic header

`_RE_RUST_START` (`src/devops_cli/sandbox/logs.py`) becomes:

`^thread '.*'(?: \(\d+\))? panicked at (?:'(?P<quoted>.*)', .*|.+?:\d+:\d+:(?:\s*(?P<inline>.*))?|(?P<bare>[^,]+), .*)$`

- Rust 1.73 and later print `<file>:<line>:<column>:` after `panicked at`, and the message on the next line. Source: `library/std/src/panicking.rs` of the tag `1.73.0` of `rust-lang/rust`.
- Rust 1.91 and later print the thread id after the name, `thread 'main' (12345) panicked at …`. Source: the same file of the tag `1.91.0`. The tag `1.90.0` has no id.
- The two older forms stay: a quoted message, and an unquoted message such as `panicked at explicit panic, src/main.rs:2:5`.

`_extract_rust_panic_message` is the only reader of the groups. It returns `match["quoted"] or match["inline"] or match["bare"] or raw`, so a header with no message is the message of its incident. The header line stays in `incident.stacktrace[0]` with its location.

### 7. Embedding dimensions and request model

`CONST_KNOWN_EMBEDDING_DIMENSIONS` gets `qwen3-embedding-0.6b` (1024), `qwen3-embedding-4b` (2560) and `qwen3-embedding-8b` (4096). `qwen3-embedding` stays 1024. A new function `_known_embedding_dimension(model)` in `src/devops_cli/ai/rag/embeddings.py` changes the name to lower case and each `:` to `-`, and gives the dimension of the longest key that the name holds, or `None`. `EmbeddingsEngine.dimension` uses it for its fallback after the probe.

Each OpenAI-compatible request names `self.model`. `_openai_request_model` and `_resolve_openai_endpoint_and_model` go away, and `_embed_openai` builds the endpoint. `_disk_cache_model` gives `<provider>/<model>` for each provider. The provider in the key still keeps a vector of a direct request and a vector of the gateway apart.

The issue permits the configured model or an error. This plan sends the configured model also when the table does not hold it:

- The request does not need the dimension.
- Today a direct request with a model that is not in the table works. An error before the request would stop each local server with such a model, and the embedding benchmark of `model@endpoint` (`test_override_endpoint_gets_no_key`).
- An endpoint that does not serve the model answers with an error, and `EmbeddingsError` holds the model, the endpoint and the HTTP status.

### 8. Persisted price overrides

`_load_persisted_overrides` (`src/devops_cli/ai/spend/pricing.py`) has three steps:

1. It reads the JSON. For an `OSError` or a `ValueError` (bad JSON and bad UTF-8 are both a `ValueError`) it logs a warning with the path and the cause, and returns.
2. For a file with no JSON object it logs a warning with the path, and returns.
3. It validates each entry with `ModelPricing.model_validate`. For a `ValueError`, which is the base of the pydantic error, it logs a warning with the entry, the path and the cause. An entry that is no object gives the same error, so it needs no check of its own.

The tests use `PricingRegistry` and `get_pricing`.

## Risks / Trade-offs

- An uppercase unit in a dashboard or in a `--start` value worked before and is an error now. Prometheus refuses the same text.
- A user with the provider `openai` or `copilot`, no gateway and the default embedding model gets an error until the user sets `ai.tasks.embedding.model`. Before, the index held vectors of another model than the configured one.
- A `diff --git` header with ` b/` in the path itself and no `+++ b/` line, such as an empty file `my b/file.py`, gives the part after the last ` b/`. A block with changed text has the `+++ b/` line.
- A quoted path that also has a space, such as `"b/a x.py"`, still gives a wrong name, as today.
- A model name with a context length of ten million tokens or more, such as `-10m`, and no size gives a small size. The failover gate then refuses the model, and `--force` permits it.
- An invalid ignore line is still only a debug record, because Git also gives no message for such a line.

## Rejected alternatives

- **Extend the parser of one unit with `ms` and `w`.** Rejected because it still gives 0.0 for `1h30m`, and 60.0 for `1M`.
- **Read only the `diff --git` header.** Rejected because a path that holds ` b/` is ambiguous there. The `+++ b/` line holds one path.
- **Give no name for a header that the regex does not match.** Rejected because a review then loses each quoted file. See decision 3.
- **Return `None` for an `NxM` model name.** Rejected because the issue table gives 176 for `mixtral:8x22b`.
- **Keep `text-embedding-3-small` for `all-minilm` and `qwen3-embedding:0.6b`.** Rejected because the vectors then come from another model than the configured one.
- **Raise an error for a model with no known dimension.** Rejected because it stops direct servers and the benchmark, which work today. See decision 7.
- **Catch only `GitIgnorePatternError`.** Rejected because `[z-a]` and `[[:digit:]]` raise other classes. See decision 5.
- **Keep one `"qwen3-embedding": 1024` entry.** Rejected because the 4B and 8B sizes then get 1024. The model card gives 2560 and 4096.
- **Keep the reset `self._overrides = {}` on a bad price entry.** Rejected because it drops the good entries with no warning.
- **Keep only the two old Rust forms.** Rejected because no Rust release after 1.72 prints them.

## Open Questions

None.
