# Spec Delta: roadmap-refine/deferred-parts

## MODIFIED Requirements

### Requirement: Refine files each deferred part through intake when it sets the item Ready
When refine plans an item Ready with deferred parts, it SHALL build an intake plan per part against its target repository, with no `source`, and `--confirm` SHALL file the parts before the section or status. Each body SHALL start with the link to the item (`Split from #<issue>.` or `Split from <owner>/<name>#<n>.`), then any `## Dependencies` section, `## Problem`, `## Why deferred`, and `## Acceptance criteria` headings. Refine SHALL file no part unless Ready, and SHALL set no milestone.

#### Scenario: Two parts on a Ready item
- **WHEN** a round with `--confirm` refines a New item whose proposal is complete and holds two own-repository deferred parts, and intake places both
- **THEN** two issues exist in the item repository with the part titles, their bodies hold `Split from #<issue>.`, `## Problem`, `## Why deferred`, and `## Acceptance criteria` headings with dash-prefixed criterion lines, and the item is Ready

#### Scenario: Cross-repository target in `service.repos`
- **WHEN** a deferred part names another repository held by `service.repos`
- **THEN** `plan_intake` and `apply_intake` target that repository, the new issue starts with `Split from <source_repo>#<n>.`, and the item repository receives no issue

#### Scenario: An item that stays New
- **WHEN** the proposal holds an open question and one deferred part
- **THEN** refine files no issue, and the item stays New with the next step `person`

#### Scenario: A plan without `--confirm`
- **WHEN** a round plans an item with a deferred part and does not confirm
- **THEN** the plan holds the intake plan of the part and the store holds no new issue

## ADDED Requirements

### Requirement: A deferred task part waits for its source issue
A deferred part whose title has the type `task` SHALL write a `## Dependencies` section in its new issue body, after the split line and before `## Problem`, naming the source issue as `- #<n>` in the item repository. The section SHALL hold the form that `body_dependencies` reads.

#### Scenario: The source issue is open
- **WHEN** refine files a deferred `task` part of issue #7, and #7 is open
- **THEN** `open_dependency` gives a reason for the new issue, and the task job does not take it

#### Scenario: The source issue closes
- **WHEN** issue #7 closes
- **THEN** the new issue is due for the task job with no change of its text

### Requirement: A deferred task part in another repository names its source repository
When a deferred part whose title has the type `task` targets another repository, its new issue body SHALL name the source issue as `- <owner>/<name>#<n>` in the `## Dependencies` section, where `<owner>/<name>` is the source issue repository.

#### Scenario: Cross-repository source issue
- **WHEN** refine files a deferred `task` part in another repository from issue #7 of `example/roadmap`
- **THEN** the new issue body holds `- example/roadmap#7` in its `## Dependencies` section

### Requirement: A deferred part that is not a task keeps its body
When a deferred part title has a type other than `task`, refine SHALL write no `## Dependencies` section in the new issue body.

#### Scenario: A part that is no task
- **WHEN** refine files a `fix` part of issue #7
- **THEN** the new issue body has no `## Dependencies` section
