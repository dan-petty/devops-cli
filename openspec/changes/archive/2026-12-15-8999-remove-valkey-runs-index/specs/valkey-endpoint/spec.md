## REMOVED Requirements

### Requirement: A Valkey URL that is not valid is refused
**Reason**: `runs.index_url` and `devops ai runs reindex` were removed with the shared Valkey run index (#8999).
**Migration**: Validation for `valkey.url` and `--url` continues unchanged under `Invalid Valkey URLs are refused`.

## ADDED Requirements

### Requirement: Invalid Valkey URLs are refused
`valkey.url` and `--url` SHALL refuse a URL with no scheme, a scheme other than `valkey` or `valkeys`, no host, a bad port, port 0, an IPv6 address with no brackets, a user name or a password, a fragment, a query key other than `db`, or a database that is not an integer of 0 or more. The message SHALL start with the name of the setting and SHALL NOT quote the URL. A refused URL SHALL NOT stop the settings from loading.

#### Scenario: Each setting refuses each case
- **WHEN** `valkey.url` and `--url` each hold a refused URL, such as `tcp://:<masked-password>@example.com:6379`
- **THEN** each message starts with the name of its setting, quotes the scheme `'tcp'`, and does not contain the password

#### Scenario: A command ends with the message and no traceback
- **WHEN** `valkey.url` is `tcp://:<masked-password>@example.com`, or `devops valkey ping` gets that URL as `--url`
- **THEN** `devops valkey ping` exits 1, its output names `valkey.url` or `--url` and holds no traceback and no password

#### Scenario: A saved setting names the command that writes it
- **WHEN** `valkey.url` is a `tcp://` URL
- **THEN** `devops valkey ping` names `devops k8s configure-urls`

#### Scenario: The settings still load
- **WHEN** `valkey.url` is `tcp://example.com:6379`
- **THEN** the settings load, and the endpoint of `valkey.url` fails with a configuration error that names `valkey.url`, the exit code 1 and the error code `CONFIGURATION_ERROR`
