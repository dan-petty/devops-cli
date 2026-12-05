# Design

## Decisions

- **Pattern form**: Use `Bash(git push *--no-verify*)` and `Bash(git commit *--no-verify*)` in `.claude/settings.json` and `src/devops_cli/templates/claude_settings.json.j2` so `*` matches zero or more characters (catching both `git push --no-verify origin main` and `git push origin main --no-verify` while excluding `git pushx`).
- **Trial measurement**: Identify the 5 busiest hand-written Markdown files (`document_class(path) == "hand_written"` in `src/devops_cli/docs/inventory.py`) from the last 90 days of `git log --since=90.days --name-only`, measure `MD013` sentence-per-line findings with `rumdl check`, and report the counts and proposed next step in the PR body without modifying `.rumdl.toml` or Markdown files.

## Rejected alternatives

- Adding `Bash(git commit *-n*)` (false positive on `--amend --no-edit`; only `--no-verify` is requested).
- Adding a blocking manual-stage hook for sentence-per-line in `.pre-commit-config.yaml` (fails CI on existing long lines before measurement).
- Reformatting the 5 files now (size must be measured first).
