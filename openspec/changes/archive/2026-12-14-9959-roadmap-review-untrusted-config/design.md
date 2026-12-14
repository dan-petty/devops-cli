# Design

## Decisions

- Add the whole `devops roadmap review` group to the rule, not only `run`. `_runs_a_review` reads two words. `rebuild` and `publish` read the data that `run` writes, so with the same rule they resolve the same data folder in a clone. `due` runs in devops-cli's own checkout or in a pod with `DEVOPS_CLI_CONFIG`, where the rule changes nothing.
- Keep the rule in the root command, before it opens the span of the command, as for `devops review`. The span builds the tracer of the process from the config.

## Rejected alternatives

- Enter the rule inside the `run` command: the root command has already opened the span and built the tracer from the config of the clone.
- Set `DEVOPS_CLI_CONFIG` in the environment of the review child: a person who starts `devops roadmap review run` in a clone by hand is still exposed.
