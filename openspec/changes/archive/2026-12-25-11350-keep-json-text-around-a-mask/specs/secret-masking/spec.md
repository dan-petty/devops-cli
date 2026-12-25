## ADDED Requirements

### Requirement: The quote mark that ends a string ends the URL in it
`redact_text` SHALL end a URL at the quote mark that ends the string with the URL, and SHALL keep the mark and the text after it. The mark can have the backslashes of a JSON document inside a string of another one. The text after the mark goes up to the next white space or the next URL. When it holds an `@`, or a credential name with a value that no rule masks, `redact_text` SHALL read it as a part of the URL, so no secret in it becomes visible.

#### Scenario: A URL at the end of a JSON list
- **WHEN** secret masking processes `{"urls": ["http://user:pw12345@example.com:11434"], "n": 1}`
- **THEN** the result is `{"urls": ["http://<masked-user>:<masked-password>@example.com:11434"], "n": 1}`

#### Scenario: A list with no white space
- **WHEN** secret masking processes `{"args":["--url=http://user:pw12345@[2001:db8::1]"],"n":1}`
- **THEN** the result is `{"args":["--url=http://<masked-user>:<masked-password>@[2001:db8::1]"],"n":1}`

#### Scenario: A URL that the parser does not read
- **WHEN** secret masking processes `["mysql://root:pa/ss@example.com/x"]`
- **THEN** the result is `["<masked-url>"]`

#### Scenario: A password with no scheme after the URL
- **WHEN** secret masking processes `{"urls":["http://example.com:11434"],"dsn":"ada:hunter2hunter2@example.com"}`
- **THEN** the result does not hold `hunter2hunter2`

#### Scenario: A short password after the URL
- **WHEN** secret masking processes `{"urls":["http://user:pw12345@example.com"],"db_password":"hunter2"}`
- **THEN** the result does not hold `hunter2`

### Requirement: The mask of an API key takes only the pair of marks around the value
After `api_key`, `access_token`, `bearer_token` or `auth_token`, the secret masking system SHALL remove a quote mark after a value of 16 characters or more only when a mark of the same kind opened the value. A mark of the other kind SHALL stay in the text, and the value SHALL be masked.

#### Scenario: A value that a log cut inside a JSON string
- **WHEN** secret masking processes `{"x": "api_key='a1B2c3D4a1B2c3D4a1B2c3D4", "n": 1}`
- **THEN** the result is `{"x": "api_key=<masked-api-key>", "n": 1}`, and `json.loads` parses it

#### Scenario: A value in a pair of marks
- **WHEN** secret masking processes `api_key='a1B2c3D4a1B2c3D4a1B2c3D4' next`
- **THEN** the result is `api_key=<masked-api-key> next`
