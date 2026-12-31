# Spec Delta

## ADDED Requirements

### Requirement: Funnel refuses a Loki URL with no host

The `devops roadmap eval funnel` command SHALL refuse a `--loki-url` value that does not have the `http` or `https` scheme and a host before the dry-run plan, a GitHub read or a Loki request. The command SHALL exit with status 1 and an error that names `--loki-url` and states that the URL must have the `http` or `https` scheme and a host. The output SHALL NOT contain `UNEXPECTED_ERROR`, and the command SHALL send no HTTP request.

#### Scenario: Missing host on funnel --loki-url
- **WHEN** a test runs `devops roadmap eval funnel --since 2026-11-01 --repo example/app --loki-url https:/example.org` with a fake HTTP transport that records each call and answers GitHub requests
- **THEN** the command exits 1, the output contains `Invalid --loki-url` and `must have http or https scheme and host`, the output contains no `UNEXPECTED_ERROR`, and the fake transport records no call

### Requirement: Eval grades refuses a Prometheus URL with no host

The `devops roadmap eval grades` command SHALL refuse a `--prometheus-url` value that does not have the `http` or `https` scheme and a host before the dry-run plan, a Loki read and a Prometheus request. The command SHALL exit with status 1 and an error that names `--prometheus-url` and states that the URL must have the `http` or `https` scheme and a host. The output SHALL NOT contain `UNEXPECTED_ERROR`, and the command SHALL send no HTTP request.

#### Scenario: Missing host on grades --prometheus-url
- **WHEN** a test runs `devops roadmap eval grades --loki-url http://loki.test:3100 --prometheus-url https:/example.org` with a fake HTTP transport that answers the Loki queries and records each call
- **THEN** the command exits 1, the output contains `Invalid --prometheus-url` and `must have http or https scheme and host`, the output contains no `UNEXPECTED_ERROR`, and the fake transport records no call

### Requirement: Grade-check refuses a Loki URL with no host

The `devops roadmap step grade-check` command SHALL refuse a `--loki-url` value that does not have the `http` or `https` scheme and a host before the dry-run plan and before any HTTP request. The command SHALL exit with status 1 and an error that names `--loki-url` and states that the URL must have the `http` or `https` scheme and a host. The output SHALL NOT contain `UNEXPECTED_ERROR`, and the command SHALL send no HTTP request.

#### Scenario: Missing host on grade-check --loki-url
- **WHEN** a test runs `devops roadmap step grade-check --repo example/project --loki-url https:/example.org` with a fake HTTP transport that records each call
- **THEN** the command exits 1, the output contains `Invalid --loki-url` and `must have http or https scheme and host`, the output contains no `UNEXPECTED_ERROR`, and the fake transport records no call

### Requirement: Grade-check refuses a Prometheus URL with no host

The `devops roadmap step grade-check` command SHALL refuse a `--prometheus-url` value that does not have the `http` or `https` scheme and a host before the dry-run plan and before any HTTP request. The command SHALL exit with status 1 and an error that names `--prometheus-url` and states that the URL must have the `http` or `https` scheme and a host. The output SHALL NOT contain `UNEXPECTED_ERROR`, and the command SHALL send no HTTP request.

#### Scenario: Missing host on grade-check --prometheus-url
- **WHEN** a test runs `devops roadmap step grade-check --repo example/project --loki-url http://loki.test:3100 --prometheus-url https:/example.org` with a fake HTTP transport that answers the Loki queries and records each call
- **THEN** the command exits 1, the output contains `Invalid --prometheus-url` and `must have http or https scheme and host`, the output contains no `UNEXPECTED_ERROR`, and the fake transport records no call

### Requirement: Release-check refuses a Loki URL with no host

The `devops roadmap step release-check` command SHALL refuse a `--loki-url` value that does not have the `http` or `https` scheme and a host before the dry-run plan and before any HTTP request. The command SHALL exit with status 1 and an error that names `--loki-url` and states that the URL must have the `http` or `https` scheme and a host. The output SHALL NOT contain `UNEXPECTED_ERROR`, and the command SHALL send no HTTP request.

#### Scenario: Missing host on release-check --loki-url
- **WHEN** a test runs `devops roadmap step release-check --loki-url https:/example.org` with a fake HTTP transport that records each call
- **THEN** the command exits 1, the output contains `Invalid --loki-url` and `must have http or https scheme and host`, the output contains no `UNEXPECTED_ERROR`, and the fake transport records no call

### Requirement: Release-check refuses a Prometheus URL with no host

The `devops roadmap step release-check` command SHALL refuse a `--prometheus-url` value that does not have the `http` or `https` scheme and a host before the dry-run plan and before any HTTP request. The command SHALL exit with status 1 and an error that names `--prometheus-url` and states that the URL must have the `http` or `https` scheme and a host. The output SHALL NOT contain `UNEXPECTED_ERROR`, and the command SHALL send no HTTP request.

#### Scenario: Missing host on release-check --prometheus-url
- **WHEN** a test runs `devops roadmap step release-check --prometheus-url https:/example.org` with a fake HTTP transport that records each call
- **THEN** the command exits 1, the output contains `Invalid --prometheus-url` and `must have http or https scheme and host`, the output contains no `UNEXPECTED_ERROR`, and the fake transport records no call

### Requirement: Outcome-fit refuses a Loki URL with no host

The `devops roadmap step outcome-fit` command SHALL refuse a `--loki-url` value that does not have the `http` or `https` scheme and a host before the dry-run plan and before any HTTP request. The command SHALL exit with status 1 and an error that names `--loki-url` and states that the URL must have the `http` or `https` scheme and a host. The output SHALL NOT contain `UNEXPECTED_ERROR`, and the command SHALL send no HTTP request.

#### Scenario: Missing host on outcome-fit --loki-url
- **WHEN** a test runs `devops roadmap step outcome-fit --repo example/project --loki-url https:/example.org` with a fake HTTP transport that records each call
- **THEN** the command exits 1, the output contains `Invalid --loki-url` and `must have http or https scheme and host`, the output contains no `UNEXPECTED_ERROR`, and the fake transport records no call

### Requirement: Usage-errors refuses a Loki URL with no host

The `devops roadmap step usage-errors` command SHALL refuse a `--loki-url` value that does not have the `http` or `https` scheme and a host before the dry-run plan and before any HTTP request. The command SHALL exit with status 1 and an error that names `--loki-url` and states that the URL must have the `http` or `https` scheme and a host. The output SHALL NOT contain `UNEXPECTED_ERROR`, and the command SHALL send no HTTP request.

#### Scenario: Missing host on usage-errors --loki-url
- **WHEN** a test runs `devops roadmap step usage-errors --repo example/project --loki-url https:/example.org` with a fake HTTP transport that records each call
- **THEN** the command exits 1, the output contains `Invalid --loki-url` and `must have http or https scheme and host`, the output contains no `UNEXPECTED_ERROR`, and the fake transport records no call

### Requirement: Gateway rollup refuses a Prometheus URL with no host

The `devops ai gateway rollup` command SHALL refuse a `--prometheus-url` value that does not have the `http` or `https` scheme and a host before the dry-run plan and before any Prometheus or store request. The command SHALL exit with status 1 and an error that names `--prometheus-url` and states that the URL must have the `http` or `https` scheme and a host. The output SHALL NOT contain `UNEXPECTED_ERROR`, and the command SHALL send no HTTP or store request.

#### Scenario: Missing host on gateway rollup --prometheus-url
- **WHEN** a test runs `devops ai gateway rollup --day 2026-10-24 --prometheus-url https:/example.org --store-endpoint https://store.example.com` with a fake HTTP transport that records each call and a fake store
- **THEN** the command exits 1, the output contains `Invalid --prometheus-url` and `must have http or https scheme and host`, the output contains no `UNEXPECTED_ERROR`, the fake transport records no call, and the fake store records no call

### Requirement: Service URL check refuses an invalid port

The shared service URL check SHALL refuse a URL whose port is not an integer from 0 to 65535 with a `ConfigurationError` that names the setting. The error SHALL have error code `CONFIGURATION_ERROR` and exit status 1.

#### Scenario: Port value that is not a number or out of range
- **WHEN** a test calls the shared service URL check with `http://example.com:abc` and with `http://example.com:99999` and the setting name `--gateway-url`
- **THEN** each call raises `ConfigurationError` with error code `CONFIGURATION_ERROR`, exit status 1, detail key `--gateway-url`, and a message that contains `Invalid --gateway-url`

### Requirement: Service URL check refuses an open IPv6 bracket

The shared service URL check SHALL refuse a URL with an unclosed IPv6 bracket with a `ConfigurationError` that names the setting. The error SHALL have error code `CONFIGURATION_ERROR` and exit status 1.

#### Scenario: Unclosed IPv6 bracket
- **WHEN** a test calls the shared service URL check with `http://[2001:db8::1` and the setting name `--gateway-url`
- **THEN** the call raises `ConfigurationError` with error code `CONFIGURATION_ERROR`, exit status 1, detail key `--gateway-url`, and a message that contains `Invalid --gateway-url`

### Requirement: Hosted service URLs keep their current behavior

For a URL with the `http` or `https` scheme, a host and a valid port, the shared service URL check SHALL return the URL with the scheme in lowercase and no trailing slash. A command option with such a URL SHALL keep its current request behavior and SHALL NOT print the invalid-URL error.

#### Scenario: Hosted URL is returned unchanged
- **WHEN** a test calls the shared service URL check with `https://example.org:3100/base/` and the setting name `--loki-url`
- **THEN** the call returns `https://example.org:3100/base`

#### Scenario: Hosted URL in gateway rollup
- **WHEN** a test runs `devops ai gateway rollup --day 2026-10-24 --prometheus-url https://prometheus.example.com --store-endpoint https://store.example.com` with a fake HTTP transport that answers the queries and a fake store
- **THEN** the fake HTTP transport records a request to `https://prometheus.example.com/api/v1/query`, and the output contains no `Invalid --prometheus-url`
