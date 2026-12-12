## ADDED Requirements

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

## MODIFIED Requirements

### Requirement: Internal 404 check with lychee
The step SHALL require `lychee` on `PATH` (exiting 1 naming `lychee` when missing) and give `lychee` the internal URLs of `sitemap.xml` as input pages. With no such URL, it SHALL give `lychee` the home page as its one input page when the home page has an internal link, and never a link of the home page. It SHALL return one group keyed by page path for each internal link of an input page that answers 404, and none for an external link.

#### Scenario: Sitemap, home-page fallback, external filter, and missing lychee
- **WHEN** a sitemap page, or the home page when `sitemap.xml` answers 404, links to an internal 404 URL and an external 404 URL, or `lychee` is missing from `PATH`
- **THEN** the home page is the one `lychee` input when `sitemap.xml` answers 404, internal 404s each yield a page-path group, external 404s yield none, and missing `lychee` stops with exit 1 naming `lychee`
