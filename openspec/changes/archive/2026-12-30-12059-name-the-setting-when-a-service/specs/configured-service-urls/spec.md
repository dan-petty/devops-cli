# Spec Delta

## ADDED Requirements

### Requirement: Gateway status refuses an invalid gateway URL

The `devops ai gateway status` command SHALL refuse a `--gateway-url` value that does not have the `http` or `https` scheme and a host before it sends an HTTP request. The command SHALL exit with status 1 and an error that names `--gateway-url` and states that the URL must have the `http` or `https` scheme and a host. The output SHALL NOT contain `UNEXPECTED_ERROR`, and the command SHALL send no HTTP request.

#### Scenario: Missing host on --gateway-url
- **WHEN** a test runs `devops ai gateway status --gateway-url https:/example.org` with a fake HTTP transport that records each call
- **THEN** the command exits 1, the output contains `Invalid --gateway-url` and `must have http or https scheme and host`, the output contains no `UNEXPECTED_ERROR`, and the fake transport records no call

### Requirement: Gateway probe-backend refuses an invalid backend URL

The `devops ai gateway probe-backend` command SHALL refuse a `--backend-url` value that does not have the `http` or `https` scheme and a host before it sends an HTTP request. The command SHALL exit with status 1 and an error that names `--backend-url` and states that the URL must have the `http` or `https` scheme and a host. The output SHALL NOT contain `UNEXPECTED_ERROR`, and the command SHALL send no HTTP request.

#### Scenario: Missing host on --backend-url
- **WHEN** a test runs `devops ai gateway probe-backend ollama --backend-url https:/example.org` with a fake HTTP transport that records each call
- **THEN** the command exits 1, the output contains `Invalid --backend-url` and `must have http or https scheme and host`, the output contains no `UNEXPECTED_ERROR`, and the fake transport records no call

### Requirement: Roadmap eval grades refuses an invalid Loki URL

The `devops roadmap eval grades` command SHALL refuse a `--loki-url` value that does not have the `http` or `https` scheme and a host before it sends an HTTP request. The command SHALL exit with status 1 and an error that names `--loki-url` and states that the URL must have the `http` or `https` scheme and a host. The output SHALL NOT contain `UNEXPECTED_ERROR`, and the command SHALL send no HTTP request.

#### Scenario: Missing host on --loki-url
- **WHEN** a test runs `devops roadmap eval grades --loki-url https:/example.org` with a fake HTTP transport that records each call
- **THEN** the command exits 1, the output contains `Invalid --loki-url` and `must have http or https scheme and host`, the output contains no `UNEXPECTED_ERROR`, and the fake transport records no call

### Requirement: Service URL options use the shared URL check

The three commands that this capability adds SHALL validate their service URL option with the shared service URL check that names the setting and refuses a URL without the `http` or `https` scheme and a host. They SHALL NOT add a second host check or a request-site error handler for `httpx2.InvalidURL`.

#### Scenario: Shared check names the option
- **WHEN** a test calls the shared service URL check with the value `https:/example.org` and the setting name `--gateway-url`
- **THEN** the call raises the CLI input error, and its message contains `Invalid --gateway-url` and `must have http or https scheme and host`

### Requirement: A hosted URL reaches request handling

A service URL option that has the `http` or `https` scheme and a host SHALL pass the shared check and SHALL keep the current request behavior. The command SHALL send its request to that host and SHALL NOT print the missing-host input error.

#### Scenario: Hosted URL in gateway status
- **WHEN** a test runs `devops ai gateway status --gateway-url https://example.org` with a fake HTTP transport that records each call
- **THEN** the fake transport records a call, and the output contains no `Invalid --gateway-url` message

### Requirement: An unreachable host keeps connection handling

A service URL option with a host that does not answer SHALL keep the current connection error behavior. The command SHALL still attempt the request and SHALL NOT print the missing-host input error.

#### Scenario: Unreachable host in gateway status
- **WHEN** a test runs `devops ai gateway status --gateway-url http://example.com` with a fake HTTP transport that raises a connection error for the probe URL
- **THEN** the fake transport records a call, and the output contains no `Invalid --gateway-url` message
