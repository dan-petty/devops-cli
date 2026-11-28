## Context
`src/devops_cli/design/` ships the built token CSS files (`tokens-base.css`, `tokens-light.css`, `tokens-dark.css`, `tokens-dark-explicit.css`) generated from `design/tokens/` by Style Dictionary (`docs/DESIGN.md`). Hand-written CSS in `src/devops_cli/design/css/` is checked by the `.ast-grep/rules/css-color-literal.yml` rule and `tests/design/test_design_spec.py::test_each_media_width_is_a_breakpoint_token`.

## Goals / Non-Goals
- Goals:
  - Package `src/devops_cli/design/css/report.css` reading only CSS token variables.
  - Provide `devops_cli.design.report_css()` concatenating the four built token stylesheets in cascade order followed by `report.css`.
  - Render a Jinja2 HTML report template (`src/devops_cli/templates/report.html.j2`) with `SandboxedEnvironment` and `autoescape=True`.
  - Document agent usage in `docs/guidelines/agent-html-artifacts.md` without environment-specific facts.
- Non-Goals:
  - Chart generation (`src/devops_cli/design/charts.py` stays separate in `#4758`).
  - Live headless Chromium browser tests (deferred to `#7616` because `playwright` is not a dependency).

## Decisions
- **CSS bundle order**: `tokens-base.css`, `tokens-light.css`, `tokens-dark.css`, `tokens-dark-explicit.css`, then `report.css`, loaded via `importlib.resources.files("devops_cli.design")`.
- **HTML escaping**: Pass `Markup(report_css())` for `<style>` while keeping Jinja2 `autoescape=True` and `StrictUndefined` on `SandboxedEnvironment`, so untrusted report text is escaped automatically.
- **Responsive breakpoints**: Use literal `40rem` and `75rem` in `@media` rules so `test_each_media_width_is_a_breakpoint_token` validates them against `breakpoint.md` and `breakpoint.lg`.
