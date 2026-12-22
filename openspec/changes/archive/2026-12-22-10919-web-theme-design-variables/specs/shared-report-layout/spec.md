## MODIFIED Requirements

### Requirement: Token-only stylesheet
`src/devops_cli/design/css/report.css` SHALL use only token CSS variables for each color, font, size, space and width. Its report components SHALL read the same color, font and radius variables as the same components of `web/src/styles.css`.

#### Scenario: No color literal
- **WHEN** `uv run pre-commit run ast-grep-scan --all-files` runs the `css-color-literal` ast-grep rule over `src/devops_cli/design/css/report.css`
- **THEN** the rule reports 0 findings

#### Scenario: No font name
- **WHEN** `uv run pre-commit run ast-grep-scan --all-files` runs the `css-font-literal` ast-grep rule over `src/devops_cli/design/css/report.css`
- **THEN** the rule reports 0 findings

#### Scenario: Report components use one token source
- **WHEN** `uv run pytest tests/design/test_web_theme.py` compares the rules of `.report-topbar`, `.section-nav`, `.kpi-grid`, `.slo-band`, `.chart-card`, `.status-mark`, `.label-pill`, `.empty-state` and `.coverage-details` in `src/devops_cli/design/css/report.css`, in `web/src/styles.css` and in the bundle `devops-ui.css`
- **THEN** each component reads the same color, font family and radius variables in the three files, and only the grids `.kpi-grid` and `.slo-band` read none
