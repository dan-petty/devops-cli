# Tasks

## 1. Pin the review renderer and the browser test client

Kind: other. Reads: `pyproject.toml`. Changes: `pyproject.toml`, `uv.lock`.

- [ ] 1.1 Add `vl-convert-python==1.9.0.post1` to the `review` extra of `pyproject.toml`, beside `lizard==1.26.1`, and add `playwright` to the `dev` group with `uv add --dev playwright`, which pins its release in `uv.lock`. `pyproject.toml` holds both pins
  - Verification: `$ uv run devops ci lockfile` passes

## 2. Expose the shared HTML report environment

Kind: behavior. Reads: `src/devops_cli/design/report.py`, `tests/design/test_report_template.py`, `tests/review/test_report.py`. Changes: `src/devops_cli/design/report.py`, `tests/design/test_report_template.py`.
Adds: `report_environment`

- [ ] 2.1 `test_report_environment_autoescapes_a_review_template` in `tests/design/test_report_template.py`
  - Verification: `$ uv run devops ci test tests/design/test_report_template.py` fails on the base
- [ ] 2.2 Add `report_environment(template_dir: Path) -> SandboxedEnvironment` to `src/devops_cli/design/report.py`: a sandboxed environment with `autoescape=True`, `StrictUndefined`, `trim_blocks` and `lstrip_blocks`, whose loader reads `template_dir`. Make the private `_report_environment()` call it with the shared templates folder, so the shared report and the review page use one environment. The test renders a template of a temporary folder whose title holds a less-than sign and asserts that the page shows the escaped form
  - Verification: `$ uv run devops ci test tests/design/test_report_template.py` passes

## 3. Map each review entity to a series role

Kind: behavior. Reads: `src/devops_cli/roadmap/project_review/catalog.py`, `src/devops_cli/roadmap/project_review/catalog.schema.json`, `src/devops_cli/roadmap/project_review/catalog.yaml`, `tests/roadmap/project_review/test_review_catalog.py`, `tests/commands/test_roadmap_review.py`, `tests/roadmap/project_review/test_review_dispatch.py`, `tests/roadmap/project_review/test_review_facts.py`, `tests/roadmap/project_review/test_review_functional.py`, `tests/roadmap/project_review/test_review_readers.py`. Changes: `src/devops_cli/roadmap/project_review/catalog.py`, `src/devops_cli/roadmap/project_review/catalog.schema.json`, `src/devops_cli/roadmap/project_review/catalog.yaml`, `tests/roadmap/project_review/test_review_catalog.py`.
Adds: `COLOR_ROLES`

- [ ] 3.1 `test_catalog_colors_assign_each_entity_a_series_role` in `tests/roadmap/project_review/test_review_catalog.py`
  - Verification: `$ uv run devops ci test tests/roadmap/project_review/test_review_catalog.py` fails on the base
- [ ] 3.2 Add `COLOR_ROLES: Final[tuple[str, ...]] = ("cat.1", "cat.2", "cat.3")` to `src/devops_cli/roadmap/project_review/catalog.py` and a `colors` mapping to `Catalog`, each value a role of `COLOR_ROLES`. Add the same enum to `catalog.schema.json` and a `colors` section to `catalog.yaml` with the three entities of the review series: `roadmap-service` is `cat.1`, `github` is `cat.2` and `prometheus` is `cat.3`. The test loads the shipped catalog, asserts that each value is a member of `COLOR_ROLES`, and asserts that a load fails on a role outside it
  - Verification: `$ uv run devops ci test tests/roadmap/project_review/test_review_catalog.py` passes

## 4. Build the Vega-Lite spec of each chart figure

Kind: behavior. Reads: `src/devops_cli/design/charts.py`, `src/devops_cli/roadmap/project_review/data.py`, `src/devops_cli/roadmap/project_review/catalog.py`, `docs/DESIGN.md`. Changes: `src/devops_cli/roadmap/project_review/figures.py` (new), `tests/roadmap/project_review/test_review_figures.py` (new).
Adds: `ReviewFigure`, `figure_kind`, `figure_spec`, `render_spec`, `spec_problems`, `svg_markup`

- [ ] 4.1 `test_figure_spec_holds_the_fact_data_and_no_color` in `tests/roadmap/project_review/test_review_figures.py`
  - Verification: `$ uv run devops ci test tests/roadmap/project_review/test_review_figures.py` fails on the base
- [ ] 4.2 Add `src/devops_cli/roadmap/project_review/figures.py`. `ReviewFigure` holds the fact id, the caption, n as a recorded integer, the window and the rows. `figure_kind(n: int)` gives `histogram` over 200, `strip` from 5 to 200 and `table` under 5; it takes no null, because `n` of `src/devops_cli/roadmap/project_review/data.py` is optional and the page group gives a figure only to a fact that records it. `figure_spec(figure, *, width, roles)` gives the spec that `charts/<id>.vl.json` holds for a chart figure: the Vega-Lite v6 `$schema`, `data.values` from the fact, the mark of the kind, a color scale whose domain lists the entities in catalog role order with no range, and width 360, or 720 for a time-series, scatter or burn-rate chart; it holds no config and no color literal. It returns no spec for a table figure, because Vega-Lite has no table mark. `render_spec(spec, *, mode)` returns a copy with `config` set to `vega_config(mode)` of `src/devops_cli/design/charts.py`. `svg_markup(spec, *, mode, title, description)` renders that copy through `vl_convert.vegalite_to_svg` and adds `role="img"`, a `<title>` and a `<desc>` to the root element. `spec_problems(spec)` names a bar or area mark whose `scale.zero` is false and a quantitative axis whose title has no unit in parentheses. The test writes the failing case first: one fact of each kind, the four sample sizes, a zero-false bar, an axis title with no unit, the config that reaches the renderer, the text elements of an SVG, no spec for the table kind, and a search for a hex color literal in the spec text
  - Verification: `$ uv run devops ci test tests/roadmap/project_review/test_review_figures.py` passes

## 5. Render the review page with captions and table views

Kind: behavior. Reads: `src/devops_cli/design/report.py`, `src/devops_cli/design/css/report.css`, `src/devops_cli/roadmap/project_review/data.py`, `src/devops_cli/roadmap/project_review/figures.py`. Changes: `src/devops_cli/roadmap/project_review/page.py` (new), `src/devops_cli/roadmap/project_review/templates/review.html.j2` (new), `tests/roadmap/project_review/test_review_page.py` (new), `tests/roadmap/project_review/test_review_page_browser.py` (new).
Adds: `page_figures`, `render_review_page`

- [ ] 5.1 `test_page_holds_one_viewport_meta_and_the_inline_report_css` in `tests/roadmap/project_review/test_review_page.py`
  - Verification: `$ uv run devops ci test tests/roadmap/project_review/test_review_page.py tests/roadmap/project_review/test_review_page_browser.py` fails on the base
- [ ] 5.2 Add `page_figures(data)` and `render_review_page(data)` to `src/devops_cli/roadmap/project_review/page.py`, and the template `src/devops_cli/roadmap/project_review/templates/review.html.j2`. `page_figures` gives a `ReviewFigure` for each fact that holds a value and a recorded `n`; a fact with a null `n`, such as the issues-opened count, goes to the summary table of its section and gets no figure, so no caption states a missing sample size and `figure_kind` takes no null. `render_review_page` renders through `report_environment` of `src/devops_cli/design/report.py` with the template, the escaped title, the summary table of every fact, `report_css()` inline in one `<style>` element, one viewport meta tag and a `padding-inline` gutter. The template holds the light and dark SVG of the narrow width, and of the wide width for the three wide kinds, with the CSS switch of `prefers-color-scheme` and `data-theme`, a 40rem media rule for the width, a numbered caption with n and the window, and one `<details>` table view per figure. A figure whose kind is a table view holds no SVG, and its `<details>` table view holds its rows. `tests/roadmap/project_review/test_review_page.py` writes a fixture review data file of each window kind under `tmp_path` and asserts the shell, the captions, the table views, `test_fact_with_no_sample_size_gets_no_figure`, `test_table_figure_holds_no_svg`, no `<script>` element, no absolute URL, no hex color literal in the template or in a built spec file, and a 7-day page of 1,200,000 bytes or less. `tests/roadmap/project_review/test_review_page_browser.py` holds `test_no_horizontal_scroll`, `test_chart_text_at_least_12_px` and `test_mode_switch`: it opens the built page through a file URL, launches Chrome through the `chrome` channel, skips when the launch fails, and checks 400 px and 1280 px in light and dark
  - Verification: `$ uv run devops ci test tests/roadmap/project_review/test_review_page.py tests/roadmap/project_review/test_review_page_browser.py` passes

## 6. Add the review rebuild command

Kind: behavior. Reads: `src/devops_cli/commands/roadmap_review.py`, `src/devops_cli/roadmap/project_review/page.py`, `src/devops_cli/roadmap/project_review/figures.py`, `src/devops_cli/roadmap/project_review/data.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/messages.py`, `tests/lang/test_language_catalogs.py`, `tests/commands/test_roadmap_review.py`, `tests/roadmap/implement/test_roadmap_implement_amend.py`, `tests/roadmap/refine/test_roadmap_refine_tracker.py`, `tests/roadmap/stage/test_roadmap_stage_module_test_order.py`, `tests/roadmap/stage/test_roadmap_stage_paths.py`, `tests/roadmap/stage/test_roadmap_stage_trace_subject.py`. Changes: `src/devops_cli/commands/roadmap_review.py`, `src/devops_cli/roadmap/project_review/rebuild.py` (new), `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/messages.py`, `tests/roadmap/project_review/test_review_rebuild.py` (new).
Adds: `rebuild_review`, `summary_markdown`

- [ ] 6.1 `test_rebuild_writes_page_summary_and_charts_with_no_request` in `tests/roadmap/project_review/test_review_rebuild.py`
  - Verification: `$ uv run devops ci test tests/roadmap/project_review/test_review_rebuild.py` fails on the base
- [ ] 6.2 Add `rebuild_review(data_path: Path) -> list[Path]` and `summary_markdown(data) -> str` to `src/devops_cli/roadmap/project_review/rebuild.py`: read the review data file into `ReviewData`, build each figure that has a sample size and keep every other fact in the summary, write `review.html`, `summary.md` and one `charts/<id>.vl.json` per chart figure beside the data, write no spec file for a table figure, and send no request. Register `rebuild` on `review_app` in `src/devops_cli/commands/roadmap_review.py` with the data file argument, add its help entry to the roadmap help class of `src/devops_cli/lang/en/help.py`, and add its written-files message to the roadmap message class of `src/devops_cli/lang/en/messages.py`. The test patches the HTTP client to fail on any request, runs the command on a fixture review data file, and asserts exit 0, the three written files, and no spec file for the table figure
  - Verification: `$ uv run devops ci test tests/roadmap/project_review/test_review_rebuild.py` passes

## 7. Regenerate the command reference

Kind: other. Reads: `docs/CLI_REFERENCE.md`, `docs/commands/roadmap.md`. Changes: `docs/CLI_REFERENCE.md`, `docs/commands/roadmap.md`.

- [ ] 7.1 Run `uv run devops docs generate` and commit `docs/CLI_REFERENCE.md` and `docs/commands/roadmap.md`. Both list the new review rebuild subcommand with its data file argument. Never edit a generated document by hand
  - Verification: `$ uv run devops ci docs` passes
- [ ] 7.2 Regenerate `docs/CLI_REFERENCE.md` and `docs/commands/roadmap.md` with `uv run devops docs generate`, never by hand
  - Verification: `$ uv run devops ci docs` passes

## Criteria

- Group 4: the spec walker fails on a bar or area with `scale.zero` false, and on a quantitative axis title with no unit;
- Group 5: every figure has a numbered caption with n and the window, and a table view;
- Group 4: every narrow SVG is 360 px wide or less;
- Group 5: the page has no script and no external URL, except relative font files;
- Group 5: the 7-day page is 1.2 MB raw or less;
- Group 5: no hex literal is in the templates or the specs.
- Group 5: no horizontal page scroll;
- Group 5: chart text is 12 px or more;
- Group 5: `prefers-color-scheme` and `data-theme` switch the SVGs.

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
