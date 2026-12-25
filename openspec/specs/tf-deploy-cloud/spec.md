# tf-deploy-cloud Specification

## Purpose
How `devops tf deploy-cloud` finds the OpenTofu example of a cloud provider in an infra checkout, which variable file it uses by default, and what it says when the working folder holds no example.

## Requirements

### Requirement: Deploy-cloud reads the example of the provider in the infra layout

`devops tf deploy-cloud --provider <provider>` SHALL use the folder `tf/examples/<provider>` under the infra checkout as its OpenTofu configuration, for the providers `aws`, `azure` and `gcp`. When `--var-file` is not given and `tf/examples/<provider>/<provider>.tfvars.example` exists, the command SHALL use that file as its variable file.

#### Scenario: A dry run in an infra checkout

- **WHEN** `devops tf deploy-cloud --provider aws --dry-run` runs in a checkout that holds `tf/examples/aws/aws.tfvars.example`
- **THEN** the command exits 0, prints the folder `tf/examples/aws` of the checkout, plans `tofu init` and `tofu apply -var-file <checkout>/tf/examples/aws/aws.tfvars.example`, and starts no process

#### Scenario: An example with no variable file

- **WHEN** the default variable file of `azure` is looked up in a checkout whose `tf/examples/azure` holds no `azure.tfvars.example`
- **THEN** the lookup gives no file

### Requirement: A missing example folder names an infra checkout

When `tf/examples/<provider>` does not exist under the infra checkout, `devops tf deploy-cloud --provider <provider>` SHALL exit 1 before it plans or starts a command, with or without `--dry-run`. Its error line SHALL name the missing folder and say to run the command in an infra checkout.

#### Scenario: Deploy-cloud in a checkout with no examples

- **WHEN** `devops tf deploy-cloud --provider aws` runs, with and without `--dry-run`, in a checkout that has no `tf/examples/aws`
- **THEN** the command exits 1, prints the missing folder and the words "infra checkout", and starts no process

### Requirement: The working folder selects the infra checkout

The infra checkout of `devops tf deploy-cloud` SHALL be the nearest folder, from the working folder upward, that holds `.git` or `pyproject.toml`. A clone under the `repos/` folder of a workspace and a linked worktree of the clone SHALL each be their own infra checkout.

#### Scenario: A clone below a workspace

- **WHEN** `devops tf deploy-cloud --provider aws --dry-run` runs in an infra clone under `repos/` of a workspace, and then in a linked worktree of the clone, and each folder holds `tf/examples/aws`
- **THEN** the first plan names the folder `tf/examples/aws` of the clone, and the second one that of the worktree

### Requirement: A deploy from an empty state stops while another checkout holds the state

When the example folder of the provider holds no local resource state and the same folder of a related checkout does, `devops tf deploy-cloud` SHALL name both folders. With `--auto-approve` it SHALL then exit 1 and start no process. Without it, the command SHALL ask before it starts a process. With `--dry-run` it SHALL only warn.

#### Scenario: A linked worktree of a clone

- **WHEN** `--auto-approve` runs in a linked worktree of an infra clone under `repos/` of a workspace, and only the clone holds `terraform.tfstate`
- **THEN** the command names the folder of the clone, exits 1 and starts no process

#### Scenario: A first deploy

- **WHEN** `--auto-approve` runs in a workspace folder, in a clone or in a linked worktree, and no checkout holds a state
- **THEN** `tofu init` and `tofu apply` start in the example folder of that checkout

### Requirement: An empty state file counts only in the other checkouts

The settings of a remote backend that `init` caches SHALL NOT count as a state. A `terraform.tfstate` of zero bytes SHALL count as a state in a related checkout, and SHALL NOT count in the checkout that deploys. The output SHALL NOT say to delete a state file.

#### Scenario: A first deploy runs in another checkout

- **WHEN** `--auto-approve` runs in a linked worktree with no state, and the clone holds a `terraform.tfstate` of zero bytes, as it does while a first `tofu apply` runs there
- **THEN** the command names the folder of the clone, exits 1 and starts no process

#### Scenario: A state file of zero bytes in the checkout that deploys

- **WHEN** `--auto-approve` runs in a linked worktree that holds a `terraform.tfstate` of zero bytes, and the clone holds a state
- **THEN** the command names the folder of the clone, exits 1 and starts no process

### Requirement: The guard looks at each checkout that can hold the state

The related checkouts of `devops tf deploy-cloud` SHALL be each checkout around the infra checkout up to the workspace, the workspace included. For each linked worktree on that way, they SHALL also be the checkout at the same place in its main checkout, and each checkout around that one up to its workspace.

#### Scenario: A clone below a workspace that holds the state

- **WHEN** `--auto-approve` runs in an infra clone under `repos/`, and only the workspace holds `terraform.tfstate` for the provider
- **THEN** the command names the folder of the workspace, exits 1 and starts no process

#### Scenario: A worktree outside of the workspace

- **WHEN** `--auto-approve` runs in a linked worktree that lies outside of the workspace, its clone lies under `repos/` of the workspace, and only the workspace holds `terraform.tfstate` for the provider
- **THEN** the command names the folder of the workspace, exits 1 and starts no process

#### Scenario: A submodule in a linked worktree

- **WHEN** `--auto-approve` runs in a submodule of a linked worktree, and the same submodule of the main checkout holds `terraform.tfstate`
- **THEN** the command names the folder of the submodule in the main checkout, exits 1 and starts no process

#### Scenario: A worktree whose git directory is gone

- **WHEN** `--auto-approve` runs in a worktree that lies in the clone and names a git directory that does not exist, and the clone holds `terraform.tfstate`
- **THEN** the command names the folder of the clone, exits 1 and starts no process

### Requirement: The guard looks at the other linked worktrees

The related checkouts of `devops tf deploy-cloud` SHALL also be the other linked worktrees of the repository of the infra checkout. The command SHALL find them without a process. It SHALL skip a worktree whose folder is gone, and a path that now holds another repository.

#### Scenario: The state is in a topic worktree

- **WHEN** `--auto-approve` runs in the main checkout or in a second linked worktree, and only a first linked worktree holds a state for the provider
- **THEN** the command names the folder of the first worktree, exits 1 and starts no process

#### Scenario: A dry run and a deploy that asks

- **WHEN** the main checkout holds no state and a linked worktree holds one
- **THEN** `--dry-run` warns, exits 0 and starts no process, and a run without `--auto-approve` asks before it starts a process

#### Scenario: The folder of a worktree is gone

- **WHEN** `--auto-approve` runs in the main checkout, and Git still lists a worktree whose folder a person deleted or at whose path another repository lies
- **THEN** `tofu init` and `tofu apply` start in the main checkout

#### Scenario: The entry of the deploying worktree is pruned

- **WHEN** `--auto-approve` runs in a worktree whose entry Git pruned, and another linked worktree of the repository holds a state
- **THEN** the command names the folder of the other worktree, exits 1 and starts no process

#### Scenario: The deploying checkout holds the state

- **WHEN** `--auto-approve` runs in a checkout that holds a state for the provider, and another linked worktree holds one too
- **THEN** `tofu init` and `tofu apply` start in the checkout
