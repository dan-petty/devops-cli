# roadmap-stage/cleanup Specification Delta

## MODIFIED Requirements

### Requirement: Closed plan pull request judged one time
The cleanup step MUST judge a closed plan pull request one time. For an open New or Ready item it SHALL write the rejection record of the item, so that a later tick reads no pull request of that plan. For an open item that is neither New nor Ready it SHALL delete the recorded plan branch by the closed plan branch rule.

#### Scenario: A second tick judges nothing again
- **WHEN** the step runs again on a repository whose closed plan pull request it judged before
- **THEN** the step sends no second request for that pull request and its result line holds no decision for it

## ADDED Requirements

### Requirement: Closed plan branch of a started item
The cleanup step SHALL delete the recorded plan branch of an open item whose Status is neither New nor Ready when the branch is not the recorded delivery branch, the recorded plan pull request is closed with no merge, its head is the tip of the branch, only the identity of the clone wrote to the branch, and no open pull request has it as head. It SHALL change no Status, post no comment, write no `stage.rejected` record and keep the record of the plan. It MUST NOT take a New or Ready item.

#### Scenario: An In Progress item with an App-only closed plan branch
- **WHEN** the step reads an open In Progress item whose record names a plan branch and its plan pull request, the pull request is closed with no merge and its head is the tip of the branch, only the identity of the clone wrote to the branch, and no open pull request has the branch as its head
- **THEN** the step deletes the branch from `origin`, the Status of the item stays In Progress, the step posts no comment and the record of the item holds no `stage.rejected`

#### Scenario: A closed plan branch that holds the delivery
- **WHEN** the record of an In Progress item names one branch as its plan branch and as its delivery branch, and the pull request of that branch is closed with no merge
- **THEN** the branch stays on `origin` and the step sends no request for the pull request

#### Scenario: A started item that goes back to Ready
- **WHEN** the step deleted the closed plan branch of an In Progress item, the item goes back to Ready, and the step runs again
- **THEN** the rejected plan rule returns the item to New, posts its comment and writes `stage.rejected`

#### Scenario: An error that stops the run
- **WHEN** the read of the plan pull request of a started item fails with a rate limit, rejected credentials, the stop of the Service or an outage of the shared state
- **THEN** the step stops with that error and records no failure on the item

#### Scenario: A New or Ready item with a closed plan branch
- **WHEN** the step reads an open New or Ready item with a recorded plan branch, a closed plan pull request and a branch that only the identity of the clone wrote to
- **THEN** the closed plan branch rule takes no action, and the rejected plan rule returns the item to New, posts its comment and writes `stage.rejected`

### Requirement: Closed plan branch that stays
The cleanup step SHALL keep the recorded plan branch on `origin` when a commit past the default branch has an author other than the identity of the clone, when an open pull request has the branch as its head, or when the tip of the branch is not the head commit of the closed plan pull request.

#### Scenario: A commit of a person on the plan branch
- **WHEN** a commit past the default branch of the plan branch has an author other than the identity of the clone
- **THEN** the step keeps the branch on `origin` and sends no request for the pull request

#### Scenario: An open pull request on the plan branch
- **WHEN** an open pull request has the plan branch as its head
- **THEN** the step keeps the branch on `origin`

#### Scenario: A tip that is not the head of the closed pull request
- **WHEN** the tip of the plan branch is not the head commit of the closed plan pull request
- **THEN** the step keeps the branch on `origin`, records the tip in `stage.kept_tip`, and a later round sends no request for the pull request while the branch ends at that tip

### Requirement: Closed plan branch lease
The cleanup step SHALL delete the recorded plan branch with the lease on the head commit of the closed plan pull request.

#### Scenario: A commit lands on the branch before the delete
- **WHEN** a commit lands on the plan branch after the step read its tip and before the delete
- **THEN** the lease stops the delete, the branch stays on `origin` and the result line reports the delete as `refused`

### Requirement: Plan pull request read only while the branch is on origin
The cleanup step SHALL read the status of a recorded plan pull request of an open item that is neither New nor Ready only when the recorded plan branch is on `origin` and only the identity of the clone wrote to it.

#### Scenario: A recorded plan branch that is gone
- **WHEN** the record of an open In Progress item names a plan branch and a plan pull request, and `origin` holds no branch of that name
- **THEN** the step sends no request for the pull request, sends no delete request for the branch and writes no decision line for it

#### Scenario: A second round after the delete sends no request
- **WHEN** the step runs a second time after it deleted the plan branch of a started item
- **THEN** the step sends no request for the plan pull request and no delete request for the branch

### Requirement: Stage document names the Status of each branch rule
`docs/roadmap/stage.md` SHALL name the item Status that each branch-deletion rule of the cleanup row takes.

#### Scenario: The table names the Status of each rule
- **WHEN** a test reads the table of branch-deletion rules in `docs/roadmap/stage.md`
- **THEN** the row of the rejected plan rule names New and Ready, the row of the closed item rule names closed items, the row of the App-only rule names open items that are not Ready, and the row of the closed plan branch of a started item names open items that are not New and not Ready
