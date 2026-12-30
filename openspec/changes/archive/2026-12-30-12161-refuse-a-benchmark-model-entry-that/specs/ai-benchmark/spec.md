# Spec Delta

## ADDED Requirements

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
