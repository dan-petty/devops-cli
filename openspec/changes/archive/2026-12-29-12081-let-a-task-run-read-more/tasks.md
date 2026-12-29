# Tasks

## 1. behavior — PageFetch takes its limit

- [x] 1.1 Add the failing tests to `tests/roadmap/test_roadmap_page_fetch.py`: `PageFetch` with no limit argument gives page text for 3 pages and the limit message on the 4th, and `PageFetch("refine", max_fetches=30)` gives page text for 30 pages and the limit message on the 31st. Use the `service` fixture of that file (`BrowserFake`) and build the state with `offer`, as `_found` does at `tests/roadmap/test_roadmap_page_fetch.py:66-69`.
  Verification: `uv run pytest -n 4 tests/roadmap/test_roadmap_page_fetch.py -k limit`
- [x] 1.2 Add `max_fetches: int = CONST_ROADMAP_PAGE_FETCH_MAX` to the fields of `PageFetch` (`src/devops_cli/roadmap/page_fetch.py:101-106`), compare `self.fetches >= self.max_fetches` at `page_fetch.py:122`, and state the instance limit in the module docstring at `page_fetch.py:11` and in the comment of `CONST_ROADMAP_PAGE_FETCH_MAX` at `src/devops_cli/config/constants.py:4173-4176`.
  Verification: `uv run pytest -n 4 tests/roadmap/test_roadmap_page_fetch.py tests/roadmap/test_roadmap_alternatives.py`

## 2. behavior — The first page helper reads the instance limit

- [x] 2.1 Add the failing tests to `tests/roadmap/test_roadmap_ask_tools.py` beside `test_a_hit_with_no_page_tries_the_next_hit` (`:567`): a lookup whose `PageFetch` has `max_fetches=30` tries the page of the next hit after the third fetch when the first hit gives no page, and stops at its 30th fetch with the failure of the last load. Build the `PageFetch` in the test, not with the file's `fake_pages` fixture (`tests/roadmap/test_roadmap_ask_tools.py:43`).
  Verification: `uv run pytest -n 4 tests/roadmap/test_roadmap_ask_tools.py -k "first or limit"`
- [x] 2.2 Replace the comparison with `CONST_ROADMAP_PAGE_FETCH_MAX` in `_first_page` (`src/devops_cli/roadmap/ask_tools.py:191`) with `self.pages.max_fetches`, and remove the import at `ask_tools.py:17` where `! git grep -n CONST_ROADMAP_PAGE_FETCH_MAX src/devops_cli/roadmap/ask_tools.py` finds nothing. Leave the comparison in `_fetch_cited_body_urls` (`src/devops_cli/roadmap/refine/refine.py:5643`) as it is.
  Verification: `uv run pytest -n 4 tests/roadmap/test_roadmap_ask_tools.py`

## 3. behavior — The search limit is an argument of InvestigationTools

- [x] 3.1 Add the failing tests to `tests/roadmap/refine/test_roadmap_refine_investigation.py` beside `test_web_search_adds_each_url_and_stops_at_its_cap` (`:434`): `InvestigationTools` with no `max_searches` runs 10 searches and refuses the 11th, `InvestigationTools(..., max_searches=40)` runs 40 and refuses the 41st, and a refine investigation with the default settings keeps 10 searches and 3 page fetches. Use the `web` fixture of the refine tests as that test does.
  Verification: `uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_investigation.py -k "search"`
- [x] 3.2 Add `max_searches: int = CONST_ROADMAP_REFINE_MAX_SEARCH_QUERIES` to the fields of `InvestigationTools` (`src/devops_cli/roadmap/refine/refine_investigation.py:336-343`), compare `self.searches >= self.max_searches` at `refine_investigation.py:506`, and state the instance limit in the class docstring at `refine_investigation.py:331`.
  Verification: `uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_investigation.py tests/roadmap/test_roadmap_tool_error_classes.py tests/roadmap/test_roadmap_resolve.py`

## 4. behavior — The task limits are settings and the task run uses them

- [x] 4.1 Add the failing tests in `tests/roadmap/test_roadmap_task_web_limits.py`: the default settings give `roadmap.task.page_fetch_max` 30 and `roadmap.task.max_search_queries` 40, and a `config` fixture value of 5 and 8 reaches the settings; a task run with a scripted model (`ModelScript` from `tests.support.model_script`) and the default settings fetches 31 https URLs named in the item text and gets page text for 30 and the limit message for the 31st, using the `browser_server` fixture (`BrowserFake`) and `config(browser={"url": ...})` as `tests/roadmap/test_roadmap_page_fetch.py:48` does; another run with the default settings sends 41 searches with the `web` fixture and gets 40 answers and the search limit message on the 41st; and the step passes the configured limits, with `devops_cli.roadmap.run.status_clone`, `devops_cli.roadmap.task_agent.run_task_agent`, `devops_cli.ai.client.factory.get_task_model`, `devops_cli.github.session.get_github_session` and `devops_cli.roadmap.task_due.follow_ups` replaced by fakes, so that `run_task_agent` receives `page_fetch_max=5` and `max_search_queries=8`. Build the runs as `_run` does at `tests/roadmap/test_roadmap_task_agent.py:65-77`, with `fetch=True`.
  Verification: `uv run pytest -n 4 tests/roadmap/test_roadmap_task_web_limits.py`
- [x] 4.2 Add `DEFAULT_ROADMAP_TASK_PAGE_FETCH_MAX: int = 30` and `DEFAULT_ROADMAP_TASK_MAX_SEARCH_QUERIES: int = 40` to `src/devops_cli/config/defaults.py` beside the other `roadmap.task` defaults (`:1287-1292`), and the fields `page_fetch_max` and `max_search_queries`, each `Annotated[int, Variable()]` with `ge=1` and a description, to `RoadmapTaskConfig` in `src/devops_cli/config/settings.py` (`:2847-2885`).
  Verification: `uv run pytest -n 4 tests/config/ tests/config/test_roadmap_job_limit_settings.py`
- [x] 4.3 Pass the limits through the task run: add the keyword arguments `page_fetch_max: int = DEFAULT_ROADMAP_TASK_PAGE_FETCH_MAX` and `max_search_queries: int = DEFAULT_ROADMAP_TASK_MAX_SEARCH_QUERIES` to `run_task_agent` (`src/devops_cli/roadmap/task_agent.py:230`), build `PageFetch(TOOLSET_REFINE, named=..., max_fetches=page_fetch_max)` at `task_agent.py:248`, add `max_searches` to `task_tools` and pass it to `TaskTools` (`task_agent.py:190-199`), and pass `page_fetch_max=limits.page_fetch_max` and `max_search_queries=limits.max_search_queries` from `_agent_of` (`src/devops_cli/commands/roadmap_step_task.py:151-166`).
  Verification: `uv run pytest -n 4 tests/roadmap/test_roadmap_task_web_limits.py tests/roadmap/test_roadmap_task_agent.py tests/roadmap/test_roadmap_task_row.py`
- [x] 4.4 Add one row of class `setting` with a reason for each new default to the registry of `tests/roadmap/test_roadmap_limit_classes.py`, beside the `DEFAULT_ROADMAP_TASK_*` rows at `:896-924`.
  Verification: `uv run pytest -n 4 tests/roadmap/test_roadmap_limit_classes.py`

## 5. documents — The task page and the generated pages name the limits

- [x] 5.1 Add the two rows to the Settings table of `docs/roadmap/task.md` (`:41-47`): `roadmap.task.page_fetch_max` with default 30 and the most page fetches of one run, and `roadmap.task.max_search_queries` with default 40 and the most web searches of one run. Name both limits in the Agent step paragraph of that page where it names the tools of the investigation.
  Verification: `git grep -n -F -e 'roadmap.task.page_fetch_max' -e 'roadmap.task.max_search_queries' -- docs/roadmap/task.md`
- [x] 5.2 Regenerate the generated pages with `uv run devops docs generate`, so that `docs/ENV_VARS.md` and `docs/CONFIGURATION.md` hold the two new settings.
  Verification: `uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the merge, run `uv run pytest -n 4 tests/roadmap/test_roadmap_task_web_limits.py` on the merged `main` and post in one comment on #12081 that the 30-fetch and 40-search runs pass.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
