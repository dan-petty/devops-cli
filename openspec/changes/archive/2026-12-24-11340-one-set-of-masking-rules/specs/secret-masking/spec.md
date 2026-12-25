## ADDED Requirements

### Requirement: The value of a credential name is masked and the name stays
The secret masking system SHALL replace the value of a name that ends in a credential word, in data and code syntax. The separator is `:`, `=`, `:=` or `=>`, and the value has 8 characters or more. The rest of the text SHALL stay as written. The rule runs after all other rules, so the label of a known format and the result of the older rules stay.

#### Scenario: A name with a prefix
- **WHEN** secret masking processes `DB_PASSWORD=hunter2hunter2`, `PGPASSWORD=hunter2hunter2` or `dbPassword: hunter2hunter2`
- **THEN** the result is `DB_PASSWORD=<masked-password>`, `PGPASSWORD=<masked-password>` or `dbPassword: <masked-password>`

#### Scenario: A value with spaces in quote marks
- **WHEN** secret masking processes `DB_PASSWORD="correct horse battery" run`
- **THEN** the result is `DB_PASSWORD="<masked-password>" run`

#### Scenario: A value inside brackets, a query or a code span
- **WHEN** secret masking processes `{db_password: hunter2hunter2}`, `?db_password=hunter2hunter2&page=2` or a Markdown code span that holds `DB_PASSWORD=hunter2hunter2`
- **THEN** the closing bracket, the parameter `&page=2` and the backtick stay

#### Scenario: A value of a known format
- **WHEN** secret masking processes a name such as `GITHUB_TOKEN`, an equals sign and a GitHub token
- **THEN** the result is `GITHUB_TOKEN=<masked-github-token>`

### Requirement: The credential words and their labels
The secret masking system SHALL read these words at the end of a name as credential words: `password`, `passwd`, `passphrase` and `pwd` (`<masked-password>`), `token` and `bearer` (`<masked-token>`), `secret` (`<masked-secret>`), and `key` after `api`, `access`, `secret`, `private`, `signing` or `encryption` (`<masked-api-key>`). `OLDPWD`, `existingSecret` and `imagePullSecret` SHALL be no credential names.

#### Scenario: A word of each label
- **WHEN** secret masking processes `MYSQL_PWD=hunter2hunter2`, `VAULT_TOKEN=hunter2hunter2`, `APP_SECRET=hunter2hunter2` or `SIGNING_KEY=hunter2hunter2`
- **THEN** the result is `MYSQL_PWD=<masked-password>`, `VAULT_TOKEN=<masked-token>`, `APP_SECRET=<masked-secret>` or `SIGNING_KEY=<masked-api-key>`

#### Scenario: A name with another word at its end
- **WHEN** secret masking processes `max_tokens=8192`, `password_file=/etc/app/passwd` or `existingSecret: postgres-credentials`
- **THEN** the text comes back unchanged

### Requirement: The value of a key in quote marks is masked and JSON stays valid
The secret masking system SHALL apply the rule above to a key in quote marks, also in a JSON document inside a string of another one. The value SHALL end at the quote mark that opened it, or at the end of the outer string, and not at an escaped quote mark. A value with no quote marks, such as a number, SHALL get the quote marks of the key. A JSON document two strings deep SHALL stay valid, and the rule does not read its keys.

#### Scenario: A JSON document
- **WHEN** secret masking processes `{"password": "correct horse battery", "n": 1}`
- **THEN** the result is `{"password": "<masked-password>", "n": 1}`

#### Scenario: A JSON document inside a string
- **WHEN** secret masking processes `{"log": "{\"token\": \"hunter2hunter2\"}"}`
- **THEN** the result is `{"log": "{\"token\": \"<masked-token>\"}"}`

#### Scenario: A JSON document that a log cut inside a string
- **WHEN** secret masking processes `{"log": "{\"password\": \"hunter2hunter2", "user": "ada"}`
- **THEN** the result is `{"log": "{\"password\": \"<masked-password>", "user": "ada"}`

#### Scenario: A Python dictionary that a log cut inside a string
- **WHEN** secret masking processes `{"log": "{'password': 'hunter2hunter2", "note": "it's here"}`
- **THEN** the result is `{"log": "{'password': '<masked-password>", "note": "it's here"}`

#### Scenario: A JSON number under a password key
- **WHEN** secret masking processes `{"password": 1234567890}`
- **THEN** the result is `{"password": "<masked-password>"}`

### Requirement: A bare value in JSON text ends at the end of its line
In JSON text, the secret masking system SHALL end a value with no quote marks at the escape of a line break with white space, or a name and a separator, after it. A value in quote marks SHALL end at its closing mark. In a JSON document, the mark that ends a string SHALL open no value.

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

### Requirement: A reference stays after a credential name
The secret masking system SHALL leave the value of a credential name as written when it is a variable, a template, the output of a command, a placeholder, the mask of another tool, a path in lower case, or a call of a function. It SHALL leave an unquoted number after a `token` word. `==` SHALL be no separator.

#### Scenario: A reference
- **WHEN** secret masking processes `DB_PASSWORD=${DB_PASSWORD}`, `GH_TOKEN=$GITHUB_TOKEN`, `VAULT_TOKEN=<vault-token>`, `join_token: "{{ node_token['content'] | trim }}"`, `db_password = (sensitive value)` or `api_key: ***REDACTED***`
- **THEN** the text comes back unchanged

#### Scenario: A price and a comparison
- **WHEN** secret masking processes `cost_per_token: 0.00000125` or `if api_token==expected_token:`
- **THEN** the text comes back unchanged

### Requirement: The name of a Kubernetes Secret stays after a credential name
The secret masking system SHALL leave words of letters with hyphens between them as written after a `secret` or `key` word and a colon, and in the label `secret="..."` of a metric, which follows a `{` or a comma. After an equals sign that is no label, and after a key in quote marks, it SHALL mask such a value.

#### Scenario: A Kubernetes Secret
- **WHEN** secret masking processes `kube_secret_info{secret="devops-cli"}` or `secretKey: "admin-password"`
- **THEN** the text comes back unchanged

#### Scenario: A passphrase that looks like the name of a Secret
- **WHEN** secret masking processes `{"secret": "correct-horse-battery-staple"}` or `webhook_secret=correct-horse-battery`
- **THEN** the value is masked with `<masked-secret>`

### Requirement: A word of prose stays after a credential name
The secret masking system SHALL leave a plain word after a credential name and a colon as written. After a word that is not a password word, it SHALL also leave two or more words of letters joined with `_` or a dot, because they are the name of a program.

#### Scenario: A plain word and a name of a program
- **WHEN** secret masking processes `vault_token: unexpected status` or `api_key=self._api_key`
- **THEN** the text comes back unchanged

### Requirement: An unquoted expression in code stays after a credential name
In code syntax, the rule for credential names SHALL leave an unquoted name, dotted name, type, call or index as written. A shell script SHALL have data syntax, because an unquoted word in it is a literal value.

#### Scenario: A name in code
- **WHEN** secret masking processes `client(api_token=github_token)` or `api_token: SecretStr` with the syntax `python`
- **THEN** the text comes back unchanged

#### Scenario: A word in a shell script
- **WHEN** a review masks the line `DB_PASSWORD=correcthorse` of the file `script.sh`
- **THEN** the result is `DB_PASSWORD=<masked-password>`

### Requirement: The credential format of a service is masked with no name
The secret masking system SHALL mask a Slack token (`<masked-slack-token>`), a Google API key (`<masked-google-api-key>`), an npm access token (`<masked-npm-token>`) and a Grafana token (`<masked-grafana-token>`) by the format of the value. A word that only starts with the prefix of a format SHALL stay as written. In JSON text, a value directly after the escape of a line break (`\n`) SHALL be masked as at the start of a line.

#### Scenario: A value after a line break in a JSON string
- **WHEN** secret masking processes the JSON text `{"log": "started\nBearer Zq7XkP2mN9vR4tB8"}`
- **THEN** the result is `{"log": "started\nBearer <masked-token>"}`

#### Scenario: A word with the prefix of a format
- **WHEN** secret masking processes `npm_config_registry=https://registry.example.com` or `xoxo-the-happy-team`
- **THEN** the text comes back unchanged

### Requirement: The value of Basic authentication is masked
The secret masking system SHALL mask the value after the word `Basic` when the value is the Base64 form of a user name, a colon and a password. The password can be empty, and a log can cut the value at any place after the colon. A word of prose after `basic` SHALL stay as written.

#### Scenario: A header
- **WHEN** secret masking processes `Authorization: Basic dXNlcjpwdw==`
- **THEN** the result is `Authorization: Basic <masked-basic-credentials>`

#### Scenario: A sentence
- **WHEN** secret masking processes `The basic authentication scheme is documented`
- **THEN** the text comes back unchanged

### Requirement: A structural diff uses the rules of secret masking
`sanitize_diff_output` SHALL mask a diff with `mask_secrets` only. The module of the structural diff SHALL hold no list of masking rules.

#### Scenario: An assignment in a diff
- **WHEN** `sanitize_diff_output` processes `+ webhook_secret = "hunter2hunter2"`
- **THEN** the result is `+ webhook_secret = "<masked-secret>"`
