## MODIFIED Requirements

### Requirement: A bare value in JSON text ends at the end of its line
In JSON text, the secret masking system SHALL end a value with no quote marks at the escape of a line break with white space, a name and a separator, or a credential word and a space, after it. A value in quote marks SHALL end at its closing mark. In a JSON document, the mark that ends a string SHALL open no value.

#### Scenario: A reference on the line before a password in a JSON string
- **WHEN** secret masking processes `{"env": "VAULT_TOKEN=$(vault-login)\nDB_PASSWORD=hunter2hunter2"}`
- **THEN** the result is `{"env": "VAULT_TOKEN=$(vault-login)\nDB_PASSWORD=<masked-password>"}`

#### Scenario: Two lines with credentials in a JSON string
- **WHEN** secret masking processes `{"env": "api_token = hunter2hunter2\ndb_password = hunter2hunter2"}`
- **THEN** the result is `{"env": "api_token = <masked-token>\ndb_password = <masked-password>"}`

#### Scenario: A quote mark after a value in a document inside a string
- **WHEN** secret masking processes `{"log": "{\"cmd\": \"export \\\"DB_PASSWORD=hunter2hunter2\\\" now\"}"}`
- **THEN** the result is `{"log": "{\"cmd\": \"export \\\"DB_PASSWORD=<masked-password>\\\" now\"}"}`

#### Scenario: A JSON string that ends with a name
- **WHEN** secret masking processes `["token=",1735000000,"user"]`
- **THEN** the text comes back unchanged

#### Scenario: A credential with no separator on the line after another one
- **WHEN** secret masking processes `{"msg": "token=hunter2hunter2\nBearer hunter2hunter2hunter2"}` or the same text with `--password` in the place of `Bearer`
- **THEN** each value is masked, the name on the second line stays, and `json.loads` parses the result

#### Scenario: Two names on the line after a credential
- **WHEN** secret masking processes `{"msg": "token=hunter2hunter2\nsecret DB_PASSWORD=hunter2hunter2"}`
- **THEN** the result is `{"msg": "token=<masked-token>\nsecret <masked-token>PASSWORD=<masked-password>"}`
