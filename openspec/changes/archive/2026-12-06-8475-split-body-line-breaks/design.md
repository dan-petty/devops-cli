## Design Decisions

- Replace `body` on `DeferredPart` (`extra="forbid"`) with `problem: ReplyText`, `why_deferred: ReplyText`, and `acceptance_criteria: list[ReplyText]` (`min_length=1`), so legacy replies carrying `body` fail with `extra_forbidden` at `deferred.0.body`.
- Render the four blocks (`Split from #<n>.`, `## Problem`, `## Why deferred`, `## Acceptance criteria`) separated by blank lines in `_deferral_body`, sanitizing all text fields through `sanitize_text`.
- Live open-issue body repairs are tracked separately in `#8631`.
