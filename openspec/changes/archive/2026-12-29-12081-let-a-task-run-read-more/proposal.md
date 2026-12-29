# Proposal

## Why

A research item of the task job reads web pages with the tools of refine, so it stops after 3 page fetches and 10 searches while 200 requests and 300 tool calls of its own budget stay unused (#12081). The item #12076 asked for a comparison of 6 test tools: the run read no candidate page, ended `partly` and asked a person to read the pages. The fix gives each caller its own limit and gives the task row the limits it needs.

## What Changes

- `PageFetch` takes its page-fetch limit as the constructor argument `max_fetches`, with `CONST_ROADMAP_PAGE_FETCH_MAX` (3) as the default. Refine and the alternatives check pass nothing and keep 3 fetches.
- `InvestigationTools` takes its web search limit as the constructor argument `max_searches`, with `CONST_ROADMAP_REFINE_MAX_SEARCH_QUERIES` (10) as the default. Refine passes nothing and keeps 10 searches.
- `_first_page` of `ResearchAsk` reads the limit of the `PageFetch` instance that it uses, and not the constant, so a research lookup of a caller with 30 fetches tries its hits more than 3 times.
- `roadmap.task` gains two settings: `page_fetch_max` with default 30 (`DEFAULT_ROADMAP_TASK_PAGE_FETCH_MAX`) and `max_search_queries` with default 40 (`DEFAULT_ROADMAP_TASK_MAX_SEARCH_QUERIES`). `devops roadmap step task` passes both to `run_task_agent`, which gives them to its `PageFetch` and to its toolset. Each default gets a row of class `setting` in `tests/roadmap/test_roadmap_limit_classes.py`.
- `docs/roadmap/task.md` names both settings in its Settings table, and the generated pages (`docs/ENV_VARS.md`, `docs/CONFIGURATION.md`) are regenerated with `uv run devops docs generate`.

This is a behavior change that a caller observes: the tools accept a limit, the task run fetches up to 30 pages and sends up to 40 searches, and two settings and a document name the values. The change therefore carries a spec delta.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-page-fetch`: the requirement "A run has a limit of fetches" states the limit as the constructor argument `max_fetches` with 3 as the default, so a caller sets its own limit.
- `roadmap-ask-tools`: `_first_page` reads the page-fetch limit of its `PageFetch` instance.
- `roadmap-refine/investigation`: `InvestigationTools` takes its search limit as the constructor argument `max_searches` with 10 as the default; refine keeps 10.
- `roadmap-task`: the task limits are settings with defaults 30 and 40, and the task run gives them to its page-fetch and search tools.

## Impact

- `src/devops_cli/roadmap/page_fetch.py`, `src/devops_cli/roadmap/ask_tools.py`, `src/devops_cli/roadmap/refine/refine_investigation.py`, `src/devops_cli/roadmap/task_agent.py`, `src/devops_cli/commands/roadmap_step_task.py`.
- `src/devops_cli/config/defaults.py`, `src/devops_cli/config/settings.py`, `src/devops_cli/config/constants.py` (comments of the two constants; their values stay).
- Tests: `tests/roadmap/test_roadmap_page_fetch.py`, `tests/roadmap/test_roadmap_ask_tools.py`, `tests/roadmap/refine/test_roadmap_refine_investigation.py`, the new `tests/roadmap/test_roadmap_task_web_limits.py`, `tests/roadmap/test_roadmap_limit_classes.py`.
- Documents: `docs/roadmap/task.md`, and the generated `docs/ENV_VARS.md` and `docs/CONFIGURATION.md` through `uv run devops docs generate`.
- No dependency, no manifest and no service is touched. The change fits one pull request.

## Feasibility

**Premise verdict:** holds

Confirmed in the working tree. `page_fetch.py:122` compares the count of fetches with the constant `CONST_ROADMAP_PAGE_FETCH_MAX` (`config/constants.py:4176`, value 3) and `refine_investigation.py:506` compares the count of searches with `CONST_ROADMAP_REFINE_MAX_SEARCH_QUERIES` (`config/constants.py:4060`, value 10), with no argument that a caller can change. The task job constructs both tools: `task_agent.py:248` builds `PageFetch` and `task_agent.py:199` builds `TaskTools`, a subclass of `InvestigationTools` (`task_agent.py:177`), so a task run has the 3 and 10 of refine. Its own budget is `CONST_ROADMAP_TASK_MAX_REQUESTS` (200) and `CONST_ROADMAP_TASK_MAX_TOOL_CALLS` (300) at `config/constants.py:4166-4167`, so most of the budget is unused when a research run stops to read. `_first_page` compares with the same constant at `ask_tools.py:191`. `roadmap.task` is a settings section with four fields (`config/settings.py:2847-2885`) and defaults at `config/defaults.py:1287-1292`. ADR 0048 (`docs/adr/0048-job-limits-are-settings-with-soft-caps-and-hard-ceilings.md`) requires each count limit of a roadmap job to be a setting of `roadmap.<row>.*`. The issue #12081 is open in the snapshot, and its refine block records the proposed design that this change follows.

## Existing Tool Considered

The alternatives check of the item (2026-12-29) has the verdict `none` and names no tool: no external library sets a page-fetch limit and a search limit for this project's own `PageFetch` and `InvestigationTools` classes. The change edits those classes.

Written cost: about 45 lines of production code, 6 tests and 2 documentation rows, about 30,000 tokens and under 1 hour elapsed, and the same again to keep and fix it while the two tools change.

Internal code the change deletes: none. It changes two comparisons to read an instance field and adds a field to each of two dataclasses.

## Dependencies

None. `openspec list` lists 2 changes: this one and `10170-warning-alert-roadmaptoolerrorsrise`, which MODIFIES "An expired answer refreshes once" and ADDS two requirements in `roadmap-ask-tools`. This change adds one requirement to `roadmap-ask-tools` and names no requirement that 10170 touches, and no other capability of this change is touched by an active change.
