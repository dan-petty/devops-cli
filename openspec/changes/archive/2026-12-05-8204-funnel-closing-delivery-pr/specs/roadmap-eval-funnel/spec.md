## ADDED Requirements

### Requirement: Delivery pull request comes from the closing link
The funnel SHALL take as the delivery pull request of an item the referenced pull request that closes the item.

#### Scenario: A later release pull request names the item
- **WHEN** A unit test calls `parse_issue_timeline` with three merged pull requests of the item's repository that name it, an unrelated one, the closing one and a later release, and with the number of the closing one in `closing_pulls`.
- **THEN** The returned `FunnelItem` has `delivery_pr.number` equal to the number of the pull request that closes the item.

### Requirement: A pull request that closes no item is no delivery
The funnel SHALL NOT take a referenced pull request that closes no item as the delivery pull request of that item.

#### Scenario: One pull request names two items and closes neither
- **WHEN** A unit test calls `parse_issue_timeline` for two items with one merged pull request that names both, and with an empty `closing_pulls` for each item.
- **THEN** Each returned `FunnelItem` has `delivery_pr` equal to `None`.

### Requirement: An item with a plan and a closing delivery keeps its report
The funnel SHALL keep the plan pull request, the delivery pull request and the step `ready delivery PR to merge` of an item that has one plan pull request and one delivery pull request that closes it.

#### Scenario: One plan pull request and one closing delivery pull request
- **WHEN** A unit test calls `parse_issue_timeline` with one plan pull request on one head branch and one merged delivery pull request on another head branch in `closing_pulls`, and calls `build_funnel_report` on the item.
- **THEN** The `FunnelItem` has the plan pull request as `plan_pr`, the delivery pull request as `delivery_pr` and `FunnelPath.G1` as `path`, and the report step `ready delivery PR to merge` for `FunnelPath.G1` has `n=1` and `passed=1`.

### Requirement: The window search reads the closing link of each item
The funnel MUST read the pull requests that close each item from the field `closedByPullRequestsReferences` of the issue node in the window search, with no request for each item.

#### Scenario: The search answer names the closing pull request
- **WHEN** A unit test calls `read_repo_funnel_items` with a fake session whose GraphQL search answer holds one issue node with `closedByPullRequestsReferences` that names one pull request, and whose cross-reference events name that pull request and a later release.
- **THEN** The search query that the fake session received holds `closedByPullRequestsReferences`, and the returned `FunnelItem` has the closing pull request as `delivery_pr`.
