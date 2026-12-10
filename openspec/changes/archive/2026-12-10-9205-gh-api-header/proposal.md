# Proposal

## Why

`devops gh api` refuses a request that sets a header with `-H` or `--header` and a separate value. The host guard `validate_gh_api_request` runs `urlsplit` on each extra argument. `urlsplit("Accept: application/vnd.github.v3.diff")` gives the scheme `accept`, so the guard reads the header as a URL of another host and the command exits 2 (`Only api.github.com endpoints are allowed.`). Agents cannot get a pull request diff, set a media type or pin the API version through the command. The guard came with #9037 (2026-12-07). From that date to 2026-12-09, `devops_cli_usage_error_total{command_path="gh api",kind="bad_value"}` counts 23 errors in 3 days. The 5 days before show none.

## What Changes

1. The endpoint keeps the full URL check, and `--hostname` and `--hostname=` stay refused.
2. An extra argument gets the URL check only when `urlsplit` finds a host in it (`http://host`, `https://host` or `//host`, in any letter case). A header value then passes. A URL of another host, or with a scheme that is not `https`, still exits 2.

## Capabilities

### Modified Capabilities

- `gh-api-agent-guard`: the host guard checks an extra argument only when it starts like a URL.

## Impact

An agent can pass `-H` and `--header` again, as it could before #9037. The host rule does not change for a URL. The check of `-R/--repo` (`validate_owner_repo`) does not change.

## Feasibility

Confirmed on main: `devops gh api repos/example/example/pulls/1 -H 'Accept: application/vnd.github.v3.diff' --dry-run` exits 2, and `--header='Accept: application/json'` exits 0. The new tests fail on main in the same way.

## Existing Tool Considered

The `gh` CLI has no option that limits `gh api` to one host, and `urllib.parse.urlsplit` stays the URL parser. A Typer option for `-H/--header` would move the value out of `ctx.args`, but it also needs a change of `_build_api_args`. The host rule is a smaller change.
