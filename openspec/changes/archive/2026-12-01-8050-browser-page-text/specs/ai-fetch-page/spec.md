## MODIFIED Requirements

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
