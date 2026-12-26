## MODIFIED Requirements

### Requirement: A value with no closing mark takes no text of the next one
A log can cut the closing mark of a value. After each credential name, a mark that ends the name or opens the value of another credential SHALL NOT close the value. In the rules for `password`, `passwd`, `pwd`, `token`, `auth_token`, `client_secret` and `aws_secret_access_key`, the mask of a value in `'` SHALL NOT cross the end of the JSON string around it, at each depth of JSON.

#### Scenario: The next credential after a value that a log cut
- **WHEN** secret masking processes `password='Winter2024 cut, token='Kx83Jd52Qv'`
- **THEN** the result is `password=<masked-password> cut, token=<masked-token>`

#### Scenario: Two credentials in a query
- **WHEN** secret masking processes `password=Winter2024&token='Kx83Jd52Qv'`
- **THEN** both values are masked

#### Scenario: A value that a log cut inside a JSON string
- **WHEN** secret masking processes `{"q": "password='Winter2024 cut", "b": "it's here"}`
- **THEN** the result is `{"q": "password=<masked-password> cut", "b": "it's here"}`

#### Scenario: The next credential after a cut value of another name
- **WHEN** secret masking processes `api_key='Winter2024 cut, my_secret='Kx83Jd52Qv'`
- **THEN** the result is `api_key='<masked-api-key>my_secret='<masked-secret>'`

#### Scenario: A whole value that holds a second name
- **WHEN** secret masking processes `{"api_key": "Winter2024 my_secret=", "n": 1}`
- **THEN** the result is `{"api_key": "<masked-api-key>", "n": 1}`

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
- **THEN** the result is `DB_PW='<masked-password>my_secret='<masked-secret>'`

#### Scenario: An array of names and passwords
- **WHEN** secret masking processes `'passwords' => ['db_password' => 'S3cr3tPwX', 'api_key' => 'An0therPw']`
- **THEN** the result is `'passwords' => ['db_password' => '<masked-password>', 'api_key' => '<masked-api-key>']`
