# Spec Delta

## ADDED Requirements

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
