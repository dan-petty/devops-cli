# github-diagnose Specification

## Purpose

Diagnose calls to github.com by reporting the GitHub core rate budget or the failing DNS, TCP, TLS or HTTP phase, from the host or from a cluster Job pod that holds no GitHub credential.

## Requirements

### Requirement: Rate budget report

`devops gh diagnose` SHALL call `GET /rate_limit` through the GitHub session and print `auth=session`, `core.limit=<limit>` and `core.remaining=<remaining>` from `resources.core`, then exit 0.

#### Scenario: Rate budget available
- **WHEN** The test invokes `devops gh diagnose` with a fake GitHub API that returns `resources.core.limit` 5000 and `resources.core.remaining` 42.
- **THEN** The command prints `auth=session core.limit=5000 core.remaining=42` and exits 0.

### Requirement: Exhausted core budget fails

The `devops gh diagnose` command SHALL print `auth=session rate_limit_exhausted` and exit 1 when `GET /rate_limit` reports `resources.core.remaining` 0.

#### Scenario: Core budget exhausted
- **WHEN** The test invokes `devops gh diagnose` with a fake GitHub API that returns `resources.core.remaining` 0.
- **THEN** The command prints `auth=session rate_limit_exhausted` and exits 1.

### Requirement: Rate-limit rejection reports status

The `devops gh diagnose` command SHALL print `auth=session github_status=<status>` and exit 1 when the GitHub session raises `GitHubRateLimitError`. `<status>` SHALL be the HTTP status in the error details, or `none` when the details hold no status.

#### Scenario: Rate-limit rejection
- **WHEN** The test invokes `devops gh diagnose` with a fake GitHub API that raises `GitHubRateLimitError` with HTTP status 403.
- **THEN** The command prints `auth=session github_status=403` and exits 1.

### Requirement: Probe phase classification

`devops gh diagnose --probe-only` SHALL probe github.com once in the order DNS, TCP, TLS and HTTP and stop at the first failure. On success it SHALL print `auth=none phase=ok` and exit 0. On failure it SHALL print `auth=none phase=<dns|tcp|tls|http>` and exit 1.

#### Scenario: TLS failure
- **WHEN** The test invokes `devops gh diagnose --probe-only` with a fake DNS lookup that succeeds, a fake TCP connection that succeeds, and a fake TLS handshake that raises `ssl.SSLError`.
- **THEN** The command prints `phase=tls` and exits 1.

#### Scenario: DNS failure
- **WHEN** The test invokes `devops gh diagnose --probe-only` with a fake DNS lookup that fails.
- **THEN** The command prints `phase=dns`, makes no TCP connection, and exits 1.

#### Scenario: TCP failure
- **WHEN** The test invokes `devops gh diagnose --probe-only` with a fake DNS lookup that succeeds and a fake TCP connection that fails.
- **THEN** The command prints `phase=tcp`, makes no TLS handshake, and exits 1.

### Requirement: Probe makes one attempt

`devops gh diagnose --probe-only` SHALL make exactly one attempt for each phase and SHALL NOT retry a failed request. A timeout of the HTTP probe SHALL report `phase=http` after one HTTP request and exit 1.

#### Scenario: Single attempt on timeout
- **WHEN** The test invokes `devops gh diagnose --probe-only` with a fake HTTP probe that raises a timeout on the first attempt.
- **THEN** The command reports `phase=http` after exactly one attempt and exits 1.

### Requirement: Probe runs without credentials

`devops gh diagnose --probe-only` SHALL run without a GitHub token, SHALL NOT read `GH_TOKEN`, `GITHUB_TOKEN` or another GitHub credential variable, and SHALL open no GitHub session. It SHALL print `auth=none` when the probe completes.

#### Scenario: Pod with no token
- **WHEN** The test invokes `devops gh diagnose --probe-only` with no `GITHUB_TOKEN`, no `GH_TOKEN` and no installation token in the environment and the fake phases succeed.
- **THEN** The command completes the probe-only mode, prints `auth=none phase=ok`, and exits 0.

### Requirement: Dry run makes no request

`devops gh diagnose --dry-run` SHALL list the one request or probe that the selected mode would make and SHALL make no DNS lookup, connection or HTTP request.

#### Scenario: Dry run of the budget mode
- **WHEN** The test invokes `devops gh diagnose --dry-run` with a fake GitHub API.
- **THEN** The command lists `GET https://api.github.com/rate_limit`, makes no request, and exits 0.

#### Scenario: Dry run of the probe mode
- **WHEN** The test invokes `devops gh diagnose --probe-only --dry-run`.
- **THEN** The command lists the probe of `https://github.com/`, makes no DNS lookup, connection or request, and exits 0.
