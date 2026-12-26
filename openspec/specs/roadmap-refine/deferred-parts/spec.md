# roadmap-refine/deferred-parts Specification

## Purpose
The parts of an item that a refine proposal defers: the reply key, the filing of each part through intake, the links to the item, and the dry run.

## Requirements

### Requirement: The refine reply can defer a part of the item
The refine reply SHALL accept the key `deferred`: a list of at most 3 parts, each with a non-empty `title`, `problem`, `why_deferred`, non-empty `acceptance_criteria` list (`ReplyText`), and an optional `repository` in `<owner>/<name>` form (empty means the item repository). The key SHALL default to an empty list. The reply SHALL be refused when a part has another key (including `body`), when any required field is empty, or when the list holds more than 3 parts.

#### Scenario: A reply with two parts
- **WHEN** a reply gives `deferred` with two parts, each with `title`, `problem`, `why_deferred`, and `acceptance_criteria`
- **THEN** the proposal holds both parts in order

#### Scenario: A reply with a repository
- **WHEN** a reply gives a deferred part with `repository` in `<owner>/<name>` form or omitted
- **THEN** `DeferredPart` validates with the repository or empty string

#### Scenario: A reply with four parts
- **WHEN** a reply gives `deferred` with four parts
- **THEN** the reply fails validation

#### Scenario: A reply with the legacy body key
- **WHEN** a reply gives a deferred part holding `title` and `body`
- **THEN** validation fails with `extra_forbidden` at `deferred.0.body`

#### Scenario: A reply without the key
- **WHEN** a reply gives no `deferred`
- **THEN** the proposal holds no part, and the round behaves as it did before

### Requirement: A deferred part does not block Ready
Refine SHALL decide `is_ready` on the proposal without its deferred parts. `fits_one_pr`, `split_offs` and `NextStep.SPLIT` SHALL keep their meaning for an item that is too big for one pull request.

#### Scenario: A complete proposal with a deferred part
- **WHEN** the proposal has a problem statement, a complete criterion, an existing-tool answer, no open question, no block, `fits_one_pr` true and one deferred part
- **THEN** the planned item is Ready and its next step is `ready`

#### Scenario: A proposal that is too big
- **WHEN** the proposal has `fits_one_pr` false and two `split_offs`
- **THEN** the next step is `split` and the item is not Ready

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

### Requirement: A deferred part is linked by a body line, a comment and a record
Refine SHALL NOT link a deferred part as a sub-issue. It SHALL list own-repo issues as `#<n>` and cross-repo issues as `<owner>/<name>#<n>` under `### Moved to new items`, record `<n>` or `<owner>/<name>#<n>` in `refine.deferred`, and read each target store in `_recorded_deferrals`.

#### Scenario: The links of two parts
- **WHEN** refine files two own-repo parts of item 7 as issues 21 and 22
- **THEN** item 7 holds `#21, #22` under `### Moved to new items`, `refine.deferred` holds `21,22`, and its event comment names neither number

#### Scenario: Cross-repository record and reload
- **WHEN** refine files a deferred part in `dan-petty/homelab`
- **THEN** `refine.deferred` holds a `<owner>/<name>#<n>` token and a later round reads it from that repository without filing again

### Requirement: A part that intake cannot place keeps the item New
When a deferred part names a repository absent from `service.repos`, intake has no placement, or the text looks like a secret, refine SHALL NOT set the item Ready, SHALL file no issue, and SHALL set next step `person` with `refine_deferred_refused` naming the title and repository.

#### Scenario: Unconfigured target repository
- **WHEN** a deferred part names a repository absent from `service.repos`
- **THEN** no intake call occurs and the `person` detail names the part title and repository

#### Scenario: Intake skips a part
- **WHEN** a complete proposal holds a deferred part and the intake model gives no usable proposal for it
- **THEN** the item stays New, the next step is `person`, its detail names the part title, and no issue is filed

### Requirement: A deferred part is filed once
The request to the proposal model SHALL carry `deferred_issues`: the number, optional `repository` (for cross-repository parts), and title of each issue in the `refine.deferred` record of the item. Refine SHALL drop a deferred part whose title equals, with the white space joined, the title of a recorded issue in the same target repository. When a round files only some parts, refine SHALL write no section and no status, and SHALL log a warning that names the item.

#### Scenario: A part filed in an earlier round
- **WHEN** the job record holds `refine.deferred` `21` for an item, issue 21 has the title `Decide the storage` and the model defers a part with that title again
- **THEN** the intake plan holds no candidate for it and the request held `deferred_issues` with issue 21

#### Scenario: A write fails for the second part
- **WHEN** the store refuses the creation of the second of two parts
- **THEN** the job record holds the number of the first issue as `refine.deferred`, the body and Status of the item are as they were, and a warning names the item

### Requirement: The dry run lists the requests of a deferred part
`devops roadmap refine --dry-run` SHALL list the requests of one intake candidate, with the condition that the proposal defers a part, in the plan of a round and in the plan of `--item`. It SHALL make no request.

#### Scenario: The plan of an item
- **WHEN** the plan of `devops roadmap refine --item 7 --dry-run` is built
- **THEN** its requests hold the creation of an issue with the condition "the proposal defers a part of the item", and no request was sent

### Requirement: A large comparison set does not block a deferred part
Refine SHALL complete and file a deferred part through intake when the comparison set has more than 10,000 texts and the embedding gateway permits 120 requests each minute. The intake embed call SHALL return one vector for each text within the job deadline when the gateway answers HTTP 429 with or without a `Retry-After` header, and refine SHALL file the part and link it from the item.

#### Scenario: 10,500-text comparison set with a gateway rate limit
- **WHEN** a refine job with `--confirm` refines an item with one deferred part, the comparison set has 10,500 texts, and a fake gateway answers HTTP 429 without a `Retry-After` header after 120 requests in each 60 s window and HTTP 200 otherwise
- **THEN** the embed call returns one vector for each text, refine files the deferred issue, and the item records the new issue under `### Moved to new items`

### Requirement: A part of another repository has a token of its repository
Refine SHALL read and write the issues of a deferred part in another repository of `service.repos` with an installation token that names only that repository and has the permissions of the refine row. Refine SHALL write to its item, and SHALL read a recorded issue of a repository outside `service.repos`, with the token of `service.github_app.token_repository`.

#### Scenario: A part of another repository in a refine pod
- **WHEN** the token repository is the repository of the item, and a unit files a part in another repository of `service.repos`
- **THEN** the new issue holds its comment and its Priority, the item holds the reference in `refine.deferred` and is Ready, and the result line holds `result=ready success=true`

#### Scenario: A recorded issue outside service.repos
- **WHEN** `refine.deferred` of the item names an issue of a repository that `service.repos` does not hold
- **THEN** refine asks for no token of that repository, and the round goes on

### Requirement: A failed write of a part fails the attempt
When a write of a deferred part fails, refine SHALL check in the item with the result `error`, SHALL log `result=error success=false` with the failure class, and SHALL fail the unit. A rate limit SHALL do the same with no check-in, and refused credentials SHALL end the round. `devops roadmap refine --confirm` SHALL write the other items of the round and SHALL exit 1 with the number of the item.

#### Scenario: GitHub refuses the comment on the new issue
- **WHEN** GitHub answers the comment on a new issue with HTTP 403
- **THEN** the item keeps its body and its Status, the check-in and the result line hold `error`, the unit fails and names the item, and no line holds `result=ready`

#### Scenario: A round with a second item
- **WHEN** the creation of the part of the first item fails and the second item has a part that intake places
- **THEN** the first item stays New, the second item is Ready, and the error names the first item

### Requirement: The record names a new issue before its later writes
Refine SHALL write the reference of a new issue in `refine.deferred` before each later write of that issue. The `deferred_issues` of the request SHALL hold a recorded issue also when the issue has no Priority.

#### Scenario: A write fails after the creation of the issue
- **WHEN** GitHub refuses the comment on a new issue, or a rate limit ends the filing after the creation
- **THEN** the job record holds the reference of the new issue as `refine.deferred`, and the next round names the issue in `deferred_issues` and files no second issue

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
