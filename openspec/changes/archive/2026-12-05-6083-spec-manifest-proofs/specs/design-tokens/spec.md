## MODIFIED Requirements

### Requirement: The docs dark token CSS holds the package dark values
The token build SHALL write docs/assets/css/tokens-dark-docs.css from the config design/sd/dark-docs.json under the selector [data-md-color-scheme="slate"], and that file SHALL hold the same token names and values as src/devops_cli/design/tokens-dark.css.

#### Scenario: The docs dark file and the package dark file
- **WHEN** `uv run devops docs site build --strict` builds the site with `docs/assets/css/tokens-dark-docs.css` and `uv run pre-commit run ast-grep-scan --all-files --hook-stage manual` runs
- **THEN** the dark theme renders under `[data-md-color-scheme="slate"]` using the package dark token values with zero color-literal findings
