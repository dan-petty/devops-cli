# Design

## Decisions
- The profile is a named permission set and a path allowlist constant, with no dependency on the code of #10722. The item job of #10722 selects them.
- The set is in `SERVICE_PERMISSION_SETS`, so `check_installation_grant` covers it with no new permission model.
- The path check accepts only a relative Markdown path under a listed prefix, with no `..` part.

## Rejected alternatives
- A write token with a path guard only: it gives a task the power to push code, which the owner decision refuses.
