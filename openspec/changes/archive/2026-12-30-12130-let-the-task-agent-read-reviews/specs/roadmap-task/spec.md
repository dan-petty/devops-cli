# Spec Delta

## ADDED Requirements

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

## MODIFIED Requirements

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
