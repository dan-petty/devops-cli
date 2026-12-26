## ADDED Requirements

### Requirement: The path of a file stays after the word token
After the word `token`, the secret masking system SHALL leave a path of words as written, also in a code span and with a line number. A word SHALL have letters of one case, or one capital letter at its start, digits only at its end, and no more than 15 characters. A path that does not start with a `/` SHALL end with the extension of a file. After a password word, the system SHALL mask a path.

#### Scenario: A document and a mounted file
- **WHEN** secret masking processes ``The token: `docs/TESTING.md` tells how.`` or `x-token=/var/run/secrets/app/token`
- **THEN** the text comes back unchanged

#### Scenario: A token with a slash
- **WHEN** secret masking processes `x-token=/Zq7XkP2mN9/vR4tB8wL` or `token: docs/Zq7XkP2mN9vR4t.md`
- **THEN** the value is masked with `<masked-token>`

#### Scenario: A path as a password
- **WHEN** secret masking processes `db_password=docs/TESTING.md`
- **THEN** the value is masked with `<masked-password>`
