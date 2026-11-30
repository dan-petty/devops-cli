# Design

## Decisions
- The file is `.polaris.yaml` at the root of the repository that holds the environment tree, as `.kube-linter.yaml` is for the lint.
- `--merge-config` always goes with `--config`, so a file never drops the default checks that it does not name.
- The config is a ruleset file of the scan, so the sandbox binds it and the record holds its digest.
- `find_environment` answers None for no tree, so the audit falls back to the defaults with no exception to catch. Two trees still stop the command.

## Rejected alternatives
- A relaxed config in devops-cli: it would weaken the audit of each environment.
- A `--config` option: the file belongs to the environment, and one name in one place needs no option.
