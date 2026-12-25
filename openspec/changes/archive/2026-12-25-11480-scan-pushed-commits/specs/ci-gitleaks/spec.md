## ADDED Requirements

### Requirement: The domain hook refuses a pushed commit
At a `git push`, the hook `gitleaks-domain` SHALL scan each commit that `origin/main` does not have, or, with no `origin/main`, that no branch of the remote has. pre-commit gives it only the first ref of the push with new commits. It SHALL refuse the push when the added lines, the resolution of a merge, a commit message, the name of an added file, the name of the ref or the message of the pushed tag names the configured domain. It SHALL print the rule and the place of each match, and no match.

#### Scenario: A commit that no commit hook scanned
- **WHEN** a scratch clone with the installed hooks gets a commit that names the domain in `a` from `git cherry-pick`, `git rebase`, `git merge --no-ff` or `git am`, and `git push` sends it to a local bare remote
- **THEN** the push exits 1, sends nothing, names the rule, `a` and the commit, and prints no domain

#### Scenario: The domain outside the added lines
- **WHEN** the domain is only in a commit message, in the name of an added file, in the resolution of a merge conflict, or in a merge of three parents
- **THEN** the push exits 1 and names the commit, and prints no domain

#### Scenario: A git that prints colors
- **WHEN** `color.diff` is `always`, and a pushed commit names the domain in a file
- **THEN** the push exits 1

#### Scenario: A remote with no origin/main
- **WHEN** the remote holds no ref, and a commit of the pushed history names the domain
- **THEN** the push exits 1

#### Scenario: A push with nothing to refuse
- **WHEN** the push sends commits that do not name the domain, sends no new commit, or deletes a branch
- **THEN** the push exits 0

### Requirement: The domain hook refuses a push that it cannot scan
When gitleaks is missing, when gitleaks or git fails, or when the time limit of the hook ends, the hook `gitleaks-domain` SHALL refuse the push with a message that says that the scan failed or stopped. At a commit, the hook has the same time limit and the same message at its end. With no private config, it SHALL print the warning that names the path and the variable, and exit 0.

#### Scenario: A scan that fails or hangs
- **WHEN** the private config is not valid, `gitleaks` is not installed, or it does not end within the limit
- **THEN** the push exits 1, and the output says that the scan failed or that the hook stopped at its time limit

#### Scenario: A push with no private config
- **WHEN** `GITLEAKS_DOMAIN_CONFIG` is unset and no folder holds the config
- **THEN** the hook prints the warning and the push exits 0
