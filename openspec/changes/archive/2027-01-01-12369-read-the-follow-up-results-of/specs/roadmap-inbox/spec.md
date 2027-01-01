# Spec Delta

## MODIFIED Requirements

### Requirement: Agent inbox class lists open agent items and due plan bullets
The `agent` inbox class (`InboxKind.AGENT`) SHALL list each open item whose `refine.next_step` is `agent` with its item number, its `refine.agent_command` commands in order and its `refine.agent_latest_start`, and SHALL list each `Pending an agent:` bullet of a plan archived within 30 days whose item has no comment holding `<!-- devops-roadmap-agent-result -->`. It SHALL find those items with one search of the repository's comments and SHALL read comments only for the returned issues.

#### Scenario: Open agent item and due plan bullet
- **WHEN** `read_inbox` runs against an open `agent` item and a plan archive containing a 3-day-old `Pending an agent:` plan without `<!-- devops-roadmap-agent-result -->`, one with that marker, and a 31-day-old plan, and the comment search returns the issue of the plan with the marker
- **THEN** `InboxKind.AGENT` lists the 3-day-old due plan bullet and the open `agent` item, omits the completed and 31-day-old plans, and reads comments only for the 3-day-old plan whose issue the search returned

#### Scenario: An agent line with two commands
- **WHEN** `read_inbox` runs against an open item whose record holds `refine.next_step=agent` and two commands in `refine.agent_command`
- **THEN** the inbox gives one line of class `agent` that names the item and both commands in order

## ADDED Requirements

### Requirement: The agent class sends one comment search for its due plans
The `agent` class SHALL send one search of the comments of the repository for `devops-roadmap-agent-result`, whatever the number of due archived plans, and MUST send no comment search when no archived plan of the last 30 days holds a `Pending an agent:` bullet.

#### Scenario: Three due plans and one search candidate
- **WHEN** `read_inbox` runs on an archive with three due `Pending an agent:` plans and the comment search returns one of their issue numbers
- **THEN** the inbox sends one comment search, reads the comments of that one issue, and gives a line for each of the three plans that holds no result marker

#### Scenario: No due plan
- **WHEN** `read_inbox` runs on an archive whose plans of the last 30 days hold no `Pending an agent:` bullet
- **THEN** the inbox sends no comment search

### Requirement: The agent class omits a plan only for a comment that holds the result marker
The `agent` class SHALL omit a due plan bullet only when a comment of its issue holds the full marker `<!-- devops-roadmap-agent-result -->`. A due plan whose issue the comment search returned because a comment names the marker in its text SHALL keep its line.

#### Scenario: A result marker and a comment that names the marker
- **WHEN** `read_inbox` runs with two due plans whose issues the comment search returns, one issue holding a comment with `<!-- devops-roadmap-agent-result -->` and the other holding a comment that names `devops-roadmap-agent-result` in a sentence
- **THEN** the inbox reads the comments of both issues, gives no line for the first and gives its line for the second

### Requirement: The comment search raises when it cannot complete
The comment search SHALL use the qualifier `in:comments` and SHALL raise `GitHubUnreadError` for an answer that GitHub marks `incomplete_results` or that has more results than search returns, as the body search does. `read_inbox` MUST raise that error and SHALL give no agent line of that run.

#### Scenario: A comment search answer that is not complete
- **WHEN** the comment search of the store reads an issue search answer that GitHub marks `incomplete_results` or whose `total_count` is past `CONST_GITHUB_SEARCH_MAX_RESULTS`
- **THEN** it raises `GitHubUnreadError` naming the search path and sends no later page

#### Scenario: An inbox whose comment search raises
- **WHEN** the comment search of the store raises `GitHubUnreadError` in a run of `read_inbox` on an archive with a due `Pending an agent:` plan
- **THEN** `read_inbox` raises that error and gives no line of class `agent`
