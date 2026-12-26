## ADDED Requirements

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

## MODIFIED Requirements

### Requirement: A missing or empty private rule file blocks public promotion
When the private rule file of the gate is missing, empty or invalid, or when neither the setting nor the hook names one, `gate_text` SHALL set `public_allowed=False` without refusing the write.

#### Scenario: Missing or empty private rule file
- **WHEN** `gate_text` runs with a missing, empty or invalid `private_rules_path`, and with no value where the hook has no file
- **THEN** `refused` is `None` and `public_allowed` is `False`
