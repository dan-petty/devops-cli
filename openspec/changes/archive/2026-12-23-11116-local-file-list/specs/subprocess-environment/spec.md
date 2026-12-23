## ADDED Requirements

### Requirement: A git child kept to local repositories gets no token
The process runner SHALL give a git child whose caller sets `GIT_ALLOW_PROTOCOL=file` and `GIT_SSH_COMMAND=false` no `GH_TOKEN` and no `GITHUB_TOKEN`, and SHALL start no token lookup for it.

#### Scenario: A local rev-parse
- **WHEN** the process runner starts `git -C clone rev-parse --verify HEAD` with `GIT_ALLOW_PROTOCOL=file` and `GIT_SSH_COMMAND=false` from the caller, and with `GH_TOKEN` and `GITHUB_TOKEN` in the environment of the process
- **THEN** the child gets no `GH_TOKEN` and no `GITHUB_TOKEN`, and no `gh auth token` starts

### Requirement: The listing of a git clone starts no token lookup
`list_repo_files` SHALL keep its `git ls-files` child to local repositories with `GIT_ALLOW_PROTOCOL=file` and `GIT_SSH_COMMAND=false`, so the listing of a git clone or of its subfolder starts no `gh auth token`.

#### Scenario: A clone and its subfolder with no token
- **WHEN** no GitHub token is in the environment, and `list_repo_files` lists a full clone and then its subfolder `sub`, each with a tracked file, a new file and a file that a `.gitignore` names
- **THEN** each listing gives the tracked and the new files and no ignored file, and the only children are two `git ls-files`

## MODIFIED Requirements

### Requirement: A git child with no token fails at once only for the App
When the process acts as the GitHub App, holds no installation token that has not expired, and the mint fails, the process runner SHALL raise the error of the mint before it starts a git child that is not kept to local repositories. For a person, such a child SHALL start with no `GH_TOKEN`, and the git children SHALL keep that failed lookup for the life of the process. A gh call SHALL look again, and the next git child SHALL get the token that it finds.

#### Scenario: The App's mint fails
- **WHEN** the environment holds `not-a-pem-key` as the App's key and the process runner starts `git fetch origin` or `git status`
- **THEN** it raises `GitHubUnauthenticatedError` that says the App has no installation token, and no child starts

#### Scenario: A person has no login
- **WHEN** no token resolves and the process runner starts `git fetch` two times, then `gh issue list` after `gh auth login`, then `git fetch`
- **THEN** the first two git children start with no `GH_TOKEN` after one `gh auth token`, the gh call looks the token up again, and the last git child gets that token

### Requirement: Each gh and git child gets the session's token as GH_TOKEN
The process runner SHALL give each gh child, except a local gh command (`gh auth`, version and help), and each git child, except one kept to local repositories, the session's token as `GH_TOKEN`, and no `GITHUB_TOKEN`. It SHALL make no configuration folder for a gh child. A local gh command SHALL get the `GH_TOKEN` and `GITHUB_TOKEN` of the environment, or of the caller, unchanged.

#### Scenario: A git child
- **WHEN** the process runner starts `git push origin feat/184-example`, `git -C work/example fetch origin main`, `git ls-remote --heads origin`, `git add -A`, `git -c user.name=example commit -q -m fix` and `git remote get-url origin`, with `GH_TOKEN` in the environment of the process and `GITHUB_TOKEN` from the caller
- **THEN** each child gets the session's token as `GH_TOKEN`, and no `GITHUB_TOKEN` and no `GH_CONFIG_DIR`

#### Scenario: A gh child
- **WHEN** the process runner starts `gh api rate_limit`, with `GH_TOKEN` in the environment of the process and `GITHUB_TOKEN` from the caller
- **THEN** the child gets the session's token as `GH_TOKEN`, and no `GITHUB_TOKEN` and no `GH_CONFIG_DIR`

#### Scenario: The App's installation token
- **WHEN** the process acts as the App and starts a gh child
- **THEN** the child gets the installation token as `GH_TOKEN`
