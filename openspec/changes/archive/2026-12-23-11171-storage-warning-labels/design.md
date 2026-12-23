# Design

## Decisions
- Add `persistentvolumeclaim` and `resource` to `ALLOWED_ALERT_LABELS`. Both are safe Kubernetes object or resource names like `namespace` and `job_name`, and both still pass through `_is_security_class_value` and `sanitize_public_text`.
- Leave `mountpoint` out of `ALLOWED_ALERT_LABELS`. `sanitize_public_text` only masks private hosts, private IPs, and secrets, so device paths and local mount paths would reach public GitHub issues. This follows the same precedent as `repo` in #10343.
- Do not change `_WARNING_CLASS_LABELS`, so the ticket class key stays `warning:<alertname>:ns=<namespace>` (plus `node=` when present) and open tickets receive no duplicates.

## Rejected alternatives
- **Add `mountpoint` to `ALLOWED_ALERT_LABELS`.** Rejected because `sanitize_public_text` does not strip device paths, and public issues must not hold device paths.
- **Change the class key to include `persistentvolumeclaim` or `resource`.** Rejected because it would split existing tickets and duplicate open issues.
