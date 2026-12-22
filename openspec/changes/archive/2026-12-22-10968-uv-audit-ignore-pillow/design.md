# Design

## Decisions

- **`ignore-until-fixed`, not `ignore`.** uv drops the entry when the advisory names a fixed version. The finding then fails the check again, and the entry cannot hide a finding for which a fix exists.
- **The entry is in `[tool.uv.audit]` of `pyproject.toml`.** It is the settings file of the scanner. The hook `uv-audit`, the agent tool `scan_uv_audit` and a person who runs `uv audit` read the same entry. The hook entry does not change.
- **The finding ID only.** `uv audit` scopes an ignore by the finding ID and by nothing else. The advisory names only the package `pillow`.
- **The expiry date is in the comment.** uv holds no expiry date for an entry. The comment gives 2026-12-25, as `SECURITY.md` says for a finding with no fix, with the package, the pinned version and the tracking issue. Renewal needs new evidence that the newest release still holds the finding.
- **The tracking issue is #10969.** #10968 is the item that the pull request closes: the failed check.

## Rejected alternatives

- **Update `pillow`.** The newest release holds the finding, so no update solves it.
- **`--ignore-until-fixed` in the entry of the hook.** It hides the finding in the hook only, and puts the entry in a file that holds no other scanner setting.
- **A `uv-audit-ignore.yaml` file with `expired_at`.** `devops scan report` reads such a file only for a registered scanner of that name, and `uv audit` does not read it. The file would hold a second copy of the entry that no tool reads.
- **A date test in the hook entry or in a test.** It is new code for one entry, and a test that reads the clock fails on `main` with no change. #10970 holds the question.
- **Remove the hook or make it not fail.** SECURITY.md forbids it.
