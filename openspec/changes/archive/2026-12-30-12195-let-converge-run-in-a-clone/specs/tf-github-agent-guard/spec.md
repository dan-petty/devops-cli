# Spec Delta

## MODIFIED Requirements

### Requirement: Converge command stops unless the checkout and the services are right

`devops tf converge <root>` SHALL allow only roots in `CONST_TF_CONVERGE_ROOTS` (`tf/github/dan-petty`, `tf/github/dan-petty-private`), from a checkout of the root's repository on branch `main` at `origin/main` with no change, no untracked file and no ignored file in the folder of the root, apart from `.terraform`. It SHALL exit 1 and name the failed condition before any write. A refused ignored file SHALL name two remedies: move the file, or use a new clone.

#### Scenario: A condition fails

- **WHEN** the checkout is on another branch, behind or ahead of `origin/main`, dirty, or the root is another folder
- **THEN** the command exits 1 naming the condition, and no request writes to GitHub and no `tofu` command runs

#### Scenario: The origin is not GitHub

- **WHEN** the origin of the checkout is a local path, another host, or another scheme than https and ssh, even when its path ends in `dan-petty/homelab`
- **THEN** the command exits 1, names the origin with no user or password, and writes nothing

#### Scenario: The fetch fails

- **WHEN** `git fetch origin main` exits with a code other than 0
- **THEN** the command exits 1 naming the failed fetch, because `origin/main` can be old, and writes nothing

#### Scenario: An ignored file is in the tree

- **WHEN** the tree holds an ignored file in the folder of the root and not under the folder `.terraform`, such as `tf/github/dan-petty/terraform.tfvars` or `tf/github/dan-petty/x.auto.tfvars`
- **THEN** the command exits 1 naming the file and the remedies to move the file and to use a new clone, because OpenTofu reads the file and it can change the plan

#### Scenario: An ignored file is outside the folder of the root

- **WHEN** the tree holds an ignored file outside the folder of the root, such as `.venv/.lock`, `.venv/.gitignore` or `.kube/config`, and holds no change, no untracked file and no ignored file in the folder of the root
- **THEN** the tree check passes, because OpenTofu reads no ignored file from outside the folder of the root

#### Scenario: The folder of the root holds the folder of tofu init

- **WHEN** the only ignored paths in the folder of the root are under `tf/github/dan-petty/.terraform`, and the checkout holds no change and no untracked file
- **THEN** the tree check passes, because the command makes this folder itself

#### Scenario: A change or an untracked file is outside the folder of the root

- **WHEN** a tracked file outside the folder of the root has a change, or an untracked file outside that folder is present
- **THEN** the command exits 1 naming the path, because the command runs on a clean checkout at the HEAD of `origin/main`

#### Scenario: A dry run

- **WHEN** a person or an agent runs `devops tf converge tf/github/dan-petty --dry-run` or `devops tf converge tf/github/dan-petty-private --dry-run`
- **THEN** the command checks the checkout with local git reads, prints the requests of a run, and makes no request and starts no `tofu` command
