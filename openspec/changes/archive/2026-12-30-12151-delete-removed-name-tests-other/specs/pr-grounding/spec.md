# Spec Delta

## MODIFIED Requirements

### Requirement: A pull request closes one or more open items of its repository
Where the base holds `openspec/changes/`, `devops pr check-readiness` SHALL accept a pull request into the default branch that closes one or more open items of its repository. It SHALL block a pull request that closes no issue (`grounding_closes_no_issue`), fails to read every closing issue (`closing.total != len(closing.issues)`), or closes a foreign, closed, or non-item issue.

#### Scenario: The pull request closes two open items and archives both changes
- **WHEN** a pull request into `main` closes open Items #704 and #705 of its repository and adds archived change folders for #704 and #705
- **THEN** readiness reports no grounding blocker

#### Scenario: The pull request closing issues are only partially read
- **WHEN** `closing.total` is 12 and only 2 issues were returned
- **THEN** readiness reports one blocker noting that not all closing issues were read

#### Scenario: One of two closed issues is closed, foreign, or not an item
- **WHEN** a pull request closes #704 (valid) and #705 where #705 is closed, in another repository, or lacks a `priority/*` label
- **THEN** the failing rule reports a blocker naming #705 (or `owner/repo#705` for another repository)
