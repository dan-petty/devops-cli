# Design

## Context

`parse_model_list` (`src/devops_cli/ai/benchmark/model_spec.py:35`) splits the `--models` value at each comma and strips each part. It reads no URL. `parse_model_spec` (`model_spec.py:11`) partitions an entry at the first `@`, and `model_label` (`src/devops_cli/ai/benchmark/labels.py:29`) shows the part before `@` as the model name and calls `server_label` on the endpoint. `server_label` names a URL by `host[:port]` only, but a part before `@` is a model name and gets no such treatment.

The `--servers` check (`src/devops_cli/commands/benchmark.py:74`) builds a `TypeAdapter(HttpUrlStr)` and validates each entry, then raises a `ValidationError` whose message names the position and the `server_label` of the entry. The `HttpUrlStr` type is defined at `src/devops_cli/config/settings.py:387`. A probe with CPython 3.15.3 shows that this type refuses an endpoint with no host, an endpoint with no scheme and an endpoint with an FTP scheme, and accepts an HTTP endpoint whose userinfo password holds `%2C`, and an HTTP endpoint with a path.

The MCP guard `_check_model_names_only` (`src/devops_cli/ai/mcp/generator.py:703`) calls `parse_model_list` to find an endpoint entry and raises its own `ValidationError` naming `models`; `tests/ai/mcp/test_ai_benchmark_mcp_tool.py:126` asserts that message.

## Goals / Non-Goals

**Goals:**

- One refusal of an unsafe `--models` entry, made before the command resolves an endpoint or sends a request.
- The same URL check for `--servers` and for the endpoint of a model entry.
- An error, a log and a terminal text with no part of a refused value.

**Non-Goals:**

- No change to `server_label`, to `model_label` or to the redaction in `src/devops_cli/ai/benchmark/runner.py`. The finding of alert 1199 in the runner is the subject of the open draft pull request #12154.
- No change to how a comma list is written. A plain model name still cannot hold a comma.

## Decisions

### Refuse in `parse_model_list`, not in the runner

`parse_model_list` raises a `ValueError` for each refused entry. Both callers, `run_benchmark` (`src/devops_cli/commands/benchmark.py:244`) and `_check_model_names_only` (`generator.py:703`), read the list before any label or request. A check in `BenchmarkRunner` runs after the command has printed the model names, so the leak would keep its path.

### Three refusal rules

For each entry, after the strip:

1. `parse_model_spec(entry)` gives the model part and the endpoint. An endpoint that is not `None` and not empty is checked.
2. The model part holds `://` → refused. Such an entry is a URL with no `model@` prefix, and its userinfo password is read as a model name.
3. The endpoint fails `validate_http_url` → refused.
4. The endpoint holds a query or a fragment, as `urllib.parse.urlsplit(endpoint).query` or `.fragment` shows → refused. A URL with a query or a fragment cannot be told apart from the comma separator, so one of its parts has already become a separate entry.

The message of each rule names the position of the entry and no other text of it. Two new messages go in `AIErrorMessages` (`src/devops_cli/lang/en/errors.py:27`), for example `--models entry {position} is not a model name with an http or https endpoint.` and `--models entry {position} has a query or a fragment in its endpoint.` The entry position is the position after the comma split, which is the position that the parser refused. The refusal is a `ValidationError` of the option `models`, which is a `ValueError`: a bare `ValueError` fails the repository rule `no-bare-builtin-raise`, and `ValidationError` is a subclass of `ValueError`.

### One shared URL helper `validate_http_url`

`src/devops_cli/http/urls.py` gains `validate_http_url(value: str) -> str | None`: it returns the value when `TypeAdapter(HttpUrlStr).validate_python` accepts it and `None` when it raises a pydantic `ValidationError`, and the import of `devops_cli.config.settings` stays inside the function to keep the import graph flat. `parse_model_list` calls it for the endpoint of an entry. `_parse_server_list` calls it for each `--servers` entry and keeps its current message and its `ValidationError`, which exits 1 (`tests/ai/benchmark/test_ai_benchmark.py:772`).

### `run_benchmark` turns the refusal into a `ValidationError`

`run_benchmark` catches the `ValueError` of `parse_model_list` and raises a `ValidationError` with the same message and `field="models"`. Its exit code is the only difference: the `--servers` refusal also exits 1, so the two options give the same exit code.

### The MCP guard reads the comma list itself

`_check_model_names_only` splits `models` at commas and calls `parse_model_spec` on each part, instead of calling `parse_model_list`. Without this, a `models` value whose entry the parser refuses, such as a model name with a `host:port` endpoint, raises the parser `ValueError` before the guard reaches its own `ValidationError` that names `models` (`src/devops_cli/ai/mcp/generator.py:704`), and the tool reply would lose that message.

## Rejected alternatives

- **Validate in `BenchmarkRunner`, where the alert sits.** Rejected: `run_benchmark` prints the model names and builds labels before the runner starts (`src/devops_cli/commands/benchmark.py:244` to `:275`), so the leak keeps its path through the command output.
- **Add a second validator for the model endpoint.** Rejected: it can accept a URL that `--servers` refuses, which contradicts the acceptance criteria of #12161, and it adds code to keep. Comparison in the criteria of #12161: "It uses the same URL check as `--servers`".
- **Call `TypeAdapter(HttpUrlStr)` in both modules.** Rejected: a test cannot count the calls of one check across the two options; the helper `validate_http_url` gives the shared call that the spec scenario asserts.
- **Refuse a comma in a URL userinfo by reading the URL first.** Rejected: no library can tell the comma of a userinfo from the comma of the list, because RFC 3986 allows a comma in both the userinfo and the query. A probe with CPython 3.15.3 shows that `urllib.parse.urlsplit` of a whole comma list whose userinfo password holds commas returns the empty scheme and the empty netloc, and the entire value as the path: it reads no endpoint. The refusal rules of #12161 remove the entries that carry a password instead.

## Risks / Trade-offs

- An entry with an endpoint that `--servers` accepts and a model entry now refuses? No: the two call one helper. The extra rule is the query or the fragment, which `--servers` accepts and `--models` refuses.
- A caller that passes `m@` with no endpoint text keeps a plain model name (`tests/ai/benchmark/test_ai_benchmark.py:314` checks `parse_model_spec("m@")`). The parser checks only a non-empty endpoint.

## Open questions

- None.
