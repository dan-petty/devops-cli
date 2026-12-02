# ai-fetch-page Specification

## Purpose
The command `devops ai fetch-page` and the MCP tool `ai_fetch_page` read the text of one web page through the Playwright browser server. The command takes the page URL only: the server address comes from the configuration, so a model that calls the tool never writes a server address or a path.

## Requirements

### Requirement: The command prints the page text with its source
`devops ai fetch-page <url>` SHALL call `fetch_page_text` with the URL, and SHALL print the source URL, the time of the fetch, a line that says `truncated` when the text was cut, and then the page text. The source lines SHALL come before the text.

#### Scenario: A good fetch
- **WHEN** the service answers with the text of the page
- **THEN** the output holds the source URL and the text, and the exit code is 0

#### Scenario: A cut text
- **WHEN** the client cut the text at its cap
- **THEN** the output holds the line `truncated`

### Requirement: The command refuses with the reason
The command SHALL exit non-zero and print the reason when the page URL is refused, when `browser.url` is not set or when the fetch fails. It SHALL connect to nothing for a refused URL or an unset setting.

#### Scenario: A refused page URL
- **WHEN** the page URL names a private host or does not use http or https
- **THEN** the exit code is not 0, the output holds the reason, and no browser driver starts

#### Scenario: The service address is not set
- **WHEN** `browser.url` is not set
- **THEN** the exit code is not 0 and the output names `browser.url`

#### Scenario: A failed fetch
- **WHEN** the page answers HTTP 503
- **THEN** the exit code is not 0 and the output holds the status

### Requirement: A dry run sends no request
`devops ai fetch-page --dry-run <url>` SHALL make no request and start no browser driver. It SHALL check the page URL and the setting `browser.url`, and print the server that the real run connects to and the page that it loads.

#### Scenario: A dry run
- **WHEN** the command runs with `--dry-run` and the server is set
- **THEN** no browser driver starts, and the output holds the server URL and the page URL

### Requirement: The tool is read-only and takes no secret, service address or path
The exposure table SHALL hold the row for `ai fetch-page` as read-only, so the server publishes the tool `ai_fetch_page` in the `ai` domain with the read-only hint. The schema of the tool SHALL hold the properties `url` and `dry_run` and no other property. No job role of `_JOB_ROLE_TOOLS` SHALL hold the tool until a person approves the egress.

#### Scenario: The published tool
- **WHEN** an MCP client reads the schema of `ai_fetch_page`
- **THEN** the tool is read-only and its properties are `url` and `dry_run`

#### Scenario: The job roles
- **WHEN** the tool sets of the planning, implementation and review roles are listed
- **THEN** none of them holds `ai_fetch_page`
