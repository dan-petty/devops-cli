# Spec Delta

## MODIFIED Requirements

### Requirement: Status mark and word
The status helper SHALL render each `StatusRole` with one mark and one word: `✓ OK`, `! Warn`, `✗ Fail`, `i Info` and `? Not known`. A state word that has no role SHALL render as `? Not known`.

#### Scenario: Status rendering
- **WHEN** a test renders OK, Warn, Fail, Info and Unknown through `format_status`
- **THEN** the rendered text holds `✓ OK`, `! Warn`, `✗ Fail`, `i Info` and `? Not known`

#### Scenario: A state word with no role
- **WHEN** `format_status` renders a word that has no role
- **THEN** the rendered text is `? Not known`

### Requirement: NO_COLOR output
With `NO_COLOR=1` set, status output SHALL preserve the marks and words without color ANSI escapes, while role definitions retain bold styling attributes.

#### Scenario: NO_COLOR snapshot
- **WHEN** status output renders with `NO_COLOR=1`
- **THEN** the output keeps the marks and words (`✓ OK`, `! Warn`, `✗ Fail`, `i Info`, `? Not known`) and emits no color escape sequence
