# Spec Delta

## ADDED Requirements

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
