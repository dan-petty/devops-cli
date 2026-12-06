# Design: #8448

## Overview

Represent each issue reference in a wait text as either an own-repository `#<n>` or a qualified `owner/name#<n>` whose repository belongs to `service.repos`. Store both forms in `refine.wait_refs` (preserving `#<n>` for own-repo references so existing behavior is unchanged) and resolve cross-repo closures via `get_roadmap_store(repo)` cached per selection/evaluation call.

## Trade-offs

- **Choice**: Record qualified `owner/name#<n>` entries in `refine.wait_refs` and check against `service.repos` in both `_text_issues` and `_named_cause_ended`. Reuses `service.repos` access boundaries and prevents requests outside configured repositories.
- **Alternative**: Check any public repository named in text. Rejected to avoid unconfigured egress.
- **Alternative**: Modify `body_dependencies` / `open_blockers`. Out of scope; `Dependencies` stays own-repository only.
