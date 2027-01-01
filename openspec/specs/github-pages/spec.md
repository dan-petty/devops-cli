# github-pages Specification

## Purpose
Keeps the settings of the GitHub Pages documentation site in the one file that the Pages build reads, and checks that file locally with `devops gh pages verify`.

## Requirements

### Requirement: The documentation site provides an index home page

The site SHALL use `README.md` as its home page, as the first nav tab "Home". When built, the site root SHALL serve `index.html`. `docs/index.md` SHALL stay as the "Overview" page of the "Guides" tab.

#### Scenario: The documentation directory includes an index page

- **WHEN** `docs/index.md` is inspected
- **THEN** `docs/index.md` exists as a Markdown file with non-empty content
- **AND** `index.html` is generated at the site root during the build

#### Scenario: The home page is README.md

- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** its first entry is the tab "Home" with `README.md`

### Requirement: The built site holds no source Markdown file

The built site output SHALL contain no raw `.md` files. The `Docs Site Build` check SHALL fail when the built site holds a `.md` file or has no `index.html` at its root.

#### Scenario: The check verifies the built site

- **WHEN** `uv run pre-commit run actionlint --all-files --hook-stage manual` runs on `.github/workflows/docs-site.yml`
- **THEN** its job builds the site with `uv run devops docs site build --strict`
- **AND** a later step named "Verify Built Site Pages" checks the built site

### Requirement: devops gh pages verify checks zensical.toml

`devops gh pages verify` SHALL read `zensical.toml` at the project root, and SHALL pass only when that file is valid TOML with a value for each of `site_name`, `site_url` and `repo_url` in its `[project]` table, `docs/` holds a Markdown file, and `site_url` equals `CONST_DOCS_SITE_URL` whenever the repository holds `docs/guidelines/index.md`.

#### Scenario: A complete zensical.toml passes

- **WHEN** `zensical.toml` sets `site_name`, `site_url` and `repo_url`, and `docs/` holds a Markdown file
- **THEN** the check passes and reports that the Zensical configuration is valid

#### Scenario: A missing zensical.toml fails

- **WHEN** the project root has no `zensical.toml`, and a `mkdocs.yml` sets the site settings
- **THEN** the check fails and the diagnostic names `zensical.toml`

#### Scenario: A zensical.toml with missing settings fails

- **WHEN** `zensical.toml` sets `site_name` only
- **THEN** the check fails and the diagnostic names `site_url` and `repo_url`

#### Scenario: A zensical.toml that is not TOML fails

- **WHEN** `zensical.toml` holds a table header with no closing bracket
- **THEN** the check fails and the diagnostic names the invalid TOML syntax

#### Scenario: Repository holding guidelines verifies matching site_url

- **WHEN** `devops gh pages verify` runs in a repository holding `docs/guidelines/index.md` whose `zensical.toml` `site_url` differs from `CONST_DOCS_SITE_URL`
- **THEN** verification fails and names `CONST_DOCS_SITE_URL` and `zensical.toml`

### Requirement: devops docs site build stages the site pages at their repository paths

`devops docs site build` SHALL copy `docs/` without `docs/agent/`, the root documents `README.md`, `ARCHITECTURE.md`, `CONTRIBUTING.md`, `SECURITY.md`, `RELEASE_CYCLE.md`, `CONTEXT.md`, `AGENTS.md` and `CHANGELOG.md`, and `.nav.yml` to `.data/site-src/pages/` at their repository paths. It SHALL delete the pages and the built site of an earlier build first.

#### Scenario: The stage holds the site pages

- **WHEN** the site of a repository with `docs/agent/README.md` is staged
- **THEN** the stage holds the root documents, `.nav.yml` and the files of `docs/`
- **AND** the stage holds no file of `docs/agent/`

#### Scenario: A missing root document fails the stage

- **WHEN** the repository has no `CONTEXT.md`
- **THEN** the stage fails with the error code `DOCS_SITE_INVALID`, and the details name `CONTEXT.md`

#### Scenario: A deleted page leaves the site

- **WHEN** a page of `docs/` is deleted after a build, and the site is staged again
- **THEN** the stage does not hold the page

### Requirement: The staged config adds the stage folders and the build data

The stage SHALL write `.data/site-src/zensical.yml` with each setting of `zensical.toml`, `docs_dir` `pages`, `site_dir` `site`, `theme.custom_dir` set to the `overrides/` folder of the repository, and `extra.build` with the build data.

#### Scenario: The staged config keeps the site settings

- **WHEN** the site of a repository with `zensical.toml` is staged
- **THEN** the staged config holds each setting of `zensical.toml`, the two stage folders, the overrides folder and the build data

### Requirement: The stage changes a link to a repository file outside the site into a GitHub link

The stage SHALL change each relative link of a staged page to a repository file or folder that the site does not publish into a link at the build commit: `blob` for a file, `tree` for a folder and `raw` for an image, with the query and the fragment. It SHALL keep a link to a page of the site, a link with a scheme or a host, a link to no repository file, and the text of code.

#### Scenario: Links to files outside the site go to GitHub

- **WHEN** `README.md` links to `src/x.py#L1`, `k8s/` and `docs/agent/README.md`, and a page of `docs/guide/` links to `../../src/x.py`
- **THEN** each link goes to GitHub at the build commit, with `blob` for a file and `tree` for the folder
- **AND** a link to `docs/TESTING.md#run-time` stays relative
- **AND** a link in a code span or a code block keeps its text

### Requirement: Each built page shows the build data

The build data SHALL hold the version of `pyproject.toml`, the commit of the checkout, its short form and date from git, the link of the commit and the build time in UTC. Each built page SHALL show them in its footer and hold the commit in the meta tag `devops-build-commit`. A built page whose meta tag does not hold the build commit SHALL be a defect of the built site.

#### Scenario: The build data comes from the checkout

- **WHEN** git gives the commit, its short form and its date
- **THEN** the build data holds the version of `pyproject.toml`, the three values and the link of the commit

#### Scenario: A checkout with no commit has no build data

- **WHEN** `git show` exits with code 128
- **THEN** the command fails with the error code `SUBPROCESS_FAILED` and the exit code 128

#### Scenario: A page without the build commit is a defect

- **WHEN** a built page holds another commit in its meta tag
- **THEN** the check of the built site names the page as a page without the build commit

### Requirement: Each built page is in a nav tab

Each built page SHALL have a link in the nav of the home page. A built page with no nav link SHALL be a defect of the built site. With `--strict`, a defect SHALL fail the command and name the page. Without `--strict`, the command SHALL warn and name the page.

#### Scenario: A page that no tab lists fails a strict build

- **WHEN** Zensical builds a page that the nav of the home page does not list, and the command runs with `--strict`
- **THEN** the command exits 1 and names the page

#### Scenario: A page that no tab lists warns without strict

- **WHEN** Zensical builds a page that the nav of the home page does not list, and the command runs without `--strict`
- **THEN** the command exits 0 and names the page

### Requirement: A strict site build fails on a Zensical warning

`devops docs site build --strict` SHALL run `zensical build --config-file .data/site-src/zensical.yml --strict`, so a link to a missing page or anchor fails the build. A Zensical build that fails SHALL fail the command with its exit code.

#### Scenario: The strict build runs Zensical with --strict

- **WHEN** the command runs with `--strict`, and Zensical builds each page with a nav link and the build commit
- **THEN** Zensical runs with `--strict` on the staged config
- **AND** the command exits 0 and reports the pages, the version and the commit

#### Scenario: A failed Zensical build fails the command

- **WHEN** Zensical exits with code 1
- **THEN** the command exits 1

### Requirement: devops docs site build --serve serves the staged site

With `--serve`, the command SHALL stage the site and run `zensical serve --config-file .data/site-src/zensical.yml`. It SHALL check no built page.

#### Scenario: The command serves the staged site

- **WHEN** the command runs with `--serve`
- **THEN** Zensical runs `serve` on the staged config, and the command exits 0

### Requirement: The MCP tool catalog links each tool to the heading id that GitHub writes

The table of `docs/MCP_TOOLS.md` SHALL link each tool to the id that GitHub writes for its heading, with the underscores of the tool name kept.

#### Scenario: The link of ai_ask_jev keeps its underscores

- **WHEN** the catalog of the tool `ai_ask_jev` is written
- **THEN** its table row links to `#ai_ask_jev`

### Requirement: The gh pages group reads the site status and checks the local settings

The group `devops gh pages` SHALL hold the commands `status` and `verify` only. The MCP server SHALL expose the Pages tools `gh_pages_status` and `gh_pages_verify` only. No command SHALL request a build from the branch source or read the list of legacy builds.

#### Scenario: The group lists status and verify

- **WHEN** the commands of `devops gh pages` are listed
- **THEN** they are `status` and `verify`

#### Scenario: The MCP server has no build tool

- **WHEN** the tools of the MCP server are listed
- **THEN** the list holds `gh_pages_status` and `gh_pages_verify`, and no `gh_pages_build`

### Requirement: devops gh pages status shows the source branch only for a legacy build

`devops gh pages status` SHALL print the source branch and path only when the build type is `legacy`. For the build type `workflow`, it SHALL print that a GitHub Actions workflow deploys the site. When the API omits the build type, the source branch or the path, the status SHALL hold no value for that field.

#### Scenario: A workflow build names the workflow

- **WHEN** the API gives the build type `workflow` and the source branch `main` with the path `/docs`
- **THEN** the output holds "Build Type: workflow" and "a GitHub Actions workflow deploys the site"
- **AND** the output holds no "Source Branch" line

#### Scenario: A legacy build names the source branch

- **WHEN** the API gives the build type `legacy` and the source branch `main` with the path `/`
- **THEN** the output holds "Source Branch: main (path: /)" and "Build Type: legacy"

#### Scenario: An omitted field has no value

- **WHEN** the API gives a status and a URL, and no build type and no source
- **THEN** the build type, the source branch and the path of the status have no value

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
The step SHALL count a workflow as a deploy workflow when its file holds `actions/deploy-pages` or its top level or one of its jobs grants `pages: write`. It SHALL return one `pages:deploy-paths` group naming the owner action only when `build_type` is `legacy` and a deploy workflow exists, read `pages/builds` only for `legacy`, read workflow runs only when a deploy workflow exists, and never `PATCH repos/{owner}/{repo}/pages`.

#### Scenario: Legacy, workflow, and dual deploy histories
- **WHEN** fixtures use `workflow` with `.github/workflows/site.yml`, `legacy` with no deploy workflow, or `legacy` with `.github/workflows/pages.yml`
- **THEN** planned requests exclude `pages/builds` for `workflow`, exclude workflow runs for `legacy`-only, include both for dual deploy paths with `pages:deploy-paths`, and never include `PATCH repos/{owner}/{repo}/pages`

#### Scenario: A caller workflow with a path filter gives no stale finding
- **WHEN** A repository has `build_type: workflow` and a caller workflow with `pages: write` in its job and a path filter, and the newest commit of the default branch changes no path of the filter
- **THEN** the step returns no `stale-pages-deploy` finding

### Requirement: Failed or stale deploy detection
The step SHALL return one `pages:deploy` group when the latest selected deploy fails or when the newest site-path commit (from workflow `on.push.paths` or legacy `source.branch` and `source.path`) is more than 24 hours newer than the live build time from `<meta name="devops-build-commit">` or fallback `Last-Modified` header, naming both commits.

#### Scenario: Failed build or >24 h stale live site
- **WHEN** latest build/run fails, or the live build commit (or `Last-Modified` fallback) is 25 hours older than the newest site commit
- **THEN** the step returns one `pages:deploy` group naming the failure or both commits

### Requirement: Internal 404 check with lychee
The step SHALL require `lychee` on `PATH` (exiting 1 naming `lychee` when missing) and give `lychee` the internal URLs of `sitemap.xml` as input pages. With no such URL, it SHALL give `lychee` the home page as its one input page when the home page has an internal link, and never a link of the home page. It SHALL return one group keyed by page path for each internal link of an input page that answers 404, and none for an external link.

#### Scenario: Sitemap, home-page fallback, external filter, and missing lychee
- **WHEN** a sitemap page, or the home page when `sitemap.xml` answers 404, links to an internal 404 URL and an external 404 URL, or `lychee` is missing from `PATH`
- **THEN** the home page is the one `lychee` input when `sitemap.xml` answers 404, internal 404s each yield a page-path group, external 404s yield none, and missing `lychee` stops with exit 1 naming `lychee`

### Requirement: The docs theme reads only token variables
The hand-written docs theme CSS SHALL set each theme value from a design token variable, and SHALL hold no color literal.

#### Scenario: Each declaration reads a token
- **WHEN** `uv run devops docs site build --strict` builds the site with `docs/assets/css/site/theme.css` and `uv run pre-commit run ast-grep-scan --all-files --hook-stage manual` scans the docs theme tree
- **THEN** custom color variables resolve under `[data-md-color-scheme="default"]` and `[data-md-color-scheme="slate"]` from declared design tokens with zero findings

#### Scenario: The color literal rule reports no finding
- **WHEN** A developer runs `uv run pre-commit run ast-grep-scan --all-files`, which scans the docs theme tree with the rule css-color-literal
- **THEN** The check reports 0 findings

### Requirement: The contrast of each text pair of the docs theme
Each text pair of the docs theme MUST have a contrast of 4.5:1 or more in the light and in the dark scheme.

#### Scenario: Body, muted, link and code pairs in both schemes
- **WHEN** `uv run devops docs site build --strict` builds the site and `uv run python .github/scripts/docs_theme_check.py` checks both light and dark schemes
- **THEN** Every computed text pair passes the 4.5:1 WCAG 2.2 contrast threshold with zero violations

### Requirement: The slate scheme takes the dark tokens
The docs dark token CSS SHALL apply the dark values when the page sets data-md-color-scheme to slate, and the site SHALL select slate from the system dark preference until the reader picks a theme.

#### Scenario: The dark token selector
- **WHEN** `uv run devops docs site build --strict` builds the site with `docs/assets/css/tokens-dark-docs.css`
- **THEN** the dark token declarations apply under `[data-md-color-scheme="slate"]` matching `body` with no `:root` selector

#### Scenario: The system dark preference
- **WHEN** The Docs Site Build job runs `uv run python .github/scripts/docs_theme_check.py` on the built site, with the dark color scheme of the browser and no stored choice
- **THEN** The body element of each page that the check opens carries `data-md-color-scheme` `slate`, and with the light color scheme it carries `default`

### Requirement: The three Source faces load
The docs site SHALL load Source Serif 4, Source Sans 3 and Source Code Pro through one request of the Google Fonts css2 API with display=swap, and SHALL set Source Serif 4 on the reading text, Source Sans 3 as the text face of the theme and Source Code Pro as the code face.

#### Scenario: The font request and the font rules
- **WHEN** `uv run devops docs site build --strict` builds the docs site with `docs/assets/css/site/theme.css`
- **THEN** the built CSS loads Source Serif 4, Source Sans 3, and Source Code Pro via css2 with `display=swap` and assigns `--font-family-sans`, `--font-family-mono`, and `--font-family-serif`

#### Scenario: One font request on a built page
- **WHEN** A developer runs `uv run devops docs site build --strict`
- **THEN** The build exits 0, and each built page holds no font link of the theme, so the css2 request of the docs theme CSS is the one font request

### Requirement: The focus outline of the docs site
Each focusable element of the docs site SHALL show a 2 px accent outline with a 2 px offset.

#### Scenario: The focus-visible rule
- **WHEN** `uv run devops docs site build --strict` builds the docs site and `uv run pre-commit run ast-grep-scan --all-files --hook-stage manual` scans `docs/assets/css/site/theme.css`
- **THEN** the focus-visible rule uses `var(--border-width-focus)` (2px) solid `var(--color-focus)` with offset `var(--border-width-focus)` and zero color-literal findings

### Requirement: The breakpoints and the caption classes of the docs theme
The docs theme CSS SHALL use only the breakpoints 40rem and 75rem, SHALL set the reading text to the size token font.size.md under 40rem and to font.size.lg from 40rem, and SHALL provide the figure caption class and the table caption class of the design spec.

#### Scenario: Each media query width
- **WHEN** `uv run devops docs site build --strict` builds the docs site from `docs/assets/css/site/theme.css`
- **THEN** every media breakpoint resolves at `40rem` or `75rem`

#### Scenario: The size of the reading text
- **WHEN** The Docs Site Build job runs `uv run python .github/scripts/docs_theme_check.py` on the built site
- **THEN** The reading text of each page that the check opens is 16 px at the width 400 px and 18 px at the width 1280 px

#### Scenario: The caption class declarations
- **WHEN** `uv run devops docs site build --strict` builds the docs site and `uv run pre-commit run ast-grep-scan --all-files --hook-stage manual` checks `docs/assets/css/site/theme.css`
- **THEN** figure and table caption classes use `var(--font-size-sm)` and `var(--color-fg-muted)` with a bottom margin on table captions and zero color-literal findings

### Requirement: The syntax roles of the code blocks
The docs theme SHALL give each code class its syntax role: a comment in italics, a string, a keyword at weight 600, and all other code the foreground.

#### Scenario: The syntax declarations
- **WHEN** `uv run devops docs site build --strict` builds the docs site and `uv run pre-commit run ast-grep-scan --all-files --hook-stage manual` checks `docs/assets/css/site/theme.css`
- **THEN** syntax classes map to `--color-syntax-comment`, `--color-syntax-string`, `--color-syntax-keyword`, and `--color-fg` with zero color-literal findings

### Requirement: The SVG favicon of the docs site
The docs site SHALL use one SVG favicon in place of the default icon of the theme.

#### Scenario: The favicon of a built page
- **WHEN** A developer runs `uv run devops docs site build --strict`
- **THEN** The build exits 0, and the icon link of each built page names docs/assets/favicon.svg

### Requirement: Each built page links the token CSS and the theme CSS
Each built page of the docs site SHALL link the three token CSS files and then the docs theme CSS.

#### Scenario: A local build
- **WHEN** A developer runs `uv run devops docs site build --strict`
- **THEN** The build exits 0, and each built page links the three token CSS files and then the docs theme CSS

#### Scenario: The site config is valid
- **WHEN** A developer runs `uv run devops gh pages verify`
- **THEN** The command exits 0 for the site config that holds the list of CSS files and the theme settings

### Requirement: lychee checks only the links of the site host
The internal 404 check SHALL let `lychee` check only the links with the scheme and host of the site. It SHALL pass `--include` with a pattern of that scheme and host, and `--exclude .*`. It SHALL pass `--timeout` and `--max-retries` from constants.

#### Scenario: The scope and the limits of the lychee argv
- **WHEN** the step runs `lychee` for the site `https://octo.github.io/repo/`
- **THEN** the `--include` pattern matches `https://octo.github.io/repo/guide/missing/` and `https://octo.github.io/other-repo/`, does not match `https://github.com/octo/repo/issues/404`, `http://octo.github.io/repo/` or `https://octo.github.io:8443/repo/`, and the argv holds `--exclude .*`, `--timeout` and `--max-retries`

### Requirement: A lychee run past its time limit is a named tool error
A `lychee` run that does not end in `CONST_ROADMAP_PAGES_HEALTH_LYCHEE_RUN_TIMEOUT_SECONDS` SHALL stop the step with a `ToolExecutionError`. The error SHALL name `lychee` and the masked end of its output. The command SHALL exit 1 and write `result=failed`.

#### Scenario: The lychee call times out
- **WHEN** the `lychee` call raises `subprocess.TimeoutExpired`
- **THEN** the step raises a `ToolExecutionError` that starts with `lychee did not finish in 900 s` and holds no secret of the output, and `devops roadmap step pages-health` exits 1, prints `Could not audit Pages health`, prints no `UNEXPECTED_ERROR` and writes `result=failed`

### Requirement: A lychee run with no report is a named tool error
The internal 404 check SHALL accept only the `lychee` exit codes 0 and 2, with a JSON object on stdout. Another exit code, output that is not JSON, or JSON that is not an object SHALL stop the step with a `ToolExecutionError`. The error SHALL name `lychee`, the exit code and the masked end of its output. The command SHALL exit 1 and write `result=failed`.

#### Scenario: An input page of lychee answers 404
- **WHEN** `lychee` exits 1 with no stdout and the stderr `Error: Cannot read input content from URL: status code 404 Not Found`
- **THEN** the step raises a `ToolExecutionError` that starts with `lychee failed (exit code 1)` and holds no secret of the output, and `devops roadmap step pages-health` exits 1, prints `Could not audit Pages health`, prints no `UNEXPECTED_ERROR` and writes `result=failed`

### Requirement: A caller workflow with a new site commit gives a stale finding
The step SHALL compare the live build time with the newest commit of the path filter of each recognised caller workflow.

#### Scenario: A stale caller workflow gives a stale finding
- **WHEN** A repository has a caller workflow with `pages: write` and its newest commit in the path filter is more than 24 hours after the live build
- **THEN** the step returns a `pages:deploy` group with one `stale-pages-deploy` finding

### Requirement: A failed run of a caller workflow gives a finding
The step SHALL report a `failed-deploy-workflow` finding when the latest run of a recognised caller workflow failed.

#### Scenario: A failed caller workflow run gives a finding
- **WHEN** A repository has a caller workflow with `pages: write` and its latest workflow run has conclusion `failure`
- **THEN** the step returns a `pages:deploy` group with a `failed-deploy-workflow` finding at the path of that workflow

### Requirement: A workflow build type gives no stale finding without a deploy workflow
The step SHALL ignore the `source` field of the Pages settings when `build_type` is `workflow`.

#### Scenario: No recognised deploy workflow under build type workflow gives no stale finding
- **WHEN** A repository has `build_type: workflow`, no recognised deploy workflow, and a `source` of branch `main` and path `/` with a newer commit on `main`
- **THEN** the step returns no `stale-pages-deploy` finding

### Requirement: A legacy build type still uses the source branch
The step SHALL use the `source` branch of the Pages settings when `build_type` is `legacy` and no recognised deploy workflow exists.

#### Scenario: A legacy build type reads commits of the source branch
- **WHEN** A repository has `build_type: legacy`, no recognised deploy workflow, and a `source` of branch `main` and path `/`
- **THEN** the step reads the commits of branch `main` and returns a `stale-pages-deploy` finding when they are more than 24 hours after the live build
