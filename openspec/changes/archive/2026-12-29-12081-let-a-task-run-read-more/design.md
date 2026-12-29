# Design

## Context

See proposal.md — Why. The current state that shapes the approach:

- `PageFetch` is a mutable dataclass with the fields `toolset`, `named`, `comment_urls`, `found`, `fetches` and `fetched` (`src/devops_cli/roadmap/page_fetch.py:101-106`). `page_of` asks `self.fetches >= CONST_ROADMAP_PAGE_FETCH_MAX` before it sends a request (`page_fetch.py:122`) and answering with `CONST_ROADMAP_PAGE_FETCH_RESULT_LIMIT` and `texts.page_fetch_limit` ("The page fetch limit for this item is reached.").
- `InvestigationTools` is a dataclass whose fields include `searches: int = 0` (`src/devops_cli/roadmap/refine/refine_investigation.py:340`). `search_web` asks `self.searches >= CONST_ROADMAP_REFINE_MAX_SEARCH_QUERIES` and answers "The search limit for this item is reached." (`refine_investigation.py:506-507`).
- The alternatives check has its own search tool with its own limit `CONST_ROADMAP_ALTERNATIVES_MAX_SEARCHES` (10) (`src/devops_cli/roadmap/alternatives.py:571`, constant at `src/devops_cli/config/constants.py:4294`). It does not use `InvestigationTools.search_web`.
- The named-URL fetches of refine (`_fetch_cited_body_urls`, `src/devops_cli/roadmap/refine/refine.py:5643`) compare `body_pages.fetches` with `CONST_ROADMAP_PAGE_FETCH_MAX`, and `_page_fetch` builds `body_pages` with no limit argument (`refine.py:5656-5660`).
- The task job builds `PageFetch(TOOLSET_REFINE, named=named_urls(title, body))` and passes it to `task_tools` (`src/devops_cli/roadmap/task_agent.py:248`, `:190-199`, `:253`). `TaskTools` subclasses `InvestigationTools` (`task_agent.py:177`). `_agent_of` reads `settings.roadmap.task` and passes each field to `run_task_agent` (`src/devops_cli/commands/roadmap_step_task.py:146-166`), and `run_task_agent` takes those values as keyword arguments (`task_agent.py:230-247`).
- `RoadmapTaskConfig` holds `mode`, `token_budget`, `time_limit_minutes`, `read_max_chars` and `max_actions` (`src/devops_cli/config/settings.py:2847-2885`), with defaults at `src/devops_cli/config/defaults.py:1287-1292`. None of its numeric fields sets `le=`.
- `tests/roadmap/test_roadmap_limit_classes.py` holds one row for each numeric `CONST_ROADMAP_*` and `DEFAULT_ROADMAP_*` name, with a class and a reason (`tests/roadmap/test_roadmap_limit_classes.py:36-39` names the two prefixes; the `DEFAULT_ROADMAP_TASK_*` rows are at `:896-924`).
- `docs/roadmap/task.md` has a hand-written Settings table (`docs/roadmap/task.md:41-47`). `uv run devops docs check` fails on a setting key in a document that no settings field holds (`RULE_UNKNOWN_SETTING_KEY`, `src/devops_cli/docs/path_collector.py:378-404`), and the generated `docs/ENV_VARS.md` holds one row for each setting (`docs/ENV_VARS.md:419-422`).

## Goals / Non-Goals

**Goals:**

- Each caller of `PageFetch` and `InvestigationTools` holds its own limit; refine and the alternatives check keep the values of today.
- The task row reads its two limits from `roadmap.task`, like its token budget, time limit, read cap and action cap.
- The two new defaults have a class in the limit registry, and the task page names both settings.

**Non-Goals:**

- The search limit of the alternatives check (`CONST_ROADMAP_ALTERNATIVES_MAX_SEARCHES`) and the named-URL fetch budget of refine (`_fetch_cited_body_urls`) stay as they are: neither is a limit of the task row.
- The ask-mode research tools keep the call limit of `roadmap.research.max_calls_per_run` (`src/devops_cli/roadmap/ask_tools.py:81-83`).
- The loop guards `CONST_ROADMAP_TASK_MAX_REQUESTS` (200) and `CONST_ROADMAP_TASK_MAX_TOOL_CALLS` (300) do not change; 30 fetches and 40 searches fit inside them.

## Decisions

### 1. The limit is a constructor argument of each tool, with the constant as its default

Add `max_fetches: int = CONST_ROADMAP_PAGE_FETCH_MAX` to `PageFetch` (`page_fetch.py:101-106`) and compare `self.fetches >= self.max_fetches` at `page_fetch.py:122`. Add `max_searches: int = CONST_ROADMAP_REFINE_MAX_SEARCH_QUERIES` to `InvestigationTools` (`refine_investigation.py:336-343`) and compare `self.searches >= self.max_searches` at `refine_investigation.py:506`. Both fields go after the existing defaulted fields, so every existing caller that passes `toolset` positionally or the fields by keyword keeps working and keeps the values of today: `refine.py:5656`, `alternatives.py:1995`, `alternatives_phases.py:720`, `commands/research.py:603` for `PageFetch`, and `refine.py:5685`, `refine_judge.py:148`, `resolve_answer.py:579`, `resolve_phases.py:266`, `review_confirm.py:304` for `InvestigationTools`.

The task run gets the two values through `run_task_agent`: new keyword arguments `page_fetch_max: int = DEFAULT_ROADMAP_TASK_PAGE_FETCH_MAX` and `max_search_queries: int = DEFAULT_ROADMAP_TASK_MAX_SEARCH_QUERIES`. `run_task_agent` passes `max_fetches=page_fetch_max` to `PageFetch` (`task_agent.py:248`) and passes `max_search_queries` through `task_tools` to `TaskTools`, which sets the inherited field `max_searches` (`task_agent.py:190-199`). `_agent_of` passes `limits.page_fetch_max` and `limits.max_search_queries` at `commands/roadmap_step_task.py:151-166`, as it passes `limits.token_budget` and `limits.time_limit_minutes` now.

The default of the two `run_task_agent` arguments is the default of the setting, so a test that calls `run_task_agent` with no limit runs with 30 and 40, the same as a run with the default settings.

### 2. `_first_page` reads the limit of its `PageFetch` instance

`ask_tools.py:191` compares `self.pages.fetches >= CONST_ROADMAP_PAGE_FETCH_MAX`, a constant that no longer bounds the fetches of a caller with its own limit. It becomes `self.pages.fetches >= self.pages.max_fetches`, and the import of `CONST_ROADMAP_PAGE_FETCH_MAX` leaves `ask_tools.py:17`. The named-URL budget of refine (`refine.py:5643`) keeps the constant, because its `PageFetch` is built with no `max_fetches` and so has the limit 3 that the constant names.

### 3. The two task limits are settings in `roadmap.task`

`DEFAULT_ROADMAP_TASK_PAGE_FETCH_MAX: int = 30` and `DEFAULT_ROADMAP_TASK_MAX_SEARCH_QUERIES: int = 40` in `src/devops_cli/config/defaults.py` beside the other `roadmap.task` defaults (`:1287-1292`). The fields `page_fetch_max` and `max_search_queries`, each `Annotated[int, Variable()]` with `ge=1` and a description, join `RoadmapTaskConfig` (`settings.py:2847-2885`). Both defaults get one row of class `setting` with a reason in the registry of `tests/roadmap/test_roadmap_limit_classes.py`, beside the `DEFAULT_ROADMAP_TASK_*` rows at `:896-924`. ADR 0048 says each count limit of a roadmap job is a setting of `roadmap.<row>.*`.

### 4. The documents

`docs/roadmap/task.md` gets two rows in its Settings table (`:41-47`) with the defaults 30 and 40, and the sentence of the agent step that names the tools of the investigation names the two limits. `uv run devops docs generate` rewrites the generated pages, which gives `docs/ENV_VARS.md` one row for each new setting (`:419-422` holds the `roadmap.task` rows). `uv run devops docs check` proves that the keys named in the hand-written page exist.

## Rejected alternatives

- **A module-level setter or a global limit.** Two callers in one process would change each other's limit: refine and the alternatives check build their `PageFetch` in the same process (`refine.py:5656`, `alternatives.py:1995`), and a test that runs both would see the last value set. The default of refine is `CONST_ROADMAP_PAGE_FETCH_MAX` (`constants.py:4176`) and of `InvestigationTools` is `CONST_ROADMAP_REFINE_MAX_SEARCH_QUERIES` (`constants.py:4060`); a global would also have to hold two values for the one `PageFetch` class, because the alternatives check has its own search limit of 10 (`alternatives.py:571`) and refine has 10 as well but a different one for its investigation.
- **Read the limits inside the tools from the settings.** The three callers need three different values from one `PageFetch` class: refine 3 (`refine.py:5656`), the alternatives check 3 (`alternatives.py:1995`) and the task row 30. Then `RoadmapTaskConfig` would have to be read by a class that also serves refine and alternatives, and `tests/roadmap/test_roadmap_page_fetch.py:68` builds `PageFetch("refine")` with no settings loaded.
- **Constants in `constants.py` for the task limits, with class `kept` or `guard`.** ADR 0048 says "Each count, time and token limit of a roadmap job is a setting of its job section, `roadmap.<row>.*`", and the task row already has a settings section with four count and time limits (`settings.py:2862-2885`). A `guard` is the loop guard that ends a looping model (`tests/roadmap/test_roadmap_limit_classes.py:13`); these two limits bound the fetch and search services of one run, not a model loop.
- **A `le=` ceiling on the two new fields.** The four numeric fields of `RoadmapTaskConfig` set no `le=` (`settings.py:2862-2885`), so the row has no ceiling today, and a ceiling on two of six fields would refuse a `roadmap.task.page_fetch_max` above 120 while `roadmap.task.token_budget` accepts any value. This change matches the row; see Open Questions.

## Risks / Trade-offs

- **A task run with 30 fetches sends more requests to the browser server and more text to the model.** The token budget and the time limit of `roadmap.task` still end the run (`task_agent.py:208-227`), and after 80% of either the run offers no tool, so the wider limits use the budget that the issue reports as unused. The page text of one answer stays at `CONST_ROADMAP_PAGE_FETCH_MAX_CHARS` (8000) (`page_fetch.py:129`).
- **The search limit of `InvestigationTools` is the same field that refine, resolve and the review confirmation use.** Each constructs the toolset with no `max_searches` (`refine.py:5685`, `resolve_answer.py:579`, `resolve_phases.py:266`, `review_confirm.py:304`), so each keeps 10; the tests of `tests/roadmap/refine/test_roadmap_refine_investigation.py:434` hold the default.

## Open Questions

- Should the six numeric fields of `roadmap.task` get the ADR 0048 ceiling `le=CONST_ROADMAP_LIMIT_CEILING_FACTOR * default` in a later change? Today none of them has one (`settings.py:2862-2885`), and this change adds none, so the two new settings are tuned the way the four others are.
