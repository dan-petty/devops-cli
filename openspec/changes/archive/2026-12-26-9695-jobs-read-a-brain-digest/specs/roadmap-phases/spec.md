## MODIFIED Requirements

### Requirement: Publish applies one patch as one commit of the bot
`publish_patch` SHALL fetch the base at depth 1 into a new repository. It SHALL run `git apply --index`, refuse a new or changed link or gitlink, a change of `.gitmodules`, a path of `.brain/` and a workflow file that the plan does not name, and commit as the bot. It SHALL give the new tree to the claim check, push nothing when the lease holds that tree, and else push `HEAD` with `--force-with-lease` on the old tip.

#### Scenario: One commit of the bot
- **WHEN** `publish_patch` gets a patch that changes a file
- **THEN** the branch on `origin` has one new commit on the base, with the bot as author and committer

#### Scenario: An author line in the patch
- **WHEN** the patch starts with a `From:` line of another person
- **THEN** the author of the commit is the bot

#### Scenario: A hostile patch
- **WHEN** the patch adds a link, a gitlink, `.gitmodules`, a path in `.git`, a path of `.brain/` or a workflow file that the plan does not name
- **THEN** `publish_patch` raises `PublishRefusedError` and pushes nothing

#### Scenario: A changed link
- **WHEN** the patch points a link of the base at another file, makes a file of the base a link, or makes a link of the base a file
- **THEN** `publish_patch` raises `PublishRefusedError` and pushes nothing

#### Scenario: A workflow file that the plan names
- **WHEN** the patch changes a workflow file that a code span of the merged `tasks.md` names
- **THEN** the commit holds the change

#### Scenario: A branch that moved
- **WHEN** another writer moved the branch after the lease was read
- **THEN** `publish_patch` raises `GitOperationError`, and the commit of the other writer stays

#### Scenario: A claim before the push
- **WHEN** the claim check raises
- **THEN** nothing is pushed

#### Scenario: A new branch that exists
- **WHEN** the lease is empty and `origin` holds the branch
- **THEN** `publish_patch` raises `GitOperationError`, and the branch stays

#### Scenario: A second publish
- **WHEN** the lease holds the new tree already
- **THEN** `publish_patch` gives the lease back and pushes nothing

## ADDED Requirements

### Requirement: Publish refuses a branch with a commit that touches the brain folder
`publish_branch` SHALL refuse a branch when a commit between the default branch and its tip adds, changes or deletes a path of `.brain/`, also when the whole change holds no such path. The error SHALL name each path or each commit, and no text of the file. The branch on `origin` SHALL stay as it was.

#### Scenario: A file that a later commit deletes
- **WHEN** one commit of the agent adds `.brain/notes.md` and the next one deletes it
- **THEN** `publish_branch` raises `PublishRefusedError` with the commit and pushes nothing

#### Scenario: The end of the item
- **WHEN** an implement run ends with such a branch
- **THEN** the item stops at the step `push` with the error `PublishRefusedError`, and the stop comment names the cause
