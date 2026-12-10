# Design

## Decisions

- **Host rule for an extra argument.** The endpoint gets the full check. An extra argument gets the check only when `urlsplit` of its trimmed text finds a host. A header value, a field value and a flag have none, so they pass. A literal list of prefixes is not used, as the rule `net-address-list` asks for `urlsplit`.
- **One check function.** `_refuse_other_api_host` holds the scheme and host rule, so the endpoint and an extra argument that names a host use the same rule and message.
- **`--hostname` stays first.** The loop over the endpoint and the extra arguments refuses `--hostname` and `--hostname=` before any URL check.

## Rejected alternatives

- **A Typer option for `-H/--header`.** It needs a change of `_build_api_args` too, and it still leaves other values in `ctx.args`.
- **Check the scheme list of `urlsplit`.** A header name such as `Accept` is a valid scheme, so the parser cannot tell the two apart.
