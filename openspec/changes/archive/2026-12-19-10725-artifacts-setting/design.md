# Design

## Decisions
- The content kind owns bucket and prefix, so the settings group has no `bucket` or `prefix` key.
- `publish_artifact` refuses with a reason and never skips silently: setting off, job not listed, or text over `artifacts.max_bytes`.
- The text passes `redact_text` before the upload, and the size check counts the masked bytes.
- The retry loop of `sessions.py` is `with_store_retry`, and the immutable guard of `ops.py` is public, so artifacts reuse both.
- Retention is a lifecycle rule of the bucket in the manifest, not code.

## Rejected alternatives
- A `bucket` setting: the bucket would drift from the kind and its guard.
- A sweep in code for retention: the bucket lifecycle rule does it.
