## ADDED Requirements

### Requirement: The value after two credential names is masked
When the text after a credential word and a space is a name that ends in a credential word and has its own value, the secret masking system SHALL keep that credential word and SHALL mask the value after it. The value SHALL come after a separator or a space. When the text reads as a token, the system SHALL mask all of it before that word, at each length.

#### Scenario: A sentence word before an assignment
- **WHEN** secret masking processes `secret DB_PASSWORD=hunter2hunter2`
- **THEN** the result is `secret <masked-token>PASSWORD=<masked-password>`

#### Scenario: A long name before the credential word
- **WHEN** secret masking processes `token spring.redis.password=hunter2hunter2`
- **THEN** the result is `token <masked-token>password=<masked-password>`

#### Scenario: A credential word before an option
- **WHEN** secret masking processes `secret --password hunter2hunter2`
- **THEN** the result is `secret --password <masked-token>`

#### Scenario: A long option after a credential word
- **WHEN** secret masking processes `secret --postgres-admin-password hunter2hunter2`
- **THEN** the result is `secret <masked-token>password <masked-token>`
