## ADDED Requirements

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

## MODIFIED Requirements

### Requirement: A deferred part is filed once
The request to the proposal model SHALL carry `deferred_issues`: the number, optional `repository` (for cross-repository parts), and title of each issue in the `refine.deferred` record of the item. Refine SHALL drop a deferred part whose title equals, with the white space joined, the title of a recorded issue in the same target repository. When a round files only some parts, refine SHALL write no section and no status, and SHALL log a warning that names the item.

#### Scenario: A part filed in an earlier round
- **WHEN** the job record holds `refine.deferred` `21` for an item, issue 21 has the title `Decide the storage` and the model defers a part with that title again
- **THEN** the intake plan holds no candidate for it and the request held `deferred_issues` with issue 21

#### Scenario: A write fails for the second part
- **WHEN** the store refuses the creation of the second of two parts
- **THEN** the job record holds the number of the first issue as `refine.deferred`, the body and Status of the item are as they were, and a warning names the item
