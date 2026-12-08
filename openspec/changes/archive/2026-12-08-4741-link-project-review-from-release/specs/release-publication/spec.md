# Delta Specification: release-publication

## ADDED Requirements

### Requirement: release-review-line
The release review module SHALL render one line that starts with the marker `<!-- devops-project-review -->` and holds a Markdown link to `<base>/<ISO year>-W<ISO week>/`.

#### Scenario: The module renders the line of a release
- **WHEN** `render_review_line` is called with `https://reviews.example.com` and `2026-11-16T10:00:00Z`
- **THEN** the line starts with `<!-- devops-project-review -->` and holds `[Project review for 2026-W47](https://reviews.example.com/2026-W47/)`

### Requirement: release-review-rerun
The body updater SHALL leave exactly one marked line in the body after it adds the new line.

#### Scenario: A rerun replaces the earlier marked line
- **WHEN** the line of week `2026-W47` is added to a body holding other text and a marked line of week `2026-W46`
- **THEN** the body holds one line with the marker, its URL names `2026-W47`, and the other text is unchanged

### Requirement: release-review-no-issue-number
The rendered line MUST hold no text matched by `_PULL_LINK` or `_CLOSING` in `src/devops_cli/roadmap/release_feed.py`.

#### Scenario: The feed patterns read a body with the review link
- **WHEN** the rendered line is added to a changelog holding `([#123](https://example.com/pull/123))`
- **THEN** `pull_numbers` returns `(123,)` and `closing_numbers` returns `()` before and after adding the line

### Requirement: release-review-entry-point
The module entry point SHALL read JSON with `body` and `publishedAt` from standard input and write the updated body to standard output, exiting non-zero with empty stdout when `PROJECT_REVIEW_URL` is empty.

#### Scenario: Empty base URL refuses execution
- **WHEN** `python -m devops_cli.roadmap.release_review` runs with empty `PROJECT_REVIEW_URL`
- **THEN** the command exits non-zero and writes nothing to stdout

### Requirement: release-review-job
The publish workflow SHALL include a `review-link` job that needs `assets`, sets `permissions: contents: write` and `timeout-minutes: 5`, runs only when `!cancelled() && needs.assets.result == 'success' && vars.PROJECT_REVIEW_URL != ''`, and passes `actionlint` and `zizmor`.

#### Scenario: Workflow linters pass
- **WHEN** `actionlint` and `zizmor` pre-commit hooks run on `.github/workflows/publish.yml`
- **THEN** both hooks exit 0 with no findings

### Requirement: release-review-doc
`RELEASE_CYCLE.md` MUST state in `When a Publish Job Fails` that a failed `review-link` job leaves the release published and a re-run runs it again.

#### Scenario: Release cycle documentation covers review-link failure
- **WHEN** a maintainer reads `When a Publish Job Fails` in `RELEASE_CYCLE.md`
- **THEN** the section names `review-link` and notes that a re-run runs it again
