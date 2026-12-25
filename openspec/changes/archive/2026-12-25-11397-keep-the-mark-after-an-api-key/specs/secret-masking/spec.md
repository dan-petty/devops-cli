## ADDED Requirements

### Requirement: The mask of an API key takes only the pair of marks around the value
After `api_key`, `access_token`, `bearer_token` or `auth_token`, the secret masking system SHALL remove a quote mark after a value of 16 characters or more only when a mark of the same kind opened the value. A mark of the other kind SHALL stay in the text, and the value SHALL be masked.

#### Scenario: A value that a log cut inside a JSON string
- **WHEN** secret masking processes `{"x": "api_key='a1B2c3D4a1B2c3D4a1B2c3D4", "n": 1}`
- **THEN** the result is `{"x": "api_key=<masked-api-key>", "n": 1}`, and `json.loads` parses it

#### Scenario: A value in a pair of marks
- **WHEN** secret masking processes `api_key='a1B2c3D4a1B2c3D4a1B2c3D4' next`
- **THEN** the result is `api_key=<masked-api-key> next`
