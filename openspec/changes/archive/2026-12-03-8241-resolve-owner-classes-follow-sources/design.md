# Design

## Decisions

- The classes follow the person-only line of `AGENTS.md:21` and the "Decide and Report" line of `CONTRIBUTING.md`, the two sources that `ALLOWED_OWNER_CLASS_SOURCES` allows. Each quote is a part of the line as it reads after #8243.
- The pattern of `secret values` matches the value of a secret, token, key or credential, and a credential that someone exposed. A question about a rotation alone does not match, because `devops config set <key> --generate --rotate` prints 0 characters of the value.
- The pattern of `config edits` matches a verb of change before `config.yaml` in one sentence. A question that only names the file, such as which key it holds, stays `ANSWERABLE`.

## Rejected alternatives

- Keep `repository settings` with a quote of `SECURITY.md`: rejected. `SECURITY.md` is not in `ALLOWED_OWNER_CLASS_SOURCES`, and its section "Agent Steps" gives a setting to an agent through `devops tf converge`.
- Keep `hosts` for a forced drain: rejected. The forced drain is a flag that `src/devops_cli/infra/node_run.py` refuses to an agent, so no question reaches the owner for it.
