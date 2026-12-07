# Design

## Decisions
- Register `gh pr list`, `gh pr diff`, `gh pr checks`, and `gh issue list` in `src/devops_cli/core/passthrough.py` so `test_every_entry_owned_options_are_declared_by_devops_command` enforces parity with Click options.
- Add `validate_owner_repo` and `owner_repo_option_callback` in `src/devops_cli/core/passthrough.py` (accepting `OWNER/REPO` with one `/`, ASCII owner/repo rules, no host and no scheme) and attach it to every `-R/--repo` option in `src/devops_cli/commands/gh.py` and `src/devops_cli/commands/pr.py`. Invalid values raise `typer.BadParameter` (exit code 2) during option parsing, before command bodies or `--dry-run` run.
- Add `validate_gh_api_request` in `src/devops_cli/core/passthrough.py` and run it at the start of `api_cmd` before `--dry-run` or `require_gh_api_argv_access`, refusing `--hostname` (split or `=`) and any URL endpoint whose `urlsplit(endpoint).hostname` is not `api.github.com` with exit code 2.
- Reuse `validate_owner_repo` in `src/devops_cli/ai/mcp/generator.py` (`_check_repo_argument`) inside `_create_tool_function` so direct MCP calls with `repo="evil.example.com/o/r"` fail validation before dispatching the CLI.
- Extend `src/devops_cli/core/usage_hints.py` so hints on `gh pr checks` / `pr checks` (`--watch`, `--fail-fast`, `-i`, `--interval`) replace `<number>` from Click context arguments when available, naming `devops pr monitor <number>`.

## Rejected alternatives
- Forwarding arbitrary undeclared flags to `gh`: breaks `--help`, `devops docs check`, `--dry-run` request planning, and MCP schema allowlists.
- Relying on `GH_HOST`: `gh` ignores `GH_HOST` when `-R HOST/OWNER/REPO` or `--hostname` is passed.
- Declaring `--watch` on `pr checks`: rejected by #7509 because `gh pr checks --watch` polls outside the pacing ledger alongside `devops pr monitor`.
