## MODIFIED Requirements

### Requirement: The docs theme reads only token variables
The hand-written docs theme CSS SHALL set each theme value from a design token variable, and SHALL hold no color literal.

#### Scenario: Each declaration reads a token
- **WHEN** A test reads each declaration of docs/assets/css/site/theme.css
- **THEN** Each custom property takes a var() of a variable that the base, the light or the docs dark token CSS declares, and each color variable of the theme sits under the selectors [data-md-color-scheme="default"] and [data-md-color-scheme="slate"]

#### Scenario: The color literal rule reports no finding
- **WHEN** A developer runs `uv run pre-commit run ast-grep-scan --all-files`, which scans the docs theme tree with the rule css-color-literal
- **THEN** The check reports 0 findings
