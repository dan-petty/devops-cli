## ADDED Requirements

### Requirement: A value in quote marks is masked to its closing mark
Each rule for a credential name SHALL mask a value in quote marks to its closing mark. White space, a comma, a semicolon and a mark of the other kind SHALL NOT end the value. An escaped mark, the apostrophe of YAML (`''`) and the apostrophe of a shell (`'\''`) SHALL be parts of the value.

#### Scenario: A value with a space or a comma in quote marks
- **WHEN** secret masking processes `password="Winter2024, invented" next`
- **THEN** the result is `password=<masked-password> next`

### Requirement: A value with no quote marks is masked to its end
White space, a quote mark, a comma and a semicolon SHALL end a value with no quote marks. The characters of Base64 and of URL encoding, such as `+`, `/`, `=`, `%` and `~`, SHALL NOT end it. In the rules for `client_secret`, `aws_secret_access_key` and `api_key`, a bracket, `|`, `&`, `<`, `>` and a backtick SHALL end the value too, and so SHALL the name of another credential. There, a mark such as `!` at the end MAY stay. The arguments of a call SHALL stay as written in these rules.

#### Scenario: A Base64 value
- **WHEN** secret masking processes `client_secret=Wq7Zt4Lm9Xc2Vb6Np1Rs+Kx83/Jd5== next`
- **THEN** the result is `client_secret=<masked-client-secret> next`

#### Scenario: The arguments of a call
- **WHEN** secret masking processes `client_secret=get_client_secret_from_vault(path)`
- **THEN** the arguments `(path)` stay in the text

### Requirement: A value with no closing mark takes no text of the next one
A log can cut the closing mark of a value. In the rules for `password`, `passwd`, `pwd`, `token`, `auth_token`, `client_secret` and `aws_secret_access_key`, a mark that ends the name or opens the value of another credential SHALL NOT close the value. In the same rules, the mask of a value in `'` SHALL NOT cross the end of the JSON string around it, at each depth of JSON.

#### Scenario: The next credential after a value that a log cut
- **WHEN** secret masking processes `password='Winter2024 cut, token='Kx83Jd52Qv'`
- **THEN** the result is `password=<masked-password> cut, token=<masked-token>`

#### Scenario: Two credentials in a query
- **WHEN** secret masking processes `password=Winter2024&token='Kx83Jd52Qv'`
- **THEN** both values are masked

#### Scenario: A value that a log cut inside a JSON string
- **WHEN** secret masking processes `{"q": "password='Winter2024 cut", "b": "it's here"}`
- **THEN** the result is `{"q": "password=<masked-password> cut", "b": "it's here"}`

### Requirement: A bearer token is masked whole
After the word `bearer` and a space, the secret masking system SHALL mask each character that RFC 6750 allows in a token: letters, digits, `-`, `.`, `_`, `~`, `+` and `/`, and `=` at the end. A number and `|` before the token SHALL be part of it. A text of 16 characters or more SHALL be a token when it holds a capital, a lower-case letter, and a digit, `+`, `~` or `=`. For other texts, the rule for a value after a keyword and a space SHALL decide.

#### Scenario: A Base64 token
- **WHEN** the text holds `Authorization: Bearer Wq7+Zt4Lm9Xc2Vb6/Np1Rs==`
- **THEN** the masker returns `Authorization: Bearer <masked-token>`

#### Scenario: Words after the keyword
- **WHEN** the text holds `a bearer authentication/authorization header`
- **THEN** the masker returns the text unchanged

## MODIFIED Requirements

### Requirement: A value in a pair of quote marks is masked with the pair
The secret masking system SHALL mask a credential value that a quote mark opened. It SHALL mask the value together with its opening quote mark and its closing quote mark of the same kind. This holds for the rules of the requirement above. When no mark of the same kind closes the value, a quote mark of the other kind SHALL stay in the text.

#### Scenario: A value in a pair of quote marks
- **WHEN** secret masking processes `token="AGJ4EXAMPLE1234567890" next` or `{"note": "set token='AGJ4EXAMPLE1234567890' now"}`
- **THEN** the result is `token=<masked-token> next` or `{"note": "set token=<masked-token> now"}`

#### Scenario: A closing quote mark of the other kind
- **WHEN** secret masking processes `token='AGJ4EXAMPLE1234567890" next`
- **THEN** the result is `token=<masked-token>" next`
