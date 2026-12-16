# repos-worktrees-add Specification

## Purpose
How `devops repos worktrees add` creates the worktree of an issue in one place and one branch form, how it refuses an issue that a worktree or a pushed branch already holds, and how `worktrees status` shows the issue of each worktree.

## Requirements

### Requirement: A new worktree starts at the fetched main
When `origin` has no branch for the issue, `add <issue> --type <type> --slug <slug>` or `add <issue> --title <title>` SHALL fetch `origin/main` and create the worktree `w-<issue>` under the agent worktrees directory, on the new branch `<type>/<issue>-<slug>` at the tip of the fetched `origin/main`. The branch SHALL have no upstream. The command SHALL print the path and the branch. It SHALL require `--type` and `--slug` or `--title` in that case.

#### Scenario: Create the worktree
- **WHEN** the user runs `add 2337 --type feat --slug worktrees-add` and no worktree or branch holds issue 2337
- **THEN** the directory `w-2337` exists under the agent worktrees directory with the branch `feat/2337-worktrees-add` checked out
- **AND** the output names the path and the branch

#### Scenario: The base is the fetched tip
- **WHEN** `origin/main` has a commit that the local clone has not fetched, and the user runs `add`
- **THEN** the tip of the new worktree is that commit

#### Scenario: No upstream
- **WHEN** the worktree is created
- **THEN** its branch has no upstream branch

#### Scenario: No type and no slug without a branch
- **WHEN** `origin` has no branch for issue 2337 and the user runs `add 2337`
- **THEN** the command exits 1, the error names `--type` and `--slug`, and nothing is created

#### Scenario: Title derives type and slug
- **WHEN** the user runs `add 3203 --title 'feat(openspec): scaffold the change folder' --dry-run`
- **THEN** the command plans the branch `feat/3203-scaffold-the-change-folder`

### Requirement: The branch form is checked first
The command SHALL accept as `--type` only a type of `release-please-config.json`, and as `--slug` only lowercase letters and digits joined by single hyphens. It SHALL refuse any other value as a usage error, with exit status 2, before it runs a git command that changes the repository or reads `origin`.

#### Scenario: Unknown type
- **WHEN** the user runs `add 2337 --type feature --slug x`
- **THEN** the command exits 2, names the allowed types and creates nothing

#### Scenario: Slug with a capital letter, an underscore or a leading hyphen
- **WHEN** the user runs `add 2337 --type feat --slug Bad_Slug`
- **THEN** the command exits 2, names the allowed form and creates nothing

#### Scenario: A bad value in a repository with no origin
- **WHEN** the repository has no remote named `origin` and the user runs `add 2337 --type feature --slug x`
- **THEN** the error is about the type and not about `origin`

### Requirement: A worktree holds its issue
The command SHALL refuse issue N, with exit status 1 and no change, when a worktree of the repository has a branch of the form `<type>/N-<slug>`, whatever its type and slug, or when the directory `w-N` already exists. The error SHALL name the holder with its path and its branch.

#### Scenario: Another slug of the same issue
- **WHEN** a worktree has the branch `fix/2337-other` and the user runs `add 2337 --type feat --slug worktrees-add`
- **THEN** the command exits 1 and the error names the path and the branch `fix/2337-other`

#### Scenario: The standard directory exists
- **WHEN** the directory `w-2337` exists and the user runs `add 2337`
- **THEN** the command exits 1 and the error names that directory

#### Scenario: A longer issue number is no claim
- **WHEN** a worktree has the branch `feat/23370-x` and the user runs `add 2337`
- **THEN** the command creates the worktree

### Requirement: A pushed branch holds its issue
The command SHALL read the branches of `origin` and refuse issue N, with exit status 1 and no change, when `origin` has a branch of the form `<type>/N-<slug>` that it does not take over. The error SHALL name that branch. A local branch that no worktree has checked out SHALL hold nothing. A branch with no commit past `origin/main` SHALL be refused, and so SHALL any branch when `service.github_app.slug` is not set; in both cases the error names the branch.

#### Scenario: A branch of origin
- **WHEN** `origin` has the branch `fix/2337-other` with a commit past `origin/main` by a person, and the user runs `add 2337 --type feat --slug worktrees-add`
- **THEN** the command exits 1 and the error names `origin/fix/2337-other`
- **AND** no worktree or branch is created

#### Scenario: A branch of origin with no commit past main
- **WHEN** `origin` has the branch `fix/2337-other` at the tip of `origin/main` and the user runs `add 2337 --type fix --slug other`
- **THEN** the command exits 1 and the error names `origin/fix/2337-other`
- **AND** no worktree is created

#### Scenario: The App slug is not set
- **WHEN** `service.github_app.slug` is not set, `origin` has a branch for issue 2337 with commits, and the user runs `add 2337`
- **THEN** the command exits 1, the error names the branch and `service.github_app.slug`, and nothing is created

#### Scenario: A local branch with no worktree
- **WHEN** the clone has the local branch `feat/2337-old` with no worktree, and `origin` has no branch for issue 2337
- **THEN** `add 2337 --type feat --slug worktrees-add` creates the worktree

### Requirement: A missing origin is named
The command SHALL refuse with exit status 1 and no change when the repository has no remote named `origin`, and the error SHALL name `origin`.

#### Scenario: No origin
- **WHEN** the repository has no remote named `origin` and the user runs `add 2337 --type feat --slug x`
- **THEN** the command exits 1, the error names `origin` and nothing is created

### Requirement: A dry run reads nothing from origin
`add --dry-run` SHALL make no request to `origin` and change nothing. It SHALL check the local worktrees, as the real run does, and print the `git ls-remote`, `git fetch`, `git log` and `git worktree add` commands that the real run can run, in order. The `git log` command reads the authors of the commits of the pushed branch past `origin/main`. A dry run SHALL need `--type` and `--slug`, and without one SHALL exit 2.

#### Scenario: Dry run
- **WHEN** the user runs `add 2337 --type feat --slug worktrees-add --dry-run`
- **THEN** the output lists the four commands and no worktree or branch is created

#### Scenario: Dry run of a held issue
- **WHEN** a worktree has the branch `fix/2337-other` and the user runs `add 2337 --type feat --slug x --dry-run`
- **THEN** the command exits 1 and the error names that worktree

#### Scenario: Dry run without a slug
- **WHEN** the user runs `add 2337 --type feat --dry-run`
- **THEN** the command exits 2 and names `--slug`

### Requirement: Status shows the issue of each worktree
`worktrees status` SHALL show the issue number of each worktree, read from its branch when the branch has the form `<type>/<issue>-<slug>`, as the column `Issue` of the table and the field `issue` of the JSON. The value SHALL be null in the JSON, and empty in the table, for any other branch, for a detached head and for the main worktree.

#### Scenario: A worktree of an issue
- **WHEN** a worktree has the branch `fix/2337-other`
- **THEN** `status --json` gives the issue 2337 for it

#### Scenario: A worktree with another branch
- **WHEN** a worktree has the branch `main` or a detached head
- **THEN** `status --json` gives a null issue for it

### Requirement: A run reclaims the worktrees of merged work first
`devops repos worktrees add` SHALL remove each worktree that `devops repos worktrees prune --confirm` removes and that is under the agent worktrees directory, before it checks who holds the issue, and SHALL name each removed worktree with the size of its directory. The JSON report SHALL list them in `reclaimed`. A worktree that a run in parallel already removed is not a failed reclaim. `--no-reclaim` SHALL skip the step and read no pull request.

#### Scenario: A merged worktree is removed
- **WHEN** a clean, unlocked worktree under the agent worktrees directory has a tip that is the head of a merged pull request, and the user runs `add 2345 --type feat --slug next`
- **THEN** the directory of that worktree no longer exists and the output names it with its size
- **AND** the worktree `w-2345` is created

#### Scenario: A merged worktree no longer holds its issue
- **WHEN** the merged worktree is under the agent worktrees directory and has the branch `chore/2344-old`, and the user runs `add 2344 --type chore --slug again`
- **THEN** the old worktree is removed and `w-2344` is created

#### Scenario: Other worktrees stay
- **WHEN** a worktree is dirty, locked, or has a tip that no merged pull request heads
- **THEN** `add` keeps it

#### Scenario: A record with a missing directory inside the directory is removed
- **WHEN** a worktree under the agent worktrees directory has a missing directory, and the user runs `add 2345 --type feat --slug next`
- **THEN** `git worktree list` no longer lists the record and GitHub receives no request

#### Scenario: Reclaim skipped
- **WHEN** the user runs `add 2344 --type chore --slug again --no-reclaim` and the merged worktree of issue 2344 exists
- **THEN** the command exits 1 and names that worktree as the holder
- **AND** GitHub receives no request

#### Scenario: A run in parallel removes a worktree first
- **WHEN** a run in parallel removes a merged worktree before `add` removes it, so `git worktree remove` of it fails
- **THEN** `add` reports the worktree as removed, creates the new worktree, and says nothing of a failed reclaim

### Requirement: A reclaim keeps a worktree that it does not manage
`devops repos worktrees add` SHALL keep a worktree that is outside the agent worktrees directory, also when its directory is missing, and a worktree under it that holds ignored data files, as `scope_refusal` defines them. It SHALL read no pull request for such a worktree and SHALL name each kept worktree with its reason in the output and JSON `kept` list.

#### Scenario: A merged worktree outside the directory stays
- **WHEN** a clean, unlocked worktree outside the agent worktrees directory has a tip that is the head of a merged pull request, and the user runs `add 2345 --type feat --slug next`
- **THEN** the directory of that worktree still exists and GitHub receives no request for it
- **AND** the output names it with a reason that names the managed folder, and `w-2345` is created

#### Scenario: A record with a missing directory outside the directory stays
- **WHEN** a worktree outside the agent worktrees directory has a missing directory, and the user runs `add 2345 --type feat --slug next`
- **THEN** `git worktree list` still lists the record and GitHub receives no request
- **AND** the output names it with a reason that names the managed folder

#### Scenario: A worktree with an ignored file stays
- **WHEN** a worktree under the agent worktrees directory has a tip that is the head of a merged pull request, and it holds `.data/agent/notes/note.md`, which `.gitignore` hides
- **THEN** the worktree and the note still exist
- **AND** the output names the worktree with the reason `holds 1 ignored data file: .data/agent/notes/note.md`

#### Scenario: A worktree with a local environment file stays
- **WHEN** a worktree under the agent worktrees directory has a tip that is the head of a merged pull request, and it holds `.env.local`, which `.gitignore` hides
- **THEN** the worktree and the file still exist

#### Scenario: A data file written after the check stays
- **WHEN** a clean worktree under the agent worktrees directory at a merged head holds no data file when the reclaim checks it, and an agent writes `.data/agent/notes/note.md` in it while the reclaim reads GitHub
- **THEN** the worktree and the note still exist, because prune asks the rule again right before each removal, and `w-2345` is created
- **AND** the reclaim does not list the worktree in `kept`, as it lists no other refusal of prune

#### Scenario: A worktree with only caches is removed
- **WHEN** a clean worktree under the agent worktrees directory has a tip that is the head of a merged pull request, and its only ignored files are `.venv/x`, `src/pkg/__pycache__/m.pyc` and `.pytest_cache/v`, or only `.data/cache/x`
- **THEN** the reclaim removes the worktree and names it with its size

#### Scenario: The prune command keeps its scope
- **WHEN** a clean worktree outside the agent worktrees directory has a tip that is the head of a merged pull request, and the user runs `devops repos worktrees prune --confirm`
- **THEN** the worktree and its directory still exist, and the command names it with the reason that the reclaim gives

### Requirement: A failed reclaim does not stop the run
When the pull requests of the worktrees cannot be read, `add` SHALL say why once, remove nothing, and go on to create the worktree. The JSON report SHALL hold the reason in `reclaim_error`.

#### Scenario: GitHub answers an error
- **WHEN** GitHub answers an error for the tip of a worktree, and the user runs `add 2345 --type feat --slug next`
- **THEN** the command exits 0, says that the merged worktrees were not reclaimed and why, and creates `w-2345`
- **AND** no worktree is removed

### Requirement: A dry run plans the reclaim
`add --dry-run` SHALL list the GitHub requests that the reclaim would make, SHALL make no request, and SHALL remove nothing.

#### Scenario: Dry run with a worktree to check
- **WHEN** a clean, unlocked worktree exists and the user runs `add 2345 --type feat --slug next --dry-run`
- **THEN** the output lists the request for the pull requests of its tip
- **AND** GitHub receives no request and the worktree still exists

### Requirement: A staged branch is taken over

When `origin` has the branch `<type>/N-<slug>` for issue N, and every commit of it past `origin/main` is by `<service.github_app.slug>[bot]` or is a clean merge, `add N` SHALL create the worktree `w-N` on that branch, with `origin/<branch>` as its upstream. A clean merge is a merge commit whose tree is the one that `git merge-tree --write-tree` gives for its two parents. The branch SHALL have at least one commit by the App. The same rule SHALL apply to a stopped implement run.

#### Scenario: A branch with only the App's commits
- **WHEN** `origin` has `feat/2657-staged` with two commits by `devops-roadmap[bot]` past `origin/main`, `service.github_app.slug` is `devops-roadmap`, and the user runs `add 2657`
- **THEN** the directory `w-2657` exists with `feat/2657-staged` checked out at the tip of the pushed branch
- **AND** the upstream of that branch is `origin/feat/2657-staged`
- **AND** the output and the JSON report (`status` `took over`, `commits` 2) say that the command took over a staged branch with 2 commits

#### Scenario: A stopped implement run
- **WHEN** the pushed branch has three commits by the App: the staging commit and two code commits of a stopped run
- **THEN** `add` takes the branch over and the report gives `commits` 3

#### Scenario: A clean merge by a person
- **WHEN** the pushed branch has a commit by the App and a clean merge by `Jane Doe` past `origin/main`, and the user runs `add 2657`
- **THEN** `add` takes the branch over, and the report gives `commits` 1, because the clean merge is not counted

### Requirement: A commit by another author refuses the takeover
When one commit of the pushed branch past `origin/main` has an author other than the App's bot login, and the commit is not a clean merge, `add` SHALL exit 1, change nothing, and name the branch and that author.

#### Scenario: One commit by a person
- **WHEN** `origin` has `feat/2657-staged` with a commit by the App and a commit by `Jane Doe`, and the user runs `add 2657`
- **THEN** the command exits 1 and the error names `origin/feat/2657-staged` and `Jane Doe`
- **AND** no worktree or local branch is created

#### Scenario: A merge by a person that changes a file
- **WHEN** `origin` has `feat/2657-staged` with a commit by the App and a merge commit by `Jane Doe` whose tree differs from the tree of the clean merge of its parents, and the user runs `add 2657`
- **THEN** the command exits 1 and the error names `origin/feat/2657-staged` and `Jane Doe`
- **AND** no worktree or local branch is created

### Requirement: A staged branch gives the type and the slug
When `origin` has a branch for the issue, `add` SHALL take `--type` and `--slug` from it, so both are optional. A `--type` or `--slug` that differs from the branch SHALL be an error with exit status 1 that names the branch and changes nothing.

#### Scenario: Options left out
- **WHEN** `origin` has a staged branch `feat/2657-staged` and the user runs `add 2657`
- **THEN** the worktree is on `feat/2657-staged`

#### Scenario: Options that match
- **WHEN** the user runs `add 2657 --type feat --slug staged` for that branch
- **THEN** the worktree is on `feat/2657-staged`

#### Scenario: A slug that differs
- **WHEN** the user runs `add 2657 --type feat --slug other` for that branch
- **THEN** the command exits 1 and the error names `origin/feat/2657-staged`
- **AND** no worktree is created

#### Scenario: A type that differs
- **WHEN** the user runs `add 2657 --type fix --slug staged` for that branch
- **THEN** the command exits 1 and the error names `origin/feat/2657-staged`

### Requirement: A stray local branch that origin holds is cleared
Before the command creates the worktree on the branch `<type>/N-<slug>`, in a new worktree or in a takeover, it SHALL look for a local branch of that name that no worktree uses. When `origin` holds every commit of that branch, the command SHALL delete the branch, log one line that names the branch and its commit, and create the worktree.

#### Scenario: A stray branch at the tip of main
- **WHEN** the clone has the local branch `feat/2337-worktrees-add` at the tip of `origin/main` with no worktree, `origin` has no branch for issue 2337, and the user runs `add 2337 --type feat --slug worktrees-add`
- **THEN** the command exits 0 and the worktree `w-2337` is on `feat/2337-worktrees-add`
- **AND** the log has one line that names the branch and its commit

#### Scenario: A stray branch whose commits origin holds
- **WHEN** the local branch has a commit, `origin` has the same commit on a branch of another issue, and the user runs the same command
- **THEN** the command deletes the stray branch and creates the worktree

#### Scenario: A pushed branch and a stray local branch
- **WHEN** `origin` has the staged branch `feat/2657-staged` with a commit by the App, the clone has a local branch of the same name at the tip of `origin/main` with no worktree, and the user runs `add 2657`
- **THEN** the local branch is deleted and the worktree is created on the pushed branch with `origin/feat/2657-staged` as its upstream

#### Scenario: A pushed branch of a person and a stray local branch
- **WHEN** `origin` has the branch `feat/2657-staged` with a commit by a person, the clone has a local branch of the same name at the tip of `origin/main` with no worktree, and the user runs `add 2657`
- **THEN** the command exits 1 with the error about the author, and the local branch stays

#### Scenario: A dry run
- **WHEN** the clone has a stray local branch of the new name and the user runs `add 2337 --type feat --slug worktrees-add --dry-run`
- **THEN** the command deletes nothing and its output says that a real run can delete a stray branch

### Requirement: A stray local branch with a commit that origin lacks is kept and named
When the local branch of the new name has a commit that `origin` does not hold, the command SHALL exit 1 with no change. The error SHALL name the branch and the number of those commits. The command SHALL never delete such a branch.

#### Scenario: A stray branch with a commit of its own
- **WHEN** the local branch `feat/2337-worktrees-add` has one commit that `origin` does not hold, and the user runs `add 2337 --type feat --slug worktrees-add`
- **THEN** the command exits 1 and the error names `feat/2337-worktrees-add` and one commit
- **AND** the branch still has its commit and no worktree is created

#### Scenario: A stray branch of the pushed issue with its own commit
- **WHEN** `origin` has the staged branch `feat/2657-staged`, the clone has a local branch of the same name with a commit that `origin` does not hold, and the user runs `add 2657`
- **THEN** the command exits 1, the error names the branch and one commit, and the branch keeps its commit

### Requirement: Only a live ref holds a commit for origin
`origin` SHALL hold a commit when `origin/main` reaches it, or when a remote-tracking ref reaches it that is at the tip which `git ls-remote --heads origin` lists for the same branch. A stale remote-tracking ref, for a branch that `origin` deleted or that a push rewrote, SHALL hold nothing. The command SHALL read the stray branch as `refs/heads/<branch>`, so a tag of the same name does not stand in for it.

#### Scenario: A tag of the same name
- **WHEN** the local branch has a commit that `origin` does not hold, a tag has the name of the branch, and the user runs the same command
- **THEN** the command exits 1 and the branch keeps its commit

#### Scenario: A stale remote-tracking ref
- **WHEN** the commit of the local branch is reached only by a remote-tracking ref of a branch that `origin` deleted, and the user runs the same command
- **THEN** the command exits 1 and the branch keeps its commit

### Requirement: The stage and implement jobs leave out an item with such a branch
The stage job and the implement job SHALL read a stray local branch of the new name before they pick an item. When it has a commit that `origin` does not hold, they SHALL leave the item out. The reason SHALL name the branch and the number of those commits. When `origin` holds all its commits, they SHALL pick the item, and `add` then deletes the branch.

#### Scenario: A stray branch with a commit of its own
- **WHEN** a Ready item has the title `fix(roadmap): the job drops a comment` and the clone has the local branch `fix/1-the-job-drops-a-comment` with a commit that `origin` does not hold
- **THEN** the job leaves the item out with a reason that names the branch and one commit

#### Scenario: A stray branch at the tip of main
- **WHEN** the same local branch is at the tip of `origin/main`
- **THEN** the job picks the item

### Requirement: A new worktree claims the issue for an agent
After it makes the worktree, `add` SHALL claim the issue as `owner/agent` on the roadmap of the repository of `origin`. A claim that cannot be made SHALL NOT stop the command: the worktree stays, the exit status is 0, and the report holds the reason in `claim_error`. A dry run SHALL make no request and SHALL list the requests of the claim.

#### Scenario: A free item
- **WHEN** the user runs `add 2337 --type feat --slug worktrees-add` and item 2337 has no owner
- **THEN** the worktree exists and item 2337 holds `owner/agent`

#### Scenario: A person holds the item
- **WHEN** item 2337 holds `owner/human` and the user runs `add`
- **THEN** the worktree exists, the exit status is 0, the item still holds `owner/human`, and the report names `claim_error`

#### Scenario: The label write fails
- **WHEN** the write of the label fails with "HTTP 502"
- **THEN** the worktree exists, the exit status is 0, and `claim_error` holds the reason

#### Scenario: A table report
- **WHEN** the claim fails and the format is the table
- **THEN** the output prints the reason as a warning

#### Scenario: A refused issue
- **WHEN** a worktree already holds the issue and the user runs `add`
- **THEN** the command exits 1 and the item is unchanged

#### Scenario: A dry run
- **WHEN** the user runs `add 2337 --type feat --slug worktrees-add --dry-run`
- **THEN** the store records no write and the plan lists the read and the write of the owner label

### Requirement: The claim of an agent sets the Status In Progress
After a claim that is made, `add` SHALL set `status/in-progress` on the item when its Status is New, Ready or Planned, or when it has none, and SHALL keep every other Status, Blocked included. A failed Status write SHALL NOT stop the command: the exit status is 0, `claimed` stays true, and the report holds the reason in `status_error`. A dry run SHALL make no request and SHALL list the Status write.

#### Scenario: A Ready item
- **WHEN** item 2337 holds `status/ready` and the user runs `add 2337 --type feat --slug worktrees-add`
- **THEN** the item holds `owner/agent` and `status/in-progress`

#### Scenario: A Blocked item
- **WHEN** item 2337 holds `status/blocked`, also with `implement.stopped` on record, and the user runs `add`
- **THEN** the item still holds `status/blocked`

#### Scenario: An item In Review
- **WHEN** item 2337 holds `status/in-review` and the user runs `add`
- **THEN** the item still holds `status/in-review`

#### Scenario: The Status write fails
- **WHEN** the write of the Status fails with "HTTP 502"
- **THEN** the exit status is 0, the item holds `owner/agent`, `claimed` is true, and `status_error` holds the reason
- **AND** the table output prints the reason as a warning

#### Scenario: A dry run
- **WHEN** the user runs `add 2337 --type feat --slug worktrees-add --dry-run`
- **THEN** the store records no write and the plan lists the write of the Status with its condition

### Requirement: The run reads origin before the reclaim
The `worktrees add` command SHALL read the branches of `origin` with one `git ls-remote --heads origin` before it removes any worktree when it reclaims, and MUST change nothing in the clone when that read fails. The read SHALL get its credential from the helper that git is configured with, and SHALL hold no `-c` value of devops-cli.

#### Scenario: The read of origin exits 128
- **WHEN** a test runs `worktrees add` on a clone whose `git ls-remote --heads origin` exits 128 and that holds one merged worktree
- **THEN** the command exits non-zero, the merged worktree stays, no worktree is created, the HEAD of the clone is the same as before the run, the run reads no pull request, and the error names `git ls-remote --heads origin` with no `-c` value.

#### Scenario: The read of origin succeeds
- **WHEN** a test runs `worktrees add` on a clone whose `git ls-remote --heads origin` exits 0 and that holds one merged worktree
- **THEN** the command removes that worktree, creates the worktree of the issue, and exits 0.

#### Scenario: A private origin and the helper of the environment
- **WHEN** the `GIT_CONFIG_*` keys of the environment set a credential helper that answers with the `GH_TOKEN` of git, as `gh auth git-credential` does, and a test runs `worktrees add` on a clone whose `origin` is a loopback server that asks for Basic credentials
- **THEN** the server receives the credential of that helper with the session's token, the one git child that reaches `origin` is `git -C <clone> ls-remote --heads origin` with no `-c` value, and no worktree is created

### Requirement: Create path keeps the clone branch
The `devops repos worktrees add` command SHALL leave the clone on its original branch after it creates a worktree.

#### Scenario: Successful create keeps HEAD
- **WHEN** A test runs `devops repos worktrees add` on a temporary clone with a local bare origin and a stubbed claim, and the command exits 0
- **THEN** The test asserts that `git -C <clone> symbolic-ref --short -q HEAD` returns the original branch

### Requirement: Take-over path keeps the clone branch
The `devops repos worktrees add` command SHALL leave the clone on its original branch after it takes over a pushed branch.

#### Scenario: Successful take-over keeps HEAD
- **WHEN** A test runs `devops repos worktrees add` on a temporary clone with a local bare origin and an App-authored branch, and the command exits 0
- **THEN** The test asserts that `git -C <clone> symbolic-ref --short -q HEAD` returns the original branch

### Requirement: Reclaim keeps the clone branch
The reclaim of merged worktrees SHALL leave the clone on its original branch.

#### Scenario: Reclaim keeps HEAD
- **WHEN** A test calls `reclaim_merged_worktrees` with a test double for `prune_worktrees` that detaches HEAD and returns an empty report
- **THEN** The test asserts that `git -C <clone> symbolic-ref --short -q HEAD` returns the original branch

### Requirement: Restore failure is a typed error
The command MUST raise `GitOperationError` when it cannot restore the original branch.

#### Scenario: Failed restore reports a typed error
- **WHEN** A test calls `add_worktree` with a test double that detaches HEAD and a restore helper that fails
- **THEN** The test asserts that `GitOperationError` is raised and its message names the original branch

### Requirement: The add command installs no Node tools
The `devops repos worktrees add` command SHALL start no npm process, also when the new worktree holds `package-lock.json`.

#### Scenario: A repository with a lock file
- **WHEN** A test runs `devops repos worktrees add` with the process fake for a repository that holds `package-lock.json`.
- **THEN** The fake records no call of `npm`, and the new worktree exists.

### Requirement: Safe holder names merged pull request and cleanup commands
A clean, unlocked holder worktree with no ignored data files outside `.data/agent/worktrees` whose tip heads a merged pull request SHALL remain untouched and cause the refusal to name its kept reason, the merged pull request number, `git worktree remove <path>`, and `git branch -D <branch>`.

#### Scenario: Cleanup text for a clean merged holder
- **WHEN** a test runs `devops repos worktrees add` against a clean worktree outside `.data/agent/worktrees` on a branch at the head of a merged pull request
- **THEN** the command exits non-zero, the worktree and branch remain intact, and the refusal names the pull request number, `git worktree remove <path>`, and `git branch -D <branch>`

### Requirement: Kept holder gives its kept reason
`devops repos worktrees add` SHALL state the kept reason without cleanup commands when an outside holder has an ignored data file, lock, or uncommitted changes.

#### Scenario: Ignored data file blocks add
- **WHEN** an outside worktree at the head of a merged pull request contains an ignored data file
- **THEN** the refusal states the ignored-data reason, makes zero pull-request lookups, and prints no `git worktree remove` or `git branch -D` command

### Requirement: Managed kept holder gives the prune reason
`devops repos worktrees add` SHALL state the prune reason without cleanup commands when `devops repos worktrees prune` kept a blocking holder inside `.data/agent/worktrees`.

#### Scenario: Locked managed worktree blocks add
- **WHEN** a locked worktree inside `.data/agent/worktrees` at the head of a merged pull request blocks `devops repos worktrees add`
- **THEN** the refusal states that the worktree is locked and prints no cleanup command

### Requirement: Commit after merged head is not stale
`devops repos worktrees add` SHALL state that the holder has an unmerged commit and omit cleanup commands when its branch has a commit past the head of its merged pull request.

#### Scenario: One commit after merged head
- **WHEN** a clean outside worktree has a commit past the head of its merged pull request
- **THEN** the refusal states that it has an unmerged commit and prints no `git worktree remove` or `git branch -D` command

### Requirement: Add reuses the prune decision and reads one pull request
`devops repos worktrees add` MUST reuse `merged_pull_of_commit` from `worktree_inventory` and perform at most one pull-request lookup for the blocking holder.

#### Scenario: One pull request lookup for a blocking holder
- **WHEN** `devops repos worktrees add` is blocked by one clean outside holder with a fake GitHub client
- **THEN** the client records exactly one pull-request lookup for that holder's tip

### Requirement: Prune ages out old scratch entries
`devops repos worktrees prune` SHALL accept `--scratch-max-age` (default `7d`), listing old entries under `.data/agent/scratch` with sizes in `--dry-run`/preview and removing them under `--confirm` while keeping younger entries and paths outside `.data/agent/scratch`.

#### Scenario: Dry-run and confirm age out old scratch entries
- **WHEN** `devops repos worktrees prune --dry-run --scratch-max-age 14d` and `--confirm --scratch-max-age 14d` run against `.data/agent/scratch` holding a 30-day entry, a fresh entry, and a sibling outside `.data/agent/scratch`
- **THEN** `--dry-run` lists the 30-day entry with its size without deleting it, and `--confirm` deletes only the 30-day entry

### Requirement: Pre-commit hook rejects untracked root files
`.pre-commit-config.yaml` SHALL define local hook `root-untracked-files` (`pass_filenames: false`, `always_run: true`) using `git ls-files --others --exclude-standard` to fail when any non-ignored untracked file exists at the repository root.

#### Scenario: Planted root file fails hook and passes once moved to scratch
- **WHEN** a repository holds an untracked root file and an ignored root file
- **THEN** `root-untracked-files` exits 1 naming only the untracked root file, and exits 0 after moving the file under `.data/agent/scratch/`

### Requirement: A removed worktree loses its local branch
When `prune_worktrees` removes a worktree with `confirm=True`, it SHALL delete the local branch of that worktree, except `main` or `master`. It SHALL NOT remove a worktree because `origin/main` holds its tip.

#### Scenario: Only the worktree of a merged pull request loses its branch
- **WHEN** `prune_worktrees(..., confirm=True)` runs on a repository with squash-merged, locked, unmerged, dirty, and outside-managed-root worktrees
- **THEN** only the squash-merged managed worktree and its local branch are removed

#### Scenario: A new worktree of a different issue stays
- **WHEN** `add 2337` made a worktree that has no commit, `origin/main` is at its tip or past it, and the user runs `add 2345 --type feat --slug next`
- **THEN** the directory `w-2337` still exists with its branch, `reclaimed` is empty, and `w-2345` is created
