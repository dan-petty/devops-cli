## ADDED Requirements

### Requirement: Git and gh subprocesses record a bounded operation label
`subprocess_operation(cmd)` in `src/devops_cli/core/process.py` SHALL classify `git` and `gh` commands into one word from `CONST_SUBPROCESS_GIT_OPERATIONS` or `CONST_SUBPROCESS_GH_OPERATIONS`, else `other`, skipping git global value flags (`-C`, `-c`, `--git-dir`, `--work-tree`, `--namespace`) and gh global value flags via `gh_command_words`, and SHALL return `None` for any other program. `_subprocess_span_attributes` SHALL set `subprocess.subcommand` and `_record_outcome` SHALL set `op` on `devops_cli_subprocess_duration_seconds` only when `subprocess_operation` is not `None`, never exposing arbitrary argument values.

#### Scenario: Git and gh subcommands are labelled and other programs omit op
- **WHEN** `uv run pytest tests/core/test_process.py -k "subcommand or operation"` runs
- **THEN** `git -C repo fetch origin` gives `fetch`, `git -c core.pager=cat log` gives `log`, `gh -R owner/repo pr view 1` gives `pr`, unlisted git/gh subcommands give `other`, `ls -la` omits both `subprocess.subcommand` and `op`, and no argument value such as a branch name appears in any label or attribute
