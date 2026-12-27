## ADDED Requirements

### Requirement: The value after two credential names is masked
When the text after a credential word and a space is a name that ends in a credential word and has a separator and a value, the secret masking system SHALL keep that credential word and SHALL mask the value after it. It SHALL mask the text before that word when the text has 10 characters or more. An option such as `--password` after such a word and a space SHALL be no value. This holds at each depth of JSON strings, and a second run SHALL change nothing.

#### Scenario: A sentence word before an assignment
- **WHEN** secret masking processes `secret DB_PASSWORD=hunter2hunter2`
- **THEN** the result is `secret DB_PASSWORD=<masked-password>`

#### Scenario: A long name before the credential word
- **WHEN** secret masking processes `token spring.redis.password=hunter2hunter2`
- **THEN** the result is `token <masked-token>password=<masked-password>`

#### Scenario: A credential word before an option
- **WHEN** secret masking processes `secret --password hunter2hunter2`
- **THEN** the result is `secret --password <masked-token>`
