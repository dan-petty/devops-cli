## ADDED Requirements

### Requirement: Each item of a password list is masked
After a password word and a separator, the secret masking system SHALL mask each item of a list in square brackets as it masks one value. An item can be on a later line. `null`, a reference and an item of fewer than 8 characters SHALL stay as written, and a JSON document SHALL stay valid. The list ends at its bracket, or at an item with no comma before it. After another credential word, only the first item of a list is a value.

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

### Requirement: `pw` is a credential word only as a word of its own
The secret masking system SHALL read `pw` as a credential word at the start of a name, after a character that is no letter and no digit, and as `Pw` or `PW` after a lower-case letter or a digit. In JSON text, the escape of a line break before it is no letter. At the end of a longer word or of a Base64 value, `pw` SHALL be no credential word. A token that ends in `Pw=` SHALL be masked to its end.

#### Scenario: A name in camel case
- **WHEN** secret masking processes `dbPw: S3cr3tPwX`
- **THEN** the result is `dbPw: <masked-password>`

#### Scenario: The end of a Base64 value
- **WHEN** secret masking processes `sha256-Zq7XkP2mpw= hunter2hunter2`
- **THEN** the text comes back unchanged

#### Scenario: A Base64 token that ends as a name does
- **WHEN** secret masking processes `Bearer Zq7XkP2mN9/4wLc8Jd+Y3sK5xPw=`
- **THEN** the result is `Bearer <masked-token>`

### Requirement: The name of the next credential is no value of `passwords` and `pw`
A value with no quote marks after `passwords` or `pw` SHALL end before the name of a credential that has its own separator and value. The secret masking system SHALL leave that name as written and mask the value after it. A `{` can stand before the name. After an opening mark, a mark that opens the value of that credential SHALL NOT close the value. A text in quote marks with a separator after it SHALL be a name.

#### Scenario: A mapping of names to passwords
- **WHEN** secret masking processes `passwords: {db_password: S3cr3tPwX}` or `passwords: db_password: S3cr3tPwX`
- **THEN** the result is `passwords: {db_password: <masked-password>}` or `passwords: db_password: <masked-password>`

#### Scenario: A value before the next name
- **WHEN** secret masking processes `pw: hunter2hunter2/db_password: S3cr3tPwX`
- **THEN** the result is `pw: <masked-password>db_password: <masked-password>`

#### Scenario: A value that a log cut
- **WHEN** secret masking processes `DB_PW='Winter2024 cut, my_secret='Kx83Jd52Qv'`
- **THEN** the result is `DB_PW='<masked-password> cut, my_secret='<masked-secret>'`

#### Scenario: An array of names and passwords
- **WHEN** secret masking processes `'passwords' => ['db_password' => 'S3cr3tPwX', 'api_key' => 'An0therPw']`
- **THEN** the result is `'passwords' => ['db_password' => '<masked-password>', 'api_key' => '<masked-api-key>']`

## MODIFIED Requirements

### Requirement: A credential keyword and its value sit on one line
The secret masking system SHALL take the value of a credential keyword, or of the separator (`:` or `=`) after it, only from the same line, in data and code syntax. A line break (LF or CR) between the keyword and its separator, or between the keyword or separator and the next word, SHALL end the match. Whitespace that is not a line break, such as a space, a tab or a no-break space, SHALL continue to join a keyword, its separator and its value. The items of a password list are an exception.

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

### Requirement: The credential words and their labels
The secret masking system SHALL read these words at the end of a name as credential words: `password`, `passwords`, `passwd`, `passphrase`, `pwd` and `pw` (`<masked-password>`), `token` and `bearer` (`<masked-token>`), `secret` (`<masked-secret>`), and `key` after `api`, `access`, `secret`, `private`, `signing` or `encryption` (`<masked-api-key>`). `OLDPWD`, `existingSecret` and `imagePullSecret` SHALL be no credential names.

#### Scenario: A word of each label
- **WHEN** secret masking processes `MYSQL_PWD=hunter2hunter2`, `VAULT_TOKEN=hunter2hunter2`, `APP_SECRET=hunter2hunter2` or `SIGNING_KEY=hunter2hunter2`
- **THEN** the result is `MYSQL_PWD=<masked-password>`, `VAULT_TOKEN=<masked-token>`, `APP_SECRET=<masked-secret>` or `SIGNING_KEY=<masked-api-key>`

#### Scenario: The plural and the short form of a password
- **WHEN** secret masking processes `{"passwords":["S3cr3tPwX"]}`, `{"pw":"S3cr3tPwX"}` or `DB_PW=S3cr3tPwX`
- **THEN** the result is `{"passwords":["<masked-password>"]}`, `{"pw":"<masked-password>"}` or `DB_PW=<masked-password>`

#### Scenario: A name with another word at its end
- **WHEN** secret masking processes `max_tokens=8192`, `password_file=/etc/app/passwd` or `existingSecret: postgres-credentials`
- **THEN** the text comes back unchanged

#### Scenario: A count of tokens and a list of the names of secrets
- **WHEN** secret masking processes `max_tokens: 4096`, `{"tokens": 1200}` or `{"secrets": ["RELEASE_APP_PRIVATE_KEY"]}`
- **THEN** the text comes back unchanged
