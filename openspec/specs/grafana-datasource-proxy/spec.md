# grafana-datasource-proxy Specification

## Purpose

Gives the CLI a second route to Loki through the configured Grafana: the Grafana base URL and auth header, the uid of its one Loki datasource, and the datasource proxy path that reaches it.

## Requirements

### Requirement: The Grafana endpoint and auth header come from one function

`resolve_grafana_endpoint(settings)` SHALL return the base URL of `grafana.url` and the headers of a Grafana request: `Content-Type: application/json`, and `Authorization` from `grafana.token` or from the minted Grafana credential. It SHALL raise `ConfigurationError`, and print nothing, when `grafana.url` is unset or is not an HTTP URL; the message SHALL name `grafana.url`.

#### Scenario: No configured Grafana URL
- **WHEN** the settings hold no `grafana.url` and `resolve_grafana_endpoint` runs
- **THEN** it raises `ConfigurationError` whose message holds `Grafana URL not configured` and `grafana.url`

#### Scenario: A configured URL and a token
- **WHEN** `grafana.url` is `http://example.com:3000` and `grafana.token` is `glsa-test`
- **THEN** the base URL is `http://example.com:3000` and the headers hold `Authorization: Bearer glsa-test` and `Content-Type: application/json`

#### Scenario: A URL that is not HTTP
- **WHEN** `grafana.url` is `ftp://example.com:3000`
- **THEN** it raises `ConfigurationError` whose message names the Grafana URL, and no host is looked up

#### Scenario: The Grafana command keeps its message and its exit
- **WHEN** `devops grafana datasources list` runs with no `grafana.url`
- **THEN** the command exits with status 1, prints the message that names `grafana.url`, and sends no request

### Requirement: The Loki datasource uid

`GrafanaClient.loki_datasource_uid()` SHALL return the `uid` of the one datasource of type `loki` of the `datasources()` answer. It SHALL raise `ConfigurationError`, whose message names `loki.url`, when the server holds no such datasource or more than one.

#### Scenario: One Loki datasource
- **WHEN** `datasources()` answers one datasource of type `loki` with uid `loki-1` and one of type `prometheus`
- **THEN** `loki_datasource_uid()` returns `loki-1`

#### Scenario: No Loki datasource
- **WHEN** `datasources()` answers one datasource of type `prometheus` only
- **THEN** `loki_datasource_uid()` raises `ConfigurationError` whose message holds `loki.url` and names zero Loki datasources

#### Scenario: Two Loki datasources
- **WHEN** `datasources()` answers two datasources of type `loki`
- **THEN** `loki_datasource_uid()` raises `ConfigurationError` whose message holds `loki.url` and names two Loki datasources

### Requirement: The datasource proxy path

`datasource_proxy_url(base_url, uid)` SHALL give `<base_url>/api/datasources/proxy/uid/<uid>`, and `datasource_proxy_base(base_url)` SHALL give `<base_url>/api/datasources/proxy/uid`, so the query and the dry-run plan build the path in one place.

#### Scenario: A uid on a base URL
- **WHEN** the base URL is `http://grafana.example.com:3000` and the uid is `loki-1`
- **THEN** the URL is `http://grafana.example.com:3000/api/datasources/proxy/uid/loki-1`

#### Scenario: A base URL with a trailing slash
- **WHEN** the base URL is `http://grafana.example.com:3000/` and the uid is `loki-1`
- **THEN** the URL is `http://grafana.example.com:3000/api/datasources/proxy/uid/loki-1`, with one slash before `api`
