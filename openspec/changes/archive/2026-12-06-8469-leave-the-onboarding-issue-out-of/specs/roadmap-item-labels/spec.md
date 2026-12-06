## MODIFIED Requirements

### Requirement: An Item is an issue with a priority label
The roadmap store SHALL list as Items the issues of the repository, open and closed and never pull requests, that hold a `priority/*` label of the family. It SHALL list as Candidates the open issues that hold none. Neither list, nor the issues that intake reads, SHALL hold an issue whose author login is in `roadmap.skip_authors`, whose default is the bot of the Renovate App. Neither list SHALL hold an issue whose body starts with `<!-- devops roadmap onboard -->`.

#### Scenario: Items and Candidates
- **WHEN** the repository holds an open issue with `priority/p2-medium`, a closed issue with `priority/p3-low`, an open issue with no `priority/*` label and a pull request with `priority/p1-high`
- **THEN** the Items are the two issues with a priority label, and the one Candidate is the open issue without one

#### Scenario: The Dependency Dashboard of Renovate
- **WHEN** `dan-petty-renovate[bot]` opened an open issue with `priority/p2-medium` and an open issue with no `priority/*` label, and a person opened the same two issues
- **THEN** the Items and the Candidates hold only the issues of the person, and the rows intake, retitle, refine, alternatives, stage, implement, open and metrics name no issue of the bot

#### Scenario: The setting names the bots
- **WHEN** `roadmap.skip_authors` holds only `another-tool[bot]`
- **THEN** an issue of `another-tool[bot]` is no Item, and an issue of `dan-petty-renovate[bot]` or of `another-tool[bot]x` is one; with an empty list, no issue is left out for its author

#### Scenario: The onboarding issue of the Service
- **WHEN** the repository holds an open issue with `priority/p2-medium` and `status/new` whose body starts with `<!-- devops roadmap onboard -->`, and an open issue whose body starts with the same marker and holds no `priority/*` label
- **THEN** the Items and the Candidates hold neither issue

## ADDED Requirements

### Requirement: The onboarding issue of the Service is no work item
The roadmap store SHALL apply one start-of-body test to each issue that it lists: an issue whose body starts, after the leading whitespace, with `CONST_ROADMAP_ONBOARD_ISSUE_MARKER`, the text `<!-- devops roadmap onboard -->`, SHALL be no Item and no Candidate, and no selection of a roadmap row SHALL hold it. An issue whose body holds the marker after other text SHALL stay an Item or a Candidate.

#### Scenario: Leading whitespace before the marker
- **WHEN** the body of an issue starts with a blank line or with spaces and then `<!-- devops roadmap onboard -->`
- **THEN** the Items and the Candidates hold no such issue

#### Scenario: A body that quotes the marker
- **WHEN** the body of an issue holds other text and then `<!-- devops roadmap onboard -->`, and the issue holds `priority/p2-medium`
- **THEN** the Items hold that issue
