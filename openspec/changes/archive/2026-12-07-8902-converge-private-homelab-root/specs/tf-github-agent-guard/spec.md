## MODIFIED Requirements

### Requirement: Converge command stops unless the checkout and the services are right
`devops tf converge <root>` SHALL allow only roots in `CONST_TF_CONVERGE_ROOTS` (`tf/github/dan-petty` in `dan-petty/infra` and `tf/github/dan-petty-private` in `dan-petty/homelab`), from a clean checkout of the root's repository on branch `main` at `origin/main`. It SHALL exit 1 and name the failed condition before any write when root, origin, fetch, branch, HEAD, tree, token, or `tofu-state` fails.

#### Scenario: A condition fails
- **WHEN** the checkout is on another branch, behind or ahead of `origin/main`, dirty, or the root is another folder
- **THEN** the command exits 1 naming the condition, and no request writes to GitHub and no `tofu` command runs

#### Scenario: The origin is not GitHub
- **WHEN** the origin of the checkout is a local path, another host, or another scheme than https and ssh, even when its path ends in `dan-petty/infra`
- **THEN** the command exits 1, names the origin with no user or password, and writes nothing

#### Scenario: The fetch fails
- **WHEN** `git fetch origin main` exits with a code other than 0
- **THEN** the command exits 1 naming the failed fetch, because `origin/main` can be old, and writes nothing

#### Scenario: An ignored file is in the tree
- **WHEN** `git status --ignored` lists a file such as `terraform.tfvars` or `x.auto.tfvars`, and the file is not under the folder `.terraform`
- **THEN** the command exits 1 naming the file, because OpenTofu reads it and it can change the plan

#### Scenario: A dry run
- **WHEN** a person or an agent runs `devops tf converge tf/github/dan-petty --dry-run` or `devops tf converge tf/github/dan-petty-private --dry-run`
- **THEN** the command checks the checkout with local git reads, prints the requests of a run, and makes no request and starts no `tofu` command

## ADDED Requirements

### Requirement: Converge private root gates apply on second-agent saved-plan review
For `tf/github/dan-petty-private`, `devops tf converge` without `--plan-file` SHALL save the plan outside the checkout, check counts, print the planned changes and SHA-256, and stop without applying. With `--plan-file` and `--reviewed-sha256`, it SHALL apply that plan and check drift only when the file's SHA-256 matches `--reviewed-sha256` and counts pass.

#### Scenario: First run plans and stops without applying
- **WHEN** an agent runs `devops tf converge tf/github/dan-petty-private` on a clean `dan-petty/homelab` checkout at `origin/main` without `--plan-file`
- **THEN** the command runs preflight, rule move, `tofu init`, `tofu plan -out`, `tofu show -json`, and counts check, prints the changes, saved plan path, and SHA-256, and stops without running `tofu apply`

#### Scenario: Second run refuses a plan whose SHA-256 differs from the reviewed digest
- **WHEN** an agent runs `devops tf converge tf/github/dan-petty-private --plan-file <path> --reviewed-sha256 <digest>` and the file's SHA-256 differs from `<digest>`
- **THEN** the command exits 1 before running `tofu apply`

#### Scenario: Second run applies a matching reviewed saved plan and verifies no drift
- **WHEN** an agent runs `devops tf converge tf/github/dan-petty-private --plan-file <path> --reviewed-sha256 <digest>` and the file's SHA-256 matches `<digest>` with allowed counts
- **THEN** the command runs `tofu init`, `tofu show -json`, counts check, `tofu apply <path>`, and the drift check, and exits 0
