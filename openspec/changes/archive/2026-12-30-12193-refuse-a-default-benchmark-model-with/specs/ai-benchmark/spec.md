## ADDED Requirements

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
