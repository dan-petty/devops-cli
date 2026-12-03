## ADDED Requirements

### Requirement: The constructs row scans the docs theme tree
The constructs row SHALL scan the docs theme tree with the color literal rule, and that rule SHALL hold no ignores entry.

#### Scenario: The scan roots, the rule files and the rule
- **WHEN** A developer runs `uv run ast-grep scan docs/assets/css/site` with a color literal in a CSS file of that folder, and again with the committed theme CSS
- **THEN** The first run reports the literal, the second reports 0 findings, the scan roots of the constructs row hold the docs theme folder, and the rule holds no ignores key
