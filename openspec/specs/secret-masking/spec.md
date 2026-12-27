# secret-masking Specification

## Purpose
Masks credentials and secret patterns in source code excerpts, configuration files, and telemetry payloads based on syntactic context.

## Requirements

### Requirement: Syntax-aware secret masking
The secret masking system SHALL evaluate assignments against the syntax of the input text. It SHALL preserve unquoted code expressions in programming language files. It SHALL mask assigned credential values in data and configuration files. One exception exists. The requirement "A plain word after a credential keyword and a colon is left as written" states it.

#### Scenario: Unquoted expression in code syntax
- **WHEN** secret masking processes an unquoted right-hand side expression such as `password=cfg.db_password` with code syntax
- **THEN** the expression remains unmasked as written

#### Scenario: Dotted identifier in data syntax
- **WHEN** secret masking processes a dotted assignment such as `password=settings.Hunter22` with data syntax
- **THEN** the value is masked with `password=<masked-password>`

#### Scenario: Default masking syntax
- **WHEN** secret masking processes text without an explicit syntax argument
- **THEN** the text is processed using data syntax, and the exemption of unquoted code expressions does not apply

### Requirement: Token masking in bracketed boundaries
The secret masking system SHALL detect and mask GitHub tokens, Anthropic API keys, and OpenAI API keys when enclosed in angle brackets, while preserving short documentation placeholders.

#### Scenario: Real token inside angle brackets
- **WHEN** secret masking encounters `<ghs_...>` or `<sk-proj-...>` with valid token length
- **THEN** the token within the brackets is redacted with the corresponding masked token indicator

#### Scenario: Placeholder inside angle brackets
- **WHEN** secret masking encounters a shortened placeholder such as `<ghp_token>`
- **THEN** the text is left unmodified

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

### Requirement: The next line does not change how a line is masked
The secret masking system SHALL give a line the same result, whatever text comes after the line break (LF or CR) at its end, in data and code syntax. A check after a value reads only the rest of its own line.

#### Scenario: A credential line before a line that starts with a parenthesis
- **WHEN** secret masking processes the line `api_key: rotation_schedule_monthly_v2` and, on the next line or after a blank line, `(rotated monthly)`
- **THEN** the first line becomes `api_key=<masked-api-key>` and the line `(rotated monthly)` comes back unchanged

#### Scenario: A call on the same line
- **WHEN** secret masking processes `api_key = settings_mod.get_ai_api_key (st)`
- **THEN** the text comes back unchanged

### Requirement: A private host name is masked
`mask_private_hosts` SHALL replace each match of `PRIVATE_HOST_PATTERNS` in a text with `<masked-host>`: a name that ends in `.internal`, `.local`, `.lan`, `.corp` or `.home.arpa`, a private or loopback address, and `localhost`. It SHALL leave the rest of the text as it is.

#### Scenario: A host name and an address
- **WHEN** a text holds `https://db.corp.internal/x`, `127.0.0.1` and `localhost`
- **THEN** the result holds `https://<masked-host>/x`, `<masked-host>` and `<masked-host>`, and no other change

#### Scenario: A public host and a code name
- **WHEN** a text holds `example.com`, `198.51.100.7` and `config.local_value`
- **THEN** the result is the text as it was

### Requirement: A plain word after a credential keyword and a colon is left as written
The secret masking system SHALL leave a plain word as written when the word is an unquoted value after a colon. The colon follows `token`, `auth_token`, `password`, `passwd` or `pwd`. This holds in data and code syntax. A plain word has fewer than 24 characters. It has no digit, no `_`, `-` or `.`, and no capital after its first character. A full stop at its end is not part of it.

#### Scenario: A registry error that names a token
- **WHEN** secret masking processes `failed to fetch oauth token: unexpected status from GET request to https://ghcr.io/v2/x: 403 Forbidden`
- **THEN** the text comes back unchanged

#### Scenario: A prose word after a password colon
- **WHEN** secret masking processes `wrong password: authentication failed for the account`
- **THEN** the text comes back unchanged

#### Scenario: A word with a leading capital or a full stop
- **WHEN** secret masking processes `failed to refresh token: Unauthorized` or `the reason is the token: unexpected.`
- **THEN** the text comes back unchanged

#### Scenario: A credential after a colon
- **WHEN** secret masking processes `token: abc123def456ghi789` or `password: hunter2hunter2`
- **THEN** the result is `token=<masked-token>` or `password=<masked-password>`

### Requirement: An assignment keeps its value masked
The secret masking system SHALL mask the value of an assignment even when the value reads as a plain word. An assignment uses an equals sign, the operator `:=` or a quote mark before the value. The colon is the only separator that has the exception of a plain word.

#### Scenario: A plain word after an equals sign or in quotes
- **WHEN** secret masking processes `token=unexpected` or `password: "correcthorse"`
- **THEN** the result is `token=<masked-token>` or `password=<masked-password>`

#### Scenario: An assignment operator
- **WHEN** secret masking processes `password:=correcthorse`, `token:=abcdefg` or `token: =correcthorse`
- **THEN** the result is `password=<masked-password>` or `token=<masked-token>`

### Requirement: The user name of a URL is masked when the URL has no password
The secret masking system SHALL mask the user name of a URL that has a user name and no password, whatever the scheme. `redact_text` and `mask_secrets` SHALL show `<masked-user>` in place of the user name, in data and code syntax. `mask_uri_credentials` SHALL show `***`. The scheme, the host, the port, the path, the query and the fragment SHALL stay as written.

#### Scenario: A token used as the user name in a text
- **WHEN** secret masking processes `error calling http://tok_0123456789abcdef@example.com:11434/api/embed failed`
- **THEN** the result is `error calling http://<masked-user>@example.com:11434/api/embed failed`

#### Scenario: A harmless user name
- **WHEN** secret masking processes `ssh://git@example.com/org/repo.git`
- **THEN** the result is `ssh://<masked-user>@example.com/org/repo.git`

#### Scenario: A user name in a URL with an IPv6 host, a query and a fragment
- **WHEN** secret masking processes `http://tok123@[2001:db8::1]:11434/x?a=b#c`
- **THEN** the result is `http://<masked-user>@[2001:db8::1]:11434/x?a=b#c`

#### Scenario: One URI with a user name and no password
- **WHEN** `mask_uri_credentials` processes `https://tok_0123456789abcdef@example.com:11434/api/embed`
- **THEN** the result is `https://***@example.com:11434/api/embed`

### Requirement: A URL with no user name stays as written in a text
`redact_text` and `mask_secrets` SHALL leave a URL as written when it has no userinfo, when its user name is empty and it has no password, or when its only `@` is after the authority. `mask_uri_credentials` SHALL fail closed for a text that has an `@` but no userinfo, and SHALL return `<masked-url>`.

#### Scenario: An at sign in a query in a text
- **WHEN** `redact_text` processes `http://example.com:11434/p?email=a@example.com`
- **THEN** the text comes back unchanged

#### Scenario: An empty user name in a text
- **WHEN** `redact_text` processes `http://@example.com/x`
- **THEN** the text comes back unchanged

#### Scenario: An at sign and no userinfo in one URI
- **WHEN** `mask_uri_credentials` processes `http://@example.com/x` or `http://example.com:11434/p?email=a@example.com`
- **THEN** the result is `<masked-url>`

### Requirement: A URL with a user name and a password keeps its masking
The secret masking system SHALL mask both the user name and the password of a URL that has both. `redact_text` SHALL show `<masked-user>:<masked-password>`. `mask_uri_credentials` SHALL keep the user name and show `user:***`. A password with no user name SHALL become `***` in `mask_uri_credentials`.

#### Scenario: A user name and a password in a text
- **WHEN** secret masking processes `http://user:pw12345@example.com/x`
- **THEN** the result is `http://<masked-user>:<masked-password>@example.com/x`

#### Scenario: One URI with a user name and a password
- **WHEN** `mask_uri_credentials` processes `https://user:secret123@example.com:8443/api`
- **THEN** the result is `https://user:***@example.com:8443/api`

#### Scenario: One URI with a password and no user name
- **WHEN** `mask_uri_credentials` processes `http://:supersecretpass@example.com:8080/data`
- **THEN** the result is `http://***@example.com:8080/data`

### Requirement: A quote mark that did not open the value stays in the text
The secret masking system SHALL end the match of an assigned credential value before a quote mark when no quote mark opened the value. It SHALL leave that quote mark in the text. This holds for the rules of `token`, `auth_token`, `password`, `passwd`, `pwd`, `client_secret` and `aws_secret_access_key`, in data and code syntax. So the text of a JSON reply is still valid JSON after the mask replaces a secret inside one of its strings.

#### Scenario: A token in the query of a URL in a JSON string
- **WHEN** secret masking processes `{"download_url":"https://example.com/o/r/f.txt?token=AGJ4EXAMPLE1234567890","type":"file"}`
- **THEN** the result is `{"download_url":"https://example.com/o/r/f.txt?token=<masked-token>","type":"file"}`, and `json.loads` parses it

#### Scenario: Another credential keyword in the query of a URL in a JSON string
- **WHEN** secret masking processes a JSON string with `?password=hunter2hunter2`, `?client_secret=abcdefghij0123456789abcdefghij` or `?aws_secret_access_key=AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA` (40 letters)
- **THEN** the value becomes `password=<masked-password>`, `client_secret=<masked-client-secret>` or `aws_secret_access_key=<masked-aws-secret>`, the quote mark that closes the string stays, and `json.loads` parses the text

#### Scenario: A string in single quote marks
- **WHEN** secret masking processes `{'download_url':'https://example.com/f?token=AGJ4EXAMPLE1234567890','type':'file'}`
- **THEN** the result is `{'download_url':'https://example.com/f?token=<masked-token>','type':'file'}`

#### Scenario: A value with no quote mark
- **WHEN** secret masking processes `https://example.com/f?token=AGJ4EXAMPLE1234567890` or `token=AGJ4EXAMPLE1234567890 next`
- **THEN** the result is `https://example.com/f?token=<masked-token>` or `token=<masked-token> next`

#### Scenario: The reply of devops gh api
- **WHEN** `devops gh api repos/octo/private/contents/f.txt` prints a reply whose `download_url` holds `?token=AGJ4EXAMPLE1234567890`
- **THEN** the printed text parses as JSON, and its `download_url` ends with `?token=<masked-token>`

### Requirement: An escaped quote mark after a value stays escaped
The secret masking system SHALL end the match of a credential value before an escaped quote mark, `\"` or `\'`. It SHALL NOT split a double backslash. This holds for the rules of the requirement above. So the mask never leaves a quote mark with no escape in the text of a JSON string.

#### Scenario: A secret before an escaped quote mark in a JSON string
- **WHEN** secret masking processes the JSON text `{"body":"<a href=\"https://example.com/f?token=AGJ4EXAMPLE1234567890\">f</a>","n":1}`
- **THEN** the result is `{"body":"<a href=\"https://example.com/f?token=<masked-token>\">f</a>","n":1}`, and `json.loads` parses it

#### Scenario: A secret that ends in a double backslash in a JSON string
- **WHEN** secret masking processes the JSON text `{"url":"https://example.com/f?token=AGJ4EXAMPLE1234567890\\","n":1}`
- **THEN** the result is `{"url":"https://example.com/f?token=<masked-token>","n":1}`, and `json.loads` parses it

### Requirement: A value in a pair of quote marks is masked with the pair
The secret masking system SHALL mask a credential value that a quote mark opened. It SHALL mask the value together with its opening quote mark and its closing quote mark of the same kind. This holds for the rules of the requirement above. When no mark of the same kind closes the value, a quote mark of the other kind SHALL stay in the text.

#### Scenario: A value in a pair of quote marks
- **WHEN** secret masking processes `token="AGJ4EXAMPLE1234567890" next` or `{"note": "set token='AGJ4EXAMPLE1234567890' now"}`
- **THEN** the result is `token=<masked-token> next` or `{"note": "set token=<masked-token> now"}`

#### Scenario: A closing quote mark of the other kind
- **WHEN** secret masking processes `token='AGJ4EXAMPLE1234567890" next`
- **THEN** the result is `token=<masked-token>" next`

### Requirement: A lower-case name after a keyword is not a credential
The space-separated keyword rule SHALL mask the value after `token`, `bearer`, `secret`, `password` or `api_key` only when the value holds a digit, a dot, an internal capital, or 24 characters or more. A lower-case name with hyphens SHALL stay as written. The assignment forms SHALL keep the wider rule of `_mask_literal`.

#### Scenario: A Kubernetes object name
- **WHEN** the text holds `Secret devops-cli`
- **THEN** the masker returns the text unchanged

#### Scenario: A subcommand
- **WHEN** the text holds `token revoke-self`
- **THEN** the masker returns the text unchanged

#### Scenario: A token after a keyword
- **WHEN** the text holds `token abc123def456ghi789`
- **THEN** the masker returns `token <masked-token>`

#### Scenario: An assignment
- **WHEN** the text holds `auth_token: my-service-account`
- **THEN** the masker masks the value as the assignment form does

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

### Requirement: The value of a key in quote marks is masked and JSON stays valid
The secret masking system SHALL apply the rule above to a key in quote marks, also in a JSON document inside a string of another one. The value SHALL end at the quote mark that opened it, or at the end of the outer string, and not at an escaped quote mark. A value with no quote marks, such as a number, SHALL get the quote marks of the key. A JSON document SHALL stay valid at each depth of strings that holds it, and the keys of the document SHALL be read through nine strings.

#### Scenario: A JSON document
- **WHEN** secret masking processes a JSON document whose member is the key `password` and a value in quote marks, next to the member `n` with the number 1
- **THEN** the value under `password` is `<masked-password>` in quote marks, the member `n` keeps the number 1, and `json.loads` parses the result

#### Scenario: A JSON document inside a string
- **WHEN** secret masking processes a JSON document inside a string, whose key `token` holds a value in escaped quote marks
- **THEN** the value is `<masked-token>` in the escaped quote marks, the key `token` stays, and `json.loads` parses the text

#### Scenario: A JSON document that a log cut inside a string
- **WHEN** secret masking processes a JSON document inside a string whose member `password` has no closing quote mark, with the member `user` that holds `ada`
- **THEN** the value under `password` is `<masked-password>`, the member `user` keeps `ada`, and `json.loads` parses the outer text

#### Scenario: A Python dictionary that a log cut inside a string
- **WHEN** secret masking processes a JSON document inside a string whose text is a Python dictionary in single quote marks, cut inside the value under `password`, with a member `note` whose value has an apostrophe
- **THEN** the value under `password` is `<masked-password>`, the apostrophe of `note` stays, and `json.loads` parses the outer text

#### Scenario: A JSON number under a password key
- **WHEN** secret masking processes a JSON document whose member is the key `password` with the number 1234567890
- **THEN** the value under `password` is `<masked-password>` in quote marks, and `json.loads` parses the result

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

### Requirement: A reference stays after a credential name
The secret masking system SHALL leave the value of a credential name as written when it is a variable, a template, the output of a command, a placeholder, the mask of another tool, a path in lower case, or a call of a function. It SHALL leave an unquoted number after a `token` word. `==` SHALL be no separator.

#### Scenario: A reference
- **WHEN** secret masking processes `DB_PASSWORD=${DB_PASSWORD}`, `GH_TOKEN=$GITHUB_TOKEN`, `VAULT_TOKEN=<vault-token>`, `join_token: "{{ node_token['content'] | trim }}"`, `db_password = (sensitive value)` or `api_key: ***REDACTED***`
- **THEN** the text comes back unchanged

#### Scenario: A price and a comparison
- **WHEN** secret masking processes `cost_per_token: 0.00000125` or `if api_token==expected_token:`
- **THEN** the text comes back unchanged

### Requirement: The host mask reads a word one time
`mask_private_hosts` SHALL need a time that grows with the length of the text, also for one long word of letters, digits, dots, hyphens and underscores. The mask of a private host name SHALL start at the first character of its word, so no part of the name stays in the text. A text with only dots and hyphens before the last part names no host and SHALL stay.

#### Scenario: A word of 400 KB
- **WHEN** a test masks a word of 400 KB that repeats `a.`, `a-`, `00-`, `_`, `.` or `-.` and holds no private host
- **THEN** the text comes back as it was, before the limit of pytest-timeout

#### Scenario: A name after another character
- **WHEN** a test masks a private host name after `-`, `--`, `.`, `_`, `a.b-` or a letter outside ASCII
- **THEN** no part of the name stays in the text

#### Scenario: A relative import
- **WHEN** a test masks `from ..local import x`, `...internal` or `ls -.local/bin`
- **THEN** the text comes back as it was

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

### Requirement: The mark of a JSON key opens no value
After a credential name and a separator, the secret masking system SHALL take a quote mark as the end of a JSON key when a colon and a whole JSON item follow the mark. The item after such a key SHALL stay as written. When the character after the colon is no white space and starts no such item, the mark SHALL open a value, also when the value has no closing mark.

#### Scenario: A JSON key that ends with a separator
- **WHEN** secret masking processes `{"token=":[1735000000],"user":"ada"}`
- **THEN** the text comes back unchanged

#### Scenario: A value that starts with a colon
- **WHEN** secret masking processes `password=":hunter2 hunter2hunter2"`
- **THEN** the result is `password="<masked-password>"`

#### Scenario: A value with no closing mark
- **WHEN** secret masking processes `password=":hunter2hunter2`
- **THEN** the result is `password="<masked-password>`

### Requirement: The quote mark that ends a string ends the URL in it
`redact_text` SHALL end a URL at the quote mark that ends the string with the URL, and SHALL keep the mark and the text after it. The mark can have the backslashes of a JSON document inside a string of another one. The text after the mark goes up to the next white space or the next URL. When it holds an `@`, or a credential name with a value that no rule masks, `redact_text` SHALL read it as a part of the URL, so no secret in it becomes visible.

#### Scenario: A URL at the end of a JSON list
- **WHEN** secret masking processes `{"urls": ["http://user:pw12345@example.com:11434"], "n": 1}`
- **THEN** the result is `{"urls": ["http://<masked-user>:<masked-password>@example.com:11434"], "n": 1}`

#### Scenario: A list with no white space
- **WHEN** secret masking processes `{"args":["--url=http://user:pw12345@[2001:db8::1]"],"n":1}`
- **THEN** the result is `{"args":["--url=http://<masked-user>:<masked-password>@[2001:db8::1]"],"n":1}`

#### Scenario: A URL that the parser does not read
- **WHEN** secret masking processes `["mysql://root:pa/ss@example.com/x"]`
- **THEN** the result is `["<masked-url>"]`

#### Scenario: A password with no scheme after the URL
- **WHEN** secret masking processes `{"urls":["http://example.com:11434"],"dsn":"ada:hunter2hunter2@example.com"}`
- **THEN** the result does not hold `hunter2hunter2`

#### Scenario: A short password after the URL
- **WHEN** secret masking processes `{"urls":["http://user:pw12345@example.com"],"db_password":"hunter2"}`
- **THEN** the result does not hold `hunter2`

### Requirement: The mask of an API key takes only the pair of marks around the value
After `api_key`, `access_token`, `bearer_token` or `auth_token`, the secret masking system SHALL remove a quote mark after a value of 16 characters or more only when a mark of the same kind opened the value. A mark of the other kind SHALL stay in the text, and the value SHALL be masked.

#### Scenario: A value that a log cut inside a JSON string
- **WHEN** secret masking processes `{"x": "api_key='a1B2c3D4a1B2c3D4a1B2c3D4", "n": 1}`
- **THEN** the result is `{"x": "api_key=<masked-api-key>", "n": 1}`, and `json.loads` parses it

#### Scenario: A value in a pair of marks
- **WHEN** secret masking processes `api_key='a1B2c3D4a1B2c3D4a1B2c3D4' next`
- **THEN** the result is `api_key=<masked-api-key> next`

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

### Requirement: A bearer token is masked whole
After the word `bearer` and a space, the secret masking system SHALL mask each character that RFC 6750 allows in a token: letters, digits, `-`, `.`, `_`, `~`, `+` and `/`, and `=` at the end. A number and `|` before the token SHALL be part of it. A text of 16 characters or more SHALL be a token when it holds a capital, a lower-case letter, and a digit, `+`, `~` or `=`. For other texts, the rule for a value after a keyword and a space SHALL decide.

#### Scenario: A Base64 token
- **WHEN** the text holds `Authorization: Bearer Wq7+Zt4Lm9Xc2Vb6/Np1Rs==`
- **THEN** the masker returns `Authorization: Bearer <masked-token>`

#### Scenario: Words after the keyword
- **WHEN** the text holds `a bearer authentication/authorization header`
- **THEN** the masker returns the text unchanged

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
- **THEN** the result is `DB_PW='<masked-password>my_secret='<masked-secret>'`

#### Scenario: An array of names and passwords
- **WHEN** secret masking processes `'passwords' => ['db_password' => 'S3cr3tPwX', 'api_key' => 'An0therPw']`
- **THEN** the result is `'passwords' => ['db_password' => '<masked-password>', 'api_key' => '<masked-api-key>']`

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

### Requirement: A JSON document inside two or more strings is masked
The secret masking system SHALL read the keys of a JSON document that two or more strings hold, or whose quote marks are written as `\u0022` in one string or more. It SHALL decode each string that can hold such a document, at most eight strings deep, mask the deepest text first with the rules above, and encode a changed text as a JSON string again. It SHALL decode no string of a text that has no `\u0022` and no quote mark with 3, 7, 11 or more backslashes before it.

#### Scenario: A credential at each depth from 0 through 4
- **WHEN** secret masking processes, for each of the four names, a JSON document that holds that name with a value and the member `user` with `alice`, inside the member `body` of another JSON document zero through four times deep
- **THEN** each value is masked with the label of its name, being one of `<masked-password>`, `<masked-token>`, `<masked-api-key>` and `<masked-secret>`, `json.loads` parses the outer text and each `body` string that it holds, and the member `user` keeps the value `alice`

#### Scenario: Quote marks written as a unicode escape
- **WHEN** secret masking processes a JSON document with a credential inside one through four strings, and each quote mark in a string is written as `\u0022`
- **THEN** the credential is masked with the label of its name, and `json.loads` parses the outer text and each string that holds a document

#### Scenario: A second credential in the same document
- **WHEN** secret masking processes a JSON document with a value under `password` and a member that holds an `export` line with a short value in quote marks, inside zero through seven strings
- **THEN** the value under `password` is masked, and `json.loads` parses the outer text and each string that holds a document

#### Scenario: A second run of the mask changes nothing
- **WHEN** a second call of secret masking processes each masked document of depths 0 through 4
- **THEN** its result equals the text that the first call gave

#### Scenario: A log with no deep escape makes no JSON parse
- **WHEN** secret masking processes a log of JSON lines at depths 0 and 1 while a spy wraps `json.loads`
- **THEN** the spy records zero calls

### Requirement: The decode of a nested string shows no part of a masked value
Before the secret masking system decodes a JSON string that holds text, it SHALL mask that string as it is written. When the string holds a JSON object or a JSON array, the system SHALL decode it first and SHALL keep the quote marks inside its strings as escapes.

#### Scenario: A password with a quote mark in a log of .NET
- **WHEN** secret masking processes a JSON string that writes quote marks as `\u0022` and `\u0027`, and that holds a connection string whose password has a quote mark between two parts, beside a letter, a symbol or a second quote mark
- **THEN** no part of the password stays, the text after the password stays, and `json.loads` parses the result

#### Scenario: A password with a quote mark in a nested document
- **WHEN** secret masking processes such a connection string in a JSON document inside one or two strings, and at least one string around the document writes quote marks as `\u0022`
- **THEN** no part of the password stays, and `json.loads` parses the outer text and each string that holds a document

### Requirement: A stray quote mark affects one line only
The secret masking system SHALL end the search for the string of a nested JSON document at the end of the line.

#### Scenario: A line with one quote mark before lines of JSON
- **WHEN** secret masking processes a line with one quote mark, and then lines that each hold a nested JSON document with a credential
- **THEN** each of these lines is masked as it is masked alone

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
