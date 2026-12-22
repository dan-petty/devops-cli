# Design

## Decisions
- Parse `[tool.uv.audit]` raw lines instead of `tomllib` because `tomllib` discards comments where expiry dates live.
- Accept both preceding comment lines and inline comments, and both `Expires YYYY-MM-DD` and `Expires: YYYY-MM-DD`.
- Check `pyproject.toml` whenever it exists in the target root so `devops scan report` reports expiring `uv audit` entries with any scanner selection.

## Rejected alternatives
- External wrapper script around `uv audit`: duplicates `devops scan report`'s existing warning/urgent exit-code logic.
- Relying only on `ignore-until-fixed`: does not fire when no patched release exists (e.g., `#10969`).
