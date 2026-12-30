# ai-benchmark Specification

## Purpose
The servers that `devops ai benchmark` and its MCP tool `ai_benchmark` send requests to, the part that a caller has in choosing them, and what a dry run of the embedding benchmark prints.

## Requirements

### Requirement: The MCP benchmark tool takes no server URL
The MCP tool `ai_benchmark` SHALL publish no `servers` parameter, and SHALL refuse a `models` entry of the form `model@url` before any command runs. It SHALL send its requests only to the servers of `ai.ollama_urls`, at the configured egress level. The command `devops ai benchmark` SHALL keep `--servers` and the `model@url` form. A person types them, so the command sends its requests to the servers that they name.

#### Scenario: The tool schema
- **WHEN** an MCP client lists the tools
- **THEN** `ai_benchmark` publishes the parameters `models`, `provider`, `benchmark_type`, `tasks_filter`, `concurrency`, `format_type`, `dry_run`, `explain` and `samples`, and no other

#### Scenario: A call that gives servers
- **WHEN** a client calls `ai_benchmark` with `servers` set to a loopback URL, and `ai.allow_private_network` is false
- **THEN** the call fails, the socket gets no dial to that host, and no request is written

#### Scenario: A call that gives a model endpoint
- **WHEN** a client calls `ai_benchmark` with a `models` entry `model@url` whose URL is a loopback URL, and `ai.allow_private_network` is false
- **THEN** the call fails with an error that names `models`, the socket gets no dial to that host, and no request is written

#### Scenario: The configured server
- **WHEN** a client calls `ai_benchmark` with plain model names, and `ai.ollama_urls` names one server
- **THEN** that server receives `POST /api/chat`, and no other host receives a request

#### Scenario: The configured level
- **WHEN** `ai_benchmark` runs, and the one configured server is `127.0.0.1` or `192.0.2.10`
- **THEN** the tool dials `127.0.0.1` whatever `ai.allow_private_network` says, and dials `192.0.2.10` only when `ai.allow_private_network` is true

#### Scenario: A person types the server
- **WHEN** a person runs `devops ai benchmark --servers http://example.com:11435 --models m1`, or `--models m1@http://example.com:11435`
- **THEN** the command sends its requests to `example.com:11435` and exits 0

### Requirement: The MCP benchmark tool takes no file path
The MCP tool `ai_benchmark` SHALL publish no `output`, `document` or `code` parameter. A call that gives one SHALL fail before any command runs, with no file written, no file read and no request sent. The tool SHALL return its report in its reply. The command `devops ai benchmark` SHALL keep `--output`, `--document` and `--code`. A person types the paths, so the command writes and reads the paths that they name.

#### Scenario: A call that gives a path
- **WHEN** a client calls `ai_benchmark` with `output`, `document` or `code` set to a path in an existing directory
- **THEN** the call fails with an error that names that parameter, the directory holds the same files as before, and the socket gets no dial and no written byte

### Requirement: The MCP benchmark tool describes models by plain name
The MCP tool `ai_benchmark` SHALL publish a `models` description that gives plain model names only. The description SHALL hold no `model@url` form and no rule for the key or the server of such a form. The example in it SHALL be one that the tool accepts.

#### Scenario: Published description holds no model@url
- **WHEN** a client reads the published schema of `ai_benchmark` and inspects the description of `models`
- **THEN** the description holds no `@`, no `api_base_url`, no `gateway_url` and no word `key`

#### Scenario: The published example is accepted
- **WHEN** the `models` value of a call to `ai_benchmark` is the example that the published description quotes
- **THEN** the refusal check of the tool for a model endpoint passes the value

### Requirement: The benchmark command help keeps model@url
The help text of the option `--models` of `devops ai benchmark` SHALL keep the `model@url` form and the sentence that the MCP tool refuses it, for a person at the command line.

#### Scenario: Command help still shows model@url
- **WHEN** a person reads the help text of `--models` of `devops ai benchmark`
- **THEN** the text holds the example `llama3.1:8b@http://gpu2:11434` and the sentence `The MCP tool refuses a model@url.`

### Requirement: A dry run of the embedding benchmark prints its planned requests only
A dry run of the embedding benchmark SHALL print the requests that the run would send, in the table, Markdown and JSON formats, and SHALL send none. Its output SHALL hold no score. It SHALL write no report to the benchmark folder and no file to the path of `--output`.

#### Scenario: A dry run in each format
- **WHEN** `devops ai benchmark --type embedding --dry-run --output report.json` runs with one model and two Ollama servers, in the table, Markdown or JSON format
- **THEN** the output names `/api/embed` on both servers and holds no score, recall, MRR or NDCG
- **AND** no request is sent, `report.json` does not exist and the benchmark folder holds no new file

#### Scenario: A corpus with nothing to query
- **WHEN** a dry run gets a `--code` folder whose files name no symbol
- **THEN** the command exits 1 with the error of the run and prints no plan

### Requirement: The plan of the embedding benchmark holds the requests of the run
The JSON plan of an embedding dry run SHALL hold the keys `is_dry_run` and `requests`, with no other text on standard output. It SHALL plan a `model@endpoint` entry only on its endpoint, with the plain model name. On each server it SHALL plan the path that the run posts to: `/api/embed` on an Ollama server, and `/v1/embeddings` on the gateway or an OpenAI-compatible server.

#### Scenario: The plan and the run agree
- **WHEN** the same options, with a plain model and a `model@endpoint` entry, run first with `--dry-run --format json` and then with no `--dry-run`
- **THEN** the plan holds each URL and model that the run sends a request for, and no other
- **AND** the run saves its report to the benchmark folder and to the path of `--output`

#### Scenario: A server of another provider
- **WHEN** a dry run gets `--provider openai --servers https://example.com/v1`, or `--provider gateway` with a `model@endpoint` entry whose endpoint is in `ai.ollama_urls`
- **THEN** the plan holds `https://example.com/v1/embeddings` for the first, and `/api/embed` on that endpoint for the second, as the run does

### Requirement: The benchmark runner redacts failed task text

The benchmark runner SHALL pass the text of a failed task through `redact_text()` before it logs that text, and SHALL return that redacted text in the response of the task. The log SHALL name the model by its position in the list of models and SHALL NOT hold the model name, because a wrong model value can hold a part of a URL with a password.

#### Scenario: A failed task holds a credential

- **WHEN** the benchmark runner runs a task whose client raises an exception with a synthetic GitHub token in its text
- **THEN** the log record of the failure and the `response` of the returned task result hold the masked form of the token and no part of its value

#### Scenario: A model name holds a password

- **WHEN** a task fails for the second model of the run, whose name holds a synthetic password
- **THEN** the log record names model 2 and holds no part of the name

### Requirement: A model entry with an endpoint that is not an HTTP URL is refused
`parse_model_list` SHALL refuse an entry whose endpoint, the text after the first `@`, is not a valid HTTP or HTTPS URL. The check SHALL read the URL only. The refusal SHALL be a `ValueError` whose message names the position of the entry and holds no text of it.

#### Scenario: An endpoint with no HTTP scheme
- **WHEN** a test calls `parse_model_list` with a comma list whose second entry is a model name and an `@` and a `host:port` endpoint with no scheme
- **THEN** `parse_model_list` raises `ValueError`, the message names entry 2, and the message holds no part of the text of entry 2

#### Scenario: An endpoint with a scheme that is not HTTP
- **WHEN** a test calls `parse_model_list` with an entry that combines a model name with an FTP endpoint on a host and a port
- **THEN** `parse_model_list` raises `ValueError`, the message names the position of the entry, and the message holds no part of the text of the entry

#### Scenario: An endpoint with no host
- **WHEN** a test calls `parse_model_list` with an entry that combines a model name with a scheme and a userinfo and no host
- **THEN** `parse_model_list` raises `ValueError` and the message holds no part of the text of the entry

#### Scenario: An entry with no endpoint text
- **WHEN** a test calls `parse_model_list` with a model name and no `@`, and with a model name that ends in `@`
- **THEN** `parse_model_list` returns both entries and refuses neither, and it makes no lookup and sends no request

### Requirement: A model entry with a query or a fragment endpoint is refused
`parse_model_list` SHALL refuse an entry whose endpoint holds a query string or a fragment, because a comma after the `@` of such a URL comes from the entry itself and not from the list separator. The refusal SHALL be a `ValueError` whose message names the position of the entry and holds no text of the entry.

#### Scenario: An endpoint with a query
- **WHEN** a test calls `parse_model_list` with an entry that combines a model name with an HTTP endpoint that holds a query string
- **THEN** `parse_model_list` raises `ValueError`, the message names the position of the entry, and the message holds no part of the text of the entry

#### Scenario: An endpoint with a fragment
- **WHEN** a test calls `parse_model_list` with an entry that combines a model name with an HTTP endpoint that holds a fragment
- **THEN** `parse_model_list` raises `ValueError` and the message holds no part of the text of the entry

### Requirement: A model entry whose model part holds a URL scheme is refused
`parse_model_list` SHALL refuse an entry whose model part, the text before the first `@`, holds `://`. Such an entry is a URL that carries no `model@` prefix, and its userinfo password is read as its model name. The refusal SHALL be a `ValueError` whose message names the position of the entry and holds no text of the entry.

#### Scenario: An entry that is a URL with no model prefix
- **WHEN** a test builds, at run time, an entry that is an HTTP URL with a user name and a password in its userinfo and calls `parse_model_list` with it
- **THEN** `parse_model_list` raises `ValueError`, the message names entry 1, and the message holds no user name and no password of the entry

#### Scenario: An entry whose password holds a comma
- **WHEN** a test builds, at run time, a comma list from a model name and a URL whose password holds two commas, and calls `parse_model_list` with it
- **THEN** `parse_model_list` raises `ValueError`, the message names the position of the refused entry, and the message holds no part of any entry of the list

### Requirement: The model endpoint check is the URL check of the servers option
The endpoint check of `parse_model_list` SHALL call the URL validation helper `validate_http_url` of `src/devops_cli/http/urls.py`, which validates with the `HttpUrlStr` type of `src/devops_cli/config/settings.py`, and the `--servers` check of `devops ai benchmark` SHALL call that helper too. This one check gives the model option and the server option the same accepted URLs and the same refusal.

#### Scenario: One validator, both options
- **WHEN** a test replaces `validate_http_url` with a wrapper that counts its calls, calls `parse_model_list` with one `model@http://host:port` entry, and then invokes `devops ai benchmark --servers http://host:port --models m`
- **THEN** the wrapper counted the endpoint of the model entry once and the server URL once

#### Scenario: The servers option keeps its refusal
- **WHEN** a person runs `devops ai benchmark --servers` with an entry that is not an HTTP or HTTPS URL
- **THEN** the command exits 1 with the message that names the entry position and its `host[:port]`, as before

### Requirement: The benchmark command stops before its first request on a refused model entry
`devops ai benchmark` SHALL refuse a `--models` value that `parse_model_list` refuses, before it resolves an endpoint and before it sends any request. The command SHALL exit with the exit code of the `--servers` refusal and SHALL name the option `models` in the error. The error, the printed output and the log SHALL hold no part of any entry of the refused value.

#### Scenario: One refused entry in the list
- **WHEN** a test runs `devops ai benchmark` with a `--models` value whose second entry is a model name with a `host:port` endpoint and no scheme, and a fake HTTP client records each request
- **THEN** the command exits 1, the output names `models` and entry 2, the fake client recorded no request, and the output holds no part of the text of any entry

#### Scenario: Unique synthetic value in the log and the terminal
- **WHEN** a test runs `devops ai benchmark` with a `--models` value whose entries hold a unique synthetic word, and captures the output of the terminal and of the log
- **THEN** no captured text holds the word, for each refused entry

### Requirement: A model entry whose endpoint password holds an encoded comma is accepted
`parse_model_list` SHALL accept an entry whose endpoint is a valid HTTP or HTTPS URL with no query and no fragment, also when its userinfo password holds the percent-encoded comma `%2C`. `model_label` SHALL name such an entry `model@host:port` and SHALL hold no user name and no password.

#### Scenario: An encoded comma in the password
- **WHEN** a test builds, at run time, an entry from a model name and an HTTP endpoint whose password holds `%2C`, and calls `parse_model_list` and `model_label`
- **THEN** `parse_model_list` returns the entry, and `model_label` returns the model name, an `@` and the host and port of the endpoint

### Requirement: Plain model names and model@endpoint entries are accepted
`parse_model_list` SHALL accept plain model names and entries that combine a model name with a valid HTTP or HTTPS endpoint that holds no query and no fragment, in the order that the list gives them. A plain model name and a `model@http://host:port` entry SHALL give their `model@host:port` label.

#### Scenario: A list of both forms
- **WHEN** a test calls `parse_model_list` with a comma list that holds plain model names and one entry that combines a model name with an HTTP endpoint on a host and a port
- **THEN** `parse_model_list` returns each entry in the order of the list, and `model_label` names the entry with the endpoint as the model name, an `@` and the host and port

#### Scenario: A model entry with no endpoint text
- **WHEN** a test calls `parse_model_list` with a model name that ends in `@`
- **THEN** `parse_model_list` returns the entry and `model_label` returns the model name with no `@`

### Requirement: A failed peer evaluation redacts its error text

The benchmark runner SHALL pass the text of a failed peer evaluation through `redact_text()` before it logs that text, and SHALL put only the masked text in the `feedback` of the returned peer grade, which the saved report holds.

#### Scenario: A failed peer evaluation holds a credential

- **WHEN** the evaluator client of a peer evaluation raises an exception whose text holds a synthetic GitHub token
- **THEN** the log record of the peer evaluation failure and the `feedback` of the returned peer grade hold the masked form of the token and no part of its value

### Requirement: An embedding failure redacts the whole reason before its cut

The embedding benchmark runner SHALL pass the whole reason text of a failed run through `redact_text()` before it cuts that text to the maximum length of an error detail, so the cut cannot split a secret into a part that the mask does not find. The log line, the terminal line and the `error` of the saved result SHALL hold the masked text.

#### Scenario: An embedding failure holds a credential past the cut

- **WHEN** an embedding run fails with an exception whose text holds a synthetic GitHub token and is longer than the maximum length of an error detail
- **THEN** the reason of the failed result, the log record and the terminal line hold the masked form of the token and no part of its value

### Requirement: An unsafe default benchmark model is refused before the first request
`parse_model_list` SHALL apply the `--models` entry checks to the default model, the `ai.model`
setting, when no `models` value is given. It SHALL refuse a default model whose model part holds
`://` and a default model whose endpoint is refused for a `--models` entry. The refusal SHALL be a
`ValueError` whose message names `ai.model` and holds no part of the configured value.
`devops ai benchmark` SHALL exit 1 before it resolves an endpoint and before it sends a request.

#### Scenario: Default model holds a URL scheme
- **WHEN** a test builds, at run time, an `ai.model` value that is an HTTP URL with a user name and a password in its userinfo, and calls `parse_model_list` with no `models` value and that default, and the command fixture runs `devops ai benchmark` with a fake HTTP client that records each request
- **THEN** `parse_model_list` raises `ValueError`, the command exits 1, the output names `ai.model`, the fake client recorded no request, and the output holds no part of the configured value

#### Scenario: Default model holds an endpoint refused by `--models`
- **WHEN** a test sets `ai.model` to a model name with a `host:port` endpoint and no scheme, or to a model name with an endpoint whose query or fragment holds a unique synthetic word, and runs `devops ai benchmark` with no `--models` value
- **THEN** the command exits 1, the output names `ai.model`, the fake HTTP client recorded no request, and the output holds no part of the configured value

### Requirement: A plain default benchmark model name is accepted
`parse_model_list` SHALL return a default model that is a plain model name, including a name with
a tag such as `qwen3:8b`, as a one-entry list with no refusal.

#### Scenario: Default model is a plain tagged name
- **WHEN** a test calls `parse_model_list` with no `models` value and `qwen3:8b` as the default model
- **THEN** `parse_model_list` returns `["qwen3:8b"]` and raises nothing

### Requirement: An endpoint with an at-sign after its authority is refused
The endpoint check of `parse_model_list` SHALL refuse an endpoint that holds an at-sign in the text
after its authority, where the authority is the text after `://` up to the first `/`, `?` or `#`.
The check SHALL run for a `--models` entry and for the default model. The refusal SHALL be a
`ValueError` whose message names the input of that path, the entry position for `--models` or
`ai.model` for the default, and holds no part of the value.

#### Scenario: Endpoint path holds a later at-sign
- **WHEN** a test builds, at run time, a `--models` entry and a default model whose endpoint is an HTTP URL with a host, a port and a path that holds an at-sign and a unique synthetic word, and calls `parse_model_list` for each
- **THEN** `parse_model_list` raises `ValueError` for both, the entry message names the entry position, the default message names `ai.model`, and neither message holds the synthetic word or the host

### Requirement: The MCP benchmark tool refuses an unsafe default model
The MCP tool `ai_benchmark` SHALL refuse an unsafe default model of `ai.model` when a call gives no
`models` value, before it sends a request. The refusal SHALL name `ai.model` and hold no part of the
configured value.

#### Scenario: MCP call uses an unsafe default model
- **WHEN** a client calls `ai_benchmark` with no `models` value and `ai.model` holds a value that the default-model check refuses, and a fake HTTP client records each request
- **THEN** the call fails, the reply names `ai.model`, the reply holds no part of the configured value, and the fake client recorded no request
