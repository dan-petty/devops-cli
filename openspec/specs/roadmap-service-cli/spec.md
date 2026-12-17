# roadmap-service-cli Specification

## Purpose

`devops roadmap service` reads the state of the roadmap Service from its read-only API, so a person or an agent on a workstation gets the health, items, runs and budgets in one command.

## Requirements

### Requirement: Service subcommand group
The `devops roadmap service` group SHALL provide the `status`, `items`, `item`, `runs` and `budgets` subcommands. `status` SHALL read the health route, `items` and `item` the item routes of one repository, `runs` the run list route and `budgets` the budgets route.

#### Scenario: Help lists each subcommand
- **WHEN** a test runs `devops roadmap service --help`
- **THEN** the exit code is 0 and the output names `status`, `items`, `item`, `runs` and `budgets`

#### Scenario: One item by number
- **WHEN** a test runs `devops roadmap service item 4595 --repo example-org/example-repo --json`
- **THEN** one GET goes to the item path that ends with `4595`, and the output is the JSON body of the answer

#### Scenario: Filters and pages
- **WHEN** a test runs `service runs` with `--repo`, `--item`, `--row`, `--since`, `--limit` and `--cursor`
- **THEN** the query of the request holds each value, and a list answer with a cursor prints `--cursor` with that value in table output

### Requirement: Output of an answer
Each `service` subcommand SHALL print the JSON body of its route when `--json` is set, and else a table of the fields of the route. It SHALL print each value as text, never as console markup.

#### Scenario: JSON output
- **WHEN** a test runs each subcommand with `--json` against the fake transport
- **THEN** the fake records one GET to the path of the route, and the output is the JSON body of the fake answer

#### Scenario: Table output
- **WHEN** a test runs each subcommand with no `--json`
- **THEN** the output holds the column headers of the fields and the values of the answer, and no JSON object

### Requirement: Route response models
The client SHALL validate each answer with the pydantic response model that the route defines. The command MUST exit 1 with a validation error when an answer does not fit that model, and MUST exit 1 with the HTTP status when the Service refuses the request.

#### Scenario: Missing required field
- **WHEN** an answer of the fake misses a required field, or is not JSON
- **THEN** the exit code is 1, the error text holds a validation error and the command prints no answer

#### Scenario: Refused request
- **WHEN** the fake answers 401
- **THEN** the exit code is 1, the error names HTTP 401 and it holds no token value

### Requirement: Address of the Service
The client SHALL send each request to `service.api.url`. When the setting is empty, the client MUST forward a free loopback port to Service `devops/roadmap-service` with `kubectl port-forward` for the one read, and stop the forward at its end. When the setting is empty and no forward works, the command MUST exit 1 with an error that names `service.api.url`. The client MUST NOT use a default URL.

#### Scenario: Setting names the Service
- **WHEN** `service.api.url` is `https://roadmap.example.test` and a test runs a subcommand
- **THEN** each request goes to that host and the process fake records no call

#### Scenario: No setting and a reachable cluster
- **WHEN** the setting is empty and the process fake starts `kubectl port-forward`
- **THEN** the fake records the forward of `svc/roadmap-service` to port 8000 and its stop, and the transport records one GET of the OpenAPI document with no token and one GET of the route on the local port

#### Scenario: No setting and no cluster
- **WHEN** the setting is empty and `kubectl port-forward` ends or does not start
- **THEN** the exit code is 1, the error text holds `service.api.url` and the transport records no request

### Requirement: Token of the reads
The client SHALL send the value of the managed credential `service.api.cli_token`, keyring entry `roadmap_api_token_cli`, as a bearer token on each read. The command MUST exit 1 with an error that names `service.api.cli_token` when the credential has no value, and MUST then send no request.

#### Scenario: Token from the keyring
- **WHEN** the keyring entry `roadmap_api_token_cli` holds a token and a test runs a subcommand
- **THEN** the recorded request carries `Authorization: Bearer <token>` with that value

#### Scenario: No token
- **WHEN** the credential resolves to no value
- **THEN** the exit code is 1, the error text holds `service.api.cli_token`, and no request and no process call occur

### Requirement: Dry run of a read
`--dry-run` MUST send no request and start no port-forward and no `kubectl`. It SHALL print the method, the URL and the header names of the requests, with the bearer value masked. With an empty setting it SHALL print the port-forward before the read.

#### Scenario: Dry run with a URL
- **WHEN** a test runs a subcommand with `--dry-run`
- **THEN** the output holds `GET` with the URL of the route and `Authorization: Bearer ***`, and the transport, process and keyring fakes record nothing

#### Scenario: Dry run with no URL
- **WHEN** the setting is empty and a test runs `devops --dry-run roadmap service status`
- **THEN** the output holds the `kubectl port-forward` call before the GET with a local port placeholder, and nothing runs

### Requirement: MCP read tools
The MCP server SHALL list one read-only tool for each `service` subcommand.

#### Scenario: Tool list
- **WHEN** a test builds the tools of `CONST_MCP_EXPOSURE_TABLE` with `generate_mcp_tools`
- **THEN** the list holds a read-only tool for `service status`, `items`, `item`, `runs` and `budgets`
