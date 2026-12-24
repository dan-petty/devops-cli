## ADDED Requirements

### Requirement: A branch with a commit by a person gets no fix unit
The watch row SHALL start no fix-checks Job and no fix-conflict Job for a pull request whose head branch holds a commit past the default branch by an author other than the login of the App (`service.github_app.bot_login`). It SHALL decide this before it creates a Job, for the pull request of an item and for a same-repo pull request that has no roadmap item. A clean merge by a person SHALL NOT count as such a commit.

#### Scenario: A failed check on a branch with a commit by a person
- **WHEN** the watch row evaluates a bot pull request with a failed check of a fix class whose head branch holds a commit by a person
- **THEN** `due_steps` returns no `fix_checks` step for it, the row queues no fix-checks unit, and it creates no Job

#### Scenario: A conflict on a branch with a commit by a person
- **WHEN** the watch row evaluates a trusted same-repo pull request with a merge conflict whose head branch holds a commit by a person
- **THEN** `due_steps` returns no `fix_conflict` step for it, the row queues no fix-conflict unit, and it creates no Job

#### Scenario: A conflicting pull request that has no roadmap item
- **WHEN** the watch row evaluates a conflicting same-repo pull request that closes no item whose head branch holds a commit by a person
- **THEN** the row queues no fix-conflict unit and creates no Job

#### Scenario: A branch read that fails
- **WHEN** the read of the head branch of a pull request whose fix unit would be due fails
- **THEN** the row logs a WARNING, keeps the fix unit, and starts the Job, which the guard of its `prepare` container still judges

### Requirement: One comment that says why no fix round runs
When the watch row skips a fix unit for a commit by a person, it SHALL post one pull-request comment with the marker `<!-- devops roadmap watch person-branch -->` that names the branch and the author. The row SHALL keep one such comment on the pull request and SHALL post no second one.

#### Scenario: The first evaluation of a person's branch
- **WHEN** the watch row skips a fix unit for a branch whose commit is by a person, and the pull request holds no comment with that marker
- **THEN** the row posts one comment that names the branch and the author, and creates no Job

#### Scenario: A later evaluation of the same branch
- **WHEN** a later round of the watch row finds the comment that names the same branch and author
- **THEN** the row posts no second comment and creates no Job

#### Scenario: Another person commits to the branch
- **WHEN** a later round of the watch row finds the comment of the branch and the branch now holds the commit of another author
- **THEN** the row edits that one comment to name the new author, and posts no second one

### Requirement: An App-only branch keeps its fix round
The watch row SHALL keep the fix-checks and the fix-conflict step for a pull request whose head branch holds no commit past the default branch by an author other than the login of the App, and it SHALL post no comment about the branch for it. A branch whose commits are the App's and clean merges by a person SHALL keep both steps.

#### Scenario: A branch with a commit of the App only
- **WHEN** the watch row evaluates a bot pull request with a failed check of a fix class whose head branch holds one commit by the App
- **THEN** the row queues the fix-checks unit, creates its Job, and posts no comment about the branch

#### Scenario: A branch with a commit of the App and a clean merge by a person
- **WHEN** the head branch holds a commit by the App and a merge commit by a person that changed no file by hand
- **THEN** the row queues the fix unit as before the change, and the guard of the Job's `prepare` container accepts the branch

#### Scenario: A branch with no commit past the default branch
- **WHEN** the head branch holds no commit past the default branch
- **THEN** the row queues the fix unit as before the change

### Requirement: The watch row and the prepare guard share the branch-author rule
The watch row SHALL read the branch authors with the function that the guard of the fix Jobs' `prepare` container reads, and it SHALL pick the author that is not the App with the same predicate as that guard. `check_authors` and the selection of `implement` SHALL call that one predicate.

#### Scenario: The watch row and the guard agree on both branches
- **WHEN** a test judges a branch with a commit by a person and a branch with a commit by the App and a clean merge by a person
- **THEN** the watch row and the guard give the same answer on whether each branch has a commit by a person
