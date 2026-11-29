# github-pages Specification

## ADDED Requirements

### Requirement: pages-health command and mode setting
`devops roadmap step pages-health --repo <owner/repo>` SHALL be registered on `roadmap step`, and `roadmap.pages_health.mode` SHALL have type `RowMode` with default `plan`. `off` SHALL send no request and return no group, `--dry-run` SHALL send 0 requests and print planned requests, `plan` SHALL write nothing, and `on` with confirm SHALL reconcile findings through `finding_issues`.

#### Scenario: Help, default mode, off, plan, on, and dry-run
- **WHEN** `devops roadmap step --help` runs, settings load by default, or the step runs under `off`, `plan`, `on`, or `--dry-run`
- **THEN** `pages-health` appears in help, default mode is `plan`, `off` and `--dry-run` send 0 requests, `plan` writes nothing, and `on` files each group once and returns its issue number

### Requirement: Missing Pages site produces no findings
The step MUST return no finding group when `GET /repos/{owner}/{repo}/pages` answers 404.

#### Scenario: Repository with no Pages site
- **WHEN** `GET /repos/{owner}/{repo}/pages` returns 404
- **THEN** the step returns 0 groups

### Requirement: Deploy-path discovery and read selection
The step SHALL scan `.github/workflows/` for `actions/deploy-pages`, return one `pages:deploy-paths` group naming the owner action when `build_type` is `legacy` and a deploy workflow exists, return none when `build_type` is `workflow`, read `pages/builds` only for `legacy`, read workflow runs only when a deploy workflow exists, read both when both exist, and never `PATCH repos/{owner}/{repo}/pages`.

#### Scenario: Legacy, workflow, and dual deploy histories
- **WHEN** fixtures use `workflow` with `.github/workflows/site.yml`, `legacy` with no deploy workflow, or `legacy` with `.github/workflows/pages.yml`
- **THEN** planned requests exclude `pages/builds` for `workflow`, exclude workflow runs for `legacy`-only, include both for dual deploy paths with `pages:deploy-paths`, and never include `PATCH repos/{owner}/{repo}/pages`

### Requirement: Failed or stale deploy detection
The step SHALL return one `pages:deploy` group when the latest selected deploy fails or when the newest site-path commit (from workflow `on.push.paths` or legacy `source.branch` and `source.path`) is more than 24 hours newer than the live build time from `<meta name="devops-build-commit">` or fallback `Last-Modified` header, naming both commits.

#### Scenario: Failed build or >24 h stale live site
- **WHEN** latest build/run fails, or the live build commit (or `Last-Modified` fallback) is 25 hours older than the newest site commit
- **THEN** the step returns one `pages:deploy` group naming the failure or both commits

### Requirement: Internal 404 check with lychee
The step SHALL require `lychee` on `PATH` (exiting 1 naming `lychee` when missing), pass internal URLs from `sitemap.xml` (or home page `<a href>` links when `sitemap.xml` returns 404) excluding external links to `lychee`, and return one group keyed by page path for each internal 404 URL.

#### Scenario: Sitemap, home-page fallback, external filter, and missing lychee
- **WHEN** `sitemap.xml` or home page links include an internal 404 URL and an external 404 URL, or `lychee` is missing from `PATH`
- **THEN** internal 404s each yield a page-path group, external 404s yield none, and missing `lychee` stops with exit 1 naming `lychee`
