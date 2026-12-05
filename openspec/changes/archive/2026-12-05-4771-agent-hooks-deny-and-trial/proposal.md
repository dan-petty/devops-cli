# Proposal: Correct `--no-verify` deny rules and run the rumdl sentence trial (#4771)

## Why

The Claude Code `permissions.deny` rules `Bash(git push * --no-verify*)` and `Bash(git commit * --no-verify*)` require a token between the subcommand and `--no-verify`, so `git push --no-verify origin main` and `git commit --no-verify -m x` are not denied. Additionally, no check measures multi-sentence lines across the busiest hand-written Markdown files.

## What Changes

- Correct `.claude/settings.json` and `src/devops_cli/templates/claude_settings.json.j2` deny rules to `Bash(git push *--no-verify*)` and `Bash(git commit *--no-verify*)`.
- Update `tests/commands/test_devcontainer.py` to assert the updated deny list and verify `fnmatch` matching against `git push --no-verify origin main` and `git commit --no-verify -m x` (plus non-match on `git pushx --no-verify`).
- Update `openspec/specs/devcontainer-agent-config/spec.md` deny list via this delta spec.
- Run a check-only `rumdl check` trial with `MD013` `reflow = true` and `reflow-mode = "sentence-per-line"` over the top 5 hand-written Markdown files edited in the last 90 days and record the counts and next-step recommendation in the pull request body.

## Capabilities

- `devcontainer-agent-config`: Match `--no-verify` regardless of position in `git push` and `git commit` deny patterns.

## Impact

- Closes #4771 cleanly without adding new rule types, document edits, or blocking CI gates for sentence-per-line formatting.

## Feasibility

Verified in `fnmatch` check and rumdl 0.3.10 trial on this checkout.

## Existing Tool Considered

pre-commit (in-use) and rumdl 0.3.10 (already pinned in `.pre-commit-config.yaml`).
