# project-brain/gate Specification

## Purpose

Defines the offline privacy, secret, injection, and action gate (`src/devops_cli/roadmap/brain_gate.py`) and `devops brain gate` CLI command shared by every project-brain write across workstation, job, and curator origins.

## Requirements

### Requirement: The gate refuses a secret, an email address, the exact value of a secret of the calling process, and a high-entropy token
For every origin, `gate_text` SHALL refuse text matching `find_secret` (`secret`), holding a non-empty `CREDENTIALS` environment variable value (`secret_value`), holding a non-hex/non-UUID run of at least 32 `[A-Za-z0-9_+/=-]` characters with Shannon entropy at least 4.5 bits/char (`entropy`), or holding an email address (`email`).

#### Scenario: Universal refusals and safe boundaries
- **WHEN** `gate_text` evaluates a pattern secret, a process credential value, a 43-character base64url token of the shape that `secrets.token_urlsafe(32)` returns, an email address, an empty credential variable, a 40-char hex SHA, and a UUID
- **THEN** the first four refuse with `secret`, `secret_value`, `entropy`, and `email`, while the empty credential, hex SHA, and UUID pass

### Requirement: The link of a run has the entropy of its slug only
In a line that is the link `run:<name>` and nothing more, with the full name of a stage run or of an implement run, the entropy rule SHALL read the slug of the repository only: the number and the hash of the name hold no text. Each other rule SHALL read the whole line.

#### Scenario: Name of a run
- **WHEN** a line is `run:` and a name that `unit_name` with an attempt or `adhoc_name` of the implement run makes, for 200 items of `github-workflows`
- **THEN** the gate refuses none of them

#### Scenario: Secret that looks like the name of a run
- **WHEN** a secret is in the place of the slug or of the hash of such a name, after it, beside it or in the next line, or the name is a part of a sentence
- **THEN** the gate refuses the text with `entropy`

### Requirement: The gate runs the prompt-injection scanner on every origin
`gate_text` SHALL invoke `scan_injection_text` on every origin (`workstation`, `job`, and `curator`).

#### Scenario: Scanner runs across origins
- **WHEN** `gate_text` receives a prompt-injection phrase under `job`, `workstation`, and `curator`
- **THEN** every origin detects the finding

### Requirement: An injection finding refuses a job record and keeps any other entry out of every digest
When `scan_injection_text` reports a finding, `gate_text` SHALL refuse `job` records with `injection` and SHALL set `injection=True` without refusing `workstation` or `curator` records.

#### Scenario: Origin-specific injection handling
- **WHEN** `gate_text` evaluates an injection phrase for `job` and for `workstation`
- **THEN** `job` returns `refused="injection"` and `workstation` returns `refused=None` with `injection=True`

### Requirement: Action text refuses a job record and keeps any other entry out of job digests
A fenced shell block, a line starting with `$ `, `<!`, or a URL whose host is not in `roadmap.brain.url_hosts` SHALL refuse `job` records with `action` and SHALL set `action=True` on `workstation` and `curator` records.

#### Scenario: Action forms and allowed URL host
- **WHEN** `gate_text` evaluates each action form and a URL whose host is in `roadmap.brain.url_hosts`
- **THEN** each action form refuses `job` and marks `workstation`, while the allowed URL passes without `action`

### Requirement: A private host, a private gitleaks rule, a device path, a bypass address or a private source makes an entry private
`gate_text` SHALL add `private_host`, `private_rule:<id>`, `local-network-name`, `device-path`, `bypass_ip`, and `private_source` to `private_rules` when matched, and SHALL NOT mark a plain repository name alone as private.

#### Scenario: Private labels and repository name boundary
- **WHEN** `gate_text` evaluates private host/rule/device/bypass inputs, `private_source=True`, and a text naming only `dan-petty/homelab`
- **THEN** each private input sets its label and the repository name alone yields empty `private_rules`

### Requirement: An address that cannot be read is an action text
A web address that the URL parser refuses SHALL count as a URL whose host is not in `roadmap.brain.url_hosts`, and `gate_text` SHALL raise no error for it.

#### Scenario: A placeholder in the place of the host
- **WHEN** `gate_text` evaluates a text with `https://[your-host]:80`
- **THEN** it refuses a `job` record with `action` and sets `action=True` on a `workstation` record

### Requirement: A public IP literal in job text makes the entry private
For `job` origin only, `gate_text` SHALL add `public_ip` to `private_rules` for a global IP literal and SHALL NOT add it for RFC 5737 documentation addresses.

#### Scenario: Global IP vs RFC 5737 address
- **WHEN** `gate_text` evaluates `8.8.8.8` and `192.0.2.10` with origin `job`
- **THEN** `8.8.8.8` adds `public_ip` and `192.0.2.10` does not

### Requirement: The security class makes an entry private and keeps it out of public intake
A `GHSA-` or `CVE-` identifier or the words `advisory`, `vulnerability`, `exploit`, or `bypass` SHALL set `security=True` and add `security` to `private_rules`.

#### Scenario: Security terms trigger security class
- **WHEN** `gate_text` evaluates text naming a `GHSA-` id or the word `advisory`
- **THEN** the result has `security=True` and `"security"` in `private_rules`

### Requirement: The gate loads its patterns from gitleaks TOML files and compiles each rule
The gate SHALL package `.gitleaks.toml` as `devops_cli/data/gitleaks.toml` in the wheel, compile every rule and regex allowlist from public and private TOML files with Python `re`, and cache compiled private rules per file version.

#### Scenario: Packaged wheel and compiled rules
- **WHEN** `uv build --wheel` builds the distribution and tests load public and fixture private rules
- **THEN** the wheel contains `devops_cli/data/gitleaks.toml` and every rule compiles and matches its positive example while excluding its allowlisted non-example

### Requirement: A missing or empty private rule file blocks public promotion
When the private rule file of the gate is missing, empty or invalid, or when neither the setting nor the hook names one, `gate_text` SHALL set `public_allowed=False` without refusing the write.

#### Scenario: Missing or empty private rule file
- **WHEN** `gate_text` runs with a missing, empty or invalid `private_rules_path`, and with no value where the hook has no file
- **THEN** `refused` is `None` and `public_allowed` is `False`

### Requirement: A refusal names its rule and never the value
The gate result, CLI output, and logs SHALL report only rule labels and marks and MUST NEVER include the matched secret value or input text.

#### Scenario: Secret sample absent from result and logs
- **WHEN** a secret triggers a refusal under `caplog`
- **THEN** the result names `"secret"` and neither the result nor any log record holds the secret sample

### Requirement: devops brain gate checks a text and makes no request
`devops brain gate --stdin` SHALL open no socket connection, print labels and marks (plain or `--json`), exit 1 on a refusal, and exit 0 otherwise.

#### Scenario: Zero-network CLI invocation
- **WHEN** `devops brain gate --stdin` runs with `socket.socket.connect` patched to raise on clean and refused inputs
- **THEN** no socket connects, clean input exits 0, and refused input exits 1

### Requirement: The gate reads the rule file of the hook when the setting has no value
When `roadmap.brain.private_rules_path` has no value, `gate_text` SHALL read the private rule file that the hook `gitleaks-domain` reads. When the setting has a value, the gate SHALL read that file only, also when it is missing. The lookup SHALL start no process and make no request.

#### Scenario: No setting
- **WHEN** the setting has no value, `.data/gitleaks/domain.toml` of the checkout has a rule for `example.org`, and a session of a public repository writes a text with `grafana.example.org`
- **THEN** the write holds `private_source`

#### Scenario: Setting on another file
- **WHEN** the setting names another file with a rule for `example.net`
- **THEN** a text with `grafana.example.org` has no private label, and one with `grafana.example.net` has one

#### Scenario: Setting on a missing file
- **WHEN** the setting names a file that does not exist and the file of the hook has a rule
- **THEN** the gate gives no private label for a match of that rule, and `public_allowed` is false

### Requirement: A private rule file with extend.path blocks public promotion and keeps its own rules
When the private rule file has a non-empty `extend.path`, `load_private_rules` SHALL return `public_allowed=False` and SHALL keep the rules of that file in use. The gate SHALL NOT read the file that `extend.path` names.

#### Scenario: Private rule file with extend.path
- **WHEN** `load_private_rules` reads a TOML file that holds `[extend]` with `path = 'far.toml'` and one own rule
- **THEN** it returns `public_allowed=False` and the own rule, and `gate_text` with that file sets `private_rule:<id>` for the own rule on a matching text and sets no label for a rule of `far.toml`

### Requirement: A private rule file with extend.useDefault stays allowed
A private rule file that sets `extend.useDefault = true` and holds a valid rule SHALL return `public_allowed=True` and SHALL keep its rules in use.

#### Scenario: Private rule file with useDefault
- **WHEN** `load_private_rules` reads a TOML file that sets `extend.useDefault = true` and holds one valid rule
- **THEN** it returns `public_allowed=True`, and `gate_text` with that file gives no private label and `public_allowed=True` for a clean text

### Requirement: The gate reads every key of a private rule file in any letter case
`load_private_rules` SHALL read the keys `rules`, `id`, `regex`, `secretGroup`, `allowlists`, `regexes`, `extend` and `path` of the private rule file in any letter case. A file that names one of these keys in another case SHALL give the same compiled rule and the same `public_allowed` mark as the same file with the keys in lower case. When one table of the file names a key in two cases, `load_private_rules` SHALL return `public_allowed=False` and SHALL keep the compiled rules in use.

#### Scenario: Second rule with `Regex`
- **WHEN** `load_private_rules` reads a file with rule `own` (`regex = 'zzz'`) and rule `second` with `Regex = 'example[.]org'`
- **THEN** the returned rules are `own` and `second`, and the pattern of `second` matches `x.example.org`

#### Scenario: Second rule with `ID`
- **WHEN** `load_private_rules` reads a file with rule `own` and a rule with `ID = 'second'` and `regex = 'example[.]org'`
- **THEN** the returned rules are `own` and `second`, and `public_allowed` is true

#### Scenario: `[[Rules]]` array
- **WHEN** `load_private_rules` reads a file with `[[Rules]]`, `id = 'own'` and `regex = 'zzz'`
- **THEN** the returned rules hold `own`, and `public_allowed` is true

#### Scenario: `[Extend]` with `path`
- **WHEN** `load_private_rules` reads a file with `[Extend]`, `path = 'far.toml'` and one valid rule
- **THEN** it returns the valid rule and `public_allowed=False`

#### Scenario: `[extend]` with `Path`
- **WHEN** `load_private_rules` reads a file with `[extend]`, `Path = 'far.toml'` and one valid rule
- **THEN** it returns the valid rule and `public_allowed=False`

#### Scenario: One key named in two cases
- **WHEN** `load_private_rules` reads a file with one rule that holds `id = 'own'`, `Regex = 'example[.]org'` and then `regex = 'zzz'`
- **THEN** it returns one rule with the id `own` and `public_allowed=False`, also on a second read of the file

### Requirement: A rule file with keys in the usual case gives the same result
A private rule file whose keys use the usual gitleaks case, among them `useDefault`, `secretGroup` and `regexTarget`, SHALL give the same compiled rules and the same `public_allowed` mark as before.

#### Scenario: Rule file with usual-case keys
- **WHEN** `load_private_rules` reads a file with `[extend]` `useDefault = true`, and `[[rules]]` with `id = 'own'`, `regex = 'zzz'`, `secretGroup = 1` and `regexTarget = 'secret'`
- **THEN** it returns `own` with pattern `zzz` and `secret_group` 1, and `public_allowed` is true

### Requirement: The gate applies an AND allowlist only when every condition matches
The gate SHALL read the `condition` key of a rule allowlist in any letter case and SHALL treat an absent `condition` as `or`. Under `condition = 'or'`, a rule match SHALL be excluded when one condition of the allowlist matches. Under `condition = 'and'`, a rule match SHALL be excluded only when every condition of the allowlist that holds a non-empty list matches. An empty list SHALL count as no condition.

#### Scenario: AND allowlist with an unmatched stopword
- **WHEN** a test calls `gate_text` with the text `x foo-bar1 y` and a private rule file whose rule has `regex = 'foo-(bar[0-9])'` and an allowlist with `condition = 'AND'`, `regexes = ['bar1']` and `stopwords = ['other']`
- **THEN** `private_rules` contains `private_rule:<id>` of that rule

#### Scenario: AND allowlist with every condition matching
- **WHEN** a test calls `gate_text` with the text `x foo-bar1 y` and a private rule file whose rule has the allowlist with `condition = 'AND'`, `regexes = ['bar1']` and `stopwords = ['bar']`
- **THEN** `private_rules` holds no label of that rule

#### Scenario: OR allowlist with one condition matching
- **WHEN** a test calls `gate_text` with the text `x foo-bar1 y` and a private rule file whose rule has an allowlist with `regexes = ['zzz']` and `stopwords = ['bar']`, with and without `condition = 'OR'`
- **THEN** `private_rules` holds no label of that rule

#### Scenario: AND allowlist with an empty regexes list
- **WHEN** a test calls `gate_text` with the text `x foo-bar1 y` and a private rule file whose rule has an allowlist with `condition = 'AND'`, `regexes = []` and `stopwords = ['bar']`
- **THEN** `private_rules` holds no label of that rule

### Requirement: The gate omits an allowlist with a condition it cannot evaluate for plain text
The gate SHALL leave out a rule allowlist whose `paths` or `commits` list is not empty, and SHALL keep the other allowlists of the rule in use. The gate SHALL leave an allowlist whose `paths` or `commits` list is empty in use.

#### Scenario: AND allowlist with paths
- **WHEN** a test calls `gate_text` with the text `x foo-bar1 y` and a private rule file whose rule has an allowlist with `condition = 'AND'`, `regexes = ['bar1']` and `paths = ['nowhere']`
- **THEN** `private_rules` contains `private_rule:<id>` of that rule

#### Scenario: OR allowlist with a matching regex and paths
- **WHEN** a test calls `gate_text` with the text `x foo-bar1 y` and a private rule file whose rule has an allowlist with `regexes = ['bar1']` and `paths = ['nowhere']`
- **THEN** `private_rules` contains `private_rule:<id>` of that rule

#### Scenario: Allowlist with commits
- **WHEN** a test calls `gate_text` with the text `x foo-bar1 y` and a private rule file whose rule has an allowlist with `regexes = ['bar1']` and `commits = ['abc']`
- **THEN** `private_rules` contains `private_rule:<id>` of that rule

#### Scenario: Paths allowlist beside a regex allowlist
- **WHEN** a test calls `gate_text` with the text `x foo-bar1 y` and a private rule file whose rule has two allowlists, one with `regexes = ['bar1']` and one with `paths = ['nowhere']`
- **THEN** `private_rules` holds no label of that rule

#### Scenario: Empty paths list
- **WHEN** a test calls `gate_text` with the text `x foo-bar1 y` and a private rule file whose rule has an allowlist with `condition = 'AND'`, `regexes = ['bar1']` and `paths = []`
- **THEN** `private_rules` holds no label of that rule

### Requirement: The gate tests an allowlist stopword against the secret candidate
The gate SHALL test a stopword as a literal and case-insensitive substring of the secret candidate of the rule match: the `secretGroup` capture, or, with no `secretGroup` or with 0, the first group that is not empty, else the full match. An empty stopword SHALL match nothing, and a list of empty stopwords SHALL count as a condition. The gate SHALL test a stopword against the secret candidate whatever `regexTarget` the allowlist names.

#### Scenario: Stopword in another letter case
- **WHEN** a test calls `gate_text` with the text `x foo-bar1 y` and a private rule file whose rule has an allowlist with `stopwords = ['BAR1']`
- **THEN** `private_rules` holds no label of that rule

#### Scenario: Stopword of the match outside the secret candidate
- **WHEN** a test calls `gate_text` with the text `x foo-bar1 y` and a private rule file whose rule has `secretGroup = 1` and an allowlist with `regexTarget = 'match'` and `stopwords = ['foo']`
- **THEN** `private_rules` contains `private_rule:<id>` of that rule

#### Scenario: Stopword outside the group of a rule with no secretGroup
- **WHEN** a test calls `gate_text` with the text `x foo-bar1 y` and a private rule file whose rule has `regex = 'foo-(bar[0-9])'`, no `secretGroup` and an allowlist with `stopwords = ['foo']`
- **THEN** `private_rules` contains `private_rule:<id>` of that rule

#### Scenario: AND allowlist with only an empty stopword
- **WHEN** a test calls `gate_text` with the same text and rule, and an allowlist with `condition = 'AND'`, `regexes = ['bar1']` and `stopwords = ['']`
- **THEN** `private_rules` contains `private_rule:<id>` of that rule

#### Scenario: Stopword that the candidate holds
- **WHEN** a test calls `gate_text` with the text `x foo-bar1 y` and a private rule file whose rule has `secretGroup = 1` and an allowlist with `regexTarget = 'match'` and `stopwords = ['bar']`
- **THEN** `private_rules` holds no label of that rule

### Requirement: The gate applies an allowlist regex to the secret candidate by default
The gate SHALL test the regexes of a rule allowlist against the secret candidate when `regexTarget` is absent or `secret`, against the full rule match when `regexTarget = 'match'`, and against the line of the match when `regexTarget = 'line'`. The `secretGroup` of the rule SHALL NOT narrow the target of `match` or of `line`.

#### Scenario: regexTarget match with secretGroup
- **WHEN** a test calls `gate_text` with the text `x foo-bar1 y` and a private rule file whose rule has `regex = 'foo-(bar[0-9])'`, `secretGroup = 1` and an allowlist with `regexTarget = 'match'` and `regexes = ['^bar1$']`
- **THEN** `private_rules` contains `private_rule:<id>` of that rule

#### Scenario: regexTarget match on the full match
- **WHEN** a test calls `gate_text` with the same text and rule, with `regexTarget = 'match'` and `regexes = ['^foo-bar1$']`
- **THEN** `private_rules` holds no label of that rule

#### Scenario: The secret candidate with and without regexTarget
- **WHEN** a test calls `gate_text` with the same text and rule, with `regexes = ['^bar1$']` and with `regexTarget = 'secret'`
- **THEN** `private_rules` holds no label of that rule

### Requirement: The gate tests a line-target allowlist regex on the line of the rule match
The gate SHALL test a regex of an allowlist with `regexTarget = 'line'` against the text of the line or lines that the rule match touches. When the match does not start on the first line of the text, the target SHALL start with the newline that ends the line before it, as in `gitleaks dir` and `gitleaks stdin` 8.30.1. A match that starts with a newline SHALL start on the line after that newline.

#### Scenario: regexTarget line with secretGroup
- **WHEN** a test calls `gate_text` with the text `x foo-bar1 y` and a private rule file whose rule has `regex = 'foo-(bar[0-9])'`, `secretGroup = 1` and an allowlist with `regexTarget = 'line'` and `regexes = ['^bar1$']`
- **THEN** `private_rules` contains `private_rule:<id>` of that rule

#### Scenario: Line regex on a one-line text
- **WHEN** a test calls `gate_text` with the text `x foo-bar1 y` and a private rule file whose rule has an allowlist with `regexTarget = 'line'` and `regexes = ['^x foo-bar1 y$']`
- **THEN** `private_rules` holds no label of that rule

#### Scenario: Line regex on a later line of a text
- **WHEN** a test calls `gate_text` with the text `first\nx foo-bar1 y\nlast\n` and a private rule file whose rule has the same allowlist with `regexes = ['^x foo-bar1 y$']`
- **THEN** `private_rules` contains `private_rule:<id>` of that rule

#### Scenario: Line regex with the newline of the line before
- **WHEN** a test calls `gate_text` with the same text and rule, with a regex of `^` then the newline then `x foo-bar1 y` then `$`
- **THEN** `private_rules` holds no label of that rule

#### Scenario: Match that starts with the newline of the line before
- **WHEN** a test calls `gate_text` with the text `allowed here\nexample.test is private\n`, a rule whose regex takes the character before `example.test` into the match, and an allowlist with `regexTarget = 'line'` and `regexes = ['allowed']`
- **THEN** `private_rules` contains `private_rule:<id>` of that rule

### Requirement: An allowlist that is not valid makes the rule file invalid
When a rule allowlist of the private rule file holds a `condition` outside `and` and `or`, a `regexTarget` outside `match`, `line` and `secret` in lower case, no non-empty list among `regexes`, `stopwords`, `paths` and `commits`, or a value of one of these four keys that is no list of strings, `load_private_rules` SHALL return no rule and `public_allowed=False`.

#### Scenario: Unknown allowlist condition
- **WHEN** a test calls `load_private_rules` and `gate_text` with a private rule file whose rule has an allowlist with `condition = 'XOR'` and `regexes = ['bar1']`
- **THEN** the rules are empty, `public_allowed` is false, and `gate_text` on `x foo-bar1 y` holds no label of that rule

#### Scenario: Unknown regexTarget
- **WHEN** a test calls `load_private_rules` with a private rule file whose rule has an allowlist with `regexTarget = 'bogus'` and `regexes = ['bar1']`
- **THEN** the rules are empty and `public_allowed` is false

#### Scenario: Text in place of a list
- **WHEN** a test calls `load_private_rules` with a private rule file whose rule has an allowlist with `condition = 'AND'`, `regexes = ['bar1']` and `paths = 'nowhere'`
- **THEN** the rules are empty and `public_allowed` is false

#### Scenario: Allowlist with no condition
- **WHEN** a test calls `load_private_rules` with a private rule file whose rule has an allowlist that holds only `description` and `condition = 'OR'`
- **THEN** the rules are empty and `public_allowed` is false

#### Scenario: Regex that does not compile next to paths
- **WHEN** a test calls `load_private_rules` with a private rule file whose rule has an allowlist with `paths = ['nowhere']` and `regexes = ['[']`
- **THEN** the rules are empty and `public_allowed` is false

### Requirement: A secretGroup that the regex lacks makes the rule file invalid
When the `secretGroup` of a rule of the private rule file is negative or over the number of groups of its regex, `load_private_rules` SHALL return no rule and `public_allowed=False`.

#### Scenario: secretGroup over the number of groups
- **WHEN** a test calls `load_private_rules` with a private rule file whose rule has `regex = 'foo-(bar[0-9])'` and `secretGroup = 2`
- **THEN** the rules are empty and `public_allowed` is false

### Requirement: A regex-only allowlist still excludes the rule match
The gate SHALL exclude a rule match when an allowlist holds `regexes` only and one regex searches the secret candidate.

#### Scenario: Regex-only allowlist
- **WHEN** a test calls `gate_text` with the text `x foo-bar1 y` and a private rule file whose rule has an allowlist with `regexes = ['bar1']`
- **THEN** `private_rules` holds no label of that rule, and `public_allowed` is true

### Requirement: The packaged public rules give the same result after the gate reads the new allowlist keys
`load_gitleaks_rules` SHALL compile the packaged `.gitleaks.toml` with the same rules as before the change, and `gate_text` SHALL give the same public rule labels for the cases of `test_gitleaks_rules_compile_and_match_examples_and_non_examples`. The `paths` allowlists of that file SHALL exclude no plain text.

#### Scenario: Packaged public rule regression
- **WHEN** the existing packaged-public-rule cases run through `load_gitleaks_rules` and `gate_text`
- **THEN** each case returns the same label as before the change, with no exception

#### Scenario: Paths allowlist of the packaged rules
- **WHEN** a test calls `gate_text` with a host name that ends in `.local`, as the case `local-network-name` of `test_gitleaks_rules_compile_and_match_examples_and_non_examples` uses, and the packaged public rules
- **THEN** `private_rules` contains `local-network-name`, and the allowlist with `paths` of that rule excludes no plain text

### Requirement: A private rule match with an empty secret group makes the text private
When a private gitleaks rule matches a text and the capture of its `secretGroup` is empty in that match, `gate_text` SHALL add `private_rule:<id>` to `private_rules`, and SHALL keep the `public_allowed` mark of the rule file.

#### Scenario: Optional group is absent
- **WHEN** a private rule file holds `[[rules]]` with `id = 'r'`, `regex = '(?:(www)\.)?example\.test'` and `secretGroup = 1`, and `gate_text` evaluates `see example.test now` with `roadmap.brain.private_rules_path` on that file
- **THEN** `result.private_rules` is `("private_rule:r",)` and `result.public_allowed` is true

#### Scenario: Optional group is present
- **WHEN** `gate_text` evaluates `see www.example.test now` with the same rule file
- **THEN** `result.private_rules` is `("private_rule:r",)` and `result.public_allowed` is true

### Requirement: A rule allowlist regex does not read an empty secret group
`CompiledGitleaksRule.matches` SHALL NOT test the allowlist regexes of the rule against an empty secret candidate, so a match whose `secretGroup` capture is empty SHALL count although an allowlist regex of the rule matches the empty string. When the candidate is not empty, the allowlist regexes SHALL keep their result.

#### Scenario: Allowlist regex that matches the empty string
- **WHEN** a private rule file holds the rule `r` of the optional group with `[[rules.allowlists]]` `regexes = ['^$']`, and `gate_text` evaluates `see example.test now`
- **THEN** `result.private_rules` holds `private_rule:r`

#### Scenario: Allowlist regex that matches a non-empty capture
- **WHEN** a private rule file holds the rule `r` with `[[rules.allowlists]]` `regexes = ['www']`, and `gate_text` evaluates `see example.test now` and `see www.example.test now`
- **THEN** `see example.test now` gives `private_rule:r` and `see www.example.test now` gives no private label
