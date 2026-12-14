# Proposal: #9959

## Why

`devops roadmap review run` reads the clone of another repository: `devops roadmap review due --run` starts it with the clone as its working directory. The rule of #972 did not apply to it. `_runs_a_review` in `src/devops_cli/main.py` applied the rule only to `devops review` and `devops ai review` (`CONST_REVIEW_COMMAND_WORDS`). So with no `DEVOPS_CLI_CONFIG`, as on a workstation, the review took a config file that the clone commits. That file can name the gateway that the model traffic and the API key go to, and the endpoint that each span goes to (#9959).

## What Changes

- `CONST_REVIEW_COMMAND_WORDS` also holds `("roadmap", "review")`. Each `devops roadmap review` command then takes the project config only from `DEVOPS_CLI_CONFIG`, and it resolves a relative data path under the user-level data root, when it starts outside devops-cli's own repository. This is the rule of `devops review`.
- The docstring of `_runs_a_review`, the description of `DEVOPS_CLI_CONFIG` (`docs/ENV_VARS.md`) and the paragraph of `docs/CONFIGURATION.md` name the three command groups.
- A new requirement of `roadmap-project-review-schedule` gives the rule.

## Capabilities

- Modified: `roadmap-project-review-schedule`.

## Impact

- The `project-review` pod sets `DEVOPS_CLI_CONFIG` and an absolute `DEVOPS_CLI_DATA_DIR`, so the cluster run does not change.
- A person who runs `devops roadmap review` in devops-cli's own checkout keeps the project config and the data folder of that checkout.
- A person who runs `devops roadmap review` in another repository must name the project config with `DEVOPS_CLI_CONFIG`. Its relative data path resolves under `~/.local/share/devops-cli`, as for `devops review`.
- The change fits one pull request: one constant, one test, two document sources and one spec delta.

## Feasibility

- `devops roadmap` takes no option with a value (`devops roadmap --help`), so the first word after `roadmap` that is not an option names its subcommand, as `_runs_a_review` reads it.
- The new test failed on main: inside `devops roadmap review run --dry-run`, the tracer took the endpoint that the clone's `.devops/config.yaml` names. It passes with the change.

## Existing Tool Considered

The rule of #972 in devops-cli (`reading_untrusted_trees`, `_find_project_config_path`). No tool to add, and the change deletes no internal code.
