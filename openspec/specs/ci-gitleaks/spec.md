# ci-gitleaks Specification

## Purpose

Scans staged commits and pull request ranges with gitleaks to block secret leaks before commit and merge while allowlisting test fixtures.

## Requirements

### Requirement: Gitleaks hook on commit
The repository MUST run the gitleaks scanner at the pre-commit stage of each commit.

#### Scenario: A staged test token stops the commit
- **WHEN** a file holding a synthetic secret outside allowlisted paths is staged and `gitleaks git --pre-commit --redact --staged --verbose --config .gitleaks.toml` runs
- **THEN** the command exits 1 and prints the gitleaks rule ID of the match

### Requirement: Gitleaks configuration accepts the test fixtures
The repository SHALL hold a `.gitleaks.toml` that extends the default rules and allowlists the paths of the test fixtures.

#### Scenario: A staged fake GitHub token in a test passes the hook
- **WHEN** a line holding a synthetic GitHub token is staged in `tests/security/test_security_gitleaks.py` and the hook runs with `--config .gitleaks.toml`
- **THEN** the hook exits 0 and reports `no leaks found`

### Requirement: Gitleaks scans the pull request range in CI
The `Static Analysis` job MUST install gitleaks and run it on the commits of the pull request range, and MUST fail on a finding.

#### Scenario: The workflow checks pass
- **WHEN** `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files` runs
- **THEN** the command exits 0 and reports no finding

### Requirement: Report scan runs Gitleaks from tree root with tree config
Non-isolated directory scans in `GitleaksScanner` (as invoked by `devops scan report`) SHALL pass `.` as the target path from the scanned tree root as `cwd`, and SHALL pass `--config <tree>/.gitleaks.toml` when that file exists and omit `--config` when it does not. Isolated review scans MUST continue using `CONST_REVIEW_SCAN_GITLEAKS_CONFIG` and an empty `--gitleaks-ignore-path`.

#### Scenario: Directory report scan with and without tree config
- **WHEN** `devops scan report --sarif` runs `gitleaks` on a tree with `.gitleaks.toml`, on a tree without `.gitleaks.toml`, and when an untrusted review runs in isolated mode
- **THEN** the tree with `.gitleaks.toml` invokes `gitleaks` with `cwd` at tree root, target `.`, and `--config <tree>/.gitleaks.toml`; the tree without `.gitleaks.toml` invokes `gitleaks` with `cwd` at tree root, target `.`, and no `--config`; and the isolated review keeps `CONST_REVIEW_SCAN_GITLEAKS_CONFIG`

### Requirement: Refuse .local hosts and device paths in commits

`.gitleaks.toml` SHALL define `local-network-name`, `local-network-name-python`, and `device-path` so `gitleaks` refuses staged or PR-range `.local` hosts and hardware device paths with redacted output while allowlisting `cluster.local`, Python `.local` attributes, Linux pseudo-devices, Bash socket prefixes, `CHANGELOG.md`, `tests/`, `.gitleaks.toml`, and for `local-network-name` the packaged copy of Chart.js.

#### Scenario: Staged synthetic .local and hardware paths fail with redacted values

- **WHEN** a scratch clone stages a Markdown `.local` URL, a Python quoted `.local` host, a Python `.local` URL, or a hardware block device path under `/dev/` and runs `gitleaks git --pre-commit --redact --staged --verbose --config .gitleaks.toml`
- **THEN** each scan exits 1, names its rule ID, and redacts the matched value

#### Scenario: Allowlisted constructs and paths pass

- **WHEN** a scratch clone stages Python attribute accesses and enum members ending in `local`, a cluster DNS name under `cluster.local`, pseudo-devices, Bash socket paths, `CHANGELOG.md`, a file under `tests/`, or the updated `.gitleaks.toml`
- **THEN** `gitleaks` exits 0 with no findings

#### Scenario: Rule 8 in SECURITY.md names the gitleaks rules

- **WHEN** `SECURITY.md` is searched for `local-network-name` and `device-path`
- **THEN** both rule names appear in rule 8 and the old unqualified person-review phrase is absent

#### Scenario: Only the copy of Chart.js may call a method named local

- **WHEN** a scratch clone stages a call of the method `local` of the object `e` in `assets/vendor/chart.umd.min.js` of `src/devops_cli/roadmap/project_review/`, then the same text in `assets/ui/devops-ui.iife.js`, then a synthetic GitHub token in the copy of Chart.js
- **THEN** the first scan exits 0, the second exits 1 with the rule `local-network-name`, and the third exits 1 with the rule `github-pat`

### Requirement: Gitleaks allowlists bytecode caches and three file-scoped identifiers

`.gitleaks.toml` SHALL allowlist bytecode caches under a `__pycache__/` folder or ending in `.pyc`. It SHALL allowlist only three `.local` identifiers, each tied by `condition = "AND"` to its file: `settings` plus `.local` in `openspec/specs/web-search/spec.md`, `source` plus `.local` in `src/devops_cli/config/constants.py`, and `self` plus `.local` in `src/devops_cli/k8s/app_sources.py`.

#### Scenario: A bytecode cache path is skipped

- **WHEN** a scratch folder holds the `.gitleaks.toml` of the repository, a file under a `__pycache__/` folder, and a loose file that ends in `.pyc` whose bytes hold a synthetic GitHub token, and `gitleaks dir . --config .gitleaks.toml --redact` runs there
- **THEN** the command exits 0 and reports no finding at a path ending in `.pyc` or under a `__pycache__/` folder

#### Scenario: The three narrow identifier locations pass

- **WHEN** `gitleaks dir . --config .gitleaks.toml --redact` runs on the repository
- **THEN** the command reports no finding in the web-search capability spec under `openspec/specs/`, in `src/devops_cli/config/constants.py`, or in `src/devops_cli/k8s/app_sources.py`

#### Scenario: An allowed identifier stays refused in another file

- **WHEN** a scratch folder holds the `.gitleaks.toml` of the repository and the paths `openspec/specs/web-search/spec.md`, `src/devops_cli/config/constants.py`, and `src/devops_cli/k8s/app_sources.py`, and the identifiers `settings` plus `.local`, `source` plus `.local`, and `self` plus `.local` appear in files with other paths, and `gitleaks dir . --config .gitleaks.toml --redact` runs there
- **THEN** the command reports a finding for each identifier in the other file, with the rule of the file type, and reports no finding in the three named paths

#### Scenario: Another local name stays refused in a named file

- **WHEN** a scratch folder holds the `.gitleaks.toml` of the repository and the paths `openspec/specs/web-search/spec.md`, `src/devops_cli/config/constants.py`, and `src/devops_cli/k8s/app_sources.py`, and each file names a different `.local` name, and `gitleaks dir . --config .gitleaks.toml --redact` runs there
- **THEN** the command reports a finding in each of the three named paths, with the rule of the file type

#### Scenario: Another name with the same dotted suffix stays refused

- **WHEN** a scratch clone stages a Markdown file and a Python file that each name a different host name ending in the same dotted suffix as the allowlisted identifiers, and `gitleaks git --pre-commit --redact --staged --verbose --config .gitleaks.toml` runs
- **THEN** each scan exits 1 and names the rule of its file type

#### Scenario: The calibration record names no device path

- **WHEN** `gitleaks dir . --config .gitleaks.toml --redact` runs on the repository
- **THEN** the command reports no finding in `docs/agent/archive/calibration-records.md`

### Requirement: The domain hook refuses a staged file
The hook `gitleaks-domain` of the stage `pre-commit` MUST refuse a staged change that names the configured domain in any path, `tests/` included, and MUST show no match of the domain.

#### Scenario: A staged file under tests
- **WHEN** a scratch clone sets `GITLEAKS_DOMAIN_CONFIG` to a gitleaks config whose one rule names `example.com`, stages `tests/a.txt` and `b.txt` that hold `example.com`, and runs `pre-commit run gitleaks-domain`
- **THEN** the hook exits 1, names `tests/a.txt` and `b.txt`, and prints no `example.com`

### Requirement: The domain hook passes a staged file that names no domain
The hook MUST pass a staged change that names no configured domain.

#### Scenario: A clean staged file
- **WHEN** the scratch clone stages `c.txt` that holds `example.org` and runs `pre-commit run gitleaks-domain` with the same config
- **THEN** the hook exits 0

### Requirement: The domain step refuses a pull request range
The step "Run gitleaks on the configured domain in the pull request range" of the job `static` MUST refuse a pull request range of this repository that names the configured domain in any path, `tests/` included, and MUST show no match of the domain.

#### Scenario: A pull request range
- **WHEN** a scratch clone sets `GITLEAKS_CONFIG_TOML` to a gitleaks config whose one rule names `example.com`, commits `tests/a.txt` and `b.txt` that hold `example.com`, and runs `gitleaks git --log-opts="<base>..<head>" --redact --verbose`
- **THEN** the command exits 1, names `tests/a.txt` and `b.txt`, and prints no `example.com`

### Requirement: A missing private config warns
The hook and the step MUST warn when their private config is absent or empty, and MUST NOT pass with no line that names the missing config.

#### Scenario: No config on a fresh clone and on a fork pull request
- **WHEN** a scratch clone runs `pre-commit run gitleaks-domain` with `GITLEAKS_DOMAIN_CONFIG` unset, and runs the command of the step with an empty `GITLEAKS_CONFIG_TOML`
- **THEN** each command exits 0 and prints a warning that names the variable of its config

### Requirement: The repository tracks no private config and no domain
The repository MUST NOT track the private gitleaks config or the configured domain.

#### Scenario: The private config path stays out of git
- **WHEN** the check runs `git check-ignore .data/gitleaks/domain.toml` and `git ls-files .data/gitleaks/`
- **THEN** `git check-ignore` exits 0, and `git ls-files` prints no path

### Requirement: Devcontainer setup writes the gitleaks-domain config or warns when off

When `devops devcontainer post-start` runs and user configuration sets a domain (`k8s.domain`, `cloudflare.domain`, or `domain`), setup SHALL write `.data/gitleaks/domain.toml` with mode `0600` containing one standalone `configured-domain` rule and no `[extend]` or `[allowlist]`, without printing the domain value. When no domain is configured, setup SHALL print one notice stating that the `gitleaks-domain` hook check is off and SHALL not write `.data/gitleaks/domain.toml`.

#### Scenario: Devcontainer setup with a configured domain catches a staged leak
- **WHEN** `k8s.domain` is set to `example.com` and `devops devcontainer post-start` runs on a workspace
- **THEN** `.data/gitleaks/domain.toml` is created with mode `0600` and no `[extend]` section
- **AND** output does not contain `example.com`
- **AND** `gitleaks git --pre-commit --redact --staged --config .data/gitleaks/domain.toml` fails on a staged file under `tests/` containing `example.com` and passes on a staged file containing `example.org`

#### Scenario: Devcontainer setup without a configured domain prints one notice
- **WHEN** no domain is configured and `devops devcontainer post-start` runs on a workspace
- **THEN** output includes a single warning stating that the `gitleaks-domain` hook check is off
- **AND** `.data/gitleaks/domain.toml` is not created

### Requirement: The domain hook finds its config in a linked worktree
When `GITLEAKS_DOMAIN_CONFIG` is unset and the checkout has no non-empty `.data/gitleaks/domain.toml`, the hook `gitleaks-domain` SHALL use `.data/gitleaks/domain.toml` of the main checkout, the parent of the common git directory. The variable and the own file of the checkout SHALL keep their priority. When no file is readable, the hook SHALL print the warning that names the path and the variable, and exit 0.

#### Scenario: A staged file in a linked worktree
- **WHEN** a scratch repository holds the `.pre-commit-config.yaml` of this repository, its main checkout has an ignored `.data/gitleaks/domain.toml` with one rule for `example.org`, a linked worktree of it stages `a.txt` that holds `example.org`, and `pre-commit run gitleaks-domain` runs in the worktree with `GITLEAKS_DOMAIN_CONFIG` unset
- **THEN** the hook exits 1, names `a.txt` and prints no warning that the config is unreadable

### Requirement: The domain hook finds the config of an enclosing workspace
When `GITLEAKS_DOMAIN_CONFIG` is unset, and neither the checkout nor its main checkout holds a non-empty `.data/gitleaks/domain.toml`, the hook `gitleaks-domain` SHALL use the file of the nearest folder above the main checkout that holds one of the same user, such as the workspace of a clone. It SHALL skip a file that another user owns in a folder above.

#### Scenario: A staged file in a clone below a workspace
- **WHEN** a scratch workspace holds `.data/gitleaks/domain.toml` with one rule for `example.org`, a clone at `repos/org/app` of the workspace has no such file and stages `a.txt` that holds `example.org`, and `pre-commit run gitleaks-domain` runs in the clone, and in a linked worktree of the clone, with `GITLEAKS_DOMAIN_CONFIG` unset
- **THEN** each run exits 1, names `a.txt` and prints no warning that the config is unreadable

#### Scenario: A file of another user in a folder above
- **WHEN** a clone has no config, a folder above it holds a file of another user with an allowlist for each path, and `pre-commit run gitleaks-domain` runs with `GITLEAKS_DOMAIN_CONFIG` unset
- **THEN** the hook uses the file of the same user in a higher folder, and with no such file it exits 0 and prints the warning that names the path and the variable

#### Scenario: No config in any folder
- **WHEN** the clone has no config, no folder above it holds one, and `pre-commit run gitleaks-domain` runs with `GITLEAKS_DOMAIN_CONFIG` unset
- **THEN** the hook exits 0 and prints the warning that names the path and the variable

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

#### Scenario: A git log that ends early
- **WHEN** the `git log` that gives the commit messages, the file names or the merge resolutions exits with an error or a signal
- **THEN** the push exits 1, and the output says that the scan failed

#### Scenario: A push with no private config
- **WHEN** `GITLEAKS_DOMAIN_CONFIG` is unset and no folder holds the config
- **THEN** the hook prints the warning and the push exits 0
