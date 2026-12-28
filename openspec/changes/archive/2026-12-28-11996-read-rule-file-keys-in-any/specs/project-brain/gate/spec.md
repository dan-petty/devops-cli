# Spec Delta

## ADDED Requirements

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
