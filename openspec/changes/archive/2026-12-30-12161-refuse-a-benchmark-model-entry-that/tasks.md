# Tasks

## 1. The shared HTTP URL helper (behavior)

- [x] 1.1 Write failing tests in `tests/ai/benchmark/test_url_helper.py` for `validate_http_url` of `src/devops_cli/http/urls.py`: it returns the value for an HTTP or HTTPS URL with a host, also when the userinfo password holds `%2C` and when the URL has a path, and it returns `None` for a URL with no scheme, for a URL with an FTP scheme and for a URL with no host. Build each userinfo value from parts at run time, so that no source line holds a full URL with a password.
  Verification: `$ uv run pytest -n 4 tests/ai/benchmark/test_url_helper.py`
- [x] 1.2 Add `validate_http_url(value: str) -> str | None` to `src/devops_cli/http/urls.py` and to its `__all__`. It validates with `TypeAdapter(HttpUrlStr)` from `devops_cli.config.settings`, imported inside the function, and returns `None` when pydantic raises its `ValidationError`. Add a documentation line that says the check reads the URL only and sends no request.
  Verification: `$ uv run pytest -n 4 tests/ai/benchmark/test_url_helper.py`
- [x] 1.3 Change `_parse_server_list` in `src/devops_cli/commands/benchmark.py` to call `validate_http_url` instead of `TypeAdapter(HttpUrlStr)` directly, so that the `--servers` check and the model endpoint check are one helper. Keep its message `ERRORS.ai.benchmark_server_url` and its `ValidationError` with `field="servers"` unchanged.
  Verification: `$ uv run pytest -n 4 tests/ai/benchmark/test_ai_benchmark.py -k "server_url_that_is_not_http or server"`

## 2. The refusal of an unsafe model entry (behavior)

- [x] 2.1 Write failing tests in `tests/ai/benchmark/test_model_list_refusal.py` for `parse_model_list`: an entry with a `host:port` endpoint and no scheme, an entry with an FTP endpoint, an entry with an HTTP scheme and no host, an entry whose endpoint holds a query, an entry whose endpoint holds a fragment, and an entry that is a plain URL with a user name and a password in its userinfo. Each test asserts that `parse_model_list` raises `ValueError`, that the message names the entry position, and that the message holds no part of the entry text; use a unique synthetic word in each entry and assert that the word is not in the message. Build every URL with a userinfo from parts at run time, so that no source line holds a full URL with a password. Give each test its own entry, and add one test that gives the list that holds a model entry whose password holds two commas and asserts that the refused error holds no part of any entry of the list.
  Verification: `$ uv run pytest -n 4 tests/ai/benchmark/test_model_list_refusal.py`
- [x] 2.2 In the same file, add tests that `parse_model_list` and `model_label` still accept the safe forms: plain model names in their list order, a `model@http://host:port` entry that labels as `model@host:port`, a model entry whose endpoint password holds `%2C` that labels the same way, and a model name that ends in `@` that labels as the model name only.
  Verification: `$ uv run pytest -n 4 tests/ai/benchmark/test_model_list_refusal.py`
- [x] 2.3 Add two messages to `AIErrorMessages` in `src/devops_cli/lang/en/errors.py`: one for an entry that is not a model name with an HTTP or HTTPS endpoint, and one for an endpoint with a query or a fragment. Each names the position `{position}` only and holds no text of the entry.
  Verification: `$ uv run pytest -n 4 tests/ai/benchmark/test_model_list_refusal.py`
- [x] 2.4 In `parse_model_list` of `src/devops_cli/ai/benchmark/model_spec.py`, check each stripped entry with `parse_model_spec`: refuse when the model part holds `://`, and, when the endpoint is not empty, refuse when `validate_http_url(endpoint)` returns `None` and refuse when `urllib.parse.urlsplit(endpoint)` gives a query or a fragment. Raise `ValueError` with the message that names the position. Keep the order of the returned entries and the `default_model` branch.
  Verification: `$ uv run pytest -n 4 tests/ai/benchmark/test_model_list_refusal.py tests/ai/benchmark/test_ai_benchmark.py`

## 3. The command and the MCP guard (behavior)

- [x] 3.1 Add to `tests/ai/benchmark/test_model_list_refusal.py` a test that runs `devops ai benchmark --models` with a value whose second entry is a model name with a `host:port` endpoint and no scheme. Assert that the exit code is 1, that the output names `models` and entry 2, that no request reached the fake client of `tests/support/fakes/http.py`, and that the output and the log hold no unique synthetic word of the entry. Add a test that counts the calls of `validate_http_url` for one `model@http://host:port` entry of `parse_model_list` and for one `--servers` URL of `devops ai benchmark --servers`, and asserts two calls.
  Verification: `$ uv run pytest -n 4 tests/ai/benchmark/test_model_list_refusal.py`
- [x] 3.2 In `run_benchmark` of `src/devops_cli/commands/benchmark.py`, catch the `ValueError` of `parse_model_list` and raise `ValidationError` with the same message and `field="models"`, so the command stops before `resolve_ai_endpoint` and before the first request.
  Verification: `$ uv run pytest -n 4 tests/ai/benchmark/test_model_list_refusal.py`
- [x] 3.3 In `_check_model_names_only` of `src/devops_cli/ai/mcp/generator.py`, read the comma list with `str(models).split(",")` and `parse_model_spec`, and stop calling `parse_model_list`, so a `models` value that the parser refuses keeps the tool refusal that names `models`.
  Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_ai_benchmark_mcp_tool.py`
- [x] 3.4 Run the repository checks of the changed paths.
  Verification: `$ make lint`

## 4. Documentation (documents)

- [x] 4.1 Regenerate the documentation that the new `--models` messages reach, as the repository asks for a change under `src/devops_cli/lang/`.
  Verification: `$ uv run devops docs generate && git diff --exit-code`

## 5. Workflow follow-up

- Pending an agent: after the merge, run `uv run pytest -n 4 tests/ai/benchmark/test_model_list_refusal.py tests/ai/mcp/test_ai_benchmark_mcp_tool.py` and post one comment with the pass count and the result of `uv run devops ai benchmark --models "m1@example.com:11434" --dry-run` (refused with exit 1) on the item.
- Pending an agent: after the merge, run `openspec validate --strict` and post the result in the same comment.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
- The redaction of the runner text, which alert 1199 names, stays in the open draft pull request #12154 and is not work of this change.
