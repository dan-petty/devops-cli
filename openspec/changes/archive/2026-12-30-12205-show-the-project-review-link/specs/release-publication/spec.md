# Spec Delta

## MODIFIED Requirements

### Requirement: release-review-line
The release review module SHALL render one line that starts with a Markdown link to `<base>/<ISO year>-W<ISO week>/` and ends with the marker `<!-- devops-project-review -->`.

#### Scenario: The module renders the line of a release
- **WHEN** `render_review_line` is called with `https://reviews.example.com` and `2026-11-16T10:00:00Z`
- **THEN** the line is `[Project review for 2026-W47](https://reviews.example.com/2026-W47/) <!-- devops-project-review -->`
