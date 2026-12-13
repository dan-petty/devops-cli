## ADDED Requirements

### Requirement: Remotes report a failed seed
`devops repos remotes` SHALL show `failed` in the seeded column when the seed push exits with a code other than 0, SHALL print the last 12 lines of the output of git with secrets masked, SHALL say that a hook of the clone failed when standard error holds `failed to push some refs` and none of the lines `To <url>`, `remote:`, `fatal:`, `! [` or `src refspec`, SHALL go on with the next clone, and SHALL exit 1 after the last clone. The hooks of the clone SHALL run on the seed push, as on any push.

#### Scenario: A pre-push hook stops the seed
- **WHEN** the seed push exits 1, the hook wrote its report to standard output, and standard error holds only `error: failed to push some refs`
- **THEN** the table shows `failed`, the message names a failed hook of the clone and holds the last lines of the report, and the exit code is 1

#### Scenario: Gitea refuses the seed
- **WHEN** the seed push exits 1 and standard error holds a `To <url>` line and a `! [remote rejected]` line
- **THEN** the table shows `failed`, the message says that `git push to gitea failed`, and no hook is named

#### Scenario: A clone fails and the next one does not
- **WHEN** the seed of the first clone fails and the seed of the second clone works
- **THEN** both clones are pushed, the table shows `failed` and `yes`, and the exit code is 1

### Requirement: Remotes seed only what Gitea lacks
`devops repos remotes` SHALL read the commits of the `gitea` branches with `git ls-remote --heads gitea`, SHALL push in one push only the matching branches whose commit differs from `refs/remotes/origin/<branch>`, and SHALL show `current` in the seeded column and start no push when none differs. When git cannot read either side, the branch SHALL stay on the list.

#### Scenario: Gitea holds the branches
- **WHEN** a second run finds each matching branch on `gitea` at the commit of `origin`
- **THEN** no push starts and the seeded column shows `current`

#### Scenario: Gitea lacks one branch
- **WHEN** `gitea` holds `main` and lacks `release/1.0`, and both match `gitea.github_branches`
- **THEN** one push names only `refs/remotes/origin/release/1.0:refs/heads/release/1.0`

## MODIFIED Requirements

### Requirement: Remotes set the helper entries
`devops repos remotes` SHALL replace the whole value list of `credential.<gitea.url>.helper` in the clone's config with an empty value and then `!devops repos gitea credential`, so that a repeated run and a clone with duplicate entries both end with those two entries, and SHALL not touch global git config.

#### Scenario: The helper entries are written in order
- **WHEN** `remotes` runs on a clone
- **THEN** `git config --get-all credential.<gitea.url>.helper` prints the empty entry then the `!devops` entry

#### Scenario: A second run keeps one pair
- **WHEN** `remotes` runs twice on a clone, or once on a clone that holds two pairs
- **THEN** `git config --get-all credential.<gitea.url>.helper` prints two lines

### Requirement: Remotes remove old helper entries
`devops repos remotes` SHALL unset `credential.<old-url>.helper` when the `gitea` remote moves to an address with another scheme, host or port, and SHALL treat a key that is not set as no error and any other git failure as an error.

#### Scenario: The URL changes
- **WHEN** `gitea.url` changes and `remotes` runs again
- **THEN** the old URL's `credential.<old-url>.helper` entries are removed

#### Scenario: Only the path changes
- **WHEN** the `gitea` remote keeps its scheme, host and port and changes its path
- **THEN** no key is unset
