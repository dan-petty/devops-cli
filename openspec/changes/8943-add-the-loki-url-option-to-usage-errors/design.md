# Design

## Decisions

### Same option as the other Loki readers

`--loki-url` with the same help words as `devops roadmap eval funnel`, so a caller learns one option. The text of `resolve_loki_url` stays, because each command line path that reaches it now has the option.

## Rejected alternatives

- Change the error text to name `DEVOPS_CLI_LOKI_URL`. Rejected: the other commands name the option, and a caller should not need a variable.
