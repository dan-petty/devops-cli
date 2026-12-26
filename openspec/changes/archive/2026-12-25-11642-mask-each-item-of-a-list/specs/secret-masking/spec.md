## ADDED Requirements

### Requirement: An item of a list after another credential word is masked by its shape
After a credential word that is no password word, the secret masking system SHALL mask the first item on the line of the name as one value. It SHALL mask each other item of 8 or more characters that has the shape of a token, also on a later line. The name of a key, a word and a path of words, such as an argument of a command, SHALL stay as written. A JSON document SHALL stay valid.

#### Scenario: Two keys
- **WHEN** secret masking processes `{"api_key":["S3cr3tPwX","An0therPw"]}`
- **THEN** the result is `{"api_key":["<masked-api-key>","<masked-api-key>"]}`

#### Scenario: The arguments of a command
- **WHEN** secret masking processes `secret = ["api", "-X", "PUT", "repos/octo/repo/actions/secrets/NAME"]`
- **THEN** the text comes back unchanged

### Requirement: The value of a credential name after another one is masked
When the text after a credential word and a separator is the name of another credential with its own separator and value, the secret masking system SHALL mask that value as it does with no name before the pair. The first name keeps its own rule, so the text between the two separators can be masked as its value.

#### Scenario: Two names on one line
- **WHEN** secret masking processes `password: db_password: S3cr3tPwX`
- **THEN** the result is `password=<masked-password> <masked-password>`

#### Scenario: A password that ends as a name does
- **WHEN** secret masking processes `password: my-secret: login failed`
- **THEN** the result is `password=<masked-password> login failed`

## MODIFIED Requirements

### Requirement: Each item of a password list is masked
After a password word and a separator, the secret masking system SHALL mask each item of a list in square brackets as it masks one value. An item can be on a later line. `null`, a reference and an item of fewer than 8 characters SHALL stay as written, and a JSON document SHALL stay valid. The list ends at its bracket, or at an item with no comma before it. After another credential word, the shape of an item decides.

#### Scenario: Two passwords
- **WHEN** secret masking processes `{"a":"b","passwords":["S3cr3tPwX","An0therPw"]}`
- **THEN** the result is `{"a":"b","passwords":["<masked-password>","<masked-password>"]}`

#### Scenario: A document with one item on each line
- **WHEN** secret masking processes the text of `json.dumps({"pw": ["S3cr3tPwX", "An0therPw"]}, indent=2)`, alone or inside a string of another JSON document
- **THEN** each item is `<masked-password>`, and `json.loads` parses the result

#### Scenario: `null` and a reference
- **WHEN** secret masking processes `{"pw":null,"passwords":["${PASSWORD}"]}`
- **THEN** the text comes back unchanged

#### Scenario: A list of the names of keys
- **WHEN** secret masking processes `"llm/qdrant-api-key": ["api-key", "read-only-api-key"]`
- **THEN** the text comes back unchanged

#### Scenario: A list with no quote marks
- **WHEN** secret masking processes `password: [S3cr3tPwX, An0therPw]`
- **THEN** the result is `password=[<masked-password>, <masked-password>]`

### Requirement: A credential keyword and its value sit on one line
The secret masking system SHALL take the value of a credential keyword, or of the separator (`:` or `=`) after it, only from the same line, in data and code syntax. A line break (LF or CR) between the keyword and its separator, or between the keyword or separator and the next word, SHALL end the match. Whitespace that is not a line break, such as a space, a tab or a no-break space, SHALL continue to join a keyword, its separator and its value. The items of a list are an exception.

#### Scenario: A keyword at the end of a line
- **WHEN** secret masking processes the line `$ devops config set ai.api_key` and, on the next line, `ai.api_key is stored in the keyring`, with an LF or a CRLF line break
- **THEN** the two lines come back unchanged

#### Scenario: A separator at the end of a line
- **WHEN** secret masking processes the line `Enter the password:` and, on the next line, `authenticated_user logged in`
- **THEN** the two lines come back unchanged, with the line break between them

#### Scenario: A separator at the start of the next line
- **WHEN** secret masking processes the line `Enter the password` and, on the next line, `: authenticated_user logged in`
- **THEN** the two lines come back unchanged, with the line break between them

#### Scenario: A keyword and its value on one line
- **WHEN** secret masking processes `$ devops config set ai.api_key ai.api_key is stored in the keyring` *(example)* or `Enter the password: authenticated_user logged in` on one line
- **THEN** the result is `$ devops config set ai.api_key <masked-token> is stored in the keyring` *(example)* or `Enter the password=<masked-password> logged in`

#### Scenario: A tab or a no-break space between a keyword and its value
- **WHEN** secret masking processes `Enter the password:` and `authenticated_user logged in` on one line, with a tab or a no-break space between them
- **THEN** the result is `Enter the password=<masked-password> logged in`
