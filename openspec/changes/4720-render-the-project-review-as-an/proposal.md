# Proposal

## Why

The review writes `data.json` and no page, so the facts of a window reach a person only as raw JSON. A trial page had no viewport meta tag, no side gutter and no table views, and its SVGs were 693-838 px wide, so it was unreadable on a phone. #4720 gives the review one static page that follows the design spec.

## What Changes

- Add `vl-convert-python==1.9.0.post1` to the optional extra `review`, beside `lizard==1.26.1`, and add `playwright` to the `dev` group, so the page renders and the browser check runs where Chrome exists.
- Expose the shared HTML report environment as `report_environment(template_dir)` in `src/devops_cli/design/report.py`, with HTML autoescape and `StrictUndefined`, and make the private builder call it.
- Add the `colors` map to `src/devops_cli/roadmap/project_review/catalog.yaml`, its enum to `catalog.schema.json` and its field to `Catalog`, so each review entity takes a series role of the design tokens.
- Build each chart figure as a Vega-Lite v6 spec file from its fact id, with the width of its kind and the entities in role order as the color domain; the written spec holds no config and no color, and the renderer merges `vega_config(mode)` at render time.
- Give a figure only to a fact that records a sample size: a fact whose `n` is null keeps its value in the summary table of its section and gets no caption, no SVG and no table view.
- Give a figure of fewer than 5 samples a table view and no chart, because a table has no Vega-Lite mark.
- Refuse a bar or area mark with a zero baseline off and a quantitative axis title with no unit, and keep the chart text as `<text>` with an accessible name.
- Render the page through the shared report environment with the token CSS and `report.css` inline, a viewport meta tag, a `padding-inline` gutter, the light and dark SVG of each width, a numbered caption and a `<details>` table view per figure.
- Add `devops roadmap review rebuild <data.json>`, which writes `review.html`, `summary.md` and one `charts/<id>.vl.json` per chart figure beside the data with no request, with its help and message entries in the English catalog.
- Add the Playwright check at 400 px and 1280 px in light and dark, which skips when no Chrome launches.
- Regenerate `docs/CLI_REFERENCE.md` and `docs/commands/roadmap.md` with `uv run devops docs generate`.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-project-review`: Review extra pins the chart renderer, Each chart figure is a Vega-Lite spec by fact id, Spec walker refuses a misleading axis, Figure kind by n, Figure width by kind, SVG keeps its text and its accessible name, Page shell with viewport and gutter, Caption and table view per figure, Static page with no script or URL, Seven-day page size, Offline rebuild of the page, Browser check of the page, Generated command docs row

## Impact

- Code: `pyproject.toml`, `uv.lock`, `src/devops_cli/design/report.py`, `src/devops_cli/roadmap/project_review/catalog.py`, `src/devops_cli/roadmap/project_review/catalog.schema.json`, `src/devops_cli/roadmap/project_review/catalog.yaml`, `src/devops_cli/roadmap/project_review/figures.py`, `src/devops_cli/roadmap/project_review/page.py`, `src/devops_cli/roadmap/project_review/templates/review.html.j2`, `src/devops_cli/commands/roadmap_review.py`, `src/devops_cli/roadmap/project_review/rebuild.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/messages.py`
- Documents: `docs/CLI_REFERENCE.md`, `docs/commands/roadmap.md`
- Tests: `tests/design/test_report_template.py`, `tests/roadmap/project_review/test_review_catalog.py`, `tests/roadmap/project_review/test_review_figures.py`, `tests/roadmap/project_review/test_review_page.py`, `tests/roadmap/project_review/test_review_page_browser.py`, `tests/roadmap/project_review/test_review_rebuild.py`

## Feasibility

- Each line below names a call of this run or a probe line; no line claims a read that the run did not make, and the run made no call that a line leaves out.
- The probe line ``The path `report.css` is no file at the root of the staging commit. These files of the commit are candidates: `src/devops_cli/design/css/report.css`. No commit in the history deleted or renamed it.`` confirms the stylesheet of the design spec at its real path, and `read_file src/devops_cli/design/report.py` showed `src/devops_cli/design/report.py:21:_REPORT_CSS_PATH: Final[str] = "css/report.css"`, so the page inlines a file that exists.
- The probe lines ``The path `1.9.0.post1` is no file of the staging commit.`` and ``The path `devops_cli.design` is no file of the staging commit.`` name a package version and a module, not a path, so the issue cites no file that a commit removed.
- The probe line ``The path `summary.md` is no file of the staging commit.`` names a file that the rebuild creates, so it is no false premise.
- `list_files src/devops_cli/roadmap/project_review` showed `catalog.py`, `catalog.yaml`, `catalog.schema.json`, `data.py`, `review.py`, `facts.py`, `window.py` and no page, figure, template or rebuild module, so the facts of #4686 and the catalog of #4692 are in the tree and this plan creates the page, figure and rebuild modules.
- `list_files tests/roadmap/project_review` showed `test_review_catalog.py`, `test_review_facts.py` and eight more modules, and no page, figure, rebuild or browser test module, so the plan creates those four modules.
- `file_symbols src/devops_cli/design/charts.py` showed `vega_config` at line 62, `render_svg_pair` at line 173 and `_color_str` at line 58, and `search_code` with the text `_PX_PER_REM` showed `src/devops_cli/design/charts.py:36:_PX_PER_REM: Final[float] = 16.0` and `src/devops_cli/design/charts.py:37:_MIN_FONT_SIZE: Final[float] = 12.0`, so the chart config of #4758 exists and holds the 12 px floor.
- `file_symbols src/devops_cli/design/charts.py` showed `src/devops_cli/design/charts.py:62:def vega_config(mode: ThemeMode = "light") -> dict[str, Any]:`, so the chart config of the design spec exists and takes the mode.
- `read_file src/devops_cli/design/charts.py` in the earlier round showed `bg = _color_str(t, "color-bg")` and the category range at lines 128 to 134, so `vega_config(mode)` returns token hex values and a category range, and a written spec file that holds no config passes the hex scan.
- `file_symbols src/devops_cli/design/report.py` showed `report_css` at line 26, `_report_environment` at line 34 and `render_report` at line 61, and `read_file src/devops_cli/design/report.py` showed `src/devops_cli/design/report.py:38: autoescape=True,`, so the shared HTML environment exists, is private, and takes a fixed template folder.
- `read_file pyproject.toml` showed `pyproject.toml:101:review = ["lizard==1.26.1"]`, `pyproject.toml:103:report = [` and `pyproject.toml:105:"vl-convert-python==1.9.0.post1",`, so the renderer pin sits in `report` and the change adds the same pin to `review`, which the owner decision of 2026-11-11 names.
- `read_file pyproject.toml` showed `pyproject.toml:112:dev = [` and its entries to line 148, and the earlier `search_code` with the text `playwright` found no match in `pyproject.toml` or `src/`, so the `dev` group holds no Playwright and the plan adds it.
- `read_file src/devops_cli/commands/roadmap_review.py` showed `src/devops_cli/commands/roadmap_review.py:41:review_app = new_typer(help=HELP.roadmap.review_app, no_args_is_help=True)` and `src/devops_cli/commands/roadmap_review.py:57:@review_app.command("run", help=HELP.roadmap.review_run)`, so the rebuild subcommand joins a group that exists.
- `read_file src/devops_cli/roadmap/project_review/data.py` in the earlier round showed `n: int | None = Field(description="The number of items that give the value, or null.")` at line 74, `class ReviewData(BaseModel):` at line 244 and `def write_review(data: ReviewData, folder: Path) -> Path:` at line 274, so `data.json` is the saved input of the rebuild and a sample size can be null.
- `search_code` with the text `n=entry.get("n")` over `src/devops_cli/roadmap/project_review/catalog.py` showed only `src/devops_cli/roadmap/project_review/catalog.py:330:n=entry.get("n"),`, so a fact whose catalog entry holds no `n` keeps a null sample size.
- `search_code` with the text `colors:` over `src/devops_cli/roadmap/project_review` found no match, and the earlier `read_file src/devops_cli/roadmap/project_review/catalog.yaml` showed `version: 1` at line 25, `sections:` at line 26 and `facts:` at line 40, so the catalog holds no color map and the issue asks to create one.
- `read_file src/devops_cli/roadmap/project_review/catalog.py` in the earlier round showed `class Catalog` at line 160 with the fields `sections`, `readers`, `facts` and `disagreements`, so the color map is a new field of that dataclass and of its schema.
- `search_code` with the text `- id: ` over `src/devops_cli/roadmap/project_review/catalog.yaml` listed 86 fact ids, the first at `src/devops_cli/roadmap/project_review/catalog.yaml:42:- id: listing.issues_opened`, so the guard over the facts is a guard over 86 entries and the page test enumerates each of them.
- The `colors` map is new, so the plan decides each of its 3 entries: `roadmap-service` takes `cat.1`, `github` takes `cat.2` and `prometheus` takes `cat.3`. The catalog test enumerates the map and fails on a value outside `COLOR_ROLES` and on an entity with no role.
- `read_spec roadmap-project-review` gave the purpose and 68 requirement names, and none of the 14 added names repeats one, so the delta adds requirements and modifies none.
- `read_file docs/DESIGN.md` in the earlier round showed `docs/DESIGN.md:262:| Reports | One HTML file with the token CSS and the shared` and `docs/DESIGN.md:264:| Charts in code | Altair with vl-convert, as the optional extra`, so the design spec fixes one report page, the CSS mode switch and the Vega-Lite renderer.
- `search_code` with the text `min-width` over `src/devops_cli/design/css/report.css` showed `src/devops_cli/design/css/report.css:188:min-width: var(--size-chart-min);` and `@media (min-width: 40rem)` at line 252, so the shared stylesheet sets a chart floor that the review page overrides with its own widths.
- `read_file src/devops_cli/lang/__init__.py` showed `src/devops_cli/lang/__init__.py:32:def __getattr__(name: str) -> Any:` and the `_ATTR_MAP` of six catalog names, so the router loads a catalog module on first access and holds no help text.
- `list_files tests/design` showed `test_report_template.py` and `test_charts.py`, `list_files docs/commands` showed `roadmap.md`, and the earlier `list_files` at the root showed `uv.lock`, so every path that the plan reads or changes exists.
- No function that the plan calls needs a checkout, a client or a network: `report_environment(template_dir)` and `report_css()` read package data, `vega_config(mode)` reads the token modules, `load_catalog()` reads the shipped YAML, `write_review(data, folder)` writes a folder, `vl_convert.vegalite_to_svg` renders in process, and `rebuild_review(data_path)` reads the `<data.json>` argument.
- Each verify program comes from the runner image: `uv` and `pytest` are runner tools, and `vl_convert` comes from the `review` extra of the lock. A failure of `uv run devops ci test` stops the step with class `test`, and a failure of `uv run devops ci lockfile` or `uv run devops ci docs` stops it as a failed check of the same class.
- The browser module needs Chrome, which is `NOT_IN_RUNNER`: `playwright.sync_api` launches the runner's Chrome through its `chrome` channel and the module skips when the launch fails, so it skips in the implement pod under `readOnlyRootFilesystem: true` and `runAsNonRoot: true`, writes only under `tmp_path`, and runs in the CI test job of the GitHub runner.
- The first checks of the implementation against the real system are `uv run devops ci lockfile` after the pin, `uv run devops ci test tests/design/test_report_template.py`, `uv run devops ci test tests/roadmap/project_review/test_review_figures.py`, `uv run devops ci test tests/roadmap/project_review/test_review_page.py tests/roadmap/project_review/test_review_page_browser.py`, `uv run devops ci test tests/roadmap/project_review/test_review_rebuild.py` and `uv run devops ci docs`.
- No group moves or renames a module under `src/devops_cli/`, so the plan rewrites no import, quoted target, logger name or snapshot file.

## Existing Tool Considered

vl-convert-python 1.9.0.post1 (BSD-3-Clause, maintained, last activity 2026-01-21) renders each Vega-Lite v6 spec to static SVG with no browser and no JavaScript on the page, and Jinja2 renders the page; both are already in use. The page shell, the spec walker, the table views and the rebuild command stay project code: about 80k tokens to build, keep and fix, and 2 to 3 days elapsed.

## Dependencies

- #4686: comes first, because the review needs the saved `data.json`; `src/devops_cli/roadmap/project_review/review.py` holds `run_review` in the staged tree.
- #4692: comes first, because the page takes the fact ids and the entity roles from the catalog; `src/devops_cli/roadmap/project_review/catalog.py` holds `load_catalog` in the staged tree.
- #4738: comes first, because the chart config reads the token values; `src/devops_cli/design/tokens-base.json` holds them in the staged tree.
- #4754: comes first, because the page reuses the shared report environment and stylesheet; `src/devops_cli/design/report.py` holds `report_css` and the environment in the staged tree.
- #4758: comes first, because the figures take their config from `vega_config` and render through vl-convert; `src/devops_cli/design/charts.py` holds both in the staged tree.
- #7744: shares `docs/CLI_REFERENCE.md`, which both regenerate; whichever merges second regenerates that page again.
