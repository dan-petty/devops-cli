## ADDED Requirements

### Requirement: The task limits are settings with defaults
The `roadmap.task` settings SHALL include `page_fetch_max` with the default `DEFAULT_ROADMAP_TASK_PAGE_FETCH_MAX` (30) and `max_search_queries` with the default `DEFAULT_ROADMAP_TASK_MAX_SEARCH_QUERIES` (40).

#### Scenario: The default task settings show both limits
- **WHEN** the default settings load
- **THEN** `settings.roadmap.task.page_fetch_max` is 30 and `settings.roadmap.task.max_search_queries` is 40

#### Scenario: A configured value reaches the settings
- **WHEN** the configuration sets `roadmap.task.page_fetch_max` to 5 and `roadmap.task.max_search_queries` to 8
- **THEN** `settings.roadmap.task.page_fetch_max` is 5 and `settings.roadmap.task.max_search_queries` is 8

### Requirement: The task run fetches pages and searches up to its own limits
`devops roadmap step task` SHALL pass `roadmap.task.page_fetch_max` and `roadmap.task.max_search_queries` to the task run, and the task run SHALL give the first to its `PageFetch` and the second to its search tool. With the default settings a task run SHALL fetch at most 30 pages and send at most 40 searches, and the next call of each tool SHALL answer that the limit is reached.

#### Scenario: A task run with a scripted model reads 30 pages
- **WHEN** a task run with a scripted model uses the default settings and fetches 31 https URLs that the item text names
- **THEN** the first 30 fetches give page text and the 31st answers that the page fetch limit for this item is reached

#### Scenario: A task run with a scripted model sends 40 searches
- **WHEN** a task run with a scripted model uses the default settings and sends 41 searches
- **THEN** the first 40 searches run and the 41st answers that the search limit for this item is reached

#### Scenario: The step passes the configured limits to the run
- **WHEN** the configuration sets `roadmap.task.page_fetch_max` to 5 and `roadmap.task.max_search_queries` to 8 and the step builds its agent for one item
- **THEN** the step calls `run_task_agent` with `page_fetch_max=5` and `max_search_queries=8`

### Requirement: The task document names the two limits
`docs/roadmap/task.md` SHALL name `roadmap.task.page_fetch_max` and `roadmap.task.max_search_queries` in its Settings table, with the defaults 30 and 40.

#### Scenario: The task document shows both limits
- **WHEN** `git grep -n -F -e 'roadmap.task.page_fetch_max' -e 'roadmap.task.max_search_queries' -- docs/roadmap/task.md` runs
- **THEN** it prints the two rows of the Settings table, with the defaults 30 and 40, and exits 0

#### Scenario: The document names only settings that exist
- **WHEN** `uv run devops docs check` runs
- **THEN** it exits 0 and names no unknown setting key
