# Delta Specification: docs-site

## ADDED Requirements

### Requirement: Optional Project review navigation link
`devops docs site build` SHALL accept `--project-review-url` (passed from `vars.PROJECT_REVIEW_URL` in `.github/workflows/pages.yml`) and append a `Project review` external nav link in staged `.nav.yml` only when non-empty.

#### Scenario: Nav link included when set and omitted when empty
- **WHEN** `stage_site` runs with a non-empty `project_review_url` and with an empty string
- **THEN** The staged `.nav.yml` includes `Project review` only in the non-empty build, and `actionlint`/`zizmor` pass on `.github/workflows/pages.yml`
