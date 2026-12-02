## REMOVED Requirements

### Requirement: A check of committed files is a row, not a pytest test
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".

### Requirement: The k8s row renders each application once
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".

### Requirement: The startup-import row keeps its budgets and its control
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".

### Requirement: The startup-import row probes a config with decision modes
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".

### Requirement: The domain row refuses a commit that names a configured domain
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".

### Requirement: The domain row never prints the value of a domain
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".

### Requirement: The domain row is skipped where no domain is configured
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".

### Requirement: The pre-push hook runs the domain row
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".

### Requirement: The roadmap-eval-commits row checks the base commit of each golden case
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".

### Requirement: The roadmap-eval-commits row fails on a base commit that it cannot resolve
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".

### Requirement: The roadmap-eval-commits row fails on a shallow clone
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".

### Requirement: Each process-safety rule joins the construct gate
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".

### Requirement: The k8s row refuses a tracked environment file
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".

### Requirement: The k8s row refuses an in-cluster image registry in the product base
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".

### Requirement: The k8s row runs the offline lint of Argo on the Argo objects
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".

### Requirement: The k8s row validates rendered product manifests with kubeconform
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".

### Requirement: Static Analysis installs kubeconform and skips duplicate Security Scan execution
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".

### Requirement: Bounded OpenSpec gate and expanded pre-push checks
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".

### Requirement: The manual stage runs the nine hygiene hooks
**Reason**: #8041 moved every static check, including `ruff-check`, into the `manual` stage so `make lint` and CI run them together.
**Migration**: `check-definitions` owns the `manual` stage running all static checks; `Large-file checks stay out of manual and branch-current stays first in pre-push` keeps the remaining exclusions.

## MODIFIED Requirements

### Requirement: Each row of the check registry is a subcommand
Each row of `get_check_specs()` SHALL be a subcommand of `devops ci` named after the row, and a row with no hand-written command SHALL get a generated command that runs the same path as `devops ci --only <row>`: the same gate slot, the same telemetry and the same request plan of a narrowed run. The list of commands SHALL come from a static tuple of row names, and the module SHALL NOT call `get_check_specs()` while it imports.

#### Scenario: A row with no hand-written command
- **WHEN** The test runs the row constructs and the row hadolint, each with `--dry-run`.
- **THEN** Each run exits 0, and its request plan holds one request for each command of that row's check spec and no request of another row.

#### Scenario: A row with a hand-written command
- **WHEN** The test runs the lint row with `--dry-run`.
- **THEN** The run exits 0 and plans the fix command of the lint row, which is its hand-written command.

### Requirement: `--only` and `--skip` select a set of rows
`--only` and `--skip` SHALL accept a comma-separated list and a repeated option, and SHALL select exactly the named rows.

#### Scenario: A comma-separated list of two rows
- **WHEN** The test runs the `ci` group with `--only constructs,openspec --dry-run`.
- **THEN** The run exits 0, and its request plan holds the commands of both rows and no command of another row.

#### Scenario: A repeated option
- **WHEN** The test runs the `ci` group with `--only constructs --only openspec --dry-run`.
- **THEN** The run exits 0, and its request plan holds the commands of both rows and no command of another row.

### Requirement: The kube-linter row lints the product base
The check registry of `devops ci` SHALL hold a row `kube-linter` whose command is `uv run devops k8s lint k8s/devops`, so that the row lints the build of the product base with the checks of `.kube-linter.yaml`.

#### Scenario: The row runs the lint of the product base
- **WHEN** a test reads the check spec of the row `kube-linter`
- **THEN** its command is `uv run devops k8s lint k8s/devops`, and it has no other command

### Requirement: Local Ruff hooks run from the project environment
`.pre-commit-config.yaml` SHALL use `language: unsupported` for local hooks and run `ruff-check` (`--config pyproject.toml --fix`) and `ruff-format` locally via `uv run --no-sync ruff` in `[pre-commit, pre-push, manual]`.

#### Scenario: Local Ruff hooks validate cleanly
- **WHEN** `uv run pre-commit validate-config` checks `.pre-commit-config.yaml`
- **THEN** configuration validation passes.

### Requirement: The tooling cache restores the pre-commit hook environments
The default `tooling-cache-paths` of `.github/actions/setup-toolchain/action.yml` SHALL hold `~/.cache/pre-commit`, and the key of that cache SHALL include the content of `.pre-commit-config.yaml`. A Static Analysis run that restores the cache SHALL keep `make lint` fast.

#### Scenario: The workflow and the action validate
- **WHEN** `actionlint` and `zizmor` validate `.github/workflows/ci.yml` and `.github/actions/setup-toolchain/action.yml`
- **THEN** Both commands exit 0

#### Scenario: A warm cache keeps make lint within budget
- **WHEN** The Static Analysis job runs a second time and `.github/actions/setup-toolchain/action.yml` restores the tooling cache of the first run
- **THEN** `make lint` in that job exits 0 within the 5 minute job limit

## ADDED Requirements

### Requirement: Large-file checks stay out of manual and branch-current stays first in pre-push
The file `.pre-commit-config.yaml` SHALL keep `check-added-large-files` in `[pre-commit]` only, and the `pre-push` stage MUST NOT run a hook before `branch-current`.

#### Scenario: Large-file hook stays out of manual and branch-current stays first
- **WHEN** `uv run pre-commit run --all-files --hook-stage manual` runs on the default branch
- **THEN** `check for added large files` does not run, and in `pre-push` `branch-current` runs first
