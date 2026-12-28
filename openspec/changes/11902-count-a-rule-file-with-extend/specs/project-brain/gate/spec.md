# Spec Delta

## ADDED Requirements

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
