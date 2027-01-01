# roadmap-project-review-page Specification

## Purpose

Render the project review data as an offline static HTML page with inline design tokens, responsive light and dark SVG figures, table views, and a zero-request rebuild command.

## Requirements

### Requirement: Review extra pins the chart renderer
The optional extra `review` SHALL pin `vl-convert-python==1.9.0.post1`, so a run with that extra renders a review page.

#### Scenario: Review extra version
- **WHEN** The test runs `uv run pre-commit run uv-lock-check --hook-stage manual --all-files` and `uv run --extra review python -c "import importlib.metadata as m; print(m.version('vl-convert-python'))"`.
- **THEN** Both commands exit 0, and the second prints `1.9.0.post1`.

### Requirement: Each chart figure is a Vega-Lite spec by fact id
Each review chart figure SHALL be a Vega-Lite v6 spec file at `charts/<id>.vl.json` whose data values are the value of the fact with that id and whose color domain lists the entities in catalog role order. The spec file SHALL hold no config and no color value, and the renderer SHALL set its config from `vega_config(mode)` when it renders the figure. A figure whose kind is a table view SHALL write no spec file and SHALL hold its values in its table view only.

#### Scenario: Spec of one fact
- **WHEN** The figure builder builds the spec of a fixture fact whose id is the merged pull request count, at 360 px.
- **THEN** The spec names the Vega-Lite v6 schema, its data values hold the value of that fact, and it holds no config key and no hex color literal.

#### Scenario: Config of the render
- **WHEN** The figure builder renders the light and the dark SVG of one fixture chart figure.
- **THEN** The spec that reaches the renderer carries the light chart config of the design adapter for light and the dark one for dark, and the written spec file still holds no config key.

#### Scenario: Entity roles in the color domain
- **WHEN** The figure builder builds the spec of two entities that the catalog maps to the first and the second categorical role.
- **THEN** The color domain lists the first entity first and carries no color range, and the spec text holds no hex color literal.

#### Scenario: No spec file for a table figure
- **WHEN** The figure builder builds the figure of a fixture fact whose n is 4.
- **THEN** It gives the table kind, it returns no spec, and the figure keeps its rows for the table view.

#### Scenario: Hex literal scan
- **WHEN** The review test scans the review template and the spec text of each fixture chart figure for a hex color literal.
- **THEN** The scan finds no match.

### Requirement: Spec walker refuses a misleading axis
The spec walker SHALL refuse a bar or area mark whose `scale.zero` is false, and a quantitative axis whose title has no unit.

#### Scenario: Zero false bar
- **WHEN** The spec walker reads a fixture bar spec whose scale sets zero false.
- **THEN** It returns a problem that names the mark and the zero setting.

#### Scenario: Unitless axis
- **WHEN** The spec walker reads a fixture spec whose quantitative x axis title is Latency.
- **THEN** It returns a problem that names the axis title.

### Requirement: Figure kind by n
The review SHALL draw a histogram for a sample of more than 200 values, a strip plot for a sample of 5 to 200 values, and a table view with no chart for a sample under 5 values. A fact whose `n` is null SHALL hold its value in the summary table of its section and SHALL NOT get a figure.

#### Scenario: Kind thresholds
- **WHEN** The figure builder takes the sample sizes 201, 200, 5 and 4.
- **THEN** It gives a histogram for 201, a strip plot for 200 and 5, and a table view with no chart for 4.

#### Scenario: Fact with no sample size
- **WHEN** The page builder renders a fixture review data file whose issues-opened fact holds a null n.
- **THEN** The page holds that value in the summary table of its section, and holds no caption, no SVG and no table view for that fact.

### Requirement: Figure width by kind
The review SHALL render each chart figure at 360 px, and each time-series, scatter and burn-rate chart at 720 px.

#### Scenario: Width of a narrow and a wide figure
- **WHEN** The figure builder builds a bar figure and a time-series figure.
- **THEN** The bar spec width is 360 and the time-series spec width is 720.

### Requirement: SVG keeps its text and its accessible name
Each rendered SVG SHALL keep its labels and ticks as `<text>` elements, and SHALL hold `role="img"`, one `<title>` and one `<desc>`.

#### Scenario: Text elements
- **WHEN** The figure builder renders a fixture chart figure for light mode.
- **THEN** The SVG holds a `<text>` element for the title, the axis titles and the ticks, and no glyph path replaces them.

#### Scenario: Accessible name
- **WHEN** The figure builder renders a fixture chart figure with a message.
- **THEN** The SVG root holds `role="img"`, one non-empty `<title>` and one non-empty `<desc>` with the message.

### Requirement: Page shell with viewport and gutter
The review page SHALL render through the shared report Jinja2 environment with HTML autoescape, one viewport meta tag, a `padding-inline` gutter, and a relative stylesheet link to the shared Hummingbird Tailwind CSS v4 bundle (`assets/ui/devops-ui.css`).

#### Scenario: Shell of a page
- **WHEN** The page builder renders a fixture review data file whose title holds a less-than sign.
- **THEN** The HTML holds one viewport meta tag, a `padding-inline` declaration, a relative stylesheet link to `devops-ui.css`, and the title shows the escaped form of the less-than sign.

### Requirement: Caption and table view per figure
Every figure SHALL have one numbered caption with its sample size `n` without repeating the report window ID, and one `<details>` table view of its values.

#### Scenario: Structure of a figure
- **WHEN** The page builder renders a fixture review data file of each window kind.
- **THEN** The HTML holds one numbered caption with `n=` without repeating `window.id`, and one `<details>` table view for each figure.

### Requirement: Seven-day page size
The 7-day review page SHALL be 1,200,000 bytes or less.

#### Scenario: Size of the 7-day page
- **WHEN** The page builder renders the 7-day fixture review data file.
- **THEN** The UTF-8 byte size of the HTML is 1,200,000 bytes or less.

### Requirement: Offline rebuild of the page
`devops roadmap review rebuild <data.json>` SHALL write the page, `summary.md` and one `charts/<id>.vl.json` for each chart figure beside the input file with no network request.

#### Scenario: Rebuild with no request
- **WHEN** The test runs `uv run devops roadmap review rebuild` on a fixture review data file with the HTTP client set to fail on any request.
- **THEN** The command exits 0, writes the page, the summary file and one spec file per chart figure beside the input file, and writes no spec file for a figure whose kind is a table view.

### Requirement: Browser check of the page
The review page SHALL hold no horizontal page scroll at 400 px and 1280 px in light and dark, chart text of 12 px or more, and a visible SVG that follows `prefers-color-scheme` and `data-theme`.

#### Scenario: No horizontal scroll
- **WHEN** The Playwright check loads the page at 400 px and 1280 px in light and dark, and skips when no Chrome exists.
- **THEN** Each viewport has a scroll width equal to or less than its client width.

#### Scenario: Chart text size
- **WHEN** The Playwright check reads the computed font size of each text element in each visible SVG.
- **THEN** Each computed font size is 12 px or more.

#### Scenario: Mode switch
- **WHEN** The Playwright check emulates light and dark color schemes and sets the theme attribute to light and dark.
- **THEN** The visible SVG is the light SVG in light and the dark SVG in dark in each case.

### Requirement: Generated command docs row
The generated command reference and the roadmap command page SHALL list `devops roadmap review rebuild`.

#### Scenario: Documentation row
- **WHEN** The test runs `uv run devops roadmap review rebuild --help` and `uv run devops docs check`.
- **THEN** Both commands exit 0, and `docs/CLI_REFERENCE.md` and `docs/commands/roadmap.md` list the review rebuild command.

### Requirement: Narrative structured output and validation
The project review narrative agent SHALL return a list of `Statement` items (`text`, `fact_ids`, `issue_refs`) using task `project_review` (`load_task_prompt`) and MUST reject replies whose text contains any digit (`0-9`), unknown `fact_ids`, or unknown `issue_refs`, retrying at most once via `ModelRetry`.

#### Scenario: Digits and unknown references trigger one retry then fallback
- **WHEN** the stub model returns statements holding a digit, an unknown `fact_id`, or an unknown `issue_ref`
- **THEN** validation rejects the reply, retries once, and after a second rejected reply falls back to data-only sentences with zero third calls and increments `devops_cli_project_review_narrative_total{result="fallback"}`

### Requirement: Code renders numbers and labels model paragraphs
Code SHALL inject verified numeric values from cited `Fact` records into the rendered narrative paragraphs and SHALL label each model-written paragraph with `model-written` and the model name.

#### Scenario: Cited fact number and model label appear in rendered output
- **WHEN** a valid `Statement` cites a fact holding `12` with digit-free `text`
- **THEN** the rendered paragraph includes `12` and `model-written` with the model name, and increments `devops_cli_project_review_narrative_total{result="model"}`

### Requirement: Narrative call budget, projection, and conditional incident draft
The narrative builder SHALL project inputs to headings and change titles when estimated size exceeds `context_window`, SHALL refuse calls with zero model requests when estimated cost exceeds `0.05` USD, SHALL keep model timeout strictly shorter than the job deadline, SHALL record gateway spend under stage `project_review`, and SHALL call the incident draft only when `data.sre.incident` is present.

#### Scenario: Large window projection, cost cap, spend stage, and incident gating
- **WHEN** tested over a window exceeding `context_window`, an estimate of `0.06` USD, a normal run with no incident, and a gateway call at `0.004` USD
- **THEN** large inputs contain headings/titles without commit bodies, `0.06` USD makes zero requests and falls back, normal runs make functional change and lead calls with no incident call, and accepted gateway calls record `stage="project_review"`

### Requirement: Golden narrative replay for v0.111.0..v0.112.1
A golden test SHALL verify deterministic narrative output against a recorded reply for `v0.111.0..v0.112.1`.

#### Scenario: Replay matches expected golden narrative
- **WHEN** the golden test replays the recorded `v0.111.0..v0.112.1` reply against its fixture `ReviewData`
- **THEN** the generated `ReviewNarrative` matches the recorded golden fixture output

### Requirement: Publish a review window to the content store
`devops roadmap review publish <dir>` and `devops roadmap review run --publish` SHALL rebuild `review.html`, `summary.md`, and `charts/*.vl.json`, upload artifacts through `publish_file` after preflight immutability checks, and update the per-repository `index.json` and `index.html` window list.

#### Scenario: Publish, idempotent rerun, replace guard, and private routing
- **WHEN** Tests run `publish <dir>` across public, private, versioned, unchanged, changed (with and without `--replace`), `--dry-run`, and missing `store.web_base_url` fixtures against `InMemoryStoreClient`
- **THEN** Public windows write to `reports`, private windows to `reports-private`, `VERSION` splits pages under `project-review/version/`, unchanged reruns write zero window objects, changed windows without `--replace` abort before writes, and `--dry-run` makes zero requests

### Requirement: Static page with cluster-hosted Chart.js and no external URL
The review page and content-store index pages SHALL hold no absolute external URL and SHALL load the shared Vue 3, Hummingbird, OpenUI, and Chart.js assets from relative `assets/` paths stored in the cluster content store (or local `assets/` on offline rebuild), paired with accessible `<details>` data tables and zero `eval` calls or uncaught browser runtime errors.

#### Scenario: Relative scripts and no external URL
- **WHEN** The page builder renders a fixture review data file.
- **THEN** The HTML holds no absolute external URL, each script `src` and stylesheet `href` is a relative path pointing to `assets/vendor/chart.js/...` or `assets/ui/devops-ui.*`, every chart renders with zero browser runtime errors and zero visible fallback notices, and every figure provides an accessible `<details>` table view.

### Requirement: Presentation sections for SRE changes, CI/CD baseline, work breakdown, and coverage
The review page SHALL render graphic summary sections with human-readable dates, bold titles with regular paragraph prose, and non-repetitive copy covering SRE reliability and incident threshold charts, tallied cluster alerts, CI/CD baseline comparisons, codebase change and ticket mix charts with collapsed drill-down tables, metric deltas, and grouped unavailable coverage disclosures.

#### Scenario: Presentation sections and grouped coverage
- **WHEN** The page builder renders review data holding SRE SLOs and incident triggers, cluster alerts, CI/CD runs with historical baseline, codebase metrics, labeled work items, releases, prior window history, and skipped metrics.
- **THEN** The HTML embeds Chart.js specs for SRE budget, incident thresholds, cluster alerts, CI/CD daily success and duration, codebase changes, ticket mix by type/priority/scope/label, and metric deltas, formats dates in human-readable form, tucks individual item lists inside collapsed `<details>` disclosures, avoids repeating the window ID across prose and captions, and groups unavailable metrics by status and reason inside collapsible coverage disclosures.

### Requirement: Sans-serif body typography for HTML reports
The shared report stylesheet (`src/devops_cli/design/css/report.css`) SHALL set `body` `font-family` to `var(--font-family-sans)` and SHALL NOT use `var(--font-family-serif)`, so self-hosted and offline HTML reports render crisp sans-serif text without falling back to system serif faces.

#### Scenario: Report stylesheet sets sans-serif on body
- **WHEN** `tests/design/test_report_css.py` inspects `report.css`
- **THEN** the `body` rule sets `font-family: var(--font-family-sans);` and `report.css` holds no `var(--font-family-serif)` reference

### Requirement: Narrative API errors degrade to data-only fallback
`generate_review_narrative()` SHALL catch `pydantic_ai.exceptions.ModelAPIError` (including `ModelTimeoutError`, `ModelConnectionError`, and `ModelHTTPError`) and `UserError`, emit the deterministic data-only fallback paragraphs, and increment `devops_cli_project_review_narrative_total{result="fallback"}` without aborting `run_review()`.

#### Scenario: ModelTimeoutError triggers data-only fallback
- **WHEN** the narrative model raises `ModelTimeoutError` during `generate_review_narrative()`
- **THEN** `generate_review_narrative()` returns `result="fallback"` with data-only paragraphs and increments `devops_cli_project_review_narrative_total{result="fallback"}`

### Requirement: CI/CD collector slices high-volume run ranges past the 10-page cap
When completed GitHub Actions runs across the baseline and review window exceed the 10-page (1,000-run) single-query limit, `collect_ci_cd()` SHALL fetch the review window in daily slices and the trailing baseline in evenly spaced slices with bounded per-slice pages, deduplicate runs by id, and record a sampling note in `CiCdReview.reason` whenever any slice is capped.

#### Scenario: High-volume repository populates CI/CD stats without hitting the page cap
- **WHEN** the initial combined `/actions/runs` query reports `total_count` above 1,000 or raises a page-cap `GitHubUnreadError`
- **THEN** `collect_ci_cd()` splits the window and baseline into bounded time slices, returns `status="ok"` with daily and baseline statistics, deduplicates overlapping run ids, and surfaces the sampling note in `source_note` when slices are capped

### Requirement: Bar charts with visible numeric values instead of pie or doughnut charts
The project review page SHALL NOT emit `pie` or `doughnut` charts and SHALL render `chart-work-releases` (`Releases by semver bump`) as a `horizontal-bar` chart with numeric axis ticks and bar-end value labels.

#### Scenario: Releases chart uses horizontal-bar with zero pie charts
- **WHEN** `render_review_page()` renders review data holding `git.releases` counts.
- **THEN** Every emitted Chart.js spec has a kind other than `pie` or `doughnut`, and `chart-work-releases` has `kind == "horizontal-bar"` and `valueTitle == "Releases"`.

### Requirement: Executive summary highlights and per-section summaries
The rendered Project Review HTML page SHALL present an Executive Summary containing bullet-point highlights covering major outages or reliability issues, project trending direction, performance changes, and evals/self-improvement changes, and SHALL render a 1–3 sentence summary paragraph under every visible section heading.

#### Scenario: Rendered report includes executive highlights, section summaries, and distinct label chart colors
- **WHEN** `render_review_page()` renders a `ReviewData` payload with SRE, CI/CD, work breakdown, metrics, and catalog sections.
- **THEN** The Executive Summary renders bullet-point highlights covering outages/reliability, project direction, performance, and evals/quality; every visible section renders a 1–3 sentence `.section-summary` paragraph; report tables omit `Source` columns; and `chart-work-by-label` assigns the color keys `cat1`, `cat2` and `cat3` to `Issues closed`, `Pull requests merged`, and `Issues opened`.

### Requirement: Minimalist executive visual system for shared web UI
The compiled `devops-ui.{css,iife.js}` bundle SHALL style Project Review reports and Vue/Hummingbird GitHub Pages sites using border-minimal hairline layout rules, underline section navigation, non-bubbly dot-and-text semantic status indicators, and a restrained executive chart color palette across light and dark themes.

#### Scenario: Shared UI bundle builds cleanly and passes review and docs site checks
- **WHEN** `make web-ui` compiles `web/src/styles.css`, `web/src/theme.ts`, and `web/src/chartRenderer.ts`.
- **THEN** `src/devops_cli/roadmap/project_review/assets/ui/devops-ui.{css,iife.js}` compile with zero errors and `tests/roadmap/project_review/test_review_page.py` and `tests/docs/test_vue_pages.py` pass.

### Requirement: The page groups the narrative by section
The review page SHALL show the narrative in sections headed Overview, Functional changes and Reliability summary, with no model name and no text-generation instruction.

#### Scenario: The page groups the narrative by section
- **WHEN** A narrative has model paragraphs
- **THEN** the page renders a narrative

### Requirement: A value with no reading is not known
The review page SHALL show a number with no reading as `-` and its state as "Not known" with a dashed circle. A summary state SHALL be "OK" only when the page has each reading that can change it. A sentence SHALL name a value with no reading and SHALL NOT count it as 0. A source that answered with no row is a reading of 0. An SLO with too few events SHALL have no verdict.

#### Scenario: No burn rate and no CI run
- **WHEN** `render_review_page()` renders a review with no burn-rate reading and no CI run
- **THEN** the tile "Peak window burn rate" has the value `-` and the state "Not known", and the performance line of the executive summary has the state "Not known"

#### Scenario: An SLO with no event
- **WHEN** one of two SLOs has no event and the other SLO is met
- **THEN** the two tiles "SLOs met" have the state "Not known", and the summary says that 1 SLO had too few events

#### Scenario: A failure and a missing reading
- **WHEN** a container is throttled and the review has no CI run
- **THEN** the performance line has the state "Warn"

#### Scenario: A healthy state with a missing reading of the cluster
- **WHEN** each SLO is met and the OOM kills have no reading
- **THEN** the line "Outages & reliability" has the state "Not known" and names the OOM kills

#### Scenario: An intervention with no result
- **WHEN** one of two interventions is better and the other one has the verdict "too few"
- **THEN** the line "Evals & quality" has the state "Not known" and counts 1 intervention with no result

#### Scenario: A week with no reading of one metric
- **WHEN** the trend chart has 3 weeks and one metric has no reading in the second week
- **THEN** the line of this metric has a gap in the second week, and its last value is in the third week

#### Scenario: A source that answered with no row
- **WHEN** the query of the firing hours of the alerts gives no row
- **THEN** the tile "Distinct alerts fired" has the value 0 and the state "OK"

### Requirement: Colors of the chart series
A chart of the review page SHALL have at most 3 colored series and one neutral series. A series SHALL NOT have a status color. A chart with one series SHALL use the text color. An entity SHALL have the same color in each chart with 2 or more series.

#### Scenario: More than 3 failure classes
- **WHEN** the failures of a review have more than 3 classes
- **THEN** the failure chart shows the 3 largest classes and one neutral series "Other" with the sum of the rest

#### Scenario: One entity in two charts
- **WHEN** a review has the trend chart and the chart of the work by label
- **THEN** the closed issues have the same color in the two charts

### Requirement: The quality line warns for a job below 60
The line "Evals & quality" of the review page SHALL have the state "Warn" when a job has the grade `<60`, and it SHALL name such a job before each other job. When no job has a grade, the line SHALL NOT be "OK", and it SHALL say if each job had too few attempts or if there is no reading of the grades. A job with too few attempts SHALL NOT change the state when another job has a grade.

#### Scenario: The fourth job is below 60
- **WHEN** the grades of a week are 90, 90, 90 and `<60`
- **THEN** the line has the state "Warn", and the first job that it names is the one with `<60`

#### Scenario: Each job has too few attempts
- **WHEN** each job has the grade "too few", and the week has a signal-loop coverage
- **THEN** the line has the state "Not known" and says that no job had enough attempts for a grade

#### Scenario: The grades have no reading
- **WHEN** the review has no job grades, and one intervention is better
- **THEN** the line has the state "Not known" and says that there is no reading of the job grades

#### Scenario: Good tool calls and no self-improvement data
- **WHEN** the review has no self-improvement data, and 95 % of the tool calls succeeded
- **THEN** the line has the state "Not known", names the success rate, and says that it has no grade history

### Requirement: Keep the fallback functional change paragraph for a nonzero count
When the narrative falls back to data-only paragraphs, the project review page SHALL show the paragraph `Recorded <count> functional change entries.` for the numeric count of functional change entries of the window, including a count of 10.

#### Scenario: Ten functional changes with no model prose
- **WHEN** A project review has 10 functional change entries and generates a fallback narrative with no model prose
- **THEN** The rendered review contains the paragraph `Recorded 10 functional change entries.`

### Requirement: Omit the fallback functional change paragraph for a zero count
When the narrative falls back to data-only paragraphs and the review has 0 functional change entries, the project review page SHALL hold no fallback paragraph that reports functional change entries.

#### Scenario: Zero functional changes with no model prose
- **WHEN** A project review has 0 functional change entries and generates a fallback narrative with no model prose
- **THEN** The rendered review has no paragraph that reports functional change entries

### Requirement: Each line series has its dash pattern
The trend chart "Delivery volume trend across review windows" SHALL give each colored series the
dash pattern at its index in `SERIES_DASHES`, as it gives each entity its color. The neutral
`git.commits` series SHALL carry no dash pattern of its own. A chart with 1 series SHALL carry no
dash pattern.

#### Scenario: Four trend lines
- **WHEN** `build_metrics_charts` builds the trend chart of the closed issues, the merged pull
  requests, the opened issues and the commits
- **THEN** the closed issues have the dash `[]`, the merged pull requests have `[6, 3]` and the
  opened issues have `[8, 3, 2, 3]`, and the commits have no `dash`

#### Scenario: One trend line
- **WHEN** the trend chart has no reading of any metric except the commits
- **THEN** its only dataset has no `dash`

### Requirement: The line chart draws the dash pattern of each series
The web chart renderer SHALL set `borderDash` of each line dataset from the dash pattern of its
series, and SHALL draw a solid line for a series with no dash pattern.

#### Scenario: Four trend lines in a browser
- **WHEN** a browser opens a review page whose trend chart has the 4 series
- **THEN** the `borderDash` of the merged pull requests is `[6, 3]`, the one of the opened issues is `[8, 3, 2, 3]`, and the ones of the closed issues and the commits are empty

#### Scenario: One trend line in a browser
- **WHEN** a browser opens a review page whose trend chart has 1 series
- **THEN** its dataset has an empty `borderDash`

### Requirement: The legend of a line chart shows a line of the dash pattern of each series
The legend of a line chart SHALL show a line swatch in the color and with the dash pattern of the
series, in place of the box swatch of the other chart kinds.

#### Scenario: Four trend lines in a browser
- **WHEN** a browser opens a review page whose trend chart has the 4 series
- **THEN** the legend item of each series has the point style `line` and the `lineDash` of its
dataset

### Requirement: Each line series has its name at the end of its line
A line chart of the review page with 2 or more series SHALL draw the name of each series in the text
color at the end of its line, to the right of the last point of the line that has a value, so the
name is visible in a picture with no color. The label SHALL stay inside the canvas. Labels that would
overlap SHALL be placed one below the other, in the order of the lines. A line chart with 1 series
SHALL have no such label.

#### Scenario: Four trend lines in a browser
- **WHEN** a browser opens a review page whose trend chart has the 4 series
- **THEN** the name of each series is drawn in the text color to the right of its last point, and the
  end of each label is inside the canvas

#### Scenario: Three lines end near each other
- **WHEN** the last values of 3 series are 174, 171 and 168
- **THEN** their names are in this order from top to bottom, with one row for each name

#### Scenario: One line
- **WHEN** a line chart has 1 series
- **THEN** no name is drawn at the end of the line, and the plot keeps its full width

#### Scenario: Two lines end with the same value
- **WHEN** 2 series of a line chart have the same last value
- **THEN** both names are drawn at different heights, and neither name hides the other

### Requirement: A review page table shows an issue number as a reference
The shared table cell formatter of the project review page SHALL render a numeric value in an `item` or `issue` column as `#<number>` with no thousands separator. It SHALL keep every other numeric column in its formatted number form.

#### Scenario: Numeric item cell
- **WHEN** a review page renders an `Improvements and their effect` table row whose `item` is `7001`
- **THEN** the item cell text is `#7001` and holds no comma

#### Scenario: Numeric issue cell
- **WHEN** a review page renders an `Improvements and their effect` table row for an invalid signal line whose `issue` is `7001`
- **THEN** the issue cell text is `#7001` and holds no comma

### Requirement: A review page table shows a list cell as text
The shared table cell formatter of the project review page SHALL render a list or tuple cell value as its items separated by a comma and a space. An empty list or tuple SHALL render `-`.

#### Scenario: Flags list cell
- **WHEN** a review page renders an `Improvements and their effect` table row whose `flags` is `['spike', 'release']`
- **THEN** the flags cell text is `spike, release` and holds no bracket or quote

#### Scenario: Empty flags list cell
- **WHEN** a review page renders an `Improvements and their effect` table row whose `flags` is empty
- **THEN** the flags cell text is `-`

### Requirement: Name order for equal subsystem counts
The chart `chart-si-config-limits` of the project review page SHALL order its subsystems by the number of checked settings in each subsystem, in descending order, and SHALL order subsystems with the same number of checked settings by their name, in ascending order. The chart SHALL hold at most 12 subsystems.

#### Scenario: Two subsystems with equal counts
- **WHEN** the page builder receives checked settings of two subsystems that have the same total number of settings, one named `roadmap.zulu` and one named `roadmap.alpha`
- **THEN** the `labels` of chart `chart-si-config-limits` list `roadmap.alpha` before `roadmap.zulu`

#### Scenario: Tied subsystems at the 12-row cut
- **WHEN** the page builder receives checked settings of more than 12 subsystems that each hold the same number of settings
- **THEN** the `labels` of chart `chart-si-config-limits` hold 12 rows and are the 12 names that come first in ascending name order

### Requirement: Same chart across hash seeds
Two processes with a different `PYTHONHASHSEED` SHALL build the same chart `chart-si-config-limits` from the same checked settings. Its `labels` and its `datasets` SHALL hold the same order and the same values in both processes.

#### Scenario: Two hash seeds give the same chart
- **WHEN** a test builds the chart from one set of checked settings of more than 12 tied subsystems in one subprocess with `PYTHONHASHSEED=1` and in another with `PYTHONHASHSEED=2`
- **THEN** both subprocesses print the same `labels` and the same `datasets` for chart `chart-si-config-limits`
