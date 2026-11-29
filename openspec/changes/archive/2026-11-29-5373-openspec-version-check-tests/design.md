# Design

## Decisions

1. **Enforce nonzero-exit check inside `version_finding`**: Check `run.returncode == 0` right where `version_finding` reads `tool.run(VERSION_ARGS, root)` in `src/devops_cli/openspec/gate.py`. Both `check_openspec` and `devops openspec regenerate` call `version_finding`, so one guard protects both commands without duplicate logic.
2. **Assert exact `GateFinding` on unreadable version**: Assert equality against `GateFinding(GateCheck.VERSION, MESSAGES.openspec.version_unreadable.format(...))` rather than substring checks on path and install command. Substrings alone cannot distinguish `version_unreadable` from `version_differs` when `printed` becomes `None`.
3. **Hand-edit a committed skill in the mismatch early-return test**: Modify `.claude/skills/openspec-explore/SKILL.md` before `check_openspec` runs when testing an older `openspec` binary, matching `test_the_locked_binary_keeps_the_skill_finding`.

## Rejected alternatives

- **Keeping substring checks for unreadable findings**: Rejected because deleting `if printed is None:` formats `version_differs` with `version=None` and still includes the path and install hint.
- **Reading stdout without checking exit code**: Rejected because a failing `openspec --version` command can emit partial text or an older version string on stdout.
