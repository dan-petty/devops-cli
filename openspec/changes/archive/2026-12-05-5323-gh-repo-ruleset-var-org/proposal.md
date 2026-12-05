# Proposal: #5323

## Why
`devops gh api` is the only path to repository rulesets, Actions variables, and organization listings. In addition, eight `gh` sub-group rows in `docs/CLI_REFERENCE.md` and `devops gh --help` display the parent `HELP.gh.app` summary because their `app.add_typer` calls omit `help=`.

## What Changes
- Add pass-through registry entries in `src/devops_cli/core/passthrough.py` for `gh repo` (excluding `delete`), `gh ruleset` (`list`, `view`, `check`), `gh variable` (`list`, `get`, `set`, `delete`), and `gh org list`, plus `require_passthrough_write_access` enforcing the agent caller write guard on `mode == "write"` entries before request construction or dry-run planning.
- Add explicit Typer sub-apps and commands under `devops gh` for `repo` (including `autolink` and `deploy-key`), `ruleset`, `variable`, and `org` with `--dry-run` argv planning and agent write refusal on all new write verbs.
- Pass explicit `help=` on all eight existing `app.add_typer` calls (`label`, `milestones`, `project`, `views`, `pages`, `issue`, `run`, `pr`) and all four new sub-apps.
- Update `GH_NOUNS` and the `gh-command-names` spec to include `repo`, `ruleset`, `variable`, and `org`, and regenerate CLI documentation.

## Capabilities
### Modified Capabilities
- `gh-command-names`: Add `repo`, `ruleset`, `variable`, and `org` to the supported `devops gh` nouns.
- `tool-passthrough-registry`: Add pass-through entries for `gh repo`, `gh ruleset`, `gh variable`, and `gh org list`, plus registry-level agent write refusal via `require_passthrough_write_access`.

## Impact
- `src/devops_cli/core/passthrough.py`
- `src/devops_cli/github/gh_passthrough.py`
- `src/devops_cli/commands/gh.py`
- `src/devops_cli/lang/en/help.py`
- `src/devops_cli/lang/en/errors.py`
- `docs/CLI_REFERENCE.md`, `docs/commands/gh.md`

## Feasibility
Verified on `origin/main`: `src/devops_cli/core/passthrough.py` defines `REGISTRY`, `NEVER_WRAPPED` (including `"repo delete"`), and `gh_output_flags`; `src/devops_cli/commands/gh.py` has eight `app.add_typer` calls missing `help=`; `gh 2.106.1` provides `gh repo`, `gh ruleset`, `gh variable`, and `gh org list`.

## Existing Tool Considered
`gh` (`https://github.com/cli/cli`, MIT) is already in use via `run_gh` and `REGISTRY`; this change extends the existing pass-through registry and Typer surface instead of reimplementing GitHub API endpoints.
