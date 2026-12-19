# Design

## Decisions
- The profile is a named permission set, with no dependency on the code of #10722. The item job of #10722 selects it.
- The set is in `SERVICE_PERMISSION_SETS`, so `check_installation_grant` covers it with no new permission model.
- The token holds `contents: read` only, so a run pushes no file.

## Rejected alternatives
- A path allowlist for report files: it needs `contents: write`, and a task needs no push. Reports are comments or artifacts.
