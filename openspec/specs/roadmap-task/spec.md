# roadmap-task Specification

## Purpose

The task job works one `type/task` item with a read-only agent. This capability lists what the agent may read.

## Requirements

### Requirement: The task agent reads GitHub items
The task agent SHALL have the tools `read_issue`, `read_pull_request` and `search_issues`. Each tool SHALL read through the GitHub client of the session, call no method that writes, mask secrets before the cut, and give at most `roadmap.task.read_max_chars` characters and 240 lines, plus notices. A cut answer of `read_issue` or `read_pull_request` SHALL end with the call that reads the next lines, and with the heading, the count and the call of each part that it did not reach.

#### Scenario: A repository outside the list
- **WHEN** a tool is called for a repository that is not the item repository and not in `service.repos`
- **THEN** the tool refuses with a reason and sends no request

#### Scenario: A long body
- **WHEN** the body of an issue has 20000 characters and the issue has two trusted comments
- **THEN** the first answer names `Comments (2)` with a call of `read_issue` that has a `start_line`, and that call gives the whole text of both comments

#### Scenario: A long body of a pull request
- **WHEN** the body of a pull request is longer than `roadmap.task.read_max_chars`
- **THEN** the first answer gives the count and the call of the changed files, the checks, the comments, the review comments and the reviews

#### Scenario: A comment that is longer than one answer
- **WHEN** a trusted comment has 20000 characters
- **THEN** the calls that the answers name give its whole text, and no answer is over the limits

#### Scenario: An item that fits
- **WHEN** the text of an item fits in one answer
- **THEN** the answer is the whole text and has no notice

### Requirement: Task update_issue reads live issue state
Before building a new issue body for `write_issue_body`, `_run_action` in `src/devops_cli/roadmap/task_publish.py` SHALL read the target issue with `store.issue(action.number, fresh=True)` so a cached brain copy cannot overwrite a recent GitHub edit.

#### Scenario: Stale brain copy does not overwrite a GitHub edit
- **WHEN** the brain cache holds an old body for the target issue and GitHub holds a newer edit
- **THEN** `publish_task` reads with `fresh=True` and preserves the newer GitHub text in the updated body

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

### Requirement: The task agent reads submitted reviews
`read_pull_request` SHALL show each submitted review that has text and that a trusted account wrote, with its author, its state and the first 8 characters of the head that it read. It SHALL give only the count of the reviews with text of other accounts.

#### Scenario: A review of a trusted account
- **WHEN** a pull request has a review with text of an account with write access
- **THEN** the answer has the part `Reviews (1)` with the author, the state, the head and the text of the review

#### Scenario: A review of another account
- **WHEN** a pull request has a review of an account with no write access
- **THEN** the answer holds no text of this review and gives the count

#### Scenario: A review with no text
- **WHEN** GitHub lists a review with an empty body, which it makes for a comment on a line
- **THEN** the part `Reviews` does not count or show it

### Requirement: The task agent finds closed and merged items
`search_issues` SHALL take a `state` of `open`, `closed` or `merged` with the default `open`, an optional first day `since` and last day `until` of the close or of the merge, and one optional `label`. Code SHALL build each search qualifier from these values, so no value names another repository.

#### Scenario: The merged pull requests of a week
- **WHEN** the agent calls `search_issues` with the state `merged`, `since` set to `2026-12-23` and `until` set to `2026-12-30`
- **THEN** the search has the qualifiers `is:merged` and `merged:2026-12-23..2026-12-30` for the repository of the call

#### Scenario: No new parameter
- **WHEN** the agent calls `search_issues` with query words only
- **THEN** the search finds open items only

#### Scenario: A date that is not usable
- **WHEN** `since` or `until` is not a date, or one of them has a value and the state is `open`
- **THEN** the tool answers with an error that names both parameters and sends no request

#### Scenario: A label with a quote
- **WHEN** `label` holds a quote and the text `repo:` with another repository
- **THEN** the search sends the whole text as one quoted label
