## ADDED Requirements

### Requirement: Minimalist executive visual system for shared web UI
The compiled `devops-ui.{css,iife.js}` bundle SHALL style Project Review reports and Vue/Hummingbird GitHub Pages sites using border-minimal hairline layout rules, underline section navigation, non-bubbly dot-and-text semantic status indicators, and a restrained executive chart color palette across light and dark themes.

#### Scenario: Shared UI bundle builds cleanly and passes review and docs site checks
- **WHEN** `make web-ui` compiles `web/src/styles.css`, `web/src/theme.ts`, and `web/src/chartRenderer.ts`.
- **THEN** `src/devops_cli/roadmap/project_review/assets/ui/devops-ui.{css,iife.js}` compile with zero errors and `tests/roadmap/project_review/test_review_page.py` and `tests/docs/test_vue_pages.py` pass.
